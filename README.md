# AgentDeck Android

[繁體中文](README.zh-TW.md)

> **ESP32 development is currently paused.** The `main` branch is the Android-first edition. ESP32 source is retained and maintained on the local `codex/esp32` branch; this does not imply that branch already exists on a remote.

AgentDeck turns a USB-connected Android phone into an always-visible dashboard for AI coding agents. A local Python Bridge receives Codex lifecycle Hooks and streams a provider-neutral dashboard API to the native Android app through `adb reverse`.

## What is included

- Native Android dashboard with portrait/landscape AMOLED layouts
- Python 3.13 local Bridge, Dashboard JSON, Server-Sent Events, and actions API
- Codex lifecycle Hook example and global Hook installer
- Versioned AgentDeck Protocol v1 schema and examples

The app shows project, conversation, status, elapsed time, usage, model history (merging effort variants of the same model to display the complete name), and supported Approve/Reject actions. It reconnects to the local Bridge and preserves a last-known dashboard while the USB tunnel is restored.

## Requirements

- Windows 10/11, Git, and Python 3.13 or later
- Valid `JAVA_HOME` (JDK 17+) or Android Studio (including JBR), Android SDK Platform Tools, and a USB-debuggable Android phone
- Codex Desktop or Codex CLI, signed in separately on this computer

Never commit or copy `.env`, `.venv`, `.codex/hooks.json`, Android local properties, Codex tokens, or other local secrets. Keep the Bridge on loopback; do not expose it to a LAN without authentication and transport security.

## Clone and set up

```powershell
git clone <repository-url>
cd AgentDesk

py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".\desktop-bridge[dev]"
```

Build, test, install, and launch the app on the connected phone:

```powershell
.\Install-AgentDeckAndroid.ps1
```

The script uses a valid `JAVA_HOME` (or falls back to Android Studio JBR) and the SDK at `%LOCALAPPDATA%\Android\Sdk`, runs Android unit tests, builds the debug APK, installs it with ADB, configures the reverse tunnel, and launches the app. Enable USB debugging and authorize this computer on the phone first.

## Run the Bridge and Android device

Start the Android-only launcher:

```powershell
.\Start-AgentDeckAndroid.ps1
```

It starts ADB, configures `adb reverse tcp:8765 tcp:8765`, watches for USB reconnections, sets `AGENTDECK_USB_ENABLED=0`, starts the Bridge from this repository's virtual environment, and launches the app. The Bridge remains bound to `127.0.0.1:8765`; the phone needs no LAN access. Stop the launcher and watcher together with `Ctrl+C`.

For manual Bridge startup, explicitly disable USB transport:

```powershell
$env:AGENTDECK_USB_ENABLED = "0"
agentdeck-bridge
Invoke-RestMethod http://127.0.0.1:8765/health
```

The debug APK is written to `android-app\app\build\outputs\apk\debug\app-debug.apk`. See [docs/android.md](docs/android.md) for the local API and Android architecture.

## Configure Codex Hooks

AgentDeck uses official Codex lifecycle Hooks, not terminal parsing or polling. Copy the project example, then review and trust it in the Codex CLI:

```powershell
Copy-Item .\.codex\hooks.example.json .\.codex\hooks.json
codex
# Enter: /hooks
```

For all-project monitoring, run the installer once from this repository:

```powershell
.\.codex\install-global-hooks.ps1
```

Trust the resulting user-level Hook with `/hooks`, start a new Codex conversation, and keep the Android launcher running. Do not enable both global and project-local Hooks at once because matching Hooks run concurrently. See [docs/hooks.md](docs/hooks.md) for event mapping and approval behaviour.

## Bridge configuration

| Variable | Default | Purpose |
| --- | --- | --- |
| `AGENTDECK_HOST` | `127.0.0.1` | Local Hook HTTP listen address |
| `AGENTDECK_PORT` | `8765` | Local Hook HTTP port |
| `AGENTDECK_BRIDGE_URL` | `http://127.0.0.1:8765` | Hook client destination |
| `AGENTDECK_APPROVAL_TIMEOUT` | `300` | Android approval wait in seconds |
| `AGENTDECK_HOOK_TIMEOUT` | `310` | Hook HTTP client timeout in seconds |
| `AGENTDECK_USB_ENABLED` | `0` | Required for Android-only mode; prevents ESP32/COM access |
| `AGENTDECK_ANTIGRAVITY_CLI` | `agy` | Optional usage refresh CLI executable |

If the Bridge is unavailable or an approval times out, Hooks fail open and Codex keeps its normal approval UI.

## Development and verification

```powershell
.\.venv\Scripts\python.exe -m pytest desktop-bridge\tests -q --tb=short
.\.venv\Scripts\ruff.exe check desktop-bridge
.\.venv\Scripts\ruff.exe format --check desktop-bridge
.\android-app\gradlew.bat -p android-app testDebugUnitTest assembleDebug lintDebug -q --console=plain
git diff --check
```

See [CONTRIBUTING.md](CONTRIBUTING.md), [docs/development.md](docs/development.md), [docs/architecture.md](docs/architecture.md), and [docs/protocol.md](docs/protocol.md). The historical MVP release record remains at [docs/releases/v0.1.0.md](docs/releases/v0.1.0.md).

## License

AgentDeck is licensed under [GNU GPL v3](LICENSE).
