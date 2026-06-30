import cv2
import os
import time
import ctypes
from datetime import datetime

from config import *
from logger import log_access

# LBPH confidence is distance-like: lower values are better matches.
# Increase this value to be more permissive; decrease it to be stricter.
AUTHORIZED_USERS = ["Siddharth"]
UNKNOWN_CONFIDENCE_THRESHOLD = 50
LAST_AUTH_MESSAGE = "Unauthorized person detected."


def get_last_auth_message():
    return LAST_AUTH_MESSAGE

os.makedirs(INTRUDER_FOLDER, exist_ok=True)


def lock_pc():
    ctypes.windll.user32.LockWorkStation()


def load_labels():
    labels = {}

    with open(LABELS_FILE, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()

            if "," in line:
                id_, name = line.split(",", 1)
            elif ":" in line:
                id_, name = line.split(":", 1)
            else:
                continue

            labels[int(id_)] = name.strip()

    return labels


def verify_face():
    global LAST_AUTH_MESSAGE
    LAST_AUTH_MESSAGE = "Unauthorized person detected."

    recognizer = cv2.face.LBPHFaceRecognizer_create()
    recognizer.read(TRAINER_FILE)

    labels = load_labels()

    face_cascade = cv2.CascadeClassifier(
        cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
    )

    cap = cv2.VideoCapture(0)

    if not cap.isOpened():
        print("Camera not opening.")
        return False

    start_time = time.time()

    while True:
        ret, frame = cap.read()

        if not ret:
            break

        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

        faces = face_cascade.detectMultiScale(
            gray,
            scaleFactor=1.2,
            minNeighbors=5,
            minSize=(80, 80)
        )

        if len(faces) > 0:
            for (x, y, w, h) in faces:
                face = gray[y:y+h, x:x+w]
                face = cv2.resize(face, (200, 200))

                label_id, confidence = recognizer.predict(face)
                predicted_name = labels.get(label_id, "Unknown")
                is_known_match = confidence <= UNKNOWN_CONFIDENCE_THRESHOLD
                display_name = predicted_name if is_known_match else "Unknown"
                is_authorized = (
                    is_known_match and predicted_name in AUTHORIZED_USERS
                )

                print(
                    f"Predicted: {predicted_name} | "
                    f"Displayed: {display_name} | Confidence: {confidence:.2f}"
                )

                if is_authorized:
                    box_color = (0, 255, 0)
                    status_text = (
                        f"AUTHORIZED: {display_name} | {int(confidence)}"
                    )
                elif is_known_match:
                    box_color = (0, 0, 255)
                    status_text = (
                        "KNOWN PERSON BUT UNAUTHORIZED: "
                        f"{display_name} | {int(confidence)}"
                    )
                else:
                    box_color = (0, 0, 255)
                    status_text = (
                        f"UNKNOWN PERSON DETECTED | {int(confidence)}"
                    )

                cv2.rectangle(frame, (x, y), (x + w, y + h), box_color, 2)

                cv2.putText(
                    frame,
                    status_text,
                    (x, y - 10),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.7,
                    box_color,
                    2
                )

                cv2.imshow("Face Verification", frame)
                cv2.waitKey(2000)

                cap.release()
                cv2.destroyAllWindows()

                if is_authorized:
                    LAST_AUTH_MESSAGE = "Face verified. Vault unlocked."
                    log_access(predicted_name, "AUTHORIZED")
                    return True

                img_name = f"intruder_{datetime.now().strftime('%Y%m%d_%H%M%S')}.jpg"
                img_path = os.path.join(INTRUDER_FOLDER, img_name)
                cv2.imwrite(img_path, frame)

                log_access(display_name, "UNAUTHORIZED")
                if is_known_match:
                    LAST_AUTH_MESSAGE = "Known person but unauthorized."
                    print(
                        f"Known person but unauthorized: {predicted_name}. "
                        "Intruder photo saved."
                    )
                else:
                    LAST_AUTH_MESSAGE = "Unknown person detected."
                    print("Unknown person detected. Intruder photo saved.")
                lock_pc()
                return False

        elapsed = time.time() - start_time
        remaining = max(0, int(VERIFY_TIMEOUT - elapsed))

        cv2.putText(
            frame,
            f"No face detected! Locking in {remaining}s",
            (20, 40),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.8,
            (0, 0, 255),
            2
        )

        cv2.imshow("Face Verification", frame)

        if elapsed >= VERIFY_TIMEOUT:
            cap.release()
            cv2.destroyAllWindows()

            log_access("No Face", "LOCKED")
            print("No face detected. Locking system.")
            lock_pc()
            return False

        if cv2.waitKey(1) & 0xFF == ord("q"):
            break

    cap.release()
    cv2.destroyAllWindows()
    return False
