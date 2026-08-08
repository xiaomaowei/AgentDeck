# AgentDeck ESP32

[繁體中文](README.zh-TW.md)

> **Maintenance branch:** this is the ESP32 edition maintained on `codex/esp32`.
> Android is the active primary edition on the `main` branch. This branch is kept
> for the LILYGO T-Display-S3 dashboard and its desktop Bridge.

AgentDeck turns a [LILYGO T-Display-S3](https://wiki.lilygo.cc/zh/products/t-display-series/t-display-s3/)
into an always-visible dashboard for AI coding agents. A local Python Bridge
receives lifecycle Hooks and sends a provider-neutral JSON protocol to the
ESP32 over USB CDC serial. The current implementation supports Codex Hooks and
keeps the device protocol independent of any one provider.

## What is included

- ESP32-S3 firmware for the 170x320 T-Display-S3 display
- Python 3.13 desktop Bridge, local HTTP endpoint, USB discovery and reconnect
- Codex lifecycle Hook example and an installer for global Hooks
- Versioned AgentDeck Protocol v1 schema and examples

The T-Display-S3 uses an ST7789V panel on an 8-bit I8080 bus. The firmware
pins follow LILYGO's official board configuration; do not copy pins from a
different display board. See the [LILYGO Wiki](https://wiki.lilygo.cc/zh/products/t-display-series/t-display-s3/)
and [official examples](https://github.com/Xinyuan-LilyGO/T-Display-S3).

## Requirements

- Windows 10/11, Git, and Python 3.13 or later
- PlatformIO Core or the PlatformIO VS Code extension
- LILYGO T-Display-S3 and a data-capable USB-C cable
- Codex Desktop or Codex CLI, signed in separately on this computer

Never commit or copy `.env`, `.venv`, `.pio`, `.codex/hooks.json`, Codex
tokens, Wi-Fi credentials, or other local secrets.

## Clone and set up

```powershell
git clone --branch codex/esp32 <repository-url>
cd AgentDesk

py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".\desktop-bridge[dev]"
```

Start and check the local Bridge:

```powershell
agentdeck-bridge
Invoke-RestMethod http://127.0.0.1:8765/health
```

The Bridge binds to `127.0.0.1:8765`. Keep this loopback default; exposing the
Hook endpoint on a LAN interface requires authentication and transport security.

## Configure Codex Hooks

AgentDeck uses official Codex lifecycle Hooks, not terminal parsing or polling.
Copy the project example, then review and trust it in the Codex CLI:

```powershell
Copy-Item .\.codex\hooks.example.json .\.codex\hooks.json
codex
# Enter: /hooks
```

For all-project monitoring, run the installer once from this repository:

```powershell
.\.codex\install-global-hooks.ps1
```

Trust the resulting user-level hook with `/hooks`, start a new Codex
conversation, and keep `agentdeck-bridge` running. Do not enable both global
and project-local Hooks at once because matching Hooks run concurrently. See
[docs/hooks.md](docs/hooks.md) for events and approval behaviour.

## Build, flash, and run the ESP32

> **Risk: flashing replaces the program on the connected board.** Confirm the
> selected USB device and close any serial monitor before uploading.

```powershell
.\.venv\Scripts\pio.exe run -d firmware
.\.venv\Scripts\pio.exe run -d firmware --target upload --upload-port COM3
```

Use the actual port shown by Windows; `COM3` is only an example. If the upload
cannot connect, hold **BOOT**, press and release **RESET**, release **BOOT**,
run the upload command, then press **RESET** once. Keep the data cable attached
after flashing, start the Bridge, and verify its `/health` response. The Bridge
automatically selects the board's Espressif USB CDC device, or you can select a
port explicitly:

```powershell
$env:AGENTDECK_SERIAL_PORT = "COM3"
agentdeck-bridge
```

Only one process can own the COM port. Stop `pio device monitor` before running
the Bridge. See [docs/flashing.md](docs/flashing.md) and
[docs/configuration.md](docs/configuration.md).

## Bridge configuration

| Variable | Default | Purpose |
| --- | --- | --- |
| `AGENTDECK_HOST` | `127.0.0.1` | Local Hook HTTP listen address |
| `AGENTDECK_PORT` | `8765` | Local Hook HTTP port |
| `AGENTDECK_BRIDGE_URL` | `http://127.0.0.1:8765` | Hook client destination |
| `AGENTDECK_APPROVAL_TIMEOUT` | `300` | Device approval wait in seconds |
| `AGENTDECK_HOOK_TIMEOUT` | `310` | Hook HTTP client timeout in seconds |
| `AGENTDECK_SERIAL_PORT` | auto | Optional serial port, for example `COM3` |
| `AGENTDECK_SERIAL_BAUD` | `115200` | USB CDC serial baud rate |
| `AGENTDECK_USB_ENABLED` | `1` | Enables ESP32 USB serial transport |

The device buttons provide project/conversation navigation, usage display, and
Approve/Reject actions for supported Codex `PermissionRequest` events. If the
Bridge is unavailable or approval times out, Hooks fail open and Codex keeps its
normal approval UI.

## Development and verification

```powershell
.\.venv\Scripts\python.exe -m pytest desktop-bridge\tests -q --tb=short
.\.venv\Scripts\ruff.exe check desktop-bridge
.\.venv\Scripts\ruff.exe format --check desktop-bridge
.\.venv\Scripts\pio.exe run -d firmware -s
git diff --check
```

Protocol details are in [docs/protocol.md](docs/protocol.md); the JSON Schema at
[protocol/agentdeck-v1.schema.json](protocol/agentdeck-v1.schema.json) is
authoritative. See [CONTRIBUTING.md](CONTRIBUTING.md) and
[docs/development.md](docs/development.md) for contribution rules.

## License

AgentDeck is licensed under [GNU GPL v3](LICENSE).
