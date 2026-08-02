#include "device_config.hpp"

#include <Preferences.h>
#include <WiFiManager.h>

namespace agentdeck {
namespace {

constexpr char kPreferencesNamespace[] = "agentdeck";
constexpr char kDefaultPort[] = "8765";
constexpr size_t kHostBufferSize = 64;
constexpr size_t kPortBufferSize = 6;

}  // namespace

DeviceConfig::DeviceConfig() {
  const uint64_t chip_id = ESP.getEfuseMac();
  char suffix[9];
  snprintf(suffix, sizeof(suffix), "%08llX", chip_id & 0xFFFFFFFFULL);
  setup_ssid_ = "AgentDeck-" + String(suffix + 2);
  setup_password_ = "deck-" + String(suffix);

  Preferences preferences;
  preferences.begin(kPreferencesNamespace, true);
  bridge_host_ = preferences.getString("host", "");
  bridge_port_ = preferences.getUShort("port", 8765);
  preferences.end();
}

bool DeviceConfig::connect(bool force_portal) {
  char host[kHostBufferSize];
  char port[kPortBufferSize];
  strlcpy(host, bridge_host_.c_str(), sizeof(host));
  snprintf(port, sizeof(port), "%u", bridge_port_);

  WiFiManager manager;
  manager.setConfigPortalTimeout(300);
  manager.setConnectTimeout(20);
  WiFiManagerParameter host_parameter("bridge_host", "Bridge host or IP", host,
                                      sizeof(host));
  WiFiManagerParameter port_parameter("bridge_port", "Bridge port", port,
                                      sizeof(port));
  manager.addParameter(&host_parameter);
  manager.addParameter(&port_parameter);
  manager.setSaveParamsCallback([&]() {
    save(host_parameter.getValue(), port_parameter.getValue());
  });

  const bool needs_portal = force_portal || bridge_host_.isEmpty();
  const bool connected = needs_portal
                             ? manager.startConfigPortal(setup_ssid_.c_str(),
                                                         setup_password_.c_str())
                             : manager.autoConnect(setup_ssid_.c_str(),
                                                   setup_password_.c_str());
  if (connected) {
    save(host_parameter.getValue(), port_parameter.getValue());
  }
  return connected && !bridge_host_.isEmpty();
}

void DeviceConfig::save(const char* host, const char* port) {
  const long parsed_port = strtol(port, nullptr, 10);
  bridge_host_ = String(host);
  bridge_host_.trim();
  bridge_port_ = parsed_port > 0 && parsed_port <= 65535
                     ? static_cast<uint16_t>(parsed_port)
                     : 8765;
  Preferences preferences;
  preferences.begin(kPreferencesNamespace, false);
  preferences.putString("host", bridge_host_);
  preferences.putUShort("port", bridge_port_);
  preferences.end();
}

}  // namespace agentdeck

