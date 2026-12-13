"""Serve the K230 CanMV USB framebuffer as a local MJPEG stream."""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import logging
from pathlib import Path
import signal
import struct
from threading import Condition, Event, Thread
import time

import serial


class CameraFeed:
    def __init__(self):
        self.condition = Condition()
        self.frame = None
        self.sequence = 0

    def publish(self, frame):
        with self.condition:
            self.frame = frame
            self.sequence += 1
            self.condition.notify_all()

    def wait(self, after):
        with self.condition:
            self.condition.wait_for(
                lambda: self.frame is not None and self.sequence != after,
                timeout=3,
            )
            if self.frame is None or self.sequence == after:
                return None, after
            return self.frame, self.sequence


def capture(device, camera_script, feed, stopped):
    while not stopped.is_set():
        try:
            if device is None:
                matches = list(Path('/dev/serial/by-id').glob('*Kendryte_CanMV*-if00'))
                if len(matches) != 1:
                    raise ValueError('connect one CanMV camera or specify --device')
                port_path = str(matches[0])
            else:
                port_path = device
            with serial.Serial(port_path, 12000000, timeout=2, write_timeout=2,
                               exclusive=True) as port:
                def command(opcode, size, payload=b''):
                    port.write(struct.pack('<BBI', 0x30, opcode, size) + payload)
                    if opcode & 0x80:
                        reply = port.read(size)
                        if len(reply) != size:
                            raise TimeoutError(f'short CanMV reply for 0x{opcode:02x}')
                        return reply

                def camera_console():
                    length, = struct.unpack('<I', command(0x8E, 4))
                    if 0 < length <= 65536:
                        return command(0x8F, length).decode(errors='replace').replace('\0', '')
                    return ''

                port.dtr = False
                time.sleep(0.05)
                port.dtr = True
                time.sleep(0.25)
                port.reset_input_buffer()
                board = command(0x83, 64).split(b'\0', 1)[0].decode().strip()
                if 'K230' not in board:
                    raise ValueError(f'unexpected camera identity {board!r}')
                command(0x06, 0)
                time.sleep(0.8)
                command(0x0D, 0, b'\x01\x00')
                try:
                    command(0x05, len(camera_script), camera_script)
                    last_frame = time.monotonic()
                    first_frame = True
                    while not stopped.is_set():
                        width, height, size = struct.unpack('<III', command(0x81, 12))
                        if 100 < size <= 2_000_000:
                            frame = command(0x82, size)
                            if frame.startswith(b'\xff\xd8') and frame.endswith(b'\xff\xd9'):
                                feed.publish(frame)
                                last_frame = time.monotonic()
                                if first_frame:
                                    logging.info('%s sending %dx%d JPEG', board, width, height)
                                    for line in camera_console().splitlines():
                                        if line.startswith('find sensor'):
                                            logging.info('%s', line)
                                    first_frame = False
                                continue
                        if time.monotonic() - last_frame > 5:
                            raise TimeoutError(f'no JPEG from K230: {camera_console()}')
                        stopped.wait(0.002)
                finally:
                    feed.publish(None)
                    try:
                        command(0x06, 0)
                        command(0x0D, 0, b'\x00\x00')
                    except (OSError, serial.SerialException):
                        pass
        except (OSError, TimeoutError, ValueError) as exc:
            if not stopped.is_set():
                logging.warning('%s; retrying', exc)
                stopped.wait(2)


class CameraHTTP(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(5)

    def do_GET(self):
        if self.path not in ('/stream.mjpg', '/snapshot.jpg'):
            self.send_error(404)
            return
        frame, sequence = self.server.feed.wait(-1)
        if frame is None:
            self.send_error(503, 'Camera unavailable')
            return
        self.send_response(200)
        self.send_header('Cache-Control', 'no-store')
        if self.path == '/snapshot.jpg':
            self.send_header('Content-Type', 'image/jpeg')
            self.send_header('Content-Length', str(len(frame)))
            self.end_headers()
            self.wfile.write(frame)
            return
        self.send_header('Content-Type', 'multipart/x-mixed-replace; boundary=frame')
        self.end_headers()
        try:
            while frame is not None:
                header = f'--frame\r\nContent-Type: image/jpeg\r\nContent-Length: {len(frame)}\r\n\r\n'
                self.wfile.write(header.encode('ascii') + frame + b'\r\n')
                frame, sequence = self.server.feed.wait(sequence)
        except OSError:
            return


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--device', help='override unique CanMV /dev/serial/by-id detection')
    parser.add_argument('--port', type=int, default=8766)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format='%(levelname)s %(message)s')
    script = Path(__file__).with_name('camera.py').read_bytes()
    feed = CameraFeed()
    stopped = Event()

    def stop(_signum, _frame):
        stopped.set()

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    with ThreadingHTTPServer(('127.0.0.1', args.port), CameraHTTP) as http:
        http.feed = feed
        http.timeout = 0.5
        worker = Thread(target=capture, args=(args.device, script, feed, stopped))
        worker.start()
        try:
            while not stopped.is_set():
                http.handle_request()
        finally:
            stopped.set()
            worker.join(15)


if __name__ == '__main__':
    main()
