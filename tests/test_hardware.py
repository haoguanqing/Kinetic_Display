import logging

import pytest
import serial

from kinetic.calibration import Calibration, PositionCalibration
from kinetic.engine import Frame
from kinetic.fakeserial import ErrorRegister, FakeSerial
from kinetic.hardware import STALL_FAULT_S, HardwareError, HardwareOutput
from kinetic.motion import Limiter

# Times are multiples of 1/32 s so every sum is exact in floating point.
DT = 1 / 32
STAGGER = 2 * DT  # a new channel every second tick

GET_ERRORS = bytes.fromhex("a1")
# Every position p drives channel p over 1000-2000 us and 0-20 mm, so height h is 1000 + 1000 h us.
CAL = Calibration(tuple(PositionCalibration(p, p, 1000.0, 2000.0, 0.0, 20.0) for p in range(8)))
# Low and high seven bits of the quarter-microsecond targets, by hand.
PAIR = {0: "00 00", 1000: "20 1f", 1500: "70 2e", 2000: "40 3e"}


def pkt(*pulses):
    """Set Multiple Targets for channels 0-7."""
    assert len(pulses) == 8
    return bytes.fromhex("9f 08 00 " + " ".join(PAIR[p] for p in pulses))


def arming(n):
    return pkt(*[1000] * n, *[0] * (8 - n))


REST = arming(8)
OFF = pkt(*[0] * 8)


def ticks(packet, n=1):
    """n ticks of a running session: a strict Get Errors, then the targets."""
    return [GET_ERRORS, packet] * n


class Clock:
    def __init__(self):
        self.now = 100.0

    def __call__(self):
        return self.now


class Rig:
    """The hardware output with a fake Maestro and a fake clock, fed frames the way the server does."""

    def __init__(self, errors=0, rest_height=0.0, stagger=STAGGER, calibration=CAL):
        self.clock = Clock()
        self.register = ErrorRegister(errors)
        self.port = FakeSerial(replies={GET_ERRORS: self.register})
        self.opens = 0
        self.limiter = Limiter.from_mm(max_speed_mm_s=30, max_accel_mm_s2=300, travel_mm=20)
        self.hw = HardwareOutput(
            open_port=self.open,
            calibration=calibration,
            limiter=self.limiter,
            rest_height=rest_height,
            arm_stagger_s=stagger,
            clock=self.clock,
        )
        self.seq = 0
        self.seen = 0
        self.tick([0.5] * 8, dt=0)  # the server's loop has always ticked before any message

    def open(self):
        self.opens += 1
        return self.port

    def tick(self, heights=(0.0,) * 8, dt=DT, rows=1, cols=8):
        self.clock.now += dt
        frame = Frame(self.seq, self.clock.now - 100.0, rows, cols, list(heights))
        self.seq += 1
        limited = self.limiter.step(self.hw.target(frame))
        self.hw.output(limited)
        return limited

    def run(self, n, heights=(0.0,) * 8):
        for _ in range(n):
            self.tick(heights)

    def take(self):
        """Writes since the last take."""
        new = self.port.writes[self.seen :]
        self.seen = len(self.port.writes)
        return new

    def arm(self):
        self.hw.arm(1, 8)

    def armed(self):
        self.arm()
        self.run(15)
        assert self.hw.state == "armed"
        self.take()


# --- a full session ------------------------------------------------------------------


def test_full_session_byte_stream():
    rig = Rig()
    assert rig.hw.state == "disconnected"
    assert rig.port.writes == []

    rig.arm()
    assert rig.opens == 1
    assert rig.take() == [GET_ERRORS]  # connect: confirm it's a Maestro
    assert rig.hw.state == "arming"

    # One more channel at the rest pose every STAGGER; the others stay off.
    expected = []
    for n in range(1, 9):
        expected += ticks(arming(n), 2 if n < 8 else 1)
    rig.run(15)
    assert rig.take() == expected
    assert rig.hw.state == "armed"
    assert rig.hw.status()["armed_channels"] == 8

    rig.run(2)
    assert rig.take() == ticks(REST, 2)

    rig.hw.play()
    assert rig.hw.state == "running"
    rig.run(2)  # the engine frames are at the rest pose too
    assert rig.take() == ticks(REST, 2)

    rig.hw.pause()
    assert rig.hw.state == "paused"
    rig.run(2)  # paused: the held target is still re-sent every tick
    assert rig.take() == ticks(REST, 2)

    rig.hw.stop()
    assert rig.hw.state == "stopping"
    rig.run(1)  # already at the rest pose
    assert rig.hw.state == "stopped"
    rig.run(2)  # holds
    assert rig.take() == ticks(REST, 3)

    rig.hw.disconnect()
    assert rig.take() == [OFF]
    assert rig.hw.state == "disconnected"
    assert not rig.port.is_open
    rig.run(3)
    assert rig.take() == []


def test_status():
    rig = Rig()
    assert rig.hw.status() == {
        "available": True,
        "state": "disconnected",
        "error": None,
        "armed_channels": 0,
        "simulated": False,
    }
    rig.arm()
    rig.run(3)
    assert rig.hw.status()["state"] == "arming"
    assert rig.hw.status()["armed_channels"] == 2


def test_simulated_flag():
    hw = HardwareOutput(
        open_port=FakeSerial,
        calibration=CAL,
        limiter=Limiter(1.0, 10.0),
        rest_height=0.0,
        arm_stagger_s=0.5,
        simulated=True,
    )
    assert hw.status()["simulated"] is True


# --- arm and play are separate --------------------------------------------------------


def test_armed_holds_the_rest_pose_until_play():
    rig = Rig()
    rig.armed()
    rig.run(5, heights=[1.0] * 8)  # the engine is playing, but nothing has said play to the hardware
    assert rig.take() == ticks(REST, 5)
    rig.hw.pause()  # pause while armed changes nothing
    assert rig.hw.state == "armed"


def test_play_ramps_from_the_rest_pose():
    rig = Rig()
    rig.armed()
    rig.hw.play()
    rig.run(2, heights=[1.0] * 8)
    # 15 heights/s^2 over 1/32 s ticks: heights 15/1024 then 45/1024, so 1014.65 us and 1043.95 us,
    # sent as 4059 = 31 * 128 + 91 and 4176 = 32 * 128 + 80 quarter-microseconds.
    first = bytes.fromhex("9f 08 00" + " 5b 1f" * 8)
    second = bytes.fromhex("9f 08 00" + " 50 20" * 8)
    assert rig.take() == [GET_ERRORS, first, GET_ERRORS, second]


def test_rest_height_is_used():
    rig = Rig(rest_height=0.5)
    rig.arm()
    rig.run(1)
    assert rig.take() == [GET_ERRORS] + ticks(pkt(1500, *[0] * 7))


def test_stop_ramps_back_to_rest_then_holds():
    rig = Rig()
    rig.armed()
    rig.hw.play()
    rig.run(40, heights=[1.0] * 8)
    rig.take()
    rig.hw.stop()
    rig.run(1, heights=[1.0] * 8)
    assert rig.hw.state == "stopping"
    rig.run(80, heights=[1.0] * 8)
    assert rig.hw.state == "stopped"
    writes = rig.take()
    assert writes[-2:] == ticks(REST)
    # Every move on the way down is a limited one.
    assert all(w in (GET_ERRORS,) or w[:3] == bytes.fromhex("9f 08 00") for w in writes)


# --- arming ---------------------------------------------------------------------------


def test_stop_during_arming():
    rig = Rig()
    rig.arm()
    rig.run(5)  # channels 0-2 on
    rig.hw.stop()
    rig.run(1)
    assert rig.hw.state == "stopped"
    rig.run(10)  # no more channels switch on
    assert rig.take()[-2:] == ticks(arming(3))
    assert rig.hw.status()["armed_channels"] == 3


def test_rearm_from_stopped_switches_on_the_rest():
    rig = Rig()
    rig.arm()
    rig.run(5)
    rig.hw.stop()
    rig.run(1)
    rig.take()
    rig.arm()
    assert rig.take() == []  # the port is open and working: no reconnect
    rig.run(4)
    assert rig.take() == ticks(arming(4), 2) + ticks(arming(5), 2)


def test_a_late_tick_switches_on_only_one_channel():
    rig = Rig()
    rig.arm()
    rig.run(1)  # channel 0
    rig.tick(dt=6 * DT)  # three staggers late, but under the stall limit
    rig.tick()
    rig.tick()  # the next channel waits a full stagger after the last one switched on
    rig.tick()
    assert rig.take()[1:] == ticks(arming(1)) + ticks(arming(2), 2) + ticks(arming(3), 2)


def test_arming_takes_the_stagger_between_every_channel():
    rig = Rig(stagger=0.5)
    rig.arm()
    for _ in range(int(3.5 / DT)):  # the first channel switches on at the first tick
        rig.tick()
    assert rig.hw.state == "arming"
    rig.tick()
    assert rig.hw.state == "armed"  # 7 * 0.5 s after the first channel


def test_rearm_from_stopped_keeps_the_stagger():
    rig = Rig(stagger=4 * DT)
    rig.arm()
    rig.run(9)  # channels on at ticks 1, 5 and 9
    rig.hw.stop()
    rig.run(1)
    assert rig.hw.state == "stopped"
    rig.take()
    rig.arm()  # right away: the next channel must still wait a full stagger after the last one
    rig.run(3)  # ticks 11, 12 and 13: the fourth channel waits until tick 13, 4 ticks after tick 9
    assert rig.take() == ticks(arming(3), 2) + ticks(arming(4))


def test_arm_right_after_a_grid_change():
    # set_grid to 1 x 8 and hw_arm can arrive before the next tick: the limiter still has 8 x 8.
    rig = Rig()
    rig.tick([0.5] * 64, rows=8, cols=8)
    rig.arm()
    assert rig.hw.state == "arming"
    rig.run(1, heights=[1.0] * 8)
    assert rig.take()[1:] == ticks(arming(1))  # starts from the rest pose, not the old grid
    assert rig.limiter.settled([0.0] * 8)


def test_unexpected_failure_while_arming_rolls_back(monkeypatch):
    rig = Rig()

    def broken(heights, **kwargs):
        raise RuntimeError("limiter broke")

    monkeypatch.setattr(rig.limiter, "reset", broken)
    with pytest.raises(HardwareError, match="limiter broke"):
        rig.arm()
    assert rig.hw.state == "disconnected"
    assert not rig.port.is_open
    assert "limiter broke" in rig.hw.status()["error"]
    rig.run(5)
    assert rig.take() == [GET_ERRORS]  # the connect check only: nothing switched on


# --- the loop stopping ----------------------------------------------------------------


@pytest.mark.parametrize("setup", ["arming", "running", "stopped"])
def test_fail_switches_everything_off(setup):
    rig = Rig()
    rig.arm()
    if setup != "arming":
        rig.run(15)
        rig.hw.play()
    if setup == "stopped":
        rig.hw.stop()
        rig.run(1)
    rig.take()
    rig.hw.fail("The animation loop stopped")
    assert rig.take() == [OFF]
    assert rig.hw.state == "off"
    assert rig.hw.status()["error"] == "The animation loop stopped"


def test_fail_while_disconnected_only_records():
    rig = Rig()
    rig.hw.fail("The animation loop stopped")
    assert rig.hw.state == "disconnected"
    assert rig.hw.status()["error"] == "The animation loop stopped"
    assert rig.port.writes == []


# --- refusals -------------------------------------------------------------------------


@pytest.mark.parametrize(("rows", "cols"), [(8, 8), (2, 4), (1, 7), (1, 1)])
def test_arm_needs_the_1x8_grid(rows, cols):
    rig = Rig()
    with pytest.raises(HardwareError, match="1 × 8"):
        rig.hw.arm(rows, cols)
    assert rig.opens == 0
    assert rig.hw.state == "disconnected"


def test_frames_while_disconnected_write_nothing():
    rig = Rig()
    rig.run(5)
    rig.tick([0.5] * 64, rows=8, cols=8)
    assert rig.opens == 0
    assert rig.port.writes == []


@pytest.mark.parametrize("state_setup", ["arming", "armed", "running", "paused", "stopping"])
def test_arm_refused_while_armed(state_setup):
    rig = Rig()
    rig.arm()
    if state_setup != "arming":
        rig.run(15)
        if state_setup in ("running", "paused", "stopping"):
            rig.hw.play()
        if state_setup == "paused":
            rig.hw.pause()
        if state_setup == "stopping":
            rig.run(5, heights=[1.0] * 8)
            rig.hw.stop()
    assert rig.hw.state == state_setup
    with pytest.raises(HardwareError, match="already"):
        rig.arm()


def test_stop_refused_unless_armed():
    rig = Rig()
    with pytest.raises(HardwareError):
        rig.hw.stop()


def test_needs_a_complete_calibration():
    partial = Calibration(CAL.positions[:7])
    with pytest.raises(ValueError, match="calibrat"):
        Rig(calibration=partial)


# --- connecting -----------------------------------------------------------------------


def test_port_that_cannot_be_opened():
    rig = Rig()

    def fail():
        raise serial.SerialException("could not open port FAKE0")

    rig.hw._open_port = fail
    with pytest.raises(HardwareError, match="could not open"):
        rig.arm()
    assert rig.hw.state == "disconnected"
    assert "could not open" in rig.hw.status()["error"]


def test_controller_errors_at_connect_refuse_to_arm():
    rig = Rig(errors=0x0001)
    with pytest.raises(HardwareError, match="0x0001"):
        rig.arm()
    assert rig.hw.state == "disconnected"
    assert not rig.port.is_open
    assert rig.take() == [GET_ERRORS]


def test_stale_serial_timeout_at_connect_is_ignored():
    rig = Rig(errors=0x0020)
    rig.arm()
    assert rig.hw.state == "arming"


def test_no_reply_at_connect():
    rig = Rig()
    rig.port.replies[GET_ERRORS] = b""
    with pytest.raises(HardwareError, match="Command Port"):
        rig.arm()
    assert rig.hw.state == "disconnected"
    assert not rig.port.is_open


# --- faults ---------------------------------------------------------------------------


def running(rig):
    rig.armed()
    rig.hw.play()
    rig.run(3)
    rig.take()


def test_controller_timeout_during_a_session():
    rig = Rig()
    running(rig)
    rig.register.errors = 0x0020
    rig.tick()
    assert rig.take() == [GET_ERRORS, OFF]  # no target after the error: straight to Off
    assert rig.hw.state == "off"
    assert "serial timeout" in rig.hw.status()["error"].lower()
    assert rig.hw.status()["armed_channels"] == 0
    rig.run(5)
    assert rig.take() == []  # latched: nothing more until a fresh arm


@pytest.mark.parametrize("errors", [0x0001, 0x0100])
def test_other_controller_errors_during_a_session(errors):
    rig = Rig()
    running(rig)
    rig.register.errors = errors
    rig.tick()
    assert rig.take() == [GET_ERRORS, OFF]
    assert rig.hw.state == "off"
    assert f"0x{errors:04x}" in rig.hw.status()["error"]


def test_a_stall_is_a_fault_and_never_resumes():
    rig = Rig()
    running(rig)
    rig.tick(dt=STALL_FAULT_S + DT)
    assert rig.take() == [OFF]  # nothing else is sent after the gap
    assert rig.hw.state == "off"
    assert "stalled" in rig.hw.status()["error"]
    rig.run(5)
    assert rig.take() == []


def test_a_stall_under_the_limit_is_fine():
    rig = Rig()
    running(rig)
    rig.tick(dt=STALL_FAULT_S - DT)
    assert rig.hw.state == "running"


def test_write_failure_disconnects():
    rig = Rig()
    running(rig)
    rig.port.fail_writes = True
    rig.tick()
    assert rig.hw.state == "disconnected"
    assert not rig.port.is_open
    error = rig.hw.status()["error"]
    assert "timeout" in error.lower()
    assert "could not turn" in error.lower()  # the Off failed too


def test_lost_reply_disconnects():
    rig = Rig()
    running(rig)
    rig.port.replies[GET_ERRORS] = b""
    rig.tick()
    assert rig.take() == [GET_ERRORS, OFF]
    assert rig.hw.state == "disconnected"
    assert not rig.port.is_open


def test_wrong_size_frame_while_armed_is_a_fault():
    rig = Rig()
    running(rig)
    limited = Frame(999, 50.0, 2, 4, [0.5] * 8)
    rig.hw.output(limited)
    assert rig.take() == [OFF]
    assert rig.hw.state == "off"


def test_failed_off_at_disconnect_is_reported():
    rig = Rig()
    rig.armed()
    rig.port.fail_writes = True
    rig.hw.disconnect()
    assert rig.hw.state == "disconnected"
    assert not rig.port.is_open
    assert "could not turn" in rig.hw.status()["error"].lower()


def test_disconnect_during_stopping():
    rig = Rig()
    running(rig)
    rig.run(10, heights=[1.0] * 8)
    rig.hw.stop()
    rig.run(1, heights=[1.0] * 8)
    assert rig.hw.state == "stopping"
    rig.take()
    rig.hw.disconnect()
    assert rig.take() == [OFF]
    assert rig.hw.state == "disconnected"
    assert rig.hw.status()["error"] is None


def test_fault_stays_latched_until_a_successful_rearm():
    rig = Rig()
    running(rig)
    rig.register.errors = 0x0020
    rig.tick()
    error = rig.hw.status()["error"]
    rig.hw.disconnect()
    assert rig.hw.status()["error"] == error  # a disconnect doesn't clear it
    rig.port = FakeSerial(replies={GET_ERRORS: rig.register})
    rig.seen = 0
    rig.register.errors = 0x0001
    with pytest.raises(HardwareError):
        rig.arm()  # a failed rearm doesn't clear it either: it records the new reason
    assert "0x0001" in rig.hw.status()["error"]


def test_rearm_after_a_fault():
    rig = Rig()
    running(rig)
    rig.register.errors = 0x0020
    rig.tick()
    assert rig.hw.state == "off"
    rig.take()
    rig.register.errors = 0x0020  # left over from the fault: stale at connect
    rig.arm()
    assert rig.hw.status()["error"] is None
    assert rig.hw.state == "arming"
    rig.run(3)
    # Check at connect, then every channel switches on again one at a time.
    assert rig.take() == [GET_ERRORS] + ticks(arming(1), 2) + ticks(arming(2))


# --- logging --------------------------------------------------------------------------


def test_slow_transactions_are_logged(caplog):
    rig = Rig()
    running(rig)
    real_write = rig.port.write

    def slow_write(data):
        rig.clock.now += 0.03
        return real_write(data)

    rig.port.write = slow_write
    with caplog.at_level(logging.WARNING, logger="kinetic.hardware"):
        rig.tick()
    assert any("ms" in r.getMessage() and r.levelno == logging.WARNING for r in caplog.records)


def test_faults_are_logged(caplog):
    rig = Rig()
    running(rig)
    rig.register.errors = 0x0020
    with caplog.at_level(logging.ERROR, logger="kinetic.hardware"):
        rig.tick()
    assert any("0x0020" in r.getMessage() for r in caplog.records)
