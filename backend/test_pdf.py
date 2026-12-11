from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer
)

from reportlab.lib.styles import getSampleStyleSheet

pdf = SimpleDocTemplate("rapport_test.pdf")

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
        "Intrusion détectée avec succès",
        styles["Normal"]
    )
)

pdf.build(elements)

print("PDF créé")
