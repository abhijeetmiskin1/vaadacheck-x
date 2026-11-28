# VaadaCheck X

**Hear it. Understand it. Then agree.**

VaadaCheck X is a local-first prototype for comparing a person's report of a financial promise with written loan terms, source evidence, and an understanding check. The current VoiceGuide 2.1 evaluation candidate is at `http://127.0.0.1:13004`; its frontend source checkpoint is `e0728a1e259644b9c083229285a4c3e98fd4174e`, with a separately versioned API reported in the acceptance report. It preserves the speech engine's raw transcript, flags a possible consequential amount ambiguity for review, and requires explicit confirmation of claim values before comparison. A reported promise is the user's account, not independent proof of what an agent said.

This is a prototype, not legal or financial advice. It is designed for one local user and is not suitable for public or multi-user hosting.

## Start

Requirements: Docker Desktop or Docker Engine with the Compose plugin.

```sh
docker compose up --build
```

Open [http://localhost:3000](http://localhost:3000). The default port binds to loopback. No API key or existing `.env` file is required. The API image includes the pinned CPU Whisper model and Tesseract OCR; the first clean build downloads the speech model and may take several minutes. Stop containers with `Ctrl+C` or `docker compose stop`. Saved case data remains in the named SQLite volume. Do not remove the volume unless you intend to permanently erase saved cases and documents.

## Try the workflow

1. Start with “Start voice conversation” to hear the selected device-local browser voice, then tap “Tap to respond” to start a microphone turn. You can also type instead. Browser playback events do not prove that a person heard the voice; use the explicit speaker test and confirm audibility yourself.
2. Review each extracted term. If ASR reports “one lock rupees,” VaadaCheck keeps that raw wording, shows “one lakh rupees” only as a suggestion, and leaves the amount unconfirmed until you resolve or skip it.
3. Use “Take agreement photos” for camera capture after the browser asks for permission, or upload one of the fictional agreements in `fixtures/`. Compare only promises you confirmed.
4. Inspect the cited page text and extraction method. Scanned pages use local OCR.
5. Start an understanding check, explain the term, and review the feedback. A correct answer does not clear a document contradiction.
6. Use the finding's page link to locate extracted page text or open the original document. Upload the V2 fixture to compare revisions.
7. Copy the case summary or download a plain-text receipt. Save a case only if you want it retained in the local SQLite volume.

The repository includes fictional agreements at `fixtures/fictional-loan-agreement-v1.pdf`, `fixtures/fictional-loan-agreement-v2.pdf`, and the two-page camera/OCR fixture `fixtures/fictional-camera-agreement-v1.pdf`. The camera fixture is a generated selectable-text PDF for print/display during owner-led physical camera acceptance; it is not evidence of a real camera test.

## RC2 browser screenshot

The screenshot below was captured from the isolated RC2 browser after uploading the fictional V1 and V2 agreements. It shows the fee resolution, unchanged mandatory insurance, and new INR 500 administration fee with page evidence.

![VaadaCheck X RC2 revision findings](submission/screenshots/rc2-agreement-revision.png)

## What is implemented

- Local multilingual faster-whisper tiny transcription with financial vocabulary hotwords and a typed fallback.
- Optional device-local browser speech output with explicit playback states, replay, timeout recovery, and a text fallback. Voice availability is not the same as confirmed audibility.
- Raw transcript provenance, candidate interpretation, correction history, revision-bound claim confirmation, and explicit skip behavior.
- Local pypdfium2 PDF text extraction and Tesseract OCR for English and Hindi pages and images, with page evidence and OCR quality metadata.
- Temporary cases expire after four hours without activity and are also cleared when the API restarts. Saved cases remain in SQLite until deleted.
- Case-scoped original-document preview, page-level evidence navigation, clipboard copy, and plain-text receipt download.
- Deterministic financial term normalization and source-grounded comparison for the supported terms.
- Teach-back checks tied to the current agreement version, including stale-check rejection.
- VoiceAction can locate and read a matching page-level finding; original-document navigation is also available from each finding.
- Source commit and build fingerprint are available in the device-readiness panel and API health response.

## Limits and acceptance

The parser supports a bounded set of English, Hindi, and Hinglish terms; it may abstain or misclassify unsupported phrasing. ASR and OCR can be wrong, and the user must inspect the raw transcript, claim values, and cited clauses. The synthetic speech and scanned-page checks in `verification/acceptance-report.md` are small engineering checks, not representative accuracy studies. Real human microphone acceptance, device-specific Hindi playback, mobile hardware acceptance, and a screen-reader review must be completed on the intended presentation device before making those claims.

Browser recording requests microphone access only after the user activates “Tap to respond” or another microphone control. Recorded audio is sent to this app's local API for offline transcription. Browser text-to-speech selects only voices the browser marks as device-local; no browser voice is bundled in the API image.

Human microphone, spoken confirmation/correction, teach-back, physical camera capture, media indicator cleanup, final-build English audibility, full keyboard and screen-reader acceptance remain pending. The UI, transcription, timeout, and upload fallbacks do not substitute for these owner checks. See [the current release closure report](verification/final-release-closure.md) before making claims about acceptance or distribution.

The API has no account authentication or multi-user isolation. Compose binds the web port to loopback by default; do not expose it to a LAN or public network. Temporary case data exists in process memory until deletion, four hours of inactivity, or API restart. Saved cases and uploaded document blobs are stored in the local named volume until deleted. Core verification does not call a cloud AI provider. The API image is built without the test runner or pip installer; use the separate `test` build target for backend checks.

## Checks

```sh
docker build --target test -t vaadacheck-x-api-tests:local backend
docker run --rm --mount type=bind,src="$PWD/fixtures",dst=/fixtures,readonly -e VAADACHECK_DB_PATH=/tmp/vaadacheck-tests.sqlite3 vaadacheck-x-api-tests:local
cd frontend && npm ci && npm run build
```

See [verification/acceptance-report.md](verification/acceptance-report.md) for the actual candidate results and remaining manual gates.
