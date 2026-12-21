"""Hardware output: the arm/stop state machine and the per-tick Maestro writes (guide §6).

States:
- disconnected: port closed.
- arming: the limiter holds the rest pose; one more channel switches on every arm_stagger_s, never
  two in one tick, so a late tick can't switch several on at once.
- armed: every channel on, holding the rest pose until an explicit play.
- running / paused: follow the engine's frames through the limiter; paused frames are frozen, and
  the held target is still re-sent every tick as the serial-timeout heartbeat.
- stopping: ramp to the rest pose through the limiter; then stopped: hold it.
- off: a fault turned every channel off. The error stays until a successful arm.

Every tick sends one Get Errors and then one Set Multiple Targets for channels 0-7. Any fault (an
error bit, a write failure, a lost reply, a wrong-size frame, or a gap long enough that the
controller's serial timeout may have fired) switches every channel off at once, without a ramp,
and nothing moves again until an explicit arm.

Serial I/O happens synchronously in the tick, with short timeouts; transaction times are logged.
"""

import logging
import time

from kinetic.engine import Frame
from kinetic.maestro import (
    CHANNELS,
    MaestroError,
    MaestroFault,
    check_errors,
    multi_packet,
    unexpected_errors,
)

log = logging.getLogger(__name__)

REALTIME_TIMEOUT_S = 0.05  # serial read and write timeouts for the server's driver
STALL_FAULT_S = 0.25  # a longer gap between sends is a fault: the 0.5 s serial timeout may fire
SLOW_TRANSACTION_S = 0.02  # log a warning for a tick's serial I/O slower than this
OFF_PACKET = multi_packet(0, [0] * CHANNELS)

ARMED_STATES = ("arming", "armed", "running", "paused", "stopping")  # arm is refused in these
SENDING_STATES = (*ARMED_STATES, "stopped")  # a target goes out every tick
REST_STATES = ("arming", "armed", "stopping", "stopped")  # the limiter is steered to the rest pose


class HardwareError(Exception):
    """A hardware command that was refused or failed; the message is for the operator."""


class HardwareOutput:
    def __init__(
        self,
        *,
        open_port,
        calibration,
        limiter,
        rest_height,
        arm_stagger_s,
        clock=time.monotonic,
        simulated=False,
        stall_fault_s=STALL_FAULT_S,
    ):
        """open_port() returns an open serial port. calibration must cover all eight positions."""
        if not calibration.complete:
            raise ValueError("Hardware output needs all eight positions calibrated")
        self._open_port = open_port
        self._calibration = calibration
        self._limiter = limiter
        self._rest = [rest_height] * CHANNELS
        self._stagger = arm_stagger_s
        self._clock = clock
        self._simulated = simulated
        self._stall_fault_s = stall_fault_s
        self._port = None
        self._enabled = 0  # channels 0 .. _enabled - 1 are switched on
        self._last_enable = None
        self._last_send = None
        self.state = "disconnected"
        self.error = None

    def status(self):
        return {
            "available": True,
            "state": self.state,
            "error": self.error,
            "armed_channels": self._enabled,
            "simulated": self._simulated,
        }

    # --- commands -----------------------------------------------------------------

    def arm(self, rows, cols):
        if (rows, cols) != (1, CHANNELS):
            raise HardwareError("Hardware output needs the 1 × 8 grid")
        if self.state in ARMED_STATES:
            raise HardwareError(f"Hardware is already {self.state}")
        previous = self.state
        if previous == "disconnected":
            try:
                self._port = self._open_port()
            except OSError as e:
                self._refuse(f"Could not connect: {e}")
            self._check_at_connect(close_on_failure=True)
        elif previous == "off":
            self._check_at_connect(close_on_failure=False)
        # From stopped the port is open and the per-tick checks have kept passing.
        try:
            # The limiter may still have another grid if set_grid came just before this.
            self._limiter.reset(self._rest, rows=1, cols=CHANNELS)
        except Exception as e:
            # Nothing is committed yet: undo the connect so no tick can switch a channel on.
            if previous == "disconnected":
                self._close()
            self._refuse(f"Arm failed: {e}")
        self.error = None
        self.state = "arming"
        if previous != "stopped":
            self._last_enable = None  # every channel is off; from stopped, keep the stagger running
        self._last_send = self._clock()
        log.info("Arming: %d of %d channels already on", self._enabled, CHANNELS)

    def _check_at_connect(self, *, close_on_failure):
        """Get Errors before anything moves. A serial timeout left over from before is ignored."""
        try:
            errors = unexpected_errors(self._port)
            if errors:
                raise MaestroError(f"Maestro reported errors 0x{errors:04x}; investigate before arming")
        except (MaestroError, OSError) as e:
            if close_on_failure:
                self._close()
                self.state = "disconnected"
            self._refuse(str(e))

    def _refuse(self, message):
        self.error = message
        log.error("Arm failed: %s", message)
        raise HardwareError(message)

    def play(self):
        if self.state in ("armed", "paused"):
            self.state = "running"

    def pause(self):
        if self.state == "running":
            self.state = "paused"

    def stop(self):
        if self.state in ARMED_STATES:
            if self.state != "stopping":
                self.state = "stopping"
            return
        if self.state != "stopped":
            raise HardwareError("Hardware is not armed")

    def fail(self, message):
        """A fault from outside, such as the animation loop stopping: every channel off, latched."""
        if self.state in SENDING_STATES:
            self._fault(message, port_ok=True)
        else:
            log.error("Hardware fault: %s", message)
            self.error = message

    def disconnect(self):
        """Every channel off, then close the port. A latched fault stays until the next arm."""
        if self.state == "disconnected":
            return
        try:
            self._port.write(OFF_PACKET)
        except OSError as e:
            self.error = _off_failed(e)
            log.error(self.error)
        self._close()
        self._enabled = 0
        self.state = "disconnected"

    # --- per tick -----------------------------------------------------------------

    def target(self, frame):
        """What the limiter should steer toward this tick: the engine frame, or the rest pose."""
        if self.state in REST_STATES and (frame.rows, frame.cols) == (1, CHANNELS):
            return Frame(frame.seq, frame.t, 1, CHANNELS, self._rest)
        return frame

    def output(self, limited):
        """Send this tick's limited frame, if the hardware is on."""
        if self.state not in SENDING_STATES:
            return
        now = self._clock()
        gap = now - self._last_send
        if gap > self._stall_fault_s:
            self._fault(
                f"Serial communication stalled for {gap:.2f} s; the controller's serial timeout may have "
                "switched pulses off. Arm again to continue.",
                port_ok=True,
            )
            return
        if (limited.rows, limited.cols) != (1, CHANNELS):
            self._fault(f"Refused a {limited.rows} × {limited.cols} frame: hardware takes 1 × 8 only", port_ok=True)
            return
        if self.state == "arming" and self._enabled < CHANNELS:
            if self._last_enable is None or now - self._last_enable >= self._stagger:
                self._enabled += 1  # at most one per tick
                self._last_enable = now
        mapped = self._calibration.targets_us(limited.heights)
        pulses = [mapped[c] if c < self._enabled else 0 for c in range(CHANNELS)]
        try:
            check_errors(self._port)
            self._port.write(multi_packet(0, pulses))
        except MaestroFault as e:
            self._fault(str(e), port_ok=True)
            return
        except MaestroError as e:
            self._fault(str(e), port_ok=False)
            return
        except OSError as e:
            self._fault(f"Serial write failed: {e}", port_ok=False)
            return
        self._last_send = self._clock()
        duration = self._last_send - now
        log.debug("Serial transaction %.1f ms", duration * 1000)
        if duration > SLOW_TRANSACTION_S:
            log.warning("Slow serial transaction: %.1f ms", duration * 1000)
        if self.state == "arming" and self._enabled == CHANNELS:
            self.state = "armed"
            log.info("Armed: holding the rest pose until play")
        elif self.state == "stopping" and self._limiter.settled(self._rest):
            self.state = "stopped"
            log.info("Stopped at the rest pose; holding")

    def _fault(self, message, *, port_ok):
        """Every channel off at once, no ramp. Latched until a successful arm."""
        try:
            self._port.write(OFF_PACKET)
        except OSError as e:
            message += " " + _off_failed(e)
            port_ok = False
        log.error("Hardware fault: %s", message)
        self.error = message
        self._enabled = 0
        if port_ok:
            self.state = "off"
        else:
            self._close()
            self.state = "disconnected"

    def _close(self):
        if self._port is not None:
            try:
                self._port.close()
            except OSError:
                pass
        self._port = None


def _off_failed(error):
    return (
        f"WARNING: could not turn the channels off ({error}). They may still be holding their last "
        "targets. Switch off servo power before touching the mechanism."
    )
