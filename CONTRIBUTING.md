# Contributing to AgentDeck

Thank you for helping build an agent-neutral desktop dashboard.

1. Create a focused branch from `main`.
2. Keep provider-specific behavior behind an `AgentAdapter`.
3. Add or update tests for Bridge changes.
4. Verify the firmware build for embedded changes.
5. Use Conventional Commits such as `feat:`, `fix:`, `docs:`, or `refactor:`.

Run before opening a pull request (repo-root quiet commands):

```powershell
.\.venv\Scripts\python.exe -m pytest desktop-bridge\tests -q --tb=short
.\.venv\Scripts\ruff.exe check desktop-bridge
.\.venv\Scripts\ruff.exe format --check desktop-bridge
.\.venv\Scripts\pio.exe run -d firmware -s
.\android-app\gradlew.bat -p android-app testDebugUnitTest assembleDebug lintDebug -q --console=plain
git diff --check
```

> **Note:** If debugging failures, omit quiet flags (`-q`, `-s`) to re-run in verbose mode. Android should retain `--console=plain` as it is not a quiet flag and avoids ANSI/dynamic console output.

Never commit credentials, `.env` files, Wi-Fi secrets, local Codex state, or generated PlatformIO output.
