import cv2
import os
import numpy as np
from PIL import Image

dataset_path = "dataset"

recognizer = cv2.face.LBPHFaceRecognizer_create()

face_cascade = cv2.CascadeClassifier(
    cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
)

faces = []
labels = []

label_map = {}
current_id = 0

for person in os.listdir(dataset_path):
    person_path = os.path.join(dataset_path, person)

    label_map[current_id] = person

    for img_name in os.listdir(person_path):
        img_path = os.path.join(person_path, img_name)

        img = Image.open(img_path).convert("L")
        img_np = np.array(img, "uint8")

        detected = face_cascade.detectMultiScale(img_np, 1.3, 5)

        for (x, y, w, h) in detected:
            faces.append(img_np[y:y+h, x:x+w])
            labels.append(current_id)

    current_id += 1

recognizer.train(faces, np.array(labels))
recognizer.save("trainer.yml")

# save labels
with open("labels.txt", "w") as f:
    for id, name in label_map.items():
        f.write(f"{id},{name}\n")

print("Training completed!")