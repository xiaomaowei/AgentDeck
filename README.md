# AgentDeck

> AgentDeck is an open-source desktop dashboard for AI coding agents, powered by ESP32 and designed to provide real-time status, notifications, and user interactions across multiple AI assistants.

AgentDeck turns a Samsung Galaxy S23 or a [LILYGO T-Display-S3](https://wiki.lilygo.cc/zh/products/t-display-series/t-display-s3/) into an always-visible AI coding agent companion. A Python bridge receives provider lifecycle events and streams a provider-neutral JSON protocol to the active display.

This repository contains a working MVP for Codex while keeping the device and core bridge independent from Codex-specific event shapes.

Current release: **v0.1.0** — see the [MVP delivery summary](docs/releases/v0.1.0.md).

## Architecture

```mermaid
flowchart LR
    A["Codex or another agent"] -->|"Lifecycle hook"| B["Provider adapter"]
    B --> C["Python 3.13 bridge"]
    C <-->|"JSON + SSE / adb reverse"| D["Android app"]
    C <-->|"AgentDeck Protocol v1 / USB Serial"| E["T-Display-S3 firmware"]
    D -->|"next, approve, reject"| C
    E -->|"next, clear, approve, reject"| C
    C -->|"Provider-specific decision"| B
```

The ESP32 never receives Codex-specific data. New integrations implement the bridge's `AgentAdapter` interface and translate their events into the shared state model.

## MVP features

- Native Samsung Galaxy S23 Android dashboard with portrait/landscape AMOLED layout
- Android background connection, status notifications, project switching, and approvals
- Idle, Working, Waiting, Completed, and Error states
- Dark, high-contrast 320×170 landscape UI with status animations
- Live Agent, Project, Conversation, Message, and Elapsed Time fields
- Idle weekly Codex usage card with remaining percentage, reset date, and available reset credits
- Optional Antigravity weekly/five-hour quota card with provider switching
- High-contrast blue Codex and bright-yellow Antigravity usage panels with flat separators, sized for the 320×170 display
- Multiple project state cycling and notification clearing
- Device-side Approve and Reject actions for Codex `PermissionRequest`
- Automatic USB CDC serial discovery and reconnection
- Single-cable power, firmware upload, and runtime data
- Versioned JSON Schema and provider-neutral action protocol
- Fail-open Codex hook forwarding when the bridge is unavailable

## Project layout

```text
AgentDeck/
├── android-app/           # Native Samsung S23 dashboard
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

The official board documentation specifies an ST7789V 1.9-inch LCD, 170×320 resolution, 8-bit I8080 bus, LCD power GPIO15, backlight GPIO38, and buttons GPIO0/GPIO14. AgentDeck uses the same `Arduino_ESP32PAR8Q` and `Arduino_ST7789` setup as LILYGO's official `Arduino_GFXDemo`; no display pin is inferred.

References: [LILYGO Wiki](https://wiki.lilygo.cc/zh/products/t-display-series/t-display-s3/) · [Official examples](https://github.com/Xinyuan-LilyGO/T-Display-S3)

## Continue development on another computer

If you move this project to another Windows computer, clone the repository and
create a new Codex project from the cloned folder. Machine-specific credentials,
virtual environments, and local hook configuration must be created again on that
computer; they are intentionally not stored in Git.

### Required software

- Git
- Python 3.13 or newer
- Codex Desktop or Codex CLI, logged in separately on that computer

Only install the following if you will work with the ESP32 firmware:

- Visual Studio Code with the PlatformIO extension, or PlatformIO Core
- LILYGO T-Display-S3 and a USB-C data cable

### First-time setup

```powershell
git clone <your repository URL>
cd AgentDeck

py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".\desktop-bridge[dev]"
```

Start the Bridge:

```powershell
agentdeck-bridge
```

Verify that it is running:

```powershell
Invoke-RestMethod http://127.0.0.1:8765/health
```

### Enable Codex Hooks

For all-project monitoring, use the global hook setup below. For an isolated
project-only setup, copy `.codex\hooks.example.json` to `.codex\hooks.json`,
then trust it with `/hooks` in the Codex CLI.

### Firmware development

If PlatformIO is installed, build and upload the firmware with:

```powershell
cd firmware
pio run
pio run --target upload
```

PlatformIO reads `firmware/platformio.ini` and downloads the required ESP32
platform and libraries automatically.

Do not copy `.venv`, `.env`, `.codex/hooks.json`, `.pio`, or Codex login tokens
from another computer. Recreate local configuration and sign in separately.

## Install and start the Bridge

PowerShell:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".\desktop-bridge[dev]"
agentdeck-bridge
```

The Bridge listens on `127.0.0.1:8765` and automatically opens an attached AgentDeck USB device. Verify it locally:

```powershell
Invoke-RestMethod http://127.0.0.1:8765/health
```

Environment configuration:

| Variable | Default | Purpose |
| --- | --- | --- |
| `AGENTDECK_HOST` | `127.0.0.1` | Local hook HTTP listen address |
| `AGENTDECK_PORT` | `8765` | Local hook HTTP port |
| `AGENTDECK_BRIDGE_URL` | `http://127.0.0.1:8765` | Hook client destination |
| `AGENTDECK_APPROVAL_TIMEOUT` | `300` | Device approval wait in seconds |
| `AGENTDECK_HOOK_TIMEOUT` | `310` | Hook HTTP client timeout in seconds |
| `AGENTDECK_SERIAL_PORT` | auto | Optional explicit port such as `COM3` |
| `AGENTDECK_SERIAL_BAUD` | `115200` | USB CDC serial baud rate |
| `AGENTDECK_USB_ENABLED` | `1` | Set to `0` for Android-only mode without ESP32/COM3 |
| `AGENTDECK_ANTIGRAVITY_CLI` | `agy` | Optional Antigravity CLI executable used for usage refresh |

No Wi-Fi credentials, tokens, or passwords belong in the repository.

### Android-only mode (ESP32 paused)

Build, test, install, and launch the app on the USB-connected phone:

```powershell
.\Install-AgentDeckAndroid.ps1
```

Then start the Bridge without opening COM3:

```powershell
.\Start-AgentDeckAndroid.ps1
```

The launcher uses `adb reverse tcp:8765 tcp:8765` and watches for USB reconnection so the tunnel is restored automatically. The Bridge remains bound to localhost and the phone does not need LAN access. See [Android setup and architecture](docs/android.md).

When the selected Codex project is idle, the Bridge reads the active local Codex
sign-in to show weekly remaining usage, reset date, Full reset availability, and
credits on the device. The Bridge keeps only derived display values in memory; it
never sends, logs, or stores the sign-in token. Antigravity usage uses a bounded,
hidden Windows ConPTY session to invoke the real interactive `/usage` command and
parses only real quota buckets. Successful provider snapshots refresh on a 5-minute
TTL in the background, while the first request and provider switch refresh immediately.
If the command is unavailable or times out, the device keeps the selected provider and
shows explicit unavailable status instead of guessing values.

## Configure Codex Hooks

The integration uses official Codex lifecycle Hooks—not process polling, OCR, or terminal parsing.

For an isolated project-only setup, copy the example first:

```powershell
Copy-Item .\.codex\hooks.example.json .\.codex\hooks.json
```

Review and trust the commands once with the Codex CLI in this trusted repository:

```powershell
codex
# Then enter: /hooks
```

The current Windows Desktop App command menu may not expose `/hooks`. After trusting the
commands in the CLI, open a new Desktop App conversation in this repository. The example
forwards `SessionStart`, `SessionEnd`, `UserPromptSubmit`, `PreToolUse`, `PermissionRequest`,
`PostToolUse`, and `Stop` events.

`PermissionRequest` is synchronous: AgentDeck waits for the ESP32 Approve/Reject button and returns Codex's documented `allow`/`deny` response. If the bridge is offline or the request times out, the hook exits without blocking Codex and its normal approval UI remains available.

See [docs/hooks.md](docs/hooks.md) for lifecycle mapping and current limitations.

### Monitor all local projects (recommended)

To forward lifecycle events from every local Codex project to this AgentDeck bridge,
run the installer once:

```powershell
.\.codex\install-global-hooks.ps1
```

It creates `C:\Users\<your-user>\.codex\hooks.json` with commands that call this
repository's `.venv` directly, so other projects do not need to install
`agentdeck-bridge`. Trust the new user-level hook once from the Codex CLI with
`/hooks`, then start a new conversation. Keep `agentdeck-bridge` running while
monitoring. Do not also enable the project-local example in this repository,
because Codex runs matching global and project hooks concurrently.

## Build and flash the Firmware

With PlatformIO installed:

```powershell
cd firmware
pio run
pio run --target upload
pio device monitor --baud 115200
```

If upload does not start, hold BOOT, press and release RESET, release BOOT, upload, then press RESET once. See [docs/flashing.md](docs/flashing.md).

## USB connection

1. Flash the firmware and keep the USB-C data cable connected.
2. Start `agentdeck-bridge`.
3. The Bridge finds the board by its Espressif USB VID/PID and opens its COM port.
4. The display changes from `Waiting for USB bridge` to `USB connected`.

No Wi-Fi credentials or device-side setup portal are required. See [docs/configuration.md](docs/configuration.md).

## Controls

| Screen mode | Bottom button (GPIO0) | Top button (GPIO14) |
| --- | --- | --- |
| Normal | One press: next conversation; two presses: next project | One press: show usage; double press: switch Codex/Antigravity |
| Approval | Approve/Confirm | Reject/Cancel |

On the usage card, the bottom button returns to the project view. One press
cycles conversations in the current project; two presses cycle projects. The
top button uses a 700 ms double-click window: a single press opens/refreshes the
current provider, while a double press sends `usage_next` and switches provider.
Codex uses a blue accent and Antigravity uses a bright yellow accent; both retain
dark panels, thin frames, and scanlines for readability. If Antigravity's
non-interactive `/usage` output is not quota data, the device still switches to
`ANTIGRAVITY // USAGE` and shows `AGY UNAVAILABLE`.

The status screen shows a compact last-activity label (`Task started`, `Running
<tool>`, `Finished <tool>`, or `Task completed`) instead of the full assistant response.
The header also shows the project name and the Codex conversation title. The
Bridge reads the local session index when available and otherwise uses the first
user-content line while excluding attachment metadata.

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
