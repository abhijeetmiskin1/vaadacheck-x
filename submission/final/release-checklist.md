# VaadaCheck X — Final Acceptance Matrix (Directive 26)

| Gate | Status | Verified Evidence / Remaining Action |
| :--- | :--- | :--- |
| **FUNC-01** Natural typed conversation | **VERIFIED** | 42/42 frontend unit & blind tests pass; 15/15 unseen paraphrases + out-of-scope routing pass. |
| **FUNC-02** Live human English voice | **EXTERNAL** | Requires owner live microphone session on host candidate. |
| **FUNC-03** Accurate financial proposals | **VERIFIED** | 20/20 English, 20/20 Hindi, 20/20 Hinglish blind cases + 360/360 property invariants pass; zero unsupported claims from garbled or prompt-injected inputs. |
| **FUNC-04** Explicit confirmation | **VERIFIED** | Confirmation snapshots and `validateAdapterProposal()` enforce explicit approval. |
| **FUNC-05** Document extraction | **VERIFIED** | PDFium + Tesseract (`eng`+`hin`) extraction verified in prior D23 container suite; unchanged in D24B–D26. |
| **FUNC-06** Evidence-supported verification | **VERIFIED** | V1/V2 comparison, page-level citations, and unknown net disbursement preserved. |
| **FUNC-07** ConsentLoop | **VERIFIED** | Incorrect vs. correct teach-back evaluated independently of open discrepancies. |
| **FUNC-08** Revised agreement comparison | **VERIFIED** | V1→V2 fee resolution, surviving insurance conflict, and INR 500 admin fee preserved. |
| **FUNC-09** Clarification & receipt | **VERIFIED** | Natural clarification prompts and `.txt` / JSON evidence package verified. |
| **VOICE-01** Actual audible speech | **EXTERNAL** | Browser `SpeechSynthesis` lifecycle verified in unit tests; human audibility requires owner device check. |
| **VOICE-02** Replay and stop | **VERIFIED (unit) / EXTERNAL (live)** | `cancelDelayMs: 40`, `keepAliveMs: 10000`, `isSpeaking()` mic lock verified; live Safari/Chrome check pending. |
| **VOICE-03** Automatic recording completion | **VERIFIED (unit) / EXTERNAL (live)** | `RecordingPause` tests pass; live mic pause timing requires owner check. |
| **VOICE-04** Media resource cleanup | **VERIFIED (unit) / EXTERNAL (live)** | `RecordingSession` abort & stale-epoch guards verified; hardware indicator check is external. |
| **INSTALL-01** Clean Docker Compose startup | **EXTERNAL (sandbox)** | `docker-compose.yml` + `Dockerfile` validated; Docker socket unavailable in sandbox, host run required. |
| **INSTALL-02** Key-free startup | **VERIFIED** | Zero `.env` or API keys required in Compose or app startup. |
| **INSTALL-03** No required `.env` file | **VERIFIED** | Confirmed in `docker-compose.yml` and `backend/Dockerfile`. |
| **INSTALL-04** Main app on documented port | **EXTERNAL (sandbox)** | Configured at `127.0.0.1:3000:3000`; host launch required to confirm. |
| **INSTALL-05** Offline runtime after provisioning | **VERIFIED** | `compose.offline.yaml`, `HF_HUB_OFFLINE=1`, `ORT_DISABLE_TELEMETRY=1`, and local-only `WhisperModel` verified. |
| **RELEASE-01** Exact source identity | **VERIFIED** | Tracked on `directive-23-release-closure` with clean Git tree. |
| **RELEASE-02** Public source scope reviewed | **PARTIAL** | Clean publication file list prepared; owner must authorize target repo and public Git identity. |
| **RELEASE-03** Required notices prepared | **VERIFIED** | `LICENSE`, `THIRD_PARTY_NOTICES.md`, `DEPENDENCIES.md`, and `licenses/` included. |
| **RELEASE-04** Remaining security findings disclosed | **VERIFIED** | 4 Debian Trixie CVEs (`CVE-2026-86140`, `117610`, `118370`, `137992`), PyAV/FFmpeg codec licensing, and Managed Deep Scan block preserved honestly. |
| **SUBMIT-01** Competition requirements confirmed | **PARTIAL** | Public brief verified (Round 2 closes Nov 30, 2026; Everyday access track); authenticated form requires owner login. |
| **SUBMIT-02** Pitch PDF verified | **VERIFIED** | 9-page selectable-text `vaadacheck-x-pitch-deck.pdf` present and verified. |
| **SUBMIT-03** Genuine demo recorded | **EXTERNAL** | Owner must record genuine walkthrough (≤180s). |
| **SUBMIT-04** Video duration within limit | **EXTERNAL** | Pending owner recording + `ffprobe` check. |
| **SUBMIT-05** GitHub publication | **BLOCKED (owner auth)** | Pending owner target repo, Git identity, and authorization. |
| **SUBMIT-06** YouTube publication | **BLOCKED (owner auth)** | Pending genuine video + owner authorization. |
| **SUBMIT-07** Final owner review | **EXTERNAL** | Pending owner sign-off. |
