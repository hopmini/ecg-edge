/*
 * ESP32 + AD8232 Wearable ECG Node Firmware (360Hz -> Wi-Fi/MQTT -> Edge Gateway)
 * Kết nối chân:
 *   AD8232 OUTPUT -> GPIO 34 (ADC1_CH6)
 *   AD8232 LO+    -> GPIO 32 (Phát hiện tuột điện cực dương)
 *   AD8232 LO-    -> GPIO 33 (Phát hiện tuột điện cực âm)
 */

#include <WiFi.h>
#include <PubSubClient.h>

const char* WIFI_SSID = "YOUR_WIFI_SSID";
const char* WIFI_PASS = "YOUR_WIFI_PASSWORD";
const char* MQTT_HOST = "192.168.1.100";  // IP của nút điện toán biên (Edge Gateway)
const int   MQTT_PORT = 1883;
const char* DEVICE_CODE = "WEAR-ECG-ESP32";

const int PIN_ECG = 34;
const int PIN_LO_PLUS = 32;
const int PIN_LO_MINUS = 33;
const int SAMPLE_RATE_HZ = 360;
const int BATCH_SIZE = 180;  // Gửi mỗi 0.5 giây (180 mẫu)

WiFiClient wifiClient;
PubSubClient mqttClient(wifiClient);

float sampleBuf[BATCH_SIZE];
int sampleIdx = 0;
unsigned long lastSampleMicros = 0;
unsigned long seqNum = 0;

void connectWiFi() {
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
  }
}

void connectMQTT() {
  while (!mqttClient.connected()) {
    mqttClient.connect(DEVICE_CODE);
    if (!mqttClient.connected()) delay(1000);
  }
}

void publishBatch() {
  seqNum++;
  String topic = String("ecg/raw/") + DEVICE_CODE;
  String payload = "{\"device_code\":\"" + String(DEVICE_CODE) +
                   "\",\"seq\":" + String(seqNum) +
                   ",\"sample_rate_hz\":" + String(SAMPLE_RATE_HZ) +
                   ",\"sent_timestamp_ms\":" + String((unsigned long)millis()) +
                   ",\"battery_level\":95.0,\"samples\":[";
  for (int i = 0; i < BATCH_SIZE; i++) {
    if (i > 0) payload += ",";
    payload += String(sampleBuf[i], 4);
  }
  payload += "]}";
  mqttClient.publish(topic.c_str(), payload.c_str());
}

void setup() {
  Serial.begin(115200);
  pinMode(PIN_LO_PLUS, INPUT);
  pinMode(PIN_LO_MINUS, INPUT);
  analogReadResolution(12);
  connectWiFi();
  mqttClient.setServer(MQTT_HOST, MQTT_PORT);
  mqttClient.setBufferSize(4096);
  connectMQTT();
}

void loop() {
  if (!mqttClient.connected()) connectMQTT();
  mqttClient.loop();

  unsigned long now = micros();
  if (now - lastSampleMicros >= (1000000UL / SAMPLE_RATE_HZ)) {
    lastSampleMicros = now;
    bool leadOff = (digitalRead(PIN_LO_PLUS) == HIGH) || (digitalRead(PIN_LO_MINUS) == HIGH);
    if (leadOff) {
      sampleBuf[sampleIdx++] = 0.0f;  // Tín hiệu phẳng -> Edge SQI nhận diện tuột điện cực
    } else {
      int adc = analogRead(PIN_ECG);
      sampleBuf[sampleIdx++] = ((float)adc - 2048.0f) / 1024.0f;  // Chuẩn hóa mV
    }
    if (sampleIdx >= BATCH_SIZE) {
      publishBatch();
      sampleIdx = 0;
    }
  }
}
