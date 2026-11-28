# Acceptance report

Date: 2026-11-28 (Asia/Kolkata) · Version: 0.1.0

## Checks

Automated checks: `docker compose run --rm api pytest -q` — **5 passed** in the
Python 3.12 API container. The cases cover mixed-language claim extraction, a
processing-fee contradiction with page evidence, loan amounts after the loan
label, optional insurance language, and missing evidence. This is a five-case
functional check, not a measure of real-world accuracy.

Frontend build: `npm ci && npm run build` — **passed** with TypeScript 5.7.2 and
Vite 6.4.6. `npm audit --audit-level=moderate` reported zero vulnerabilities.

Manual API integration via the running Compose services: **passed**. Health
returned 200; a spoken promise returned four claims; the fictional V1 PDF
uploaded (one extracted page); verification matched principal and interest
rate and contradicted processing fee (INR 3000) and required insurance, each
with page 1 evidence.

## Acceptance gates

- VERIFIED: API health route and Compose startup on this Apple Silicon host.
- VERIFIED: text-based PDF extraction with page and SHA-256 evidence.
- VERIFIED: typed promise entry, React production build, and UI/API integration.
- VERIFIED: narrow deterministic comparison on the automated sample cases and
  one live fictional agreement.
- PARTIALLY_VERIFIED: heuristic teach-back response feedback; no user study or
  response-quality dataset exists.
- EXTERNAL_PREREQUISITE: browser microphone, Hindi speech recognition, and speech
  synthesis must be checked manually on the target presentation device.
- DEFERRED: OCR, offline bundled speech engine, voice claim corrections, case
  persistence, revision comparison, report export, and scan acceptance.
- BLOCKED: safe multi-visitor public hosting; this prototype has no case-level
  authentication or session isolation.
- EXTERNAL_PREREQUISITE: real microphone input was not exercised in this run.
- PENDING: restart persistence, browser-level UI acceptance, mobile layout,
  and revised-agreement comparison.
- VERIFIED: readable nine-slide pitch deck PDF generated from the included
  script. Impact statistics and market sizing are omitted because they have not
  been sourced or validated.

No real user research, performance results, regulatory review, or accuracy
benchmark has been conducted. No public repository or video has been created.
