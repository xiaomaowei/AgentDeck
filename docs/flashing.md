# Firmware Build and Flashing

## Prerequisites

- LILYGO T-Display-S3
- Data-capable USB-C cable
- PlatformIO Core or the PlatformIO VS Code extension

The checked-in `platformio.ini` pins Espressif32 platform 6.5.0, which installs Arduino ESP32 2.0.14—the version used by the current LILYGO reference configuration.

## Commands

```powershell
cd firmware
pio run
pio run --target upload
```

After upload, keep the cable connected and start `agentdeck-bridge`. Do not run `pio device monitor` at the same time because only one process can open the COM port.

## Manual download mode

If PlatformIO cannot connect:

1. Hold BOOT.
2. Press and release RESET.
3. Release BOOT.
4. Run `pio run --target upload`.
5. Press RESET after upload.

Uploading replaces the existing firmware on the board. AgentDeck's USB version does not use saved Wi-Fi preferences.
