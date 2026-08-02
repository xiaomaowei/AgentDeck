# Architecture

AgentDeck separates agent-specific lifecycle inputs from the device protocol.

```mermaid
flowchart LR
    A[AI coding agent] -->|lifecycle hook| B[Agent adapter]
    B --> C[State store]
    C --> D[WebSocket hub]
    D <-->|AgentDeck Protocol v1| E[LILYGO T-Display-S3]
    E -->|generic action| D
    D --> F[Approval broker]
    F --> B
```

The firmware only understands AgentDeck state and action messages. Provider
adapters own event mapping and any provider-specific approval response.

## Components

- `AgentAdapter`: translates lifecycle input and generic actions at the provider boundary.
- `StateStore`: keeps the latest state for each agent/session and selects the active display.
- `ApprovalBroker`: correlates a device action with a pending synchronous provider hook.
- `BridgeService`: exposes the hook HTTP endpoint and device WebSocket endpoint.
- `BridgeClient`: reconnecting firmware transport with no provider-specific logic.
- `DisplayUi`: direct Arduino_GFX rendering for the small fixed-resolution MVP.

State is intentionally in memory for v0.1. Restarting the bridge resets the dashboard but does not affect the underlying agent session.

## Security boundary

The MVP is designed for a trusted private LAN. It has no authentication or TLS, so do not expose port 8765 to the public internet. Provider hooks fail open when the bridge is unavailable; this preserves Codex availability but means AgentDeck is not an enforcement control.

