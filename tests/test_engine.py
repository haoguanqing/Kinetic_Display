import math

import pytest

from kinetic.engine import Engine, Frame, advance_phase, wave_frame


# --- wave_frame ------------------------------------------------------------


@pytest.mark.parametrize(
    ("rows", "cols", "want_len"),
    [(1, 1, 1), (1, 8, 8), (8, 8, 64), (16, 16, 256), (3, 5, 15)],
)
def test_wave_has_one_height_per_cell_and_stays_in_range(rows, cols, want_len):
    for k in range(200):
        heights = wave_frame(k / 199, rows, cols, cycles_x=1.3, cycles_y=0.7)
        assert len(heights) == want_len
        assert all(0.0 <= h <= 1.0 for h in heights)


def test_wave_is_row_major():
    # Wave runs down the rows only, so every row is constant.
    heights = wave_frame(0.0, 4, 2, cycles_x=0.0, cycles_y=1.0)
    assert heights == pytest.approx([0.5, 0.5, 1.0, 1.0, 0.5, 0.5, 0.0, 0.0], abs=1e-12)


def test_wave_travels_toward_higher_columns():
    assert wave_frame(0.0, 1, 4) == pytest.approx([0.5, 1.0, 0.5, 0.0], abs=1e-12)
    # A quarter cycle later the peak has moved from column 1 to column 2.
    assert wave_frame(0.25, 1, 4) == pytest.approx([0.0, 0.5, 1.0, 0.5], abs=1e-12)


def test_wave_amplitude_and_offset():
    heights = wave_frame(0.0, 1, 4, amplitude=0.4, offset=0.3)
    assert heights == pytest.approx([0.3, 0.5, 0.3, 0.1], abs=1e-12)


@pytest.mark.parametrize(
    "kwargs",
    [
        dict(rows=0),
        dict(rows=True),
        dict(cols=8.0),
        dict(phase=math.nan),
        dict(amplitude=math.inf),
        dict(amplitude=-0.1),
        dict(amplitude=0.8, offset=0.3),  # would dip below 0
        dict(amplitude=0.8, offset=0.7),  # would rise above 1
        dict(amplitude=True),
        dict(offset="0.5"),
    ],
)
def test_wave_rejects_invalid_parameters(kwargs):
    args = dict(phase=0.0, rows=1, cols=8) | kwargs
    with pytest.raises(ValueError):
        wave_frame(**args)


# --- Frame -----------------------------------------------------------------


def test_frame_message_matches_protocol():
    frame = Frame(seq=3, t=0.12, rows=1, cols=2, heights=[0.25, 1])
    assert frame.to_message() == {
        "type": "frame",
        "v": 1,
        "seq": 3,
        "t": 0.12,
        "rows": 1,
        "cols": 2,
        "heights": [0.25, 1],
    }


def test_frame_accepts_largest_allowed_grid():
    Frame(seq=0, t=0.0, rows=64, cols=64, heights=[0.5] * 4096)


def test_frame_is_unaffected_by_later_changes_to_its_input():
    heights = [0.5] * 8
    frame = Frame(seq=0, t=0.0, rows=1, cols=8, heights=heights)
    heights[0] = 1.0
    assert frame.heights[0] == 0.5


@pytest.mark.parametrize(
    "kwargs",
    [
        dict(heights=[0.5] * 7),  # mismatched length
        dict(heights=[0.5] * 7 + [math.nan]),
        dict(heights=[0.5] * 7 + [1.1]),
        dict(heights=[0.5] * 7 + [-0.1]),
        dict(heights=[0.5] * 7 + ["0.5"]),
        dict(heights=[0.5] * 7 + [True]),
        dict(rows=0, heights=[]),
        dict(cols=True, rows=8, heights=[0.5] * 8),
        dict(rows=65, cols=64, heights=[0.5] * 4160),  # over the cell limit
        dict(seq=-1),
        dict(t=math.nan),
        dict(t=-0.04),
    ],
)
def test_frame_rejects_invalid_contents(kwargs):
    args = dict(seq=0, t=0.0, rows=1, cols=8, heights=[0.5] * 8) | kwargs
    with pytest.raises(ValueError):
        Frame(**args)


# --- advance_phase -----------------------------------------------------------


@pytest.mark.parametrize(
    ("phase", "dt", "speed", "period", "want"),
    [
        (0.0, 1.0, 1.0, 4.0, 0.25),
        (0.75, 0.5, 1.0, 1.0, 0.25),  # wraps past 1
        (0.25, 0.5, -1.0, 1.0, 0.75),  # negative speed runs backwards
        (0.5, 0.0, 1.0, 4.0, 0.5),
    ],
)
def test_advance_phase(phase, dt, speed, period, want):
    assert advance_phase(phase, dt, speed, period) == pytest.approx(want, abs=1e-12)


@pytest.mark.parametrize(
    "kwargs",
    [
        dict(dt=-0.01),
        dict(dt=math.nan),
        dict(dt=True),
        dict(period=0.0),
        dict(speed=math.inf),
        dict(dt=1.0, period=1e-310),  # finite inputs, but the step overflows to inf
    ],
)
def test_advance_phase_rejects_invalid_input(kwargs):
    args = dict(phase=0.0, dt=0.04, speed=1.0, period=4.0) | kwargs
    with pytest.raises(ValueError):
        advance_phase(**args)


# --- Engine ------------------------------------------------------------------


def test_engine_first_frame_matches_guide_example():
    message = Engine().tick(0.0).to_message()
    assert message["seq"] == 0
    assert message["t"] == 0.0
    assert (message["rows"], message["cols"]) == (1, 8)
    assert message["heights"] == pytest.approx(
        [0.5, 0.853553, 1.0, 0.853553, 0.5, 0.146447, 0.0, 0.146447], abs=1e-6
    )


def test_engine_speed_change_continues_from_current_phase():
    engine = Engine(rows=1, cols=4, period=4.0)
    engine.tick(0.0)
    assert engine.tick(1.0).heights == pytest.approx((0.0, 0.5, 1.0, 0.5), abs=1e-12)
    engine.speed = 2.0
    # Phase 0.25 + 1 s * 2 / 4 s = 0.75. Recomputing from the clock (2 s * 2 / 4 s = 1.0)
    # would jump to [0.5, 1, 0.5, 0] instead.
    assert engine.tick(1.0).heights == pytest.approx((1.0, 0.5, 0.0, 0.5), abs=1e-12)


def test_engine_period_change_continues_from_current_phase():
    engine = Engine(rows=1, cols=4, period=4.0)
    engine.tick(0.0)
    engine.tick(1.0)
    engine.period = 2.0
    # Phase 0.25 + 1 s / 2 s = 0.75. Recomputing from the clock (2 s / 2 s = 1.0)
    # would jump to [0.5, 1, 0.5, 0] instead.
    assert engine.tick(1.0).heights == pytest.approx((1.0, 0.5, 0.0, 0.5), abs=1e-12)


def test_engine_pause_holds_heights_but_keeps_sending_frames():
    engine = Engine(rows=1, cols=4, period=4.0)
    first = engine.tick(0.0)
    engine.playing = False
    paused = engine.tick(1.0)
    assert paused.heights == first.heights
    assert (paused.seq, paused.t) == (1, 1.0)
    engine.playing = True
    resumed = engine.tick(1.0)
    assert resumed.heights == pytest.approx((0.0, 0.5, 1.0, 0.5), abs=1e-12)
    assert (resumed.seq, resumed.t) == (2, 2.0)


def test_engine_pause_holds_heights_when_parameters_change():
    engine = Engine(rows=1, cols=4, period=4.0)
    first = engine.tick(0.0)
    engine.playing = False
    engine.amplitude = 0.0
    engine.cycles_x = 2.0
    assert engine.tick(0.04).heights == first.heights
    # The new parameters take effect on resume.
    engine.playing = True
    assert engine.tick(0.0).heights == pytest.approx((0.5, 0.5, 0.5, 0.5), abs=1e-12)


def test_engine_grid_change_while_paused_gives_frame_of_new_size():
    engine = Engine(rows=1, cols=4, period=4.0)
    engine.tick(0.0)
    engine.playing = False
    engine.rows, engine.cols = 2, 2
    frame = engine.tick(0.04)
    assert (frame.rows, frame.cols) == (2, 2)
    assert frame.heights == pytest.approx((0.5, 0.5, 0.5, 0.5), abs=1e-12)


def test_engine_failed_tick_leaves_state_unchanged():
    engine = Engine(rows=1, cols=4, period=4.0)
    engine.tick(0.0)
    engine.amplitude = 2.0  # the wave would leave [0, 1]
    with pytest.raises(ValueError):
        engine.tick(1.0)
    engine.amplitude = 1.0
    frame = engine.tick(1.0)
    # Only this tick advanced phase, time and sequence: phase 0.25, not 0.5.
    assert frame.heights == pytest.approx((0.0, 0.5, 1.0, 0.5), abs=1e-12)
    assert (frame.seq, frame.t) == (1, 1.0)


def test_engine_recovers_after_period_too_small_to_step():
    engine = Engine(rows=1, cols=4, period=4.0)
    engine.tick(0.0)
    engine.period = 1e-310
    with pytest.raises(ValueError):
        engine.tick(1.0)
    engine.period = 4.0
    assert engine.tick(1.0).heights == pytest.approx((0.0, 0.5, 1.0, 0.5), abs=1e-12)


@pytest.mark.parametrize(
    "dt", [-0.04, math.nan, math.inf, True, pytest.param(10**400, id="int too large for a float")]
)
def test_engine_rejects_invalid_time_step(dt):
    with pytest.raises(ValueError):
        Engine().tick(dt)


def test_engine_rejects_unknown_effect_and_keeps_state():
    engine = Engine(rows=1, cols=4, period=4.0)
    engine.tick(0.0)
    engine.effect = "sparkle"
    with pytest.raises(ValueError):
        engine.tick(1.0)
    engine.effect = "wave"
    assert engine.tick(1.0).heights == pytest.approx((0.0, 0.5, 1.0, 0.5), abs=1e-12)


# --- Manual mode -------------------------------------------------------------


def test_set_pixels_switches_to_manual_starting_from_the_heights_shown():
    engine = Engine(rows=1, cols=4, period=4.0)
    engine.tick(0.0)  # [0.5, 1.0, 0.5, 0.0]
    engine.set_pixels([(0, 3, 0.75)])
    assert engine.effect == "manual"
    assert engine.tick(1.0).heights == pytest.approx((0.5, 1.0, 0.5, 0.75), abs=1e-12)


def test_manual_heights_stay_put_as_time_passes():
    engine = Engine(rows=1, cols=2)
    engine.tick(0.0)
    engine.set_pixels([(0, 0, 0.2), (0, 1, 0.9)])
    assert [engine.tick(1.0).heights for _ in range(3)] == [(0.2, 0.9)] * 3


def test_set_pixels_takes_effect_while_paused():
    engine = Engine(rows=1, cols=2)
    engine.tick(0.0)
    engine.playing = False
    engine.set_pixels([(0, 1, 0.1)])
    assert engine.tick(0.04).heights[1] == 0.1


def test_set_pixels_index_is_row_major():
    engine = Engine(rows=2, cols=3)
    engine.tick(0.0)
    engine.set_pixels([(1, 0, 0.0)])
    assert engine.tick(0.0).heights[3] == 0.0


def test_use_manual_holds_the_heights_shown():
    engine = Engine(rows=1, cols=4, period=4.0)
    engine.tick(0.0)
    engine.use_manual()
    # A playing wave would have moved a quarter cycle.
    assert engine.tick(1.0).heights == pytest.approx((0.5, 1.0, 0.5, 0.0), abs=1e-12)


def test_wave_resumes_at_the_phase_it_left_off():
    engine = Engine(rows=1, cols=4, period=4.0)
    engine.tick(0.0)
    engine.tick(1.0)  # phase 0.25
    engine.use_manual()
    engine.tick(2.0)
    engine.effect = "wave"
    assert engine.tick(0.0).heights == pytest.approx((0.0, 0.5, 1.0, 0.5), abs=1e-12)


def test_grid_change_in_manual_mode_starts_new_grid_at_mid_height():
    engine = Engine(rows=1, cols=2)
    engine.tick(0.0)
    engine.set_pixels([(0, 0, 1.0)])
    engine.rows, engine.cols = 2, 3
    frame = engine.tick(0.04)
    assert (frame.rows, frame.cols, frame.heights) == (2, 3, (0.5,) * 6)


def test_reshaping_to_the_same_cell_count_starts_manual_grid_at_mid_height():
    engine = Engine(rows=1, cols=8)
    engine.tick(0.0)
    engine.set_pixels([(0, 6, 1.0)])
    # 2 x 4 has the same 8 cells; the old target at (0, 6) must not reappear at (1, 2).
    engine.rows, engine.cols = 2, 4
    assert engine.tick(0.04).heights == (0.5,) * 8


def test_set_pixels_after_reshaping_does_not_reuse_old_targets():
    engine = Engine(rows=1, cols=8)
    engine.tick(0.0)
    engine.set_pixels([(0, 6, 1.0)])
    engine.rows, engine.cols = 2, 4
    engine.set_pixels([(0, 0, 0.2)])
    assert engine.tick(0.0).heights == (0.2,) + (0.5,) * 7


@pytest.mark.parametrize(
    "pixel",
    [(1, 0, 0.5), (0, 2, 0.5), (-1, 0, 0.5), (True, 0, 0.5), (0, 0, 1.2), (0, 0, math.nan), (0, 0, "0.5")],
)
def test_set_pixels_rejects_invalid_entries_and_changes_nothing(pixel):
    engine = Engine(rows=1, cols=2)
    first = engine.tick(0.0)
    with pytest.raises(ValueError):
        engine.set_pixels([(0, 0, 0.9), pixel])
    assert engine.effect == "wave"
    assert engine.tick(0.0).heights == first.heights
