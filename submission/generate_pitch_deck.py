"""Generate the evidence-conscious VaadaCheck X nine-slide pitch deck."""
from pathlib import Path

from reportlab.lib.colors import Color
from reportlab.lib.utils import ImageReader

from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas

OUT = Path(__file__).with_name("vaadacheck-x-pitch-deck.pdf")
W, H = 960, 540
BG = Color(0.953, 0.965, 0.937)
INK = Color(0.09, 0.15, 0.13)
GREEN = Color(0.14, 0.40, 0.32)
MINT = Color(0.87, 0.93, 0.88)
MUTED = Color(0.37, 0.43, 0.39)
WHITE = Color(1, 1, 1)
CIBIL_SOURCE = (
    "https://newsroom.transunioncibil.com/women-farmers-and-youth-lead-the-new-to-credit-consumer-"
    "segment-and-emerge-as-catalysts-of-sustainable-financial-inclusion-in-india/"
)

slides = [
    ("VaadaCheck X", "Hear it. Understand it. Then agree.", "A voice-first prototype that checks what a borrower reports hearing against readable loan terms.", ["Spoken promise", "Written evidence", "Understand before agreeing"], "01 / A clearer way to agree"),
    ("The gap starts in conversation", "A borrower may hear that a fee is waived or insurance is optional, then receive a dense agreement in English.", "The important question is whether written terms match the borrower's account and understanding.", ["Verbal assurance", "Complex written terms", "Unnoticed difference"], "02 / The problem"),
    ("Compare all three", "VaadaCheck connects the promise, the document, and the borrower's understanding.", "The borrower speaks or types. The prototype extracts selected loan terms, cites document evidence, and checks understanding.", ["What you were told", "What the PDF says", "What you understand"], "03 / The solution"),
    ("A short, evidence-led flow", "Tell us, upload the agreement, compare, then explain a term.", "Findings show the reported value, the extracted document value, and the source page. Missing evidence stays visible.", ["Promise: fee is zero", "V1: INR 3,000", "Finding: differs · page 1"], "04 / How it works"),
    ("Three ideas in one workflow", "The app structures reported promises, extracts page evidence from PDFs or scans, and checks the borrower’s explanation against the finding.", "The borrower reviews uncertain speech and confirms values. A revised agreement shows what changed, what still differs, and which terms are new.", ["Claim provenance", "Revision evidence", "Teach-back check"], "05 / Product innovation"),
    ("VoiceGuide 2.1 · local evaluation", "Read the cited clause, check understanding, then keep a receipt for the current version.", "In a controlled browser run, local OCR found the INR 3,000 fee. V2 removed it, kept mandatory insurance and added an INR 500 administration fee. English synthetic speech reached review. Hindi and Hinglish financial speech still need reliable recognition and owner testing.", ["Offline recognition", "Editable transcript", "Live checks pending"], "06 / Current build"),
    ("Start with personal-loan borrowers", "Initial users are people comparing their first personal-loan offer with a written agreement, especially when they prefer spoken help.", "About 4 million Indians entered formal credit through a personal loan in Jan–Sep 2022, estimated as 13% of 31 million first-time borrowers. The share who could use VaadaCheck and actual pilot demand remain unmeasured.", ["Borrowers", "Financial-literacy facilitators", "Consumer-support groups"], "07 / Who it serves"),
    ("Local core, clear limits", "Whisper Tiny, PDF extraction and OCR run locally after Docker provisions their assets. Opening the app and checking a case require no provider key.", "Browser playback uses matching device-local voices. If speech is unclear, the borrower can correct the transcript or use text. Page evidence stays available if a device voice is missing. The app is a local single-user prototype.", ["Docker Compose", "No API key", "Text fallback"], "08 / Dependencies and resilience"),
    ("Pilot carefully. Measure understanding.", "Invite financial-literacy facilitators to recruit participants for a supervised pilot using fictional or consented agreements.", "The pilot would measure whether borrowers can find a changed term and explain it accurately, along with accessibility barriers. Partner outreach and recruitment are pending.", ["Test with users", "Measure comprehension", "Refer advice to a professional"], "09 / Launch and impact"),
]


def wrap(text: str, font: str, size: float, max_width: float) -> list[str]:
    lines: list[str] = []
    current = ""
    for word in text.split():
        candidate = f"{current} {word}".strip()
        if current and stringWidth(candidate, font, size) > max_width:
            lines.append(current)
            current = word
        else:
            current = candidate
    if current:
        lines.append(current)
    return lines


def paragraph(pdf: canvas.Canvas, text: str, x: float, top: float, width: float,
              font: str, size: float, color: Color, leading: float) -> float:
    pdf.setFillColor(color)
    pdf.setFont(font, size)
    y = top
    for line in wrap(text, font, size, width):
        pdf.drawString(x, y - size, line)
        y -= leading
    return y


def draw_slide(pdf: canvas.Canvas, index: int, slide: tuple) -> None:
    title, lead, body, items, eyebrow = slide
    pdf.setFillColor(BG)
    pdf.rect(0, 0, W, H, stroke=0, fill=1)
    pdf.setFillColor(GREEN)
    pdf.rect(0, 0, 17, H, stroke=0, fill=1)
    pdf.setFillColor(MINT)
    pdf.circle(855, H - 98, 58, stroke=0, fill=1)
    paragraph(pdf, eyebrow, 62, H - 48, 600, "Helvetica-Bold", 11, GREEN, 14)
    if index == 5:
        paragraph(pdf, title, 62, H - 101, 430, "Helvetica-Bold", 29, INK, 35)
    else:
        paragraph(pdf, title, 62, H - 101, 815, "Helvetica-Bold", 34 if index else 42, INK, 41)
    if index == 5:
        paragraph(pdf, lead, 62, H - 192, 430, "Helvetica-Bold", 16, GREEN, 21)
        paragraph(pdf, body, 62, H - 275, 430, "Helvetica", 12, MUTED, 17)
        screenshot = Path(__file__).with_name("screenshots") / "voiceguide-ocr-finding.png"
        if screenshot.exists():
            pdf.drawImage(ImageReader(str(screenshot)), 520, 175, width=360, height=290,
                          preserveAspectRatio=True, anchor="c", mask="auto")
            pdf.setFillColor(MUTED)
            pdf.setFont("Helvetica", 9)
            pdf.drawCentredString(700, 172, "Earlier VoiceGuide 2.1 browser capture · fictional agreement")
    else:
        paragraph(pdf, lead, 62, H - 192, 820, "Helvetica-Bold", 19, GREEN, 25)
        paragraph(pdf, body, 62, H - 291, 820, "Helvetica", 14, MUTED, 20)
        if index == 6:
            citation = "Source: TransUnion CIBIL, February 2023."
            pdf.setFillColor(GREEN)
            pdf.setFont("Helvetica", 10)
            pdf.drawString(62, 180, citation)
            pdf.linkURL(CIBIL_SOURCE, (62, 178, 62 + stringWidth(citation, "Helvetica", 10), 191), relative=0)

    pdf.setFillColor(WHITE)
    pdf.roundRect(62, 64, 833, 95, 8, stroke=0, fill=1)
    step = 820 / len(items)
    for item_index, item in enumerate(items):
        x = 78 + item_index * step
        pdf.setFillColor(MINT)
        pdf.circle(x + 10, 126, 10, stroke=0, fill=1)
        pdf.setFillColor(GREEN)
        pdf.setFont("Helvetica-Bold", 9)
        pdf.drawCentredString(x + 10, 123, str(item_index + 1))
        paragraph(pdf, item, x + 28, 139, step - 38, "Helvetica-Bold", 12, INK, 15)

    pdf.setFillColor(MUTED)
    pdf.setFont("Helvetica", 9)
    pdf.drawString(62, 28, "VAADACHECK X  ·  Prototype pitch  ·  29 Nov 2026")
    pdf.setFillColor(GREEN)
    pdf.setFont("Helvetica-Bold", 9)
    pdf.drawRightString(895, 28, f"{index + 1:02d} / {len(slides):02d}")
    pdf.showPage()


def main() -> None:
    pdf = canvas.Canvas(str(OUT), pagesize=(W, H), pageCompression=1)
    pdf.setTitle("VaadaCheck X — Prototype Pitch")
    pdf.setAuthor("VaadaCheck X")
    pdf.setSubject("Evidence-conscious hackathon prototype overview")
    for index, slide in enumerate(slides):
        draw_slide(pdf, index, slide)
    pdf.save()
    print(OUT)


if __name__ == "__main__":
    main()
