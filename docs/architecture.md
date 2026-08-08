# Architecture

AgentDeck separates agent-specific lifecycle input from Android dashboard delivery.

```mermaid
flowchart LR
    A["AI coding agent"] -->|"lifecycle Hook"| B["Agent adapter"]
    B --> C["State store and approval broker"]
    C --> D["Bridge HTTP :8765"]
    D <-->|"Dashboard JSON + SSE / adb reverse"| E["Android app"]
    E -->|"generic action"| D
    D --> B
```

## Components

- `AgentAdapter`: translates lifecycle input and generic actions.
- `StateStore`: keeps current state for each agent/session.
- `ApprovalBroker`: correlates Android actions with a pending provider Hook.
- `BridgeService`: provides local Hook and dashboard HTTP endpoints.
- Android app: subscribes via SSE and posts generic actions.
- `UsbSerialTransport`: retained shared Bridge transport; Android-only mode disables it with `AGENTDECK_USB_ENABLED=0`.

The Bridge binds to `127.0.0.1`. `adb reverse tcp:8765 tcp:8765` gives the USB-connected phone access without LAN exposure. Do not listen on a network interface without authentication and transport security.
