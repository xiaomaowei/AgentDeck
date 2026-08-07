#include "display_ui.hpp"

#include <algorithm>

#include "board_config.hpp"

namespace agentdeck {
namespace {

constexpr uint16_t kBackground = 0x0000;
constexpr uint16_t kPanel = 0x1082;
constexpr uint16_t kPanelAlt = 0x2104;
constexpr uint16_t kMuted = 0xBDF7;
constexpr uint16_t kWhite = 0xFFFF;
constexpr uint16_t kIdle = 0x7BEF;
constexpr uint16_t kCodexBlue = 0x249F;
constexpr uint16_t kAntigravityYellow = 0xFFE0;
constexpr uint16_t kWorking = kCodexBlue;
constexpr uint16_t kWaiting = kAntigravityYellow;
constexpr uint16_t kCompleted = 0x07E0;
constexpr uint16_t kError = 0xF800;
constexpr uint16_t kScanline = 0x1020;
constexpr uint32_t kAnimationIntervalMs = 120;

class DisplayDevice : public lgfx::LGFX_Device {
 public:
  DisplayDevice() {
    auto bus_config = bus_.config();
    bus_config.freq_write = 20000000;
    bus_config.pin_wr = board::kLcdWrite;
    bus_config.pin_rd = board::kLcdRead;
    bus_config.pin_rs = board::kLcdDataCommand;
    bus_config.pin_d0 = board::kLcdData0;
    bus_config.pin_d1 = board::kLcdData1;
    bus_config.pin_d2 = board::kLcdData2;
    bus_config.pin_d3 = board::kLcdData3;
    bus_config.pin_d4 = board::kLcdData4;
    bus_config.pin_d5 = board::kLcdData5;
    bus_config.pin_d6 = board::kLcdData6;
    bus_config.pin_d7 = board::kLcdData7;
    bus_.config(bus_config);
    panel_.setBus(&bus_);

    auto panel_config = panel_.config();
    panel_config.pin_cs = board::kLcdChipSelect;
    panel_config.pin_rst = board::kLcdReset;
    panel_config.pin_busy = -1;
    panel_config.memory_width = 240;
    panel_config.memory_height = 320;
    panel_config.panel_width = board::kPanelWidth;
    panel_config.panel_height = board::kPanelHeight;
    panel_config.offset_x = board::kColumnOffset;
    panel_config.offset_y = 0;
    panel_config.readable = false;
    panel_config.invert = true;
    panel_config.rgb_order = false;
    panel_config.dlen_16bit = false;
    panel_config.bus_shared = false;
    panel_.config(panel_config);
    setPanel(&panel_);
  }

 private:
  lgfx::Bus_Parallel8 bus_;
  lgfx::Panel_ST7789 panel_;
};

size_t utf8CharacterLength(uint8_t lead_byte) {
  if ((lead_byte & 0x80) == 0) return 1;
  if ((lead_byte & 0xE0) == 0xC0) return 2;
  if ((lead_byte & 0xF0) == 0xE0) return 3;
  if ((lead_byte & 0xF8) == 0xF0) return 4;
  return 1;
}

}  // namespace

DisplayUi::DisplayUi() : gfx_(new DisplayDevice()) {}

void DisplayUi::begin() {
  pinMode(board::kLcdPower, OUTPUT);
  digitalWrite(board::kLcdPower, HIGH);
  pinMode(board::kLcdBacklight, OUTPUT);
  digitalWrite(board::kLcdBacklight, HIGH);
  gfx_->init();
  gfx_->setRotation(board::kLandscapeRotation);
  gfx_->setTextWrap(false);
  gfx_->fillScreen(kBackground);
}

void DisplayUi::showConnection(const String& message) {
  state_ = AgentState{};
  state_.project = "USB Dashboard";
  state_.message = message;
  state_.received_at_ms = millis();
  connection_screen_ = true;
  dirty_ = true;
  drawScreen(millis());
}

void DisplayUi::setState(const AgentState& state) {
  const bool entering_idle = state.status == Status::kIdle && state_.status != Status::kIdle;
  if (connection_screen_) {
    usage_visible_ = state.status == Status::kIdle;
  } else if (entering_idle) {
    usage_visible_ = true;
  } else if (state_.status == Status::kIdle && state.status != Status::kIdle) {
    usage_visible_ = false;
  }
  state_ = state;
  connection_screen_ = false;
  dirty_ = true;
}

void DisplayUi::showProjectScreen() {
  if (showsUsage()) {
    usage_visible_ = false;
    dirty_ = true;
  }
}

void DisplayUi::showUsageScreen() {
  if (!connection_screen_) {
    usage_visible_ = true;
    dirty_ = true;
  }
}

void DisplayUi::tick(uint32_t now_ms) {
  const uint32_t elapsed = state_.elapsed_seconds + (now_ms - state_.received_at_ms) / 1000;
  if (dirty_) {
    drawScreen(now_ms);
    last_second_ = elapsed;
  } else if (!showsUsage() && elapsed != last_second_) {
    drawElapsed(now_ms);
    last_second_ = elapsed;
  } else if (!showsUsage() &&
             (state_.status == Status::kWorking || state_.status == Status::kWaiting) &&
             now_ms - last_animation_ >= kAnimationIntervalMs) {
    drawStatusIcon(now_ms);
    last_animation_ = now_ms;
  }
}

void DisplayUi::drawScreen(uint32_t now_ms) {
  gfx_->fillScreen(kBackground);
  for (int16_t y = 2; y < 170; y += 8) {
    gfx_->drawFastHLine(0, y, 320, kScanline);
  }
  if (showsUsage()) {
    drawUsageHeader();
    drawIdleUsage();
  } else {
    drawHeader();
    drawActivity(now_ms);
  }
  drawFooter();
  dirty_ = false;
}

void DisplayUi::drawHeader() {
  gfx_->fillRoundRect(8, 8, 304, 48, 8, kPanel);
  gfx_->setFont(&fonts::efontTW_16);
  const String agent = truncateText(state_.agent, 110, true);
  const int32_t agent_width = gfx_->textWidth(agent);
  gfx_->setTextColor(kWorking);
  gfx_->setCursor(302 - agent_width, 24);
  gfx_->print(agent);
  gfx_->setTextColor(kWhite);
  gfx_->setCursor(18, 24);
  gfx_->print(truncateText(state_.project, 272 - agent_width, true));
  gfx_->setFont(&fonts::efontTW_16);
  gfx_->setTextColor(kWaiting);
  gfx_->setCursor(18, 47);
  gfx_->print(truncateText(state_.conversation_name, 284, true));
}

void DisplayUi::drawUsageHeader() {
  const bool antigravity = state_.usage_provider == "antigravity";
  const uint16_t accent = antigravity ? kAntigravityYellow : kCodexBlue;
  gfx_->drawFastHLine(16, 8, 288, accent);
  gfx_->fillRect(16, 8, 44, 2, accent);
  gfx_->setFont(&fonts::efontTW_16);
  gfx_->setTextColor(accent);
  gfx_->setCursor(18, 22);
  gfx_->print(antigravity ? "ANTIGRAVITY // USAGE" : "CODEX // USAGE");
  gfx_->setTextColor(kMuted);
  gfx_->setCursor(18, 40);
  const String model = truncateText(state_.usage_model_label, 276, true);
  if (!model.isEmpty()) {
    gfx_->print(model);
  } else {
    gfx_->print(antigravity ? "MODEL QUOTA" : "ACCOUNT LIMIT");
  }
  gfx_->drawFastHLine(16, 48, 288, kPanelAlt);
}

void DisplayUi::drawActivity(uint32_t now_ms) {
  gfx_->fillRoundRect(18, 62, 154, 32, 12, kPanel);
  drawStatusIcon(now_ms);
  gfx_->setFont(&fonts::efontTW_24);
  gfx_->setTextSize(26.0f / 24.0f);
  gfx_->setTextColor(statusColor());
  gfx_->setCursor(45, 65);
  gfx_->print(statusLabel(state_.status));
  gfx_->setTextSize(1.0f);
  drawElapsed(now_ms);
  drawWrappedMessage(state_.message, 108);
}

void DisplayUi::drawIdleUsage() {
  const bool antigravity = state_.usage_provider == "antigravity";
  const uint16_t accent = antigravity ? kAntigravityYellow : kCodexBlue;
  gfx_->setFont(&fonts::efontTW_16);
  const int8_t weekly = state_.usage_weekly_remaining_percent >= 0
                            ? state_.usage_weekly_remaining_percent
                            : state_.usage_remaining_percent;
  if (weekly < 0) {
    gfx_->setTextColor(accent);
    gfx_->setCursor(18, 70);
    gfx_->print("QUOTA UNAVAILABLE");
    gfx_->setTextColor(kMuted);
    gfx_->setCursor(18, 91);
    gfx_->print(truncateText(antigravity ? "AGY UNAVAILABLE"
                                         : "CODEX QUOTA UNAVAILABLE",
                             276, true));
    gfx_->drawFastHLine(18, 108, 284, kPanelAlt);
    return;
  }
  drawQuotaBar("WEEKLY", weekly, state_.usage_weekly_refresh_text, 56, accent);
  if (antigravity) {
    gfx_->drawFastHLine(18, 94, 284, kPanelAlt);
    drawQuotaBar("5-HOUR", state_.usage_five_hour_remaining_percent,
                 state_.usage_five_hour_refresh_text, 100, accent);
  } else {
    gfx_->drawFastHLine(18, 94, 284, kPanelAlt);
    gfx_->setTextColor(kMuted);
    gfx_->setCursor(18, 100);
    gfx_->print("RESET " + state_.usage_reset_date);
    const String available =
        "AVAILABLE " + String(state_.usage_reset_available) + "x";
    gfx_->setTextColor(kCompleted);
    gfx_->setCursor(312 - gfx_->textWidth(available), 100);
    gfx_->print(available);
    gfx_->setTextColor(kMuted);
    gfx_->setCursor(18, 118);
    gfx_->print("FULL RESET N/A");
  }
}

void DisplayUi::drawQuotaBar(const String& label, int8_t remaining_percent,
                             const String& refresh_text, int16_t top,
                             uint16_t accent) {
  gfx_->setFont(&fonts::efontTW_16);
  gfx_->setTextColor(accent);
  gfx_->setCursor(18, top);
  gfx_->print(label);
  const String percent = remaining_percent < 0 ? "N/A" : String(remaining_percent) + "%";
  gfx_->setTextColor(remaining_percent < 0 ? kMuted : kWhite);
  gfx_->setCursor(312 - gfx_->textWidth(percent), top);
  gfx_->print(percent);
  if (remaining_percent < 0) {
    gfx_->setTextColor(kMuted);
    gfx_->setCursor(18, top + 25);
    gfx_->print("No quota data");
    return;
  }
  constexpr int16_t kBarX = 18;
  constexpr int16_t kBarWidth = 284;
  gfx_->fillRect(kBarX, top + 16, kBarWidth, 7, kBackground);
  const int16_t fill_width =
      static_cast<int16_t>(kBarWidth * remaining_percent / 100);
  if (fill_width > 0) gfx_->fillRect(kBarX, top + 16, fill_width, 7, accent);
  gfx_->setTextColor(kMuted);
  gfx_->setCursor(18, top + 25);
  gfx_->print(truncateText(refresh_text, 276, true));
}

void DisplayUi::drawFooter() {
  const uint16_t accent = showsUsage()
                              ? (state_.usage_provider == "antigravity"
                                     ? kAntigravityYellow
                                     : kCodexBlue)
                              : statusColor();
  if (showsUsage()) {
    gfx_->drawFastHLine(16, 138, 288, kPanelAlt);
    gfx_->fillRect(16, 138, 44, 2, accent);
  } else {
    gfx_->fillRoundRect(8, 138, 148, 25, 6, kPanel);
    gfx_->fillRoundRect(164, 138, 148, 25, 6, kPanel);
    gfx_->fillRect(8, 138, 148, 2, accent);
    gfx_->fillRect(164, 138, 148, 2, accent);
  }
  gfx_->setTextColor(kWhite);
  gfx_->setFont(&fonts::efontTW_16);
  const String bottom_text = state_.requires_action ? "BOTTOM OK" : "CHAT / 2x PROJ";
  const String top_text = state_.requires_action ? "TOP NO" : "TOP 1x VIEW 2x SWAP";
  gfx_->setCursor(8 + (148 - gfx_->textWidth(bottom_text)) / 2, 145);
  gfx_->print(bottom_text);
  gfx_->setCursor(164 + (148 - gfx_->textWidth(top_text)) / 2, 145);
  gfx_->print(top_text);
}

void DisplayUi::drawElapsed(uint32_t now_ms) {
  const uint32_t elapsed = state_.elapsed_seconds + (now_ms - state_.received_at_ms) / 1000;
  const uint32_t hours = elapsed / 3600;
  const uint8_t minutes = (elapsed % 3600) / 60;
  const uint8_t seconds = elapsed % 60;
  char time_text[16];
  snprintf(time_text, sizeof(time_text), "%02lu:%02u:%02u",
           static_cast<unsigned long>(hours), minutes, seconds);
  gfx_->fillRect(170, 61, 142, 28, kBackground);
  gfx_->setTextColor(kMuted);
  gfx_->setFont(&fonts::efontTW_16);
  const String spend_text = "spend: " + String(time_text);
  gfx_->setCursor(312 - gfx_->textWidth(spend_text), 67);
  gfx_->print(spend_text);
}

void DisplayUi::drawStatusIcon(uint32_t now_ms) {
  const uint8_t phase = (now_ms / kAnimationIntervalMs) % 8;
  const int16_t radius = 7 + (phase <= 4 ? phase : 8 - phase);
  gfx_->fillCircle(31, 78, 10, kPanel);
  gfx_->fillCircle(31, 78, std::min<int16_t>(radius, 7), statusColor());
}

void DisplayUi::drawWrappedMessage(const String& message, int16_t top) {
  constexpr int32_t kMessageWidth = 284;
  const uint8_t max_lines = 1;
  gfx_->setTextColor(kWhite);
  gfx_->setFont(&fonts::efontTW_24);
  gfx_->setTextSize(22.0f / 24.0f);

  String lines[max_lines];
  String current_line;
  uint8_t line = 0;
  size_t index = 0;
  for (; index < message.length() && line < max_lines;) {
    const size_t char_length =
        std::min(utf8CharacterLength(static_cast<uint8_t>(message[index])),
                 message.length() - index);
    const String character = message.substring(index, index + char_length);
    const String candidate = current_line + character;
    if (!current_line.isEmpty() && gfx_->textWidth(candidate) > kMessageWidth) {
      lines[line] = current_line;
      current_line = character;
      ++line;
    } else {
      current_line = candidate;
    }
    index += char_length;
  }
  if (!current_line.isEmpty() && line < max_lines) {
    lines[line] = current_line;
  }
  if (index < message.length()) {
    lines[max_lines - 1] = truncateText(lines[max_lines - 1], kMessageWidth, true);
  }
  for (uint8_t current = 0; current < max_lines; ++current) {
    if (!lines[current].isEmpty()) {
      gfx_->setCursor(18, top + current * 20);
      gfx_->print(lines[current]);
    }
  }
  gfx_->setTextSize(1.0f);
}

String DisplayUi::truncateText(const String& text, int32_t width, bool ellipsis) const {
  if (gfx_->textWidth(text) <= width) return text;
  const String suffix = ellipsis ? "..." : "";
  String result;
  for (size_t index = 0; index < text.length();) {
    const size_t char_length = std::min(utf8CharacterLength(static_cast<uint8_t>(text[index])),
                                        text.length() - index);
    const String candidate = result + text.substring(index, index + char_length) + suffix;
    if (gfx_->textWidth(candidate) > width) break;
    result += text.substring(index, index + char_length);
    index += char_length;
  }
  return result + suffix;
}

bool DisplayUi::showsUsage() const {
  return !connection_screen_ && usage_visible_;
}

uint16_t DisplayUi::statusColor() const {
  switch (state_.status) {
    case Status::kWorking:
      return kWorking;
    case Status::kWaiting:
      return kWaiting;
    case Status::kCompleted:
      return kCompleted;
    case Status::kError:
      return kError;
    default:
      return kIdle;
  }
}

const char* DisplayUi::statusLabel(Status status) {
  switch (status) {
    case Status::kWorking:
      return "WORKING";
    case Status::kWaiting:
      return "WAITING";
    case Status::kCompleted:
      return "COMPLETED";
    case Status::kError:
      return "ERROR";
    default:
      return "IDLE";
  }
}

}  // namespace agentdeck
