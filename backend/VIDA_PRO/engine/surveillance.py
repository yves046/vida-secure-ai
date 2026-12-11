

import os

import cv2

import json

import time

import smtplib

import subprocess

import numpy as np

import sys



from pathlib import Path

from datetime import datetime

from email.message import EmailMessage



from dotenv import load_dotenv



from reportlab.platypus import (

    SimpleDocTemplate,

    Paragraph,

    Spacer,

    Table,

    TableStyle

)



from reportlab.lib import colors

from reportlab.lib.styles import (

    getSampleStyleSheet,

    ParagraphStyle

)

from reportlab.lib.pagesizes import A4



# =====================================================

# ENVIRONNEMENT

# =====================================================



BASE_DIR = Path(__file__).resolve().parents[2]



if str(BASE_DIR) not in sys.path:

    sys.path.insert(0, str(BASE_DIR))



load_dotenv(BASE_DIR / ".env")



from zones import load_camera_zones





# =====================================================

# DOSSIERS

# =====================================================



ALERT_DIR = BASE_DIR / "alerts"

IMAGE_DIR = ALERT_DIR / "images"

VIDEO_DIR = ALERT_DIR / "videos"

REPORT_DIR = ALERT_DIR / "reports"



for folder in [IMAGE_DIR, VIDEO_DIR, REPORT_DIR]:

    folder.mkdir(parents=True, exist_ok=True)





LOG_FILE = BASE_DIR / "logs.txt"

CSV_FILE = BASE_DIR / "alerts.csv"





# =====================================================

# CONFIGURATION

# =====================================================



RTSP_URL = os.getenv("RTSP_URL")



EMAIL_USER = os.getenv("EMAIL_SENDER")

EMAIL_PASSWORD = os.getenv("EMAIL_APP_PASSWORD")

EMAIL_TO = "yvestoure717@gmail.com"



CLIENT_NAME = "Magasin Test"

CAMERA_NAME = "Entrée Principale"

COMPANY_NAME = "VIDA SECURE AI"



WIDTH = 640

HEIGHT = 360



MOTION_THRESHOLD = 5000000

ALERT_COOLDOWN = 45

VIDEO_DURATION = 6



USE_ZONE = True

ZONE_FILE = BASE_DIR / "zone.json"



USE_SCHEDULE = False

START_HOUR = 22

END_HOUR = 6



FFMPEG_TIMEOUT = 20





# =====================================================

# IDENTITÉ VISUELLE VIDA

# =====================================================



NAVY = "#142B45"

LIGHT_BLUE = "#EAF1F8"

ALERT_RED = "#C0393B"

SLATE = "#526174"

BORDER = "#D5DEE8"

WHITE = "#FFFFFF"





# =====================================================

# OUTILS GÉNÉRAUX

# =====================================================



def now_string():

    return datetime.now().strftime("%d/%m/%Y %H:%M:%S")





def write_log(message):



    try:

        with open(LOG_FILE, "a", encoding="utf-8") as f:

            f.write(f"{now_string()} | {message}\n")



    except OSError as e:

        print("Erreur journalisation :", e)





# =====================================================

# FFMPEG

# =====================================================



def launch_ffmpeg():



    if not RTSP_URL:

        raise ValueError(

            "RTSP_URL absent du fichier .env"

        )



    print("🎥 Lancement FFmpeg...")



    cmd = [

        "ffmpeg",

        "-rtsp_transport", "tcp",

        "-i", RTSP_URL,

        "-vf", f"scale={WIDTH}:{HEIGHT}",

        "-pix_fmt", "bgr24",

        "-vcodec", "rawvideo",

        "-an",

        "-sn",

        "-f", "rawvideo",

        "-"

    ]



    return subprocess.Popen(

        cmd,

        stdout=subprocess.PIPE,

        stderr=subprocess.DEVNULL,

        bufsize=10**8

    )





def read_frame(pipe):



    if pipe is None or pipe.stdout is None:

        return None



    raw = pipe.stdout.read(WIDTH * HEIGHT * 3)



    if len(raw) != WIDTH * HEIGHT * 3:

        return None



    frame = np.frombuffer(

        raw,

        dtype=np.uint8

    )



    return frame.reshape((HEIGHT, WIDTH, 3))





def stop_ffmpeg(pipe):



    if pipe is None:

        return



    try:

        if pipe.poll() is None:

            pipe.terminate()



            try:

                pipe.wait(timeout=5)

            except subprocess.TimeoutExpired:

                pipe.kill()

                pipe.wait()



    except Exception as e:

        print("Erreur arrêt FFmpeg :", e)





# =====================================================

# ENREGISTREMENT VIDÉO

# =====================================================



def record_video(video_path):



    if not RTSP_URL:

        write_log("RTSP_URL absent")

        return False



    cmd = [

        "ffmpeg",

        "-y",

        "-rtsp_transport", "tcp",

        "-i", RTSP_URL,

        "-t", str(VIDEO_DURATION),

        "-an",

        "-c:v", "h264",

        "-movflags", "+faststart",

        str(video_path)

    ]



    print("🎥 Enregistrement vidéo...")



    try:



        result = subprocess.run(

            cmd,

            stdout=subprocess.PIPE,

            stderr=subprocess.PIPE,

            text=True,

            timeout=FFMPEG_TIMEOUT + VIDEO_DURATION

        )



        if result.returncode != 0:



            print("❌ Erreur FFmpeg :")

            print(result.stderr[-2000:])



            write_log("Erreur FFmpeg vidéo")



            return False



        if (

            os.path.exists(video_path)

            and os.path.getsize(video_path) > 10000

        ):



            print("✅ Vidéo créée :", video_path)



            return True



        print("❌ Vidéo invalide ou trop petite")



        return False



    except subprocess.TimeoutExpired:



        print("❌ Délai d'enregistrement dépassé")

        write_log("Timeout enregistrement vidéo")



        return False



    except Exception as e:



        print("❌ Erreur vidéo :", e)

        write_log(f"Erreur vidéo : {e}")



        return False





# =====================================================

# GÉNÉRATION DU RAPPORT PDF

# =====================================================



def create_pdf(pdf_path):



    pdf_path = Path(pdf_path)

    pdf_path.parent.mkdir(parents=True, exist_ok=True)



    doc = SimpleDocTemplate(

        str(pdf_path),

        pagesize=A4,

        rightMargin=38,

        leftMargin=38,

        topMargin=30,

        bottomMargin=30

    )



    styles = getSampleStyleSheet()

    elements = []



    page_width = A4[0] - 76



    # -------------------------------------------------

    # STYLES

    # -------------------------------------------------



    title_style = ParagraphStyle(

        "VidaTitle",

        parent=styles["Title"],

        fontName="Helvetica-Bold",

        fontSize=21,

        leading=25,

        textColor=colors.HexColor(NAVY),

        alignment=1

    )



    subtitle_style = ParagraphStyle(

        "VidaSubtitle",

        parent=styles["Normal"],

        fontName="Helvetica",

        fontSize=9,

        leading=12,

        textColor=colors.HexColor(SLATE),

        alignment=1

    )



    section_style = ParagraphStyle(

        "VidaSection",

        parent=styles["Heading2"],

        fontName="Helvetica-Bold",

        fontSize=11,

        leading=14,

        textColor=colors.HexColor(NAVY)

    )



    body_style = ParagraphStyle(

        "VidaBody",

        parent=styles["Normal"],

        fontName="Helvetica",

        fontSize=9,

        leading=13,

        textColor=colors.HexColor(SLATE)

    )



    label_style = ParagraphStyle(

        "VidaLabel",

        parent=body_style,

        fontName="Helvetica-Bold",

        textColor=colors.white

    )



    alert_style = ParagraphStyle(

        "VidaAlert",

        parent=styles["Normal"],

        fontName="Helvetica-Bold",

        fontSize=12,

        leading=15,

        textColor=colors.white,

        alignment=1

    )



    # -------------------------------------------------

    # EN-TÊTE

    # -------------------------------------------------



    elements.append(

        Paragraph("VIDA SECURE AI", title_style)

    )



    elements.append(

        Paragraph(

            "Système intelligent de surveillance automatisée",

            subtitle_style

        )

    )



    elements.append(Spacer(1, 16))



    # -------------------------------------------------

    # BANDEAU D'ALERTE

    # -------------------------------------------------



    alert_table = Table(

        [[Paragraph(

            "ALERTE SÉCURITÉ — INTRUSION DÉTECTÉE",

            alert_style

        )]],

        colWidths=[page_width],

        rowHeights=[38]

    )



    alert_table.setStyle(TableStyle([

        ("BACKGROUND", (0, 0), (-1, -1),

         colors.HexColor(ALERT_RED)),

        ("ALIGN", (0, 0), (-1, -1), "CENTER"),

        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),

    ]))



    elements.append(alert_table)

    elements.append(Spacer(1, 17))



    # -------------------------------------------------

    # INFORMATIONS DE L'INCIDENT

    # -------------------------------------------------



    incident_id = f"INC-{int(time.time())}"



    data = [

        [

            Paragraph("Client", label_style),

            Paragraph(str(CLIENT_NAME), body_style)

        ],

        [

            Paragraph("Caméra", label_style),

            Paragraph(str(CAMERA_NAME), body_style)

        ],

        [

            Paragraph("Date et heure", label_style),

            Paragraph(now_string(), body_style)

        ],

        [

            Paragraph("Niveau d'alerte", label_style),

            Paragraph(

                f"<font color='{ALERT_RED}'><b>WARNING</b></font>",

                body_style

            )

        ],

        [

            Paragraph("ID événement", label_style),

            Paragraph(incident_id, body_style)

        ],

    ]



    info_table = Table(

        data,

        colWidths=[

            page_width * 0.34,

            page_width * 0.66

        ],

        rowHeights=[29] * 5

    )



    info_table.setStyle(TableStyle([

        ("BACKGROUND", (0, 0), (0, -1),

         colors.HexColor(NAVY)),

        ("BACKGROUND", (1, 0), (1, -1),

         colors.HexColor(LIGHT_BLUE)),

        ("GRID", (0, 0), (-1, -1), 0.5,

         colors.HexColor(BORDER)),

        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),

        ("LEFTPADDING", (0, 0), (-1, -1), 11),

        ("RIGHTPADDING", (0, 0), (-1, -1), 11),

    ]))



    elements.append(info_table)

    elements.append(Spacer(1, 19))



    # -------------------------------------------------

    # SECTIONS

    # -------------------------------------------------



    def add_section(number, title, content):



        elements.append(

            Paragraph(

                f"{number} — {title}",

                section_style

            )

        )



        elements.append(Spacer(1, 6))



        elements.append(

            Paragraph(content, body_style)

        )



        elements.append(Spacer(1, 14))



    # PREUVES



    add_section(

        "01",

        "PREUVES DISPONIBLES",

        """

        • Capture image de l'événement<br/>

        • Vidéo de l'événement<br/>

        • Séquence enregistrée automatiquement<br/>

        • Données horodatées et archivables

        """

    )



    # ANALYSE



    add_section(

        "02",

        "ANALYSE AUTOMATIQUE VIDA AI",

        """

        Mouvement anormal détecté dans une zone surveillée.<br/>

        Présence potentiellement non autorisée identifiée.<br/>

        Vérification humaine immédiate recommandée.

        """

    )



    # RECOMMANDATIONS



    add_section(

        "03",

        "ACTIONS RECOMMANDÉES",

        """

        • Vérifier les accès du site<br/>

        • Examiner la vidéo de l'événement<br/>

        • Informer le responsable sécurité<br/>

        • Conserver ce rapport dans les archives

        """

    )



    # -------------------------------------------------

    # PIED DE PAGE

    # -------------------------------------------------



    footer_style = ParagraphStyle(

        "VidaFooter",

        parent=styles["Normal"],

        fontName="Helvetica",

        fontSize=8,

        leading=10,

        textColor=colors.white,

        alignment=1

    )



    footer_table = Table(

        [[Paragraph(

            "<b>VIDA SECURE AI</b> | Développé en Côte d'Ivoire"

            " | TOURE Yves — Ingénieur IA Sécurité",

            footer_style

        )]],

        colWidths=[page_width],

        rowHeights=[30]

    )



    footer_table.setStyle(TableStyle([

        ("BACKGROUND", (0, 0), (-1, -1),

         colors.HexColor(NAVY)),

        ("ALIGN", (0, 0), (-1, -1), "CENTER"),

        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),

    ]))



    elements.append(Spacer(1, 3))

    elements.append(footer_table)



    # -------------------------------------------------

    # CONSTRUCTION

    # -------------------------------------------------



    doc.build(elements)



    print("📄 Rapport PDF créé :", pdf_path)



    write_log(f"Rapport PDF créé : {pdf_path}")



    return str(pdf_path)





# =====================================================

# EMAIL

# =====================================================



def attach_file(msg, filepath, maintype, subtype):



    if not filepath:

        return



    if os.path.exists(filepath):



        with open(filepath, "rb") as f:



            msg.add_attachment(

                f.read(),

                maintype=maintype,

                subtype=subtype,

                filename=os.path.basename(filepath)

            )





def send_email(image_path, video_path, pdf_path):



    try:



        if not EMAIL_USER or not EMAIL_PASSWORD:



            raise ValueError(

                "Identifiants Gmail absents du fichier .env"

            )



        msg = EmailMessage()



        msg["Subject"] = (

            f"🚨 ALERTE INTRUSION | "

            f"{CLIENT_NAME} | "

            f"{datetime.now().strftime('%H:%M:%S')}"

        )



        msg["From"] = EMAIL_USER

        msg["To"] = EMAIL_TO



        msg.set_content(f"""

Alerte automatique détectée.



Client : {CLIENT_NAME}

Caméra : {CAMERA_NAME}

Date : {now_string()}



{COMPANY_NAME}

""")



        attach_file(

            msg,

            image_path,

            "image",

            "jpeg"

        )



        if (

            video_path

            and os.path.exists(video_path)

            and os.path.getsize(video_path) > 10000

        ):



            attach_file(

                msg,

                video_path,

                "video",

                "mp4"

            )



            print("🎬 Vidéo jointe au mail")



        attach_file(

            msg,

            pdf_path,

            "application",

            "pdf"

        )





        with smtplib.SMTP(

            "smtp.gmail.com",

            587,

            timeout=30

        ) as smtp:



            smtp.ehlo()

            smtp.starttls()

            smtp.ehlo()



            smtp.login(

                EMAIL_USER,

                EMAIL_PASSWORD

            )



            smtp.send_message(msg)



        print("📧 Email envoyé")



        write_log("Email envoyé")



        return True



    except Exception as e:



        print("❌ Email erreur :", e)



        write_log(f"Erreur email : {e}")



        return False





# =====================================================

# HORAIRES DE SURVEILLANCE

# =====================================================



def surveillance_active():



    if not USE_SCHEDULE:

        return True



    hour = datetime.now().hour



    if START_HOUR > END_HOUR:



        return (

            hour >= START_HOUR

            or hour < END_HOUR

        )



    return START_HOUR <= hour < END_HOUR





# =====================================================

# CHARGEMENT DE LA ZONE

# =====================================================



# Résolution de référence utilisée pour dessiner les zones

SOURCE_WIDTH = 1920

SOURCE_HEIGHT = 1080



CAMERA_ID = 1





def load_zone():



    if not USE_ZONE:

        return []



    zones = load_camera_zones(CAMERA_ID)



    if not zones:

        print("⚠️ Aucune zone configurée pour cette caméra")

        return []



    scale_x = WIDTH / SOURCE_WIDTH

    scale_y = HEIGHT / SOURCE_HEIGHT



    polygons = []



    for zone in zones:



        points = np.array(

            zone["points"],

            dtype=np.float32

        )



        points[:, 0] *= scale_x

        points[:, 1] *= scale_y



        points = points.astype(np.int32)



        polygons.append(points)



        print(f"✅ Zone chargée : {zone['name']}")



    return polygons



# =====================================================

# MOTEUR PRINCIPAL

# =====================================================



def main():



    print("=" * 45)

    print("VIDA SECURE AI - SURVEILLANCE")

    print("=" * 45)



    zone_polygons = load_zone()



    pipe = launch_ffmpeg()



    previous_gray = None

    last_alert = 0

    buffer_frames = []



    try:



        while True:



            if not surveillance_active():

                time.sleep(1)

                continue



            frame = read_frame(pipe)



            # -----------------------------------------

            # RECONNEXION CAMÉRA

            # -----------------------------------------



            if frame is None:



                print("❌ Flux coupé → relance FFmpeg")



                write_log("Flux coupé")



                stop_ffmpeg(pipe)



                time.sleep(5)



                pipe = launch_ffmpeg()



                previous_gray = None

                buffer_frames.clear()



                continue



            # -----------------------------------------

            # BUFFER VIDÉO

            # -----------------------------------------



            buffer_frames.append(frame.copy())



            if len(buffer_frames) > 8:

                buffer_frames.pop(0)



            # -----------------------------------------

            # ZONE DE SURVEILLANCE

            # -----------------------------------------



            detection_frame = frame.copy()



            if zone_polygons:



                mask = np.zeros(

                    frame.shape[:2],

                    dtype=np.uint8

                )



                cv2.fillPoly(

                    mask,

                    zone_polygons,

                    255

                )



                detection_frame = cv2.bitwise_and(

                    frame,

                    frame,

                    mask=mask

                )



            # -----------------------------------------

            # TRAITEMENT IMAGE

            # -----------------------------------------



            gray = cv2.cvtColor(

                detection_frame,

                cv2.COLOR_BGR2GRAY

            )



            gray = cv2.GaussianBlur(

                gray,

                (21, 21),

                0

            )



            if previous_gray is None:



                previous_gray = gray



                continue



            delta = cv2.absdiff(

                previous_gray,

                gray

            )



            motion_score = np.sum(delta)



            previous_gray = gray



            # -----------------------------------------

            # DÉTECTION DE MOUVEMENT

            # -----------------------------------------



            if motion_score > MOTION_THRESHOLD:



                current_time = time.time()



                if (

                    current_time - last_alert

                    > ALERT_COOLDOWN

                ):



                    print("🚨 MOUVEMENT DÉTECTÉ")



                    write_log("Mouvement détecté")



                    timestamp = int(current_time)



                    image_path = (

                        IMAGE_DIR

                        / f"intrusion_{timestamp}.jpg"

                    )



                    video_path = (

                        VIDEO_DIR

                        / f"intrusion_{timestamp}.mp4"

                    )



                    pdf_path = (

                        REPORT_DIR

                        / f"rapport_{timestamp}.pdf"

                    )



                    # ---------------------------------

                    # CAPTURE IMAGE

                    # ---------------------------------



                    stable = buffer_frames[

                        len(buffer_frames) // 2

                    ]



                    image_ok = cv2.imwrite(

                        str(image_path),

                        stable

                    )



                    if image_ok:



                        print("📸 Image :", image_path)



                    else:



                        print("❌ Erreur capture image")



                        write_log("Erreur capture image")



                    # ---------------------------------

                    # ENREGISTREMENT VIDÉO

                    # ---------------------------------



                    video_ok = record_video(video_path)



                    if video_ok:



                        print("💾 Vidéo :", video_path)



                        print(

                            "🎬 Taille vidéo :",

                            os.path.getsize(video_path)

                        )



                    else:



                        video_path = None



                    # ---------------------------------

                    # RAPPORT PDF

                    # ---------------------------------



                    try:



                        create_pdf(pdf_path)



                    except Exception as e:



                        print("❌ Erreur PDF :", e)



                        write_log(f"Erreur PDF : {e}")



                        pdf_path = None



                    # ---------------------------------

                    # EMAIL

                    # ---------------------------------



                    send_email(

                        str(image_path) if image_ok else None,

                        str(video_path) if video_path else None,

                        str(pdf_path) if pdf_path else None

                    )



                    # ---------------------------------

                    # CSV

                    # ---------------------------------



                    try:



                        with open(

                            CSV_FILE,

                            "a",

                            encoding="utf-8"

                        ) as f:



                            f.write(

                                f"{now_string()},"

                                f"{CLIENT_NAME},"

                                f"{CAMERA_NAME},"

                                f"MOUVEMENT\n"

                            )



                    except OSError as e:



                        print("Erreur CSV :", e)



                        write_log(f"Erreur CSV : {e}")



                    last_alert = current_time



    except KeyboardInterrupt:



        print("🛑 Arrêt manuel")



        write_log("Arrêt manuel")



    finally:



        stop_ffmpeg(pipe)



        cv2.destroyAllWindows()



        print("VIDA SECURE AI arrêté.")





# =====================================================

# POINT D'ENTRÉE

# =====================================================



if __name__ == "__main__":

    main()
