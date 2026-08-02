#include <Arduino.h>

#include "agent_state.hpp"
#include "board_config.hpp"
#include "bridge_client.hpp"
#include "device_config.hpp"
#include "display_ui.hpp"

namespace {

constexpr uint32_t kDebounceMs = 45;
constexpr uint32_t kPortalHoldMs = 1500;

agentdeck::DisplayUi display;
agentdeck::DeviceConfig config;
agentdeck::BridgeClient bridge;
agentdeck::AgentState current_state;

struct Button {
  explicit Button(uint8_t button_pin) : pin(button_pin) {}

  uint8_t pin;
  bool previous = HIGH;
  uint32_t changed_at = 0;
};

Button left_button{agentdeck::board::kLeftButton};
Button right_button{agentdeck::board::kRightButton};

bool pressed(Button& button, uint32_t now_ms) {
  const bool reading = digitalRead(button.pin);
  if (reading != button.previous && now_ms - button.changed_at >= kDebounceMs) {
    button.previous = reading;
    button.changed_at = now_ms;
    return reading == LOW;
  }
  return false;
}

void handleButtons(uint32_t now_ms) {
  if (pressed(left_button, now_ms)) {
    if (current_state.requires_action) {
      bridge.sendAction("approve", current_state.target_id);
    } else {
      bridge.sendAction("next");
    }
  }
  if (pressed(right_button, now_ms)) {
    if (current_state.requires_action) {
      bridge.sendAction("reject", current_state.target_id);
    } else {
      bridge.sendAction("clear");
    }
  }
}

}  // namespace

void setup() {
  Serial.begin(115200);
  pinMode(agentdeck::board::kLeftButton, INPUT_PULLUP);
  pinMode(agentdeck::board::kRightButton, INPUT_PULLUP);
  display.begin();

  const bool force_portal = digitalRead(agentdeck::board::kLeftButton) == LOW &&
                            digitalRead(agentdeck::board::kRightButton) == LOW;
  if (force_portal) delay(kPortalHoldMs);
  display.showProvisioning(config.setupSsid(), config.setupPassword());
  if (!config.connect(force_portal)) {
    display.showConnection("Wi-Fi setup timed out. Restart to retry.");
    return;
  }

  display.showConnection("Connecting to desktop bridge");
  bridge.begin(config.bridgeHost(), config.bridgePort(), [](const agentdeck::AgentState& state) {
    current_state = state;
    display.setState(state);
  });
}

void loop() {
  const uint32_t now_ms = millis();
  bridge.tick(now_ms);
  handleButtons(now_ms);
  display.tick(now_ms);
  delay(5);
}
