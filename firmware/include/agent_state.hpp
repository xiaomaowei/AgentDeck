#pragma once

#include <Arduino.h>

namespace agentdeck {

enum class Status { kIdle, kWorking, kWaiting, kCompleted, kError };

struct AgentState {
  String agent = "AgentDeck";
  String project = "No active project";
  String conversation_name = "Waiting for conversation";
  Status status = Status::kIdle;
  String message = "Waiting for bridge";
  uint32_t elapsed_seconds = 0;
  uint32_t received_at_ms = 0;
  bool requires_action = false;
  String target_id;
  int8_t usage_remaining_percent = -1;
  String usage_reset_date;
  int16_t usage_reset_available = -1;
  String usage_provider;
  String usage_model_label;
  int8_t usage_weekly_remaining_percent = -1;
  String usage_weekly_refresh_text;
  int8_t usage_five_hour_remaining_percent = -1;
  String usage_five_hour_refresh_text;
};

}  // namespace agentdeck
