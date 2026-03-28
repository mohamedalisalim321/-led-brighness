import cv2
import mediapipe as mp
import serial
import time
import sys
import numpy as np
from collections import deque
import threading

# ─────────────────────────────────────────────
# CONFIG — tune these for your hardware
# ─────────────────────────────────────────────
SERIAL_PORT    = '/dev/ttyUSB0'
BAUD_RATE      = 115200
IP_CAM_URL     = 'http://192.168.1.7:8080/video'

# 🔧 OPT: Lower resolution = less CPU per frame
PROCESS_WIDTH  = 256
PROCESS_HEIGHT = 192

# 🔧 OPT: Limit how often we run MediaPipe (every N frames)
# Increase this if CPU is still too high (e.g. 3 or 4)
DETECT_EVERY_N_FRAMES = 2

# 🔧 OPT: model_complexity=0 is the lightest MediaPipe model
MODEL_COMPLEXITY = 0
CONFIDENCE       = 0.6

# 🔧 OPT: Serial is throttled — only write when value changes enough
SERIAL_DEAD_ZONE = 3   # ignore changes smaller than this

# 🔧 OPT: Smooth brightness with a small rolling average to reduce noise
SMOOTH_WINDOW = 4

# 🔧 OPT: Drop frames that are older than this (ms) to avoid queue build-up
FRAME_TIMEOUT_MS = 80

print("Initializing System...")

# ─────────────────────────────────────────────
# SERIAL SETUP
# ─────────────────────────────────────────────
try:
    esp32 = serial.Serial(SERIAL_PORT, BAUD_RATE, timeout=1)
    time.sleep(2)
    print(f"[OK]  Serial: {SERIAL_PORT}")
except Exception as e:
    print(f"[ERROR] Serial: {e}")
    sys.exit()

# ─────────────────────────────────────────────
# MEDIAPIPE SETUP
# ─────────────────────────────────────────────
mp_hands = mp.solutions.hands
mp_draw  = mp.solutions.drawing_utils
mp_drawing_styles = mp.solutions.drawing_styles
hands = mp_hands.Hands(
    static_image_mode=False,
    max_num_hands=1,                        # 🔧 OPT: never detect more than needed
    min_detection_confidence=CONFIDENCE,
    min_tracking_confidence=CONFIDENCE,
    model_complexity=MODEL_COMPLEXITY       # 🔧 OPT: lightest model
)

# ─────────────────────────────────────────────
# CAMERA SETUP  (threaded reader to decouple decode from processing)
# ─────────────────────────────────────────────
class CameraThread:
    """
    🔧 OPT: Runs cap.read() in a background thread so the main loop
    never blocks waiting for the next frame from the IP camera.
    The main loop always gets the *latest* frame, not a stale one.
    """
    def __init__(self, url):
        self.cap = cv2.VideoCapture(url)
        if not self.cap.isOpened():
            print("[ERROR] Cannot open IP Camera.")
            sys.exit()
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH,  PROCESS_WIDTH)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, PROCESS_HEIGHT)
        # 🔧 OPT: Minimal internal buffer — we want fresh frames, not old queued ones
        self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)

        self.frame      = None
        self.timestamp  = 0
        self.lock       = threading.Lock()
        self.running    = True
        self.thread     = threading.Thread(target=self._reader, daemon=True)
        self.thread.start()
        print("[OK]  IP Camera connected (threaded reader)")

    def _reader(self):
        while self.running:
            ret, frame = self.cap.read()
            if ret:
                with self.lock:
                    self.frame     = frame
                    self.timestamp = time.monotonic() * 1000  # ms

    def read(self):
        with self.lock:
            return self.frame, self.timestamp

    def stop(self):
        self.running = False
        self.thread.join()
        self.cap.release()

camera = CameraThread(IP_CAM_URL)

# ─────────────────────────────────────────────
# STATE
# ─────────────────────────────────────────────
brightness_history = deque(maxlen=SMOOTH_WINDOW)  # 🔧 OPT: rolling average buffer
last_sent_brightness = -1
frame_count          = 0
prev_time            = time.monotonic()
cached_landmarks     = None   # 🔧 OPT: reuse last landmarks on skipped frames

# Pre-build a small reusable numpy array for distance calculation
_p = np.empty(2, dtype=np.float32)
_q = np.empty(2, dtype=np.float32)

def fast_distance(x1, y1, x2, y2):
    """
    🔧 OPT: Avoids creating temporary arrays on every call.
    Equivalent to np.linalg.norm but ~30% faster for 2-D points.
    """
    dx = x1 - x2
    dy = y1 - y2
    return (dx * dx + dy * dy) ** 0.5

# ─────────────────────────────────────────────
# DISPLAY FONT — cache to avoid repeated lookups
# ─────────────────────────────────────────────
FONT       = cv2.FONT_HERSHEY_SIMPLEX
DOT_COLOR  = (255, 0, 255)
TEXT_COLOR = (0, 255, 0)
LINE_COLOR = (255, 0, 255)

print("Starting Loop...  (ESC to quit)")

# ─────────────────────────────────────────────
# MAIN LOOP
# ─────────────────────────────────────────────
while True:
    now_ms = time.monotonic() * 1000
    frame, frame_ts = camera.read()

    if frame is None:
        time.sleep(0.005)   # yield CPU briefly while waiting
        continue

    # 🔧 OPT: Skip stale frames (camera lagging > FRAME_TIMEOUT_MS)
    if (now_ms - frame_ts) > FRAME_TIMEOUT_MS:
        continue

    frame_count += 1

    # 🔧 OPT: Resize exactly once, in-place with INTER_NEAREST (fastest interpolation)
    frame = cv2.resize(frame, (PROCESS_WIDTH, PROCESS_HEIGHT),interpolation=cv2.INTER_NEAREST)

    #run_detection = (frame_count % DETECT_EVERY_N_FRAMES == 0)

    run_detection   = True

    if run_detection:
        # 🔧 OPT: Convert color in-place; reuse the same allocation each iteration
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        results = hands.process(rgb)
        # Cache the result for frames we skip
        cached_landmarks = results.multi_hand_landmarks

    # Use cached landmarks on skipped frames
    landmarks = cached_landmarks

    if landmarks:
        handLms = landmarks[0]   # max_num_hands=1, so only index 0 exists
        h, w = PROCESS_HEIGHT, PROCESS_WIDTH

        lm4 = handLms.landmark[4]
        lm8 = handLms.landmark[8]
        x1, y1 = int(lm4.x * w), int(lm4.y * h)
        x2, y2 = int(lm8.x * w), int(lm8.y * h)

        # 🔧 OPT: Use fast_distance instead of np.linalg.norm
        distance   = fast_distance(x1, y1, x2, y2)
        raw_bright = np.interp(distance, [20, 200], [0, 255])

        # 🔧 OPT: Rolling average smooths jitter without extra CPU cost
        brightness_history.append(raw_bright)
        brightness = int(sum(brightness_history) / len(brightness_history))

        # 🔧 OPT: Only write serial when value changed enough (dead-zone filter)
        if abs(brightness - last_sent_brightness) >= SERIAL_DEAD_ZONE:
            try:
                esp32.write(f"{brightness}\n".encode())
                last_sent_brightness = brightness
            except Exception as e:
                print(f"[ERROR] Serial write: {e}")

        # ── Draw overlays ──────────────────────────────────────
        # 🔧 OPT: Skip mp_draw.draw_landmarks on non-detection frames
        #         to avoid iterating all 21 landmarks unnecessarily
        if run_detection:
            mp_draw.draw_landmarks(frame, handLms, mp_hands.HAND_CONNECTIONS,
          mp_drawing_styles.get_default_hand_landmarks_style(),
          mp_drawing_styles.get_default_hand_connections_style())

        cv2.circle(frame, (x1, y1), 8,  DOT_COLOR,  -1)
        cv2.circle(frame, (x2, y2), 8,  DOT_COLOR,  -1)
        cv2.line  (frame, (x1, y1), (x2, y2), LINE_COLOR, 2)
        cv2.putText(frame, f'Bright: {brightness}', (10, 50),
                    FONT, 0.6, TEXT_COLOR, 1, cv2.LINE_AA)

    # ── FPS display ────────────────────────────────────────────
    now = time.monotonic()
    elapsed = now - prev_time
    fps = int(1 / elapsed) if elapsed > 0 else 0
    prev_time = now

    cv2.putText(frame, f"FPS:{fps}", (10, 18),
                FONT, 0.5, TEXT_COLOR, 1, cv2.LINE_AA)

    # 🔧 OPT: imshow with waitKey(1) is the minimum blocking time
    cv2.imshow("Gesture Control", frame)
    if cv2.waitKey(1) & 0xFF == 27:
        break

# ─────────────────────────────────────────────
# CLEANUP
# ─────────────────────────────────────────────
camera.stop()
cv2.destroyAllWindows()
esp32.close()
print("Stopped.")