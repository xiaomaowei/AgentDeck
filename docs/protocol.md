# AgentDeck Protocol v1

Devices exchange UTF-8, newline-delimited JSON over USB CDC Serial at 115200 baud. Every line contains one JSON envelope with:

- `version`: protocol major/minor string (`1.0`)
- `type`: message discriminator
- `id`: sender-generated correlation/debug identifier
- `timestamp`: RFC 3339 UTC timestamp, or `null` for devices without a synchronized clock
- `payload`: type-specific object

## Message types

| Direction | Type | Purpose |
| --- | --- | --- |
| Bridge → device | `state` | Current selected agent/session state |
| Device → Bridge | `action` | `next`, `next_project`, `previous_project`, `select_project`, `usage`, `usage_next`, `clear`, `approve`, or `reject` |
| Bridge → device | `action_result` | Whether an action was accepted |
| Either | `ping`, `pong` | Reserved application-level health messages |
| Bridge → device | `error` | Invalid message details |

`next` cycles conversations within the current project, `next_project` and `previous_project` cycle projects, and `select_project` targets a specific project state using its `target_id`. `usage` requests a refreshed snapshot, while `usage_next` cycles the selected usage provider before refreshing it. The Bridge writes `usage_provider` before attempting the provider read, so an unavailable Antigravity CLI still produces an explicit Antigravity state instead of leaving the device on Codex. `clear` clears the current state. `approve` and `reject` must include the current state's `target_id`. Stale or unknown identifiers are rejected, preventing a delayed button press from deciding a newer request.

The optional `conversation_tokens` field (non-negative integer) represents the total cumulative conversation token consumption parsed from the local Codex session rollout log.

The optional `conversation_name` state field uses the local Codex
`~/.codex/session_index.jsonl` thread title when available. If the index is not
available, it falls back to the first non-empty line of the first user content,
skipping attachment metadata, and preserves the result across lifecycle events.

The [JSON Schema](../protocol/agentdeck-v1.schema.json) is authoritative for stable v1 message fields. Receivers must ignore unknown future message types. The desktop Bridge automatically reopens the USB serial port after disconnection.

## Optional idle usage fields

For an idle state, the Bridge can include these optional `state.payload` fields.
They are derived locally and never contain an account identifier, token, or raw CLI
output. The legacy fields remain for older devices.

| Field | Type | Meaning |
| --- | --- | --- |
| `usage_remaining_percent` | integer | Remaining percentage in the primary weekly usage window (`0`–`100`) |
| `usage_reset_date` | string | Local reset date formatted as `M/D` |
| `usage_reset_available` | integer | Available usage-reset credits in the account |
| `usage_provider` | `codex` or `antigravity` | Provider currently shown on the device |
| `usage_model_label` | string | Compact model-group label when supplied by Antigravity |
| `usage_weekly_remaining_percent` | integer | Primary weekly quota remaining (`0`–`100`) |
| `usage_weekly_refresh_text` | string | Provider refresh/status text for the weekly quota |
| `usage_five_hour_remaining_percent` | integer | Primary five-hour quota remaining (`0`–`100`) |
| `usage_five_hour_refresh_text` | string | Provider refresh/status text for the five-hour quota |
| `usage_buckets` | array | Additional provider quota buckets with label, percentage, and refresh text |

Older devices can ignore these fields. When the values are absent, the firmware
renders an explicit provider-unavailable usage card. The 320×170 firmware decoder
accepts the larger provider-aware state envelope, including Antigravity bucket
metadata.
