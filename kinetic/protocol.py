"""Control protocol between the browser and the engine (guide §2).

Every message is a JSON object with "type" and "v". apply_message checks one browser message and
applies it to the engine, or raises ProtocolError and changes nothing. Unknown fields are errors, so
a typo is reported instead of silently ignored.
"""

from kinetic.engine import MAX_CELLS, PROTOCOL_VERSION, check_grid, is_finite_number

# Wave parameters the browser may set, with inclusive limits. The 0.1 s minimum period also keeps
# the phase step finite.
PARAM_LIMITS = {
    "speed": (-10.0, 10.0),
    "period": (0.1, 600.0),
    "amplitude": (0.0, 1.0),
    "offset": (0.0, 1.0),
    "cycles_x": (-16.0, 16.0),
    "cycles_y": (-16.0, 16.0),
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


def _play(engine, message):
    _check_fields(message, ("type", "v"))
    engine.playing = True


def _pause(engine, message):
    _check_fields(message, ("type", "v"))
    engine.playing = False


def _set_effect(engine, message):
    _check_fields(message, ("type", "v", "effect"), ("params",))
    effect = message["effect"]
    if effect == "manual":
        if "params" in message:
            raise ProtocolError("The manual effect takes no params")
        engine.use_manual()
        return
    if effect != "wave":
        raise ProtocolError(f"Unknown effect {effect!r}")
    params = message.get("params", {})
    if not isinstance(params, dict):
        raise ProtocolError("params must be an object")
    _check_fields(params, (), PARAM_LIMITS, what="params")
    for name, value in params.items():
        low, high = PARAM_LIMITS[name]
        if not is_finite_number(value) or not low <= value <= high:
            raise ProtocolError(f"{name} must be a number from {low} to {high}")
    merged = {name: getattr(engine, name) for name in PARAM_LIMITS} | params
    if merged["offset"] - merged["amplitude"] / 2 < 0 or merged["offset"] + merged["amplitude"] / 2 > 1:
        raise ProtocolError("offset ± amplitude / 2 must stay within [0, 1]")
    for name, value in params.items():
        setattr(engine, name, value)
    engine.effect = "wave"


def _set_grid(engine, message):
    _check_fields(message, ("type", "v", "rows", "cols"))
    try:
        check_grid(message["rows"], message["cols"])
    except ValueError as e:
        raise ProtocolError(str(e)) from None
    engine.rows, engine.cols = message["rows"], message["cols"]


def _set_pixels(engine, message):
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


def _hardware(engine, message):
    raise ProtocolError("Hardware output is not available in this version")


_HANDLERS = {
    "play": _play,
    "pause": _pause,
    "set_effect": _set_effect,
    "set_grid": _set_grid,
    "set_pixels": _set_pixels,
    "hw_arm": _hardware,
    "hw_stop": _hardware,
}


def apply_message(engine, message):
    """Apply one browser message to the engine. Raises ProtocolError and changes nothing if it is invalid."""
    if not isinstance(message, dict):
        raise ProtocolError("A message must be a JSON object")
    version = message.get("v")
    if not _is_int(version) or version != PROTOCOL_VERSION:
        raise ProtocolError(f"Unsupported protocol version {version!r}")
    kind = message.get("type")
    if not isinstance(kind, str) or kind not in _HANDLERS:  # a list or object can't be a dict key
        raise ProtocolError(f"Unknown message type {kind!r}")
    _HANDLERS[kind](engine, message)


def state_message(engine):
    return {
        "type": "state",
        "v": PROTOCOL_VERSION,
        "effect": engine.effect,
        "playing": engine.playing,
        "rows": engine.rows,
        "cols": engine.cols,
        "params": {name: getattr(engine, name) for name in PARAM_LIMITS},
        "limits": {name: list(bounds) for name, bounds in PARAM_LIMITS.items()},
        "max_cells": MAX_CELLS,
        "hardware": "unavailable",
    }


def error_message(text, request=None):
    return {"type": "error", "v": PROTOCOL_VERSION, "message": text, "request": request}
