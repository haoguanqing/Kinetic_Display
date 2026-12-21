import json
import threading
import time

import pytest

from kinetic.fakeserial import ErrorRegister, FakeSerial
from kinetic.jog import Heartbeat, main

GET_ERRORS = bytes.fromhex("a1")
# Channel 3 targets. Quarter-microseconds split into low and high seven bits by hand.
T1500 = bytes.fromhex("84 03 70 2e")  # 6000 = 46 * 128 + 112
T1505 = bytes.fromhex("84 03 04 2f")  # 6020 = 47 * 128 + 4
T1555 = bytes.fromhex("84 03 4c 30")  # 6220 = 48 * 128 + 76
T1530 = bytes.fromhex("84 03 68 2f")  # 6120 = 47 * 128 + 104
T1900 = bytes.fromhex("84 03 30 3b")  # 7600 = 59 * 128 + 48
T1150 = bytes.fromhex("84 03 78 23")  # 4600 = 35 * 128 + 120
T1100 = bytes.fromhex("84 03 30 22")  # 4400 = 34 * 128 + 48
T1501 = bytes.fromhex("84 03 74 2e")  # 6004 = 46 * 128 + 116
OFF = bytes.fromhex("84 03 00 00")


def checked(*targets):
    """Each target as jog sends it during a session: a strict Get Errors first, then the target."""
    return [w for target in targets for w in (GET_ERRORS, target)]


class NoHeartbeat:
    """Stands in for Heartbeat: keeps the beat function so a test can fire it by hand."""

    instances = []

    def __init__(self, beat, *, on_error):
        self.beat = beat
        self.on_error = on_error
        self.error = None
        self.running = False
        NoHeartbeat.instances.append(self)

    def __enter__(self):
        self.running = True
        return self

    def __exit__(self, *exc):
        self.running = False

    def fail(self, error):
        """What Heartbeat does when a beat raises: keep the error and report it at once."""
        self.error = error
        self.on_error(error)

    def beat_like_heartbeat(self):
        try:
            self.beat()
        except Exception as e:
            self.fail(e)


class Session:
    def __init__(self, tmp_path, errors=0, reply=None):
        """errors: the Maestro's error register at start. reply: a fixed Get Errors reply instead."""
        self.register = ErrorRegister(errors)
        self.port = FakeSerial(replies={GET_ERRORS: self.register if reply is None else reply})
        self.opened = []
        self.lines = []
        self.calibration = tmp_path / "calibration" / "calibration.json"

    def args(self, **overrides):
        values = {
            "--port": "FAKE0",
            "--channel": "3",
            "--position": "2",
            "--start-us": "1500",
            "--min-us": "1100",
            "--max-us": "1900",
            "--calibration": str(self.calibration),
        }
        values.update(overrides)
        out = []
        for key, value in values.items():
            if value is not None:
                out += [key, value]
        return out

    def open_port(self, name):
        self.opened.append(name)
        return self.port

    def run(self, inputs, **overrides):
        NoHeartbeat.instances.clear()
        script = iter(inputs)

        def input_fn(prompt):
            item = next(script, EOFError)
            if isinstance(item, type) and issubclass(item, BaseException):
                raise item
            if callable(item):
                return item()
            return item

        return main(
            self.args(**overrides),
            open_port=self.open_port,
            input_fn=input_fn,
            out=self.lines.append,
            heartbeat=NoHeartbeat,
        )

    @property
    def text(self):
        return "\n".join(self.lines)

    def saved(self):
        return json.loads(self.calibration.read_text(encoding="utf-8"))


def test_calibrating_one_position_end_to_end(tmp_path):
    s = Session(tmp_path)
    code = s.run(
        [
            "+",  # 1505
            "step 25",
            "+2",  # 1555
            "-",  # 1530
            "goto 5000",  # clamped to the max, 1900
            "mark retracted 12.4",
            "goto 1150",
            "mark extended 31.5",
            "goto 1500",
            "mark mid 21.9",
            "save",
            "quit",
        ]
    )
    assert code == 0
    assert s.opened == ["FAKE0"]
    assert s.port.writes == [GET_ERRORS] + checked(T1500, T1505, T1555, T1530, T1900, T1150, T1500) + [OFF]
    assert not s.port.is_open
    assert s.saved() == {
        "version": 1,
        "positions": [
            {
                "position": 2,
                "channel": 3,
                "retracted_us": 1900.0,
                "extended_us": 1150.0,
                "retracted_mm": 12.4,
                "extended_mm": 31.5,
                "mid_us": 1500.0,
                "mid_mm": 21.9,
            }
        ],
        "shared_range_mm": None,
    }
    assert "clamp" in s.text


def test_heartbeat_resends_the_current_target(tmp_path):
    s = Session(tmp_path)

    def beat_twice():
        hb = NoHeartbeat.instances[0]
        assert hb.running
        hb.beat()
        hb.beat()
        return "show"

    s.run(["goto 1100", beat_twice, "quit"])
    assert s.port.writes == [GET_ERRORS] + checked(T1500, T1100, T1100, T1100) + [OFF]


def test_steps_never_pass_the_limits(tmp_path):
    s = Session(tmp_path)
    s.run(["step 25", "-20", "quit"])  # 1500 - 500 would be 1000; stops at 1100
    assert s.port.writes == [GET_ERRORS] + checked(T1500, T1100) + [OFF]


def test_step_of_one(tmp_path):
    s = Session(tmp_path)
    s.run(["step 1", "+", "quit"])
    assert s.port.writes == [GET_ERRORS] + checked(T1500, T1501) + [OFF]


def test_goto_rounds_to_quarter_microseconds(tmp_path):
    s = Session(tmp_path)
    T1530_5 = bytes.fromhex("84 03 6a 2f")  # 6122 = 47 * 128 + 106
    s.run(["goto 1500.1", "goto 1530.4", "mark retracted 12", "quit"])
    # 1500.1 is sent as 1500, which is already the target: nothing new to write.
    assert s.port.writes == [GET_ERRORS] + checked(T1500, T1530_5) + [OFF]
    assert "retracted: 1530.5 us" in s.text
    assert "rounded" in s.text


def test_huge_goto_clamps(tmp_path):
    s = Session(tmp_path)
    s.run(["goto 1e308", "goto -1e308", "quit"])
    assert s.port.writes == [GET_ERRORS] + checked(T1500, T1900, T1100) + [OFF]


def test_off_and_on(tmp_path):
    s = Session(tmp_path)
    s.run(["goto 1150", "off", "+", "goto 1500", "mark retracted 10", "on", "quit"])
    # While off, moves and marks are refused; "on" resumes at the last target.
    assert s.port.writes == [GET_ERRORS] + checked(T1500, T1150, OFF, T1150) + [OFF]
    assert "off" in s.text.lower()


def test_heartbeat_while_off_sends_zero(tmp_path):
    s = Session(tmp_path)

    def beat():
        NoHeartbeat.instances[0].beat()
        return "show"

    s.run(["off", beat, "quit"])
    assert s.port.writes == [GET_ERRORS] + checked(T1500, OFF, OFF) + [OFF]


@pytest.mark.parametrize(
    "command",
    [
        "",
        "dance",
        "step 7",
        "step",
        "step five",
        "goto",
        "goto nan",
        "goto inf",
        "goto 1e400",
        "goto abc",
        "goto 1500 1600",
        "+x",
        "+0",
        "-1000",
        "mark",
        "mark foo 12",
        "mark retracted",
        "mark retracted nan",
        "mark retracted abc",
    ],
)
def test_bad_commands_move_nothing(tmp_path, command):
    s = Session(tmp_path)
    s.run([command, "quit"])
    assert s.port.writes == [GET_ERRORS] + checked(T1500) + [OFF]
    assert not s.calibration.exists()


def test_help_lists_the_commands(tmp_path):
    s = Session(tmp_path)
    s.run(["help", "quit"])
    for word in ("goto", "step", "mark", "save", "off", "on", "quit"):
        assert word in s.text


def test_save_needs_both_endpoints(tmp_path):
    s = Session(tmp_path)
    s.run(["mark retracted 12.4", "save", "quit"])
    assert not s.calibration.exists()
    assert "extended" in s.text


def test_save_rejects_an_invalid_entry(tmp_path):
    s = Session(tmp_path)
    # Both marks at the same pulse: the entry is invalid and nothing is written.
    s.run(["mark retracted 12.4", "mark extended 31.5", "save", "quit"])
    assert not s.calibration.exists()


def existing_entry(position, channel):
    return {
        "position": position,
        "channel": channel,
        "retracted_us": 1000.0,
        "extended_us": 2000.0,
        "retracted_mm": 10.0,
        "extended_mm": 30.0,
    }


def write_calibration(path, positions):
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {"version": 1, "positions": positions, "shared_range_mm": None}
    path.write_text(json.dumps(data), encoding="utf-8")
    return path.read_bytes()


def test_save_merges_into_an_existing_file(tmp_path):
    s = Session(tmp_path)
    write_calibration(s.calibration, [existing_entry(0, 0), existing_entry(5, 5)])
    s.run(["goto 1150", "mark retracted 11", "goto 1900", "mark extended 30", "save", "quit"])
    positions = s.saved()["positions"]
    assert [p["position"] for p in positions] == [0, 2, 5]
    assert positions[0] == existing_entry(0, 0)
    assert positions[2] == existing_entry(5, 5)
    assert positions[1] == {
        "position": 2,
        "channel": 3,
        "retracted_us": 1150.0,
        "extended_us": 1900.0,
        "retracted_mm": 11.0,
        "extended_mm": 30.0,
    }


@pytest.mark.parametrize(
    ("existing", "named"),
    [
        (existing_entry(5, 3), "position 5"),  # channel 3 already drives position 5
        (existing_entry(2, 6), "channel 6"),  # position 2 is already wired to channel 6
    ],
)
def test_channel_map_conflict_stops_before_opening_the_port(tmp_path, capsys, existing, named):
    s = Session(tmp_path)
    before = write_calibration(s.calibration, [existing])
    with pytest.raises(SystemExit) as exit_info:
        s.run(["+", "quit"])
    assert exit_info.value.code == 2
    assert s.opened == []
    assert s.calibration.read_bytes() == before
    err = capsys.readouterr().err
    assert named in err
    assert "calibration" in err.lower()


def test_recalibrating_a_mapped_position_on_its_own_channel(tmp_path):
    s = Session(tmp_path)
    write_calibration(s.calibration, [existing_entry(2, 3)])
    s.run(["goto 1150", "mark retracted 11", "goto 1900", "mark extended 30", "save", "quit"])
    [saved] = s.saved()["positions"]
    assert (saved["retracted_us"], saved["extended_us"], saved["retracted_mm"]) == (1150.0, 1900.0, 11.0)


def test_invalid_calibration_file_stops_before_opening_the_port(tmp_path, capsys):
    s = Session(tmp_path)
    s.calibration.parent.mkdir(parents=True)
    s.calibration.write_text("{", encoding="utf-8")
    with pytest.raises(SystemExit) as exit_info:
        s.run(["quit"])
    assert exit_info.value.code == 1
    assert s.opened == []
    assert "calibration" in capsys.readouterr().err.lower()


def test_controller_errors_stop_before_moving(tmp_path, capsys):
    s = Session(tmp_path, errors=0x0001)
    with pytest.raises(SystemExit) as exit_info:
        s.run(["+", "quit"])
    assert exit_info.value.code == 1
    assert s.port.writes == [GET_ERRORS]
    assert "0x0001" in capsys.readouterr().err


def test_stale_serial_timeout_is_ignored(tmp_path):
    # Left over from before this session: ignored at startup only.
    s = Session(tmp_path, errors=0x0020)
    assert s.run(["quit"]) == 0
    assert s.port.writes == [GET_ERRORS] + checked(T1500) + [OFF]


@pytest.mark.parametrize("errors", [0x0020, 0x0001, 0x0100])
def test_error_before_a_command_stops_without_moving(tmp_path, errors):
    # A serial timeout during the session means the controller already switched pulses off; the next
    # target would switch them on again at full speed. So it stops, and needs a restart.
    s = Session(tmp_path)

    def fault_then_step():
        s.register.errors = errors
        return "+"

    assert s.run([fault_then_step, "quit"]) == 1
    assert s.port.writes == [GET_ERRORS] + checked(T1500) + [GET_ERRORS, OFF]
    assert f"0x{errors:04x}" in s.text
    assert "restart" in s.text.lower()


def test_serial_timeout_during_the_session_is_named(tmp_path):
    s = Session(tmp_path)

    def timeout_then_step():
        s.register.errors = 0x0020
        return "+"

    s.run([timeout_then_step, "quit"])
    assert "serial timeout" in s.text.lower()


def test_error_found_by_the_heartbeat_stops(tmp_path):
    s = Session(tmp_path)

    def fault_during_a_beat():
        s.register.errors = 0x0020
        NoHeartbeat.instances[0].beat_like_heartbeat()
        assert "0x0020" in s.text  # announced at once
        return "+"

    assert s.run([fault_during_a_beat, "quit"]) == 1
    assert s.port.writes == [GET_ERRORS] + checked(T1500) + [GET_ERRORS, OFF]


def test_lost_reply_during_the_session_stops(tmp_path):
    s = Session(tmp_path)

    def stop_replying():
        s.port.replies[GET_ERRORS] = b""
        return "+"

    assert s.run([stop_replying, "quit"]) == 1
    assert s.port.writes == [GET_ERRORS] + checked(T1500) + [GET_ERRORS, OFF]
    assert "Command Port" in s.text


def test_no_reply_is_not_a_maestro(tmp_path, capsys):
    s = Session(tmp_path, reply=b"")
    with pytest.raises(SystemExit) as exit_info:
        s.run(["quit"])
    assert exit_info.value.code == 1
    assert s.port.writes == [GET_ERRORS]
    assert "Command Port" in capsys.readouterr().err


@pytest.mark.parametrize("ending", [EOFError, KeyboardInterrupt])
def test_end_of_input_or_ctrl_c_sends_zero(tmp_path, ending):
    s = Session(tmp_path)
    assert s.run(["+", ending]) == 0
    assert s.port.writes == [GET_ERRORS] + checked(T1500, T1505) + [OFF]


def test_write_failure_stops_with_an_error(tmp_path):
    s = Session(tmp_path)

    def break_port():
        s.port.fail_writes = True
        return "+"

    assert s.run([break_port, "quit"]) == 1
    assert s.port.writes == [GET_ERRORS] + checked(T1500)
    assert "write" in s.text.lower()


def test_failed_off_at_exit_is_reported_and_fails(tmp_path):
    s = Session(tmp_path)

    def quit_with_a_broken_port():
        s.port.fail_writes = True
        return "quit"

    assert s.run(["+", quit_with_a_broken_port]) == 1
    assert s.port.writes == [GET_ERRORS] + checked(T1500, T1505)
    assert "could not turn channel 3 off" in s.text.lower()
    assert "power" in s.text.lower()


def test_failed_off_does_not_hide_the_original_error(tmp_path):
    s = Session(tmp_path)

    class Interrupt(BaseException):
        pass

    def interrupt_this_write_and_fail_the_next():
        real_write = s.port.write

        def write(data):
            s.port.write = real_write
            s.port.fail_writes = True
            raise Interrupt

        s.port.write = write
        return "+"

    with pytest.raises(Interrupt):
        s.run([interrupt_this_write_and_fail_the_next, "quit"])
    assert s.port.writes == [GET_ERRORS] + checked(T1500)
    assert "could not turn channel 3 off" in s.text.lower()


def test_heartbeat_failure_is_announced_at_once(tmp_path):
    s = Session(tmp_path)

    def fails_while_waiting_then_ctrl_d():
        NoHeartbeat.instances[0].fail(OSError("device unplugged"))
        assert "device unplugged" in s.text  # shown while the prompt is still waiting
        raise EOFError

    assert s.run([fails_while_waiting_then_ctrl_d]) == 1
    assert s.port.writes == [GET_ERRORS] + checked(T1500) + [OFF]


def test_heartbeat_failure_fails_a_normal_quit(tmp_path):
    s = Session(tmp_path)

    def fails_then_quit():
        NoHeartbeat.instances[0].fail(OSError("device unplugged"))
        return "quit"

    assert s.run([fails_then_quit]) == 1


def test_heartbeat_failure_blocks_further_movement(tmp_path):
    s = Session(tmp_path)

    def heartbeat_failed():
        NoHeartbeat.instances[0].fail(OSError("device unplugged"))
        return "+"

    assert s.run([heartbeat_failed, "quit"]) == 1
    assert s.port.writes == [GET_ERRORS] + checked(T1500) + [OFF]
    assert "device unplugged" in s.text


@pytest.mark.parametrize(
    "overrides",
    [
        {"--min-us": "1900", "--max-us": "1100"},
        {"--min-us": "1500", "--max-us": "1500"},
        {"--start-us": "1000"},  # below min
        {"--start-us": "2000"},  # above max
        {"--start-us": "nan"},
        {"--min-us": "0"},
        {"--max-us": "inf"},
        {"--max-us": "4096"},
        # Limits and the start must be whole quarter-microseconds, as the Maestro receives them.
        {"--start-us": "1500.1"},
        {"--min-us": "1100.3"},
        {"--max-us": "1899.9"},
        {"--channel": "8"},
        {"--channel": "-1"},
        {"--position": "8"},
        {"--port": None},
        {"--start-us": None},
        {"--min-us": None},
        {"--max-us": None},
        {"--channel": None},
        {"--position": None},
    ],
)
def test_rejects_bad_arguments_before_opening_a_port(tmp_path, overrides):
    s = Session(tmp_path)
    with pytest.raises(SystemExit) as exit_info:
        s.run(["quit"], **overrides)
    assert exit_info.value.code == 2
    assert s.opened == []


# --- Heartbeat, with a real thread ---------------------------------------------


def test_heartbeat_beats_until_stopped():
    beats = []
    enough = threading.Event()

    def beat():
        beats.append(time.monotonic())
        if len(beats) >= 3:
            enough.set()

    with Heartbeat(beat, interval_s=0.001, on_error=lambda e: None) as hb:
        assert enough.wait(5)
    count = len(beats)
    time.sleep(0.02)
    assert len(beats) == count
    assert hb.error is None


def test_heartbeat_records_a_failure_reports_it_and_stops():
    calls = []
    reported = []
    failed = threading.Event()

    def beat():
        calls.append(1)
        raise OSError("gone")

    def on_error(e):
        reported.append(e)
        failed.set()

    with Heartbeat(beat, interval_s=0.001, on_error=on_error) as hb:
        assert failed.wait(5)
        time.sleep(0.02)
    assert calls == [1]
    assert isinstance(hb.error, OSError)
    assert reported == [hb.error]
