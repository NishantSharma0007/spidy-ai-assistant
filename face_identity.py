'''# face_identity.py

import cv2
import os
import numpy as np


BASE_DIR = os.path.dirname(os.path.abspath(__file__))

MODEL_DIR = os.path.join(
    BASE_DIR,
    "face_detection_model"
)

KNOWN_FACES_DIR = os.path.join(
    BASE_DIR,
    "known_faces"
)

PROTOTXT_PATH = os.path.join(
    MODEL_DIR,
    "deploy.prototxt"
)

CAFFE_MODEL_PATH = os.path.join(
    MODEL_DIR,
    "res10_300x300_ssd_iter_140000.caffemodel"
)

NISHANT_IMAGE_PATH = os.path.join(
    KNOWN_FACES_DIR,
    "Nishant.jpg"
)

FACE_SIZE = (200, 200)

DETECTION_THRESHOLD = 0.55

RECOGNITION_THRESHOLD = 70


class SpidyFaceIdentity:

    def __init__(self):

        self.face_net = cv2.dnn.readNetFromCaffe(
            PROTOTXT_PATH,
            CAFFE_MODEL_PATH
        )

        self.recognizer = cv2.face.LBPHFaceRecognizer_create(
            radius=1,
            neighbors=8,
            grid_x=8,
            grid_y=8
        )

        self._train()


    def _detect_faces(self, frame):

        height, width = frame.shape[:2]

        blob = cv2.dnn.blobFromImage(
            cv2.resize(frame, (300, 300)),
            1.0,
            (300, 300),
            (104.0, 177.0, 123.0)
        )

        self.face_net.setInput(blob)

        detections = self.face_net.forward()

        faces = []

        for i in range(detections.shape[2]):

            confidence = float(
                detections[0, 0, i, 2]
            )

            if confidence < DETECTION_THRESHOLD:
                continue

            box = detections[0, 0, i, 3:7]

            x1 = int(box[0] * width)
            y1 = int(box[1] * height)
            x2 = int(box[2] * width)
            y2 = int(box[3] * height)

            x1 = max(0, min(x1, width - 1))
            y1 = max(0, min(y1, height - 1))
            x2 = max(0, min(x2, width - 1))
            y2 = max(0, min(y2, height - 1))

            if x2 <= x1 or y2 <= y1:
                continue

            faces.append(
                (x1, y1, x2, y2, confidence)
            )

        return faces


    def _train(self):

        image = cv2.imread(
            NISHANT_IMAGE_PATH
        )

        if image is None:
            raise FileNotFoundError(
                "Nishant.jpg not found."
            )

        faces = self._detect_faces(image)

        if not faces:
            raise RuntimeError(
                "No face detected in Nishant.jpg."
            )

        # Largest face
        x1, y1, x2, y2, _ = max(
            faces,
            key=lambda face:
            (face[2] - face[0]) *
            (face[3] - face[1])
        )

        face = image[
            y1:y2,
            x1:x2
        ]

        gray = cv2.cvtColor(
            face,
            cv2.COLOR_BGR2GRAY
        )

        gray = cv2.resize(
            gray,
            FACE_SIZE
        )

        self.recognizer.train(
            [gray],
            np.array([1], dtype=np.int32)
        )


    def identify(self, frame):

        faces = self._detect_faces(frame)

        if not faces:
            return {
                "name": None,
                "recognized": False,
                "faces": 0
            }

        results = []

        for x1, y1, x2, y2, detection_confidence in faces:

            face = frame[
                y1:y2,
                x1:x2
            ]

            if face.size == 0:
                continue

            gray = cv2.cvtColor(
                face,
                cv2.COLOR_BGR2GRAY
            )

            gray = cv2.resize(
                gray,
                FACE_SIZE
            )

            label, confidence = self.recognizer.predict(
                gray
            )

            recognized = (
                label == 1
                and confidence < RECOGNITION_THRESHOLD
            )

            name = (
                "Nishant"
                if recognized
                else "Unknown"
            )

            results.append({
                "name": name,
                "recognized": recognized,
                "confidence": float(confidence),
                "detection_confidence": float(
                    detection_confidence
                ),
                "box": (x1, y1, x2, y2)
            })

        return {
            "name": (
                results[0]["name"]
                if results
                else None
            ),
            "recognized": (
                results[0]["recognized"]
                if results
                else False
            ),
            "faces": len(results),
            "results": results
        }


if __name__ == "__main__":

    print("Spidy Face Identity module loaded successfully.")

    identity = SpidyFaceIdentity()

    camera = cv2.VideoCapture(0)

    if not camera.isOpened():
        print("Camera could not be opened.")
        raise SystemExit

    print("Camera started.")
    print("Press Q to exit.")

    while True:

        ret, frame = camera.read()

        if not ret:
            break

        frame = cv2.flip(frame, 1)

        result = identity.identify(frame)

        for person in result.get("results", []):

            x1, y1, x2, y2 = person["box"]

            if person["recognized"]:
                color = (0, 255, 0)
            else:
                color = (0, 0, 255)

            cv2.rectangle(
                frame,
                (x1, y1),
                (x2, y2),
                color,
                2
            )

            cv2.putText(
                frame,
                person["name"],
                (x1, max(y1 - 10, 25)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.8,
                color,
                2
            )

        cv2.imshow(
            "Spidy Face Identity Test",
            frame
        )

        if cv2.waitKey(1) & 0xFF == ord("q"):
            break

    camera.release()
    cv2.destroyAllWindows()'''



import os
import cv2
import numpy as np


BASE_DIR = os.path.dirname(os.path.abspath(__file__))

MODEL_DIR = os.path.join(BASE_DIR, "face_detection_model")
KNOWN_FACES_DIR = os.path.join(BASE_DIR, "known_faces")

PROTOTXT_PATH = os.path.join(MODEL_DIR, "deploy.prototxt")
CAFFE_MODEL_PATH = os.path.join(
    MODEL_DIR, "res10_300x300_ssd_iter_140000.caffemodel"
)

FACE_SIZE = (200, 200)
DETECTION_THRESHOLD = 0.55

# LBPH distance: lower is a closer match.
# This is a starting value, not a universal accuracy guarantee.
RECOGNITION_THRESHOLD = 70


class SpidyFaceIdentity:

    def __init__(self):
        self.face_net = None
        self.recognizer = None
        self.ready = False

        self._check_files()
        self._load_models()
        self._train()

    def _check_files(self):
        required_files = [
            PROTOTXT_PATH,
            CAFFE_MODEL_PATH,
        ]

        missing = [
            path for path in required_files
            if not os.path.isfile(path)
        ]

        if missing:
            message = (
                "Face detection model files are missing:\n"
                + "\n".join(missing)
            )
            raise FileNotFoundError(message)

        if not os.path.isdir(KNOWN_FACES_DIR):
            raise FileNotFoundError(
                f"Known faces folder not found: {KNOWN_FACES_DIR}"
            )

    def _load_models(self):
        try:
            self.face_net = cv2.dnn.readNetFromCaffe(
                PROTOTXT_PATH,
                CAFFE_MODEL_PATH,
            )

            if not hasattr(cv2, "face"):
                raise RuntimeError(
                    "cv2.face is unavailable. Install "
                    "opencv-contrib-python and remove conflicting "
                    "OpenCV package installations."
                )

            self.recognizer = cv2.face.LBPHFaceRecognizer_create(
                radius=1,
                neighbors=8,
                grid_x=8,
                grid_y=8,
            )

        except Exception as exc:
            raise RuntimeError(
                f"Could not initialize face recognition: {exc}"
            ) from exc

    def _detect_faces(self, frame):
        if frame is None or not isinstance(frame, np.ndarray):
            return []

        if frame.size == 0 or frame.ndim != 3:
            return []

        height, width = frame.shape[:2]

        if height < 2 or width < 2:
            return []

        blob = cv2.dnn.blobFromImage(
            cv2.resize(frame, (300, 300)),
            1.0,
            (300, 300),
            (104.0, 177.0, 123.0),
        )

        self.face_net.setInput(blob)
        detections = self.face_net.forward()

        faces = []

        for i in range(detections.shape[2]):
            confidence = float(detections[0, 0, i, 2])

            if confidence < DETECTION_THRESHOLD:
                continue

            box = detections[0, 0, i, 3:7]

            x1 = max(0, min(int(box[0] * width), width - 1))
            y1 = max(0, min(int(box[1] * height), height - 1))
            x2 = max(0, min(int(box[2] * width), width))
            y2 = max(0, min(int(box[3] * height), height))

            if x2 <= x1 or y2 <= y1:
                continue

            faces.append((x1, y1, x2, y2, confidence))

        return faces

    @staticmethod
    def _prepare_face(face):
        if face is None or face.size == 0:
            return None

        gray = cv2.cvtColor(face, cv2.COLOR_BGR2GRAY)
        gray = cv2.resize(gray, FACE_SIZE)
        return gray

    def _train(self):
        if self.recognizer is None:
            raise RuntimeError("Face recognizer is not initialized.")

        # Every readable image in known_faces can be a training sample.
        # Example: Nishant.jpg, Nishant_2.jpg, Nishant_3.png
        extensions = (".jpg", ".jpeg", ".png", ".bmp", ".webp")

        image_paths = [
            os.path.join(KNOWN_FACES_DIR, filename)
            for filename in os.listdir(KNOWN_FACES_DIR)
            if filename.lower().endswith(extensions)
        ]

        if not image_paths:
            raise FileNotFoundError(
                "No training images found in: " + KNOWN_FACES_DIR
            )

        training_faces = []
        labels = []

        for image_path in image_paths:
            image = cv2.imread(image_path)

            if image is None:
                print(f"[FACE] Could not read image: {image_path}")
                continue

            faces = self._detect_faces(image)

            if not faces:
                print(f"[FACE] No face detected in: {os.path.basename(image_path)}")
                continue

            # Use the largest detected face from each training image.
            x1, y1, x2, y2, _ = max(
                faces,
                key=lambda item: (item[2] - item[0]) *
                                 (item[3] - item[1]),
            )

            face = image[y1:y2, x1:x2]
            prepared = self._prepare_face(face)

            if prepared is None:
                continue

            training_faces.append(prepared)
            labels.append(1)

            print(f"[FACE] Training sample loaded: {os.path.basename(image_path)}")

        if not training_faces:
            raise RuntimeError(
                "No usable faces were found in known_faces. "
                "Check your images and the face detection model files."
            )

        self.recognizer.train(
            training_faces,
            np.array(labels, dtype=np.int32),
        )

        self.ready = True
        print(f"[FACE] Training successful: {len(training_faces)} sample(s).")

        if len(training_faces) == 1:
            print(
                "[FACE] Warning: only one training image is available. "
                "Add several clear photos with different angles and lighting."
            )

    def identify(self, frame):
        # Keep the existing API and return keys for GUI compatibility.
        if not self.ready:
            return {
                "name": None,
                "recognized": False,
                "faces": 0,
                "results": [],
            }

        faces = self._detect_faces(frame)

        if not faces:
            return {
                "name": None,
                "recognized": False,
                "faces": 0,
                "results": [],
            }

        results = []

        for x1, y1, x2, y2, detection_confidence in faces:
            face = frame[y1:y2, x1:x2]
            prepared = self._prepare_face(face)

            if prepared is None:
                continue

            label, distance = self.recognizer.predict(prepared)

            recognized = (
                label == 1
                and distance < RECOGNITION_THRESHOLD
            )

            results.append({
                "name": "Nishant" if recognized else "Unknown",
                "recognized": recognized,
                "confidence": float(distance),
                "detection_confidence": float(detection_confidence),
                "box": (x1, y1, x2, y2),
            })

        # Prefer the largest face as the primary result.
        if results:
            primary = max(
                results,
                key=lambda item:
                    (item["box"][2] - item["box"][0]) *
                    (item["box"][3] - item["box"][1]),
            )
        else:
            primary = None

        return {
            "name": primary["name"] if primary else None,
            "recognized": primary["recognized"] if primary else False,
            "faces": len(results),
            "results": results,
        }


if __name__ == "__main__":
    print("[FACE] Starting standalone face recognition test...")

    identity = SpidyFaceIdentity()
    camera = cv2.VideoCapture(0)

    if not camera.isOpened():
        camera.release()
        raise RuntimeError(
            "Camera could not be opened. Close other camera apps "
            "and check Windows camera permissions."
        )

    print("[FACE] Camera started. Press Q to exit.")

    try:
        while True:
            ret, frame = camera.read()

            if not ret or frame is None:
                print("[FACE] Could not read camera frame.")
                break

            frame = cv2.flip(frame, 1)

            try:
                result = identity.identify(frame)
            except Exception as exc:
                print(f"[FACE] Recognition error: {exc}")
                break

            for person in result.get("results", []):
                x1, y1, x2, y2 = person["box"]

                color = (
                    (0, 255, 0)
                    if person["recognized"]
                    else (0, 0, 255)
                )

                cv2.rectangle(
                    frame, (x1, y1), (x2, y2), color, 2
                )

                # The reported confidence is LBPH distance:
                # lower means a closer match.
                label = (
                    f'{person["name"]} '
                    f'({person["confidence"]:.1f})'
                )

                cv2.putText(
                    frame,
                    label,
                    (x1, max(y1 - 10, 25)),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.65,
                    color,
                    2,
                )

            cv2.imshow("Spidy Face Identity Test", frame)

            if cv2.waitKey(1) & 0xFF == ord("q"):
                break

    finally:
        camera.release()
        cv2.destroyAllWindows()
