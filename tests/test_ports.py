from types import SimpleNamespace

from kinetic.ports import POLOLU_VENDOR_ID, main, maestro_ports


def port(device, vid, description="n/a", pid=None):
    return SimpleNamespace(device=device, vid=vid, pid=pid, description=description)


def test_pololu_vendor_id():
    assert POLOLU_VENDOR_ID == 0x1FFB


def test_filters_on_vendor_id_only_and_sorts_naturally():
    ports = [
        port("COM10", 0x1FFB, "Pololu Mini Maestro 24-Channel USB Servo Controller TTL Port", pid=0x008C),
        port("COM3", 0x2341, "Arduino Uno"),
        port("COM9", 0x1FFB, "Pololu Mini Maestro 24-Channel USB Servo Controller Command Port", pid=0x008C),
        port("/dev/cu.Bluetooth-Incoming-Port", None),
        port("COM4", 0x1FFB, "some future Pololu board", pid=0x7777),  # unknown product IDs still listed
    ]
    assert [p.device for p in maestro_ports(ports)] == ["COM4", "COM9", "COM10"]


def test_main_lists_candidates_without_choosing_one():
    lines = []
    ports = [port("/dev/cu.usbmodem00123453", 0x1FFB, "Mini Maestro"), port("/dev/cu.usbmodem00123451", 0x1FFB)]
    assert main([], comports=lambda: ports, out=lines.append) == 0
    text = "\n".join(lines)
    assert text.index("usbmodem00123451") < text.index("usbmodem00123453")
    assert "--port" in text


def test_main_with_no_pololu_ports():
    lines = []
    assert main([], comports=lambda: [port("COM3", 0x2341)], out=lines.append) == 0
    text = "\n".join(lines)
    assert "No Pololu" in text
    assert "COM3" not in text
