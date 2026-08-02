#include "bridge_client.hpp"

#include <ArduinoJson.h>

#include <utility>

namespace agentdeck {
namespace {

constexpr uint32_t kMaxReconnectDelayMs = 30000;

}  // namespace

void BridgeClient::begin(const String& host, uint16_t port, StateCallback callback) {
  host_ = host;
  port_ = port;
  callback_ = std::move(callback);
  initialized_ = true;
  socket_.onMessage([this](const websockets::WebsocketsMessage& message) {
    handleMessage(message);
  });
  socket_.onEvent([this](websockets::WebsocketsEvent event, String) {
    if (event == websockets::WebsocketsEvent::ConnectionOpened) {
      connected_ = true;
      reconnect_delay_ms_ = 1000;
    } else if (event == websockets::WebsocketsEvent::ConnectionClosed) {
      connected_ = false;
    }
  });
  connect(millis());
}

void BridgeClient::tick(uint32_t now_ms) {
  if (!initialized_) return;
  if (connected_) {
    socket_.poll();
  } else if (static_cast<int32_t>(now_ms - next_reconnect_ms_) >= 0) {
    connect(now_ms);
  }
}

bool BridgeClient::sendAction(const char* action, const String& target_id) {
  if (!connected_) return false;
  StaticJsonDocument<384> document;
  document["version"] = "1.0";
  document["type"] = "action";
  document["id"] = "esp32-" + String(millis());
  document["timestamp"] = nullptr;
  JsonObject payload = document.createNestedObject("payload");
  payload["action"] = action;
  payload["target_id"] = target_id.isEmpty() ? nullptr : target_id.c_str();
  String output;
  serializeJson(document, output);
  return socket_.send(output);
}

void BridgeClient::connect(uint32_t now_ms) {
  connected_ = socket_.connect(host_, port_, "/ws/device");
  if (!connected_) {
    next_reconnect_ms_ = now_ms + reconnect_delay_ms_;
    reconnect_delay_ms_ = min(reconnect_delay_ms_ * 2, kMaxReconnectDelayMs);
  }
}

void BridgeClient::handleMessage(const websockets::WebsocketsMessage& message) {
  StaticJsonDocument<1024> document;
  if (deserializeJson(document, message.data()) != DeserializationError::Ok ||
      document["version"] != "1.0" || document["type"] != "state") {
    return;
  }
  JsonObject payload = document["payload"];
  AgentState state;
  state.agent = payload["agent"] | "unknown";
  state.project = payload["project"] | "Unknown project";
  state.status = parseStatus(payload["status"] | "idle");
  state.message = payload["message"] | "";
  state.elapsed_seconds = payload["elapsed"] | 0;
  state.received_at_ms = millis();
  state.requires_action = payload["requires_action"] | false;
  state.target_id = payload["target_id"] | "";
  if (callback_) callback_(state);
}

Status BridgeClient::parseStatus(const char* value) {
  const String status(value);
  if (status == "working") return Status::kWorking;
  if (status == "waiting") return Status::kWaiting;
  if (status == "completed") return Status::kCompleted;
  if (status == "error") return Status::kError;
  return Status::kIdle;
}

}  // namespace agentdeck
