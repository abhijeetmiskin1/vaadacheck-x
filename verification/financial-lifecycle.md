# Directive 21 local financial lifecycle

## Checkpoints

The isolated branch is `directive-21-financial-lifecycle`. The advanced
[evaluation preview](http://127.0.0.1:49855/) uses API `24afb17` and web
`1765559`, a new loopback relay, and a separate Docker project and SQLite volume.
The [competition candidate](http://127.0.0.1:63361/) and the
[Directive 20 preview](http://127.0.0.1:61921/) still responded with API
`4f5427a` and `500ed9d` respectively. Android remains paused at `9e4ac9e`.

## Targeted assessment and implementation

| Existing mechanism | New behavior and boundaries |
| --- | --- |
| Financial terms and source pages | Cost analysis reuses the extraction and evidence model. A narrow adapter accepts explicit gross, aggregate deductions and repayment conventions. |
| Agreement versions and case storage | Independently classified supporting records link to a specific agreement with explicit confirmation. They keep their own IDs and hashes. Upload preserves the active agreement. |
| Original finding and teach-back | A collection question distinguishes documented deduction, separately collected charge, and unknown timing. An answer leaves the finding intact. Changed dependent terms invalidate their checks. |
| Existing clarification prompts | Local drafts, edits, user-reported sharing and supplied responses form an append-only history. Linked evidence leaves the underlying finding available for review. |
| Existing text receipt | Selectable JSON export uses field allowlists and an independently retainable digest. The default contains confirmed values, document references and structured findings. |
| Voice intent routing | New cost, evidence, scenario and timeline actions reuse typed dispatch. Pause-based completion, explicit confirmation and uncertainty review remain active. |

### Calculation contract

`GET /api/cases/{id}/costs` returns the active agreement ID, version and hash,
normalized terms, charges, and metrics for disbursement, repayment, and APR.
Each metric carries classification, inputs, method, assumptions, missing facts,
unit, and rounding. Supported classifications are `DOCUMENT_SUPPORTED`,
`CONDITIONAL`, `USER_ASSUMPTION`, `ESTIMATE`, and `INSUFFICIENT_EVIDENCE`.

Currency uses Decimal. Net uses an unconditional stated amount, or an explicit
gross amount and complete supported deductions. Conflicting sources abstain.
The repayment estimate requires explicitly documented fixed-rate, equal monthly
reducing-balance installments, starting after one month with no grace period or
balloon. Display rounds half up to two places. Total uses the unrounded
installment. Documented APR is distinct from the nominal rate. Computed APR
needs explicitly complete cash flows. V1 leaves net unknown and requests fee
deduction evidence. The separate complete sample yields ₹97,000 net, ₹8,884.88
EMI and ₹1,06,618.55 total. APR remains unknown in that sample.

`POST /api/cases/{id}/scenarios` accepts a hypothetical processing fee,
collection method, and insurance condition. It returns a separate flagged
scenario derived from the agreement without writing to case storage. Missing
dependencies remain visible. Rate and term overrides are deferred.

### Evidence contract

`POST /api/cases/{id}/supporting-documents` requires a same-case agreement ID,
explicit confirmation and a matching source/relationship pair. A disclosure or
sanction letter supplements, a completed disbursement receipt records an event,
and a written clarification clarifies. `GET /api/cases/{id}/lifecycle` returns
the attached references, cited comparison results, document events and
clarification records. The synthetic receipt's ₹97,000 differs by ₹3,000 from
the agreement's explicit ₹1,00,000 net on the same basis. Its category remains
an unexplained difference. Unsupported stages and unclassifiable amounts remain
open. Timeline coverage is limited to recorded document events.

`GET /api/cases/{id}/evidence-package` accepts repeated `include` parameters.
Full files, filenames, and transcript history are excluded. Optional quotations
and recorded responses may contain sensitive text. The SHA-256 response header
covers the exact exported bytes. Verify later against an independently retained
digest with `python3 verification/verify_evidence_package.py PACKAGE DIGEST`.
This establishes a byte match relative to that digest. Authenticity and authorship
require separate evidence.

## Verification

- **VERIFIED** The backend suite plus shared web financial fixture passed 195
  tests in a network-disabled container. The frontend suite passed 24 checks.
- **VERIFIED** The Chromium walkthrough used the existing fictional English
  clip and automatic pause completion. The audio track ended, a local reply
  started, and explicit confirmation was separate. The complete flow checked V1,
  supporting disclosure, V2, a ₹98,000 assumption-only scenario, both collection
  teach-back answers, the ₹3,000 receipt difference, and clarification.
  The JSON download was 7,776 bytes. Its digest matched and rejected modified
  bytes. Chromium passed 320, 390, 768, 1280 and 1440 px checks. A deliberate
  foreign-origin request was blocked, with zero other application egress or
  page errors. Browser and host speech daemons are distinct scopes.
- **VERIFIED** The isolated API restart preserved the saved lifecycle and exact
  export bytes. Both original supporting files matched their recorded hashes.
  The fictional case was deleted after verification.
- **VERIFIED** The image bridge is internal and isolated. Both containers have
  read-only roots, no published ports, dropped capabilities, and no new
  privileges. A direct container egress control returned network unreachable.
- **VERIFIED** Fresh extraction used identical inputs and fingerprints. Across
  five samples per image, native PDF median was 0.24 → 0.22 ms and fresh two-page
  OCR was 504.83 → 511.73 ms. Maxima were 1.03 → 0.92 ms and 524.52 → 515.33 ms.
  Single API import was 403.12 → 410.09 ms. Peak extraction-process RSS was
  137,304 → 137,240 KiB. Web JS and CSS grew from 281,566 to 328,016 bytes,
  or 86,502 to 98,579 bytes compressed. Fresh OCR timings are comparable.
- **VERIFIED** Five warm relay requests each gave median/max of 5.14/9.52 ms
  for costs, 8.82/9.66 ms for lifecycle, 3.92/4.23 ms for scenarios, and
  7.71/8.34 ms for export. These routes have no previous counterpart. The
  controlled clip ended 1,888 ms before proposals. Timeline paint and
  comparable prior-browser speech latency were outside this run.

[Raw verification and timings](financial-lifecycle-evidence.json)

## Execution and release gates

`/root/finance21` owned cost arithmetic and reviewed receipt reconciliation.
`/root/evidence21` owned case lifecycle and independently reviewed financial
qualification. `/root/product21` owned the web integration and verified the
frontend build and tests. The three workers ran concurrently. The lead owned
the API glue, guarded document adapter, deduction teach-back, portable export
backend, fixtures, deployment, and integrated verification. Source was combined
in `24afb17`, with voice and export follow-up in `1765559`.

**EXTERNAL** Owner H1–H13, physical camera and microphone results, actual
audibility, and a recorded and timed genuine demonstration remain open. Use the
protected build for the competition workflow. Hindi/Hinglish recognition remains
limited. [Owner worksheet](final-human-acceptance.md)

**BLOCKED** Four inherited Debian package findings, PyAV/FFmpeg redistribution
obligations, and managed Deep Scan `BLOCKED_EXTERNAL_PERMISSION_PROFILE` remain
open. Public source, images, weights, and Android distribution require the
applicable clearance and owner authorization. No submission or publication was
performed. [Prior release gates](final-release-closure.md#distribution-decisions)

**DEFERRED** Android work, bank integrations, payment-schedule reconciliation,
automated reminders, and regulatory interpretation.
