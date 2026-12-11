from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Image
)

from reportlab.lib.styles import getSampleStyleSheet

pdf = SimpleDocTemplate("rapport_intrusion.pdf")

styles = getSampleStyleSheet()

elements = []

elements.append(
    Paragraph(
        "RAPPORT VIDA SECURE AI",
        styles["Title"]
    )
)

elements.append(Spacer(1, 20))

elements.append(
    Paragraph(
        "Intrusion détectée",
        styles["Normal"]
    )
)

elements.append(Spacer(1, 20))

img = Image("person_test.jpg")

img.drawWidth = 300
img.drawHeight = 170

elements.append(img)

pdf.build(elements)

print("PDF créé")
