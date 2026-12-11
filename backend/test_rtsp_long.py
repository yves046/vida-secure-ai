import cv2
import time

RTSP_URL = "rtsp://Yves040:Yves46839488@10.10.10.197:554/stream1"

cap = cv2.VideoCapture(RTSP_URL)

if not cap.isOpened():
    print("ERREUR : impossible d'ouvrir le flux")
    exit()

print("RTSP CONNECTÉ")

start = time.time()
frames = 0

while True:

    ret, frame = cap.read()

    if not ret or frame is None:
        print(
            "LECTURE ÉCHOUÉE après",
            round(time.time() - start, 1),
            "secondes"
        )
        break

    frames += 1

    elapsed = time.time() - start

    if frames % 30 == 0:
        print(
            "Frames :",
            frames,
            "| Temps :",
            round(elapsed, 1),
            "s"
        )

cap.release()

print("TEST TERMINÉ")
