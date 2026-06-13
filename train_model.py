import cv2
import os
import numpy as np

dataset_path = "dataset"

faces = []
labels = []

for image_name in os.listdir(dataset_path):

    image_path = os.path.join(dataset_path, image_name)

    img = cv2.imread(image_path, cv2.IMREAD_GRAYSCALE)

    if img is None:
        continue

    faces.append(img)
    labels.append(1)

recognizer = cv2.face.LBPHFaceRecognizer_create()

recognizer.train(faces, np.array(labels))

recognizer.save("trainer.yml")

print("Training completed!")
print("trainer.yml created successfully")