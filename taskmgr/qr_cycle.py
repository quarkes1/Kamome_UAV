"""Ground timing and one-shot command sequencing for a two-leg mission."""
from dataclasses import dataclass

COMMAND = 31010
QUERY = 0
AUTHORIZE = 1
REARM = 2


@dataclass
class GroundRestart:
    locked_at: float
    prime_at: float | None = None
    requested_at: float | None = None

    def update(self, now, *, allowed, armed, offboard, baseline_ready):
        if not allowed or now - self.locked_at > 9:
            return 'abort'
        if armed:
            if self.requested_at is None or not offboard:
                return 'abort'
            return 'start'
        if self.prime_at is None:
            self.prime_at = now
        if now - self.locked_at < 2:
            return 'dwell'
        if self.requested_at is not None:
            return 'abort' if now - self.requested_at > 2 else 'prime'
        if now - self.prime_at >= 2 and offboard and baseline_ready:
            self.requested_at = now
            return 'request'
        return 'prime'
