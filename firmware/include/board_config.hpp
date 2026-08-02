#pragma once

#include <Arduino.h>

namespace agentdeck::board {

// Verified against LILYGO's T-Display-S3 Wiki and Arduino_GFXDemo example.
constexpr uint8_t kLcdPower = 15;
constexpr uint8_t kLcdBacklight = 38;
constexpr uint8_t kLcdReset = 5;
constexpr uint8_t kLcdChipSelect = 6;
constexpr uint8_t kLcdDataCommand = 7;
constexpr uint8_t kLcdWrite = 8;
constexpr uint8_t kLcdRead = 9;
constexpr uint8_t kLcdData0 = 39;
constexpr uint8_t kLcdData1 = 40;
constexpr uint8_t kLcdData2 = 41;
constexpr uint8_t kLcdData3 = 42;
constexpr uint8_t kLcdData4 = 45;
constexpr uint8_t kLcdData5 = 46;
constexpr uint8_t kLcdData6 = 47;
constexpr uint8_t kLcdData7 = 48;

constexpr uint8_t kLeftButton = 0;
constexpr uint8_t kRightButton = 14;

constexpr int16_t kPanelWidth = 170;
constexpr int16_t kPanelHeight = 320;
constexpr int16_t kColumnOffset = 35;
constexpr uint8_t kLandscapeRotation = 1;

}  // namespace agentdeck::board

