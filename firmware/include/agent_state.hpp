#pragma once

#include <Arduino.h>

namespace agentdeck {

enum class Status { kIdle, kWorking, kWaiting, kCompleted, kError };

struct AgentState {
  String agent = "AgentDeck";
  String project = "No active project";
  Status status = Status::kIdle;
  String message = "Waiting for bridge";
  uint32_t elapsed_seconds = 0;
  uint32_t received_at_ms = 0;
  bool requires_action = false;
  String target_id;
};

}  // namespace agentdeck

