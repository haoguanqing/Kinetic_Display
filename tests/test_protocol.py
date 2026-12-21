import math

import pytest

from kinetic.engine import Engine
from kinetic.hardware import HardwareError
from kinetic.protocol import ProtocolError, apply_message, error_message, state_message


def msg(type_, **fields):
    return {"type": type_, "v": 3, **fields}


def started_engine(**kwargs):
    engine = Engine(**kwargs)
    engine.tick(0.0)
    return engine


def assert_rejected_without_change(engine, message):
    before = dict(vars(engine))
    with pytest.raises(ProtocolError):
        apply_message(engine, message)
    assert vars(engine) == before


# --- envelope ----------------------------------------------------------------


@pytest.mark.parametrize(
    "message",
    [
        [],
        "play",
        {"v": 3},  # no type
        {"type": "play"},  # no version
        {"type": "play", "v": 2},  # the old protocol, before hardware control
        {"type": "play", "v": 4},
        {"type": "play", "v": True},
        {"type": "dance", "v": 3},
        {"type": "play", "v": 3, "extra": 1},
        {"type": [], "v": 3},  # unhashable type
        {"type": {}, "v": 3},
    ],
)
def test_rejects_malformed_envelopes(message):
    assert_rejected_without_change(started_engine(), message)


# --- play / pause ------------------------------------------------------------


def test_pause_and_play():
    engine = started_engine()
    apply_message(engine, msg("pause"))
    assert engine.playing is False
    apply_message(engine, msg("play"))
    assert engine.playing is True


# --- set_effect ----------------------------------------------------------------


def test_set_effect_wave_updates_only_the_given_parameters():
    engine = started_engine()
    apply_message(engine, msg("set_effect", effect="wave", params={"travel_speed": 3.0, "direction": 90}))
    assert (engine.travel_speed, engine.direction) == (3.0, 90)
    assert (engine.wavelength, engine.amplitude, engine.offset) == (8.0, 0.5, 0.5)


def test_set_effect_wave_switches_back_from_manual():
    engine = started_engine()
    engine.use_manual()
    apply_message(engine, msg("set_effect", effect="wave"))
    assert engine.effect == "wave"


def test_set_effect_manual_holds_the_heights_shown():
    engine = started_engine(rows=1, cols=4, wavelength=4.0, travel_speed=1.0)
    apply_message(engine, msg("set_effect", effect="manual"))
    assert engine.effect == "manual"
    assert engine.tick(1.0).heights == pytest.approx((0.5, 1.0, 0.5, 0.0), abs=1e-12)


@pytest.mark.parametrize(
    "params",
    [
        {"wavelength": 1.5},  # below 2 heads a wave can't be shown on the heads
        {"wavelength": 1025},
        {"travel_speed": -0.1},  # reverse with direction instead
        {"travel_speed": 20.5},
        {"amplitude": 0.6},
        {"direction": 181},
        {"direction": -181},
        {"travel_speed": math.nan},
        {"travel_speed": 10**321},  # too large to convert to a float
        {"direction": -(10**321)},
        {"travel_speed": True},
        {"travel_speed": "2"},
        {"speed": 1.0},  # old name, now unknown
        {"amplitude": 0.4, "offset": 0.3},  # would dip below 0
        {"offset": 0.9},  # with the current amplitude 0.5, would rise above 1
        {"center": None},  # only the ripple has a centre
    ],
)
def test_set_effect_wave_rejects_invalid_parameters(params):
    assert_rejected_without_change(started_engine(), msg("set_effect", effect="wave", params=params))


@pytest.mark.parametrize(
    "message",
    [
        msg("set_effect", effect="sparkle"),
        msg("set_effect"),
        msg("set_effect", effect="manual", params={"travel_speed": 1.0}),
        msg("set_effect", effect="wave", params=[1, 2]),
    ],
)
def test_set_effect_rejects_invalid_requests(message):
    assert_rejected_without_change(started_engine(), message)


# --- ripple ------------------------------------------------------------------


def test_set_effect_ripple_with_shared_parameters():
    engine = started_engine()
    apply_message(engine, msg("set_effect", effect="ripple", params={"wavelength": 4.0}))
    assert (engine.effect, engine.wavelength, engine.ripple_center) == ("ripple", 4.0, None)


def test_ripple_centre_can_move_to_a_head_and_back_to_the_middle():
    engine = started_engine(rows=4, cols=6)
    apply_message(engine, msg("set_effect", effect="ripple", params={"center": {"row": 1, "col": 5}}))
    assert engine.ripple_center == (1, 5)
    apply_message(engine, msg("set_effect", effect="ripple", params={"center": None}))
    assert engine.ripple_center is None


@pytest.mark.parametrize(
    "center",
    [
        {"row": 4, "col": 0},  # outside a 4-row grid
        {"row": 0, "col": -1},
        {"row": 0},
        {"row": 0, "col": 0, "z": 0},
        {"row": "0", "col": 0},
        {"row": math.nan, "col": 0},
        [0, 0],
    ],
)
def test_ripple_rejects_invalid_centres(center):
    engine = started_engine(rows=4, cols=6)
    assert_rejected_without_change(engine, msg("set_effect", effect="ripple", params={"center": center}))


def test_grid_change_moves_the_ripple_centre_back_to_the_middle():
    engine = started_engine(rows=4, cols=6)
    apply_message(engine, msg("set_effect", effect="ripple", params={"center": {"row": 3, "col": 5}}))
    apply_message(engine, msg("set_grid", rows=2, cols=2))
    assert engine.ripple_center is None


# --- set_grid ------------------------------------------------------------------


def test_set_grid():
    engine = started_engine()
    apply_message(engine, msg("set_grid", rows=16, cols=16))
    frame = engine.tick(0.04)
    assert (frame.rows, frame.cols, len(frame.heights)) == (16, 16, 256)


@pytest.mark.parametrize(
    "fields",
    [dict(rows=0, cols=8), dict(rows=True, cols=8), dict(rows=8.0, cols=8), dict(rows=65, cols=64), dict(rows=8)],
)
def test_set_grid_rejects_invalid_sizes(fields):
    assert_rejected_without_change(started_engine(), msg("set_grid", **fields))


# --- set_pixels ------------------------------------------------------------------


def test_set_pixels_switches_to_manual():
    engine = started_engine(rows=1, cols=4, wavelength=4.0, travel_speed=1.0)
    apply_message(engine, msg("set_pixels", pixels=[{"row": 0, "col": 3, "height": 0.75}]))
    assert engine.effect == "manual"
    assert engine.tick(1.0).heights == pytest.approx((0.5, 1.0, 0.5, 0.75), abs=1e-12)


@pytest.mark.parametrize(
    "pixels",
    [
        [],
        "0,0,1",
        [{"row": 0, "col": 9, "height": 0.5}],
        [{"row": 0, "col": 0, "height": 2}],
        [{"row": 0, "col": 0}],
        [{"row": 0, "col": 0, "height": 0.5, "extra": 1}],
        [[0, 0, 0.5]],
        [{"row": 0, "col": 0, "height": 0.5}, {"row": 0, "col": 0, "height": "high"}],
    ],
)
def test_set_pixels_rejects_invalid_pixels(pixels):
    assert_rejected_without_change(started_engine(), msg("set_pixels", pixels=pixels))


# --- hardware ------------------------------------------------------------------------


class StubHardware:
    """Records the calls protocol makes; raises HardwareError when told to."""

    def __init__(self, state="disconnected", fail=None):
        self.state = state
        self.fail = fail
        self.calls = []

    def _call(self, name, *args):
        self.calls.append((name, *args))
        if self.fail:
            raise HardwareError(self.fail)

    def arm(self, rows, cols):
        self._call("arm", rows, cols)

    def stop(self):
        self._call("stop")

    def disconnect(self):
        self._call("disconnect")

    def play(self):
        self.calls.append(("play",))

    def pause(self):
        self.calls.append(("pause",))

    def status(self):
        return {"available": True, "state": self.state, "error": None, "armed_channels": 0, "simulated": True}


@pytest.mark.parametrize("type_", ["hw_arm", "hw_stop", "hw_disconnect"])
def test_hardware_messages_are_refused_without_hardware(type_):
    engine = started_engine()
    with pytest.raises(ProtocolError, match="--hardware"):
        apply_message(engine, msg(type_))


@pytest.mark.parametrize(
    ("type_", "call"),
    [("hw_arm", ("arm", 1, 8)), ("hw_stop", ("stop",)), ("hw_disconnect", ("disconnect",))],
)
def test_hardware_messages_reach_the_hardware(type_, call):
    hardware = StubHardware()
    apply_message(started_engine(), msg(type_), hardware)
    assert hardware.calls == [call]


def test_arm_passes_the_current_grid():
    hardware = StubHardware()
    apply_message(started_engine(rows=8, cols=8), msg("hw_arm"), hardware)
    assert hardware.calls == [("arm", 8, 8)]


@pytest.mark.parametrize("type_", ["hw_arm", "hw_stop", "hw_disconnect"])
def test_hardware_refusals_are_protocol_errors(type_):
    hardware = StubHardware(fail="Hardware is not armed")
    with pytest.raises(ProtocolError, match="not armed"):
        apply_message(started_engine(), msg(type_), hardware)


@pytest.mark.parametrize("type_", ["hw_arm", "hw_stop", "hw_disconnect"])
def test_hardware_messages_take_no_fields(type_):
    hardware = StubHardware()
    with pytest.raises(ProtocolError):
        apply_message(started_engine(), msg(type_, force=True), hardware)
    assert hardware.calls == []


def test_play_and_pause_reach_the_hardware():
    hardware = StubHardware()
    engine = started_engine()
    apply_message(engine, msg("pause"), hardware)
    assert engine.playing is False
    apply_message(engine, msg("play"), hardware)
    assert engine.playing is True
    assert hardware.calls == [("pause",), ("play",)]


@pytest.mark.parametrize("state", ["arming", "armed", "running", "paused", "stopping", "stopped", "off"])
def test_set_grid_needs_the_hardware_disconnected(state):
    engine = started_engine()
    before = dict(vars(engine))
    with pytest.raises(ProtocolError, match="[Dd]isconnect"):
        apply_message(engine, msg("set_grid", rows=8, cols=8), StubHardware(state=state))
    assert vars(engine) == before


def test_set_grid_with_hardware_disconnected():
    engine = started_engine()
    apply_message(engine, msg("set_grid", rows=8, cols=8), StubHardware(state="disconnected"))
    assert (engine.rows, engine.cols) == (8, 8)


def test_state_message_carries_the_hardware_status():
    engine = started_engine()
    assert state_message(engine, StubHardware(state="armed"))["hardware"] == {
        "available": True,
        "state": "armed",
        "error": None,
        "armed_channels": 0,
        "simulated": True,
    }


# --- server messages ----------------------------------------------------------------------


def test_state_message():
    engine = started_engine(rows=2, cols=3, travel_speed=3.0)
    engine.playing = False
    assert state_message(engine) == {
        "type": "state",
        "v": 3,
        "effect": "wave",
        "playing": False,
        "rows": 2,
        "cols": 3,
        "params": {
            "wavelength": 8.0,
            "travel_speed": 3.0,
            "amplitude": 0.5,
            "offset": 0.5,
            "direction": 0.0,
        },
        "limits": {
            "wavelength": [2.0, 1024.0],
            "travel_speed": [0.0, 20.0],
            "amplitude": [0.0, 0.5],
            "offset": [0.0, 1.0],
            "direction": [-180.0, 180.0],
        },
        "ripple_center": None,
        "max_cells": 4096,
        "hardware": {
            "available": False,
            "state": "unavailable",
            "error": None,
            "armed_channels": 0,
            "simulated": False,
        },
    }


def test_state_message_reports_a_ripple_centre():
    engine = started_engine(rows=4, cols=6)
    engine.ripple_center = (1, 5)
    assert state_message(engine)["ripple_center"] == {"row": 1, "col": 5}


def test_error_message():
    assert error_message("No pixel at row 0, col 9", "set_pixels") == {
        "type": "error",
        "v": 3,
        "message": "No pixel at row 0, col 9",
        "request": "set_pixels",
    }
