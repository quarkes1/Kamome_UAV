"""Record PX4 ULog chunks over the flight process's MAVLink connection."""
import struct
import time
from pathlib import Path


class ULogStream:
    def __init__(self, connection, mavlink, directory):
        self.link = connection
        self.m = mavlink
        self.path = Path(directory) / f'px4-{time.time_ns()}.ulg'
        self.file = self.path.open('xb')
        self.pending = bytearray()
        self.header = False
        self.waiting_boundary = False
        self.sequence = None
        self.gaps = 0
        self.last_data = None
        self.started = False
        self.heartbeat_at = 0.
        self.error = None
        self.requested_at = None
        self.accepted = False
        self.attempts = 0
        self.retry_after = 0.
        self.skipped_prefix = 0

    def command(self, command):
        self.link.mav.command_long_send(1, 1, command, 0, *([0.]*7))

    def tick(self, now, ground_ready):
        if now >= self.heartbeat_at:
            self.link.mav.heartbeat_send(self.m.MAV_TYPE_ONBOARD_CONTROLLER,
                self.m.MAV_AUTOPILOT_INVALID, 0, 0, self.m.MAV_STATE_ACTIVE)
            self.heartbeat_at = now + .8
        if self.requested_at is not None and not self.ready(now) and not self.header:
            if now-self.requested_at > 8:
                self.error = self.error or f'8 秒内未收到有效 ULog 流 · 跳过非起始分片 {self.skipped_prefix}'
            if self.error and ground_ready and self.attempts < 2:
                print(f'ULog 地面重试 · {self.error}', flush=True)
                self.command(self.m.MAV_CMD_LOGGING_STOP)
                self.requested_at = None
                self.retry_after = now + 1.
        if ground_ready and self.requested_at is None and now >= self.retry_after:
            self.pending.clear()
            self.sequence = None
            self.waiting_boundary = False
            self.accepted = False
            self.error = None
            self.skipped_prefix = 0
            self.requested_at = now
            self.attempts += 1
            self.command(self.m.MAV_CMD_LOGGING_START)
            self.started = True

    def ready(self, now):
        return self.accepted and self.last_data is not None and now-self.last_data < 2 and not self.error

    def receive(self, message, kind, now):
        if self.requested_at is None:
            return
        if kind == 'COMMAND_ACK' and message.command == self.m.MAV_CMD_LOGGING_START:
            if message.result == self.m.MAV_RESULT_ACCEPTED:
                self.accepted = True
            else:
                self.error = f'PX4 拒绝 ULog 启动，ACK result={message.result}'
            return
        if kind not in ('LOGGING_DATA', 'LOGGING_DATA_ACKED'):
            return
        sysid, compid = self.link.source_system, self.link.source_component
        if (message.target_system, message.target_component) != (sysid, compid):
            return
        if kind == 'LOGGING_DATA_ACKED':
            self.link.mav.logging_ack_send(1, 1, message.sequence)
        if not self.header and self.sequence is None and message.sequence != 0:
            self.skipped_prefix += 1
            return
        if self.error or message.sequence == self.sequence:
            return
        payload = bytes(message.data[:message.length])
        if self.sequence is not None:
            missing = (message.sequence-self.sequence-1) % 65536
            if missing:
                self.gaps += missing
                self.pending.clear()
                self.waiting_boundary = True
        self.sequence = message.sequence
        if self.waiting_boundary:
            if message.first_message_offset >= len(payload):
                return
            payload = payload[message.first_message_offset:]
            self.waiting_boundary = False
        try:
            self.pending.extend(payload)
            if not self.header:
                if len(self.pending) < 16:
                    return
                if not self.pending.startswith(b'ULog\x01\x12\x35'):
                    self.error = 'ULog 文件头无效'
                    return
                self.file.write(self.pending[:16])
                del self.pending[:16]
                self.header = True
                print(f'ULog 已开始 {self.path}', flush=True)
            end = 0
            while len(self.pending)-end >= 3:
                size, = struct.unpack_from('<H', self.pending, end)
                if len(self.pending)-end < size+3:
                    break
                end += size+3
            if end:
                self.file.write(self.pending[:end])
                del self.pending[:end]
            self.last_data = now
        except OSError as exc:
            self.error = f'ULog 写入失败：{exc}'
            print(self.error, flush=True)

    def close(self):
        try:
            if self.started:
                stop = self.m.MAV_CMD_LOGGING_STOP
                self.command(stop)
                deadline = time.monotonic() + .8
                while (remaining := deadline-time.monotonic()) > 0:
                    ack = self.link.recv_match(type='COMMAND_ACK', blocking=True, timeout=remaining)
                    if ack is None:
                        break
                    if (ack.command == stop and ack.result == self.m.MAV_RESULT_ACCEPTED
                            and (ack.get_srcSystem(), ack.get_srcComponent()) == (1, 1)
                            and ack.target_system == self.link.source_system
                            and ack.target_component == self.link.source_component):
                        break
        finally:
            self.file.close()
            print(f'ULog 已结束 {self.path} · 丢失 MAVLink 分片 {self.gaps}', flush=True)
