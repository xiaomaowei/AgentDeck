#pragma once

#include <LovyanGFX.hpp>

#include "agent_state.hpp"

namespace agentdeck {

class DisplayUi {
 public:
  DisplayUi();
  void begin();
  void showConnection(const String& message);
  void setState(const AgentState& state);
  void showProjectScreen();
  void showUsageScreen();
  void tick(uint32_t now_ms);

 private:
  void drawScreen(uint32_t now_ms);
  void drawActivity(uint32_t now_ms);
  void drawIdleUsage();
  void drawHeader();
  void drawUsageHeader();
  void drawFooter();
  void drawElapsed(uint32_t now_ms);
  void drawStatusIcon(uint32_t now_ms);
  void drawWrappedMessage(const String& message, int16_t top);
  void drawCyberFrame(int16_t x, int16_t y, int16_t width, int16_t height,
                      uint16_t accent);
  void drawQuotaBar(const String& label, int8_t remaining_percent,
                    const String& refresh_text, int16_t top, uint16_t accent);
  String truncateText(const String& text, int32_t width, bool ellipsis = false) const;
  bool showsUsage() const;
  uint16_t statusColor() const;
  static const char* statusLabel(Status status);

  lgfx::LGFX_Device* gfx_;
  AgentState state_;
  bool connection_screen_ = true;
  bool usage_visible_ = true;
  bool dirty_ = true;
  uint32_t last_second_ = 0;
  uint32_t last_animation_ = 0;
};

}  // namespace agentdeck
