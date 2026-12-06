#include <Arduino_RouterBridge.h>
#include <zephyr/kernel.h>

K_MUTEX_DEFINE(monitor_mutex);

const uint32_t TIMEOUT_MS = 3000;
bool heartbeat_seen = false;
bool timed_out = false;
uint32_t last_heartbeat_ms = 0;
uint32_t heartbeat_count = 0;
uint32_t timeout_count = 0;

void update_timeout(uint32_t now) {
  if (heartbeat_seen && !timed_out &&
      uint32_t(now - last_heartbeat_ms) >= TIMEOUT_MS) {
    timed_out = true;
    timeout_count++;
  }
}

uint32_t roadtrust_heartbeat() {
  k_mutex_lock(&monitor_mutex, K_FOREVER);
  uint32_t now = millis();
  update_timeout(now);
  heartbeat_seen = true;
  timed_out = false;
  last_heartbeat_ms = now;
  uint32_t count = ++heartbeat_count;
  k_mutex_unlock(&monitor_mutex);
  return count;
}

String roadtrust_monitor_status() {
  k_mutex_lock(&monitor_mutex, K_FOREVER);
  uint32_t now = millis();
  update_timeout(now);

  const char* state = !heartbeat_seen ? "waiting" :
                      timed_out ? "timeout" : "healthy";

  String result = "{\"state\":\"";
  result += state;
  result += "\",\"uptime_ms\":";
  result += String(now);
  result += ",\"age_ms\":";
  if (heartbeat_seen) {
    result += String(uint32_t(now - last_heartbeat_ms));
  } else {
    result += "null";
  }
  result += ",\"heartbeats\":";
  result += String(heartbeat_count);
  result += ",\"timeouts\":";
  result += String(timeout_count);
  result += ",\"timeout_ms\":3000}";

  k_mutex_unlock(&monitor_mutex);
  return result;
}

void setup() {
  Bridge.begin();
  Bridge.provide("roadtrust_heartbeat", roadtrust_heartbeat);
  Bridge.provide("roadtrust_monitor_status",
                 roadtrust_monitor_status);
}

void loop() {
  k_mutex_lock(&monitor_mutex, K_FOREVER);
  update_timeout(millis());
  k_mutex_unlock(&monitor_mutex);
  delay(10);
}
