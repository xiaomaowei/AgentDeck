#pragma once

#include <Arduino.h>

namespace agentdeck {

class DeviceConfig {
 public:
  DeviceConfig();
  bool connect(bool force_portal = false);
  const String& bridgeHost() const { return bridge_host_; }
  uint16_t bridgePort() const { return bridge_port_; }
  const String& setupSsid() const { return setup_ssid_; }
  const String& setupPassword() const { return setup_password_; }

 private:
  void save(const char* host, const char* port);

  String bridge_host_;
  uint16_t bridge_port_ = 8765;
  String setup_ssid_;
  String setup_password_;
};

}  // namespace agentdeck

