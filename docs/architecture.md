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

