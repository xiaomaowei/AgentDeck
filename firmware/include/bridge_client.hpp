#pragma once

#include <functional>

#include "agent_state.hpp"

namespace agentdeck {

class BridgeClient {
 public:
  using StateCallback = std::function<void(const AgentState&)>;

  void begin(StateCallback callback);
  void tick(uint32_t now_ms);
  bool sendAction(const char* action, const String& target_id = "");
  bool connected() const { return connected_; }

 private:
  void sendPing();
  void handleMessage(const String& message);
  static Status parseStatus(const char* value);

  StateCallback callback_;
  String input_buffer_;
  bool connected_ = false;
  bool initialized_ = false;
};

}  // namespace agentdeck
