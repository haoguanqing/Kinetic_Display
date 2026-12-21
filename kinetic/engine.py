"""Animation engine: the Frame contract, the wave effect, the phase accumulator and the fixed-rate loop.

See doc/Kinetic_Display_Prototype_EN_revised.md §2. The engine knows nothing about Three.js or the
controller; outputs receive Frames.
"""

import asyncio
import math
import time
from dataclasses import dataclass, field

PROTOCOL_VERSION = 1
MAX_CELLS = 4096  # resource limit, e.g. 64 x 64


def _is_real(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def is_finite_number(x):
    """A real number (not a bool) with a finite float value. Ints too large for a float don't count."""
    if not _is_real(x):
        return False
    try:
        return math.isfinite(x)
    except OverflowError:
        return False


def check_grid(rows, cols):
    if type(rows) is not int or type(cols) is not int or min(rows, cols) < 1:
        raise ValueError("Grid dimensions must be positive integers")
    if rows * cols > MAX_CELLS:
        raise ValueError(f"Grid exceeds {MAX_CELLS} cells")


@dataclass(frozen=True)
class Frame:
    """Desired normalized extension heights for one tick, row-major: index = row * cols + col."""

    seq: int
    t: float
    rows: int
    cols: int
    heights: tuple[float, ...]

    def __post_init__(self):
        if type(self.seq) is not int or self.seq < 0:
            raise ValueError("seq must be a non-negative integer")
        if not is_finite_number(self.t) or self.t < 0:
            raise ValueError("t must be a finite, non-negative number of seconds")
        check_grid(self.rows, self.cols)
        heights = tuple(self.heights)
        if len(heights) != self.rows * self.cols:
            raise ValueError("heights must have exactly rows * cols values")
        if not all(_is_real(h) and 0 <= h <= 1 for h in heights):
            raise ValueError("heights must be numbers in [0, 1]")
        object.__setattr__(self, "heights", heights)

    def to_message(self):
        return {
            "type": "frame",
            "v": PROTOCOL_VERSION,
            "seq": self.seq,
            "t": self.t,
            "rows": self.rows,
            "cols": self.cols,
            "heights": list(self.heights),
        }


def wave_frame(phase, rows, cols, amplitude=1.0, offset=0.5, cycles_x=1.0, cycles_y=0.0):
    """Row-major heights of a traveling sine wave. phase is in cycles."""
    check_grid(rows, cols)
    if not all(map(is_finite_number, (phase, amplitude, offset, cycles_x, cycles_y))):
        raise ValueError("Invalid wave parameters")
    if amplitude < 0 or offset - amplitude / 2 < 0 or offset + amplitude / 2 > 1:
        raise ValueError("Wave must stay within [0, 1]")
    return [
        offset + amplitude / 2 * math.sin(
            2 * math.pi * (cycles_x * col / cols + cycles_y * row / rows - phase)
        )
        for row in range(rows)
        for col in range(cols)
    ]


def advance_phase(phase, dt, speed, period):
    """Advance phase (in cycles) by dt seconds. Changing speed or period between calls never makes it jump."""
    if not all(map(is_finite_number, (phase, dt, speed, period))) or dt < 0 or period <= 0:
        raise ValueError("Invalid phase step")
    step = dt * speed / period
    if not math.isfinite(step):
        raise ValueError("Phase step overflows: period is too small")
    return (phase + step) % 1.0


EFFECTS = ("wave", "manual")


@dataclass
class Engine:
    """Owns the animation state and produces one Frame per tick.

    Effects:
    - "wave": while paused, frames keep coming with the last heights, and parameter changes take
      effect on resume. A grid change while paused produces a fresh frame of the new size.
    - "manual": fixed per-pixel heights. Changes apply at once, even while paused, and the wave's
      phase stands still. A grid change starts the new grid at mid height.

    A tick or a call that raises changes nothing.
    """

    rows: int = 1
    cols: int = 8
    period: float = 4.0
    speed: float = 1.0
    amplitude: float = 1.0
    offset: float = 0.5
    cycles_x: float = 1.0
    cycles_y: float = 0.0
    playing: bool = True
    effect: str = "wave"
    _phase: float = field(default=0.0, init=False, repr=False)
    _seq: int = field(default=0, init=False, repr=False)
    _t: float = field(default=0.0, init=False, repr=False)
    _last: Frame | None = field(default=None, init=False, repr=False)
    _manual: tuple[float, ...] | None = field(default=None, init=False, repr=False)
    _manual_grid: tuple[int, int] | None = field(default=None, init=False, repr=False)

    def _manual_fits(self):
        # Compare the dimensions, not the cell count: 1 x 8 and 2 x 4 both have eight cells.
        return self._manual is not None and self._manual_grid == (self.rows, self.cols)

    def _shown_heights(self):
        """The last frame's heights if it matches the current grid, otherwise mid height everywhere."""
        last = self._last
        if last is not None and (last.rows, last.cols) == (self.rows, self.cols):
            return last.heights
        return (0.5,) * (self.rows * self.cols)

    def _manual_base(self):
        check_grid(self.rows, self.cols)
        if self.effect == "manual" and self._manual_fits():
            return self._manual
        return self._shown_heights()

    def use_manual(self):
        """Switch to manual mode, holding the heights currently shown."""
        self._manual, self._manual_grid = self._manual_base(), (self.rows, self.cols)
        self.effect = "manual"

    def set_pixels(self, pixels):
        """Switch to manual mode and set (row, col, height) targets. Raises ValueError and changes nothing if any is invalid."""
        heights = list(self._manual_base())
        for row, col, height in pixels:
            if type(row) is not int or type(col) is not int or not (0 <= row < self.rows and 0 <= col < self.cols):
                raise ValueError(f"No pixel at row {row!r}, col {col!r}")
            if not (_is_real(height) and 0 <= height <= 1):
                raise ValueError("Pixel heights must be numbers in [0, 1]")
            heights[row * self.cols + col] = height
        self._manual, self._manual_grid = tuple(heights), (self.rows, self.cols)
        self.effect = "manual"

    def tick(self, dt):
        if not is_finite_number(dt) or dt < 0:
            raise ValueError("dt must be a finite, non-negative number of seconds")
        if self.effect not in EFFECTS:
            raise ValueError(f"Unknown effect {self.effect!r}")
        # Compute everything first and commit only once the frame is valid.
        phase, manual, manual_grid = self._phase, self._manual, self._manual_grid
        if self.effect == "manual":
            check_grid(self.rows, self.cols)
            if not self._manual_fits():
                manual, manual_grid = (0.5,) * (self.rows * self.cols), (self.rows, self.cols)
            heights = manual
        else:
            if self.playing:
                phase = advance_phase(phase, dt, self.speed, self.period)
            last = self._last
            if not self.playing and last is not None and (last.rows, last.cols) == (self.rows, self.cols):
                heights = last.heights
            else:
                heights = wave_frame(
                    phase, self.rows, self.cols, self.amplitude, self.offset, self.cycles_x, self.cycles_y
                )
        frame = Frame(self._seq, self._t + dt, self.rows, self.cols, heights)
        self._phase, self._t, self._seq, self._last = phase, frame.t, self._seq + 1, frame
        self._manual, self._manual_grid = manual, manual_grid
        return frame


async def run_loop(engine, emit, rate_hz=25.0, clock=time.monotonic, sleep=asyncio.sleep):
    """Call emit(engine.tick(dt)) at rate_hz until cancelled.

    Tick k is due at start + k / rate_hz, so sleep overshoot does not accumulate. A tick that runs past
    later deadlines skips them instead of running the missed ticks back to back.
    """
    if not is_finite_number(rate_hz) or rate_hz <= 0:
        raise ValueError("rate_hz must be a positive number")
    interval = 1.0 / rate_hz
    start = now = last = clock()  # one read, so the first tick's dt is exactly 0
    k = 0
    while True:
        emit(engine.tick(now - last))
        last = now
        k += 1
        now = clock()
        if start + k * interval < now:
            k = math.floor((now - start) / interval) + 1
        await sleep(max(0.0, start + k * interval - now))
        now = clock()
