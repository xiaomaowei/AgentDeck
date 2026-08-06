# Development Guide

## Bridge

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".\desktop-bridge[dev]"
pytest desktop-bridge\tests
ruff check desktop-bridge
ruff format --check desktop-bridge
```

Provider lifecycle integrations belong under `desktop-bridge/src/agentdeck_bridge/adapters/` and must implement `AgentAdapter`. Usage presentation fields are the small, provider-aware exception: they are bounded, derived values shared with firmware; credentials and raw provider output stay in the bridge process.

## Firmware

```powershell
pio run -d firmware
```

Hardware constants belong only in `firmware/include/board_config.hpp` and must be backed by the official LILYGO Wiki, schematic, or example code. Do not infer pin assignments from a similar board.

The direct Arduino_GFX UI is intentional for the fixed 320×170 MVP. Introduce LVGL only when interaction complexity justifies its RAM, build, and maintenance cost.

## Definition of done

- Python tests pass on 3.13.
- Ruff lint and format checks pass.
- Protocol examples validate against the schema.
- PlatformIO produces `firmware.bin`.
- `git diff --check` reports no whitespace errors.
