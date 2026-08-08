# Contributing to AgentDeck

Thank you for helping build an agent-neutral Android dashboard.

1. Create a focused branch from `main`.
2. Keep provider-specific behaviour behind an `AgentAdapter`.
3. Add or update tests for Bridge or Android changes.
4. Preserve Android-only mode with `AGENTDECK_USB_ENABLED=0`.
5. Use Conventional Commits such as `feat:`, `fix:`, `docs:`, or `refactor:`.

Run before opening a pull request:

```powershell
.\.venv\Scripts\python.exe -m pytest desktop-bridge\tests -q --tb=short
.\.venv\Scripts\ruff.exe check desktop-bridge
.\.venv\Scripts\ruff.exe format --check desktop-bridge
.\android-app\gradlew.bat -p android-app testDebugUnitTest assembleDebug lintDebug -q --console=plain
git diff --check
```

Never commit credentials, `.env` files, Android local properties, local Codex state, or generated build output.
