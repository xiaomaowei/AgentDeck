# USB Device and Bridge Configuration

## Device connection

AgentDeck uses the T-Display-S3 native USB CDC port for runtime communication. Keep a data-capable USB-C cable attached after flashing; no Wi-Fi provisioning is required.

The Bridge automatically selects a device with USB VID `303A` and PID `1001`. To select a port explicitly:

```powershell
$env:AGENTDECK_SERIAL_PORT = "COM3"
agentdeck-bridge
```

Only one process can own a COM port at a time. Close PlatformIO Serial Monitor before starting the Bridge.

## Bridge environment

Copy values from `.env.example` into your process environment; the Bridge does not automatically read `.env` files.

```powershell
$env:AGENTDECK_HOST = "127.0.0.1"
$env:AGENTDECK_PORT = "8765"
$env:AGENTDECK_APPROVAL_TIMEOUT = "300"
agentdeck-bridge
```

The HTTP listener receives local Codex hooks. Keep it on `127.0.0.1`; the ESP32 does not connect to this port.
