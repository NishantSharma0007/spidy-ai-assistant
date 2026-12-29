import cv2
import os
import numpy as np


# ============================================================
# SPIDY FACE RECOGNITION
# OpenCV DNN Face Detection + LBPH Face Recognition
# ============================================================


# ============================================================
# 1. PATH CONFIGURATION
# ============================================================

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

KNOWN_FACES_DIR = os.path.join(
    BASE_DIR,
    "known_faces"
)

MODEL_DIR = os.path.join(
    BASE_DIR,
    "face_detection_model"
)

PROTOTXT_PATH = os.path.join(
    MODEL_DIR,
    "deploy.prototxt"
)

CAFFE_MODEL_PATH = os.path.join(
    MODEL_DIR,
    "res10_300x300_ssd_iter_140000.caffemodel"
)


# ============================================================
# 2. SETTINGS
# ============================================================

CAMERA_INDEX = 0

# Face detection confidence
FACE_DETECTION_CONFIDENCE = 0.55

# LBPH recognition threshold
# Lower = better match
RECOGNITION_THRESHOLD = 70

FACE_SIZE = (200, 200)


# ============================================================
# 3. START
# ============================================================

print("=" * 60)
print("             SPIDY FACE RECOGNITION")
print("=" * 60)
print()


# ============================================================
# 4. CHECK REQUIRED FOLDERS / FILES
# ============================================================

if not os.path.exists(KNOWN_FACES_DIR):

    print("[ERROR] 'known_faces' folder not found.")
    print()
    print("Create this folder:")
    print(
        os.path.join(
            BASE_DIR,
            "known_faces"
        )
    )

    input("\nPress Enter to exit...")
    raise SystemExit


if not os.path.exists(MODEL_DIR):

    print("[ERROR] 'face_detection_model' folder not found.")

    input("\nPress Enter to exit...")
    raise SystemExit


if not os.path.exists(PROTOTXT_PATH):

    print("[ERROR] deploy.prototxt not found.")
    print()
    print("Expected location:")
    print(PROTOTXT_PATH)

    input("\nPress Enter to exit...")
    raise SystemExit


if not os.path.exists(CAFFE_MODEL_PATH):

    print("[ERROR] Caffe face detection model not found.")
    print()
    print("Expected location:")
    print(CAFFE_MODEL_PATH)

    input("\nPress Enter to exit...")
    raise SystemExit


# ============================================================
# 5. LOAD DNN FACE DETECTOR
# ============================================================

print("[INFO] Loading DNN face detector...")

try:

    face_net = cv2.dnn.readNetFromCaffe(
        PROTOTXT_PATH,
        CAFFE_MODEL_PATH
    )

    print("[OK] DNN face detector loaded.")

except Exception as error:

    print("[ERROR] Could not load DNN face detector.")
    print()
    print(error)

    input("\nPress Enter to exit...")
    raise SystemExit


# ============================================================
# 6. FACE DETECTION FUNCTION
# ============================================================

def detect_faces(
    frame,
    confidence_threshold=FACE_DETECTION_CONFIDENCE
):

    """
    Detect all faces in the given frame.

    Returns:
        List of:
        (x1, y1, x2, y2, confidence)
    """

    height, width = frame.shape[:2]

    # Convert image into DNN blob
    blob = cv2.dnn.blobFromImage(
        cv2.resize(
            frame,
            (300, 300)
        ),
        scalefactor=1.0,
        size=(300, 300),
        mean=(104.0, 177.0, 123.0)
    )

    # Send blob to neural network
    face_net.setInput(blob)

    # Detect faces
    detections = face_net.forward()

    faces = []

    for i in range(
        detections.shape[2]
    ):

        confidence = float(
            detections[0, 0, i, 2]
        )

        # Ignore weak detections
        if confidence < confidence_threshold:
            continue

        # Get bounding box
        box = detections[
            0,
            0,
            i,
            3:7
        ]

        x1 = int(
            box[0] * width
        )

        y1 = int(
            box[1] * height
        )

        x2 = int(
            box[2] * width
        )

        y2 = int(
            box[3] * height
        )

        # Keep coordinates inside image
        x1 = max(
            0,
            min(
                x1,
                width - 1
            )
        )

        y1 = max(
            0,
            min(
                y1,
                height - 1
            )
        )

        x2 = max(
            0,
            min(
                x2,
                width - 1
            )
        )

        y2 = max(
            0,
            min(
                y2,
                height - 1
            )
        )

        # Invalid box
        if x2 <= x1 or y2 <= y1:
            continue

        faces.append(
            (
                x1,
                y1,
                x2,
                y2,
                confidence
            )
        )

    return faces


# ============================================================
# 7. LOAD NISHANT'S PHOTO
# ============================================================

nishant_image_path = os.path.join(
    KNOWN_FACES_DIR,
    "Nishant.jpg"
)


if not os.path.exists(
    nishant_image_path
):

    print("[ERROR] Nishant.jpg not found.")
    print()
    print("Put your photo here:")
    print(nishant_image_path)

    input("\nPress Enter to exit...")
    raise SystemExit


known_image = cv2.imread(
    nishant_image_path
)


if known_image is None:

    print("[ERROR] Could not read Nishant.jpg.")

    input("\nPress Enter to exit...")
    raise SystemExit


print("[OK] Nishant.jpg loaded.")


# ============================================================
# 8. DETECT FACE IN NISHANT'S PHOTO
# ============================================================

print("[INFO] Detecting face in Nishant.jpg...")


known_faces = detect_faces(
    known_image,
    confidence_threshold=0.50
)


if len(known_faces) == 0:

    print("[ERROR] No face detected in Nishant.jpg.")
    print()
    print("Try a clearer photo.")
    print("Your face should be clearly visible.")

    input("\nPress Enter to exit...")
    raise SystemExit


print(
    f"[OK] {len(known_faces)} face(s) detected "
    "in Nishant.jpg."
)


# ============================================================
# 9. SELECT LARGEST FACE
# ============================================================

known_face_data = max(
    known_faces,
    key=lambda face:
    (face[2] - face[0])
    *
    (face[3] - face[1])
)


x1, y1, x2, y2, known_detection_confidence = (
    known_face_data
)


# Crop face
known_face = known_image[
    y1:y2,
    x1:x2
]


if known_face.size == 0:

    print("[ERROR] Could not crop face.")

    input("\nPress Enter to exit...")
    raise SystemExit


# ============================================================
# 10. CONVERT KNOWN FACE TO GRAYSCALE
# ============================================================

known_face_gray = cv2.cvtColor(
    known_face,
    cv2.COLOR_BGR2GRAY
)


# Resize
known_face_gray = cv2.resize(
    known_face_gray,
    FACE_SIZE
)


# ============================================================
# 11. CHECK cv2.face
# ============================================================

if not hasattr(
    cv2,
    "face"
):

    print("[ERROR] cv2.face is not available.")
    print()
    print("Your OpenCV installation does not")
    print("contain the face recognition module.")

    input("\nPress Enter to exit...")
    raise SystemExit


# ============================================================
# 12. CREATE LBPH RECOGNIZER
# ============================================================

print("[INFO] Creating LBPH recognizer...")


recognizer = cv2.face.LBPHFaceRecognizer_create(
    radius=1,
    neighbors=8,
    grid_x=8,
    grid_y=8
)


# ============================================================
# 13. TRAIN MODEL
# ============================================================

training_faces = [
    known_face_gray
]

training_labels = np.array(
    [1],
    dtype=np.int32
)


recognizer.train(
    training_faces,
    training_labels
)


print("[OK] LBPH recognition model trained.")
print("[OK] Known person: Nishant")
print()


# ============================================================
# 14. START CAMERA
# ============================================================

print("[INFO] Starting camera...")


camera = cv2.VideoCapture(
    CAMERA_INDEX,
    cv2.CAP_DSHOW
)


# If DirectShow fails, try default backend
if not camera.isOpened():

    camera.release()

    camera = cv2.VideoCapture(
        CAMERA_INDEX
    )


if not camera.isOpened():

    print("[ERROR] Camera could not be opened.")
    print()
    print("Check:")
    print("1. Windows camera permission")
    print("2. Camera driver")
    print("3. Camera is not being used by another app")

    input("\nPress Enter to exit...")
    raise SystemExit


print("[OK] Camera started.")
print()
print("=" * 60)
print("        FACE RECOGNITION IS RUNNING")
print("=" * 60)
print()
print("Nishant  -> Recognized")
print("Others   -> Unknown")
print()
print("Press Q to quit.")
print()


# ============================================================
# 15. MAIN CAMERA LOOP
# ============================================================

while True:

    ret, frame = camera.read()


    if not ret:

        print("[ERROR] Could not read camera frame.")
        break


    # Mirror camera
    frame = cv2.flip(
        frame,
        1
    )


    # ========================================================
    # DETECT ALL FACES
    # ========================================================

    faces = detect_faces(
        frame,
        confidence_threshold=FACE_DETECTION_CONFIDENCE
    )


    # ========================================================
    # PROCESS EVERY FACE
    # ========================================================

    for (
        x1,
        y1,
        x2,
        y2,
        detection_confidence
    ) in faces:

        # Crop face
        face_crop = frame[
            y1:y2,
            x1:x2
        ]


        if face_crop.size == 0:
            continue


        # Convert to grayscale
        gray_face = cv2.cvtColor(
            face_crop,
            cv2.COLOR_BGR2GRAY
        )


        # Resize
        gray_face = cv2.resize(
            gray_face,
            FACE_SIZE
        )


        # ====================================================
        # RECOGNIZE
        # ====================================================

        label, recognition_confidence = (
            recognizer.predict(
                gray_face
            )
        )


        # ====================================================
        # DECISION
        # ====================================================

        if (
            label == 1
            and
            recognition_confidence
            < RECOGNITION_THRESHOLD
        ):

            person_name = "Nishant"

            recognized = True

            box_color = (
                0,
                255,
                0
            )

        else:

            person_name = "Unknown"

            recognized = False

            box_color = (
                0,
                0,
                255
            )


        # ====================================================
        # DRAW FACE BOX
        # ====================================================

        cv2.rectangle(
            frame,
            (x1, y1),
            (x2, y2),
            box_color,
            2
        )


        # ====================================================
        # NAME LABEL
        # ====================================================

        cv2.putText(
            frame,
            person_name,
            (
                x1,
                max(
                    y1 - 12,
                    25
                )
            ),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.8,
            box_color,
            2
        )


        # ====================================================
        # DETECTION CONFIDENCE
        # ====================================================

        detection_text = (
            f"Detect: "
            f"{detection_confidence * 100:.1f}%"
        )


        cv2.putText(
            frame,
            detection_text,
            (
                x1,
                y2 + 25
            ),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.55,
            box_color,
            1
        )


        # ====================================================
        # RECOGNITION SCORE
        # ====================================================

        recognition_text = (
            f"Match: "
            f"{recognition_confidence:.1f}"
        )


        cv2.putText(
            frame,
            recognition_text,
            (
                x1,
                y2 + 47
            ),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.55,
            box_color,
            1
        )


    # ========================================================
    # FACE COUNT
    # ========================================================

    face_count_text = (
        f"Faces detected: {len(faces)}"
    )


    cv2.putText(
        frame,
        face_count_text,
        (20, 35),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.8,
        (255, 255, 255),
        2
    )


    # ========================================================
    # SPIDY STATUS
    # ========================================================

    cv2.putText(
        frame,
        "SPIDY FACE RECOGNITION",
        (
            20,
            frame.shape[0] - 20
        ),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.65,
        (255, 255, 255),
        2
    )


    # ========================================================
    # SHOW WINDOW
    # ========================================================

    cv2.imshow(
        "Spidy Face Recognition",
        frame
    )


    # ========================================================
    # QUIT WITH Q
    # ========================================================

    key = cv2.waitKey(1) & 0xFF


    if key == ord("q"):
        break


# ============================================================
# 16. CLEANUP
# ============================================================

camera.release()

cv2.destroyAllWindows()


print()
print("=" * 60)
print("       SPIDY FACE RECOGNITION STOPPED")
print("=" * 60)