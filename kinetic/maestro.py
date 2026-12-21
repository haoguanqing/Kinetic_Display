"""Pololu Maestro compact-protocol commands for the 1 x 8 prototype (guide §6).

Targets are in quarter-microseconds; a target of 0 turns that channel's pulses off. The prototype
uses channels 0-7 only.
"""

from collections.abc import Sequence

import serial

from kinetic.engine import is_finite_number

CHANNELS = 8
MAX_PULSE_US = 0x3FFF / 4  # the largest target 14 bits of quarter-microseconds can carry
SERIAL_TIMEOUT_ERROR = 1 << 5  # expected after any idle period once the serial timeout is set
RESEND_S = 0.1  # how often tools re-send a held target, well inside the Maestro's serial timeout

SET_TARGET = 0x84
SET_MULTIPLE_TARGETS = 0x9F  # Mini Maestro only
GET_ERRORS = 0xA1


def quarter_us(pulse_us):
    """The target the Maestro receives, in quarter-microseconds. Only an exact 0 encodes as Off."""
    if not is_finite_number(pulse_us):
        raise ValueError("Invalid pulse")
    if not 0 <= pulse_us <= MAX_PULSE_US:  # checked before rounding, so -0.1 can't become Off
        raise ValueError("Pulse exceeds protocol range")
    q = round(pulse_us * 4)
    if q == 0 and pulse_us != 0:
        raise ValueError("Pulse is too small to send; only 0 turns pulses off")
    return q


def is_quarter_us(pulse_us):
    """True if the pulse is a whole number of quarter-microseconds, so it is sent exactly as given."""
    return is_finite_number(pulse_us) and float(pulse_us * 4).is_integer()


def _target_bytes(pulse_us):
    q = quarter_us(pulse_us)
    return bytes([q & 0x7F, (q >> 7) & 0x7F])


def packet(channel, pulse_us):
    """Set Target: one channel."""
    if type(channel) is not int or not 0 <= channel < CHANNELS:
        raise ValueError("Prototype uses channels 0–7")
    return bytes([SET_TARGET, channel]) + _target_bytes(pulse_us)


def multi_packet(first_channel, pulses_us):
    """Set Multiple Targets: one contiguous block of channels starting at first_channel."""
    if not isinstance(pulses_us, Sequence) or isinstance(pulses_us, (str, bytes)):
        raise ValueError("Pulses must be a sequence of numbers")
    if type(first_channel) is not int or not pulses_us or not 0 <= first_channel <= CHANNELS - len(pulses_us):
        raise ValueError("Prototype uses channels 0–7")
    out = bytearray([SET_MULTIPLE_TARGETS, len(pulses_us), first_channel])
    for us in pulses_us:
        out += _target_bytes(us)
    return bytes(out)


class MaestroError(RuntimeError):
    """The controller didn't answer, or reported an error."""


class MaestroFault(MaestroError):
    """Get Errors reported errors during a session. The tool stops; restart it once the cause is fixed."""

    def __init__(self, errors):
        self.errors = errors
        text = f"Maestro reported errors 0x{errors:04x} while running"
        if errors & SERIAL_TIMEOUT_ERROR:
            text += (
                " (serial timeout: commands paused longer than the controller's serial timeout,"
                " so it switched pulses off)"
            )
        super().__init__(text + ". Stopped; find the cause, then restart.")


def get_errors(port):
    """Get Errors: returns the error register (two bytes, low byte first) and clears it."""
    port.reset_input_buffer()
    port.write(bytes([GET_ERRORS]))
    reply = port.read(2)
    if len(reply) != 2:
        raise MaestroError("No reply to Get Errors: is this the Maestro Command Port?")
    return reply[0] | (reply[1] << 8)


def unexpected_errors(port):
    """For startup: Get Errors, ignoring the serial-timeout bit left over from any earlier idle period."""
    return get_errors(port) & ~SERIAL_TIMEOUT_ERROR


def check_errors(port):
    """For a running session: raise MaestroFault on any error, the serial timeout included.

    After a timeout the controller has switched pulses off, and a new target would switch them on at
    full speed. Call this before each target write, from the same thread or under the same lock.
    """
    errors = get_errors(port)
    if errors:
        raise MaestroFault(errors)


def off_failed_message(channel, error):
    return (
        f"WARNING: could not turn channel {channel} off ({error}). It may still be holding its last target. "
        "Switch off servo power before touching the mechanism."
    )


def open_maestro(port_name, timeout=1.0):
    """Open the Maestro Command Port. In USB Dual Port mode the baud rate doesn't set servo timing.

    timeout is used for reads and writes alike; the server's real-time driver passes a short one.
    """
    return serial.Serial(port_name, 115200, timeout=timeout, write_timeout=timeout)
