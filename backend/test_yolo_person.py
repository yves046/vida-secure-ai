from ultralytics import YOLO

model = YOLO("yolov8n.pt")

results = model("person_test.jpg")

for r in results:
    print("Objets détectés :", len(r.boxes))

    for box in r.boxes:
        cls = int(box.cls[0])

        print(
            model.names[cls],
            float(box.conf[0])
        )
