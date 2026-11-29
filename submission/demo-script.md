# Final demo script — 170 seconds maximum

Use the [final local candidate](http://127.0.0.1:63361/) and fictional agreements in `fixtures/`. Start in a temporary case, grant microphone permission yourself, and rehearse the English promise before recording. Use the upload path unless physical camera acceptance passes. An actual English voice segment is still required for a genuine voice-first walkthrough. [H1–H13 owner sheet](../verification/final-human-acceptance.md)

- **0:00–0:15 — Problem:** A borrower may hear that the loan is INR 1 lakh, the processing fee is zero, and insurance is optional, then receive a dense written agreement.
- **0:15–0:40 — Spoken promise:** Start the English conversation, tap **Tap to respond**, and say “My agent said my loan amount is one lakh rupees, the processing fee is zero, and insurance is optional.” Show the transcript and review all three values before confirming. State that Hindi and Hinglish financial speech can need transcript editing. If you type a correction, show the edit.
- **0:40–1:05 — Written V1:** Use the live camera if physical capture passed. Otherwise upload the [two-page fictional OCR fixture](fictional-ocr-upload-v1.pdf) using the file picker and show the actual OCR result. Point to the INR 3,000 processing fee and mandatory-insurance clause.
- **1:05–1:35 — Check understanding:** Answer “zero processing fee” first. Show MISUNDERSTOOD. Then answer “three thousand rupees.” Show UNDERSTOOD while the fee contradiction remains open.
- **1:35–2:05 — Revised V2:** Upload V2. Show the fee changed to INR 0, mandatory insurance remains, and a new administration fee of INR 500 appears. Explain that only the fee discrepancy resolves.
- **2:05–2:30 — Ask what remains:** Ask “What should I ask the agent now?” Show the remaining insurance issue and the new charge. If you use a typed fallback, keep it visible.
- **2:30–2:50 — Close:** Show the current case receipt. “VaadaCheck independently compares what was reported, what is written, and what the citizen understands. The user remains the decision-maker.”

The script allows 170 seconds and the competition caps the finished file at 180 seconds. The owner recording is pending. Measure the actual export before authorizing the final YouTube upload.

```sh
ffprobe -v error -show_entries format=duration -of default=nw=1:nk=1 "$DEMO_VIDEO"
```
