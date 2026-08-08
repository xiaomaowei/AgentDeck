# Codex Hook Integration

AgentDeck uses Codex's official command lifecycle Hooks. Each handler receives JSON on `stdin`; `agentdeck-hook` forwards that object to `POST /api/v1/hooks/codex` and writes the Bridge response to `stdout`.

## Review and trust

The current Windows Desktop App command menu may not expose `/hooks`. Review and trust the
project hook definitions once from the Codex CLI instead:

```powershell
cd C:\Users\Denis_Wei\Documents\prog\AgentDesk
codex
# Then enter: /hooks
```

After trusting the definitions, start a new Desktop App conversation in this repository.

## All-project monitoring

Codex also loads user-level hooks from `C:\Users\<your-user>\.codex\hooks.json`.
AgentDeck can use that location to monitor all local projects with one Bridge instance.
Run `.\.codex\install-global-hooks.ps1` from the AgentDeck project to generate this
configuration. The hook command references the AgentDeck project's `.venv`, while each
incoming event supplies its own `cwd` for project grouping. Trust the user-level hook
once with `/hooks` in the Codex CLI, then start a new conversation after the trust
change. Do not enable this repository's project-local example at the same time because
Codex runs matching global and project hooks concurrently.

## Event mapping

| Codex event | AgentDeck status | Message source |
| --- | --- | --- |
| `SessionStart` | Idle | Session ready |
| `UserPromptSubmit` | Working | Session index title becomes conversation name; prompt fallback skips attachment metadata |
| `PreToolUse` | Working | Tool name |
| `PostToolUse` | Working | Tool name |
| `PermissionRequest` | Waiting | Description or tool name |
| `Stop` | Completed | Compact task-completed summary |
| `SessionEnd` | Idle | Session ended |

## Approval flow

1. Codex invokes `PermissionRequest` before showing a supported approval prompt.
2. The command hook sends the event to the Bridge and waits.
3. The Bridge publishes `requires_action: true` with a correlation `target_id`.
4. Android maps its action buttons to generic `approve` and `reject` requests.
5. The Codex adapter returns the documented `hookSpecificOutput.decision.behavior` value.
6. After 300 seconds, the Bridge returns no decision and Codex uses its normal prompt.

## Current limitations

- Codex Hooks cover local function tools but not hosted tools such as Web Search, and specialized paths can opt out.
- `PermissionRequest` only fires for operations that Codex would otherwise ask to approve.
- Multiple matching permission hooks may run; any `deny` decision wins.
- Project hooks run only for trusted repositories and changed command definitions must be trusted again with `/hooks` in the Codex CLI. User-level hooks apply independently of project trust.
- `SessionEnd` can be delayed until an open conversation closes or becomes idle.
- AgentDeck does not parse Codex transcript files because their format is explicitly not a stable Hook interface.
- The MVP's approval wait is held by one HTTP request; a production deployment should add durable correlation before scaling to multiple Bridge processes.

Official references: [Codex Hooks](https://learn.chatgpt.com/docs/hooks) and [advanced configuration](https://learn.chatgpt.com/docs/config-file/config-advanced#hooks).
