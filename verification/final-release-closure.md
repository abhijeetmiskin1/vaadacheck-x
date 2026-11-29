# VaadaCheck X — final release closure

## Directive 20 product experience checkpoint

November 30, 2026. The [separate local preview](http://127.0.0.1:61921/) uses API
`500ed9d` and web `9a07760`. The [competition candidate](http://127.0.0.1:63361/)
still uses API `4f5427a` and web `d7bec35`. The product preview has its own Docker
project, data volume and OS-assigned loopback port. Its two containers keep the
isolated bridge, read-only roots, dropped capabilities, no-new-privileges, local
telemetry settings, and zero published ports. An API container egress control
returned network unreachable. The browser route control blocked an external
fetch and observed no application requests to outside origins. Host networking
and installed speech daemons were outside the application-origin check.
The older port 13015 and 13016 loopback relays were restored against their
existing containers. Ports 13005, 13015, 13016, 52872 and 63361 returned HTTP 200.

### Web and financial correctness

- **Complete, controlled evidence.** Chromium stopped recording after a pause,
  delivered an English transcript, proposed ₹1,00,000 principal, ₹0 fee, and
  optional insurance, and started a device-local reply. Replay and stop worked.
  The unclear Hindi/Hinglish audio fixture became editable text without a claim
  update. Confirmation was explicit and separate from transcription.
- **Complete, controlled evidence.** Two camera fixture pages passed denial
  recovery, preview, retake, ordering, OCR, and track cleanup. Evidence focused
  the cited page. The V1 ₹3,000 fee remained disputed after both teach-back
  answers. V2 resolved it to ₹0, retained the mandatory insurance dispute and
  displayed the new ₹500 administration fee. Clarification and a 1,141-byte
  receipt used these findings. A saved case reopened with its revision, and
  cancellation and acceptance of deletion both behaved as requested.
- **Complete, focused verification.** The updated layouts passed at 320, 390,
  768, 1280 and 1440 px. Checks covered Hindi wrapping, keyboard skip and evidence
  focus, visible microphone focus, control names, live-region semantics, reduced
  motion and a 64–104 px primary mic. Desktop dark mode was captured. The
  targeted backend run passed 61 tests and the frontend run passed 22. The authoritative Python
  run passed all six cases against the [shared financial fixture](../fixtures/financial-parity-v1.json).
- **Partial, human verification pending.** Media inputs were controlled and
  local TTS evidence came from browser playback events. Physical microphone,
  camera and audible playback still require the existing H1–H13 owner sheet.
  Hindi/Hinglish recognition remains limited. Screen-reader announcements were
  inspected through accessibility semantics. A live assistive-technology pass
  is outstanding. [Owner worksheet](final-human-acceptance.md)

### Android milestone

**Paused at the owner's request.** Source checkpoint `9e4ac9e`. The saved debug
APK is 11,370,339 bytes with SHA-256
`194619cb5554c31c9ddea7f8ffd57dfae4d113473684b17455b499ba370490b1`.

A native Compose debug APK installed and launched on an isolated ARM64 Android
34 emulator with airplane mode enabled, Wi-Fi off, and no default network. The
APK declares camera and microphone permissions and uses app-private SQLite and
document copies. The APK has no application Internet permission. Five Kotlin
tests exercised the shared financial fixture using human-reviewed terms and
numeric teach-back. Android requires the reader to enter the value, source
page, and quotation. The desktop Python parser and PDF/OCR runtime remain
authoritative. [Build and installation steps](../android/README.md)

Before the pause, `emulator-5586` verified permission-denied recovery,
two CameraX captures with retake and reorder, and zero active camera clients
after leaving capture. The file picker showed both fictional PDFs and imported
the original into private storage. Three cold launches took 2,315, 1,487, and
1,450 ms. Foreground resume wait times were 171, 248, and 34 ms. A launch
snapshot measured 66,300 KiB PSS and 155,456 KiB RSS.

Resume at the imported V1 PDF's page-linked terms in the isolated emulator.
Finish the on-emulator financial walkthrough, V2 and receipt export, then verify
saved-case reopening and cleanup. Confirm the availability of the saved emulator
state when returning. The app setup and case were left in place when work paused.

Android can request an installed on-device speech provider and choose installed
device-local voices. Offline recognition output and audible playback remain
unverified. Whisper, native PDF text extraction, OCR, and free-form financial
interpretation are deferred for Android.

### Performance

The only backend optimization is a case-scoped digest check before extraction.
Exact duplicate uploads reuse existing output. Older copies receive the existing
409 without OCR. New files use the same extraction and comparison paths. Both
runs used identical fixtures, the same provisioned API base, fresh isolated data
and networking disabled. The table gives the median and maximum for repeated
measurements and lists single cold samples separately.

| Operation | n per run | Before median / max | After median / max |
| --- | ---: | ---: | ---: |
| Repeat active two-page scanned PDF | 5 | 579.70 / 963.75 ms | 4.24 / 15.59 ms |
| Replay older one-page scanned PDF | 5 | 335.76 / 399.18 ms | 1.16 / 2.41 ms |
| New native PDF | 5 | 1.46 / 19.54 ms | 1.71 / 9.70 ms |
| New scanned PDF, one page | 5 | 291.79 / 455.56 ms | 346.26 / 722.57 ms |
| New scanned PDF, two pages | 5 | 698.88 / 891.64 ms | 766.53 / 1,171.55 ms |
| Verify financial terms | 5 | 5.86 / 6.91 ms | 4.01 / 4.65 ms |
| Revision term parsing and comparison | 5 | 4.51 / 28.89 ms | 7.33 / 32.06 ms |
| First API process ready | 1 | 709.17 ms | 822.64 ms |
| New API process with warm filesystem | 3 | 606.61 / 794.87 ms | 771.18 / 824.63 ms |
| Tiny model initialization | 1 | 741.56 ms | 556.49 ms |
| Warm Tiny inference | 5 | 484.95 / 518.13 ms | 394.33 / 696.48 ms |

New-document evidence, revision classification, and the tested English transcript
matched across runs. Timing changes outside the duplicate path are observations
from small samples. Peak API-container memory was 422.5 → 432.0 MB. Idle CPU was
0.248% → 0.254% of one logical CPU over two seconds. Web JS and CSS totaled
273,186 → 281,566 bytes, or 84,867 → 86,502 bytes compressed. API images were
994,516,178 → 994,634,184 bytes and web images were 31,127,740 → 31,137,561 bytes.

### Distribution gates

The four inherited Debian package findings, PyAV/FFmpeg distribution obligations,
and managed Deep Scan `BLOCKED_EXTERNAL_PERMISSION_PROFILE` remain open. The
Android milestone requires its own dependency distribution review. Evaluation
builds are private. The existing competition package remains the fallback.
Public release, Play Store distribution, YouTube upload, and contest submission
were deferred. Human demonstration footage and owner publication authorization
remain separate from the controlled verification.

## Directive 18 final offline evaluation

November 29, 2026. **VERIFIED** [Final isolated candidate](http://127.0.0.1:63361/),
API `4f5427a` and web `d7bec35`. It reuses the reviewed Directive 17 images, with
automatic multilingual Whisper Tiny as the only configured ASR. The localhost
port was assigned by the operating system for the owner session. Ports 13005,
13015, 13016 and their cases remain in place. No application source changed under
Directive 18. [Image IDs, capabilities, and controlled output](final-offline-runtime.json)

**VERIFIED** 89 affected backend tests with networking disabled and 12 VoiceGuide
tests passed. One integrated smoke exercised editable uncertain speech with no
claim requests, English generated speech, explicit confirmation, two-page local
OCR, evidence playback, teach-back, document revision, clarification and receipt
download. An ambiguous fee returned HTTP 422 and preserved the confirmed fee and
principal. The earlier full-suite totals remain Directive 17 evidence.

**VERIFIED** Key-free startup used the provisioned images with `--no-build --pull
never`. Offline restart preserved a saved PDF byte-for-byte, discarded temporary
cases, reloaded Tiny and left API temporary storage empty. The app containers
used an internal isolated bridge, read-only roots, no published ports, no new
privileges, zero capabilities, and the existing telemetry opt-outs. The browser
probe observed 18 same-origin page requests, rejected a deliberate external
control, and blocked 18 browser background requests. Host and installed
speech-service network activity were outside observation.

**EXTERNAL** The owner was unavailable for live testing. Safari has an open
temporary case at the final URL. H1–H13, actual Hindi/English audibility, live
speech, and physical camera capture remain external prerequisites. Synthetic
recognition and playback events are recorded as controlled evidence. The Hindi
and Hinglish speech limitation remains material. [Existing H1–H13 owner sheet](final-human-acceptance.md)

**PARTIAL** The local submission package includes the refreshed nine-page PDF,
170-second English demo script, fictional OCR upload and revised agreement,
metadata, and private 96-file source preview. The 94-file historical preview is
preserved. Fresh ARM64 extraction verified the source hashes and key-free
published-port and offline startup using cached provisioning layers. The signed-in
competition brief displays November 30, 2026 at 11:59 p.m., a public key-free
GitHub repository, PDF deck and YouTube video up to 180 seconds. Hosting is
optional. The finished video and public repository and video URLs are absent,
so there is no finished duration to report. [Source preview and startup evidence](../submission/source-publication-manifest.md) · [Submission metadata](../submission/metadata-draft.md) · [Demo script](../submission/demo-script.md)

### Distribution decisions

| Scope | Status | Decision |
| --- | --- | --- |
| Fictional local evaluation | VERIFIED | Use the isolated candidate and keep financial and media inputs fictional. |
| Current-source publication | BLOCKED | Approve the exact recipe and third-party notice scope and authorize the destination and public Git identity. |
| Full-history publication | BLOCKED | Separately assess historical PyMuPDF usage and Git identity exposure before considering this scope. |
| Prebuilt images or weights | BLOCKED | Resolve PyAV/FFmpeg codec rights, corresponding source, notices and model terms. |
| Public hosting | DEFERRED | Omit the optional live link. This single-user local build lacks public user isolation. |
| Production promotion | BLOCKED | Four inherited Debian package findings remain open. Resolve or obtain security-owner review, complete human acceptance and approve a deployment/rollback plan. |

Managed Deep Scan remains `BLOCKED_EXTERNAL_PERMISSION_PROFILE`. No managed
worker was retried or substituted. No GitHub publication, YouTube upload or entry
submission occurred. For release, the owner/team must complete the live checks,
record and time the fictional walkthrough, resolve the applicable source and
security decisions, then authorize publication and make the one team submission.

## Historical local evaluation at port 13004

Date: 2026-11-28 (Asia/Kolkata)

## Decision

**Local isolated evaluation: available. Production promotion: blocked. Public source/image distribution and hackathon submission: not ready.** The 13004 candidate now has a user-activated spoken welcome, verified browser playback completion in Hindi and English, and a prepared fictional two-page camera sample plus one owner-led acceptance procedure. No human confirmed audibility, used the microphone, or granted camera permission. No video was recorded. Existing security and licensing reviews require owner decisions before distribution.

This report supersedes the older RC2 state for current runtime and VoiceGuide startup/playback. The RC2 acceptance report remains historical evidence for the RC2 build; its end-to-end PDF, revision, responsive, and accessibility observations are not re-labelled as tests of this final VoiceGuide candidate.

## Runtime identity and preservation

| Item | Observed identity/status |
| --- | --- |
| Current web source checkpoint | `e0728a1e259644b9c083229285a4c3e98fd4174e` |
| Added acceptance materials | `3c6a3f4f9cc8f184fc79a6818e4564abe14cb5c9` |
| Candidate | `http://127.0.0.1:13004` |
| Web image | `sha256:394f05c8922d9b8a7f7047709ae734121411c2bea9069607e671b5b08ba315a4`; label `1.0.0-rc.3-voiceguide-2.1`; revision label matches web source checkpoint above |
| API image | `sha256:b906e9ffcc8b5d966ccf78498d872c065451d6dea7b2c6a95b36e78fbab2ca02` |
| API report | app `1.0.0-rc.3-voiceguide`; engine `1.0.0-rc.2-core-rules`; source `1cc60d505d039664591c723bced75f9c877280e7`; build ID `sha256:27f34dfd6fef49967d197455a9604ba19b68afc9a8a1d5134b8451848dc14ae4` |
| PDF runtime | pypdfium2 `5.15.0` |
| Capabilities | local ASR available (Hindi/English); local OCR available (English/Hindi); local TTS not bundled; browser TTS is device-dependent; optional LLM/cloud off |
| Storage/network | API reports storage ready; candidate uses separate named volume `vaadacheck-voiceguide_vaadacheck_data`; web is bound to `127.0.0.1:13004`, API is internal to its Compose network |
| Compatibility evidence | Candidate loaded capability data and created/displayed a fresh temporary case through the unchanged API. This establishes the exercised startup contract, not every financial workflow. |
| Other live ports | `3000`: V0.4.0; `13002`: V0.4.0; `13003`: RC2 `1.0.0-rc.2`; `13004`: current VoiceGuide candidate. All were present during inspection. No service was stopped or promoted. |
| UI badge | The readiness badge takes its version from API capabilities and still says `1.0.0-rc.3-voiceguide`; use image labels above for the web identity. |
| Browser | Brave desktop was used; exact browser version was not captured. |

The current browser page is left on 13004 with a new temporary case, Hindi speaker test completed, and no mic/camera permission request. The provider has no manual-transfer control, so the owner should directly use the candidate URL and their own browser controls for the human session. No raw recording or user financial document was created.

## Voice and product checks

| Check | Status | Evidence / limitation |
| --- | --- | --- |
| Startup greeting | VERIFIED | Fresh case shows text only. **Start voice conversation** speaks the same language-specific welcome text after a direct click; it does not start microphone capture. |
| Hindi playback lifecycle | VERIFIED | On the current web image, explicit speaker test reached `PLAYBACK_COMPLETED`; selected `Lekha (hi-IN)`, browser marks it device-local. |
| English playback lifecycle | VERIFIED | On the current web image, explicit speaker test reached `PLAYBACK_COMPLETED`; selected `Rishi (en-IN)`, browser marks it device-local. The English start-conversation greeting also completed and displayed **Tap to respond**. |
| Human audibility | EXTERNAL_PREREQUISITE | A browser `onend` event does not prove the user heard the output. Owner must click **I can hear it** only if true and report the result. |
| TTS errors/timeouts/cancel | VERIFIED IN FOCUSED TESTS | Six frontend tests cover local-only selection, lifecycle, error, missing-start/end timeout, stale utterance cancellation, and financial speech formatting. Timeout cancels the underlying browser utterance. No failure/timeout was induced in the final browser run. |
| Natural spoken promises, confirmation, correction | EXTERNAL_PREREQUISITE | No mic access or live ASR was used. Typed, synthetic, or prior-build results do not count. |
| Spoken teach-back | EXTERNAL_PREREQUISITE | No owner speech was recorded; independent understanding and unresolved discrepancy were not exercised on this final candidate. |
| Voice-triggered camera, physical capture, OCR | IMPLEMENTED_NOT_VERIFIED | UI/source provides camera and upload paths, permission-denied guidance, request cancellation, and track cleanup. No camera prompt, real preview, or physical image was exercised. |
| Media cleanup | IMPLEMENTED_NOT_VERIFIED | Source review finds camera request IDs and track stops on cancel/unmount/late permission result; capture errors offer recovery. Mic/camera browser indicators and human cleanup remain unverified. |
| Permission denial | IMPLEMENTED_NOT_VERIFIED | Source has mic/camera denial and fallback messages. No final-browser denial fixture or human denial/retry check was run. |
| Current financial findings/evidence/revision | PARTIALLY_VERIFIED | Actual V1/V2 values below were checked. The final 13004 candidate did not rerun the complete promise→compare→teach-back→revision workflow; prior full browser workflow belongs to RC2. |
| Uncertain insurance extraction | NOT VERIFIED ON FINAL CANDIDATE | Preserve abstention and request a clearer image when evidence is unreadable. No captured photo or final-candidate OCR run was made. |

The API describes browser TTS as device-dependent and has no bundled local TTS engine. The app only selects voices flagged local by the browser. No remote voice fallback was used. Hindi fractional amounts are spoken with explicit decimal digits, not colloquial forms such as “saade baarah.”

## Fictional documents, UX and quality

- PDFium extracted the existing one-page Agreement V1 and V2 fixtures. V1: principal INR 100000; 12% rate; processing fee INR 3000; mandatory insurance. V2: same principal/rate; fee waived/INR 0; new INR 500 one-time administration fee; mandatory insurance.
- Added [fictional-camera-agreement-v1.pdf](../fixtures/fictional-camera-agreement-v1.pdf), two pages. PDFium extraction confirmed page 1 has principal INR 100000, 12% and fee INR 3000; page 2 says insurance is mandatory. This is sample paper/display material only, not camera acceptance or photo OCR.
- The single owner-led sequence and result sheet are in [final-human-acceptance.md](final-human-acceptance.md). It separates correction from the V1 comparison case, requires the owner to grant permissions, and records upload fallback separately from camera success.
- Frontend: `npm run test:speech` — 6 passed; `npm run build` — TypeScript/Vite passed after the startup change. Backend: the existing Docker test target passed 63 tests; no host-global pytest installation and no unnecessary repeat were made. The added sample PDF was separately parsed with the existing PDFium test image.
- Responsive: earlier RC2 acceptance covered six viewport widths, but not the current VoiceGuide candidate. Current 320/390/768/1280 checks remain open.
- Keyboard: previous RC2 check was partial; no complete keyboard-only run on this candidate.
- Accessibility: current rendered tree exposes labeled controls, a conversation log, and status text. No VoiceOver/screen-reader acceptance or WCAG conformance claim.
- Pitch deck: nine pages regenerated; slide 6 now reports current VoiceGuide 2.1 checks and open limitations. Its visual is explicitly labelled a historical RC2 findings screen; no current-candidate screenshot has been captured. Slide 6 was visually inspected; deck-wide target-device review remains open. The PDF is not tagged for accessibility.
- README, demo script, and metadata draft were updated locally. Metadata is a draft; no official form was opened now, no theme chosen for the owner, and no submission was sent.

## Security, licensing, identity and distribution

**Existing security evidence only:** no Deep Scan or replacement scanner was run. Deep Scan remains `BLOCKED_EXTERNAL_PERMISSION_PROFILE`; no scan started or retried. The existing RC2 triage records four vendor-confirmed affected Debian package-level findings (CVE-2026-86140, CVE-2026-117610, CVE-2026-118370, CVE-2026-137992) with application reachability unresolved. CVE-2026-74860 is tied to an absent Python binding, with raw SARIF retained. The Alpine musl alert remains a documented scanner/vendor branch disagreement. No new fixes or mitigations were applied.

Existing hardening review says the API runs as UID 0 with default capabilities, writable root filesystem, `NoNewPrivs=0`, and no CPU/memory/PID limits. It uses `/data` for persistent state and `/tmp` for OCR; web binds loopback and the API is internal. Hardening is not a CVE remediation. No isolated hardened API test was attempted because rebuilding/restarting the candidate could affect temporary owner state; production and all volumes were left intact.

Licensing facts remain unresolved for release: the running API uses pypdfium2/PDFium `5.15.0` and existing ARM64 notice inventory; PyAV `18.1.1` is required by the application and faster-whisper's encoded audio path and bundles FFmpeg plus x264/x265; exact bundled build terms/exceptions require owner/legal review. Whisper tiny's pinned card declares MIT; OCR package evidence includes Apache-2.0. Historical PyMuPDF `1.25.1` exists in Git history and the older V0.4 runtime; it is absent from the current candidate. Project MIT scope and whether full history is distributed require owner/legal review. No legal clearance is claimed.

Git has no configured remote. Recent author/committer metadata uses `abhijeetmiskin@Abhijeets-MacBook-Pro.local`. No global identity change, commit rewrite, or publication was made. Manual publication hygiene review was limited and is not a secret scan. The existing screenshot assets are RC2-labelled; no real user document/audio was added.

**Release decisions:** retain local isolated evaluation at 13004. Do not promote to production at 3000 until an owner accepts/remediates security and licensing risks and the necessary product acceptance is complete. Public source and especially API image distribution are blocked pending security/license/privacy/identity decisions. No public hosting is appropriate for this unauthenticated single-user prototype. No public repo, image, video, or hackathon entry was published.

## Final release gate status

| Gate | Status | Smallest next action / owner | Local promotion | Public distribution/submission |
| --- | --- | --- | --- | --- |
| FR-01 current identity | VERIFIED | None | — | — |
| FR-02 source/data preserved | VERIFIED | Keep unrelated dirty recovery files separate | — | — |
| FR-03 Hindi playback | VERIFIED (browser event) | Owner reports audibility | Not a blocker alone | Human claim pending |
| FR-04 English behavior | VERIFIED (browser event) | Owner reports audibility | Not a blocker alone | Human claim pending |
| FR-05 audible to person | EXTERNAL_PREREQUISITE | Owner uses speaker test and reports what they heard | Blocks voice promotion claims | Blocks demo claims |
| FR-06–09 mic/promises/confirmation/correction/teach-back | EXTERNAL_PREREQUISITE | Owner completes first half of [acceptance session](final-human-acceptance.md) | Blocks voice-led promotion claims | Blocks voice-native demo claims |
| FR-10–11 guidance/physical camera | IMPLEMENTED_NOT_VERIFIED / EXTERNAL_PREREQUISITE | Owner captures two pages, or identifies upload fallback honestly | Blocks camera claim | Camera claim blocked |
| FR-12–18 findings/evidence/ConsentLoop/revision/clarification | PARTIALLY_VERIFIED | Owner completes V1/V2/teach-back on 13004; preserve unclear OCR as uncertain | Blocks full workflow promotion claims | Blocks full-workflow demo claims |
| FR-19–20 media cleanup/permission denial | IMPLEMENTED_NOT_VERIFIED | Owner verifies browser indicators; optionally test deny/retry and record fallback | Required before hardware promotion claims | Required before hardware claims |
| FR-21 responsive | PARTIALLY_VERIFIED (prior RC2 only) | Review current candidate at 320/390/768/1280 CSS px | Not a local runtime blocker | Include limitation or review before presentation |
| FR-22 keyboard/accessibility | PARTIALLY_VERIFIED | Complete keyboard journey; perform VoiceOver only if available; no WCAG claim | Not a local runtime blocker | Accessibility claims remain blocked |
| FR-23–24 tests/source | VERIFIED within scope | None; current suite evidence is reported above | — | — |
| FR-25 existing security facts | PARTIALLY_VERIFIED | Reuse evidence; no prohibited rescan | Keep isolated | Disclose residuals |
| FR-26 residual security decision | BLOCKED on owner/security review | Decide remediation or explicit risk acceptance for intended scope | Blocks production promotion | Blocks public source/image distribution |
| FR-27 licensing | BLOCKED on owner/legal review | Resolve PyAV/native notices, PDFium bundle, MIT scope, historical PyMuPDF | Blocks promotion where affected artifacts are redistributed | Blocks public source/image distribution pending decision |
| FR-28 Git identity | BLOCKED on owner choice | Decide historical metadata vs authorized future author identity; do not rewrite history without authorization | Not a runtime blocker | Blocks public source publication |
| FR-29 repository hygiene | PARTIALLY_VERIFIED | Review tracked source and sensitive artifacts; no secret scanner result | — | Blocks publication until reviewed |
| FR-30 README | VERIFIED as updated draft | Owner checks copy before use | — | — |
| FR-31 pitch deck | PARTIALLY_VERIFIED | Capture genuine current screenshot after acceptance; review all pages/device rendering | — | Deck can be reviewed as draft only |
| FR-32–33 real demo/duration | EXTERNAL_PREREQUISITE | Record genuine interaction, review privacy and keep ≤180 seconds | — | Required video is absent; blocks submission |
| FR-34 public GitHub | NOT DONE | Create/authorize after identity, privacy, security, license decisions | — | Required publication not complete |
| FR-35 YouTube | NOT DONE | Publish only after actual video review and authorization | — | Required publication not complete |
| FR-36 submission | NOT DONE | Owner chooses theme and completes one official submission after required assets | — | Not ready |
| FR-37 final owner review | EXTERNAL_PREREQUISITE | Review this report and the real acceptance outcomes | Blocks final production decision | Blocks submission readiness |

## Genuine remaining owner actions

1. Open `http://127.0.0.1:13004` directly in the browser. Run **Test speaker** and **Replay** in Hindi and English, and report whether you actually hear each. The current tab is left on a fresh case without a mic/camera prompt.
2. Complete [the single acceptance session](final-human-acceptance.md) with fictional data. Personally grant mic/camera only if you choose; write actual outcomes into its table. If you use upload instead of camera, label it upload fallback.
3. Review security findings and obtain the required security-owner decision; resolve PyAV/FFmpeg/x264/x265, PDFium/native/model notices, MIT source scope, and historical PyMuPDF distribution with the appropriate legal/owner review. Do not distribute affected images before this decision.
4. Review Git author history and repository contents. Choose an authorized public identity/strategy; no identity has been invented and no history has been rewritten.
5. After human and distribution gates, capture genuine candidate screenshots, review the pitch deck/README, record the real ≤3-minute video, choose the theme, and authorize any GitHub/YouTube publication or final submission.

Until those owner actions are resolved, this remains a local evaluation candidate, not a release-ready product or submission package.
