import cv2

rtsp = "rtsp://Yves040:Yves46839488@192.168.1.120:554/stream1"

cap = cv2.VideoCapture()

cap.open(rtsp, cv2.CAP_FFMPEG)

print("Ouvert :", cap.isOpened())

while cap.isOpened():
    ret, frame = cap.read()

    if not ret:
        print("Pas de frame")
        continue

    cv2.imshow("VIDA TEST", frame)

    if cv2.waitKey(1) & 0xFF == ord("q"):
        break

cap.release()
cv2.destroyAllWindows()
