"""A stand-in for the parts of pyserial's Serial that the driver uses. Nothing here touches a real port.

It records every write and answers scripted commands: when a write equals a key in `replies`, the
reply is queued for the next read, as the Maestro would send it. A reply is bytes, or a callable
that returns the bytes each time, such as an ErrorRegister.
"""

import threading

import serial


class ErrorRegister:
    """A Maestro error register: Get Errors replies with it, low byte first, and clears it.

    Use it as FakeSerial(replies={b"\\xa1": register}), and set register.errors to inject a fault.
    """

    def __init__(self, errors=0):
        self.errors = errors

    def __call__(self):
        errors, self.errors = self.errors, 0
        return bytes([errors & 0xFF, (errors >> 8) & 0xFF])


class FakeSerial:
    def __init__(self, replies=None, pending=b"", record=True):
        """record=False keeps no log of writes, for a long-running stand-in (--fake-hardware)."""
        self.replies = dict(replies or {})
        self.record = record
        self.writes = []
        self.fail_writes = False  # set True to make writes fail like a pyserial write timeout
        self.is_open = True
        self._input = bytearray(pending)
        self._lock = threading.Lock()  # tools write from a heartbeat thread too

    @property
    def written(self):
        with self._lock:
            return b"".join(self.writes)

    def write(self, data):
        data = bytes(data)
        with self._lock:
            if not self.is_open:
                raise serial.PortNotOpenError()
            if self.fail_writes:
                raise serial.SerialTimeoutException("Write timeout")
            if self.record:
                self.writes.append(data)
            reply = self.replies.get(data, b"")
            self._input += reply() if callable(reply) else reply
        return len(data)

    def read(self, size=1):
        with self._lock:
            if not self.is_open:
                raise serial.PortNotOpenError()
            out = bytes(self._input[:size])
            del self._input[:size]
        return out

    def reset_input_buffer(self):
        with self._lock:
            if not self.is_open:
                raise serial.PortNotOpenError()
            self._input.clear()

    def close(self):
        self.is_open = False

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
