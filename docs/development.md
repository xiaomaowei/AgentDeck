# Development Guide

## Initial setup

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".\desktop-bridge[dev]"
```

Android development requires a valid JDK 17+ (via `JAVA_HOME` or Android Studio JBR), Android SDK Platform Tools, and a USB-debuggable phone. Enable USB debugging and authorize this computer.

## Repository verification

```powershell
.\.venv\Scripts\python.exe -m pytest desktop-bridge\tests -q --tb=short
.\.venv\Scripts\ruff.exe check desktop-bridge
.\.venv\Scripts\ruff.exe format --check desktop-bridge
.\android-app\gradlew.bat -p android-app testDebugUnitTest assembleDebug lintDebug -q --console=plain
```

For diagnosis, omit `-q`; retain `--console=plain` for Android.

## Bridge and Android

Provider lifecycle integrations belong under `desktop-bridge/src/agentdeck_bridge/adapters/` and implement `AgentAdapter`. Android mode must set `AGENTDECK_USB_ENABLED=0`; the existing USB transport is retained but does not open an ESP32 port.

Use `.\Install-AgentDeckAndroid.ps1` to test, build, install, configure ADB reverse, and launch the app. Use `.\Start-AgentDeckAndroid.ps1` for daily Bridge and device startup. Keep the Bridge on loopback.

## Definition of done

- Python tests and Ruff checks pass.
- Android unit tests, debug build, and lint pass.
- Protocol examples validate against the schema.
- `git diff --check` reports no whitespace errors.
