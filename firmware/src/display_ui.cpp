#include "display_ui.hpp"

#include <algorithm>

#include "board_config.hpp"

namespace agentdeck {
namespace {

constexpr uint16_t kBackground = 0x0841;
constexpr uint16_t kPanel = 0x1082;
constexpr uint16_t kMuted = 0x8C71;
constexpr uint16_t kWhite = 0xFFFF;
constexpr uint16_t kIdle = 0x8410;
constexpr uint16_t kWorking = 0x249F;
constexpr uint16_t kWaiting = 0xFDC0;
constexpr uint16_t kCompleted = 0x3666;
constexpr uint16_t kError = 0xF986;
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
  state_ = state;
  connection_screen_ = false;
  dirty_ = true;
}

void DisplayUi::tick(uint32_t now_ms) {
  const uint32_t elapsed = state_.elapsed_seconds + (now_ms - state_.received_at_ms) / 1000;
  if (dirty_) {
    drawScreen(now_ms);
    last_second_ = elapsed;
  } else if (elapsed != last_second_) {
    drawElapsed(now_ms);
    last_second_ = elapsed;
  } else if ((state_.status == Status::kWorking || state_.status == Status::kWaiting) &&
             now_ms - last_animation_ >= kAnimationIntervalMs) {
    drawStatusIcon(now_ms);
    last_animation_ = now_ms;
  }
}

void DisplayUi::drawScreen(uint32_t now_ms) {
  gfx_->fillScreen(kBackground);
  gfx_->fillRoundRect(8, 8, 304, 42, 8, kPanel);
  gfx_->setFont(&fonts::efontTW_12);
  gfx_->setTextColor(kWorking);
  gfx_->setCursor(18, 14);
  gfx_->print(state_.agent.substring(0, 38));
  gfx_->setFont(&fonts::efontTW_16);
  gfx_->setTextColor(kWhite);
  gfx_->setCursor(18, 24);
  gfx_->print(state_.project.substring(0, 24));

  drawStatusIcon(now_ms);
  gfx_->setFont(&fonts::efontTW_16);
  gfx_->setTextColor(statusColor());
  gfx_->setCursor(46, 58);
  gfx_->print(statusLabel(state_.status));
  drawWrappedMessage(state_.message);

  drawElapsed(now_ms);

  gfx_->fillRoundRect(8, 138, 148, 25, 6, kPanel);
  gfx_->fillRoundRect(164, 138, 148, 25, 6, kPanel);
  gfx_->setTextColor(kWhite);
  gfx_->setFont(&fonts::efontTW_12);
  gfx_->setCursor(state_.requires_action ? 55 : 49, 147);
  gfx_->print(state_.requires_action ? "BOTTOM OK" : "BOTTOM NEXT");
  gfx_->setCursor(state_.requires_action ? 220 : 211, 147);
  gfx_->print(state_.requires_action ? "TOP NO" : "TOP CLEAR");
  dirty_ = false;
}

void DisplayUi::drawElapsed(uint32_t now_ms) {
  const uint32_t elapsed = state_.elapsed_seconds + (now_ms - state_.received_at_ms) / 1000;
  const uint32_t hours = elapsed / 3600;
  const uint8_t minutes = (elapsed % 3600) / 60;
  const uint8_t seconds = elapsed % 60;
  char time_text[16];
  snprintf(time_text, sizeof(time_text), "%02lu:%02u:%02u",
           static_cast<unsigned long>(hours), minutes, seconds);
  gfx_->fillRect(202, 56, 110, 20, kBackground);
  gfx_->setTextColor(kMuted);
  gfx_->setFont(&fonts::efontTW_16);
  gfx_->setCursor(206, 58);
  gfx_->print(time_text);
}

void DisplayUi::drawStatusIcon(uint32_t now_ms) {
  const uint8_t phase = (now_ms / kAnimationIntervalMs) % 8;
  const int16_t radius = 7 + (phase <= 4 ? phase : 8 - phase);
  gfx_->fillCircle(26, 65, 13, kBackground);
  gfx_->fillCircle(26, 65, radius, statusColor());
}

void DisplayUi::drawWrappedMessage(const String& message) {
  constexpr int32_t kMessageWidth = 284;
  const uint8_t max_lines = 2;
  gfx_->setTextColor(kWhite);
  gfx_->setFont(connection_screen_ ? &fonts::efontTW_12 : &fonts::efontTW_16);

  String current_line;
  uint8_t line = 0;
  for (size_t index = 0; index < message.length() && line < max_lines;) {
    const size_t char_length =
        std::min(utf8CharacterLength(static_cast<uint8_t>(message[index])),
                 message.length() - index);
    const String character = message.substring(index, index + char_length);
    const String candidate = current_line + character;
    if (!current_line.isEmpty() && gfx_->textWidth(candidate) > kMessageWidth) {
      gfx_->setCursor(18, 85 + line * (connection_screen_ ? 14 : 20));
      gfx_->print(current_line);
      current_line = character;
      ++line;
    } else {
      current_line = candidate;
    }
    index += char_length;
  }
  if (!current_line.isEmpty() && line < max_lines) {
    gfx_->setCursor(18, 85 + line * (connection_screen_ ? 14 : 20));
    gfx_->print(current_line);
  }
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
