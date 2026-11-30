# Final Demo Script — 170 Seconds Target (180s Hard Limit)

Use the isolated corrected candidate and fictional agreements in `fixtures/`. Start in a fresh temporary case, grant microphone permission yourself, and verify **Microphone check** before recording.

- **0:00–0:15 — Problem:** *"Millions of borrowers agree to loans based on verbal promises—like zero processing fee or optional insurance—before seeing dense English agreements. VaadaCheck X lets you hear it, understand it, then agree."*
- **0:15–0:40 — Natural Voice Conversation & Promises:** Click **Start voice conversation**, then tap the mic and speak naturally:
  1. *"Hello, I need help with my loan agreement."* (show natural contextual guidance + audible reply).
  2. *"My agent promised me one lakh rupees."* → *"He said there is no processing fee."*
  Show that only evidence-supported terms appear, with explicit confirmation required before comparison.
- **0:40–1:05 — Written V1 (OCR / PDF):** Upload `submission/fictional-ocr-upload-v1.pdf` (or capture via camera if hardware-verified). Show the local OCR extraction, **INR 3,000 processing fee** contradiction, and **mandatory insurance** cited to exact page text.
- **1:05–1:35 — ConsentLoop Understanding Check:** Start an understanding check. Answer *"zero rupees"* first (`MISUNDERSTOOD`), then answer *"three thousand rupees"* (`UNDERSTOOD`), showing that understanding does not clear the written contradiction.
- **1:35–2:05 — Revised Agreement V2:** Upload `fixtures/fictional-loan-agreement-v2.pdf`. Show the processing fee discrepancy resolved to **INR 0**, mandatory insurance still flagged, and the new **INR 500 administration fee** surfaced.
- **2:05–2:30 — Clarification & Receipt:** Ask *"What should I ask the agent now?"* and download the plain-text verification receipt.
- **2:30–2:50 — Local-First Privacy & Honest Limits:** *"Everything—speech transcription, OCR, and deterministic comparison—runs locally without cloud AI keys. Transcripts remain editable when speech is unclear, and the citizen stays in control."*

Verify duration before uploading:
```sh
ffprobe -v error -show_entries format=duration -of default=nw=1:nk=1 "$DEMO_VIDEO"
```
