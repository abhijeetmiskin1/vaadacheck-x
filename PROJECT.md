# VaadaCheck X project record

Version: 0.1.0 · Status: prototype

## Architecture

- React, TypeScript, Vite and Nginx UI on port 3000.
- Vite 6.4.6, React 18.3.1, TypeScript 5.7.2.
- FastAPI and PyMuPDF API on port 8000 behind Nginx.
- In-memory document store; local deterministic claim extraction and comparison.
- Browser Web Speech API for optional voice recognition; no bundled speech model.

## Implemented

- Typed and microphone transcript input.
- Local claim extraction for a narrow English/Hinglish loan vocabulary.
- Text PDF extraction, page evidence and document hashing.
- Numeric processing fee and interest checks; explicit insurance status checks.
- Heuristic teach-back prompt and spoken summary.
- Docker Compose startup and API health endpoint.
- Fictional V1/V2 text-PDF fixtures and a nine-slide pitch deck PDF.

## Decisions

- Start with deterministic rules and visible source evidence, abstaining when a
  matching term cannot be found.
- Use browser speech recognition to avoid a large bundled model in the first
  prototype. This does not satisfy offline/key-free voice acceptance.
- Keep all uploaded files in process memory; no database or public hosting in
  this milestone.

## Open issues and acceptance

- OCR and image input: DEFERRED.
- Voice correction of individual claims: DEFERRED.
- Persistent cases and document revision diff: DEFERRED.
- Consent assessment quality: PARTIALLY_VERIFIED; heuristic only.
- Public multi-user isolation: BLOCKED; no hosted deployment.
- Real microphone acceptance: EXTERNAL_PREREQUISITE.
- Docker acceptance: pending local Docker availability.
- Submission deck PDF and demo recording: pending.
