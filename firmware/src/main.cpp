#include <Arduino.h>

#include "agent_state.hpp"
#include "board_config.hpp"
#include "bridge_client.hpp"
#include "display_ui.hpp"

namespace {

constexpr uint32_t kDebounceMs = 45;
constexpr uint32_t kProjectDoublePressMs = 350;
constexpr uint32_t kUsageDoublePressMs = 700;
constexpr size_t kUsbRxBufferSize = 4096;

agentdeck::DisplayUi display;
agentdeck::BridgeClient bridge;
agentdeck::AgentState current_state;
bool was_connected = false;
bool bottom_press_pending = false;
uint32_t bottom_press_at = 0;
bool top_press_pending = false;
uint32_t top_press_at = 0;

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
    } else if (bottom_press_pending && now_ms - bottom_press_at <= kProjectDoublePressMs) {
      bottom_press_pending = false;
      display.showProjectScreen();
      bridge.sendAction("next_project");
    } else {
      bottom_press_pending = true;
      bottom_press_at = now_ms;
    }
  }
  if (bottom_press_pending && now_ms - bottom_press_at > kProjectDoublePressMs) {
    bottom_press_pending = false;
    display.showProjectScreen();
    bridge.sendAction("next");
  }
  if (pressed(right_button, now_ms)) {
    if (current_state.requires_action) {
      top_press_pending = false;
      bridge.sendAction("reject", current_state.target_id);
    } else if (top_press_pending && now_ms - top_press_at <= kUsageDoublePressMs) {
      top_press_pending = false;
      display.showUsageScreen();
      bridge.sendAction("usage_next");
    } else {
      top_press_pending = true;
      top_press_at = now_ms;
    }
  }
  if (top_press_pending && now_ms - top_press_at > kUsageDoublePressMs) {
    top_press_pending = false;
    if (current_state.requires_action) {
      bridge.sendAction("reject", current_state.target_id);
    } else {
      display.showUsageScreen();
      bridge.sendAction("usage");
    }
  }
}

}  // namespace

void setup() {
  Serial.setRxBufferSize(kUsbRxBufferSize);
  Serial.begin(115200);
  pinMode(agentdeck::board::kLeftButton, INPUT_PULLUP);
  pinMode(agentdeck::board::kRightButton, INPUT_PULLUP);
  display.begin();
  display.showConnection("Waiting for USB bridge");
  bridge.begin([](const agentdeck::AgentState& state) {
    current_state = state;
    display.setState(state);
  });
}

void loop() {
  const uint32_t now_ms = millis();
  bridge.tick(now_ms);
  if (bridge.connected() != was_connected) {
    was_connected = bridge.connected();
    display.showConnection(was_connected ? "USB connected. Waiting for Codex"
                                         : "Waiting for USB bridge");
  }
  handleButtons(now_ms);
  display.tick(now_ms);
  delay(5);
}
