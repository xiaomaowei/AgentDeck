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

Antigravity usage is optional. When `agy` is on `PATH`, the Bridge runs a bounded,
hidden Windows ConPTY session, waits for the interactive prompt, and enters `/usage`.
The session has a 45-second timeout and successful snapshots use a 5-minute in-memory
cache. The Bridge refreshes the selected idle provider on that interval, while the
first request and a provider switch refresh immediately. Failed reads use a short
retry backoff rather than being treated as authentication failures. To select another executable, set
`AGENTDECK_ANTIGRAVITY_CLI` to its path. The Bridge never logs or stores the
account, token, or raw CLI output. If `agy` is unavailable, times out, or does not
produce parseable quota buckets, the selected card keeps its provider label and shows
`ANTIGRAVITY // USAGE` with `AGY UNAVAILABLE`.

The HTTP listener receives local Codex hooks. Keep it on `127.0.0.1`; the ESP32 does not connect to this port.
