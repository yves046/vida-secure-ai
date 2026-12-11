import cv2
from ultralytics import YOLO

RTSP_URL = "rtsp://Yves040:Yves46839488@10.10.10.197:554/stream1"

print("=== VIDA — DÉTECTION D'INTRUSION ===")

# =========================
# 1. CHARGEMENT DU MODÈLE
# =========================

model = YOLO("yolo11n.pt")

print("Modèle YOLO chargé.")

# =========================
# 2. CONNEXION CAMÉRA
# =========================

cap = cv2.VideoCapture(RTSP_URL, cv2.CAP_FFMPEG)

if not cap.isOpened():
    print("ERREUR : impossible d'ouvrir le flux RTSP")
    exit(1)

print("Caméra connectée.")
print("YOLO analyse le flux...")
print("Appuie sur Q pour arrêter.")

# =========================
# 3. ZONE INTERDITE
# =========================

# Pour commencer :
# x1, y1 = coin supérieur gauche
# x2, y2 = coin inférieur droit

ZONE_X1 = 500
ZONE_Y1 = 300
ZONE_X2 = 1400
ZONE_Y2 = 900

# =========================
# 4. BOUCLE PRINCIPALE
# =========================

while True:

    ret, frame = cap.read()

    if not ret:
        print("ERREUR : frame non reçue")
        break

    # =========================
    # 5. DÉTECTION YOLO
    # =========================

    results = model.predict(
        source=frame,
        conf=0.40,
        verbose=False
    )

    result = results[0]

    # Image avec les détections
    annotated_frame = result.plot()

    # =========================
    # 6. DESSIN DE LA ZONE
    # =========================

    cv2.rectangle(
        annotated_frame,
        (ZONE_X1, ZONE_Y1),
        (ZONE_X2, ZONE_Y2),
        (0, 0, 255),
        3
    )

    cv2.putText(
        annotated_frame,
        "ZONE INTERDITE",
        (ZONE_X1, ZONE_Y1 - 15),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.9,
        (0, 0, 255),
        2
    )

    # =========================
    # 7. RECHERCHE DES PERSONNES
    # =========================

    intrusion = False

    if result.boxes is not None:

        for box in result.boxes:

            # Classe YOLO
            class_id = int(box.cls[0])

            # Classe 0 = personne avec le modèle COCO
            if class_id != 0:
                continue

            # Coordonnées de la boîte
            x1, y1, x2, y2 = map(
                int,
                box.xyxy[0]
            )

            # =========================
            # CENTRE DE LA PERSONNE
            # =========================

            center_x = int((x1 + x2) / 2)
            center_y = int((y1 + y2) / 2)

            # =========================
            # PERSONNE DANS LA ZONE ?
            # =========================

            if (
                ZONE_X1 <= center_x <= ZONE_X2
                and
                ZONE_Y1 <= center_y <= ZONE_Y2
            ):

                intrusion = True

                cv2.circle(
                    annotated_frame,
                    (center_x, center_y),
                    8,
                    (0, 0, 255),
                    -1
                )

    # =========================
    # 8. ALERTE
    # =========================

    if intrusion:

        cv2.putText(
            annotated_frame,
            "!!! INTRUSION DETECTEE !!!",
            (50, 80),
            cv2.FONT_HERSHEY_SIMPLEX,
            1.2,
            (0, 0, 255),
            3
        )

        print("🚨 INTRUSION DETECTEE")

    else:

        cv2.putText(
            annotated_frame,
            "SURVEILLANCE ACTIVE",
            (50, 80),
            cv2.FONT_HERSHEY_SIMPLEX,
            1.0,
            (0, 255, 0),
            2
        )

    # =========================
    # 9. AFFICHAGE
    # =========================

    cv2.imshow(
        "VIDA - Surveillance intelligente",
        annotated_frame
    )

    key = cv2.waitKey(1) & 0xFF

    if key == ord("q"):
        break

# =========================
# 10. ARRÊT
# =========================

cap.release()
cv2.destroyAllWindows()

print("VIDA arrêté.")
