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
| Device → Bridge | `action` | `next`, `clear`, `approve`, or `reject` |
| Bridge → device | `action_result` | Whether an action was accepted |
| Either | `ping`, `pong` | Reserved application-level health messages |
| Bridge → device | `error` | Invalid message details |

`approve` and `reject` must include the current state's `target_id`. Stale or unknown identifiers are rejected, preventing a delayed button press from deciding a newer request.

The [JSON Schema](../protocol/agentdeck-v1.schema.json) is authoritative for stable v1 message fields. Receivers must ignore unknown future message types. The desktop Bridge automatically reopens the USB serial port after disconnection.
