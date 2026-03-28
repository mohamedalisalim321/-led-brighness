# 🤚 Gesture-Controlled LED Brightness

[![Python](https://img.shields.io/badge/Python-3.8+-3776AB?logo=python)](https://python.org)
[![ESP32](https://img.shields.io/badge/ESP32-Arduino%20Core%203.x-E7352C?logo=arduino)](https://docs.espressif.com/projects/arduino-esp32/)
[![MediaPipe](https://img.shields.io/badge/MediaPipe-Hand%20Tracking-FF6F00?logo=google)](https://mediapipe.dev)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

> Control LED brightness in real-time using hand gestures — pinch to dim, spread to brighten. Built for **low-spec hardware** with smooth fading, watchdog safety, and non-blocking serial communication.

<p align="center">
  <img src="demo.gif" alt="Demo: Hand gesture controlling LED brightness" width="600"/>
</p>

---

## ✨ Features

### 🖐️ Gesture Control
- **Pinch gesture** (thumb ↔ index finger) maps to LED brightness (0–255)
- Real-time hand tracking via **MediaPipe Hands** (lightweight model)
- Smooth exponential fading with configurable lerp speed

### ⚡ Low-Spec Optimizations
| Optimization | Benefit |
|-------------|---------|
| Frame skipping (`FRAME_SKIP`) | ~60% CPU reduction |
| Motion pre-filter | Skips ML inference when no hand motion |
| Threading for camera capture | Non-blocking frame grab |
| Async serial queue | Never blocks main loop on I/O |
| Toggle visualization | Run headless for max performance |

### 🔧 ESP32 Firmware
- **Arduino Core 3.x compatible** (new `ledcAttach()` API)
- Non-blocking serial parser (no `parseInt()` blocking)
- Watchdog timeout: fades LED off if Python disconnects
- Heartbeat LED (GPIO2) for connection status
- Exponential smoothing for buttery fades

### 🔐 Robustness
- Input validation (0–255 range enforcement)
- Corrupt packet handling in serial parser
- Error feedback via serial + LED blink patterns
- Graceful degradation on frame drops

---

## 🧰 Requirements

### Hardware
| Component | Specification |
|-----------|--------------|
| ESP32 Dev Module | Any variant with GPIO18 available |
| LED + Resistor | 220Ω–1kΩ current-limiting resistor |
| USB Cable | Data-capable Micro-USB/USB-C |
| (Optional) IP Camera | Or use built-in webcam |

### Software
```bash
# Python dependencies (requirements.txt)
opencv-python>=4.8.0
mediapipe>=0.10.0
pyserial>=3.5
numpy>=1.24.0

# ESP32 Arduino Core
# Install via Arduino IDE Boards Manager: "esp32" by Espressif Systems (v3.3.7+)
