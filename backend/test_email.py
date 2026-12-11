import smtplib
from email.message import EmailMessage
import os

EMAIL_SENDER = "laetitiavautrelle17@gmail.com"
EMAIL_RECEIVER = "yvestoure717@gmail.com"
APP_PASSWORD = os.getenv("EMAIL_APP_PASSWORD")

PDF = "rapport_1786628906.pdf"
IMAGE = "incidents/intrusion_1786628902.jpg"
VIDEO = "videos/intrusion_1786628902.mp4"

msg = EmailMessage()

msg["Subject"] = "TEST VIDA - PIECES JOINTES"
msg["From"] = EMAIL_SENDER
msg["To"] = EMAIL_RECEIVER

msg.set_content("""
TEST VIDA SECURE AI

Test d'envoi avec :
- PDF
- image
- vidéo
""")

for path, maintype, subtype in [
    (PDF, "application", "pdf"),
    (IMAGE, "image", "jpeg"),
    (VIDEO, "video", "mp4"),
]:

    if not os.path.exists(path):
        print("FICHIER MANQUANT :", path)
        continue

    with open(path, "rb") as f:
        data = f.read()

    msg.add_attachment(
        data,
        maintype=maintype,
        subtype=subtype,
        filename=os.path.basename(path)
    )

    print(
        "PJ AJOUTÉE :",
        path,
        len(data),
        "octets"
    )

print("Connexion Gmail...")

with smtplib.SMTP_SSL(
    "smtp.gmail.com",
    465,
    timeout=20
) as smtp:

    print("Connexion OK")

    smtp.login(
        EMAIL_SENDER,
        APP_PASSWORD
    )

    print("Login OK")

    print(
        "Nombre de pièces jointes :",
        len(list(msg.iter_attachments()))
    )

    smtp.send_message(msg)

    print("EMAIL ENVOYÉ")

print("TEST TERMINÉ")
