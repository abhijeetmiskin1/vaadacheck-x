"""Generate a readable, evidence-conscious VaadaCheck X prototype pitch deck."""
from pathlib import Path
import fitz

OUT = Path(__file__).with_name("vaadacheck-x-pitch-deck.pdf")
W, H = 960, 540
BG = (0.953, 0.965, 0.937)
INK = (0.09, 0.15, 0.13)
GREEN = (0.14, 0.40, 0.32)
MINT = (0.87, 0.93, 0.88)
MUTED = (0.37, 0.43, 0.39)
WHITE = (1, 1, 1)
PALE = (0.92, 0.95, 0.91)

slides = [
    ("VaadaCheck X", "Hear it. Understand it. Then agree.", "A voice-first prototype that checks what a borrower reports hearing against readable loan terms.", ["Spoken promise", "Written evidence", "Understand before agreeing"], "01 / A clearer way to agree"),
    ("The gap starts in conversation", "A borrower may hear that a fee is waived or insurance is optional, then receive a dense agreement in English.", "The important question is not only what the agreement says. It is whether the written terms match the borrower’s account and understanding.", ["Verbal assurance", "Complex written terms", "Unnoticed difference"], "02 / The problem"),
    ("Compare all three", "VaadaCheck connects the promise, the document, and the borrower’s understanding.", "The borrower speaks or types. The prototype extracts a small set of loan terms, cites matching PDF text, and asks the borrower to explain a finding.", ["What you were told", "What the PDF says", "What you understand"], "03 / The solution"),
    ("A short, evidence-led flow", "Tell us → upload the agreement → compare → explain a term.", "Findings show the reported value, the extracted document value, and a page reference. Missing evidence stays visible as missing.", ["Promise: fee is zero", "PDF: INR 3,000", "Finding: differs · page 1"], "04 / How it works"),
    ("Three ideas in one workflow", "VaadaGraph structures reported promises. ClauseLens extracts page-level PDF text and OCR evidence. ConsentLoop ties an explanation to the current finding and agreement version.", "VaadaDiff compares agreement revisions and flags changed or additional terms. VaadaGuard keeps uncertain speech values as suggestions until the borrower resolves or skips them.", ["Claim provenance", "Revision evidence", "Teach-back check"], "05 / Product innovation"),
    ("Working prototype · v0.4.0", "Implemented: local Whisper audio transcription, typed fallback, financial ambiguity review, scanned-page OCR, page evidence, revision comparison, and explicit claim confirmation.", "A small synthetic India-English speech check corrected one known “one lock rupees” clip using financial hotwords. A generated scan recovered all five expected lines. These are functional checks, not representative accuracy studies.", ["Local core", "No AI key", "Human mic check pending"], "06 / Current build"),
    ("Start with personal-loan borrowers", "Initial users are people comparing a personal-loan offer with a written agreement, especially when they prefer spoken help.", "The user focus is a product hypothesis. Market size and partner demand have not been researched or validated for this prototype.", ["Borrowers", "Financial-literacy facilitators", "Consumer-support groups"], "07 / Who it serves"),
    ("Local core, clear limits", "The Compose app uses local PDF/OCR processing and local Whisper inference. Recorded audio is sent to the local API; core comparison does not call a cloud AI provider.", "Compose binds to loopback by default. Browser voice playback depends on device voices. This prototype has no account authentication and is not suitable for public multi-user hosting.", ["Docker Compose", "No API key", "Manual acceptance pending"], "08 / Dependencies and resilience"),
    ("Pilot carefully. Measure understanding.", "A next step is a supervised usability pilot with fictional or consented documents, testing whether borrowers can locate a changed term and describe it accurately.", "No organization has partnered with this project. Suggested measures: successful term location, correct teach-back, accessibility barriers, and unresolved questions escalated to a qualified person.", ["Test with users", "Measure comprehension", "Do not replace professional advice"], "09 / Launch and impact"),
]

def add_text(page, text, rect, size, color=INK, font="helv", align=0, lineheight=1.2):
    page.insert_textbox(fitz.Rect(*rect), text, fontsize=size, color=color,
                        fontname=font, align=align, lineheight=lineheight)

doc = fitz.open()
for idx, (title, lead, body, items, eyebrow) in enumerate(slides):
    page = doc.new_page(width=W, height=H)
    page.draw_rect(page.rect, color=BG, fill=BG)
    page.draw_rect(fitz.Rect(0, 0, 17, H), color=GREEN, fill=GREEN)
    page.draw_circle(fitz.Point(855, 98), 58, color=MINT, fill=MINT)
    add_text(page, eyebrow, (62, 48, 480, 70), 11, GREEN, "hebo")
    add_text(page, title, (62, 101, 800, 178), 34 if idx else 42, INK, "hebo", lineheight=1.08)
    add_text(page, lead, (62, 191, 800, 272), 19, GREEN, "hebo", lineheight=1.25)
    add_text(page, body, (62, 287, 790, 368), 14, MUTED, "helv", lineheight=1.4)
    if idx == 0:
        page.draw_rect(fitz.Rect(62, 382, 895, 474), color=WHITE, fill=WHITE)
        positions = [78, 360, 642]
        for i, item in enumerate(items):
            add_text(page, f"0{i+1}", (positions[i], 408, positions[i]+32, 432), 11, GREEN, "hebo")
            add_text(page, item, (positions[i], 441, positions[i]+230, 466), 16, INK, "hebo")
    else:
        page.draw_rect(fitz.Rect(62, 384, 895, 476), color=WHITE, fill=WHITE)
        step = 820 / len(items)
        for i, item in enumerate(items):
            x = 78 + i * step
            page.draw_circle(fitz.Point(x+10, 413), 10, color=MINT, fill=MINT)
            add_text(page, str(i+1), (x+5, 408, x+16, 420), 9, GREEN, "hebo", 1)
            add_text(page, item, (x+28, 402, x+step-12, 459), 12, INK, "hebo", lineheight=1.2)
    add_text(page, "VAADACHECK X  ·  Prototype pitch  ·  28 Nov 2026", (62, 504, 650, 521), 9, MUTED)
    add_text(page, f"{idx+1:02d} / {len(slides):02d}", (824, 504, 895, 521), 9, GREEN, "hebo", 2)

doc.set_metadata({"title": "VaadaCheck X — Prototype Pitch", "author": "VaadaCheck X", "subject": "Evidence-conscious hackathon prototype overview"})
doc.save(OUT, garbage=4, deflate=True)
print(OUT)
