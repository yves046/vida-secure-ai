import cv2
import time

RTSP_URL = "rtsp://Yves040:Yves46839488@10.10.10.197:554/stream1"

print("=== TEST VIDA / OPENCV + FFMPEG ===")
print("OpenCV :", cv2.__version__)

cap = cv2.VideoCapture(RTSP_URL, cv2.CAP_FFMPEG)

if not cap.isOpened():
    print("ERREUR : OpenCV + FFmpeg ne peut pas ouvrir le flux RTSP.")
    exit(1)

print("OK : flux RTSP ouvert avec FFmpeg")

fps = cap.get(cv2.CAP_PROP_FPS)
width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

print(f"Résolution : {width}x{height}")
print(f"FPS annoncé : {fps}")

start = time.time()
frames = 0

while time.time() - start < 10:
    ret, frame = cap.read()

    if not ret:
        print("ERREUR : frame non reçue")
        continue

    frames += 1

    if frames == 1:
        print("PREMIÈRE FRAME REÇUE")
        print("Taille :", frame.shape)

cap.release()

elapsed = time.time() - start

print()
print("=== RÉSULTAT ===")
print("Frames reçues :", frames)
print("Durée :", round(elapsed, 2), "secondes")
print("FPS réel :", round(frames / elapsed, 2))

if frames > 0:
    print("SUCCÈS : VIDA peut recevoir le flux RTSP avec OpenCV + FFmpeg.")
else:
    print("ÉCHEC : aucune frame reçue.")
