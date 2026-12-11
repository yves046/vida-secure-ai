import cv2
from ultralytics import YOLO
import time

RTSP_URL = "rtsp://Yves040:Yves46839488@10.10.10.197:554/stream1"

print("=== VIDA — TEST YOLO TERMINAL ===")

model = YOLO("yolo11n.pt")

cap = cv2.VideoCapture(RTSP_URL, cv2.CAP_FFMPEG)

if not cap.isOpened():
    print("ERREUR : impossible d'ouvrir le flux RTSP")
    exit(1)

print("Caméra connectée.")
print("Analyse pendant 30 secondes...")
print()

start = time.time()
frame_count = 0
detection_count = 0

while time.time() - start < 30:

    ret, frame = cap.read()

    if not ret:
        print("ERREUR : frame non reçue")
        continue

    frame_count += 1

    results = model.predict(
        source=frame,
        conf=0.40,
        verbose=False
    )

    result = results[0]

    if result.boxes is not None:

        for box in result.boxes:

            class_id = int(box.cls[0])
            confidence = float(box.conf[0])

            class_name = model.names[class_id]

            detection_count += 1

            print(
                f"[DETECTION] "
                f"{class_name} "
                f"confiance={confidence:.2f}"
            )

cap.release()

elapsed = time.time() - start

print()
print("=== RÉSULTAT ===")
print(f"Frames analysées : {frame_count}")
print(f"Détections       : {detection_count}")
print(f"Durée            : {elapsed:.2f} secondes")

if detection_count > 0:
    print("SUCCÈS : YOLO détecte des objets sur la caméra VIDA.")
else:
    print("Aucune détection pendant le test.")
