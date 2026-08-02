from types import SimpleNamespace

from agentdeck_bridge.usb_serial import UsbSerialTransport, choose_serial_port


def test_choose_serial_port_finds_agentdeck_usb_device() -> None:
    ports = [
        SimpleNamespace(device="COM2", vid=0x1234, pid=0x5678),
        SimpleNamespace(device="COM3", vid=0x303A, pid=0x1001),
    ]

    assert choose_serial_port(ports) == "COM3"


def test_choose_serial_port_honors_explicit_override() -> None:
    assert choose_serial_port([], "COM9") == "COM9"


async def test_opening_port_disables_esp32_reset_control_lines(monkeypatch) -> None:
    connection = SimpleNamespace(is_open=False, dtr=True, rts=True)
    delays = []
    monkeypatch.setattr(
        "agentdeck_bridge.usb_serial.serial.Serial",
        lambda *args, **kwargs: connection,
    )

    async def record_sleep(delay: float) -> None:
        delays.append(delay)

    monkeypatch.setattr("agentdeck_bridge.usb_serial.asyncio.sleep", record_sleep)
    connected = False

    async def on_connect() -> None:
        nonlocal connected
        connected = True

    transport = UsbSerialTransport(lambda message: None, on_connect)
    await transport._read_port("COM3")

    assert connection.dtr is False
    assert connection.rts is False
    assert delays == [4.0]
    assert connected is True
