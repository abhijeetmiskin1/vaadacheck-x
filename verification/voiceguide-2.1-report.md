# VoiceGuide 2.1 implementation and acceptance

Date: 2026-11-28

## Outcome

Implemented and checkpointed the VoiceGuide speech lifecycle repair in commits `926e3f0b0a7dc7cc01b14c5e3ccb5cc95791d706`, `334ff231ba438b2bb27a3966f758d7656f20d4c5`, and `f963b6ec47efd7cd3f8c58409dbc10ba7762df76`. The last commit is the final source checkpoint. The existing unstaged recovery, security, licensing, SBOM and submission files were preserved and not staged.

The isolated candidate remains at `http://127.0.0.1:13004`. Its web image is `sha256:3987f06fad7c410cbb4b1968c5daa45832379bbb887572717dfcbd1094620e51`, with image version label `1.0.0-rc.3-voiceguide-2.1` and source revision `f963b6ec47efd7cd3f8c58409dbc10ba7762df76`. The API image remains `sha256:b906e9ffcc8b5d966ccf78498d872c065451d6dea7b2c6a95b36e78fbab2ca02`; `/api/capabilities` reports API source `1cc60d505d039664591c723bced75f9c877280e7`, app version `1.0.0-rc.3-voiceguide`, and build ID `sha256:27f34dfd6fef49967d197455a9604ba19b68afc9a8a1d5134b8451848dc14ae4`. The unchanged API is compatible with the web changes in the verified candidate. The in-page version badge is API-reported and therefore still displays the API version, not the web image label.

## TTS defect and repair

The reproduced product defect was a startup greeting sent to browser speech synthesis automatically when a temporary case appeared, while the readiness panel treated the presence of a local Hindi voice as if playback were usable. In the observed failure, playback stopped and the page only showed a generic fallback message. The exact underlying browser error code was not available in that reproduction, so the platform-level cause remains unknown; the app-level defect was autoplay plus a readiness signal that did not mean playback had started or finished.

The greeting now appears as text without autoplay. One controller owns utterance creation, local voice choice, cancellation, replay context and bounded start/end timeouts. Its explicit states are `VOICE_AVAILABLE`, `PLAYBACK_REQUESTED`, `PLAYBACK_STARTED`, `PLAYBACK_COMPLETED`, `PLAYBACK_CANCELLED`, `PLAYBACK_FAILED` and `PLAYBACK_TIMEOUT`. Voice discovery listens for asynchronous `voiceschanged` updates. It selects only `localService` voices and shows their name and language. Case switches and hidden-page transitions cancel active speech. Failure and timeout keep the complete text visible and offer replay/text continuation.

The browser test on the candidate selected `Lekha (hi-IN)` for Hindi and `Rishi (en-IN)` for English. Both explicit test utterances reached `PLAYBACK_COMPLETED` on the pre-timeout-hardening build. On the final exact image, the Hindi utterance again reached `PLAYBACK_COMPLETED`; the English voice selection was verified, but the accessibility tree did not expose a fresh state change on the repeated test. These are browser lifecycle events, not a human confirmation that the output was audible. The page offers the separate “I can hear it” control; nobody reported that result during this run.

Financial speech formatting is generated from the displayed values without changing their visual text. Focused checks cover INR 100000, INR 3000, INR 500, 12.5 percent, and numeric values followed by “rupees”, using Indian lakh/crore scales in Hindi and English. The formatter uses spoken decimal digits for fractional percentages; it does not attempt colloquial forms such as “saade baarah”.

Guided conversation is optional and requires an explicit start. Microphone capture remains tap-to-start, and the next guided turn requires another tap after the answer. Speech completion is not treated as consent or understanding. No mic or camera permission was granted or exercised by the agent.

## Checks

### Frontend and browser

- `npm run test:speech`: 6 passed, covering local-only voice choice, requested/start/completion lifecycle, playback errors, start/end timeout, stale utterance cancellation, and spoken financial formatting.
- `npm run build`: passed with TypeScript and Vite.
- `git diff --check`: passed before the final checkpoint.
- Candidate browser check: Hindi and English speaker tests reached completed status before timeout hardening; the final exact image's Hindi speaker test reached completed status. Voice metadata showed `Lekha (hi-IN)` and `Rishi (en-IN)`. The visible greeting remained text-only on fresh cases.
- Browser identity/version was not captured. No human audibility, microphone, camera, screen-reader, responsive viewport, or keyboard acceptance was performed.

### Backend regression

- Built the Dockerfile's existing `test` target from the current `backend/` checkout as `vaadacheck-x-api-tests:voiceguide-2.1` (image `sha256:68701b0649a91d8f03ea81298ff9a312f034daf2fda1f1904a1b9e96db522612`), then ran the project suite: **63 passed** with `fixtures/` mounted read-only at `/fixtures`.
- The test target defaults to version `1.0.0-rc.2` and source label `unknown`; that label is build metadata, not a claim about the API container. No global pytest installation was made.
- No backend source was changed. The API container stayed healthy and `/api/health` returned `ok`.

## Remaining acceptance and release gates

- **Human mic, spoken confirmation/correction, teach-back and cleanup:** pending. The owner must use the candidate, personally grant microphone access if desired, speak a fictional promise, review the extracted values, correct one, answer the understanding question, stop the conversation, and verify the browser no longer shows active recording.
- **Physical camera, two-page capture, recapture and cleanup:** pending. The owner must personally grant camera access, capture fictional agreement pages, verify page order and processing, then stop/cancel and confirm the camera preview/indicator is off. No camera access was requested at startup.
- **Actual financial workflow and OCR uncertainty:** not re-run in this VoiceGuide 2.1 candidate. Existing VoiceGuide 2.0 results remain as previously documented; they are not claimed as new 2.1 acceptance.
- **Responsive, keyboard and screen-reader acceptance:** pending; no manual accessibility session was performed.
- **Demo recording and screenshots:** not prepared. No synthetic hardware interaction or recording was created.
- **Security:** restricted Deep Scan remains `BLOCKED_EXTERNAL_PERMISSION_PROFILE` and was not retried. Findings CVE-2026-86140, CVE-2026-117610, CVE-2026-118370 and CVE-2026-137992 remain unresolved.
- **Licensing:** PyAV/FFmpeg/x264/x265, historical PyMuPDF distribution, and MIT license scope questions remain unresolved. No release clearance is claimed.
- **Public repository/submission:** not published or submitted. Existing public-release restrictions remain.

## Owner actions

1. In the existing candidate handoff tab, run the displayed speaker test and confirm whether the Hindi voice is actually audible; repeat in English if available.
2. Personally grant mic/camera permissions only when choosing to complete the fictional end-to-end session. Verify capture stops when the session stops.
3. Record the real demo and capture review screenshots only after those human checks; keep within the submission’s three-minute limit.
4. Obtain the required security and licensing decisions before any public distribution or promotion.

Until those actions are complete, physical hardware, full conversation acceptance, demonstration readiness, and release readiness remain pending.
