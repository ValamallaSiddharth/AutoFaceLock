# AutoFaceLock: Face-Based Secure Vault System

## Overview

Auto Face Lock is an AI-powered desktop security system developed using Python and OpenCV.

The system continuously monitors the webcam and recognizes the authorized user. If the authorized user leaves the system for a specified time, the workstation is automatically locked to prevent unauthorized access.

## Features

* Real-time face detection using OpenCV
* Face recognition using LBPH
* Encrypted secure vault for protected files
* Face-based vault access
* Intruder image capture for unauthorized users
* Automatic Windows lock for unknown users
* Countdown lock when no face is detected
* Access logging
* Modular Python architecture

## Technologies Used

* Python
* OpenCV
* NumPy
* LBPH Face Recognizer

## Project Structure

AutoFaceLock/

├── dataset/

├── capture_faces.py

├── train_model.py

├── auto_face_lock.py

├── trainer.yml

├── requirements.txt

├── README.md

└── .gitignore

## Installation

Install required libraries:

pip install -r requirements.txt

## Usage

### Step 1: Capture Face Images

python capture_faces.py

### Step 2: Train the Model

python train_model.py

### Step 3: Run Auto Face Lock

python auto_face_lock.py

## Working

1. The webcam captures live video.
2. Faces are detected using Haar Cascade Classifier.
3. The LBPH model recognizes the authorized user.
4. If the user is present, the system remains unlocked.
5. If the user is absent for more than 5 seconds, Windows automatically locks.

## Future Improvements

* Blink detection for anti-spoofing
* Intruder image capture
* Email or Telegram alerts
* Multiple authorized users
* Deep learning based face recognition

## Author

V. Siddharth

B.Tech CSE (AI & ML)

Sreenidhi University
