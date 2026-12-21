import math

import pytest

from kinetic.engine import Engine
from kinetic.protocol import ProtocolError, apply_message, error_message, state_message


def msg(type_, **fields):
    return {"type": type_, "v": 1, **fields}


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
        {"v": 1},  # no type
        {"type": "play"},  # no version
        {"type": "play", "v": 2},
        {"type": "play", "v": True},
        {"type": "dance", "v": 1},
        {"type": "play", "v": 1, "extra": 1},
        {"type": [], "v": 1},  # unhashable type
        {"type": {}, "v": 1},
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
    apply_message(engine, msg("set_effect", effect="wave", params={"speed": 2.0, "cycles_y": 1}))
    assert (engine.speed, engine.cycles_y) == (2.0, 1)
    assert (engine.period, engine.amplitude, engine.offset, engine.cycles_x) == (4.0, 1.0, 0.5, 1.0)


def test_set_effect_wave_switches_back_from_manual():
    engine = started_engine()
    engine.use_manual()
    apply_message(engine, msg("set_effect", effect="wave"))
    assert engine.effect == "wave"


def test_set_effect_manual_holds_the_heights_shown():
    engine = started_engine(rows=1, cols=4, period=4.0)
    apply_message(engine, msg("set_effect", effect="manual"))
    assert engine.effect == "manual"
    assert engine.tick(1.0).heights == pytest.approx((0.5, 1.0, 0.5, 0.0), abs=1e-12)


@pytest.mark.parametrize(
    "params",
    [
        {"speed": 10.5},
        {"speed": -10.5},
        {"period": 0.05},  # below the 0.1 s minimum
        {"period": 601},
        {"amplitude": 1.5},
        {"cycles_x": 17},
        {"cycles_y": -17},
        {"speed": math.nan},
        {"speed": 10**321},  # too large to convert to a float
        {"cycles_x": -(10**321)},
        {"speed": True},
        {"speed": "2"},
        {"colour": 1},  # unknown parameter
        {"amplitude": 0.8, "offset": 0.3},  # would dip below 0
        {"offset": 0.9},  # with the current amplitude 1.0, would rise above 1
    ],
)
def test_set_effect_wave_rejects_invalid_parameters(params):
    assert_rejected_without_change(started_engine(), msg("set_effect", effect="wave", params=params))


@pytest.mark.parametrize(
    "message",
    [
        msg("set_effect", effect="sparkle"),
        msg("set_effect"),
        msg("set_effect", effect="manual", params={"speed": 1.0}),
        msg("set_effect", effect="wave", params=[1, 2]),
    ],
)
def test_set_effect_rejects_invalid_requests(message):
    assert_rejected_without_change(started_engine(), message)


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
    engine = started_engine(rows=1, cols=4, period=4.0)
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
    engine = started_engine(rows=2, cols=3, speed=2.0)
    engine.playing = False
    assert state_message(engine) == {
        "type": "state",
        "v": 1,
        "effect": "wave",
        "playing": False,
        "rows": 2,
        "cols": 3,
        "params": {
            "speed": 2.0,
            "period": 4.0,
            "amplitude": 1.0,
            "offset": 0.5,
            "cycles_x": 1.0,
            "cycles_y": 0.0,
        },
        "limits": {
            "speed": [-10.0, 10.0],
            "period": [0.1, 600.0],
            "amplitude": [0.0, 1.0],
            "offset": [0.0, 1.0],
            "cycles_x": [-16.0, 16.0],
            "cycles_y": [-16.0, 16.0],
        },
        "max_cells": 4096,
        "hardware": "unavailable",
    }


def test_error_message():
    assert error_message("No pixel at row 0, col 9", "set_pixels") == {
        "type": "error",
        "v": 1,
        "message": "No pixel at row 0, col 9",
        "request": "set_pixels",
    }
