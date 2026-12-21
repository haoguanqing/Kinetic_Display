import math

import pytest

from kinetic.engine import Engine, Frame, advance_phase, ripple_frame, wave_frame

# One cycle across eight heads, as in the guide's example frame.
EXAMPLE = [0.5, 0.853553, 1.0, 0.853553, 0.5, 0.146447, 0.0, 0.146447]


def four_head_wave(**kwargs):
    """1 x 4 grid, wavelength 4 heads, travel speed 1 head/s: one cycle across the row, 4 s period."""
    return Engine(rows=1, cols=4, wavelength=4.0, travel_speed=1.0, **kwargs)


# --- wave_frame ------------------------------------------------------------


@pytest.mark.parametrize(
    ("rows", "cols", "want_len"),
    [(1, 1, 1), (1, 8, 8), (8, 8, 64), (16, 16, 256), (3, 5, 15)],
)
def test_wave_has_one_height_per_cell_and_stays_in_range(rows, cols, want_len):
    for k in range(200):
        heights = wave_frame(k / 199, rows, cols, wavelength=5.3, direction=30.0)
        assert len(heights) == want_len
        assert all(0.0 <= h <= 1.0 for h in heights)


def test_wave_is_row_major():
    # Travelling straight down the rows (90°), so every row is constant.
    heights = wave_frame(0.0, 4, 2, wavelength=4.0, direction=90.0)
    assert heights == pytest.approx([0.5, 0.5, 1.0, 1.0, 0.5, 0.5, 0.0, 0.0], abs=1e-12)


def test_wave_travels_toward_higher_columns_at_0_degrees():
    assert wave_frame(0.0, 1, 4, wavelength=4.0) == pytest.approx([0.5, 1.0, 0.5, 0.0], abs=1e-12)
    # A quarter cycle later the peak has moved from column 1 to column 2.
    assert wave_frame(0.25, 1, 4, wavelength=4.0) == pytest.approx([0.0, 0.5, 1.0, 0.5], abs=1e-12)


def test_wave_travels_toward_lower_columns_at_180_degrees():
    assert wave_frame(0.0, 1, 4, wavelength=4.0, direction=180.0) == pytest.approx([0.5, 0.0, 0.5, 1.0], abs=1e-12)
    # A quarter cycle later the peak has moved from column 3 to column 2.
    assert wave_frame(0.25, 1, 4, wavelength=4.0, direction=180.0) == pytest.approx([0.0, 0.5, 1.0, 0.5], abs=1e-12)


def test_wavelength_is_in_heads_whatever_the_grid_size():
    # The default 8-head wavelength repeats exactly twice across 16 columns.
    assert wave_frame(0.0, 1, 16) == pytest.approx(EXAMPLE * 2, abs=1e-6)


def test_amplitude_is_the_peak_deviation_from_the_offset():
    heights = wave_frame(0.0, 1, 4, amplitude=0.2, offset=0.3, wavelength=4.0)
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
        dict(amplitude=0.4, offset=0.3),  # would dip below 0
        dict(amplitude=0.4, offset=0.7),  # would rise above 1
        dict(amplitude=True),
        dict(offset="0.5"),
        dict(wavelength=0.0),
        dict(wavelength=-4.0),
        dict(direction=math.nan),
    ],
)
def test_wave_rejects_invalid_parameters(kwargs):
    args = dict(phase=0.0, rows=1, cols=8) | kwargs
    with pytest.raises(ValueError):
        wave_frame(**args)


# --- ripple_frame ------------------------------------------------------------


def test_ripple_starts_from_the_middle_by_default():
    # On 1 x 8 the middle is between columns 3 and 4, so the heads sit 3.5, 2.5, 1.5 and 0.5 heads out.
    near, far = 0.5 + 0.5 * math.sin(math.pi / 8), 0.5 + 0.5 * math.sin(3 * math.pi / 8)
    assert ripple_frame(0.0, 1, 8) == pytest.approx([near, far, far, near, near, far, far, near], abs=1e-12)


def test_ripple_rings_move_outward():
    assert ripple_frame(0.0, 1, 5, wavelength=4.0, center=(0, 0)) == pytest.approx(
        [0.5, 1.0, 0.5, 0.0, 0.5], abs=1e-12
    )
    # A quarter cycle later the crest has moved from 1 to 2 heads out.
    assert ripple_frame(0.25, 1, 5, wavelength=4.0, center=(0, 0)) == pytest.approx(
        [0.0, 0.5, 1.0, 0.5, 0.0], abs=1e-12
    )


def test_ripple_rings_are_circles():
    # Around the centre of 3 x 3: edge heads are 1 head out, corners sqrt(2) heads out.
    corner = 0.5 + 0.5 * math.sin(2 * math.pi * math.sqrt(2) / 4)
    heights = ripple_frame(0.0, 3, 3, wavelength=4.0, center=(1, 1))
    assert heights == pytest.approx([corner, 1.0, corner, 1.0, 0.5, 1.0, corner, 1.0, corner], abs=1e-12)


@pytest.mark.parametrize(
    "kwargs",
    [dict(center=(math.nan, 0)), dict(center=("0", 0)), dict(wavelength=0.0), dict(amplitude=0.6)],
)
def test_ripple_rejects_invalid_parameters(kwargs):
    with pytest.raises(ValueError):
        ripple_frame(0.0, 1, 8, **kwargs)


# --- Frame -----------------------------------------------------------------


def test_frame_message_matches_protocol():
    frame = Frame(seq=3, t=0.12, rows=1, cols=2, heights=[0.25, 1])
    assert frame.to_message() == {
        "type": "frame",
        "v": 3,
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
    ("phase", "dt", "travel_speed", "wavelength", "want"),
    [
        (0.0, 1.0, 1.0, 4.0, 0.25),  # 1 head in 1 s is a quarter of a 4-head wavelength
        (0.75, 0.5, 2.0, 2.0, 0.25),  # wraps past 1
        (0.25, 0.5, -1.0, 1.0, 0.75),  # negative speed runs backwards
        (0.5, 0.0, 1.0, 4.0, 0.5),
    ],
)
def test_advance_phase(phase, dt, travel_speed, wavelength, want):
    assert advance_phase(phase, dt, travel_speed, wavelength) == pytest.approx(want, abs=1e-12)


@pytest.mark.parametrize(
    "kwargs",
    [
        dict(dt=-0.01),
        dict(dt=math.nan),
        dict(dt=True),
        dict(wavelength=0.0),
        dict(travel_speed=math.inf),
        dict(dt=1.0, wavelength=1e-310),  # finite inputs, but the step overflows to inf
    ],
)
def test_advance_phase_rejects_invalid_input(kwargs):
    args = dict(phase=0.0, dt=0.04, travel_speed=1.0, wavelength=4.0) | kwargs
    with pytest.raises(ValueError):
        advance_phase(**args)


# --- Engine ------------------------------------------------------------------


def test_engine_first_frame_matches_guide_example():
    message = Engine().tick(0.0).to_message()
    assert message["seq"] == 0
    assert message["t"] == 0.0
    assert (message["rows"], message["cols"]) == (1, 8)
    assert message["heights"] == pytest.approx(EXAMPLE, abs=1e-6)


def test_engine_default_period_is_4_seconds():
    # Wavelength 8 heads at 2 heads/s: after 1 s the wave has moved a quarter cycle.
    engine = Engine()
    engine.tick(0.0)
    assert engine.tick(1.0).heights[0] == pytest.approx(0.0, abs=1e-12)


def test_engine_travel_speed_change_continues_from_current_phase():
    engine = four_head_wave()
    engine.tick(0.0)
    assert engine.tick(1.0).heights == pytest.approx((0.0, 0.5, 1.0, 0.5), abs=1e-12)
    engine.travel_speed = 2.0
    # Phase 0.25 + 1 s * 2 heads/s / 4 heads = 0.75. Recomputing from the clock (2 s * 2 / 4 = 1.0)
    # would jump to [0.5, 1, 0.5, 0] instead.
    assert engine.tick(1.0).heights == pytest.approx((1.0, 0.5, 0.0, 0.5), abs=1e-12)


def test_engine_wavelength_change_continues_from_current_phase():
    engine = four_head_wave()
    engine.tick(0.0)
    engine.tick(1.0)
    engine.wavelength = 2.0
    # Phase 0.25 + 1 s * 1 head/s / 2 heads = 0.75, so head 0 is at a crest. Recomputing from the
    # clock (2 s * 1 / 2 = 1.0) would put it at the offset instead.
    assert engine.tick(1.0).heights == pytest.approx((1.0, 0.0, 1.0, 0.0), abs=1e-12)


def test_engine_pause_holds_heights_but_keeps_sending_frames():
    engine = four_head_wave()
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
    engine = four_head_wave()
    first = engine.tick(0.0)
    engine.playing = False
    engine.amplitude = 0.0
    engine.wavelength = 2.0
    assert engine.tick(0.04).heights == first.heights
    # The new parameters take effect on resume.
    engine.playing = True
    assert engine.tick(0.0).heights == pytest.approx((0.5, 0.5, 0.5, 0.5), abs=1e-12)


def test_engine_grid_change_while_paused_gives_frame_of_new_size():
    engine = four_head_wave()
    engine.tick(0.0)
    engine.playing = False
    engine.rows, engine.cols = 2, 2
    frame = engine.tick(0.04)
    assert (frame.rows, frame.cols) == (2, 2)
    assert frame.heights == pytest.approx((0.5, 1.0, 0.5, 1.0), abs=1e-12)


def test_engine_failed_tick_leaves_state_unchanged():
    engine = four_head_wave()
    engine.tick(0.0)
    engine.amplitude = 2.0  # the wave would leave [0, 1]
    with pytest.raises(ValueError):
        engine.tick(1.0)
    engine.amplitude = 0.5
    frame = engine.tick(1.0)
    # Only this tick advanced phase, time and sequence: phase 0.25, not 0.5.
    assert frame.heights == pytest.approx((0.0, 0.5, 1.0, 0.5), abs=1e-12)
    assert (frame.seq, frame.t) == (1, 1.0)


def test_engine_recovers_after_wavelength_too_small_to_step():
    engine = four_head_wave()
    engine.tick(0.0)
    engine.wavelength = 1e-310
    with pytest.raises(ValueError):
        engine.tick(1.0)
    engine.wavelength = 4.0
    assert engine.tick(1.0).heights == pytest.approx((0.0, 0.5, 1.0, 0.5), abs=1e-12)


@pytest.mark.parametrize(
    "dt", [-0.04, math.nan, math.inf, True, pytest.param(10**400, id="int too large for a float")]
)
def test_engine_rejects_invalid_time_step(dt):
    with pytest.raises(ValueError):
        Engine().tick(dt)


def test_engine_rejects_unknown_effect_and_keeps_state():
    engine = four_head_wave()
    engine.tick(0.0)
    engine.effect = "sparkle"
    with pytest.raises(ValueError):
        engine.tick(1.0)
    engine.effect = "wave"
    assert engine.tick(1.0).heights == pytest.approx((0.0, 0.5, 1.0, 0.5), abs=1e-12)


# --- Ripple effect -----------------------------------------------------------


def test_engine_ripple_rings_spread_at_the_travel_speed():
    engine = Engine(rows=1, cols=5, wavelength=4.0, travel_speed=1.0, effect="ripple", ripple_center=(0, 0))
    assert engine.tick(0.0).heights == pytest.approx((0.5, 1.0, 0.5, 0.0, 0.5), abs=1e-12)
    assert engine.tick(1.0).heights == pytest.approx((0.0, 0.5, 1.0, 0.5, 0.0), abs=1e-12)


def test_engine_ripple_starts_from_the_middle_by_default():
    heights = Engine(rows=1, cols=8, effect="ripple").tick(0.0).heights
    assert heights == pytest.approx(heights[::-1], abs=1e-12)  # symmetric about the middle


def test_engine_pause_holds_a_ripple():
    engine = Engine(effect="ripple")
    first = engine.tick(0.0)
    engine.playing = False
    assert engine.tick(1.0).heights == first.heights


# --- Manual mode -------------------------------------------------------------


def test_set_pixels_switches_to_manual_starting_from_the_heights_shown():
    engine = four_head_wave()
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
    engine = four_head_wave()
    engine.tick(0.0)
    engine.use_manual()
    # A playing wave would have moved a quarter cycle.
    assert engine.tick(1.0).heights == pytest.approx((0.5, 1.0, 0.5, 0.0), abs=1e-12)


def test_manual_mode_starts_from_the_frame_the_outputs_show():
    # The limiter (or the hardware's rest pose) can make the shown frame differ from the engine's own.
    engine = four_head_wave()
    engine.tick(0.0)  # the engine's own frame is [0.5, 1.0, 0.5, 0.0]
    engine.show(Frame(0, 0.0, 1, 4, [0.1, 0.2, 0.3, 0.4]))
    engine.set_pixels([(0, 3, 0.75)])
    # Only the edited pixel changes from what was on screen.
    assert engine.tick(1.0).heights == (0.1, 0.2, 0.3, 0.75)


def test_use_manual_holds_the_frame_the_outputs_show():
    engine = four_head_wave()
    engine.tick(0.0)
    engine.show(Frame(0, 0.0, 1, 4, [0.0, 0.0, 0.0, 0.0]))
    engine.use_manual()
    assert engine.tick(1.0).heights == (0.0, 0.0, 0.0, 0.0)


def test_a_shown_frame_of_another_grid_is_ignored():
    engine = four_head_wave()
    engine.tick(0.0)
    engine.show(Frame(0, 0.0, 1, 8, [0.0] * 8))
    engine.use_manual()
    assert engine.tick(1.0).heights == pytest.approx((0.5, 1.0, 0.5, 0.0), abs=1e-12)


def test_shown_frames_do_not_change_a_paused_wave():
    engine = four_head_wave()
    engine.tick(0.0)
    engine.playing = False
    engine.show(Frame(0, 0.0, 1, 4, [0.0, 0.0, 0.0, 0.0]))
    assert engine.tick(1.0).heights == pytest.approx((0.5, 1.0, 0.5, 0.0), abs=1e-12)


def test_wave_resumes_at_the_phase_it_left_off():
    engine = four_head_wave()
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
