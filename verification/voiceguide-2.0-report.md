# VoiceGuide 2.0 implementation and acceptance report

Date: 2026-11-28 (Asia/Kolkata)

Candidate: `http://127.0.0.1:13004`

Source checkpoint: `e277d9f9b07454ea333664353400a789a43cc695`
Release state: local evaluation candidate; human hardware acceptance and security/licensing clearance remain open.

## Implementation

- The conversation controller remains rule-based and case-grounded. It recognizes a limited Hindi, Hinglish, and English scope, asks the citizen to review extracted values, handles incremental terms, supports a “that’s all” review turn, requests camera or upload, explains selected evidence, reports revisions, and provides a limitation response for loan-approval, fraud, and legal-validity questions. It does not use a generative model.
- Separate financial terms reported in successive turns are merged by category in the UI while the existing `/api/promises` service stores each term in the same case. Any changed/new term invalidates prior confirmation and comparison, then requires a fresh review and confirmation.
- Tap-to-speak is the only microphone mode. Microphone access begins on a button press; recording has a 60-second limit, stops tracks after the turn, cancels playback before capture, and ignores results from an earlier case epoch. No always-listening or automatic next-turn recording is implemented.
- Browser speech synthesis selects only voices marked `localService`; the UI shows speaking only after the browser start event and keeps the written reply available on failure. Speech output remains browser/OS dependent. No local TTS engine is bundled.
- Camera access remains a separate user tap. The capture panel is open in the candidate at **Start camera**; no permission was requested or granted. Page ordering, retake/replace controls, advisory image checks, and multi-page PDF assembly remain available.
- PyAV was retained. It is directly used in `backend/voice.py`, and the installed faster-whisper encoded-audio path also decodes through PyAV. A PCM/NumPy alternative is only a hypothesis; changing browser MIME type alone would not remove PyAV. See the updated dependency facts in `verification/security/rc3-licensing-facts.md`.

## Verification performed

- `cd frontend && npm run build`: passed after the final source change. Docker rebuilt and recreated only the isolated candidate web service.
- `git diff --check`: passed.
- Rule-classifier smoke checks: 10 passed for incremental loan/fee/insurance language, “that’s all”, unsupported approval/fraud questions, camera, clarification, new paper/revision, and asking what to ask the agent.
- Live typed browser workflow on the isolated candidate used fictional claims. Loan amount, processing fee, and insurance were reported over three turns and remained together; “that’s all” produced a summary of the displayed values; an explicit “Haan” confirmed them; a later interest-rate turn preserved the earlier claims and reopened review. This interactive workflow ran before the final TTS-status/clarification wording adjustment; those final changes passed the frontend build and intent smoke checks.
- Directive 08’s earlier isolated browser run used fictional documents: local OCR extracted two pages in order, the fee discrepancy remained, and insurance stayed uncertain when the new page layout did not support a confident value. This did not use a physical camera.
- The candidate showed a browser Hindi voice as ready, but playback did not complete reliably in this browser session. The application displayed the text fallback. Hindi pronunciation, rupee/percentage pronunciation, and completed playback events are not accepted.
- Focused UI inspection showed accessible names for the main conversation, microphone, camera, and capture controls. No complete keyboard journey, VoiceOver/screen-reader pass, or responsive regression at the prior width matrix was performed for this final conversation UI.
- A host `python3 -m pytest` attempt could not run because pytest is not installed in the host Python. Backend code was not changed. The earlier RC2 report records 63 passing backend tests; that historical result is not a test of this VoiceGuide checkpoint.

## Candidate and preservation

- Frontend source checkpoint: `e277d9f9b07454ea333664353400a789a43cc695`.
- Candidate version displayed by the API: `1.0.0-rc.3-voiceguide`.
- Isolated web image: `sha256:bbc9bf176487fbf3bd06f840f0037f97b7d5d3c5b07c48f8c6a4464f3bb35433`.
- Isolated API image: `sha256:b906e9ffcc8b5d966ccf78498d872c065451d6dea7b2c6a95b36e78fbab2ca02`, configured with source commit `1cc60d505d039664591c723bced75f9c877280e7`. The API image was not rebuilt; no backend source changes were made. The running candidate is therefore the committed frontend over that existing API image.
- Production `http://localhost:3000`, RC2 `http://127.0.0.1:13003`, and the VoiceGuide candidate each returned HTTP 200 after the isolated rebuild. Production and RC2 were not restarted or changed.
- The VoiceGuide source files were committed in the checkpoint above. Existing RC3 recovery, SBOM, submission, security, and licensing changes remain unstaged in the working tree; they were not swept into this commit.
- No public deployment, promotion, external document upload, or submission was performed.

## Acceptance still open

- Human microphone use, live speech transcription, spoken confirmation/correction/teach-back, actual TTS completion and quality, and permission-denied recovery.
- Physical camera permission, preview, capture, printed-document OCR, two-page hardware workflow, and camera-track cleanup. The user should open the candidate directly and grant camera/microphone permission personally. The browser is left on the camera panel without starting the camera.
- Targeted recapture of one unclear clause while retaining all other pages, real-time glare/rotation/crop guidance, and image-vs-extraction quality separation beyond current advisory checks.
- Full keyboard/screen-reader and final responsive checks for the updated layout; consolidated human measurements and the under-three-minute demonstration.
- Security remains `BLOCKED_EXTERNAL_PERMISSION_PROFILE`; no restricted scan was started or retried. Four package-level advisory findings remain unresolved as recorded in the existing RC3 triage.
- PyAV/FFmpeg/x264/x265 distribution terms, PDFium/native/model notice scope, historical PyMuPDF publication scope, and Git identity/publication review remain unresolved. The API image must not be publicly distributed until those decisions close.

## Human acceptance sequence

At `http://127.0.0.1:13004`, start a fresh temporary case; tap the microphone for each turn and personally grant or deny the browser prompt; report a fictional promise in Hindi/Hinglish; review and confirm; tap **Start camera** and capture a fictional two-page agreement; inspect OCR and findings; ask for the fee evidence; answer the understanding question incorrectly and then correctly; upload/capture a revised agreement; ask what changed and what to clarify. Record actual microphone, camera, voice playback, OCR, latency, and touch-count results. Do not treat typed interaction as microphone acceptance.
