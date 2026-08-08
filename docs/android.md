# AgentDeck Android

The Android app is the primary AgentDeck display while ESP32 support is paused. It targets the connected Samsung Galaxy S23 and uses the existing provider-neutral Bridge state instead of opening COM3.

## Architecture

```mermaid
flowchart LR
    A["Codex hooks"] --> B["Desktop Bridge :8765"]
    B -->|"Dashboard JSON + SSE"| C["adb reverse"]
    C --> D["AgentDeck Android"]
    D -->|"next project / approve / reject"| B
```

The Bridge continues to bind to `127.0.0.1`. `adb reverse tcp:8765 tcp:8765` makes that loopback service available at `127.0.0.1:8765` on the USB-connected phone without exposing it to the LAN. Start the Bridge with `AGENTDECK_USB_ENABLED=0` so it does not discover or open an ESP32 serial port.

## Implemented MVP

- Responsive portrait and landscape AMOLED-dark dashboard (Dark Ops Console)
- Up to four latest formal projects and current Codex conversation with Traditional Chinese status labels (執行中, 等待中, 已完成, 錯誤, 需要確認)
- StatusMarkView 44dp rounded status chip with Canvas Path glyphs (activity waveform pulse, checkmark, clock, X mark, pause)
- Live SSE updates with automatic reconnect and cached last-known dashboard
- Metrics: 經過時間, 對話 Token (glanceable compact format like 12.4K / 12.2M, with full thousand-separated contentDescription), AGENT name
- Project interaction via touchable card clicks (select_project, >= 48dp touch target with ripple effect) and horizontal swipe gestures (left swipe: next_project, right swipe: previous_project)
- Conditional Action Dock showing Approve (核准) and Reject (拒絕) buttons only when user approval is required, hidden otherwise to maximize workspace area
- Foreground connection service plus important waiting/completed/error notifications
- No ESP32 or COM3 dependency

## Build and install on the connected phone

The project uses Android Gradle Plugin 9.2, Gradle 9.4.1, Java 17 bytecode, `compileSdk 37`, `targetSdk 37`, and `minSdk 26`.

```powershell
.\Install-AgentDeckAndroid.ps1
```

The script uses a valid `JAVA_HOME` (or falls back to Android Studio JBR) and the SDK under `%LOCALAPPDATA%\Android\Sdk`, runs unit tests, builds the debug APK, installs it with ADB, configures port reversal, and launches the app.

For day-to-day use, leave the phone connected with USB debugging enabled and start the Android-only Bridge:

```powershell
.\Start-AgentDeckAndroid.ps1
```

The launcher configures `adb reverse`, starts a two-second reconnect watcher, sets `AGENTDECK_USB_ENABLED=0`, and starts the repository virtual-environment Bridge. If the USB cable is unplugged and reconnected, the watcher restores the lost ADB tunnel automatically. Stop the launcher and watcher together with `Ctrl+C`.

## Android HTTP surface

| Endpoint | Purpose |
| --- | --- |
| `GET /api/v1/dashboard` | Current state and latest state for each project |
| `GET /api/v1/events` | Server-sent dashboard updates and keepalives |
| `POST /api/v1/actions` | Existing AgentDeck v1 action envelopes |

These endpoints are local-only. Do not bind the Bridge to a LAN interface without adding authentication and transport security.
