# Directive 17 offline speech acceptance

November 29, 2026. The owner session remains on [localhost port 13016](http://127.0.0.1:13016/)
with API `16197ab` and web `ca5769b`. The candidates on 13005 and 13015 remain
healthy with their previous images. Directive 17 source was exercised with an
isolated Compose project and an ephemeral loopback relay. The owner session and
its case storage were left in place. [Runtime identities and raw results](voice-evaluation-results-d17.json)

## Human acceptance

The owner indicated they would run the checks. No transcripts, timing notes,
audibility observations, or physical camera results have been received. The
counts below contain **zero human recordings**. The 20 fictional scenarios use
three installed synthetic voices. Hindi and Hinglish examples represent only the
individual clips tested here. A second consenting speaker can use the same IDs.
[H1–H13 owner sheet](final-human-acceptance.md#natural-speech-and-result-capture)

Use a temporary case on port 13016 to record natural Hindi, Hinglish, and English
control attempts. The existing sheet captures the reference words, exact displayed
transcript, proposed terms, intended and observed action, review, confirmation,
and any premature state change. Record stop-to-result latency if practical and
personally check hearing, live microphone, two-page capture, and media cleanup.
Use the fictional agreements and record the walkthrough after acceptance. Raw audio
can stay private. [Scenario catalog](voice-evaluation-d17.json)

## Controlled model comparison

The new set has 20 audio turns, comprising 3 English, 6 Hindi, and 11 Hinglish.
Thirteen test financial promises or corrections and seven test other conversation
turns. All recordings were decoded as mono 16 kHz PCM. Both Faster-Whisper 1.1.0
models ran in Docker `--network none` on Linux ARM64 CPU, four threads, requested
`int8`, effective `int8_float32`, beam 3, VAD enabled, and no initial prompt or
hotwords. The explicit-language profile uses Hindi or English on the monolingual
reference groups and keeps auto detection on Hinglish. A forced language label
does not measure the recognizer's ability to identify that language.

| 20-turn set | Tiny auto | Tiny explicit profile | Small auto | Small explicit profile |
| --- | ---: | ---: | ---: | ---: |
| Complete turns | 5/20 | 5/20 | 6/20 | 6/20 |
| English complete turns | 3/3 | 3/3 | 3/3 | 3/3 |
| Hindi complete turns | 0/6 | 0/6 | 1/6 | 1/6 |
| Hinglish complete turns | 2/11 | 2/11 | 2/11 | 2/11 |
| Correct intent/action | 6/20 | 6/20 | 7/20 | 7/20 |
| Exact financial proposals available for review | 2/13 | 2/13 | 2/13 | 2/13 |
| Exact expected numbers in context | 1/9 | 1/9 | 1/9 | 1/9 |
| ASR transcript review | 9/20 | 9/20 | 4/20 | 3/20 |
| Wrong financial value proposals | 0 | 0 | 0 | 0 |
| Median inference, ms | 428 | 366 | 1,925 | 1,720 |

Both exact financial proposals were English. The Small auto profile recovered a
request for a Hindi explanation and a correct teach-back. It lost a Hinglish
camera request that Tiny routed. Neither model preserved the Hindi financial
negation, conditional waiver, deduction timing, or either material correction in
this set. Both recognized the English mandatory-insurance control. Automatic
word edits dropped from 136 to 116 against 171 written reference words. The word
metric penalizes orthographic and script differences. Exact financial proposals
also require category, interpreted value, unit, negation, and applicable condition
or collection method. A correct intent without the right value is an incomplete
turn. Replays exercised the product classifier and parser with fictional case
snapshots. Their state mutation and browser timings are recorded separately.

| Resource on 20-turn run | Tiny | Small |
| --- | ---: | ---: |
| Cold initialization | 366 ms | 4,648 ms |
| Peak Linux process RSS across both profiles | 464 MiB | 1,649 MiB |
| Four model assets on disk, logical bytes | 78,203,619 | 486,212,372 |
| Allocated bytes in retained-model evaluation | 78,209,024 | 486,219,776 |

Cold initialization and peak are from single measured processes, including their
model bytes and runtime. The retained nine-clip runs initialized in 286 ms for
Tiny and 1,256 ms for Small, so cold load depends on host and cache state.

### Retained nine-clip comparison

| Profile and measurement source | Exact financial proposals | Correct routed intents | ASR transcript review | Median latency |
| --- | ---: | ---: | ---: | ---: |
| Tiny historical beam 1 with hotwords | 1/8 | 2/9 | 7/9 | 462 ms, decode plus inference |
| Tiny historical beam 3 auto | 2/8 | 3/9 | 4/9 | 397 ms, decode plus inference |
| Base historical beam 3 auto | 3/8 | 3/9 | 1/9 | 663 ms, decode plus inference |
| Tiny matched beam 3 auto | 2/8 | 3/9 | 4/9 | 443 ms, inference |
| Small matched beam 3 auto | 3/8 | 4/9 | 2/9 | 1,888 ms, inference |

Base's measurements are historical. The matched pair reran only Tiny and Small
using the same retained WAVs. Small's additional financial result was the mixed
optional-insurance and zero-fee turn. It recovered zero of the four Hindi financial
controls and missed the camera intent. A low-confidence correction transcribed
₹100,000 in place of the expected ₹150,000 and went to transcript review without
exposing a proposal. [Directive 16 results](voice-evaluation-results.json)

### Model and adaptive decision

**Keep automatic Tiny as the runtime default.** It is usable for the verified
English controls and editable review workflow. The current evidence falls short
of dependable Hindi or Hinglish financial speech. Small is a verified local
benchmark asset. Its result on the newer financial set, additional runtime cost,
and missing human evidence leave it outside the application deployment. Forced
monolingual profiles produced no additional exact proposals in the new set.

The two-pass replay used actual model outputs and ran a secondary pass in the
simulation when Tiny's ASR guard fired or a routed financial turn lacked a usable
proposal. A secondary result with conflicting terms, uncertainty, or no usable
interpretation stayed in review. The secondary would run on 10/20 turns. This
recovered one teach-back, moved the complete result from 5/20 to 6/20, left exact
financial proposals at 2/13, and increased median sequential inference to 1.51 s.
This was a decision replay. The runtime still loads one model. The evidence and
available representative human data do not justify custom training.

Tiny is pinned to `d90ca5fe260221311c53c58e660288d3deb8d356`. The isolated Small
assets are pinned to `536b0662742c02347bc0e980a01041f333bce120` with a 483,546,902-byte
weight file. Its SHA-256 and corresponding model LFS entry match. The three
ancillary files match their pinned Git blobs and are recorded with SHA-256 hashes.
The conversion declares MIT. Release and redistribution review is still open.
[Pinned Small files and model license](https://huggingface.co/Systran/faster-whisper-small/tree/536b0662742c02347bc0e980a01041f333bce120)

## Financial integration changes

Replaying the 20 reference texts through the product improved complete turns from
17/20 to 20/20, with exact financial interpretations moving from 11/13 to 13/13.
An explicitly named processing fee can retain the eligibility condition or the
loan-deduction mechanism without an invented amount. VoiceGuide routes spoken
percentages, targeted corrections, and a compound finish request to review. A
contextual `amount` correction requires an existing targeted principal. Teach-back
answers stay separate from revisions to reported terms.

The prior build could turn an ambiguous fee phrase into a partial ₹1 fee and an
unrelated ambiguous principal. The new API binds the ambiguity to the local
financial category and pauses the update when existing terms would be affected.
The isolated API regression returned HTTP 422 and left the confirmed fee and
principal unchanged. The VoiceGuide handler keeps rejected speech available for
editing. A previously supported initial amount suggestion remains subject to
explicit revision-bound review.

## Offline and browser verification

- **135 backend tests passed** with networking disabled. **19 frontend tests** and
  the production build passed. The focused frontend rerun covered the final
  teach-back routing change.
- The browser used a real MediaRecorder with a controlled injected audio track.
  The uncertain control made zero claim or confirmation requests and left the
  transcript editable. Stop-to-review took 1,146 ms. The generated English loan,
  zero processing fee and optional insurance appeared after 617 ms from stop and
  still required explicit confirmation. These two timings include app interaction
  and UI polling with synthetic recordings. The other benchmark timings are
  compute-only.
- A camera request offered the normal capture interface. An actual image-only
  two-page upload ran local OCR and cited the ₹3,000 processing fee. Device-local
  Hindi and English playback emitted start and end. Replay and cancellation
  worked. The wrong and correct teach-back stayed independent of the finding.
  V2 resolved the fee, retained the insurance issue, added the administration
  charge, and produced a 1,141-byte receipt after clarification.
- The isolated restart became ready in 1,131 ms, preserved the 1,006-byte saved
  PDF byte-for-byte, discarded a temporary case and reloaded local ASR. The test
  removed its temporary data and verified an empty API `/tmp`. The runtime stayed
  on the internal Compose bridge, with read-only roots, all capabilities dropped,
  no-new-privileges, telemetry opt-outs, and no published container port.
- The browser made 18 localhost page requests and no external page request beyond
  the deliberately rejected negative control. The proxy rejected 18 browser
  background requests. The host and installed speech-service traffic were outside
  this observation.

## Reproduce and review

The generation and network-disabled benchmark procedure is in
[Directive 16's reproduction steps](voice-optimization.md#reproduce-the-held-out-measurements).
Substitute `verification/voice-evaluation-d17.json` and add `--profile plain` and
`--profile reference-language` for this comparison. Use only verified Small
assets on an explicit read-only mount with `--model /small` when testing Small.
`replay_voice_intents.mjs` consumes the manifest and benchmark JSONL or the literal
`reference` for typed replay. `replay_voice_outcomes.py` consumes the routed JSONL
with the application backend on `PYTHONPATH`. Its in-process timing excludes
browser and transport overhead.

Live speech, audibility, physical capture, and the owner-recorded demonstration
remain open. The managed Deep Scan remains blocked. The four inherited Debian
findings and the model and dependency redistribution review remain open. The
updated source was verified in isolation without replacing the owner session or
publishing any images, weights, or submission. [Existing security and licensing status](offline-edition.md#network-observation-and-remaining-gates)
