import math

import pytest

from kinetic.engine import Engine
from kinetic.protocol import ProtocolError, apply_message, error_message, state_message


def msg(type_, **fields):
    return {"type": type_, "v": 2, **fields}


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
        {"v": 2},  # no type
        {"type": "play"},  # no version
        {"type": "play", "v": 1},  # the old protocol, before the wave terms changed
        {"type": "play", "v": 3},
        {"type": "play", "v": True},
        {"type": "dance", "v": 2},
        {"type": "play", "v": 2, "extra": 1},
        {"type": [], "v": 2},  # unhashable type
        {"type": {}, "v": 2},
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


@pytest.mark.parametrize("type_", ["hw_arm", "hw_stop"])
def test_hardware_messages_are_refused_until_hardware_output_exists(type_):
    assert_rejected_without_change(started_engine(), msg(type_))


# --- server messages ----------------------------------------------------------------------


def test_state_message():
    engine = started_engine(rows=2, cols=3, travel_speed=3.0)
    engine.playing = False
    assert state_message(engine) == {
        "type": "state",
        "v": 2,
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
        "hardware": "unavailable",
    }


def test_state_message_reports_a_ripple_centre():
    engine = started_engine(rows=4, cols=6)
    engine.ripple_center = (1, 5)
    assert state_message(engine)["ripple_center"] == {"row": 1, "col": 5}


def test_error_message():
    assert error_message("No pixel at row 0, col 9", "set_pixels") == {
        "type": "error",
        "v": 2,
        "message": "No pixel at row 0, col 9",
        "request": "set_pixels",
    }
