// ─────────────────────────────────────────────
// CONFIG
// ─────────────────────────────────────────────
#define LED_PIN        18
// ❌ PWM_CHANNEL removed - Core 3.x uses pin-based API
#define PWM_FREQ       5000   // Hz
#define PWM_RESOLUTION 8      // bits → 0–255

// 🔧 Smoothing: lerp speed (1=instant, lower=smoother)
#define LERP_ALPHA     0.12f

// 🔧 Watchdog timeout
#define TIMEOUT_MS     3000

#define BAUD_RATE      115200

// ─────────────────────────────────────────────
// STATE
// ─────────────────────────────────────────────
float    currentBrightness = 0.0f;
int      targetBrightness  = 0;
uint32_t lastReceiveTime   = 0;
bool     timedOut          = false;

#define HEARTBEAT_PIN  2
uint32_t lastBeatTime  = 0;
bool     beatState     = false;

String serialBuf = "";

// ─────────────────────────────────────────────
void setup() {
  Serial.begin(BAUD_RATE);
  serialBuf.reserve(8);

  // ✅ NEW API for Core 3.x: ledcAttach replaces setup+attachPin
  // Returns 0 on failure, channel number on success (we ignore return, just check)
  int ledcResult = ledcAttach(LED_PIN, PWM_FREQ, PWM_RESOLUTION);
  
  if (ledcResult == 0) {
    Serial.println("[ERROR] LEDC attach failed! Check pin/PWM config");
    // Blink error pattern: 5 rapid blinks
    for(int i=0; i<5; i++) {
      digitalWrite(HEARTBEAT_PIN, HIGH);
      delay(100);
      digitalWrite(HEARTBEAT_PIN, LOW);
      delay(100);
    }
    while(true) delay(1000); // Halt on critical error
  }

  ledcWrite(LED_PIN, 0);  // ✅ NEW: write to PIN, not channel

  // Heartbeat LED
  pinMode(HEARTBEAT_PIN, OUTPUT);

  // Boot confirmation blinks
  for (int i = 0; i < 3; i++) {
    ledcWrite(LED_PIN, 200);  // ✅ PIN-based
    delay(80);
    ledcWrite(LED_PIN, 0);
    delay(80);
  }

  Serial.println("ESP32 READY [Core 3.x]");
  lastReceiveTime = millis();
}

// ─────────────────────────────────────────────
void readSerial() {
  while (Serial.available()) {
    char c = (char)Serial.read();

    if (c == '\n' || c == '\r') {
      if (serialBuf.length() > 0) {
        int val = serialBuf.toInt();
        serialBuf = "";

        if (val >= 0 && val <= 255) {
          targetBrightness = val;
          lastReceiveTime  = millis();
          timedOut         = false;
        }
      }
    } else if (isDigit(c) || c == '-') {  // ✅ Allow negative sign for robustness
      if (serialBuf.length() < 4) {
        serialBuf += c;
      }
    } else {
      serialBuf = "";  // Corrupt packet → reset
    }
  }
}

// ─────────────────────────────────────────────
float lerpf(float current, float target, float alpha) {
  return current + alpha * (target - current);
}

// ─────────────────────────────────────────────
void loop() {
  uint32_t now = millis();

  // ── 1. Read serial (non-blocking) ───────────
  readSerial();

  // ── 2. Watchdog ─────────────────────────────
  if (!timedOut && (now - lastReceiveTime) > TIMEOUT_MS) {
    timedOut         = true;
    targetBrightness = 0;
    Serial.println("TIMEOUT: fading off");
  }

  // ── 3. Smooth lerp ──────────────────────────
  currentBrightness = lerpf(currentBrightness, (float)targetBrightness, LERP_ALPHA);

  // Snap to zero when close enough
  if (currentBrightness < 0.8f) currentBrightness = 0.0f;

  // ✅ NEW: ledcWrite uses PIN, not channel
  ledcWrite(LED_PIN, (uint32_t)currentBrightness);


  // ── 5. Yield ────────────────────────────────
  delay(10);
}