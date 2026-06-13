import cv2
import time
import ctypes

recognizer = cv2.face.LBPHFaceRecognizer_create()
recognizer.read("trainer.yml")

face_cascade = cv2.CascadeClassifier(
    cv2.data.haarcascades +
    'haarcascade_frontalface_default.xml'
)

cap = cv2.VideoCapture(0)

LOCK_DELAY = 5
last_seen = time.time()

print("Auto Face Lock Running...")
print("Press Q to quit")

while True:

    ret, frame = cap.read()

    if not ret:
        break

    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

    faces = face_cascade.detectMultiScale(
        gray,
        1.3,
        5
    )

    recognized = False

    for (x, y, w, h) in faces:

        face_roi = gray[y:y+h, x:x+w]

        try:
            label, confidence = recognizer.predict(face_roi)

            print("Confidence:", confidence)

            if confidence < 60:

                recognized = True
                last_seen = time.time()

                cv2.rectangle(
                    frame,
                    (x, y),
                    (x+w, y+h),
                    (0, 255, 0),
                    2
                )

                cv2.putText(
                    frame,
                    "Authorized",
                    (x, y-10),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.8,
                    (0, 255, 0),
                    2
                )

            else:

                cv2.rectangle(
                    frame,
                    (x, y),
                    (x+w, y+h),
                    (0, 0, 255),
                    2
                )

                cv2.putText(
                    frame,
                    "Unknown",
                    (x, y-10),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.8,
                    (0, 0, 255),
                    2
                )

        except:
            pass

    if recognized:

        cv2.putText(
            frame,
            "Status: Authorized",
            (20, 40),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.8,
            (0, 255, 0),
            2
        )

    else:

        remaining = max(
            0,
            int(LOCK_DELAY - (time.time() - last_seen))
        )

        cv2.putText(
            frame,
            f"Locking in {remaining}s",
            (20, 40),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.8,
            (0, 0, 255),
            2
        )

        if time.time() - last_seen > LOCK_DELAY:

            print("Locking workstation...")

            cap.release()
            cv2.destroyAllWindows()

            ctypes.windll.user32.LockWorkStation()

            break

    cv2.imshow("Auto Face Lock", frame)

    if cv2.waitKey(1) & 0xFF == ord('q'):
        break

cap.release()
cv2.destroyAllWindows()