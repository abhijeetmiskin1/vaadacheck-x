# VaadaCheck X offline runtime

VaadaCheck X starts without API keys and runs its core workflow locally after provisioning. The tested offline profile is **Linux ARM64 on Docker Desktop Engine 29.9.2 and Compose 5.6.1**. It isolates both application containers from external routing and uses a local Docker-socket relay to reach the web service. Use fictional agreements for this evaluation.

| Runtime | Provenance |
| --- | --- |
| Offline API | `c2b6ab84768026d4a3eb79c5edecb6dd71d40b5c` · `sha256:f830c6b54e5f478ef29f78ce6c8cbf84ff1963a63a32855634d89d014badf2ef` · 994,505,749 bytes as reported by Docker. |
| Offline web | `3fc23ad961d7945c81377aa47db82be23022ed69` · `sha256:1b8a909cff1de1d98921ad33559237fe5cac43835d9e95a3c12251adac190caa` · 30,711,930 bytes as reported by Docker. |
| Preserved previous candidate | Port 13005 still serves web `75773ee` and API `cbf48a5`. |

The API and web roots remain read-only with zero effective Linux capabilities and `NoNewPrivs=1`. The API uses its own writable SQLite volume. The web process runs as UID 101. The API retains UID 0 within its container.

## Provision once, then start without internet

From the repository root, with network access for the initial build:

```sh
offline() { docker compose -p vaadacheck-offline -f docker-compose.yml -f compose.offline.yaml "$@"; }
VAADACHECK_SOURCE_COMMIT="$(git rev-parse HEAD)" offline build
```

This fetches the runtime images and dependencies if they are missing and provisions four model assets in the API image. The build checks their pinned sizes and SHA-256 digests. No personal model cache, GPU, `.env` file, or API key is needed. Install a device-local Hindi or English voice through your operating system during provisioning if it is missing.

After provisioning, use the same Compose project name. Docker must be running. Start without pulling or rebuilding:

```sh
offline() { docker compose -p vaadacheck-offline -f docker-compose.yml -f compose.offline.yaml "$@"; }
offline up --no-build --pull never --wait -d
python3 scripts/offline_relay.py
```

Leave the relay running in that terminal. It uses host Python 3 and the local Docker CLI. Open [port 13015](http://127.0.0.1:13015/) from your own browser. If 13015 is already serving the offline project, use the existing relay. A second terminal can check readiness:

```sh
curl -fsS http://127.0.0.1:13015/api/health
curl -fsS http://127.0.0.1:13015/api/capabilities
curl -fsS http://127.0.0.1:13015/api/voice/status
```

For spoken replies, select the language and use **Test speaker**. Browser controls show if a matching local voice is missing or if playback fails. For an owner offline session, disconnect the host from external internet yourself while keeping localhost available, then follow the [existing owner sheet](final-human-acceptance.md). Check the real transcript before confirming financial values. To stop, press Ctrl+C in the relay terminal and run `docker compose -p vaadacheck-offline -f docker-compose.yml -f compose.offline.yaml stop`. The named volume retains saved cases. If the containers are recreated, restart the relay so it can bind to the new web container.

## Dependency and data boundaries

| Component | Mode and necessity | Data and offline evidence |
| --- | --- | --- |
| Docker base images and OS packages | Required during initial provisioning. Docker registries, Debian APT and Alpine APK. | Fetches Python/Node/Nginx layers and OS packages. Compose used already built images when started offline. Base components keep their own licenses. |
| JavaScript and frontend assets | npm resolves the locked packages at build time. Required runtime assets are served by local Nginx. | React/Vite output, styles and Lucide icons are local. Uses system fonts. Source inspection found no CDN fonts, external icons/scripts, analytics or runtime configuration requests. Tested page requests stayed at the local origin. |
| Python and native libraries | pip downloads at provisioning. Installed components are local at runtime. | FastAPI, PDFium, PyAV, CTranslate2 and local storage use no external inference API. PyAV wheel distribution remains under codec and corresponding-source review. |
| Whisper model | Required only for recording transcription. Downloads from Hugging Face at build time. Runtime reads checked local files under `/models/whisper-tiny`. | Systran `faster-whisper-tiny`, revision `d90ca5fe260221311c53c58e660288d3deb8d356`, 78,203,619 bytes. Faster-Whisper 1.1.0, CPU int8 requested, ARM64 resolved to int8_float32. Local byte-backed loading does not call model or tokenizer download fallbacks. The model card declares MIT; see the redistribution review before packaging model files. |
| Recording, document and case flow | Browser sends approved microphone recordings and selected files to the same-origin local API. Processing and SQLite stay in the app containers. | Local ASR through PyAV and Whisper, deterministic financial interpretation, native PDFium extraction and Tesseract OCR. Temporary cases live in the API process. Saved cases use its own named volume. No recorded audio is saved as a case artifact. |
| PDF and OCR | Local pypdfium2 5.15.0 and Tesseract 5.5.0. English and Hindi trained data are required for OCR. | Both languages must initialize before a document can enter OCR. Missing data returns clear instructions and native selectable PDFs still work. Preserve [PDFium notices](../licenses/pypdfium2-5.15.0/README.md) and applicable trained-data notices. |
| Speech output and camera | The browser uses installed voices that it marks device-local, in the requested language. Camera and microphone use browser media permission controls. | Text remains visible if playback fails. Camera review and PDF assembly run in the browser. The app does not select remote voices. Device speech services and the host network are separate from container isolation. |
| Other providers and telemetry | Source has no wired Wispr, cloud inference, OCR provider or remote LLM adapter. ONNX Runtime and Hugging Face opt-outs are set in the API image. | HF runtime offline mode is enabled. The isolated API had no media or telemetry files in `/tmp` after workflow and restart checks. Browser and OS background activity belong to a separate boundary. |

## What the checks establish

| Level | Result |
| --- | --- |
| 1 · Key-free startup | Verified with the provisioned images and no provider configuration. |
| 2 · Local processing | Verified on the supported runtime and documented fallback paths. |
| 3 · Offline runtime after provisioning | Verified for the tested core workflow in the isolated ARM64 profile. Browser speech output was verified within the stated network and playback scope. Human audibility, live speech and physical camera remain external. |
| 4 · Fresh offline installation | Not established. The source checkout still needs provisioning on a machine that lacks the images and assets. No offline install image/model archive is approved for public distribution. |

- Tested source starts cold with no build or pull, loads its local ASR model on first audio, and reports ready OCR, PDF and SQLite. The main offline browser flow used a generated English voice passed through the actual browser recorder, local upload, decoder and ASR. The model transcribed the agent's INR 100,000 loan, zero processing fee and optional insurance. The user-facing claim review remained explicit.
- The paper-agreement follow-up confirmed the reviewed claims and offered the camera workflow. The scripted run used fictional files and a separate controlled camera run verified the permission-denial fallback, preview gating, stopped track, and two-page ordering. Physical capture with an owner remains pending.
- A two-page image-only V1 returned OCR confidence 0.957 and 0.958 and cited the INR 3,000 fee on page 1. Native V2 was processed as PDF text. Wrong and correct teach-back were distinct, and understanding left the V1 discrepancy open. V2 resolved the fee and invalidated its prior understanding check, retained disputed insurance and added the INR 500 administration fee. Asking for the selected fee's previous amount returned the verified INR 3,000. Clarification and the 1,141-byte receipt download passed. The test removed its temporary case.
- Native browser speech reported request, start and end for Lekha (hi-IN) and Rishi (en-IN). The English evidence reply read the actual V1 clause, including three thousand rupees. Replay and cancellation worked. Playback events do not establish human hearing or the host speech daemon's network behavior.
- Eight synthetic Hindi control phrases reached local inference. None yielded a trusted structured value in that run. The guarded output marked all eight uncertain, including one unsupported detected language, and leaves the transcript for review. An English six-month lock-in control transcribed and stayed unclassified instead of becoming a principal claim. These controls do not estimate human accuracy.
- A separate no-network instance of the same API image reported missing Whisper and Hindi OCR assets as unavailable. Audio and scanned PDF returned HTTP 503 with provisioning directions. Native PDF returned HTTP 200, and the failed scan kept the active document. The provisioned runtime restarted to ready storage in about three seconds, preserved a saved document byte for byte, discarded a temporary case, and repeated comparison and ASR. The test deleted its saved case. API temporary storage was empty after the run.
- The backend suite passed all 100 tests in a network-disabled test container using the checked source. The frontend passed all 17 focused tests, and the final frontend production image built successfully.

## Network observation and remaining gates

The Compose bridge was internal and isolated with IPv6 disabled. Neither container published a port or had a default route. Explicit external DNS and numeric TCP controls failed in both namespaces. Direct API and web service traffic worked both ways. The relay binds only to host loopback and checks that both containers share this isolated topology.

An independent IPv4 observer shared each application network namespace for 45 seconds spanning the final browser workflow. It counted destinations without retaining payloads. The API emitted 140 local IPv4 frames and the web emitted 253. Neither emitted an outside-subnet frame or a captured DNS query. The observer cannot see attempts rejected before a packet is emitted. In the browser, a same-origin route guard rejected an explicit external negative control and saw 17 local requests and no external page request during the financial flow. A separate rejecting proxy blocked 18 Chromium background requests to Google-related services. The host operating system and device speech service were outside the observation scope.

The running owner candidate at 13005 remains distinct. The offline profile is a separate local evaluation. No live hardware results have been received. The existing specialized scan is still blocked by its external permission profile, and the four previously recorded Trixie findings remain applicable. Container isolation does not remediate native parser vulnerabilities. The [previous source publication preview](../submission/source-publication-manifest.md) retains its exact historical contents. The new local offline build has no expanded publication authorization, and the unresolved codec, PDFium, historical PyMuPDF and model distribution decisions still apply.
