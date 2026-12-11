from ultralytics import YOLO

model = YOLO("yolov8n.pt")

results = model("test_frame.jpg")

for r in results:
    print(r.boxes)
