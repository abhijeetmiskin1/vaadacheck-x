# Acceptance report

Date: 2026-11-28 (Asia/Kolkata) · Candidate: 0.4.0 · Engine: 0.4.0-core-rules

## Source and running services

- Base Git commit: `7937d5422c089c48314f48795b7c98e1f924ed91` (`v0.1.0`). The v0.3 and v0.4 work is present as an uncommitted working tree; no new release commit or Git remote was created.
- Candidate acceptance target: `http://127.0.0.1:13002` in isolated Compose project `vaadacheck-v04`.
- The standard Compose service was rebuilt from this source for `http://localhost:3000`. `/api/health` reports app `0.4.0`, engine `0.4.0-core-rules`, and storage `ready`; the web port is bound to `127.0.0.1:3000`.
- Both Compose projects use separate named volumes. The pre-existing `vaadacheck-x` volume was not deleted or pruned.

## Builds and automated checks

- Candidate Docker API and web images built. Frontend `npm run build` passed for package version 0.4.0.
- Full candidate API suite: **59 passed**, with five native PyMuPDF/Whisper deprecation warnings.
- `git diff --check` passed after the implementation edits.
- Candidate `/api/health` reported app `0.4.0`, engine `0.4.0-core-rules`, and storage `ready`.
- Candidate capabilities reported local PDF text extraction, English/Hindi OCR, English/Hindi CPU ASR, and SQLite storage available; no local TTS, LLM, or cloud provider configured.

## Financial speech integrity

- A locally synthesized Samantha voice clip reading “one lock rupees” transcribed through the candidate `/api/voice/transcribe` endpoint as **“1 lakh rupees,”** language `en`, language probability `0.894`, `offline=true`, duration `1.2s`.
- A separate synthesized “six month lock in period” clip returned “the loan has a six month lock in period,” language probability `0.99`. This checks that the financial hotwords did not turn this lock-in example into a lakh amount.
- These are two synthetic clips on one device voice. They are not human Hindi/Hinglish acceptance, a representative accuracy benchmark, or a statistical score.
- Unit/API regressions cover raw ASR transcript provenance, a “lock”/“lakh” candidate that remains unconfirmed, correction bound to claim revisions, stale update/confirmation rejection, skipped claims excluded from verification, a false principal in a lock-in phrase, 12.5% rate preservation, optional/not-mandatory insurance, later-deducted fee amount, and nearest-amount charge parsing.

## OCR and financial evidence

- One generated one-page image-only PDF with five expected text lines was uploaded through the local API. OCR returned all five lines, method `ocr`, page quality `0.956`, and word/line evidence coordinates.
- For a confirmed synthetic zero-fee report, the scanned clause showing INR 3,000 produced a `CONTRADICTED` result with page 1 OCR evidence and coordinates. This is a single fixture check, not a general OCR accuracy claim.

## Browser and API workflow

- The candidate browser rendered the 0.4.0 interface. Typed test values were extracted and displayed correctly: principal INR 100,000, processing fee INR 0, optional insurance, and interest rate 12.5%. The user confirmation action updated the displayed claims to “confirmed by you.”
- The isolated API workflow completed with fictional V1/V2 PDFs: principal matched; INR 3,000 processing fee contradicted the reported zero fee; teach-back returned `UNDERSTOOD` while `finding_resolved` remained false; V2 revision analysis marked the fee `RESOLVED` and detected an additional administration fee; submitting the previous teach-back check against the new version returned HTTP 409. The temporary test case was deleted after the check.
- A browser upload dialog was not completed in the in-app browser during this pass. Document upload and the full comparison/revision sequence were verified through the local API and focused tests.
- Human browser microphone acceptance is **pending user action** on the handed-off candidate tab. Do not claim this P0 gate complete until the user grants microphone permission and records the provided synthetic phrase.
- Voice navigation, browser speech playback, keyboard-only navigation, screen-reader behavior, mobile viewport, and physical-device behavior have not yet received full human acceptance.

## Privacy, security, and deployment

- Default Compose web binding is `127.0.0.1:3000`. The application has no authentication, accounts, or multi-user isolation; do not expose it to a LAN or public network.
- Document reads/deletes are case-scoped, and temporary document deletion validates ownership. Temporary cases live in process memory until deletion or API restart. Saved data persists in the named SQLite volume until the user deletes it.
- Core comparison does not call an external AI provider. Browser microphone audio is submitted to the local API for offline transcription and the request buffer is discarded after processing. Browser playback depends on browser/OS voices.
- No existing `.env` file or API key was needed. Docker Compose candidate startup succeeded with the repository `.env.example` only.
- The prompt-like text filter is narrow and is not a general prompt-injection defense. Local-only deployment is an important boundary.
- `DEPENDENCIES.md` is a preliminary direct-dependency inventory. PyMuPDF's AGPL-3.0/commercial licensing choice and the full transitive license inventory need review before public distribution. See the official [PyMuPDF licensing page](https://pymupdf.readthedocs.io/en/latest/about.html).

## Competition artifacts and status

- README, project record, acceptance report, dependency notice, demo script, checklist, and nine-page pitch deck were updated to describe v0.4.0 and its measured limits.
- No public GitHub remote is configured, no public files were uploaded, and no competition entry was submitted.
- No three-minute demonstration video has been recorded. The demo script requires rehearsal on the target device and a completed microphone acceptance check.
- Remaining external requirements: human Hindi/Hinglish mic check; screen-reader/keyboard and target-device mobile acceptance; full license review; public repository review/remote creation if desired; competition-dashboard review; demo recording; user approval before any public upload or submission.

## Release readiness

The 0.4.0 local candidate is built and the focused backend, synthetic ASR, OCR, browser text-entry/confirmation, and API workflow checks above passed. It is **not submission-ready yet** because the human microphone check, accessibility/mobile acceptance, complete browser upload flow, licensing review, target-device rehearsal, and demo recording remain open. No submission was made.
