"""Single-channel bench test (guide §6). Run as

    python -m kinetic.bench --port <Command Port> --low-us <low> --center-us <center> --high-us <high>

Run ONLY after GUI bring-up and calibration, with channel 0 unloaded and mechanically clear. It moves
channel 0 to center, low, high and center, holding each for one second, then turns its pulses off.
"""

import argparse
import sys
import time

from kinetic.maestro import (
    RESEND_S,
    MaestroError,
    check_errors,
    off_failed_message,
    open_maestro,
    packet,
    quarter_us,
    unexpected_errors,
)

CHANNEL = 0
HOLD_S = 1.0


def main(argv=None, *, open_port=open_maestro, sleep=time.sleep):
    parser = argparse.ArgumentParser(description="Move channel 0 through verified low, center and high pulses.")
    parser.add_argument("--port", required=True, help="the Maestro Command Port; see python -m kinetic.ports")
    parser.add_argument("--low-us", required=True, type=float)
    parser.add_argument("--center-us", required=True, type=float)
    parser.add_argument("--high-us", required=True, type=float)
    args = parser.parse_args(argv)
    low, mid, high = args.low_us, args.center_us, args.high_us
    try:
        # Compare what the Maestro will receive, so pulses that round together are caught.
        q_low, q_mid, q_high = (quarter_us(us) for us in (low, mid, high))
    except ValueError:
        q_low = q_mid = q_high = 0
    if not 0 < q_low < q_mid < q_high:
        parser.error("Use verified, ordered bench pulse limits")
    commands = [packet(CHANNEL, us) for us in (mid, low, high, mid)]
    resends = round(HOLD_S / RESEND_S)

    with open_port(args.port) as s:
        try:
            errors = unexpected_errors(s)
        except MaestroError as e:
            parser.exit(1, f"{e}\n")
        if errors:
            parser.exit(1, f"Maestro reported errors 0x{errors:04x}; investigate before moving.\n")
        faulted = False
        off_sent = False
        try:
            for command in commands:
                # Re-send while holding so the Maestro's serial timeout doesn't fire. Check the error
                # register first each time: after a timeout, a new target would switch pulses on again.
                for _ in range(resends):
                    check_errors(s)
                    s.write(command)
                    sleep(RESEND_S)
        except MaestroError as e:
            print(e, file=sys.stderr)
            faulted = True
        finally:
            # Disabling pulses removes holding torque. If it fails, say so; any original error still propagates.
            try:
                s.write(packet(CHANNEL, 0))
                off_sent = True
            except OSError as e:
                print(off_failed_message(CHANNEL, e), file=sys.stderr)
    return 0 if off_sent and not faulted else 1


if __name__ == "__main__":
    raise SystemExit(main())
