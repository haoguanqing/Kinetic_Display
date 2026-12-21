"""List serial ports that belong to Pololu devices. Run as  python -m kinetic.ports

This only lists candidates. Tools that move hardware always need an explicit --port.
"""

import argparse
import re

from serial.tools.list_ports import comports as _comports

POLOLU_VENDOR_ID = 0x1FFB  # Pololu's USB vendor ID, from Pololu's udev rules (pololu-usb-sdk)


def _natural_key(device):
    return [int(part) if part.isdigit() else part for part in re.split(r"(\d+)", device)]


def maestro_ports(ports):
    """Ports with Pololu's vendor ID, sorted so COM9 comes before COM10. Product IDs aren't checked."""
    return sorted((p for p in ports if p.vid == POLOLU_VENDOR_ID), key=lambda p: _natural_key(p.device))


def main(argv=None, *, comports=_comports, out=print):
    argparse.ArgumentParser(description="List serial ports of Pololu devices.").parse_args(argv)
    found = maestro_ports(comports())
    if not found:
        out("No Pololu serial ports found. To see every port: python -m serial.tools.list_ports -v")
        return 0
    for p in found:
        out(f"{p.device}  {p.description}")
    out("")
    out("Each Maestro shows two ports. Pass its Command Port with --port:")
    out("  Windows: Device Manager names the Command Port.")
    out("  macOS: the lower-numbered /dev/cu.usbmodem port of the pair is the Command Port.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
