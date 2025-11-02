# main.py — FIXED FOR GARUDA + CONDA + GTK
import os
import cv2
import mediapipe as mp
import pyautogui
import time
import numpy as np


def print_qt_diagnostics():
    """Print a concise summary of Qt-related env vars and available platform plugins.

    This is safe to run on systems without full Qt installed — it only inspects
    environment variables and filesystem paths (no Qt imports), so it won't
    trigger Qt initialization or crashes.
    """
    try:
        print("\n=== Qt diagnostics ===")
        env_vars = ["QT_QPA_PLATFORM", "QT_QPA_PLATFORM_PLUGIN_PATH", "DISPLAY", "XAUTHORITY"]
        for v in env_vars:
            print(f"{v} = {os.environ.get(v)!r}")

        # Check OpenCV's bundled qt plugin directory (common with conda-opencv builds)
        try:
            cv2_dir = os.path.dirname(cv2.__file__)
            candidate = os.path.join(cv2_dir, "qt", "plugins")
        except Exception:
            candidate = None

        if candidate and os.path.isdir(candidate):
            print(f"Found OpenCV Qt plugins dir: {candidate}")
            # list a small summary (platforms subdir often holds the platform plugins)
            platforms_dir = os.path.join(candidate, "platforms")
            if os.path.isdir(platforms_dir):
                print(" OpenCV platforms:", sorted(os.listdir(platforms_dir)))
            else:
                # list files under candidate to show what's present
                print(" OpenCV plugins:", sorted(os.listdir(candidate)))
        else:
            print("No OpenCV Qt plugins dir at:", candidate)

        # Common system plugin locations to check
        common = [
            "/usr/lib/qt/plugins/platforms",
            "/usr/lib/qt6/plugins/platforms",
            "/usr/lib/qt5/plugins/platforms",
            "/usr/lib64/qt/plugins/platforms",
            "/usr/lib64/qt6/plugins/platforms",
        ]
        found_any = False
        for p in common:
            if os.path.isdir(p):
                found_any = True
                try:
                    print(f"System Qt platforms in {p}:", sorted(os.listdir(p)))
                except Exception as e:
                    print(f"  (failed to list {p}: {e})")

        if not found_any:
            print("No system Qt platform plugin directories found in common locations.")

        # Consolidated summary of discovered platform plugin basenames
        discovered = set()
        if candidate and os.path.isdir(candidate):
            for root, dirs, files in os.walk(candidate):
                for f in files:
                    discovered.add(f)
        for p in common:
            if os.path.isdir(p):
                for f in os.listdir(p):
                    discovered.add(f)

        if discovered:
            print("Available platform plugin files (basenames):", sorted(discovered))
        else:
            print("No platform plugin files found in checked paths.")

        print("=== End Qt diagnostics ===\n")
    except Exception as e:
        print("Qt diagnostics failed:", e)


# Run the diagnostics early so output appears before any Qt initialization
print_qt_diagnostics()
# Attempt to auto-configure Qt platform/plugin paths to a workable value.
def auto_configure_qt():
    try:
        # Prefer Wayland when it looks active, otherwise prefer X (xcb) when DISPLAY exists.
        wayland_active = bool(os.environ.get("WAYLAND_DISPLAY"))
        display = os.environ.get("DISPLAY")

        # Determine available plugins in OpenCV's bundled dir and common system dirs
        cv2_dir = os.path.dirname(cv2.__file__)
        cv2_plugins_root = os.path.join(cv2_dir, "qt", "plugins")

        discovered_cv2 = set()
        if os.path.isdir(cv2_plugins_root):
            platforms_dir = os.path.join(cv2_plugins_root, "platforms")
            if os.path.isdir(platforms_dir):
                discovered_cv2.update(os.listdir(platforms_dir))

        common_roots = [
            "/usr/lib/qt/plugins",
            "/usr/lib/qt6/plugins",
            "/usr/lib/qt5/plugins",
            "/usr/lib64/qt/plugins",
            "/usr/lib64/qt6/plugins",
        ]
        system_has = set()
        system_root_selected = None
        for root in common_roots:
            p = os.path.join(root, "platforms")
            if os.path.isdir(p):
                try:
                    entries = os.listdir(p)
                except Exception:
                    entries = []
                system_has.update(entries)
                if not system_root_selected:
                    system_root_selected = root

        preferred = None
        if wayland_active and ("libqwayland.so" in discovered_cv2 or "libqwayland.so" in system_has):
            preferred = "wayland"
        elif display and ("libqxcb.so" in discovered_cv2 or "libqxcb.so" in system_has):
            preferred = "xcb"

        if preferred:
            plugin_filename = "libqwayland.so" if preferred == "wayland" else "libqxcb.so"
            in_cv2 = plugin_filename in discovered_cv2
            system_has_plugin = plugin_filename in system_has

            # If cv2's bundle lacks the chosen plugin but the system has it, point to system plugins
            if not in_cv2 and system_has_plugin and system_root_selected:
                print(f"Auto-config: using system Qt plugins at {system_root_selected}")
                os.environ["QT_QPA_PLATFORM_PLUGIN_PATH"] = system_root_selected

            if not os.environ.get("QT_QPA_PLATFORM"):
                os.environ["QT_QPA_PLATFORM"] = preferred
                print(f"Auto-config: set QT_QPA_PLATFORM={preferred}")

            # If using xcb and XAUTHORITY isn't set, try to use ~/.Xauthority if present
            if preferred == "xcb" and display and not os.environ.get("XAUTHORITY"):
                xa = os.path.expanduser("~/.Xauthority")
                if os.path.exists(xa):
                    os.environ["XAUTHORITY"] = xa
                    print(f"Auto-config: set XAUTHORITY={xa}")
                else:
                    print("Auto-config: ~/.Xauthority not found; X auth errors may occur")

            print(f"Auto-config: preferred platform: {preferred}")
        else:
            print("Auto-config: could not determine preferred Qt platform; leaving environment unchanged")
    except Exception as e:
        print("Auto-config encountered error:", e)


# Run auto-configuration before GUI initialization
auto_configure_qt()

# Keep OpenCV log level quiet
os.environ["OPENCV_LOG_LEVEL"] = "FATAL"

# ——— MediaPipe ———
mp_hands = mp.solutions.hands
hands = mp_hands.Hands(
    max_num_hands=2,
    min_detection_confidence=0.7,
    min_tracking_confidence=0.7
)
mp_draw = mp.solutions.drawing_utils

# ——— Screen & Webcam ———
W, H = pyautogui.size()
cap = cv2.VideoCapture(0)
cap.set(3, 640)
cap.set(4, 480)

# Fallback for debugging if imshow fails
frame_count = 0
debug_dir = "debug_frames"
if not os.path.exists(debug_dir):
    os.makedirs(debug_dir)

prev_x = prev_y = None
last_click = 0
CLICK_COOLDOWN = 0.6
ROCK_THRESHOLD = 0.08

print("🚀 Gesture God v3 — GTK POWER, NO CRASHES, LET’S GO")

while cap.isOpened():
    ret, frame = cap.read()
    if not ret:
        print("📷 Webcam not found!")
        break

    frame = cv2.flip(frame, 1)
    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    results = hands.process(rgb)

    if results.multi_hand_landmarks:
        for i, hand in enumerate(results.multi_hand_landmarks):
            mp_draw.draw_landmarks(frame, hand, mp_hands.HAND_CONNECTIONS)
            label = results.multi_handedness[i].classification[0].label

            idx = hand.landmark[8]   # index tip
            mid = hand.landmark[5]   # middle mcp
            thumb = hand.landmark[4]
            pinky = hand.landmark[17]

            # LEFT = MOUSE
            if label == "Left":
                x = int(mid.x * W)
                y = int(mid.y * H)
                pyautogui.moveTo(x, y, duration=0.05)
                if idx.y > hand.landmark[6].y and (time.time() - last_click) > CLICK_COOLDOWN:
                    pyautogui.click()
                    last_click = time.time()
                    cv2.putText(frame, "CLICK", (50, 50), cv2.FONT_HERSHEY_PLAIN, 3, (0, 255, 0), 3)

            # RIGHT = KEYS + ROCK
            else:
                x = int(idx.x * W)
                y = int(idx.y * H)
                if prev_x:
                    dx, dy = x - prev_x, y - prev_y
                    if abs(dx) > 60 > abs(dy):
                        pyautogui.press("right" if dx > 0 else "left")
                    elif abs(dy) > 60:
                        pyautogui.press("down" if dy > 0 else "up")
                prev_x, prev_y = x, y

                # ROCK = SPACE
                dist = ((thumb.x - pinky.x)**2 + (thumb.y - pinky.y)**2)**0.5
                if dist < ROCK_THRESHOLD:
                    pyautogui.press("space")
                    cv2.putText(frame, "ROCK!", (50, 100), cv2.FONT_HERSHEY_PLAIN, 3, (0, 0, 255), 3)

            cv2.putText(frame, label, (10, 40 + i*40), cv2.FONT_HERSHEY_PLAIN, 2, (255, 0, 255), 2)

    cv2.putText(frame, "q=quit", (W-120, H-20), cv2.FONT_HERSHEY_PLAIN, 1.5, (200, 200, 200), 2)
    
    try:
        cv2.imshow("Gesture God", frame)
    except cv2.error as e:
        print(f"🚨 cv2.imshow failed: {e}")
        print(f"💾 Saving frame to debug_frames/frame_{frame_count:04d}.png")
        cv2.imwrite(f"{debug_dir}/frame_{frame_count:04d}.png", frame)
        frame_count += 1

    if cv2.waitKey(1) == ord('q'):
        break

cap.release()
cv2.destroyAllWindows()
print("👋 Deactivated. You're a legend.")