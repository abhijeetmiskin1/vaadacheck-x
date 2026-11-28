# VaadaCheck X RC2 acceptance and release report

Date: 2026-11-28 (Asia/Kolkata) · Candidate: `1.0.0-rc.2` · Candidate engine: `1.0.0-rc.2-core-rules`

**Release state: blocked from production promotion and public submission.** The committed candidate works through browser agreement revision comparison, but unresolved high OS advisories, owner licensing/identity review, and human/device acceptance remain. This report separates automated, browser, synthetic, and human evidence.

## Source, runtime, and preservation

- Branch: `main`. Application source checkpoint: `7a867788525c5cfd065c53f4e03e46ec0ce8d6e9` (`fix: remove responsive progress overflow`). The 320–768 px workflow-progress overflow was fixed and committed. Acceptance documentation and final artifacts are included in the local release package; no public remote or tag was created.
- Candidate: isolated Docker Compose project `vaadacheck-x-rc1` at `http://127.0.0.1:13003`, loopback-only, Linux ARM64. Health reports RC2, the source commit/build fingerprint, and storage ready. Exact final image digests and scan bindings are in [`verification/sbom/rc2/README.md`](sbom/rc2/README.md).
- Production remains `0.4.0` / `0.4.0-core-rules` at `http://localhost:3000`; its active PDF library is PyMuPDF `1.25.1`. The separate `http://127.0.0.1:13002` handoff candidate remains untouched. Neither candidate was promoted. Named production, handoff, and isolated candidate volumes were preserved; no persistent volume was deleted.
- RC2 uses `pypdfium2==5.15.0`. PyMuPDF is absent from the RC2 API runtime and current Python application/active scripts. Remaining mentions are historical documentation, the older production image, and Git history; no history rewrite was made. The existing `v0.1.0` tag remains unchanged; no RC2 tag or remote exists.
- Git author/committer metadata is still machine-generated with a `.local` email domain. The source commit is local; public identity review is open and the history must not be published until resolved. No production credentials or new secrets were added.

## Build and automated verification

- RC2 was rebuilt from a fresh `git archive` of the committed source, with no `.env` or SQLite database in the archive, using Compose `--env-file /dev/null` and `build --no-cache --pull`. This was a same-host Apple Silicon/Linux ARM64 build, not an independent-machine reproducibility check. The pinned Whisper tiny model was downloaded at the recorded revision.
- Backend suite from the source archive: **63 passed**. Frontend TypeScript/Vite production build passed. `npm audit --omit=dev --audit-level=moderate`: **0 vulnerabilities** for production npm dependencies.
- Docker Scout v1.27.0 inventories and full SARIF scans are in [`verification/sbom/rc2/`](sbom/rc2/). The API scan found 5 high, 18 medium, 91 low, and 2 unspecified findings; no critical. It reports five high Debian `expat`/`libxml2` findings with no fixed versions. The web scan reports one high `musl` finding. [Alpine’s official tracker](https://security.alpinelinux.org/vuln/CVE-2026-107891) marks the installed `musl 1.2.6-r3` fixed for Alpine 3.24; Scout’s generic `1.2.6-r6` threshold appears branch-specific. The raw SARIF is retained without suppression. The five API highs remain unresolved and block promotion/public distribution pending fixes or security-owner review. This is not a complete security audit.
- SBOMs cover detected Linux ARM64 image packages and the production frontend lockfile. They do not inventory Whisper model weights as package components, establish legal clearance, or cover an x86-64 image. A limited source/history token-pattern review previously found no matches, but no dedicated Gitleaks/TruffleHog scan was completed; secret-history review remains limited.

## Live browser and accessibility evidence

- Browser V1→teach-back→V2 workflow completed against the isolated RC2. V1 evidence showed INR 3,000 processing fee and mandatory insurance against the confirmed report of zero fee/optional insurance. An incorrect zero-fee explanation returned `MISUNDERSTOOD`; “three thousand rupees” returned `UNDERSTOOD`, while the contradiction stayed open. V2 resolved the processing-fee discrepancy at INR 0, retained the mandatory-insurance difference, and surfaced a new INR 500 administration fee with its page quotation and clarification question.
- After the committed rebuild, browser upload of the image-only fictional scan extracted `LOAN AGREEMENT`, `Processing fee: INR 3000`, page 1, and local OCR confidence metadata. Comparison surfaced the fee difference with its citation. OCR runs locally. Exact region highlighting is not implemented; extracted-page navigation/citations are page-level. Opening the original PDF link was not separately accepted.
- A keyboard-only pass typed the promise and confirmed the extracted claims with a visible focus state. It did not exercise the entire application end to end by keyboard. The browser accessibility tree exposed headings, controls, statuses, and confirmation state; no VoiceOver or other screen-reader acceptance was performed.
- Responsive layout was checked in Chromium at viewport widths 320, 360, 390, 430, 768, and 1280 CSS px. After the progress-navigation fix, document scroll width matched each viewport width. This is browser viewport evidence, not physical mobile-device acceptance.
- After comparing V2 against confirmed claims, receipt `.txt` download contained the current V2 findings, page evidence, administration-fee clause, and clarification question. Copy was also verified in local Chromium with explicit clipboard permissions: readback contained the current fee and new administration-fee summary. This is automated-browser verification, not acceptance on the presentation browser. Browser/device voices and live VoiceAction were not accepted.

## Privacy, distribution, and submission artifacts

- The default Compose deployment is loopback-only and key-free. Core verification does not call a cloud LLM. Audio is sent to the local API for offline transcription. Temporary cases exist in API memory and clear on idle expiry or API restart; saved cases/documents live in the local named volume. The app has no account authentication or multi-user isolation and is not safe for public/LAN hosting.
- pypdfium2's authentic 5.15.0 wheel notices are preserved under `licenses/pypdfium2-5.15.0/`; ReportLab's development notice remains under `licenses/reportlab-4.5.1/`. This is notice preservation, not legal clearance. The project `LICENSE` remains MIT and applies to project-authored material only. PDFium/native package/model redistribution, older PyMuPDF history, and intended publication scope require owner/legal review.
- README, fictional V1/V2 agreements, scanned fixture, demo script, and nine-page pitch deck are maintained. Actual RC2 browser screenshots are stored in `submission/screenshots/`; the revision screenshot is embedded in the README and deck. Deck text is selectable; final target-device presentation review remains open.
- No public repository, YouTube video, competition submission, release tag, or production promotion was created. No rehearsal/recording was completed. The authenticated competition dashboard and current submission fields were not reviewed.

## Release gate matrix

| Gate | Status | Evidence / smallest next action |
| --- | --- | --- |
| Source/runtime identity | VERIFIED | `main`, commit above, RC2 health/build fingerprint; production remains V0.4.0. |
| Preservation/isolation | VERIFIED | Separate candidate port/volume; production and 13002 untouched. Keep candidate isolated until gates close. |
| PDFium migration | VERIFIED IN RC2 | RC2 runtime uses pypdfium2 5.15.0; production still PyMuPDF 1.25.1. |
| Human microphone & spoken correction | EXTERNAL_PREREQUISITE | User grants permission and completes Hindi/Hinglish correction on intended device at **13003**. Not performed; blocks official voice-acceptance claims. |
| Spoken teach-back | EXTERNAL_PREREQUISITE | User answers the fee question aloud on 13003; typed answers do not substitute. Blocks human voice acceptance. |
| Browser V1/V2 & ConsentLoop | VERIFIED | Fee and insurance findings, incorrect/correct teach-back, V2 fee resolution and new admin fee checked. |
| Browser scanned OCR | VERIFIED | Final candidate browser upload recovered the INR 3,000 fee clause; page 1, local OCR method/confidence, and comparison evidence were visible. |
| Evidence navigation | PARTIALLY VERIFIED | Page number, clause quotation, and extracted page text work; no exact-region highlight, original-file direct-open acceptance pending. |
| Receipt copy/export | VERIFIED IN CHROMIUM | V2 `.txt` included current comparison and evidence; clipboard readback included fee and new administration-fee summary with test-granted browser permissions. Recheck on the presentation browser. |
| Keyboard/accessibility | PARTIAL | Promise typing/confirmation and accessibility tree checked; full keyboard journey and VoiceOver remain open. |
| Responsive/mobile | VIEWPORT PASS | No horizontal overflow at six tested widths after fix; physical device and assistive-tech acceptance remain open. |
| Dependency security | BLOCKED | Five API high advisories remain unresolved. The raw web musl alert is retained, but Alpine’s official 3.24 tracker marks the installed r3 fixed. Review the five API alerts or remediate before promotion. |
| Licensing & notices | BLOCKED | Notices present; PDFium/native/model and historical PyMuPDF redistribution scope need owner/legal clearance. |
| Git identity/privacy | BLOCKED FOR PUBLICATION | `.local` author/committer metadata and historical secret scan require owner review; no remote/public review. |
| Clean deployment | VERIFIED ON ARM64 | Fresh source archive, `/dev/null`, no-cache/pull build; no x86-64 or independent host. |
| Production promotion | NOT DONE | Keep V0.4.0 on port 3000 until security, license, and human acceptance gates close. |
| Candidate cleanup | RETAINED FOR HUMAN ACCEPTANCE | The isolated 13003 candidate remains running for the fresh microphone permission action; test cases are transient and are cleared by the final API restart. Its volume is separate and preserved. |
| README/deck screenshots | PREPARED | Real V2 screenshot included; target-device visual review still needed. |
| Rehearsal/dashboard/submission | NOT DONE | Human rehearsal, current dashboard review, publication authorization, and final form entry remain. |

## Required human actions

1. Open `http://127.0.0.1:13003` in the target browser, grant its microphone permission, and complete the requested Hindi/Hinglish spoken promise, correction, and fee teach-back. This is a fresh origin from the earlier 13002 handoff.
2. Review clipboard behavior and the deck on the actual presentation device; complete VoiceOver/screen-reader and physical mobile checks if those are part of the submission claim.
3. Resolve the six high OS advisories and complete legal review of notices, MIT scope, model/native assets, and historical source distribution. Review and correct Git author metadata before any public push.
4. Rehearse and record the ≤3-minute demo, review the authenticated competition dashboard, then provide explicit authorization before public repository/video publication or submission.

Until these are complete, the candidate is usable for local evaluation but is **not submission-ready**. No unsupported completion percentage is assigned.
