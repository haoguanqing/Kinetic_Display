import asyncio
import logging
import math

import pytest

from kinetic.engine import Engine, run_loop


class FakeTime:
    """Clock and sleep for the loop: sleeping advances the clock, plus any oversleep."""

    def __init__(self, start=100.0, oversleep=0.0):
        self.now = start
        self.oversleep = oversleep

    def clock(self):
        return self.now

    async def sleep(self, seconds):
        assert seconds >= 0
        self.now += seconds + self.oversleep


class _Stop(Exception):
    pass


def run_ticks(n, fake, work=None, rate_hz=25.0):
    """Run the loop for n ticks. work(tick_number, fake) may advance the clock to simulate slow emits."""
    emitted = []

    def emit(frame):
        emitted.append((fake.now, frame))
        if work:
            work(len(emitted), fake)
        if len(emitted) == n:
            raise _Stop

    with pytest.raises(_Stop):
        asyncio.run(run_loop(Engine(), emit, rate_hz=rate_hz, clock=fake.clock, sleep=fake.sleep))
    return emitted


def test_ticks_at_the_requested_rate():
    times = [t for t, _ in run_ticks(4, FakeTime())]
    assert times == pytest.approx([100.0, 100.04, 100.08, 100.12], abs=1e-9)


def test_oversleeping_does_not_accumulate_drift():
    emitted = run_ticks(101, FakeTime(oversleep=0.003))
    # Deadlines are absolute: tick 100 is due at 100 + 100 * 0.04 and runs 3 ms late,
    # not 100 * 3 ms late.
    assert emitted[-1][0] == pytest.approx(104.003, abs=1e-6)


def slow_third_emit(tick, fake):
    if tick == 3:
        fake.now += 0.15


def test_late_tick_skips_missed_deadlines_instead_of_bursting():
    times = [t for t, _ in run_ticks(5, FakeTime(), work=slow_third_emit)]
    # The third emit ends at 100.23, after the 100.12, 100.16 and 100.20 deadlines.
    assert times == pytest.approx([100.0, 100.04, 100.08, 100.24, 100.28], abs=1e-9)


def test_missed_deadlines_are_logged(caplog):
    with caplog.at_level(logging.WARNING, logger="kinetic.engine"):
        run_ticks(5, FakeTime(), work=slow_third_emit)
    [record] = caplog.records
    # The third emit ends at 100.23: the 100.12, 100.16 and 100.20 deadlines are missed.
    assert "3 tick deadlines" in record.getMessage()


def test_on_time_ticks_log_nothing(caplog):
    with caplog.at_level(logging.WARNING, logger="kinetic.engine"):
        run_ticks(5, FakeTime())
    assert caplog.records == []


def test_frames_carry_elapsed_time_across_a_late_tick():
    frames = [f for _, f in run_ticks(5, FakeTime(), work=slow_third_emit)]
    assert [f.t for f in frames] == pytest.approx([0.0, 0.04, 0.08, 0.24, 0.28], abs=1e-9)
    assert [f.seq for f in frames] == [0, 1, 2, 3, 4]


class CreepingTime(FakeTime):
    """Like a real clock, every read sees a little time pass."""

    def clock(self):
        self.now += 1e-6
        return self.now


def test_first_frame_is_at_time_zero_even_if_the_clock_moves_between_reads():
    first = run_ticks(1, CreepingTime())[0][1]
    assert first.t == 0.0
    assert first.heights == Engine().tick(0.0).heights


@pytest.mark.parametrize("rate_hz", [0.0, -25.0, math.nan, True])
def test_rejects_invalid_rate(rate_hz):
    fake = FakeTime()

    def emit(frame):
        raise _Stop  # the loop started: the rate was accepted

    with pytest.raises(ValueError):
        asyncio.run(run_loop(Engine(), emit, rate_hz=rate_hz, clock=fake.clock, sleep=fake.sleep))
