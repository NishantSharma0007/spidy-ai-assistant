"""Hand tracking controls for Spidy's animated 3D core."""

from __future__ import annotations

import math
from pathlib import Path
import threading
import time

import cv2
import mediapipe as mp


MODEL_FILE = Path(__file__).resolve().with_name("hand_landmarker.task")


class HologramGestureController:
    """Read hand motion and report zoom, aim, and dual-hand gestures."""

    def __init__(self, on_motion, camera_index: int = 0):
        self.on_motion = on_motion
        self.camera_index = camera_index
        self.stop_event = threading.Event()
        self.camera_active = threading.Event()
        self.camera = None

    @staticmethod
    def _distance(point_a, point_b):
        return math.hypot(point_a.x - point_b.x, point_a.y - point_b.y)

    def _open_camera(self):
        backends = [cv2.CAP_DSHOW, cv2.CAP_MSMF, cv2.CAP_ANY]
        for backend in backends:
            camera = cv2.VideoCapture(self.camera_index, backend)
            if camera.isOpened():
                camera.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
                camera.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
                return camera
            camera.release()
        return None

    def run(self):
        if not MODEL_FILE.is_file():
            raise FileNotFoundError(
                f"MediaPipe hand model nahi mila: {MODEL_FILE.name}"
            )

        vision = mp.tasks.vision
        options = vision.HandLandmarkerOptions(
            base_options=mp.tasks.BaseOptions(model_asset_path=str(MODEL_FILE)),
            running_mode=vision.RunningMode.VIDEO,
            num_hands=2,
            min_hand_detection_confidence=0.55,
            min_hand_presence_confidence=0.55,
            min_tracking_confidence=0.55,
        )

        camera = self._open_camera()
        if camera is None:
            raise RuntimeError("Camera open nahi hua. Camera permission aur dusre camera apps check karo.")

        self.camera = camera
        self.camera_active.set()
        previous_palm = None
        smoothed_palm = None
        previous_pinch_distance = None
        timestamp_ms = 0

        try:
            with vision.HandLandmarker.create_from_options(options) as landmarker:
                while not self.stop_event.is_set():
                    ok, frame = camera.read()
                    if not ok or frame is None:
                        time.sleep(0.03)
                        continue

                    frame = cv2.flip(frame, 1)
                    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                    image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
                    timestamp_ms = max(timestamp_ms + 1, int(time.monotonic() * 1000))
                    result = landmarker.detect_for_video(image, timestamp_ms)
                    hands = result.hand_landmarks or []

                    dx = dy = 0.0
                    zoom_factor = 1.0
                    status = "SHOW HANDS"
                    pinches = []
                    handedness = getattr(result, "handedness", []) or []
                    tracked = []
                    for index, landmarks in enumerate(hands):
                        side = "unknown"
                        try:
                            side = handedness[index][0].category_name.lower()
                            # Frames are mirrored above for a selfie-style view;
                            # MediaPipe swaps its handedness label on mirrored input.
                            if side == "left":
                                side = "right"
                            elif side == "right":
                                side = "left"
                        except (IndexError, AttributeError, TypeError):
                            pass
                        hand_size = max(self._distance(landmarks[0], landmarks[9]), 1e-4)
                        is_pinching = self._distance(landmarks[4], landmarks[8]) / hand_size < 0.55
                        index_extended = (
                            self._distance(landmarks[5], landmarks[8])
                            > self._distance(landmarks[5], landmarks[6]) * 1.18
                        )
                        tracked.append({
                            "side": side,
                            "landmarks": landmarks,
                            "pinching": is_pinching,
                            "index_extended": index_extended,
                            "tip": (landmarks[8].x, landmarks[8].y),
                            "palm": (landmarks[9].x, landmarks[9].y),
                        })

                    left_hand = next((hand for hand in tracked if hand["side"] == "left"), None)
                    pointer_hand = left_hand or (tracked[0] if tracked else None)
                    pointer = pointer_hand["tip"] if pointer_hand else None
                    left_aim = (
                        left_hand["tip"]
                        if left_hand and left_hand["index_extended"]
                        else None
                    )
                    both_hands = tuple(hand["tip"] for hand in tracked) if len(tracked) == 2 else None
                    hand_pinching = False

                    for hand in tracked:
                        pinch_midpoint = (
                            (hand["landmarks"][4].x + hand["landmarks"][8].x) / 2.0,
                            (hand["landmarks"][4].y + hand["landmarks"][8].y) / 2.0,
                        )
                        pinches.append((hand["pinching"], pinch_midpoint))

                    if len(pinches) == 2 and all(item[0] for item in pinches):
                        distance = math.hypot(
                            pinches[0][1][0] - pinches[1][1][0],
                            pinches[0][1][1] - pinches[1][1][1],
                        )
                        if previous_pinch_distance and distance > 1e-4:
                            zoom_factor = max(
                                0.75,
                                min(1.33, (distance / previous_pinch_distance) ** 1.7),
                            )
                        previous_pinch_distance = distance
                        previous_palm = smoothed_palm = None
                        status = "DUAL-HAND ENERGY · PINCH TO ZOOM"
                    else:
                        previous_pinch_distance = None
                        if len(hands) == 1:
                            hand_pinching = pinches[0][0]
                            hand = tracked[0]
                            if hand["side"] == "left":
                                previous_palm = smoothed_palm = None
                                status = "LEFT-HAND AIM & FIRE" if left_aim else "LEFT HAND · EXTEND INDEX TO FIRE"
                            elif hand_pinching:
                                previous_palm = smoothed_palm = None
                                status = "PINCH TO GRAB A FIGHTER"
                            else:
                                palm = hand["palm"]
                                smoothed_palm = palm if smoothed_palm is None else (
                                    smoothed_palm[0] * 0.55 + palm[0] * 0.45,
                                    smoothed_palm[1] * 0.55 + palm[1] * 0.45,
                                )
                                if previous_palm is not None:
                                    dx = smoothed_palm[0] - previous_palm[0]
                                    dy = smoothed_palm[1] - previous_palm[1]
                                    if abs(dx) < 0.0015 and abs(dy) < 0.0015:
                                        dx = dy = 0.0
                                previous_palm = smoothed_palm
                                status = "RIGHT HAND · PAN VIEW"
                        else:
                            previous_palm = smoothed_palm = None
                            if hands:
                                status = "BOTH HANDS · COMBINE ENERGY"

                    self.on_motion(
                        dx, dy, zoom_factor, status, pointer, hand_pinching,
                        left_aim, both_hands,
                    )
        finally:
            self.camera_active.clear()
            self.camera = None
            camera.release()

    def stop(self):
        self.stop_event.set()
