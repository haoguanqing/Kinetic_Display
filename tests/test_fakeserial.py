import pytest
import serial

from kinetic.fakeserial import ErrorRegister, FakeSerial
from kinetic.maestro import SERIAL_TIMEOUT_ERROR


def test_records_every_write():
    port = FakeSerial()
    assert port.write(b"\x84\x00") == 2
    port.write(bytearray(b"\x70\x2e"))
    assert port.writes == [b"\x84\x00", b"\x70\x2e"]
    assert port.written == b"\x84\x00\x70\x2e"


def test_scripted_reply_follows_its_command():
    port = FakeSerial(replies={b"\xa1": b"\x00\x00"})
    assert port.read(2) == b""
    port.write(b"\xa1")
    assert port.read(1) == b"\x00"
    assert port.read(5) == b"\x00"
    assert port.read(1) == b""


def test_reset_input_buffer_drops_pending_bytes():
    port = FakeSerial(pending=b"\x01\x02")
    port.reset_input_buffer()
    assert port.read(2) == b""


def test_context_manager_closes():
    with FakeSerial() as port:
        assert port.is_open
    assert not port.is_open
    with pytest.raises(serial.SerialException):
        port.write(b"\x00")


def test_closed_port_refuses_reads_like_pyserial():
    port = FakeSerial(pending=b"\x00\x00")
    port.close()
    with pytest.raises(serial.PortNotOpenError):
        port.read(2)
    with pytest.raises(serial.PortNotOpenError):
        port.reset_input_buffer()


def test_callable_reply_is_asked_on_every_matching_write():
    answers = iter([b"\x01", b"\x02"])
    port = FakeSerial(replies={b"\xa1": lambda: next(answers)})
    port.write(b"\xa1")
    port.write(b"\xa1")
    assert port.read(2) == b"\x01\x02"


def test_error_register_replies_low_byte_first_and_clears():
    register = ErrorRegister(0x0120)
    port = FakeSerial(replies={b"\xa1": register})
    port.write(b"\xa1")
    assert port.read(2) == b"\x20\x01"
    port.write(b"\xa1")
    assert port.read(2) == b"\x00\x00"
    register.errors |= SERIAL_TIMEOUT_ERROR
    port.write(b"\xa1")
    assert port.read(2) == b"\x20\x00"


def test_unrecorded_port_still_answers():
    port = FakeSerial(replies={b"\xa1": b"\x00\x00"}, record=False)
    port.write(b"\xa1")
    assert port.writes == []
    assert port.read(2) == b"\x00\x00"


def test_failing_writes_raise_like_pyserial_and_are_not_recorded():
    port = FakeSerial()
    port.fail_writes = True
    with pytest.raises(serial.SerialTimeoutException):
        port.write(b"\x84\x00\x00\x00")
    assert port.writes == []
