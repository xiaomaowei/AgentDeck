# Development Guide

## Initial Setup

Set up the Python virtual environment and editable dev installation for Desktop Bridge:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".\desktop-bridge[dev]"
```

## Repository Verification (Repo-Root Quiet Commands)

Run verification commands from the repository root in quiet mode:

```powershell
# Desktop Bridge (Python)
.\.venv\Scripts\python.exe -m pytest desktop-bridge\tests -q --tb=short
.\.venv\Scripts\ruff.exe check desktop-bridge
.\.venv\Scripts\ruff.exe format --check desktop-bridge

# Firmware (PlatformIO)
.\.venv\Scripts\pio.exe run -d firmware -s

# Android App
.\android-app\gradlew.bat -p android-app testDebugUnitTest assembleDebug lintDebug -q --console=plain
```

> **Note:** If debugging errors or investigating test failures, omit quiet flags (`-q`, `-s`) to re-run in verbose mode. Android should retain `--console=plain` as it is not a quiet flag and avoids ANSI/dynamic console output.

## Bridge

Provider lifecycle integrations belong under `desktop-bridge/src/agentdeck_bridge/adapters/` and must implement `AgentAdapter`. Usage presentation fields are the small, provider-aware exception: they are bounded, derived values shared with firmware; credentials and raw provider output stay in the bridge process.

## Firmware

Hardware constants belong only in `firmware/include/board_config.hpp` and must be backed by the official LILYGO Wiki, schematic, or example code. Do not infer pin assignments from a similar board.

The direct Arduino_GFX UI is intentional for the fixed 320×170 MVP. Introduce LVGL only when interaction complexity justifies its RAM, build, and maintenance cost.

## Definition of done

- Python tests pass on 3.13.
- Ruff lint and format checks pass.
- Protocol examples validate against the schema.
- PlatformIO produces `firmware.bin`.
- `git diff --check` reports no whitespace errors.
