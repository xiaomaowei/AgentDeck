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

}  // namespace

DisplayUi::DisplayUi() {
  bus_ = new Arduino_ESP32PAR8Q(
      board::kLcdDataCommand, board::kLcdChipSelect, board::kLcdWrite, board::kLcdRead,
      board::kLcdData0, board::kLcdData1, board::kLcdData2, board::kLcdData3,
      board::kLcdData4, board::kLcdData5, board::kLcdData6, board::kLcdData7);
  gfx_ = new Arduino_ST7789(bus_, board::kLcdReset, 0, true, board::kPanelWidth,
                            board::kPanelHeight, board::kColumnOffset, 0,
                            board::kColumnOffset, 0);
}

void DisplayUi::begin() {
  pinMode(board::kLcdPower, OUTPUT);
  digitalWrite(board::kLcdPower, HIGH);
  pinMode(board::kLcdBacklight, OUTPUT);
  digitalWrite(board::kLcdBacklight, HIGH);
  gfx_->begin();
  gfx_->setRotation(board::kLandscapeRotation);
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
  gfx_->setTextSize(1);
  gfx_->setTextColor(kWorking);
  gfx_->setCursor(18, 14);
  gfx_->print(state_.agent.substring(0, 38));
  gfx_->setTextSize(2);
  gfx_->setTextColor(kWhite);
  gfx_->setCursor(18, 24);
  gfx_->print(state_.project.substring(0, 24));

  drawStatusIcon(now_ms);
  gfx_->setTextSize(2);
  gfx_->setTextColor(statusColor());
  gfx_->setCursor(46, 58);
  gfx_->print(statusLabel(state_.status));
  drawWrappedMessage(state_.message);

  drawElapsed(now_ms);

  gfx_->fillRoundRect(8, 138, 148, 25, 6, kPanel);
  gfx_->fillRoundRect(164, 138, 148, 25, 6, kPanel);
  gfx_->setTextColor(kWhite);
  gfx_->setTextSize(1);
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
  gfx_->setTextSize(2);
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
  const size_t chars_per_line = connection_screen_ ? 47 : 24;
  const uint8_t max_lines = 2;
  gfx_->setTextColor(kWhite);
  gfx_->setTextSize(connection_screen_ ? 1 : 2);
  String remaining = message;
  for (uint8_t line = 0; line < max_lines && !remaining.isEmpty(); ++line) {
    size_t split = std::min(chars_per_line, remaining.length());
    if (split < remaining.length()) {
      const int space = remaining.substring(0, split + 1).lastIndexOf(' ');
      if (space > static_cast<int>(chars_per_line / 2)) split = static_cast<size_t>(space);
    }
    gfx_->setCursor(18, 85 + line * (connection_screen_ ? 14 : 20));
    gfx_->print(remaining.substring(0, split));
    remaining = remaining.substring(std::min(split + 1, remaining.length()));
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
