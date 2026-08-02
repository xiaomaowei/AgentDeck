# AgentDeck

> AgentDeck is an open-source desktop dashboard for AI coding agents, powered by ESP32 and designed to provide real-time status, notifications, and user interactions across multiple AI assistants.

AgentDeck turns a [LILYGO T-Display-S3](https://wiki.lilygo.cc/zh/products/t-display-series/t-display-s3/) into an always-visible AI coding agent companion. A Python bridge receives provider lifecycle events and streams a provider-neutral JSON protocol to the ESP32 over WebSocket.

This repository contains a working MVP for Codex while keeping the device and core bridge independent from Codex-specific event shapes.

Current release: **v0.1.0** — see the [MVP delivery summary](docs/releases/v0.1.0.md).

## Architecture

```mermaid
flowchart LR
    A["Codex or another agent"] -->|"Lifecycle hook"| B["Provider adapter"]
    B --> C["Python 3.13 bridge"]
    C <-->|"AgentDeck Protocol v1 / WebSocket"| D["T-Display-S3 firmware"]
    D -->|"next, clear, approve, reject"| C
    C -->|"Provider-specific decision"| B
```

The ESP32 never receives Codex-specific data. New integrations implement the bridge's `AgentAdapter` interface and translate their events into the shared state model.

## MVP features

- Idle, Working, Waiting, Completed, and Error states
- Dark, high-contrast 320×170 landscape UI with status animations
- Live Agent, Project, Message, and Elapsed Time fields
- Multiple agent/session state cycling and notification clearing
- Device-side Approve and Reject actions for Codex `PermissionRequest`
- Captive-portal Wi-Fi and Bridge host configuration
- Automatic Wi-Fi and WebSocket reconnection
- Versioned JSON Schema and provider-neutral action protocol
- Fail-open Codex hook forwarding when the bridge is unavailable

## Project layout

```text
AgentDeck/
├── .codex/                # Opt-in Codex hook example
├── .github/workflows/     # CI checks
├── desktop-bridge/        # Python 3.13 service and Codex adapter
├── firmware/              # PlatformIO / Arduino ESP32-S3 firmware
├── protocol/              # JSON Schema and examples
├── docs/                  # Architecture, setup, protocol, and development docs
├── CONTRIBUTING.md
├── LICENSE                # GPL-3.0
└── README.md
```

## Hardware requirements

- LILYGO T-Display-S3 (ESP32-S3R8, 16 MB Flash, 8 MB PSRAM)
- USB-C data cable
- Windows computer running Python 3.13
- 2.4 GHz Wi-Fi network reachable from the Windows bridge

The official board documentation specifies an ST7789V 1.9-inch LCD, 170×320 resolution, 8-bit I8080 bus, LCD power GPIO15, backlight GPIO38, and buttons GPIO0/GPIO14. AgentDeck uses the same `Arduino_ESP32PAR8Q` and `Arduino_ST7789` setup as LILYGO's official `Arduino_GFXDemo`; no display pin is inferred.

References: [LILYGO Wiki](https://wiki.lilygo.cc/zh/products/t-display-series/t-display-s3/) · [Official examples](https://github.com/Xinyuan-LilyGO/T-Display-S3)

## Install and start the Bridge

PowerShell:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".\desktop-bridge[dev]"
agentdeck-bridge
```

The Bridge listens on `0.0.0.0:8765`. Verify it locally:

```powershell
Invoke-RestMethod http://127.0.0.1:8765/health
```

If Windows Defender Firewall prompts, allow Python only on the trusted Private network. The ESP32 must use the Windows computer's LAN IPv4 address, not `127.0.0.1`.

Environment configuration:

| Variable | Default | Purpose |
| --- | --- | --- |
| `AGENTDECK_HOST` | `0.0.0.0` | Bridge listen address |
| `AGENTDECK_PORT` | `8765` | HTTP and WebSocket port |
| `AGENTDECK_BRIDGE_URL` | `http://127.0.0.1:8765` | Hook client destination |
| `AGENTDECK_APPROVAL_TIMEOUT` | `300` | Device approval wait in seconds |
| `AGENTDECK_HOOK_TIMEOUT` | `310` | Hook HTTP client timeout in seconds |

No Wi-Fi credentials, tokens, or passwords belong in the repository.

## Configure Codex Hooks

The integration uses official Codex lifecycle Hooks—not process polling, OCR, or terminal parsing.

```powershell
Copy-Item .\.codex\hooks.example.json .\.codex\hooks.json
```

Restart Codex in this trusted repository, run `/hooks`, review the command definitions, and trust them. The example forwards `SessionStart`, `SessionEnd`, `UserPromptSubmit`, `PreToolUse`, `PermissionRequest`, `PostToolUse`, and `Stop` events.

`PermissionRequest` is synchronous: AgentDeck waits for the ESP32 Approve/Reject button and returns Codex's documented `allow`/`deny` response. If the bridge is offline or the request times out, the hook exits without blocking Codex and its normal approval UI remains available.

See [docs/hooks.md](docs/hooks.md) for lifecycle mapping and current limitations.

## Build and flash the Firmware

With PlatformIO installed:

```powershell
cd firmware
pio run
pio run --target upload
pio device monitor --baud 115200
```

If upload does not start, hold BOOT, press and release RESET, release BOOT, upload, then press RESET once. See [docs/flashing.md](docs/flashing.md).

## First-boot Wi-Fi setup

1. Power on the board. It displays a unique `AgentDeck-xxxxxx` setup SSID and generated password.
2. Join that network from a phone or computer.
3. Open `http://192.168.4.1` if the captive portal does not open automatically.
4. Select Wi-Fi and enter the Bridge computer's LAN IPv4 address and port `8765`.
5. Save. The device reconnects automatically on later boots.

Hold both buttons while booting to reopen configuration without erasing stored credentials. See [docs/configuration.md](docs/configuration.md).

## Controls

| Screen mode | Left button (GPIO0) | Right button (GPIO14) |
| --- | --- | --- |
| Normal | Next project/agent | Clear notification |
| Approval | Approve/Confirm | Reject/Cancel |

## JSON Protocol

Bridge-to-device state messages use a versioned envelope:

```json
{
  "version": "1.0",
  "type": "state",
  "id": "evt_01",
  "timestamp": "2026-08-02T12:00:00Z",
  "payload": {
    "agent": "codex",
    "project": "AgentDeck",
    "status": "working",
    "message": "Generating firmware",
    "elapsed": 135,
    "requires_action": false,
    "actions": [],
    "target_id": null
  }
}
```

Devices send `action` envelopes with `next`, `clear`, `approve`, or `reject`. See [docs/protocol.md](docs/protocol.md) and the authoritative [JSON Schema](protocol/agentdeck-v1.schema.json).

## Development

```powershell
python -m pytest desktop-bridge\tests
ruff check desktop-bridge
ruff format --check desktop-bridge
pio run -d firmware
git diff --check
```

See [CONTRIBUTING.md](CONTRIBUTING.md) and [docs/development.md](docs/development.md).

## Roadmap

- Persistent state and richer multi-project selection
- Claude Code, Gemini CLI, and GitHub Copilot CLI adapters
- Authenticated/TLS transport for untrusted networks
- Device discovery and Bridge tray application
- OTA firmware updates
- Configurable themes, brightness, and localization
- Hardware-in-the-loop tests and release artifacts

## License

AgentDeck is licensed under [GNU GPL v3](LICENSE).
