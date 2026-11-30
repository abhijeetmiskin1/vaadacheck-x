# Submission Metadata (Copy-Ready Draft)

Prepared for the **India Runs on Voice | Wispr Flow × Scaler** Round 2 submission. No external form has been submitted; URLs remain marked pending until owner-authorized publication.

## Form Fields

- **Project Title:** VaadaCheck X
- **Theme / Track:** Everyday access for all
- **Tagline:** Hear it. Understand it. Then agree.
- **Short Description:** A voice-first, local-first financial understanding prototype that compares reported loan promises against written agreements and checks borrower comprehension before agreeing.
- **Problem Statement:** First-time and vernacular borrowers often commit to loans based on verbal assurances (*zero processing fee, optional insurance*) before receiving complex written agreements, discovering hidden charges or mandatory add-ons too late.
- **Solution Description:** VaadaCheck X guides users through a natural voice or text conversation to capture reported promises, extracts page-level evidence from uploaded PDFs or camera photos using local PDFium/Tesseract OCR, surfaces discrepancies and revision changes deterministically, and runs a ConsentLoop teach-back check so users understand terms before agreeing.
- **Target Users:** Everyday personal-loan borrowers, first-time credit applicants, and financial-literacy facilitators supporting vernacular and voice-preferring citizens.
- **Why Voice Is Essential:** Many borrowers can explain what an agent told them aloud in everyday English, Hindi, or Hinglish far more easily than they can fill structured financial forms or parse multi-page legal PDFs.
- **Technical Innovation:** Combines offline CPU `faster-whisper` transcription, non-destructive domain recovery hints, hybrid compositional NLU with strict financial safety boundaries, deterministic `Decimal` term/revision comparison, and ConsentLoop understanding checks in a hardened loopback container stack.
- **Technology Stack:** React, TypeScript, Vite, Nginx, FastAPI, Python 3.12, SQLite, `faster-whisper` (CTranslate2 CPU `int8`), `pypdfium2`, Tesseract OCR (`eng`+`hin`), browser `SpeechSynthesis`, Docker Compose.
- **Wispr Flow Usage:** Wispr Flow was used during development/authoring workflows; the submitted prototype does **not** bundle a Wispr Flow SDK or require judges to install Wispr Flow to run `docker compose up --build`.
- **Impact:** Helps borrowers spot undisclosed fees, mandatory insurance, and agreement changes with exact page citations and plain-text receipts—without sending personal financial documents or audio to external cloud AI providers.
- **Dependency & Cost Resilience:** Core speech recognition, OCR, financial comparison, and teach-back run 100% locally with zero API keys or paid inference. If device TTS voices are unavailable, full text replies and evidence navigation remain functional.
- **Future Launch Plan:** Complete live multi-speaker Hindi/Hinglish ASR benchmarking (`tiny` vs `small`), run supervised pilots with financial-literacy facilitators using consented/fictional agreements, and resolve binary codec/security distribution reviews before any public hosting.
- **Known Limitations:** Single-user local prototype (no multi-user auth); Hindi/Hinglish financial ASR can still require manual transcript review; not legal or financial advice; browser TTS audibility depends on installed device voices.
- **GitHub URL:** *Pending owner authorization & push*
- **YouTube URL:** *Pending owner recording (≤180s) & upload*
- **Pitch PDF:** `submission/final/vaadacheck-x-pitch-deck.pdf` (9 pages, selectable text)
- **Live Product URL:** *Leave blank / optional (local loopback evaluation only)*
