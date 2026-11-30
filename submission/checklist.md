# RC2 release and submission checklist

The [Directive 18 final handoff](../verification/final-release-closure.md#directive-18-final-offline-evaluation) carries the current candidate, submission artifacts, and decisions. The checklist below records the historical RC2 checkpoint.

## Verified locally

- [x] Source is on `main`; responsive progress navigation fix committed as `7a867788525c5cfd065c53f4e03e46ec0ce8d6e9`.
- [x] Fresh-source archive contains no `.env` or SQLite files; RC2 no-cache Docker build completed on Linux ARM64.
- [x] Isolated candidate runs at `http://127.0.0.1:13003`; production port 3000 and the earlier 13002 handoff were left untouched.
- [x] API health reports RC2, the expected source commit/build fingerprint, and ready storage; candidate uses a separate named volume.
- [x] Backend suite: 63 passed. Frontend production build passed. `npm audit --omit=dev --audit-level=moderate`: 0 reported vulnerabilities.
- [x] API/web image SBOMs, frontend production-lock SBOM, and full Docker Scout SARIF reports are in `verification/sbom/rc2/`.
- [x] Actual browser V1 → teach-back → V2 workflow: V1 fee/insurance mismatches, incorrect/correct teach-back statuses, resolved INR 3,000 fee, remaining mandatory-insurance difference, new INR 500 administration fee.
- [x] Browser OCR, keyboard confirmation, V2 receipt/export, and six final-candidate viewport widths are recorded in `verification/acceptance-report.md` with limits.
- [x] Genuine RC2 browser screenshots are in `submission/screenshots/`; README and pitch deck include the revision findings.
- [x] Fictional V1/V2 agreements, scanned fixture, demo script, and current nine-page pitch deck are present.
- [x] No public remote, video, release tag, or competition submission was created.
- [x] Proposed project/repository/YouTube metadata and verified fictional values are drafted in [`metadata-draft.md`](metadata-draft.md); real public URLs remain blank.
- [x] `.DS_Store` is ignored by the repository rule and the existing local file was preserved.
- [x] Candidate accessibility tree and keyboard focus order were inspected on 13003; focus reached the promise text entry and upload control. This is not a full keyboard journey or VoiceOver acceptance.

## Release blockers

- [ ] Resolve or obtain security-owner review of four Debian package-level affected findings; preserve the five raw HIGH records, including the absent Python-binding CVE. Codex Security Deep Scan is `BLOCKED_EXTERNAL_PERMISSION_PROFILE`; no scan started or substituted. The raw web musl alert is retained and Alpine marks the installed 3.24 package fixed.
- [ ] Complete legal/license review of PDFium bundled notices, model/package obligations, intended source history, and the existing MIT project license scope.
- [ ] Review locally generated Git author/committer metadata before publishing; the current automatically generated email uses a machine-local domain.
- [ ] User completes one human Hindi/Hinglish microphone session on the candidate at 13003 with promise, correction, V1 evidence navigation, wrong/right teach-back, V2, and final spoken clarification. No permission was granted or speech simulated; the browser tool had no manual transfer operation in this session.
- [ ] Complete VoiceOver/screen-reader and physical mobile review. Browser viewport checks do not establish device acceptance.
- [ ] Recheck copy/export on the presentation browser. Copy readback and V2 `.txt` contents passed in local Chromium with explicit clipboard permissions; human-device acceptance remains open.
- [ ] Rehearse and record the real demonstration (maximum three minutes), review the target-device deck, and check current competition dashboard fields.
- [x] Reviewed the existing authenticated dashboard: one voice-first core flow, choose one of five themes; public GitHub code that runs without secret keys; public/unlisted YouTube demo up to 3 minutes; PDF deck; optional live-link bonus; one team submission due 30 Nov 2026, 11:59 pm. See [`metadata-draft.md`](metadata-draft.md). No submission form was opened or submitted.
- [ ] Owner chooses the final theme and authorizes the public repository/video/submission only after security, licensing, identity, and human acceptance gates close.
- [ ] Obtain explicit authorization before publishing a repository/video or submitting to the competition.

The app is not submission-ready while these gates remain open. See the [acceptance report](../verification/acceptance-report.md) for exact evidence and smallest next actions.
