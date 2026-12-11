import cv2

RTSP_URL = "rtsp://Yves040:Yves46839488@10.10.10.197:554/stream1"

cap = cv2.VideoCapture(RTSP_URL, cv2.CAP_FFMPEG)

if not cap.isOpened():
    print("ERREUR : impossible d'ouvrir la caméra")
    exit(1)

print("CAMÉRA CONNECTÉE")
print("Appuie sur Q pour quitter.")

while True:
    ret, frame = cap.read()

    if not ret:
        print("ERREUR : frame non reçue")
        break

    cv2.imshow("VIDA - Camera RTSP", frame)

    key = cv2.waitKey(1) & 0xFF

    if key == ord("q"):
        break

cap.release()
cv2.destroyAllWindows()

print("Caméra arrêtée.")
