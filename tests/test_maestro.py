import pytest

from kinetic.fakeserial import FakeSerial
from kinetic.maestro import (
    SERIAL_TIMEOUT_ERROR,
    MaestroError,
    MaestroFault,
    check_errors,
    get_errors,
    multi_packet,
    packet,
    quarter_us,
    unexpected_errors,
)

# --- quarter-microseconds ----------------------------------------------------


@pytest.mark.parametrize(
    ("pulse_us", "expected"),
    [
        (0, 0),
        (1500, 6000),
        (1500.25, 6001),
        (1500.2, 6001),  # 6000.8 rounds to nearest
        (1500.1, 6000),  # 6000.4
        (4095.75, 0x3FFF),  # largest target the protocol can carry
    ],
)
def test_quarter_us(pulse_us, expected):
    assert quarter_us(pulse_us) == expected


@pytest.mark.parametrize(
    "pulse_us",
    [-0.25, -1, 4096, 4095.875, float("nan"), float("inf"), float("-inf"), True, None, "1500", 10**400],
)
def test_quarter_us_rejects(pulse_us):
    with pytest.raises(ValueError):
        quarter_us(pulse_us)


@pytest.mark.parametrize("pulse_us", [-0.1, -0.01, 4095.8, 4095.76])
def test_quarter_us_checks_bounds_before_rounding(pulse_us):
    # -0.1 would round to 0 (Off), 4095.8 to the largest target: both are outside the range asked for.
    with pytest.raises(ValueError):
        quarter_us(pulse_us)


@pytest.mark.parametrize("pulse_us", [0.1, 0.125, 1e-9])
def test_quarter_us_never_turns_a_pulse_into_off(pulse_us):
    with pytest.raises(ValueError):
        quarter_us(pulse_us)


def test_smallest_pulse():
    assert quarter_us(0.25) == 1
    assert packet(0, 0.25) == bytes.fromhex("84 00 01 00")


# --- Set Target --------------------------------------------------------------


@pytest.mark.parametrize(
    ("channel", "pulse_us", "expected_hex"),
    [
        (0, 1500, "84 00 70 2e"),
        (7, 1000.25, "84 07 21 1f"),  # 4001 = 31 * 128 + 33
        (3, 0, "84 03 00 00"),  # pulses off
        (5, 4095.75, "84 05 7f 7f"),
        (2, 1900, "84 02 30 3b"),  # 7600 = 59 * 128 + 48
    ],
)
def test_set_target_bytes(channel, pulse_us, expected_hex):
    assert packet(channel, pulse_us) == bytes.fromhex(expected_hex)


@pytest.mark.parametrize("channel", [-1, 8, 24, 1.0, True, None, "0"])
def test_set_target_rejects_channels_outside_the_prototype(channel):
    with pytest.raises(ValueError):
        packet(channel, 1500)


def test_set_target_rejects_bad_pulse():
    with pytest.raises(ValueError):
        packet(0, float("nan"))


# --- Set Multiple Targets ----------------------------------------------------


def test_set_multiple_targets_bytes():
    assert multi_packet(0, [1500, 1500]) == bytes.fromhex("9f 02 00 70 2e 70 2e")
    # 1000 us = 4000 = 31 * 128 + 32; 2000 us = 8000 = 62 * 128 + 64
    assert multi_packet(2, [1000, 2000, 1500]) == bytes.fromhex("9f 03 02 20 1f 40 3e 70 2e")
    assert multi_packet(7, (0,)) == bytes.fromhex("9f 01 07 00 00")


def test_set_multiple_targets_all_eight():
    assert multi_packet(0, [1500] * 8) == bytes.fromhex("9f 08 00" + " 70 2e" * 8)


@pytest.mark.parametrize(
    ("first_channel", "pulses_us"),
    [
        (0, []),
        (1, [1500] * 8),  # runs past channel 7
        (7, [1500, 1500]),
        (-1, [1500]),
        (8, [1500]),
        (True, [1500]),
        (0.0, [1500]),
        (0, [1500] * 9),
        (0, [1500, float("nan")]),
        (0, [1500, 5000]),
        (0, "ab"),  # not a sequence of pulses
        (0, iter([1500])),
        (0, 1500),
    ],
)
def test_set_multiple_targets_rejects(first_channel, pulses_us):
    with pytest.raises(ValueError):
        multi_packet(first_channel, pulses_us)


# --- Get Errors --------------------------------------------------------------


def test_get_errors_low_byte_first():
    port = FakeSerial(replies={b"\xa1": b"\x01\x02"})
    assert get_errors(port) == 0x0201
    assert port.writes == [b"\xa1"]


def test_get_errors_discards_stale_input():
    port = FakeSerial(replies={b"\xa1": b"\x20\x00"}, pending=b"\xff\xff")
    assert get_errors(port) == 0x0020


@pytest.mark.parametrize("reply", [b"", b"\x00"])
def test_get_errors_without_a_full_reply(reply):
    port = FakeSerial(replies={b"\xa1": reply})
    with pytest.raises(RuntimeError, match="Command Port"):
        get_errors(port)


def test_get_errors_without_a_reply_is_a_maestro_error():
    with pytest.raises(MaestroError):
        get_errors(FakeSerial())
    assert issubclass(MaestroError, RuntimeError)


def test_check_errors_passes_a_clear_register():
    port = FakeSerial(replies={b"\xa1": b"\x00\x00"})
    assert check_errors(port) is None


@pytest.mark.parametrize(("reply", "errors"), [(b"\x20\x00", 0x0020), (b"\x01\x00", 0x0001), (b"\x00\x01", 0x0100)])
def test_check_errors_counts_every_bit_including_the_timeout(reply, errors):
    # Once a session has started, a serial timeout is a real fault, not a stale one.
    with pytest.raises(MaestroFault) as info:
        check_errors(FakeSerial(replies={b"\xa1": reply}))
    assert info.value.errors == errors
    assert f"0x{errors:04x}" in str(info.value)
    assert isinstance(info.value, MaestroError)


def test_maestro_fault_names_the_serial_timeout():
    assert "serial timeout" in str(MaestroFault(0x0020)).lower()
    assert "serial timeout" not in str(MaestroFault(0x0001)).lower()


def test_serial_timeout_bit():
    assert SERIAL_TIMEOUT_ERROR == 0x0020


@pytest.mark.parametrize(
    ("reply", "expected"),
    [
        (b"\x00\x00", 0),
        (b"\x20\x00", 0),  # a stale serial timeout is expected after any idle period
        (b"\x21\x00", 0x0001),
        (b"\x20\x01", 0x0100),
    ],
)
def test_unexpected_errors_ignores_the_serial_timeout(reply, expected):
    assert unexpected_errors(FakeSerial(replies={b"\xa1": reply})) == expected
