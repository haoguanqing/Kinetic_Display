"""Control protocol between the browser and the engine (guide §2).

Every message is a JSON object with "type" and "v". apply_message checks one browser message and
applies it to the engine, or raises ProtocolError and changes nothing. Unknown fields are errors, so
a typo is reported instead of silently ignored.
"""

from kinetic.engine import MAX_CELLS, PROTOCOL_VERSION, check_grid, is_finite_number
from kinetic.hardware import HardwareError

# Parameters of the travelling effects (wave and ripple), with inclusive limits; lengths are in heads.
# A wave shorter than 2 heads can't be shown on the heads. At most 20 heads/s keeps the motion under half a
# cycle per 25 Hz frame even at the 2-head minimum, so it never aliases into backward motion.
PARAM_LIMITS = {
    "wavelength": (2.0, 1024.0),
    "travel_speed": (0.0, 20.0),
    "amplitude": (0.0, 0.5),
    "offset": (0.0, 1.0),
    "direction": (-180.0, 180.0),
}


class ProtocolError(ValueError):
    pass


def _is_int(x):
    return type(x) is int


def _check_fields(obj, required, optional=(), what="message"):
    missing = [k for k in required if k not in obj]
    if missing:
        raise ProtocolError(f"{what} is missing {', '.join(missing)}")
    unknown = sorted(set(obj) - set(required) - set(optional))
    if unknown:
        raise ProtocolError(f"{what} has unknown fields: {', '.join(unknown)}")


def _play(engine, message, hardware):
    _check_fields(message, ("type", "v"))
    engine.playing = True
    if hardware is not None:
        hardware.play()  # armed hardware holds the rest pose until this


def _pause(engine, message, hardware):
    _check_fields(message, ("type", "v"))
    engine.playing = False
    if hardware is not None:
        hardware.pause()


def _set_effect(engine, message, hardware):
    _check_fields(message, ("type", "v", "effect"), ("params",))
    effect = message["effect"]
    if effect == "manual":
        if "params" in message:
            raise ProtocolError("The manual effect takes no params")
        engine.use_manual()
        return
    if effect not in ("wave", "ripple"):
        raise ProtocolError(f"Unknown effect {effect!r}")
    params = message.get("params", {})
    if not isinstance(params, dict):
        raise ProtocolError("params must be an object")
    allowed = (*PARAM_LIMITS, "center") if effect == "ripple" else tuple(PARAM_LIMITS)
    _check_fields(params, (), allowed, what="params")
    numbers = {name: value for name, value in params.items() if name != "center"}
    for name, value in numbers.items():
        low, high = PARAM_LIMITS[name]
        if not is_finite_number(value) or not low <= value <= high:
            raise ProtocolError(f"{name} must be a number from {low} to {high}")
    merged = {name: getattr(engine, name) for name in PARAM_LIMITS} | numbers
    if merged["offset"] - merged["amplitude"] < 0 or merged["offset"] + merged["amplitude"] > 1:
        raise ProtocolError("offset ± amplitude must stay within [0, 1]")
    center = _ripple_center(engine, params["center"]) if "center" in params else engine.ripple_center
    for name, value in numbers.items():
        setattr(engine, name, value)
    engine.ripple_center = center
    engine.effect = effect


def _ripple_center(engine, value):
    """None (the grid's middle) or {"row": r, "col": c} inside the grid, as a (row, col) tuple."""
    if value is None:
        return None
    if not isinstance(value, dict):
        raise ProtocolError("center must be null or an object with row and col")
    _check_fields(value, ("row", "col"), what="center")
    row, col = value["row"], value["col"]
    if not (is_finite_number(row) and is_finite_number(col)):
        raise ProtocolError("center row and col must be numbers")
    if not (0 <= row <= engine.rows - 1 and 0 <= col <= engine.cols - 1):
        raise ProtocolError(f"center must be inside the {engine.rows} x {engine.cols} grid")
    return (row, col)


def _set_grid(engine, message, hardware):
    _check_fields(message, ("type", "v", "rows", "cols"))
    if hardware is not None and hardware.state != "disconnected":
        raise ProtocolError("Stop and disconnect the hardware before changing the grid")
    try:
        check_grid(message["rows"], message["cols"])
    except ValueError as e:
        raise ProtocolError(str(e)) from None
    engine.rows, engine.cols = message["rows"], message["cols"]
    engine.ripple_center = None  # the old centre may not exist on the new grid


def _set_pixels(engine, message, hardware):
    _check_fields(message, ("type", "v", "pixels"))
    pixels = message["pixels"]
    if not isinstance(pixels, list) or not pixels:
        raise ProtocolError("pixels must be a non-empty list")
    targets = []
    for pixel in pixels:
        if not isinstance(pixel, dict):
            raise ProtocolError("Each pixel must be an object with row, col and height")
        _check_fields(pixel, ("row", "col", "height"), what="pixel")
        targets.append((pixel["row"], pixel["col"], pixel["height"]))
    try:
        engine.set_pixels(targets)
    except ValueError as e:
        raise ProtocolError(str(e)) from None


def _hardware_command(command):
    def handler(engine, message, hardware):
        _check_fields(message, ("type", "v"))
        if hardware is None:
            raise ProtocolError(
                "Hardware output is not available: start the server with --hardware --port <port>, or --fake-hardware"
            )
        try:
            if command == "arm":
                hardware.arm(engine.rows, engine.cols)
            else:
                getattr(hardware, command)()
        except HardwareError as e:
            raise ProtocolError(str(e)) from None

    return handler


_HANDLERS = {
    "play": _play,
    "pause": _pause,
    "set_effect": _set_effect,
    "set_grid": _set_grid,
    "set_pixels": _set_pixels,
    "hw_arm": _hardware_command("arm"),
    "hw_stop": _hardware_command("stop"),
    "hw_disconnect": _hardware_command("disconnect"),
}

UNAVAILABLE = {"available": False, "state": "unavailable", "error": None, "armed_channels": 0, "simulated": False}


def apply_message(engine, message, hardware=None):
    """Apply one browser message to the engine and, if the server has one, the hardware output.

    Raises ProtocolError and changes nothing if the message is invalid or refused. A refused hw_arm
    may still record its reason in the hardware status.
    """
    if not isinstance(message, dict):
        raise ProtocolError("A message must be a JSON object")
    version = message.get("v")
    if not _is_int(version) or version != PROTOCOL_VERSION:
        raise ProtocolError(f"Unsupported protocol version {version!r}")
    kind = message.get("type")
    if not isinstance(kind, str) or kind not in _HANDLERS:  # a list or object can't be a dict key
        raise ProtocolError(f"Unknown message type {kind!r}")
    _HANDLERS[kind](engine, message, hardware)


def state_message(engine, hardware=None):
    return {
        "type": "state",
        "v": PROTOCOL_VERSION,
        "effect": engine.effect,
        "playing": engine.playing,
        "rows": engine.rows,
        "cols": engine.cols,
        "params": {name: getattr(engine, name) for name in PARAM_LIMITS},
        "limits": {name: list(bounds) for name, bounds in PARAM_LIMITS.items()},
        "ripple_center": (
            None if engine.ripple_center is None else dict(zip(("row", "col"), engine.ripple_center))
        ),
        "max_cells": MAX_CELLS,
        "hardware": hardware.status() if hardware is not None else dict(UNAVAILABLE),
    }


def error_message(text, request=None):
    return {"type": "error", "v": PROTOCOL_VERSION, "message": text, "request": request}
