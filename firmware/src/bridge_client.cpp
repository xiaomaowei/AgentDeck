#include "bridge_client.hpp"

#include <ArduinoJson.h>

#include <utility>

namespace agentdeck {
namespace {

constexpr size_t kMaxMessageSize = 4096;

}  // namespace

void BridgeClient::begin(StateCallback callback) {
  callback_ = std::move(callback);
  initialized_ = true;
}

void BridgeClient::tick(uint32_t) {
  if (!initialized_) return;

  const bool usb_connected = static_cast<bool>(Serial);
  if (usb_connected != connected_) {
    connected_ = usb_connected;
    input_buffer_.clear();
    if (connected_) sendPing();
    return;
  }
  if (!connected_) return;

  while (Serial.available()) {
    const char value = static_cast<char>(Serial.read());
    if (value == '\n') {
      if (!input_buffer_.isEmpty()) handleMessage(input_buffer_);
      input_buffer_.clear();
    } else if (value != '\r') {
      if (input_buffer_.length() < kMaxMessageSize) {
        input_buffer_ += value;
      } else {
        input_buffer_.clear();
      }
    }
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
  serializeJson(document, Serial);
  Serial.write('\n');
  return true;
}

void BridgeClient::sendPing() {
  StaticJsonDocument<192> document;
  document["version"] = "1.0";
  document["type"] = "ping";
  document["id"] = "esp32-" + String(millis());
  document["timestamp"] = nullptr;
  document.createNestedObject("payload");
  serializeJson(document, Serial);
  Serial.write('\n');
}

void BridgeClient::handleMessage(const String& message) {
  StaticJsonDocument<4096> document;
  if (deserializeJson(document, message) != DeserializationError::Ok ||
      document["version"] != "1.0") {
    return;
  }
  if (document["type"] == "ping") {
    document["type"] = "pong";
    document["id"] = "esp32-" + String(millis());
    document["timestamp"] = nullptr;
    document["payload"].to<JsonObject>();
    serializeJson(document, Serial);
    Serial.write('\n');
    return;
  }
  if (document["type"] != "state") return;

  JsonObject payload = document["payload"];
  AgentState state;
  state.agent = payload["agent"] | "unknown";
  state.project = payload["project"] | "Unknown project";
  state.conversation_name = payload["conversation_name"] | "Waiting for conversation";
  state.status = parseStatus(payload["status"] | "idle");
  state.message = payload["message"] | "";
  state.elapsed_seconds = payload["elapsed"] | 0;
  state.received_at_ms = millis();
  state.requires_action = payload["requires_action"] | false;
  state.target_id = payload["target_id"] | "";
  state.usage_remaining_percent = payload["usage_remaining_percent"] | -1;
  state.usage_reset_date = payload["usage_reset_date"] | "";
  state.usage_reset_available = payload["usage_reset_available"] | -1;
  state.usage_provider = payload["usage_provider"] | "";
  state.usage_model_label = payload["usage_model_label"] | "";
  state.usage_weekly_remaining_percent = payload["usage_weekly_remaining_percent"] | -1;
  state.usage_weekly_refresh_text = payload["usage_weekly_refresh_text"] | "";
  state.usage_five_hour_remaining_percent = payload["usage_five_hour_remaining_percent"] | -1;
  state.usage_five_hour_refresh_text = payload["usage_five_hour_refresh_text"] | "";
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
