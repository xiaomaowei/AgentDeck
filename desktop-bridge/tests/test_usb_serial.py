from types import SimpleNamespace

from agentdeck_bridge.usb_serial import choose_serial_port


def test_choose_serial_port_finds_agentdeck_usb_device() -> None:
    ports = [
        SimpleNamespace(device="COM2", vid=0x1234, pid=0x5678),
        SimpleNamespace(device="COM3", vid=0x303A, pid=0x1001),
    ]

    assert choose_serial_port(ports) == "COM3"


def test_choose_serial_port_honors_explicit_override() -> None:
    assert choose_serial_port([], "COM9") == "COM9"
