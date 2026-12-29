import cv2
import mediapipe as mp
import pyautogui
import time
import math
import os
import urllib.request


# ============================================================
# SPIDY - HAND GESTURE CONTROLLER
# MediaPipe 1.0.1
# ============================================================


MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/"
    "hand_landmarker/hand_landmarker/float16/1/"
    "hand_landmarker.task"
)

MODEL_FILE = "hand_landmarker.task"


class GestureController:

    def __init__(self):

        print("=" * 60)
        print("        SPIDY HAND GESTURE CONTROL")
        print("=" * 60)

        self.running = True

        # ----------------------------------------------------
        # Download hand model automatically
        # ----------------------------------------------------

        if not os.path.exists(MODEL_FILE):

            print("\n[INFO] Hand model not found.")
            print("[INFO] Downloading MediaPipe hand model...")

            try:
                urllib.request.urlretrieve(
                    MODEL_URL,
                    MODEL_FILE
                )

                print("[OK] Hand model downloaded.")

            except Exception as e:

                print("\n[ERROR] Could not download hand model.")
                print("Error:", e)
                print("\nDownload the model manually and put")
                print("hand_landmarker.task")
                print("inside the Globex folder.")

                return

        # ----------------------------------------------------
        # MediaPipe setup
        # ----------------------------------------------------

        try:

            BaseOptions = mp.tasks.BaseOptions

            HandLandmarker = mp.tasks.vision.HandLandmarker

            HandLandmarkerOptions = (
                mp.tasks.vision.HandLandmarkerOptions
            )

            VisionRunningMode = (
                mp.tasks.vision.RunningMode
            )

            base_options = BaseOptions(
                model_asset_path=MODEL_FILE
            )

            options = HandLandmarkerOptions(

                base_options=base_options,

                running_mode=VisionRunningMode.VIDEO,

                num_hands=1,

                min_hand_detection_confidence=0.6,

                min_hand_presence_confidence=0.6,

                min_tracking_confidence=0.6
            )

            self.landmarker = (
                HandLandmarker.create_from_options(options)
            )

            print("[OK] MediaPipe Hand Landmarker initialized.")

        except Exception as e:

            print("\n[ERROR] MediaPipe initialization failed.")
            print("Error:", e)

            self.running = False
            return

        # ----------------------------------------------------
        # Camera
        # ----------------------------------------------------

        self.camera = cv2.VideoCapture(0, cv2.CAP_DSHOW)

        if not self.camera.isOpened():

            print("\n[ERROR] Camera could not be opened.")

            self.running = False
            return

        # Camera resolution

        self.camera.set(
            cv2.CAP_PROP_FRAME_WIDTH,
            960
        )

        self.camera.set(
            cv2.CAP_PROP_FRAME_HEIGHT,
            540
        )

        # ----------------------------------------------------
        # Gesture control variables
        # ----------------------------------------------------

        self.last_gesture = ""

        self.last_action_time = 0

        self.action_delay = 1.0

        self.previous_x = None

        self.swipe_cooldown = 1.0

        self.last_swipe_time = 0

        self.timestamp = 0

        print("[OK] Camera started.")

        print("\nGESTURES:")
        print("--------------------------------")
        print("✋ Open Palm   -> ESC")
        print("👍 Thumbs Up   -> ENTER")
        print("✊ Fist        -> SPACE")
        print("👉 Swipe Right -> RIGHT ARROW")
        print("👈 Swipe Left  -> LEFT ARROW")
        print("--------------------------------")
        print("Press Q to quit.")
        print()

    # ========================================================
    # Distance between two points
    # ========================================================

    def distance(self, p1, p2):

        return math.sqrt(
            (p1.x - p2.x) ** 2 +
            (p1.y - p2.y) ** 2
        )

    # ========================================================
    # Detect fingers
    # ========================================================

    def get_finger_states(self, landmarks):

        # Finger tips
        thumb_tip = landmarks[4]
        index_tip = landmarks[8]
        middle_tip = landmarks[12]
        ring_tip = landmarks[16]
        pinky_tip = landmarks[20]

        # Finger PIP joints
        index_pip = landmarks[6]
        middle_pip = landmarks[10]
        ring_pip = landmarks[14]
        pinky_pip = landmarks[18]

        # ----------------------------------------------------
        # Thumb
        # ----------------------------------------------------

        thumb_open = (
            self.distance(
                thumb_tip,
                landmarks[5]
            )
            >
            self.distance(
                landmarks[3],
                landmarks[5]
            )
        )

        # ----------------------------------------------------
        # Other fingers
        # ----------------------------------------------------

        index_open = (
            index_tip.y < index_pip.y
        )

        middle_open = (
            middle_tip.y < middle_pip.y
        )

        ring_open = (
            ring_tip.y < ring_pip.y
        )

        pinky_open = (
            pinky_tip.y < pinky_pip.y
        )

        return [
            thumb_open,
            index_open,
            middle_open,
            ring_open,
            pinky_open
        ]

    # ========================================================
    # Detect gesture
    # ========================================================

    def detect_gesture(self, landmarks):

        fingers = self.get_finger_states(
            landmarks
        )

        thumb = fingers[0]
        index = fingers[1]
        middle = fingers[2]
        ring = fingers[3]
        pinky = fingers[4]

        # ----------------------------------------------------
        # OPEN PALM
        # ----------------------------------------------------

        if (
            thumb
            and index
            and middle
            and ring
            and pinky
        ):

            return "OPEN PALM"

        # ----------------------------------------------------
        # THUMBS UP
        # ----------------------------------------------------

        if (
            thumb
            and not index
            and not middle
            and not ring
            and not pinky
        ):

            return "THUMBS UP"

        # ----------------------------------------------------
        # FIST
        # ----------------------------------------------------

        if (
            not thumb
            and not index
            and not middle
            and not ring
            and not pinky
        ):

            return "FIST"

        return ""

    # ========================================================
    # Perform keyboard action
    # ========================================================

    def perform_action(self, gesture):

        current_time = time.time()

        # Prevent repeated actions

        if (
            current_time - self.last_action_time
            <
            self.action_delay
        ):

            return

        if gesture == "OPEN PALM":

            pyautogui.press("esc")

            print("✋ OPEN PALM -> ESC")

            self.last_action_time = current_time

        elif gesture == "THUMBS UP":

            pyautogui.press("enter")

            print("👍 THUMBS UP -> ENTER")

            self.last_action_time = current_time

        elif gesture == "FIST":

            pyautogui.press("space")

            print("✊ FIST -> SPACE")

            self.last_action_time = current_time

    # ========================================================
    # Swipe detection
    # ========================================================

    def detect_swipe(self, landmarks):

        current_time = time.time()

        # Cooldown

        if (
            current_time - self.last_swipe_time
            <
            self.swipe_cooldown
        ):

            return ""

        index_tip = landmarks[8]

        current_x = index_tip.x

        # First frame

        if self.previous_x is None:

            self.previous_x = current_x

            return ""

        movement = (
            current_x - self.previous_x
        )

        self.previous_x = current_x

        # Swipe threshold

        if movement > 0.12:

            self.last_swipe_time = current_time

            return "SWIPE RIGHT"

        if movement < -0.12:

            self.last_swipe_time = current_time

            return "SWIPE LEFT"

        return ""

    # ========================================================
    # Swipe action
    # ========================================================

    def perform_swipe(self, gesture):

        if gesture == "SWIPE RIGHT":

            pyautogui.press("right")

            print("👉 SWIPE RIGHT -> RIGHT ARROW")

        elif gesture == "SWIPE LEFT":

            pyautogui.press("left")

            print("👈 SWIPE LEFT -> LEFT ARROW")

    # ========================================================
    # Draw landmarks manually
    # ========================================================

    def draw_hand(self, frame, landmarks):

        h, w, _ = frame.shape

        # Connections between landmarks

        connections = [

            (0, 1),
            (1, 2),
            (2, 3),
            (3, 4),

            (0, 5),
            (5, 6),
            (6, 7),
            (7, 8),

            (5, 9),
            (9, 10),
            (10, 11),
            (11, 12),

            (9, 13),
            (13, 14),
            (14, 15),
            (15, 16),

            (13, 17),
            (17, 18),
            (18, 19),
            (19, 20),

            (0, 17)
        ]

        # Draw connections

        for start, end in connections:

            x1 = int(
                landmarks[start].x * w
            )

            y1 = int(
                landmarks[start].y * h
            )

            x2 = int(
                landmarks[end].x * w
            )

            y2 = int(
                landmarks[end].y * h
            )

            cv2.line(
                frame,
                (x1, y1),
                (x2, y2),
                (0, 255, 0),
                2
            )

        # Draw points

        for point in landmarks:

            x = int(
                point.x * w
            )

            y = int(
                point.y * h
            )

            cv2.circle(
                frame,
                (x, y),
                5,
                (0, 0, 255),
                -1
            )

    # ========================================================
    # Main loop
    # ========================================================

    def run(self):

        if not self.running:

            return

        try:

            while self.running:

                success, frame = (
                    self.camera.read()
                )

                if not success:

                    print(
                        "[ERROR] Could not read camera frame."
                    )

                    break

                # Mirror camera

                frame = cv2.flip(
                    frame,
                    1
                )

                # Convert BGR -> RGB

                rgb_frame = cv2.cvtColor(
                    frame,
                    cv2.COLOR_BGR2RGB
                )

                # MediaPipe image

                mp_image = mp.Image(
                    image_format=mp.ImageFormat.SRGB,
                    data=rgb_frame
                )

                # Timestamp must increase

                self.timestamp += 1

                # Detect hands

                result = (
                    self.landmarker.detect_for_video(
                        mp_image,
                        self.timestamp
                    )
                )

                gesture = ""

                # ------------------------------------------------
                # If hand detected
                # ------------------------------------------------

                if result.hand_landmarks:

                    landmarks = (
                        result.hand_landmarks[0]
                    )

                    # Draw hand

                    self.draw_hand(
                        frame,
                        landmarks
                    )

                    # Gesture

                    gesture = (
                        self.detect_gesture(
                            landmarks
                        )
                    )

                    # Swipe

                    swipe = (
                        self.detect_swipe(
                            landmarks
                        )
                    )

                    if swipe:

                        self.perform_swipe(
                            swipe
                        )

                        gesture = swipe

                    else:

                        self.perform_action(
                            gesture
                        )

                else:

                    self.previous_x = None

                # ------------------------------------------------
                # Display gesture
                # ------------------------------------------------

                if gesture:

                    cv2.putText(
                        frame,
                        gesture,
                        (30, 50),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        1.2,
                        (0, 255, 0),
                        3
                    )

                else:

                    cv2.putText(
                        frame,
                        "Show Hand Gesture",
                        (30, 50),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        1.0,
                        (255, 255, 255),
                        2
                    )

                # ------------------------------------------------
                # Instructions
                # ------------------------------------------------

                cv2.putText(
                    frame,
                    "Palm=ESC | Thumb=ENTER | Fist=SPACE",
                    (20, frame.shape[0] - 45),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.65,
                    (255, 255, 255),
                    2
                )

                cv2.putText(
                    frame,
                    "Swipe L/R = Arrow Keys | Q = Quit",
                    (20, frame.shape[0] - 15),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.65,
                    (255, 255, 255),
                    2
                )

                # Show camera

                cv2.imshow(
                    "Spidy - Hand Gesture Control",
                    frame
                )

                # Q to quit

                key = cv2.waitKey(1) & 0xFF

                if key == ord("q"):

                    break

        except KeyboardInterrupt:

            print("\n[INFO] Gesture controller stopped.")

        except Exception as e:

            print("\n[ERROR] Runtime error:")
            print(e)

        finally:

            self.close()

    # ========================================================
    # Close everything
    # ========================================================

    def close(self):

        print("\n[INFO] Closing gesture controller...")

        self.running = False

        try:

            if hasattr(self, "camera"):

                self.camera.release()

        except Exception:

            pass

        try:

            if hasattr(self, "landmarker"):

                self.landmarker.close()

        except Exception:

            pass

        cv2.destroyAllWindows()

        print("[OK] Gesture controller closed.")


# ============================================================
# START
# ============================================================

if __name__ == "__main__":

    controller = GestureController()

    controller.run()