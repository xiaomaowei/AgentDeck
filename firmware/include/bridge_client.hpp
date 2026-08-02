#pragma once

#include <ArduinoWebsockets.h>

#include <functional>

#include "agent_state.hpp"

namespace agentdeck {

class BridgeClient {
 public:
  using StateCallback = std::function<void(const AgentState&)>;

  void begin(const String& host, uint16_t port, StateCallback callback);
  void tick(uint32_t now_ms);
  bool sendAction(const char* action, const String& target_id = "");
  bool connected() const { return connected_; }

 private:
  void connect(uint32_t now_ms);
  void handleMessage(const websockets::WebsocketsMessage& message);
  static Status parseStatus(const char* value);

  websockets::WebsocketsClient socket_;
  String host_;
  uint16_t port_ = 8765;
  StateCallback callback_;
  bool connected_ = false;
  uint32_t next_reconnect_ms_ = 0;
  uint32_t reconnect_delay_ms_ = 1000;
  bool initialized_ = false;
};

}  // namespace agentdeck
