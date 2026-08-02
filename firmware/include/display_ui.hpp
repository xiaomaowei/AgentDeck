#pragma once

#include <Arduino_GFX_Library.h>

#include "agent_state.hpp"

namespace agentdeck {

class DisplayUi {
 public:
  DisplayUi();
  void begin();
  void showProvisioning(const String& ssid, const String& password);
  void showConnection(const String& message);
  void setState(const AgentState& state);
  void tick(uint32_t now_ms);

 private:
  void drawScreen(uint32_t now_ms);
  void drawElapsed(uint32_t now_ms);
  void drawStatusIcon(uint32_t now_ms);
  void drawWrappedMessage(const String& message);
  uint16_t statusColor() const;
  static const char* statusLabel(Status status);

  Arduino_DataBus* bus_;
  Arduino_GFX* gfx_;
  AgentState state_;
  bool dirty_ = true;
  uint32_t last_second_ = 0;
  uint32_t last_animation_ = 0;
};

}  // namespace agentdeck
