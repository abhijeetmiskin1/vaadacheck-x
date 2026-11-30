# VaadaCheck X

**Hear it. Understand it. Then agree.**

VaadaCheck X helps a borrower compare reported loan promises with written terms and check what they understood. The current VoiceGuide 2.1 evaluation runs on [port 13005](http://127.0.0.1:13005). Its source and image identities are recorded in the [release audit](verification/sol-audit.md).

VaadaCheck is a single-user prototype for local evaluation. It does not provide legal or financial advice.

## Start

Requirements: Docker Desktop or Docker Engine with the Compose plugin.

```sh
docker compose up --build
```

Open [http://localhost:3000](http://localhost:3000). The default port binds to loopback. No API key or existing `.env` file is required. The API image includes the pinned CPU Whisper model and Tesseract OCR; the first clean build downloads the speech model and may take several minutes. Stop containers with `Ctrl+C` or `docker compose stop`. Saved case data remains in the named SQLite volume. Do not remove the volume unless you intend to permanently erase saved cases and documents.

## Run offline after provisioning

Use the [offline setup and verification guide](verification/offline-edition.md)
to provision the Docker images, start the isolated containers without building
or pulling, and connect your browser through the local relay on port 13015.
Python 3 on the host runs the relay using the local Docker CLI. Choose an
installed Hindi or English voice for spoken replies. Text remains available
when your device has no matching local voice.

## Try the workflow

1. Start with “Start voice conversation” to hear the selected device-local browser voice, then tap “Tap to respond” to start a microphone turn. You can also type instead. Browser playback events do not prove that a person heard the voice; use the explicit speaker test and confirm audibility yourself.
2. Say “that’s all” or “bas itna hi” to review the claims. Confirm the values after inspecting them. If ASR reports “one lock rupees,” VaadaCheck keeps that raw wording, shows “one lakh rupees” only as a suggestion, and leaves the amount unconfirmed until you resolve or skip it.
3. Use “Take agreement photos” for camera capture after the browser asks for permission, or upload one of the fictional agreements in `fixtures/`. Compare only promises you confirmed.
4. Inspect the cited page text and extraction method. Scanned pages use local OCR.
5. Start an understanding check, explain the term, and review the feedback. A correct answer does not clear a document contradiction.
6. Use the finding's page link to locate extracted page text or open the original document. Upload the V2 fixture to compare revisions.
7. Copy the case summary or download a plain-text receipt. Save a case only if you want it retained in the local SQLite volume.

The repository includes fictional agreements at `fixtures/fictional-loan-agreement-v1.pdf`, `fixtures/fictional-loan-agreement-v2.pdf`, and the two-page camera/OCR fixture `fixtures/fictional-camera-agreement-v1.pdf`. The camera fixture is a generated selectable-text PDF for print/display during owner-led physical camera acceptance; it is not evidence of a real camera test.

## Current candidate

The browser screenshot shows the revised fictional agreement, the processing fee resolution, and the remaining insurance and administration terms.

![VaadaCheck X current agreement revision](submission/screenshots/voiceguide-revision.png)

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

Human microphone, spoken confirmation and correction, spoken teach-back, physical camera capture, audible output and screen-reader acceptance still need an owner session. See the [owner acceptance sheet](verification/final-human-acceptance.md) and the [release audit](verification/sol-audit.md) for the verified checks and distribution gates.

The API has no account authentication or multi-user isolation. Compose binds the web port to loopback by default; do not expose it to a LAN or public network. Temporary case data exists in process memory until deletion, four hours of inactivity, or API restart. Saved cases and uploaded document blobs are stored in the local named volume until deleted. Core verification does not call a cloud AI provider. The API image is built without the test runner or pip installer; use the separate `test` build target for backend checks.

## Checks

```sh
docker build --target test -t vaadacheck-x-api-tests:local backend
docker run --rm --mount type=bind,src="$PWD/fixtures",dst=/fixtures,readonly -e VAADACHECK_DB_PATH=/tmp/vaadacheck-tests.sqlite3 vaadacheck-x-api-tests:local
cd frontend && npm ci && npm run build
node --experimental-strip-types --test tests/*.test.mjs
```

The [release audit](verification/sol-audit.md) records the tested runtime and sample sizes.
