# VaadaCheck X

**Hear it. Understand it. Then agree.**

VaadaCheck X v0.4.0 is a local-first prototype for comparing a person's report of a financial promise with written loan terms, source evidence, and an understanding check. It preserves the speech engine's raw transcript, flags a possible consequential amount ambiguity for review, and requires explicit confirmation of claim values before comparison. A reported promise is the user's account, not independent proof of what an agent said.

This is a prototype, not legal or financial advice. It is designed for one local user and is not suitable for public or multi-user hosting.

## Start

Requirements: Docker Desktop or Docker Engine with the Compose plugin.

```sh
docker compose up --build
```

Open [http://localhost:3000](http://localhost:3000). The default port binds to loopback. No API key or existing `.env` file is required. The API image includes the pinned CPU Whisper model and Tesseract OCR; the first clean build downloads the speech model and may take several minutes. Stop containers with `Ctrl+C` or `docker compose stop`. Saved case data remains in the named SQLite volume. Do not remove the volume unless you intend to permanently erase saved cases and documents.

## Try the workflow

1. Type or record a fictional promise, such as “Loan amount one lakh rupees, processing fee zero, insurance optional.”
2. Review each extracted term. If ASR reports “one lock rupees,” VaadaCheck keeps that raw wording, shows “one lakh rupees” only as a suggestion, and leaves the amount unconfirmed until you resolve or skip it.
3. Upload one of the fictional agreements in `fixtures/`, then compare only the promises you confirmed.
4. Inspect the cited page text and extraction method. Scanned pages use local OCR.
5. Start an understanding check, explain the term, and review the feedback. A correct answer does not clear a document contradiction.
6. Upload the V2 fixture to compare revisions. Save a case to retain it across API restarts; temporary cases remain in memory until deletion or restart.

The repository includes fictional agreements at `fixtures/fictional-loan-agreement-v1.pdf` and `fixtures/fictional-loan-agreement-v2.pdf`.

## What is implemented

- Local multilingual faster-whisper tiny transcription with financial vocabulary hotwords and a typed fallback.
- Raw transcript provenance, candidate interpretation, correction history, revision-bound claim confirmation, and explicit skip behavior.
- Local PDF text extraction and Tesseract OCR for English and Hindi pages and images, with page evidence and OCR quality metadata.
- Temporary and saved cases, SQLite persistence, deletion, document hashes, and revision lineage.
- Deterministic financial term normalization and source-grounded comparison for the supported terms.
- Teach-back checks tied to the current agreement version, including stale-check rejection.
- Spoken evidence navigation, questions to ask, and browser speech playback when available.

## Limits and acceptance

The parser supports a bounded set of English, Hindi, and Hinglish terms; it may abstain or misclassify unsupported phrasing. ASR and OCR can be wrong, and the user must inspect the raw transcript, claim values, and cited clauses. The synthetic speech and scanned-page checks in `verification/acceptance-report.md` are small engineering checks, not representative accuracy studies. Real human microphone acceptance, device-specific Hindi playback, mobile hardware acceptance, and a screen-reader review must be completed on the intended presentation device before making those claims.

Browser recording requests microphone access only after the user presses the record button. Recorded audio is sent to this app's local API for offline transcription. Browser text-to-speech may use voices provided by the browser or operating system.

The API has no account authentication or multi-user isolation. Compose binds the web port to loopback by default; do not expose it to a LAN or public network. Temporary case data exists in process memory until deletion or API restart. Saved cases and uploaded document blobs are stored in the local named volume until deleted. Core verification does not call a cloud AI provider.

## Checks

```sh
docker compose run --rm api pytest -q
cd frontend && npm ci && npm run build
```

See [verification/acceptance-report.md](verification/acceptance-report.md) for the actual candidate results and remaining manual gates.
