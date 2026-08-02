# Device and Bridge Configuration

## Device provisioning

On first boot, the device starts a password-protected captive portal. Its SSID and generated per-device password are shown on the LCD. Configure:

- Wi-Fi SSID and password
- Bridge host: the Windows computer's private LAN IPv4 address or resolvable hostname
- Bridge port: `8765` by default

WiFiManager stores network credentials in ESP32 non-volatile storage. AgentDeck stores only the Bridge host and port in its own Preferences namespace.

Hold both buttons during boot to reopen the portal. This does not call `resetSettings()` and therefore does not erase saved Wi-Fi credentials.

## Bridge environment

Copy values from `.env.example` into your process environment; the Bridge does not automatically read `.env` files.

```powershell
$env:AGENTDECK_HOST = "0.0.0.0"
$env:AGENTDECK_PORT = "8765"
$env:AGENTDECK_APPROVAL_TIMEOUT = "300"
agentdeck-bridge
```

Use only on a trusted private network in v0.1. There is no transport authentication or TLS yet.
