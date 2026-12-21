import pytest

from kinetic.bench import main
from kinetic.fakeserial import ErrorRegister, FakeSerial

ARGS = ["--port", "FAKE0", "--low-us", "1200", "--center-us", "1500", "--high-us", "1800"]
GET_ERRORS = bytes.fromhex("a1")
MID = bytes.fromhex("84 00 70 2e")  # 1500 us = 6000
LOW = bytes.fromhex("84 00 40 25")  # 1200 us = 4800 = 37 * 128 + 64
HIGH = bytes.fromhex("84 00 20 38")  # 1800 us = 7200 = 56 * 128 + 32
OFF = bytes.fromhex("84 00 00 00")


def checked(*targets):
    """Each target as bench sends it once moving: a strict Get Errors first, then the target."""
    return [w for target in targets for w in (GET_ERRORS, target)]


FULL_RUN = [GET_ERRORS] + checked(*[MID] * 10, *[LOW] * 10, *[HIGH] * 10, *[MID] * 10)


def maestro(errors=0):
    register = ErrorRegister(errors)
    return FakeSerial(replies={GET_ERRORS: register}), register


class Opener:
    def __init__(self, port):
        self.port = port
        self.names = []

    def __call__(self, name):
        self.names.append(name)
        return self.port


def run(args=ARGS, errors=0, sleep=None):
    port, _ = maestro(errors)
    opener = Opener(port)
    sleeps = []
    code = main(args, open_port=opener, sleep=sleep or sleeps.append)
    assert code == 0
    return port, opener, sleeps


def test_full_run_byte_stream():
    port, opener, sleeps = run()
    assert opener.names == ["FAKE0"]
    # Each pose is re-sent every 100 ms for one second, so the serial timeout never fires, and the
    # error register is checked before every send.
    assert port.writes == FULL_RUN + [OFF]
    assert sleeps == [0.1] * 40
    assert not port.is_open


def test_ignores_a_stale_serial_timeout():
    port, _, _ = run(errors=0x0020)
    assert port.writes == FULL_RUN + [OFF]


@pytest.mark.parametrize("errors", [0x0021, 0x0100])
def test_other_errors_stop_before_moving(errors, capsys):
    port, _ = maestro(errors)
    with pytest.raises(SystemExit) as exit_info:
        main(ARGS, open_port=Opener(port), sleep=lambda s: None)
    assert exit_info.value.code == 1
    assert port.writes == [GET_ERRORS]
    assert "errors 0x" in capsys.readouterr().err


@pytest.mark.parametrize("errors", [0x0020, 0x0001])
def test_error_while_running_stops_and_turns_off(errors, capsys):
    # A serial timeout once moving means the controller already switched pulses off; the next target
    # would switch them on again at full speed. So it stops, and needs a restart.
    port, register = maestro()
    sleeps = []

    def sleep(s):
        sleeps.append(s)
        if len(sleeps) == 15:
            register.errors = errors

    assert main(ARGS, open_port=Opener(port), sleep=sleep) == 1
    assert port.writes == [GET_ERRORS] + checked(*[MID] * 10, *[LOW] * 5) + [GET_ERRORS, OFF]
    err = capsys.readouterr().err
    assert f"0x{errors:04x}" in err
    assert "restart" in err.lower()


def test_serial_timeout_while_running_is_named(capsys):
    port, register = maestro()

    def sleep(s):
        register.errors = 0x0020

    assert main(ARGS, open_port=Opener(port), sleep=sleep) == 1
    assert "serial timeout" in capsys.readouterr().err.lower()


def test_lost_reply_while_running_stops(capsys):
    port, _ = maestro()

    def sleep(s):
        port.replies[GET_ERRORS] = b""

    assert main(ARGS, open_port=Opener(port), sleep=sleep) == 1
    assert port.writes == [GET_ERRORS] + checked(MID) + [GET_ERRORS, OFF]
    assert "Command Port" in capsys.readouterr().err


def test_no_reply_is_not_a_maestro(capsys):
    port = FakeSerial()
    with pytest.raises(SystemExit) as exit_info:
        main(ARGS, open_port=Opener(port), sleep=lambda s: None)
    assert exit_info.value.code == 1
    assert port.writes == [GET_ERRORS]
    assert "Command Port" in capsys.readouterr().err


def test_interrupt_still_sends_zero():
    port, _ = maestro()
    sleeps = []

    def sleep(s):
        sleeps.append(s)
        if len(sleeps) == 3:
            raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        main(ARGS, open_port=Opener(port), sleep=sleep)
    assert port.writes == [GET_ERRORS] + checked(MID, MID, MID) + [OFF]


def test_failed_final_zero_does_not_hide_the_original_error(capsys):
    port, _ = maestro()

    def sleep(s):
        port.fail_writes = True
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        main(ARGS, open_port=Opener(port), sleep=sleep)
    assert port.writes == [GET_ERRORS] + checked(MID)
    assert "could not turn channel 0 off" in capsys.readouterr().err.lower()


def test_failed_final_zero_after_a_normal_run_is_reported_and_fails(capsys):
    port, _ = maestro()
    sleeps = []

    def sleep(s):
        sleeps.append(s)
        if len(sleeps) == 40:  # after the last hold: only the Off command fails
            port.fail_writes = True

    assert main(ARGS, open_port=Opener(port), sleep=sleep) == 1
    assert port.writes == FULL_RUN
    err = capsys.readouterr().err.lower()
    assert "could not turn channel 0 off" in err
    assert "power" in err


@pytest.mark.parametrize(
    "pulses",
    [
        ["1500", "1200", "1800"],  # out of order
        ["1200", "1200", "1800"],
        ["0", "1500", "1800"],
        ["-5", "1500", "1800"],
        ["1200", "1500", "nan"],
        ["1200", "1500", "inf"],
        ["1200", "1500", "4096"],  # beyond the protocol
        ["1200", "1500", "1500.1"],  # both are sent as 6000 quarter-microseconds
        ["0.1", "1500", "1800"],  # would be sent as 0, which is Off
        ["abc", "1500", "1800"],
    ],
)
def test_rejects_bad_pulse_limits_before_opening_a_port(pulses):
    low, center, high = pulses
    port = FakeSerial()
    opener = Opener(port)
    with pytest.raises(SystemExit) as exit_info:
        main(
            ["--port", "FAKE0", "--low-us", low, "--center-us", center, "--high-us", high],
            open_port=opener,
            sleep=lambda s: None,
        )
    assert exit_info.value.code == 2
    assert opener.names == []


@pytest.mark.parametrize("missing", ["--port", "--low-us", "--center-us", "--high-us"])
def test_every_argument_is_required(missing):
    i = ARGS.index(missing)
    args = ARGS[:i] + ARGS[i + 2 :]
    opener = Opener(FakeSerial())
    with pytest.raises(SystemExit) as exit_info:
        main(args, open_port=opener, sleep=lambda s: None)
    assert exit_info.value.code == 2
    assert opener.names == []
