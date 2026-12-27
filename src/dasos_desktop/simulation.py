"""Stitch-order playback model. Pure Python: no Qt, so it is tested without a display."""

from __future__ import annotations


class Simulation:
    def __init__(self, total_points: int = 0, speed: float = 60.0) -> None:
        self.total = max(0, int(total_points))
        self.speed = float(speed)
        self.pos = 0.0           # fractional position in the sewing order (points)
        self.playing = False

    def set_total(self, total_points: int) -> None:
        self.total = max(0, int(total_points))
        self.pos = min(self.pos, float(self.total))

    def set_speed(self, points_per_second: float) -> None:
        if points_per_second <= 0:
            raise ValueError("speed must be positive")
        self.speed = float(points_per_second)

    def play(self) -> None:
        if self.total == 0:
            return
        if self.pos >= self.total:
            self.pos = 0.0
        self.playing = True

    def pause(self) -> None:
        self.playing = False

    def reset(self) -> None:
        self.playing = False
        self.pos = 0.0

    def seek(self, index: int) -> None:
        self.pos = float(min(max(0, int(index)), self.total))

    def show_all(self) -> None:
        self.playing = False
        self.pos = float(self.total)

    def advance(self, dt: float) -> bool:
        """Advance by dt seconds. Returns True while the playhead moved."""
        if not self.playing:
            return False
        dt = max(0.0, min(dt, 0.25))   # ignore long stalls (window drag, breakpoints)
        self.pos += self.speed * dt
        if self.pos >= self.total:
            self.pos = float(self.total)
            self.playing = False
        return True

    @property
    def index(self) -> int:
        """Number of sewing points that are visible."""
        return min(int(self.pos), self.total)
