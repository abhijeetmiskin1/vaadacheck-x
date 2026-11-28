# VaadaCheck X project record

Version: 1.0.0-rc.2 · Status: isolated release candidate; not submission-ready

## Architecture

- React, TypeScript, Vite and Nginx UI on port 3000.
- FastAPI API behind Nginx, with pypdfium2 PDF extraction and local Tesseract OCR.
- SQLite persistence for explicitly saved cases; temporary cases are held in
  API memory. Docker Compose mounts the database and uploaded document blobs in
  a local named volume.
- Pinned multilingual faster-whisper tiny model, CPU int8 inference, provisioned
  in the API image. Speech is recorded in the browser and sent to the local API.
- Deterministic claim, evidence, teach-back, and revision comparison modules.

## Implemented

- Claim extraction, correction history, review, and confirmation.
- PDF/image upload, OCR fallback, document hashing, page-level evidence.
- Temporary and saved case workflows, reopen, and cascade deletion.
- Finding verification against selected written terms.
- Contextual teach-back question and answer evaluation. Understanding does not
  change agreement or verification status.
- Document revision lineage, changes, additional-term identification, and
  invalidation of checks tied to changed terms.
- Runtime capability reporting for storage, local OCR, PDF extraction, offline
  speech recognition, and unsupported optional provider paths.
- Build fingerprint and optional source-commit identity exposed by the API.
- Temporary in-memory cases expire after four hours of inactivity.
- Original-document endpoint scoped to its owning case, page-level finding
  navigation, clipboard copy, and plain-text receipt download.
- Financial concept and amount normalization with source provenance, conditional
  wording, ASR ambiguity suggestions, revision-bound correction, and explicit
  user confirmation before comparison.
- Voice controls for spoken claims, answers, evidence navigation, and read-aloud
  clarification summaries.
- Fictional V1/V2 document fixtures and key-free Docker startup.

## Limits and acceptance

See [verification/acceptance-report.md](verification/acceptance-report.md) for
checks and remaining manual acceptance items. The application is not designed
for public multi-user hosting and does not provide legal or financial advice.
