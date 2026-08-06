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

Antigravity usage is optional. When `agy` is on `PATH`, the Bridge uses a bounded
non-interactive `agy --print "/usage"` runner with an 8-second timeout and a
60-second in-memory cache for successful snapshots. A failed first read is retried
on the next request rather than being cached as an authentication failure. To select
another executable, set
`AGENTDECK_ANTIGRAVITY_CLI` to its path. The Bridge never logs or stores the
account, token, or raw CLI output; if the command is unavailable or does not
produce parseable quota text, the selected card keeps its provider label and shows
`ANTIGRAVITY // USAGE` with `AGY UNAVAILABLE`.

The HTTP listener receives local Codex hooks. Keep it on `127.0.0.1`; the ESP32 does not connect to this port.
