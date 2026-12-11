import sys

import os



PROJECT_ROOT = os.path.dirname(

    os.path.dirname(os.path.abspath(__file__))

)



sys.path.append(PROJECT_ROOT)



from licensing.license_checker import check_license



license_data = check_license("../license.json")





MAX_CAMERAS = license_data["cameras"]



CAMERAS_IN_USE = 1



if CAMERAS_IN_USE > MAX_CAMERAS:

    raise Exception(

        f"Licence insuffisante : "

        f"{MAX_CAMERAS} caméra(s) autorisée(s), "

        f"mais {CAMERAS_IN_USE} utilisée(s)."

    )



from reportlab.platypus import (

    SimpleDocTemplate,

    Paragraph,

    Spacer,

    Image,

    Table,

    TableStyle

)



from reportlab.lib.styles import getSampleStyleSheet

from reportlab.lib import colors

from mailer import send_alert

from incident_db import init_incident_db, save_incident

from datetime import datetime



def is_monitoring_active():

    if not MONITORING_ENABLED:

        return False



    now = datetime.now()



    current_day = now.strftime("%A")



    if current_day not in ACTIVE_DAYS:

        return False



    current_time = now.strftime("%H:%M")



    if START_TIME <= END_TIME:

        return START_TIME <= current_time <= END_TIME



    return (

        current_time >= START_TIME

        or current_time <= END_TIME

    )



from ultralytics import YOLO

import time

import subprocess

import cv2

import numpy as np

import json



init_incident_db()



with open("client_config.json", "r") as f:

    client_config = json.load(f)



CLIENT_NAME = client_config["client_name"]

SITE_NAME = client_config["site_name"]

ZONE_NAME = client_config["zone_name"]

LICENSE_ID = client_config["license_id"]

ALERT_EMAIL = client_config["alert_email"]



MONITORING_ENABLED = client_config["monitoring_enabled"]

ACTIVE_DAYS = client_config["active_days"]

START_TIME = client_config["start_time"]

END_TIME = client_config["end_time"]



PROTECTED_ZONE = client_config["protected_zone"]



ZONE_X1 = PROTECTED_ZONE["x1"]

ZONE_Y1 = PROTECTED_ZONE["y1"]

ZONE_X2 = PROTECTED_ZONE["x2"]

ZONE_Y2 = PROTECTED_ZONE["y2"]



model = YOLO("yolov8n.pt")



WIDTH = 416

HEIGHT = 234



DEVELOPMENT_MODE = True



if (

    DEVELOPMENT_MODE

    or not license_data["rtsp_streams"]

):

    RTSP_URL = (

        "rtsp://Yves040:Yves46839488"

        "@192.168.1.120:554/stream1"

    )

else:

    RTSP_URL = (

        license_data["rtsp_streams"][0]

    )



command = [

    "ffmpeg",



    "-rtsp_transport", "tcp",



    "-fflags", "nobuffer",



    "-i", RTSP_URL,



    "-vf",

    "scale=416:234",



    "-pix_fmt",

    "bgr24",



    "-vcodec",

    "rawvideo",



    "-f",

    "image2pipe",



    "-"

]



pipe = subprocess.Popen(

    command,

    stdout=subprocess.PIPE,

    bufsize=10**7

)



last_alert_time = 0

ALERT_DELAY = 30  # secondes

frame_count = 0



video_writer = None

recording = False

last_detection_time = 0

intrusion_start_time = 0

max_persons_detected = 0

last_image_path = None

last_video_path = None

record_end_time = 0



def create_pdf_report(image_path):



    timestamp = int(time.time())



    pdf_name = f"rapport_{timestamp}.pdf"



    doc = SimpleDocTemplate(pdf_name)



    styles = getSampleStyleSheet()



    elements = []



    elements.append(

        Paragraph(

            "RAPPORT D'INTRUSION VIDA SECURE AI",

            styles["Title"]

        )

    )



    elements.append(Spacer(1, 20))



    elements.append(

        Paragraph(

            f"Date : {time.ctime()}",

            styles["Normal"]

        )

    )



    elements.append(Spacer(1, 20))



    elements.append(Image(

        image_path,

        width=300,

        height=180

    ))



    doc.build(elements)



    print(f"PDF créé : {pdf_name}")



def process_camera(pipe):



    global recording

    global video_writer

    global last_detection_time

    global intrusion_start_time

    global max_persons_detected

    global last_image_path

    global last_video_path

    global record_end_time

    global last_alert_time

    global frame_count



    while True:



        current_monitoring = is_monitoring_active()



        if not current_monitoring:

            cv2.putText(

                frame,

                "VIDA EN VEILLE",

                (20, 40),

                cv2.FONT_HERSHEY_SIMPLEX,

                1,

                (0, 0, 255),

                3

            )



        raw_image = pipe.stdout.read(WIDTH * HEIGHT * 3)



        if len(raw_image) != WIDTH * HEIGHT * 3:

            print("Frame perdue")

            break



        frame = np.frombuffer(

            raw_image,

            dtype=np.uint8

        ).reshape((HEIGHT, WIDTH, 3))



        frame = frame.copy()



        # Gestion de l'enregistrement

        if recording:

            video_writer.write(frame)



            print(

                "DEBUG:",

                time.time() - last_detection_time

            )



            # Arrêt 10 sec après la dernière détection

            if time.time() - last_detection_time > 10:

                recording = False



                if video_writer is not None:

                    video_writer.release()

                    video_writer = None



                intrusion_duration = int(

                    time.time() - intrusion_start_time

                )



                client_name = license_data["client"]



                incident_id = (

                    f"VIDA-"

                    f"{time.strftime('%Y%m%d')}-"

                    f"{int(time.time()) % 1000:03d}"

                )



                report_name = f"rapport_{int(time.time())}.pdf"



                incident_id = f"VIDA-{int(time.time())}"



                if max_persons_detected >= 3:

                    alert_level = "CRITIQUE"

                elif max_persons_detected >= 2:

                    alert_level = "ÉLEVÉ"

                else:

                    alert_level = "WARNING"



                zone_name = "Entrée principale"



                pdf = SimpleDocTemplate(report_name)



                styles = getSampleStyleSheet()



                elements = []



                elements.append(

                    Paragraph(

                        "<font size=22><b>VIDA Secure AI</b></font>",

                        styles["Title"]

                    )

                )



                elements.append(

                    Paragraph(

                        "<font color='grey'>Système intelligent de surveillance automatisée</font>",

                        styles["Normal"]

                    )

                )



                elements.append(Spacer(1, 10))



                alert_table = Table(

                    [["ALERTE SÉCURITÉ — INTRUSION DÉTECTÉE"]],

                    colWidths=[500]

                )



                alert_table.setStyle(TableStyle([

                    ("BACKGROUND", (0, 0), (-1, -1), colors.red),

                    ("TEXTCOLOR", (0, 0), (-1, -1), colors.white),

                    ("FONTNAME", (0, 0), (-1, -1), "Helvetica-Bold"),

                    ("FONTSIZE", (0, 0), (-1, -1), 16),

                    ("ALIGN", (0, 0), (-1, -1), "CENTER"),

                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),

                    ("TOPPADDING", (0, 0), (-1, -1), 8),

                    ("BOTTOMPADDING", (0, 0), (-1, -1), 8),

                ]))



                elements.append(alert_table)



                elements.append(Spacer(1, 10))



                elements.append(

                    Paragraph(

                        "<b>RÉSUMÉ DE L'INCIDENT</b>",

                        styles["Heading2"]

                    )

                )



                elements.append(Spacer(1, 5))



                elements.append(

                    Paragraph(

                        f"<b>Client :</b> {CLIENT_NAME}",

                        styles["Normal"]

                    )

                )



                elements.append(

                    Paragraph(

                        f"<b>Site :</b> {SITE_NAME}",

                        styles["Normal"]

                    )

                )



                elements.append(

                    Paragraph(

                        f"<b>Zone :</b> {ZONE_NAME}",

                        styles["Normal"]

                    )

                )



                elements.append(

                    Paragraph(

                        f"<b>Licence :</b> {LICENSE_ID}",

                        styles["Normal"]

                    )

                )



                elements.append(Spacer(1, 10))



                current_year = datetime.now().year



                incident_id = (

                    f"VIDA-{current_year}-{int(time.time()) % 1000000:06d}"

                )



                zone_name = ZONE_NAME



                if max_persons_detected >= 3:

                    alert_level = "CRITIQUE"

                elif max_persons_detected == 2:

                    alert_level = "ÉLEVÉ"

                else:

                    alert_level = "MODÉRÉ"



                table = Table(

                    [

                        ["ÉLÉMENT", "VALEUR"],

                        ["Date & heure", time.strftime("%Y-%m-%d %H:%M:%S")],

                        ["Zone surveillée", zone_name],

                        ["Niveau d'alerte", alert_level],

                        ["ID Incident", incident_id],

                        ["Durée intrusion", f"{intrusion_duration} secondes"],

                        ["Nombre maximal de personnes", str(max_persons_detected)],

                    ],

                    colWidths=[180, 280]

                )



                table.setStyle(TableStyle([

                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0B1F3A")),

                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),

                    ("GRID", (0, 0), (-1, -1), 1, colors.black),

                    ("FONTNAME", (0, 0), (-1, -1), "Helvetica-Bold"),

                    ("FONTSIZE", (0, 0), (-1, -1), 11),

                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),

                    ("BOTTOMPADDING", (0, 0), (-1, -1), 6),

                    ("TOPPADDING", (0, 0), (-1, -1), 6),

                ]))



                elements.append(table)



                elements.append(Spacer(1, 20))



                elements.append(

                    Paragraph(

                        "<b>ACTIONS AUTOMATIQUES EFFECTUÉES</b>",

                        styles["Heading2"]

                    )

                )



                elements.append(

                    Paragraph(

                        "✓ Capture photographique effectuée",

                        styles["Normal"]

                    )

                )



                elements.append(

                    Paragraph(

                        "✓ Enregistrement vidéo sauvegardé",

                        styles["Normal"]

                    )

                )



                elements.append(

                    Paragraph(

                        "✓ Notification e-mail envoyée",

                        styles["Normal"]

                    )

                )



                elements.append(

                    Paragraph(

                        "✓ Rapport d'incident généré",

                        styles["Normal"]

                    )

                )



                elements.append(Spacer(1, 20))



                elements.append(

                    Paragraph(

                        "<b>RECOMMANDATIONS VIDA</b>",

                        styles["Heading2"]

                    )

                )



                elements.append(

                    Paragraph(

                        "Nous recommandons de consulter les preuves numériques jointes afin de confirmer la nature exacte de l'événement détecté.",

                        styles["Normal"]

                    )

                )



                elements.append(

                    Paragraph(

                        "En cas d'intrusion avérée, appliquez immédiatement les procédures de sécurité prévues par votre établissement.",

                        styles["Normal"]

                    )

                )



                elements.append(Spacer(1, 30))



                footer_line = Table(

                    [[""]],

                    colWidths=[500],

                    rowHeights=[1]

                )



                footer_line.setStyle(TableStyle([

                    ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#B0B0B0")),

                ]))



                elements.append(footer_line)



                elements.append(Spacer(1, 10))



                elements.append(

                    Paragraph(

                        "<font size='10' color='#666666'>"

                        "VIDA Secure AI | Développé en Côte d'Ivoire | "

                        "TOURE Yves – Ingénieur IA Sécurité"

                        "</font>",

                        styles["Normal"]

                    )

                )



                print("AVANT PDF")

                pdf.build(elements)

                print("APRES PDF")



                print("PDF cree :", report_name)



                save_incident(

                    user_id=1,

                    incident_id=incident_id,

                    timestamp=time.strftime("%Y-%m-%d %H:%M:%S"),

                    client_name=CLIENT_NAME,

                    site_name=SITE_NAME,

                    zone_name=zone_name,

                    alert_level=alert_level,

                    persons_count=max_persons_detected,

                    intrusion_duration=intrusion_duration,

                    pdf_path=report_name,

                    image_path=last_image_path,

                    video_path=last_video_path

                )



                print("Incident enregistré dans VIDA DB")



                send_alert(

                    to_email=ALERT_EMAIL,

                    timestamp=time.strftime("%Y-%m-%d %H:%M:%S"),

                    intrusion_duration=intrusion_duration,

                    persons_count=max_persons_detected,

                    pdf_path=report_name,

                    image_path=last_image_path,

                    video_path=last_video_path

                )



                print("FIN VIDEO")



        frame_count += 1



        if frame_count % 3 != 0:

            continue



        start_yolo = time.time()



        results = model(frame)



        print(

            "YOLO:",

            round(time.time() - start_yolo, 3),

            "sec"

        )



        persons_in_frame = 0



        for r in results:

            for box in r.boxes:



                cls = int(box.cls[0])

                confidence = float(box.conf[0])



                if cls == 0 and confidence > 0.80:

                    print(

                        "Personne",

                        round(confidence, 2)

                    )



                    last_detection_time = time.time()



                    persons_in_frame += 1



                    if not current_monitoring:

                        continue



                    # Début d'une nouvelle intrusion

                    if not recording:



                        intrusion_start_time = time.time()



                        max_persons_detected = 0



                        timestamp = int(time.time())



                        video_path = f"intrusion_{timestamp}.mp4"



                        last_video_path = video_path



                        fourcc = cv2.VideoWriter_fourcc(*"mp4v")



                        video_writer = cv2.VideoWriter(

                            video_path,

                            fourcc,

                            10,

                            (WIDTH, HEIGHT)

                        )



                        recording = True



                        print("ALERTE INTRUSION")

                        print(f"DEBUT VIDEO : {video_path}")



                        image_path = f"intrusion_{timestamp}.jpg"



                        last_image_path = image_path



                        cv2.imwrite(image_path, frame)



                        print(f"Photo sauvegardée : {image_path}")



                    current_time = time.time()



                    if current_time - last_alert_time > ALERT_DELAY:

                        last_alert_time = current_time



                    x1, y1, x2, y2 = map(int, box.xyxy[0])



                    width = x2 - x1

                    height = y2 - y1



                    if cls == 0 and confidence > 0.80 and width > 50 and height > 100:



                        center_x = (x1 + x2) // 2

                        center_y = (y1 + y2) // 2



                        person_inside_zone = (

                            ZONE_X1 <= center_x <= ZONE_X2

                            and

                            ZONE_Y1 <= center_y <= ZONE_Y2

                        )



                        color = (0, 255, 0)



                        print(

                            "CENTRE =",

                            center_x,

                            center_y

                        )



                        print(

                            "ZONE =",

                            ZONE_X1,

                            ZONE_Y1,

                            ZONE_X2,

                            ZONE_Y2

                        )



                        print(

                            "DANS_ZONE =",

                            person_inside_zone

                        )



                        if person_inside_zone:

                            color = (0, 0, 255)



                        cv2.rectangle(

                            frame,

                            (x1, y1),

                            (x2, y2),

                            color,

                            2

                        )



                        cv2.circle(

                            frame,

                            (center_x, center_y),

                            5,

                            (255, 0, 0),

                            -1

                        )



                        if not person_inside_zone:

                            continue



                        cv2.putText(

                            frame,

                            "PERSONNE",

                            (x1, y1 - 10),

                            cv2.FONT_HERSHEY_SIMPLEX,

                            0.7,

                            (0, 255, 0),

                            2

                        )



        # ← ICI SEULEMENT



        max_persons_detected = max(

            max_persons_detected,

            persons_in_frame

        )



        cv2.rectangle(

            frame,

            (ZONE_X1, ZONE_Y1),

            (ZONE_X2, ZONE_Y2),

            (0, 0, 255),

            3

        )



        cv2.putText(

            frame,

            "ZONE PROTEGEE VIDA",

            (ZONE_X1, ZONE_Y1 - 10),

            cv2.FONT_HERSHEY_SIMPLEX,

            0.7,

            (0, 0, 255),

            2

        )



        cv2.imshow("VIDA CAMERA", frame)



        key = cv2.waitKey(1) & 0xFF



        if key == ord("s"):

            cv2.imwrite("person_test.jpg", frame)

            print("Image sauvée")



        if key == ord("q"):

            break



        if key == ord("q"):

            break



process_camera(pipe)



if video_writer is not None:

    video_writer.release()



pipe.terminate()

cv2.destroyAllWindows()
