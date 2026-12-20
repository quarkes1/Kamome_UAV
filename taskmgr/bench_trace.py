"""Read-only bench diagnostics from the existing MAVLink receiver."""


class BenchTrace:
    def __init__(self):
        self.previous = {}
        self.last_pwm = None

    def sample(self, now, key, msg):
        if key == 'SERVO_OUTPUT_RAW' and msg.port == 0:
            pwm = tuple(getattr(msg, f'servo{i}_raw') for i in range(5, 9))
            # Preserve single-frame drops across lock, startup and idle bands.
            state = tuple(sum(v >= t for t in (1001, 1125, 1150, 1200)) for v in pwm)
            gap = None if self.last_pwm is None else now - self.last_pwm
            self.last_pwm = now
            detail = f'PWM={pwm} fc_us={msg.time_usec}'
            if gap is not None and gap > .2:
                detail += f' rx_gap={gap:.3f}s'
                self.previous.pop(key, None)
        elif key == 'RC_CHANNELS':
            raw = tuple(getattr(msg, f'chan{i}_raw') for i in (3, 5, 6, 7, 8, 9))
            state = tuple((v >= 1100, v > 1900) for v in raw)
            detail = f'THR/SA/SB/SC/SD/SE={raw} fc_ms={msg.time_boot_ms}'
        elif key == 'HEARTBEAT':
            state = (msg.custom_mode >> 16, bool(msg.base_mode & 128), msg.system_status)
            detail = f'mode={state[0]} armed={state[1]} status={state[2]}'
        else:
            return
        if self.previous.get(key) != state:
            self.previous[key] = state
            return f'BENCH rx={now:.3f} {detail}'


def cancelled_before_ack(edge, controller, on_ground, permit, sd_pwm):
    """Only a valid low switch on the ground cancels a pending bench handoff."""
    return (edge is not None and controller is None and on_ground and permit
            and 800 <= sd_pwm < 1100)
