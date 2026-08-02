# Contributing to AgentDeck

Thank you for helping build an agent-neutral desktop dashboard.

1. Create a focused branch from `main`.
2. Keep provider-specific behavior behind an `AgentAdapter`.
3. Add or update tests for Bridge changes.
4. Verify the firmware build for embedded changes.
5. Use Conventional Commits such as `feat:`, `fix:`, `docs:`, or `refactor:`.

Run before opening a pull request:

```powershell
python -m pytest desktop-bridge\tests
ruff check desktop-bridge
ruff format --check desktop-bridge
pio run -d firmware
git diff --check
```

Never commit credentials, `.env` files, Wi-Fi secrets, local Codex state, or generated PlatformIO output.
