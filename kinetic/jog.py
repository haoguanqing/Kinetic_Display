"""Calibration jog tool (guide §5 B). Run as

    python -m kinetic.jog --port <Command Port> --channel <0-7> --position <0-7>
                          --start-us <us> --min-us <us> --max-us <us>

Steps one channel in small increments from a typed prompt, so it works the same on macOS and
Windows. It never leaves [--min-us, --max-us]: use the channel's limits from Control Center, or
tighter ones. The current target is re-sent every 100 ms so the Maestro's serial timeout doesn't fire.
Measured endpoints are recorded with `mark` and written into the calibration file with `save`.
"""

import argparse
import re
import threading
from pathlib import Path

from kinetic.calibration import (
    DEFAULT_PATH,
    POSITIONS,
    Calibration,
    CalibrationError,
    PositionCalibration,
    load_calibration,
    save_calibration,
)
from kinetic.engine import is_finite_number
from kinetic.maestro import (
    CHANNELS,
    MAX_PULSE_US,
    RESEND_S,
    MaestroError,
    check_errors,
    is_quarter_us,
    off_failed_message,
    open_maestro,
    packet,
    unexpected_errors,
)

STEPS_US = (1, 5, 10, 25)
DEFAULT_STEP_US = 5
MAX_REPEAT = 100
MARKS = ("retracted", "extended", "mid")

HELP = """Commands:
  + / -        one step up / down          +3 / -3   three steps
  step N       step size in us: 1, 5, 10 or 25
  goto US      absolute target in us (kept within --min-us and --max-us)
  mark retracted MM | mark extended MM | mark mid MM
               record the current target with the height you measured, in mm from the datum
  show         current target, step and marks
  save         write this position's marks into the calibration file
  off / on     turn pulses off / back on at the last target
  quit         turn pulses off and exit (also Ctrl-D, Ctrl-Z Enter on Windows, or Ctrl-C)"""

_STEP_RE = re.compile(r"([+-])(\d*)")


def _us(x):
    return f"{x:g} us"


class _Quit(Exception):
    pass


class Heartbeat:
    """Calls beat() every interval_s on a background thread until the with-block ends.

    A beat that raises stops the heartbeat: the exception is kept in `error`, and on_error(exception)
    is called at once from the heartbeat thread, so the operator hears about it while a prompt waits.
    """

    def __init__(self, beat, interval_s=RESEND_S, *, on_error):
        self._beat = beat
        self._interval_s = interval_s
        self._on_error = on_error
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="jog-heartbeat", daemon=True)
        self.error = None

    def _run(self):
        while not self._stop.wait(self._interval_s):
            try:
                self._beat()
            except Exception as e:
                self.error = e
                self._on_error(e)
                return

    def __enter__(self):
        self._thread.start()
        return self

    def __exit__(self, *exc):
        self._stop.set()
        self._thread.join()


class _Sender:
    """Set Target writes for one channel, shared by the command loop and the heartbeat thread.

    Each write is preceded by a strict Get Errors under the same lock, so an error (a serial timeout
    included) raises MaestroFault before a new target could switch pulses back on.
    """

    def __init__(self, port, channel):
        self._port = port
        self._channel = channel
        self._lock = threading.Lock()
        self.pulse_us = None  # the last target written successfully

    def send(self, pulse_us, *, check=True):
        with self._lock:
            if check:
                check_errors(self._port)
            self._port.write(packet(self._channel, pulse_us))
            self.pulse_us = pulse_us

    def resend(self):
        self.send(self.pulse_us)


class Jog:
    """The jog state and its commands. It writes nothing; main() sends pulse_us whenever it changes."""

    def __init__(self, *, channel, position, start_us, min_us, max_us, calibration, path):
        self.channel = channel
        self.position = position
        self.min_us = min_us
        self.max_us = max_us
        self.target_us = start_us
        self.on = True
        self.step_us = DEFAULT_STEP_US
        self.marks = {}  # "retracted" / "extended" / "mid" -> (us, mm)
        self.calibration = calibration
        self.path = path

    @property
    def pulse_us(self):
        return self.target_us if self.on else 0

    def handle(self, line):
        words = line.split()
        if not words:
            return "Type help for the commands."
        command, rest = words[0].lower(), words[1:]
        step = _STEP_RE.fullmatch(command)
        if step and not rest:
            return self._step(step)
        if command in ("quit", "exit", "q") and not rest:
            raise _Quit
        handlers = {
            "help": (0, lambda: HELP),
            "show": (0, self._show),
            "step": (1, self._set_step),
            "goto": (1, self._goto),
            "mark": (2, self._mark),
            "save": (0, self._save),
            "off": (0, self._off),
            "on": (0, self._on),
        }
        if command not in handlers or len(rest) != handlers[command][0]:
            return f"Unknown command: {line.strip()!r}. Type help for the commands."
        return handlers[command][1](*rest)

    def _need_on(self):
        return None if self.on else "Pulses are off. Type on to resume at " + _us(self.target_us) + "."

    def _move_to(self, us):
        # Round to the quarter-microsecond the Maestro will receive, so a mark records what was sent.
        # Clamp first (a huge number can't be rounded); the limits are whole quarters, so rounding
        # afterwards stays within them.
        target = round(min(max(us, self.min_us), self.max_us) * 4) / 4
        self.target_us = target
        note = ""
        if us < self.min_us:
            note = " (clamped to --min-us)"
        elif us > self.max_us:
            note = " (clamped to --max-us)"
        elif target != us:
            note = " (rounded to 0.25 us)"
        return f"target {_us(target)}{note}"

    def _step(self, match):
        if refused := self._need_on():
            return refused
        count = int(match.group(2)) if match.group(2) else 1
        if not 1 <= count <= MAX_REPEAT:
            return f"Use 1 to {MAX_REPEAT} steps at a time."
        sign = 1 if match.group(1) == "+" else -1
        return self._move_to(self.target_us + sign * count * self.step_us)

    def _set_step(self, value):
        if value not in {str(s) for s in STEPS_US}:
            return "Step must be one of " + ", ".join(map(str, STEPS_US)) + " us."
        self.step_us = int(value)
        return f"step {_us(self.step_us)}"

    def _goto(self, value):
        if refused := self._need_on():
            return refused
        us = _parse_number(value)
        if us is None:
            return "goto needs a number of microseconds."
        return self._move_to(us)

    def _mark(self, kind, value):
        if kind.lower() not in MARKS:
            return "Mark retracted, extended or mid."
        if refused := self._need_on():
            return refused
        mm = _parse_number(value)
        if mm is None:
            return "mark needs the measured height in mm."
        self.marks[kind.lower()] = (self.target_us, mm)
        return f"{kind.lower()}: {_us(self.target_us)} at {mm:g} mm"

    def _show(self):
        state = "on" if self.on else "off"
        marks = "; ".join(f"{k} {_us(us)} at {mm:g} mm" for k, (us, mm) in self.marks.items()) or "none"
        return (
            f"channel {self.channel}, position {self.position}: target {_us(self.target_us)}, "
            f"pulses {state}, step {_us(self.step_us)}, limits {_us(self.min_us)}–{_us(self.max_us)}\n"
            f"marks: {marks}"
        )

    def _off(self):
        self.on = False
        return "Pulses off. The actuator is limp; type on to resume."

    def _on(self):
        self.on = True
        return f"Pulses on at {_us(self.target_us)}."

    def _save(self):
        missing = [k for k in ("retracted", "extended") if k not in self.marks]
        if missing:
            return f"Mark the {' and '.join(missing)} end first."
        fields = {"position": self.position, "channel": self.channel}
        for kind in MARKS:
            if kind in self.marks:
                fields[f"{kind}_us"], fields[f"{kind}_mm"] = self.marks[kind]
        try:
            calibration = self.calibration.with_position(PositionCalibration(**fields))
            save_calibration(self.path, calibration)
        except (CalibrationError, OSError) as e:
            return f"Not saved: {e}"
        self.calibration = calibration
        return f"Saved position {self.position} (channel {self.channel}) to {self.path}."


def _parse_number(text):
    try:
        value = float(text)
    except ValueError:
        return None
    return value if is_finite_number(value) else None


def _run(jog, sender, heartbeat, input_fn, out):
    """The command loop. Returns 0 on a normal exit; any heartbeat failure makes every exit return 1."""
    while True:
        try:
            line = input_fn("> ")
        except (EOFError, KeyboardInterrupt):
            out("")
            break
        if heartbeat.error is not None:
            break  # no more movement; on_error has already told the operator
        try:
            reply = jog.handle(line)
        except _Quit:
            break
        if jog.pulse_us != sender.pulse_us:
            sender.send(jog.pulse_us)
        out(reply)
    return 0 if heartbeat.error is None else 1


def _describe(error):
    if isinstance(error, MaestroError):
        return str(error)
    return f"Serial write failed: {error}."


def _map_conflict(calibration, position, channel):
    """Why this position/channel pair disagrees with the calibration file's channel map, or None."""
    for e in calibration.positions:
        if e.position == position and e.channel != channel:
            return f"position {position} is mapped to channel {e.channel}"
        if e.channel == channel and e.position != position:
            return f"channel {channel} is mapped to position {e.position}"
    return None


def main(argv=None, *, open_port=open_maestro, input_fn=input, out=print, heartbeat=Heartbeat):
    parser = argparse.ArgumentParser(description="Step one Maestro channel to find its calibrated endpoints.")
    parser.add_argument("--port", required=True, help="the Maestro Command Port; see python -m kinetic.ports")
    parser.add_argument("--channel", required=True, type=int, choices=range(CHANNELS), help="Maestro channel")
    parser.add_argument("--position", required=True, type=int, choices=range(POSITIONS), help="left-to-right position")
    parser.add_argument("--start-us", required=True, type=float, help="first target; pick a known-safe pulse")
    parser.add_argument("--min-us", required=True, type=float, help="lowest target, e.g. the Control Center min")
    parser.add_argument("--max-us", required=True, type=float, help="highest target, e.g. the Control Center max")
    parser.add_argument("--calibration", type=Path, default=DEFAULT_PATH, help="calibration file to save into")
    args = parser.parse_args(argv)
    lo, start, hi = args.min_us, args.start_us, args.max_us
    if not all(is_finite_number(us) for us in (lo, start, hi)) or not 0 < lo < hi <= MAX_PULSE_US:
        parser.error(f"Need 0 < --min-us < --max-us <= {MAX_PULSE_US}")
    if not lo <= start <= hi:
        parser.error("--start-us must lie within --min-us and --max-us")
    if not all(is_quarter_us(us) for us in (lo, start, hi)):
        parser.error("--min-us, --start-us and --max-us must be multiples of 0.25 us, as the Maestro takes them")

    try:
        calibration = load_calibration(args.calibration)
    except FileNotFoundError:
        calibration = Calibration()
    except (CalibrationError, OSError) as e:
        parser.exit(1, f"Invalid calibration file {args.calibration}: {e}\n")
    # Check the wiring map before anything moves: jogging the wrong channel moves the wrong actuator.
    if conflict := _map_conflict(calibration, args.position, args.channel):
        parser.error(
            f"{conflict} in {args.calibration}. Check the wiring and --channel/--position; "
            "if the row was rewired, edit or remove those entries in the calibration file first."
        )
    jog = Jog(
        channel=args.channel,
        position=args.position,
        start_us=start,
        min_us=lo,
        max_us=hi,
        calibration=calibration,
        path=args.calibration,
    )

    with open_port(args.port) as port:
        try:
            errors = unexpected_errors(port)
        except MaestroError as e:
            parser.exit(1, f"{e}\n")
        if errors:
            parser.exit(1, f"Maestro reported errors 0x{errors:04x}; investigate before moving.\n")
        sender = _Sender(port, args.channel)

        def heartbeat_failed(error):
            out(f"\n{_describe(error)} Nothing more will move; press Enter to exit.")

        off_sent = False
        try:
            sender.send(jog.pulse_us)
            out(f"Channel {args.channel} (position {args.position}) at {_us(start)}. Type help for the commands.")
            with heartbeat(sender.resend, on_error=heartbeat_failed) as hb:
                code = _run(jog, sender, hb, input_fn, out)
        except (OSError, MaestroError) as e:
            out(_describe(e))
            code = 1
        finally:
            # Disabling pulses removes holding torque, so this is sent even after a fault, without a
            # check. If it fails, say so; any original error still propagates.
            try:
                sender.send(0, check=False)
                off_sent = True
            except OSError as e:
                out(off_failed_message(args.channel, e))
        return code if off_sent else 1


if __name__ == "__main__":
    raise SystemExit(main())
