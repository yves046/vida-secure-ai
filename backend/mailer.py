
import os
import smtplib

from pathlib import Path
from email.message import EmailMessage
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent / ".env")

EMAIL_SENDER = os.getenv("EMAIL_SENDER")
APP_PASSWORD = os.getenv("EMAIL_APP_PASSWORD")


def send_alert(
    to_email,
    timestamp,
    intrusion_duration,
    persons_count,
    pdf_path,
    image_path,
    video_path
):
    print("EMAIL EN COURS D'ENVOI")

    if not EMAIL_SENDER or not APP_PASSWORD:
        raise RuntimeError(
            "Configuration SMTP incomplète."
        )

    if not to_email:
        raise ValueError(
            "Adresse e-mail destinataire manquante."
        )

    attachments = [
        (pdf_path, "application", "pdf"),
        (image_path, "image", "jpeg"),
        (video_path, "video", "mp4"),
    ]

    msg = EmailMessage()

    msg["Subject"] = (
        f"ALERTE VIDA SECURE AI - {timestamp}"
    )

    msg["From"] = EMAIL_SENDER
    msg["To"] = to_email

    msg.set_content(
        f"""
ALERTE VIDA SECURE AI

Une intrusion a été détectée.

Date : {timestamp}

Durée intrusion : {intrusion_duration} secondes

Nombre maximal de personnes détectées :
{persons_count}

Veuillez consulter les pièces jointes :
- Rapport PDF VIDA
- Capture d'écran de l'intrusion
- Vidéo de l'intrusion
"""
    )

    for path, maintype, subtype in attachments:
        if not path or not Path(path).is_file():
            raise FileNotFoundError(
                f"Pièce jointe introuvable : {path}"
            )

        with open(path, "rb") as file:
            msg.add_attachment(
                file.read(),
                maintype=maintype,
                subtype=subtype,
                filename=Path(path).name
            )

    print("SMTP : connexion à Gmail...")

    try:
        with smtplib.SMTP_SSL(
            "smtp.gmail.com",
            465,
            timeout=20
        ) as smtp:

            smtp.login(
                EMAIL_SENDER,
                APP_PASSWORD
            )

            print("SMTP : authentification réussie")
            print("SMTP : envoi du message...")

            smtp.send_message(msg)

        print("EMAIL ENVOYÉ")

        return True

    except Exception as error:
        print(
            "ERREUR EMAIL :",
            type(error).__name__,
            str(error)
        )
        raise


def send_camera_health_alert(
    to_email,
    camera_name,
    event_type,
    timestamp,
    duration_seconds=None
):
    if not EMAIL_SENDER or not APP_PASSWORD:
        raise RuntimeError("Configuration SMTP incomplète.")

    if not to_email:
        raise ValueError("Adresse e-mail destinataire manquante.")

    if event_type == "OFFLINE":
        subject = f"VIDA SECURE AI - CAMÉRA HORS LIGNE : {camera_name}"

        body = f"""
ALERTE DE SANTÉ - VIDA SECURE AI

La caméra suivante est devenue indisponible :

Caméra : {camera_name}
État : HORS LIGNE
Date de détection : {timestamp}

Le système tente automatiquement de rétablir la connexion.

Veuillez vérifier l'alimentation, le réseau et la caméra.
"""

    elif event_type == "ACTIVE":
        subject = f"VIDA SECURE AI - CAMÉRA RÉTABLIE : {camera_name}"

        duration = (
            f"{duration_seconds:.1f} secondes"
            if duration_seconds is not None
            else "Non disponible"
        )

        body = f"""
RÉTABLISSEMENT - VIDA SECURE AI

La connexion de votre caméra est rétablie.

Caméra : {camera_name}
État : EN LIGNE
Date du rétablissement : {timestamp}
Durée de l'interruption : {duration}

La surveillance vidéo peut reprendre.
"""

    else:
        raise ValueError(f"Type d'événement inconnu : {event_type}")

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = EMAIL_SENDER
    msg["To"] = to_email
    msg.set_content(body)

    print(f"EMAIL SANTÉ : envoi vers {to_email}")

    try:
        with smtplib.SMTP_SSL(
            "smtp.gmail.com",
            465,
            timeout=20
        ) as smtp:
            smtp.login(EMAIL_SENDER, APP_PASSWORD)
            smtp.send_message(msg)

        print("EMAIL SANTÉ ENVOYÉ")
        return True

    except Exception as error:
        print(
            "ERREUR EMAIL SANTÉ :",
            type(error).__name__,
            str(error)
        )
        raise
