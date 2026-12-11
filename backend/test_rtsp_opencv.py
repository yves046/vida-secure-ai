import cv2

url = "rtsp://Yves040:Yves46839488@192.168.1.120:554/stream1"

cap = cv2.VideoCapture(url)

print("ouvert :", cap.isOpened())

ret, frame = cap.read()

print("frame :", ret)

if ret:
    print(frame.shape)

cap.release()
