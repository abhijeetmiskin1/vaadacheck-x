# V1.0.0-RC1 acceptance report

Date: 2026-11-28 (Asia/Kolkata) · Product version: 0.4.0 · Engine: 0.4.0-core-rules

**Release state: not submission-ready.** The central browser V1 → ConsentLoop → V2 path now works in an isolated candidate. Human microphone acceptance, browser OCR, assistive-technology/mobile review, final dependency notices, recording, publication authorization, and dashboard review remain open.

## Source and running services

- Local V0.4.0 checkpoint: `b0cffe215ab31ba1b100b2d8676ebbd8b40f8f85` on `main`; the acceptance follow-up changes are recorded in separate local commits on the same branch. Existing `v0.1.0` tag is retained; no release tag, remote, or push was created.
- Production Compose project `vaadacheck-x`: API and web are healthy at `http://localhost:3000`, bound to `127.0.0.1`; health reports app `0.4.0`, engine `0.4.0-core-rules`, storage `ready`. The existing `vaadacheck-x_vaadacheck_data` volume was preserved.
- The production API is still the pre-RC1 image: runtime inspection found PyMuPDF `1.25.1`; it has not been promoted to the pypdfium2 candidate.
- Existing human-microphone candidate `vaadacheck-v04`: still healthy at `http://127.0.0.1:13002`, separate `vaadacheck-v04_vaadacheck_data` volume. It was not rebuilt or used for microphone permission.
- Isolated acceptance project `vaadacheck-x-rc1`: rebuilt from current source at `http://127.0.0.1:13003`, bound to loopback, separate `vaadacheck-x-rc1_vaadacheck_data` volume; health reports the same app/engine and storage ready. It is ARM64 Linux/Docker acceptance, not x86-64 acceptance.
- No persistent volume was deleted. Safari control changed during cleanup; a fictional temporary V1 case may remain in the isolated RC1 API's in-memory state. It was not saved. This does not affect the production or microphone-candidate volume.

## Builds and automated checks

- Isolated Compose build completed from current source with `--env-file /dev/null`; no root `.env`, API key, GPU, LM Studio, or private provider was required. Docker reused base/dependency cache layers; this was not a no-cache clean-machine build. The pinned Whisper tiny model was provisioned during image build. The web service binds to `127.0.0.1:13003`.
- Frontend production image built successfully with the revision-upload control. Backend image contains `pypdfium2==5.15.0` and does not contain PyMuPDF.
- Full backend suite on the isolated image: **61 passed**. Focused PDF extraction/OCR suite: **3 passed**. The V2 compatibility assertion was corrected to match the fictional V2 source, which says INR 500 (not INR 5,000); extracted document text was intact.
- `npm audit --omit=dev --audit-level=moderate` in `frontend/`: **0 vulnerabilities reported**. This does not audit Python, native binaries, or the full Docker image.
- A limited token-pattern scan found no matching keys/private-key markers in the tracked source history or current tree. No `.env`, SQLite, audio, PEM, or private-key file is tracked; no developer home path was found in tracked/current project text. No dedicated `gitleaks`, `pip-audit`, or SBOM scanner was available, so public-repository/security review is not complete.

## PDF/OCR migration and licensing

- The isolated RC1 backend candidate migrates PDF extraction from PyMuPDF to `pypdfium2==5.15.0`. Runtime inspection confirms pypdfium2 is installed and PyMuPDF is absent from that candidate. Existing Tesseract OCR and page-evidence APIs remain in place. Production at port 3000 remains on PyMuPDF `1.25.1` pending promotion.
- pypdfium2 5.15.0 extracted both fictional V1/V2 documents and preserved page text/evidence boxes; image-only scan OCR passed with the same OCR path. The scan regression recovered the expected processing-fee clause. Browser upload of a scanned fixture was not performed.
- `DEPENDENCIES.md` now inventories direct/transitive Python package snapshots, frontend lock/runtime/build packages, container bases, observed OS/OCR packages, Whisper model, fonts, icons, fixtures, and local/browser voice behavior. It marks the image list as a snapshot rather than a complete SBOM.
- **Licensing is not cleared for distribution.** The pypdfium2 wheel carries separate PDFium and bundled-component license notices; those notices still need exact review and an appropriate redistribution bundle. PyMuPDF remains imported by `fixtures/create_demo_documents.py` and `submission/generate_pitch_deck.py`, and is present in older Git history; it is not in the current backend runtime. The project has an existing MIT `LICENSE`; no license was purchased or changed. The intended publication scope and notices need an authorized final decision.
- The source recognizes a bounded set of financial fields, including APR, duration, and net-disbursement wording, and uses exact `Decimal` normalization. It does not provide or validate a complete repayment schedule or total-loan-cost calculation; those must not be claimed as implemented.

## Speech and browser acceptance

- Earlier candidate synthetic ASR clips remain the speech evidence: “one lock rupees” → “1 lakh rupees” and a six-month lock-in phrase remained a lock-in. These are two synthetic clips, not human or population-level accuracy evidence.
- In Safari against the isolated RC1 URL, a fictional Hinglish promise produced claims of INR 100,000 principal, INR 0 processing fee, and optional insurance. The actual browser confirmation action marked them confirmed.
- Actual browser file selection uploaded fictional Agreement V1. The app showed extracted PDF text and page 1 evidence; comparison showed principal MATCHED, processing fee CONTRADICTED (INR 3,000), and insurance CONTRADICTED (mandatory), each with the supporting clause.
- Browser ConsentLoop accepted an incorrect “zero processing fee” answer as `MISUNDERSTOOD`, then “three thousand rupees” as `UNDERSTOOD`. In both states the processing-fee document finding remained open.
- First-pass browser testing exposed that the upload control disappeared after V1. A “Upload a revised agreement” control was added; after rebuilding the isolated web image, V2 upload through the browser succeeded.
- Browser VaadaDiff showed the processing-fee discrepancy resolved at INR 0, insurance still differing, and a new INR 500 administration fee with V2 evidence. The current receipt showed the new term and a question about its applicability. The prior understanding UI was cleared for the changed version; stale-answer HTTP 409 rejection was independently verified in the earlier API acceptance and covered by the backend suite.
- **Not verified in browser:** scanned-document OCR, direct evidence-region navigation/highlighting, VoiceAction by live speech, microphone capture/correction, and an end-to-end receipt export. V1/V2 browser text and receipt state were visible, but that is not microphone or export acceptance.
- Human microphone acceptance remains pending from the earlier handoff on `http://127.0.0.1:13002`. Do not treat typed or synthetic input as human voice acceptance. No microphone prompt was accepted and no human audio was recorded in this pass.

## Accessibility, privacy, and artifacts

- Frontend changes add a skip link, named controls, live status announcements, visible focus, reduced-motion handling, larger controls, improved secondary-text contrast, and narrow-width wrapping. Frontend production build passed. Safari's accessibility tree exposed the workflow headings, buttons, confirmation state, and status text.
- Keyboard-only workflow, actual screen-reader/VoiceOver use, representative narrow viewport widths, and physical mobile devices were not accepted. Accessibility is partially verified; no WCAG-conformance claim is made.
- Local-only privacy boundary: no accounts or multi-user isolation; do not expose on LAN/public internet. Microphone audio is sent to the local API for offline ASR; temporary cases are in process memory, saved cases/documents in the local volume. No production or pre-existing volume was deleted.
- Source inspection confirms a 12 MiB upload ceiling and PDF/JPEG/PNG allowlist. New per-context `.dockerignore` files exclude environment files, caches, media, and local data from future builds; they were added after the candidate image build and are not represented in that image provenance.
- `README.md` quick start, app scope, key-free startup, model download, data retention, and limitations match the inspected setup. It still needs an actual product screenshot for the requested public README package.
- The nine-page pitch PDF was extracted and visually reviewed as a contact sheet. It has selectable text and no obvious clipped blocks at that scale; it does not contain an actual product screenshot and still needs final presentation-device review.
- The demo script and submission checklist are present. No demonstration was rehearsed or recorded. No public repository, YouTube video, or competition submission exists. The authenticated competition dashboard was not reviewed.

## Release gate matrix

| Gate | Status | Evidence or remaining reason |
| --- | --- | --- |
| RC-01 source checkpoint | VERIFIED | `b0cffe2` V0.4.0 checkpoint; follow-up acceptance patch set is locally committed separately. |
| RC-02 source/runtime identity | VERIFIED | Current health, engine, ports, Compose projects and volumes recorded above. |
| RC-03 data/project preservation | VERIFIED | Production, 13002 candidate, and named volumes remained intact; isolated test volume is separate. |
| RC-04 financial speech ambiguity | VERIFIED | Unit/regression coverage plus two synthetic ASR clips only. |
| RC-05 human microphone | EXTERNAL_PREREQUISITE | User must complete the existing microphone handoff. |
| RC-06 spoken claim confirmation | PARTIALLY_VERIFIED | Browser confirmation was typed-input based; human speech path remains open. |
| RC-07 spoken correction | IMPLEMENTED_NOT_VERIFIED | Regression coverage exists; real microphone correction remains open. |
| RC-08 browser PDF upload | VERIFIED | V1 and V2 selected through the real Safari file picker to localhost. |
| RC-09 evidence navigation | PARTIALLY_VERIFIED | Exact page text/clauses displayed; direct region navigation/highlighting not exercised. |
| RC-10 browser ConsentLoop | VERIFIED | Incorrect then correct fee teach-back; finding remained open. |
| RC-11 browser VaadaDiff | VERIFIED | V2 resolved fee, retained insurance mismatch, surfaced INR 500 administration fee. |
| RC-12 understanding independence | VERIFIED | Browser status explicitly kept contradiction open after correct teach-back. |
| RC-13 new charges after revision | VERIFIED | V2 admin fee and receipt clarification visible. |
| RC-14 stale assessment rejection | VERIFIED | Earlier API acceptance returned HTTP 409; backend regressions pass. |
| RC-15 browser scanned OCR | IMPLEMENTED_NOT_VERIFIED | OCR is covered by API/backend tests; no browser scan upload in this pass. |
| RC-16 current receipt state | PARTIALLY_VERIFIED | V2 receipt contents were visible; export behavior was not exercised. |
| RC-17 voice clarification | IMPLEMENTED_NOT_VERIFIED | Written questions are generated; live spoken request was not verified. |
| RC-18 keyboard-only | IMPLEMENTED_NOT_VERIFIED | No keyboard-only end-to-end acceptance. |
| RC-19 responsive/mobile | IMPLEMENTED_NOT_VERIFIED | CSS/layout changes exist; narrow-width and physical-device checks remain. |
| RC-20 accessibility | PARTIALLY_VERIFIED | Static refinements and accessibility-tree inspection; no screen-reader acceptance. |
| RC-21 privacy/isolation | PARTIALLY_VERIFIED | Local scope and separate volumes verified; no auth/multi-user support, test cleanup was interrupted. |
| RC-22 key-free clean Docker | VERIFIED | Isolated Compose build from current source; health ready, loopback-only. |
| RC-23 no `.env` required | VERIFIED | `.env` absent; build used `/dev/null` env file. |
| RC-24 private AI infrastructure | VERIFIED | Core path has no mandatory provider/API key or LLM. |
| RC-25 dependency licenses | BLOCKED | PDFium component notices and complete image SBOM/attribution review remain. |
| RC-26 PyMuPDF distribution choice | PARTIALLY_VERIFIED | Removed from production runtime; dev scripts/history remain and publication scope is undecided. |
| RC-27 project license/notices | PARTIALLY_VERIFIED | Existing MIT license retained; dependency notices not finalized. |
| RC-28 public repo privacy review | PARTIALLY_VERIFIED | Limited secret/path scans were clean; no dedicated historical secret scanner and no remote review. |
| RC-29 README/startup | PARTIALLY_VERIFIED | Commands and limitations accurate; product screenshot still absent. |
| RC-30 pitch deck | PARTIALLY_VERIFIED | Nine-page selectable-text PDF reviewed; actual app screenshot and target-device review remain. |
| RC-31 three-minute rehearsal | EXTERNAL_PREREQUISITE | No rehearsal or recording. |
| RC-32 public repository | EXTERNAL_PREREQUISITE | No remote; public publication needs explicit authorization after licensing review. |
| RC-33 published demo video | EXTERNAL_PREREQUISITE | No video; recording and publication need human participation/authorization. |
| RC-34 submission fields | PARTIALLY_VERIFIED | Checklist and artifacts prepared; dashboard and final URLs remain unavailable. |
| RC-35 truthful claims | VERIFIED | Report/deck distinguish synthetic, browser, API, and unverified human evidence. |

## Remaining release blockers

- **Human voice gates (RC-05–07, RC-17):** the user must complete the already-provided microphone acceptance on the intended device; no synthetic or typed result substitutes for it.
- **Browser OCR/evidence and usability (RC-09, RC-15, RC-18–20):** scan upload, evidence-region navigation, keyboard-only, screen reader, and responsive/physical mobile acceptance remain unverified.
- **Distribution (RC-25–28):** finish a release-image SBOM and PDFium notices, decide whether PyMuPDF-based development scripts belong in the public scope, and review commit author metadata before publication. No purchase or license change was made.
- **Submission artifacts (RC-29–34):** add an actual product screenshot, review the deck on the target device, rehearse/record a ≤3-minute demo, check the authenticated dashboard, and obtain explicit authorization before publishing or submitting.

No release tag, public repository, public video, or competition submission was created. Do not describe RC1 as submission-ready until the blockers above are resolved.
