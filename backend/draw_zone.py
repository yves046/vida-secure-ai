import cv2
import json
import numpy as np
import os

IMAGE_PATH = "intrusion_1783263660.jpg"

points = []

img = cv2.imread(IMAGE_PATH)

print("Largeur :", img.shape[1])
print("Hauteur :", img.shape[0])

def mouse(event,x,y,flags,param):
    global points
    if event == cv2.EVENT_LBUTTONDOWN and len(points) < 4:
        points.append((x,y))

cv2.namedWindow("ZONE CONFIG", cv2.WINDOW_NORMAL)
cv2.resizeWindow("ZONE CONFIG", 1920, 1080)
cv2.setMouseCallback("ZONE CONFIG", mouse)

while True:
    display = img.copy()

    for p in points:
        cv2.circle(display,p,5,(0,255,0),-1)

    if len(points)>=2:
        cv2.polylines(display,[np.array(points)],False,(0,255,0),2)

    if len(points)>=3:
        cv2.polylines(display,[np.array(points)],True,(0,0,255),2)

    cv2.imshow("ZONE CONFIG", display)

    key = cv2.waitKey(1) & 0xFF

    if key == ord("r"):
        points=[]

    elif key == ord("s"):

        data = {
            "camera_id": 1,
            "zones": [
                {
                    "id": 1,
                    "name": "Zone interdite",
                    "points": points
                }
            ]
        }

        os.makedirs("zones", exist_ok=True)

        with open("zones/camera_1.json", "w") as f:
            json.dump(data, f, indent=2)

        print("Zone sauvegardée dans zones/camera_1.json")

    elif key == ord("q"):
        break

cv2.destroyAllWindows()
