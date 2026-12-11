import os
import smtplib
from email.message import EmailMessage

EMAIL_SENDER = os.getenv("EMAIL_SENDER")
APP_PASSWORD = os.getenv("EMAIL_APP_PASSWORD")

msg = EmailMessage()
msg["Subject"] = "TEST VIDA SECURE AI"
msg["From"] = EMAIL_SENDER
msg["To"] = EMAIL_SENDER

msg.set_content(
    """TEST EMAIL VIDA SECURE AI

Si vous recevez ce message, la configuration SMTP de VIDA fonctionne correctement.
"""
)

print("Connexion à Gmail...")

with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=20) as smtp:
    smtp.login(EMAIL_SENDER, APP_PASSWORD)
    print("Authentification Gmail réussie.")
    smtp.send_message(msg)
    print("EMAIL DE TEST ENVOYÉ.")

print("TEST TERMINÉ.")
