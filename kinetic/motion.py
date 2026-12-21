"""Motion limiter and motion config (guide §2).

The limiter sits between the engine and both outputs, so the simulator shows what the hardware is
told. Each pixel has a position and a velocity in heights (0-1). Per tick it:

- while on the target, follows it exactly if that is possible within the speed and acceleration
  limits, so motion that is already within the limits passes through unchanged;
- otherwise moves toward the target, accelerating at most max_accel and braking in time, so a
  stationary target is never overshot. A target that stops suddenly can be overshot by up to
  v^2 / 2a, because the heads cannot stop faster than that;
- treats a target that jumps faster than max_speed (a new effect, a manual change) as a new
  stationary target, which gives the ramp to a new effect's first frame;
- never moves toward 0 or 1 faster than it can stop before reaching it.

A long tick counts as at most MAX_STEP_S, so a stalled event loop cannot turn into a big jump.
"""

import math
from dataclasses import dataclass
from pathlib import Path

from kinetic.engine import Frame, is_finite_number
from kinetic.jsonfile import read_json

MAX_STEP_S = 0.1  # longest time step the limiter acts on
DEFAULT_CONFIG_PATH = Path(__file__).resolve().parent.parent / "config" / "motion.json"
CONFIG_VERSION = 1


SNAP = 1e-6  # heights (0.02 µm over 20 mm): close enough to land on a target at the end of a move


def _stop_speed(distance, accel, dt):
    """The largest speed for this tick that still leaves room to stop within `distance`.

    It uses the continuous stopping distance v^2 / 2a after this tick's move. That is at least what
    braking at `accel` needs over ticks of any length, so braking as hard as allowed always fits,
    even when dt changes from tick to tick.
    """
    if distance <= 0:
        return 0.0
    return accel * (math.sqrt(dt * dt + 2 * distance / accel) - dt)


class Limiter:
    """Speed and acceleration limits per pixel, in heights/s and heights/s^2."""

    def __init__(self, max_speed, max_accel):
        for name, value in (("max_speed", max_speed), ("max_accel", max_accel)):
            if not is_finite_number(value) or value <= 0:
                raise ValueError(f"{name} must be a positive number")
        self.max_speed = max_speed
        self.max_accel = max_accel
        self._grid = None
        self._t = None
        self._pos = self._vel = self._target = None

    @classmethod
    def from_mm(cls, *, max_speed_mm_s, max_accel_mm_s2, travel_mm):
        """Limits in mm, converted to heights over a travel of travel_mm."""
        return cls(max_speed_mm_s / travel_mm, max_accel_mm_s2 / travel_mm)

    def reset(self, heights, rows=None, cols=None):
        """Jump to these heights, at rest.

        With rows and cols, this also sets the grid, so the next frame of that grid ramps from here
        rather than passing through. Without them the heights must fit the current grid.
        """
        heights = list(heights)
        grid = self._grid if rows is None else (rows, cols)
        if grid is None or len(heights) != grid[0] * grid[1]:
            raise ValueError("reset needs heights for the grid")
        self._grid = grid
        self._pos, self._vel, self._target = heights, [0.0] * len(heights), list(heights)

    def settled(self, heights):
        """True if every pixel is exactly at these heights and at rest."""
        return self._pos == list(heights) and not any(self._vel)

    def step(self, target):
        """The limited Frame for this target Frame. dt comes from the frames' t."""
        if self._grid != (target.rows, target.cols):
            # First frame, or a new grid: nothing to ramp from.
            self._grid, self._t = (target.rows, target.cols), target.t
            self.reset(target.heights)
            return target
        if self._t is None:  # reset onto a new grid before any frame of it: no time step yet
            self._t = target.t
        dt = min(target.t - self._t, MAX_STEP_S)
        self._t = target.t
        if dt > 0:
            for i, x in enumerate(target.heights):
                self._pos[i], self._vel[i] = self._step_one(self._pos[i], self._vel[i], x, self._target[i], dt)
        self._target = list(target.heights)
        return Frame(target.seq, target.t, target.rows, target.cols, self._pos)

    def _step_one(self, p, v, x, x_prev, dt):
        V, A = self.max_speed, self.max_accel
        target_v = (x - x_prev) / dt
        if abs(target_v) > V:
            target_v = 0.0  # a jump: a new target to ramp to, not a fast one to chase
        # Allowed speeds this tick: the speed limit, the acceleration limit, and room to stop before
        # either end of travel. Braking as hard as allowed always stays within the last, so lo <= hi.
        lo = max(-V, v - A * dt, -_stop_speed(p, A, dt))
        hi = min(V, v + A * dt, _stop_speed(1.0 - p, A, dt))
        exact = (x - p) / dt
        if p == x_prev and lo <= exact <= hi:
            return x, exact  # on the target already: follow it exactly
        error = x - p
        if abs(error) <= SNAP and abs(exact) <= V and abs(exact - v) <= A * dt:
            # The end of a move: a tiny last step at a tiny speed. The end-of-travel limit is left out
            # because the target lies within [0, 1]; with it, a move to 0 or 1 would creep forever.
            return x, exact
        # Close in relative to the target, assuming it keeps its speed: moving at target_v + w, the gap
        # left after this tick is gap - w * dt, and w must still be able to brake to 0 within it.
        gap = error - target_v * dt
        wanted = target_v + math.copysign(_stop_speed(abs(gap), A, dt), gap)
        new_v = min(max(wanted, lo), hi)
        new_p = p + new_v * dt
        if not 0.0 <= new_p <= 1.0:  # last resort; braking above should prevent it
            return min(max(new_p, 0.0), 1.0), 0.0
        return new_p, new_v


class MotionConfigError(ValueError):
    pass


@dataclass(frozen=True)
class MotionConfig:
    max_speed_mm_s: float
    max_accel_mm_s2: float
    rest_height: float  # where heads sit when switched on and after a stop, 0-1
    arm_stagger_s: float  # time between switching on consecutive channels
    simulated_travel_mm: float  # travel used for the limits when no calibration is loaded

    def __post_init__(self):
        for name in ("max_speed_mm_s", "max_accel_mm_s2", "arm_stagger_s", "simulated_travel_mm"):
            value = getattr(self, name)
            if not is_finite_number(value) or value <= 0:
                raise MotionConfigError(f"{name} must be a positive number")
        if not is_finite_number(self.rest_height) or not 0 <= self.rest_height <= 1:
            raise MotionConfigError("rest_height must be a number from 0 to 1")

    def limiter(self, travel_mm=None):
        return Limiter.from_mm(
            max_speed_mm_s=self.max_speed_mm_s,
            max_accel_mm_s2=self.max_accel_mm_s2,
            travel_mm=self.simulated_travel_mm if travel_mm is None else travel_mm,
        )


def load_motion_config(path=DEFAULT_CONFIG_PATH):
    try:
        obj = read_json(path)
    except ValueError as e:
        raise MotionConfigError(str(e)) from None
    fields = ("max_speed_mm_s", "max_accel_mm_s2", "rest_height", "arm_stagger_s", "simulated_travel_mm")
    if not isinstance(obj, dict) or set(obj) != {"version", *fields}:
        raise MotionConfigError(f"{path} must have exactly the keys version, {', '.join(fields)}")
    if type(obj["version"]) is not int or obj["version"] != CONFIG_VERSION:
        raise MotionConfigError(f"Unsupported motion config version; expected {CONFIG_VERSION}")
    return MotionConfig(**{name: obj[name] for name in fields})
