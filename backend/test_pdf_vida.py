from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Image
)

from reportlab.lib.styles import getSampleStyleSheet
from datetime import datetime

date_now = datetime.now()

intrusion_date = date_now.strftime("%d/%m/%Y")
intrusion_time = date_now.strftime("%H:%M:%S")

intrusion_duration = 47
persons_detected = 2

video_file = "intrusion_1779999999.mp4"
image_file = "person_test.jpg"

pdf_name = "rapport_vida.pdf"

pdf = SimpleDocTemplate(pdf_name)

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
        f"Date : {intrusion_date}",
        styles["Normal"]
    )
)

elements.append(
    Paragraph(
        f"Heure : {intrusion_time}",
        styles["Normal"]
    )
)

elements.append(
    Paragraph(
        f"Duree de l'intrusion : {intrusion_duration} secondes",
        styles["Normal"]
    )
)

elements.append(
    Paragraph(
        f"Nombre maximum de personnes detectees : {persons_detected}",
        styles["Normal"]
    )
)

elements.append(
    Paragraph(
        f"Video enregistree : {video_file}",
        styles["Normal"]
    )
)

elements.append(Spacer(1, 20))

img = Image(image_file)
img.drawWidth = 300
img.drawHeight = 170

elements.append(img)

pdf.build(elements)

print("Rapport VIDA cree :", pdf_name)
