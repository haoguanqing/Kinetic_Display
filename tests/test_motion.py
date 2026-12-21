import json
import math

import pytest

from kinetic.engine import Frame
from kinetic.motion import (
    DEFAULT_CONFIG_PATH,
    MAX_STEP_S,
    Limiter,
    MotionConfig,
    MotionConfigError,
    load_motion_config,
)

DT = 0.04
# Limits in heights: 1 height/s and 10 heights/s^2. At 25 Hz the speed changes by at most
# A * dt = 0.4 heights/s per tick, and A * dt^2 = 0.016 heights is one "unit" of the braking profile.
V, A = 1.0, 10.0
EPS = 1e-9


def frame(heights, k, rows=1, cols=None, dt=DT):
    heights = list(heights)
    return Frame(k, k * dt, rows, cols or len(heights), heights)


def run(limiter, targets, dt=DT):
    """Feed one target list per tick; return the output heights per tick."""
    return [list(limiter.step(frame(t, k, dt=dt)).heights) for k, t in enumerate(targets)]


def velocities(outputs, dt=DT):
    return [[(b - a) / dt for a, b in zip(p, q)] for p, q in zip(outputs, outputs[1:])]


def assert_within_limits(outputs, dt=DT, v_max=V, a_max=A):
    vs = velocities(outputs, dt)
    for v in vs:
        assert all(abs(x) <= v_max + EPS for x in v)
    # The first tick starts from rest.
    for prev, cur in zip([[0.0] * len(vs[0])] + vs, vs):
        assert all(abs(c - p) <= a_max * dt + EPS for p, c in zip(prev, cur))
    for p in outputs:
        assert all(0.0 <= x <= 1.0 for x in p)


# --- basics ----------------------------------------------------------------------


def test_first_frame_passes_through():
    limiter = Limiter(V, A)
    out = limiter.step(Frame(7, 1.5, 2, 2, [0.1, 0.9, 0.3, 0.7]))
    assert (out.seq, out.t, out.rows, out.cols) == (7, 1.5, 2, 2)
    assert out.heights == (0.1, 0.9, 0.3, 0.7)


def test_from_mm_converts_with_the_travel():
    limiter = Limiter.from_mm(max_speed_mm_s=30.0, max_accel_mm_s2=300.0, travel_mm=20.0)
    assert limiter.max_speed == 1.5
    assert limiter.max_accel == 15.0


def test_small_step_lands_in_one_tick():
    # 0.016 = A * dt^2: speed 0 -> 0.4 -> 0 is within the acceleration limit.
    out = run(Limiter(V, A), [[0.0], [0.016], [0.016], [0.016]])
    assert out == [[0.0], [0.016], [0.016], [0.016]]


def test_step_ramps_with_limited_acceleration_then_speed():
    out = run(Limiter(V, A), [[0.0]] + [[1.0]] * 60)
    # Accelerate at A: speeds 0.4, 0.8, then the 1.0 cap. Positions 0.016, 0.048, 0.088 by hand.
    assert out[1][0] == pytest.approx(0.016)
    assert out[2][0] == pytest.approx(0.048)
    assert out[3][0] == pytest.approx(0.088)
    assert out[4][0] == pytest.approx(0.128)
    assert_within_limits(out)
    assert all(b[0] >= a[0] for a, b in zip(out, out[1:]))  # never overshoots, never backs up
    assert out[-1] == [1.0]
    # The fastest possible move takes 0.1 s to reach full speed, 0.1 s to stop and 1 - 0.1 heights
    # at full speed: 1.1 s, about 28 ticks.
    first_arrival = next(k for k, p in enumerate(out) if p == [1.0])
    assert 27 <= first_arrival <= 31


def test_settled():
    limiter = Limiter(V, A)
    run(limiter, [[0.0], [0.5]])
    assert not limiter.settled([0.5])
    run(limiter, [[0.5]] * 40)
    assert limiter.settled([0.5])
    assert not limiter.settled([0.4])


def test_reset_jumps_and_stops():
    limiter = Limiter(V, A)
    run(limiter, [[0.0], [1.0], [1.0]])
    limiter.reset([0.25])
    assert limiter.settled([0.25])
    out = limiter.step(frame([0.25], 3))
    assert out.heights == (0.25,)


def test_reset_can_set_a_new_grid():
    # The hardware arms the 1 x 8 row even if the limiter last saw another grid.
    limiter = Limiter(V, A)
    limiter.step(Frame(0, 0.0, 8, 8, [0.5] * 64))
    limiter.reset([0.0] * 8, rows=1, cols=8)
    out = limiter.step(Frame(1, DT, 1, 8, [1.0] * 8))
    assert out.heights == pytest.approx((0.016,) * 8)  # ramps from the reset pose, no jump


def test_reset_before_any_frame():
    limiter = Limiter(V, A)
    limiter.reset([0.0], rows=1, cols=1)
    assert limiter.step(Frame(0, 5.0, 1, 1, [1.0])).heights == (0.0,)  # no time step yet: no move
    assert limiter.step(Frame(1, 5.0 + DT, 1, 1, [1.0])).heights == (pytest.approx(0.016),)


def test_reset_rejects_heights_for_another_grid():
    limiter = Limiter(V, A)
    limiter.step(Frame(0, 0.0, 1, 8, [0.5] * 8))
    with pytest.raises(ValueError):
        limiter.reset([0.0] * 7)
    with pytest.raises(ValueError):
        limiter.reset([0.0] * 7, rows=1, cols=8)


def test_grid_change_starts_over():
    limiter = Limiter(V, A)
    run(limiter, [[0.0], [1.0]])
    out = limiter.step(Frame(2, 0.08, 1, 3, [0.9, 0.1, 0.5]))
    assert out.heights == (0.9, 0.1, 0.5)


def test_pixels_are_independent():
    out = run(Limiter(V, A), [[0.5, 0.5]] + [[0.5, 1.0]] * 5)
    assert all(p[0] == 0.5 for p in out)
    assert out[1][1] == pytest.approx(0.516)


# --- tracking --------------------------------------------------------------------


def sine(k, amplitude, freq, dt=DT, offset=0.5):
    return offset + amplitude * math.sin(2 * math.pi * freq * k * dt)


def test_motion_within_the_limits_passes_unchanged():
    # Peak speed 2*pi*0.5*0.1 = 0.31 heights/s and peak acceleration 0.99 heights/s^2: within limits.
    targets = [[sine(k, 0.1, 0.5)] for k in range(200)]
    out = run(Limiter(V, A), targets)
    assert out == targets


def test_pause_settles_on_the_frozen_target_within_the_limits():
    # Peak speed 0.94 heights/s. Freeze at a zero crossing, where it moves fastest.
    moving = [[sine(k, 0.3, 0.5)] for k in range(50)]  # k = 50 is the crossing at t = 2 s
    frozen = [moving[-1]] * 30
    out = run(Limiter(V, A), moving + frozen)
    assert_within_limits(out)
    # Starting from rest it lags at first, then catches the wave and follows it exactly.
    assert out[10:50] == moving[10:50]
    assert out[-1] == pytest.approx(frozen[0])
    # It cannot stop instantly: braking from 0.94 at 10 heights/s^2 overshoots by about v^2 / 2A.
    overshoot = max(abs(p[0] - frozen[0][0]) for p in out[50:])
    assert overshoot <= 0.94**2 / (2 * A) + A * DT**2


def test_jump_is_ramped_not_tracked():
    # A jump in the target (an effect switch, a manual step) is a new stationary target, not a fast
    # target to chase, so the first move is the usual A * dt^2.
    out = run(Limiter(V, A), [[0.2], [0.2], [0.8], [0.8]])
    assert out[2][0] == pytest.approx(0.2 + 0.016)


def test_reversal_at_full_speed():
    targets = [[0.0]] + [[1.0]] * 15 + [[0.0]] * 60
    out = run(Limiter(V, A), targets)
    vs = velocities(out)
    assert max(v[0] for v in vs) == pytest.approx(V)  # it reached full speed upward
    assert_within_limits(out)
    assert out[-1] == [0.0]
    assert min(v[0] for v in vs) == pytest.approx(-V)


@pytest.mark.parametrize("bound", [0.0, 1.0])
def test_brakes_before_a_physical_boundary(bound):
    # The target runs at full speed into the end of travel and stops there. The limiter must start
    # braking early rather than hit the end at speed.
    start = 1.0 - bound
    sign = 1 if bound > start else -1
    targets = [[start + sign * min(1.0, V * DT * k)] for k in range(80)]
    out = run(Limiter(V, A), targets)
    assert_within_limits(out)
    assert out[-1] == [bound]


@pytest.mark.parametrize("bound", [0.0, 1.0])
@pytest.mark.parametrize("start", [0.5, 0.3, 0.77])
def test_settles_exactly_on_an_end_of_travel(bound, start):
    # The rest pose is often 0: a stop must end there exactly, or "stopped" is never reached.
    limiter = Limiter(1.5, 15.0)
    run(limiter, [[start]])
    out = run(limiter, [[start]] + [[bound]] * 60)
    assert out[-1] == [bound]
    assert limiter.settled([bound])
    assert_within_limits(out, v_max=1.5, a_max=15.0)


@pytest.mark.parametrize("bound", [0.0, 1.0])
def test_tracking_near_a_boundary_never_needs_a_hard_stop(bound):
    # A fast wave whose crest touches the end of travel, then freezes at the crest's approach.
    offset = 0.7 if bound == 1.0 else 0.3
    targets = [[sine(k, 0.3, 0.5, offset=offset)] for k in range(40)]
    targets += [targets[-1]] * 30
    out = run(Limiter(V, A), targets)
    assert_within_limits(out)


# --- time steps --------------------------------------------------------------------


def test_variable_time_steps_keep_the_limits():
    limiter = Limiter(V, A)
    t = 0.0
    outputs, times = [], []
    for k, dt in enumerate([0.0, 0.04, 0.01, 0.07, 0.04, 0.02, 0.09, 0.04] * 6):
        t += dt
        target = [1.0] if k else [0.0]
        outputs.append(limiter.step(Frame(k, t, 1, 1, target)).heights[0])
        times.append(t)
    prev_v = 0.0
    for k in range(1, len(outputs)):
        dt = times[k] - times[k - 1]
        if dt == 0:
            assert outputs[k] == outputs[k - 1]
            continue
        v = (outputs[k] - outputs[k - 1]) / dt
        assert abs(v) <= V + EPS
        assert abs(v - prev_v) <= A * dt + EPS
        prev_v = v
        assert 0.0 <= outputs[k] <= 1.0


def test_a_long_tick_is_capped():
    # A stalled event loop must not turn into one big jump: the step is limited to MAX_STEP_S.
    assert MAX_STEP_S == 0.1
    limiter = Limiter(V, A)
    limiter.step(Frame(0, 0.0, 1, 1, [0.0]))
    out = limiter.step(Frame(1, 5.0, 1, 1, [1.0]))
    # As if 0.1 s had passed: speed at most A * 0.1 = 1.0, so at most 0.1 heights of movement.
    assert out.heights[0] == pytest.approx(V * MAX_STEP_S)  # speed A * 0.1 = 1.0 for 0.1 s


@pytest.mark.parametrize("seed", range(20))
def test_random_targets_and_tick_lengths_never_break_the_limits(seed):
    import random

    rng = random.Random(seed)
    limiter = Limiter(V, A)
    t, target, prev_p, prev_v = 0.0, [rng.random()], None, 0.0
    for k in range(400):
        dt = rng.choice([0.04, 0.04, 0.04, rng.uniform(0.001, 0.3)])
        t += dt
        kind = rng.random()
        if kind < 0.05:
            target = [rng.random()]  # a jump
        elif kind < 0.6:
            target = [min(1.0, max(0.0, target[0] + rng.uniform(-0.06, 0.06)))]  # moving
        p = limiter.step(Frame(k, t, 1, 1, target)).heights[0]
        assert 0.0 <= p <= 1.0
        if prev_p is not None:
            step = min(dt, MAX_STEP_S)
            v = (p - prev_p) / step
            assert abs(v) <= V + EPS
            assert abs(v - prev_v) <= A * step + EPS
            prev_v = v
        prev_p = p


def test_same_time_frame_does_not_move():
    limiter = Limiter(V, A)
    limiter.step(Frame(0, 1.0, 1, 1, [0.0]))
    assert limiter.step(Frame(1, 1.0, 1, 1, [1.0])).heights == (0.0,)


@pytest.mark.parametrize("args", [(0, A), (V, 0), (-1, A), (V, float("nan")), (True, A), (V, float("inf"))])
def test_rejects_bad_limits(args):
    with pytest.raises(ValueError):
        Limiter(*args)


# --- config file ---------------------------------------------------------------------

GOOD = {
    "version": 1,
    "max_speed_mm_s": 30,
    "max_accel_mm_s2": 300,
    "rest_height": 0.0,
    "arm_stagger_s": 0.5,
    "simulated_travel_mm": 20,
}


def write(tmp_path, obj):
    path = tmp_path / "motion.json"
    path.write_text(json.dumps(obj) if not isinstance(obj, str) else obj, encoding="utf-8")
    return path


def test_committed_config_loads():
    config = load_motion_config(DEFAULT_CONFIG_PATH)
    assert config == MotionConfig(
        max_speed_mm_s=30, max_accel_mm_s2=300, rest_height=0.0, arm_stagger_s=0.5, simulated_travel_mm=20
    )


def test_config_round_trip(tmp_path):
    config = load_motion_config(write(tmp_path, GOOD))
    assert config.rest_height == 0.0
    assert config.arm_stagger_s == 0.5


@pytest.mark.parametrize(
    "change",
    [
        {"version": 2},
        {"version": True},
        {"extra": 1},
        {"max_speed_mm_s": 0},
        {"max_speed_mm_s": -5},
        {"max_speed_mm_s": "30"},
        {"max_accel_mm_s2": float("nan")},
        {"max_accel_mm_s2": 10**400},
        {"rest_height": 1.5},
        {"rest_height": -0.1},
        {"rest_height": None},
        {"arm_stagger_s": 0},
        {"arm_stagger_s": False},
        {"simulated_travel_mm": 0},
    ],
)
def test_config_rejects_bad_values(tmp_path, change):
    with pytest.raises(MotionConfigError):
        load_motion_config(write(tmp_path, GOOD | change))


@pytest.mark.parametrize("key", list(GOOD))
def test_config_requires_every_key(tmp_path, key):
    data = dict(GOOD)
    del data[key]
    with pytest.raises(MotionConfigError):
        load_motion_config(write(tmp_path, data))


@pytest.mark.parametrize("text", ["{", "[]", '{"version": 1, "version": 1}', "[" * 100_000])
def test_config_rejects_unparseable_files(tmp_path, text):
    with pytest.raises(MotionConfigError):
        load_motion_config(write(tmp_path, text))


def test_config_error_is_a_value_error():
    assert issubclass(MotionConfigError, ValueError)
