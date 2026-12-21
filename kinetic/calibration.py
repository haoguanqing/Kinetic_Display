"""Calibration data: per-position endpoints, the channel map, the shared range and height -> mm -> us.

See guide §5-6. The committed file is calibration/calibration.json (UTF-8 JSON):

    {
      "version": 1,
      "positions": [
        {"position": 0, "channel": 0,
         "retracted_us": 1180.0, "extended_us": 1820.0,
         "retracted_mm": 12.0, "extended_mm": 31.5,
         "mid_us": 1500.0, "mid_mm": 21.9}
      ],
      "shared_range_mm": null
    }

- position: left-to-right index in the row, 0-7. channel: the Maestro channel it is wired to, 0-7.
- Pulses are in us and must be whole quarter-microseconds (multiples of 0.25), as the Maestro takes them.
- mm are measured from one common datum, so extended_mm must be above retracted_mm. The pulse pair
  may run either way: the extended pulse can be numerically smaller.
- mid_us / mid_mm are an optional mid-travel linearity check; give both or neither.
- shared_range_mm is derived: [highest retracted mm, lowest extended mm] once all eight positions
  are present, null before. The loader recomputes it and rejects a file that disagrees.
"""

import json
from dataclasses import dataclass, field, replace
from pathlib import Path

from kinetic.engine import is_finite_number
from kinetic.maestro import CHANNELS, MAX_PULSE_US, is_quarter_us

VERSION = 1
POSITIONS = 8
DEFAULT_PATH = Path(__file__).resolve().parent.parent / "calibration" / "calibration.json"

_REQUIRED = ("position", "channel", "retracted_us", "extended_us", "retracted_mm", "extended_mm")
_OPTIONAL = ("mid_us", "mid_mm")


class CalibrationError(ValueError):
    pass


def height_to_mm(height, shared_lo_mm, shared_hi_mm):
    if not is_finite_number(height) or not 0 <= height <= 1:
        raise ValueError("Invalid height")
    return (1 - height) * shared_lo_mm + height * shared_hi_mm


def mm_to_us(mm, retracted_mm, extended_mm, retracted_us, extended_us):
    f = (mm - retracted_mm) / (extended_mm - retracted_mm)
    if not 0 <= f <= 1:
        raise ValueError("Target outside this channel's calibrated range")
    return (1 - f) * retracted_us + f * extended_us


def _between(x, a, b):
    return min(a, b) < x < max(a, b)


@dataclass(frozen=True)
class PositionCalibration:
    position: int
    channel: int
    retracted_us: float
    extended_us: float
    retracted_mm: float
    extended_mm: float
    mid_us: float | None = None
    mid_mm: float | None = None

    def __post_init__(self):
        for name in ("position", "channel"):
            value = getattr(self, name)
            if type(value) is not int or not 0 <= value < CHANNELS:
                raise CalibrationError(f"{name} must be an integer 0–7")
        where = f"position {self.position}"
        numbers = ["retracted_us", "extended_us", "retracted_mm", "extended_mm"]
        if (self.mid_us is None) != (self.mid_mm is None):
            raise CalibrationError(f"{where}: give both mid_us and mid_mm, or neither")
        if self.mid_us is not None:
            numbers += ["mid_us", "mid_mm"]
        for name in numbers:
            if not is_finite_number(getattr(self, name)):
                raise CalibrationError(f"{where}: {name} must be a finite number")
        for name in numbers:
            if name.endswith("_us") and not 0 < getattr(self, name) <= MAX_PULSE_US:
                raise CalibrationError(f"{where}: {name} must be above 0 and at most {MAX_PULSE_US} us")
            # The Maestro takes quarter-microseconds. Whole quarters mean the file holds exactly what is
            # sent, so distinct pulses here stay distinct, and nonzero, on the wire.
            if name.endswith("_us") and not is_quarter_us(getattr(self, name)):
                raise CalibrationError(f"{where}: {name} must be a multiple of 0.25 us")
        if self.retracted_us == self.extended_us:
            raise CalibrationError(f"{where}: retracted and extended pulses must differ")
        if not self.extended_mm > self.retracted_mm:
            raise CalibrationError(f"{where}: extended_mm must be above retracted_mm")
        if self.mid_us is not None:
            if not _between(self.mid_us, self.retracted_us, self.extended_us):
                raise CalibrationError(f"{where}: mid_us must lie between the endpoint pulses")
            if not _between(self.mid_mm, self.retracted_mm, self.extended_mm):
                raise CalibrationError(f"{where}: mid_mm must lie between the endpoint heights")

    def mm_to_us(self, mm):
        return mm_to_us(mm, self.retracted_mm, self.extended_mm, self.retracted_us, self.extended_us)


@dataclass(frozen=True)
class Calibration:
    positions: tuple[PositionCalibration, ...] = ()  # sorted by position
    shared_range_mm: tuple[float, float] | None = field(init=False)

    def __post_init__(self):
        entries = tuple(sorted(self.positions, key=lambda e: e.position))
        for kind in ("position", "channel"):
            seen = set()
            for e in entries:
                value = getattr(e, kind)
                if value in seen:
                    raise CalibrationError(f"{kind} {value} appears more than once")
                seen.add(value)
        object.__setattr__(self, "positions", entries)
        shared = None
        if self.complete:
            shared = (max(e.retracted_mm for e in entries), min(e.extended_mm for e in entries))
            if not shared[0] < shared[1]:
                raise CalibrationError("The positions' measured ranges don't overlap: no shared range")
        object.__setattr__(self, "shared_range_mm", shared)

    @property
    def complete(self):
        return len(self.positions) == POSITIONS

    def with_position(self, entry):
        """A copy with this position's entry added or replaced."""
        others = [e for e in self.positions if e.position != entry.position]
        return replace(self, positions=tuple(others) + (entry,))

    def targets_us(self, heights):
        """Pulses in channel order 0-7 for normalized heights given left to right."""
        if not self.complete:
            raise CalibrationError("All eight positions must be calibrated first")
        if len(heights) != POSITIONS:
            raise ValueError(f"Expected {POSITIONS} heights")
        lo, hi = self.shared_range_mm
        out = [0.0] * CHANNELS
        for e, height in zip(self.positions, heights, strict=True):
            out[e.channel] = e.mm_to_us(height_to_mm(height, lo, hi))
        return tuple(out)


def _check_keys(obj, required, optional, what):
    if not isinstance(obj, dict):
        raise CalibrationError(f"{what} must be an object")
    keys = set(obj)
    missing = [k for k in required if k not in keys]
    unknown = sorted(keys - set(required) - set(optional))
    if missing:
        raise CalibrationError(f"{what} is missing {', '.join(missing)}")
    if unknown:
        raise CalibrationError(f"{what} has unknown keys {', '.join(map(str, unknown))}")


def parse_calibration(obj):
    _check_keys(obj, ("version", "positions", "shared_range_mm"), (), "calibration")
    if type(obj["version"]) is not int or obj["version"] != VERSION:
        raise CalibrationError(f"Unsupported calibration version; expected {VERSION}")
    if not isinstance(obj["positions"], list):
        raise CalibrationError("positions must be a list")
    entries = []
    for i, item in enumerate(obj["positions"]):
        _check_keys(item, _REQUIRED, _OPTIONAL, f"positions[{i}]")
        entries.append(PositionCalibration(**item))
    cal = Calibration(tuple(entries))
    stored = obj["shared_range_mm"]
    if cal.shared_range_mm is None:
        if stored is not None:
            raise CalibrationError("shared_range_mm must be null until all eight positions are calibrated")
    elif not isinstance(stored, list) or tuple(stored) != cal.shared_range_mm:
        lo, hi = cal.shared_range_mm
        raise CalibrationError(f"shared_range_mm must be [{lo}, {hi}], the overlap of the measured ranges")
    return cal


def to_json_obj(cal):
    positions = []
    for e in cal.positions:
        item = {k: getattr(e, k) for k in _REQUIRED}
        if e.mid_us is not None:
            item.update(mid_us=e.mid_us, mid_mm=e.mid_mm)
        positions.append(item)
    shared = list(cal.shared_range_mm) if cal.shared_range_mm is not None else None
    return {"version": VERSION, "positions": positions, "shared_range_mm": shared}


def _no_duplicate_keys(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError(f"duplicate key {key!r}")
        obj[key] = value
    return obj


def load_calibration(path):
    """Load and validate a calibration file. A missing file raises FileNotFoundError."""
    raw = Path(path).read_bytes()
    try:
        obj = json.loads(raw.decode("utf-8"), object_pairs_hook=_no_duplicate_keys)
    except (ValueError, RecursionError) as e:  # UnicodeDecodeError and JSONDecodeError are ValueErrors
        raise CalibrationError(f"{path} is not valid UTF-8 JSON: {e}") from None
    return parse_calibration(obj)


def save_calibration(path, cal):
    """Write the file with LF line endings, replacing any old one only once the new one is complete."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(to_json_obj(cal), indent=2) + "\n", encoding="utf-8", newline="\n")
    tmp.replace(path)
