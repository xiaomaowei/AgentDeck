# Android Bridge Configuration

AgentDeck uses an ADB reverse tunnel between the USB-debuggable phone and the local Bridge. The phone does not require LAN access.

```powershell
adb reverse tcp:8765 tcp:8765
$env:AGENTDECK_USB_ENABLED = "0"
agentdeck-bridge
```

For regular use, run `.\Start-AgentDeckAndroid.ps1`. It restores the tunnel after USB reconnection, disables USB serial transport, starts the Bridge, and launches the app.

## Bridge environment

```powershell
$env:AGENTDECK_HOST = "127.0.0.1"
$env:AGENTDECK_PORT = "8765"
$env:AGENTDECK_APPROVAL_TIMEOUT = "300"
$env:AGENTDECK_USB_ENABLED = "0"
agentdeck-bridge
```

The Bridge does not automatically load `.env` files. Keep `AGENTDECK_HOST` on `127.0.0.1`; do not expose the Hook or dashboard endpoints to a LAN without authentication and transport security. Set `AGENTDECK_ANTIGRAVITY_CLI` only when an alternate usage CLI executable is needed.
