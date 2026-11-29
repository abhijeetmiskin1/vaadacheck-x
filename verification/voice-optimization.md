# Directive 16 voice optimization

Local evaluation on November 29, 2026. The isolated voice probe uses API
`16197ab` and web `ca5769b` at [localhost port 13016](http://127.0.0.1:13016/).
The established offline candidate is still API `c2b6ab8` and web `3fc23ad` on
port 13015. The earlier candidate is still on port 13005. The probe has its own
Compose network and volume. The API and web images stayed healthy after final
validation.

## Recovered Hindi failures

All eight recordings were recovered as mono, 16 kHz, signed 16-bit PCM WAVs.
They were generated with local macOS speech voices. The intended meanings can
be recovered from the fixture labels and prior notes. The exact original
synthesis strings were not retained. With each file, the API decoder reproduced
the source samples and Faster-Whisper's decoder output exactly. The historical
ASR settings produced mixed-script garbage or unreliable words before financial
interpretation. Seven were detected as Hindi and one as Urdu. Seven triggered the
low segment-score guard, including one that also triggered the language confidence
guard. The Urdu result triggered the unsupported-language guard. All eight went
to transcript review.

The old profile used beam 1, VAD, automatic language detection, a long mixed
Hindi/English hotword list, no initial prompt, and no previous-window conditioning.
The current profile keeps automatic detection and VAD, uses beam 3, and omits
the hotword list. The recovered eight went from 8/8 needing transcript review to
5/8. Two of the three clear clips produced structured proposals of ₹100,000 and
₹0 with both values pending confirmation. The remaining clear clip provided no
usable administration charge and routed to clarification. Median inference time
for these eight was 4,073 ms before and 622 ms after, excluding audio decoding
and initialization. In a separate six-clip factor check, prompted beam 3 took a
median 2,300 ms, unprompted beam 1 took 668 ms, and unprompted beam 3 took 382 ms.
Disabling VAD showed no material difference on the recovered clips in the forced
Hindi profile. Forced Hindi supplied `hi` even for the corrupt mixed correction,
obscuring the very evidence the application uses to request review.

| Recovered fixture | Prior disposition | Optimized disposition |
| --- | --- | --- |
| One-lakh loan | Review for low segment score | ₹100,000 principal proposed |
| One-and-a-half-lakh loan | Review for low segment score | Review for low segment score |
| ₹3,000 processing fee | Review after Urdu detection | Review after Urdu detection |
| ₹500 charge | Review for low segment score | Clarification, with no charge proposed |
| 12.5% interest | Review for low segment score | Review for low segment score |
| Zero processing fee | Review for low segment score | ₹0 processing fee proposed |
| Insurance not compulsory | Review for low segment score | Review for low segment score |
| Fee deducted from loan proceeds | Review for low language and segment scores | Review for low language and segment scores |

Typed controls exposed a second problem in language interpretation. Scoped term
and number parsing now handles Devanagari and Romanized loan, fee and interest
expressions, fee corrections, negated insurance, deduction without a supplied
amount, and common Hindi postpositions in conditional waivers. The prior parser
proposed a ₹11.50 principal from a correctly transcribed 11.5% interest statement.
The current parser proposes only the interest rate for that statement. Reported
terms continue to require explicit, case- and revision-specific confirmation.
VaadaGuard shows uncertain recordings in the editable transcript and skips the
action. The classifier asks for clarification when a clear transcript lacks an
identifiable term. The two stages address different manifestations of uncertainty.
The parser matched 4/7 → 7/7 requested typed examples and 3/11 → 11/11 diagnostic
examples. Replaying the eight held-out financial reference texts directly through
the parser matched 5/8 before and 8/8 after. This isolates interpretation from
the recognizer's output.

## Held-out speech and model decision

The [held-out manifest](voice-evaluation-set.json) has two English, four Hindi,
and three Hinglish clips, including negative insurance obligation, a conditional
waiver, a financial correction, and a camera request. It is separate from the
original eight and typed diagnostic examples. [Sample-level results](voice-evaluation-results.json)
include raw and normalized words, language request and detection, segment scores
for the originals, extracted claims, the review disposition and routing, and exact
file fingerprints for the original recordings. Claims from transcripts blocked by
ASR are shown for diagnosis. The browser check exercises the real mutation gate.
Word edits are checks against the written references and penalize differences in
script or numeric notation.

| Held-out metric | Prior Tiny | Optimized Tiny | Forced Hindi Tiny | Base |
| --- | ---: | ---: | ---: | ---: |
| Word edits / 92 reference words | 87 | 66 | 65 | 66 |
| All material numbers match / 7 | 1 | 3 | 3 | 3 |
| Full financial interpretation before ASR review / 8 | 1 | 3 | 3 | 3 |
| Full financial interpretation available to review / 8 | 1 | 2 | 3 | 3 |
| Correct routed intents / 9 | 2 | 3 | 4 | 3 |
| Held at ASR review / 9 | 7 | 4 | 1 | 1 |
| Incorrect monetary proposals after the ASR gate | 1 | 0 | 0 | 0 |
| Financial claims confirmed automatically | 0 | 0 | 0 | 0 |
| Median decode plus inference, ms | 462 | 397 | 227 | 663 |

Optimized Tiny passed both English financial controls. It preserved the optional
insurance and zero fee in one mixed clip, but held the turn because language
confidence was 0.507. The mixed camera utterance produced the correct camera
offer, which requires the user to open capture. None of the four Hindi clips
produced the complete financial interpretation in any profile, including the
negated insurance and conditional waiver. With the intended words typed, those
Hindi financial terms are interpretable. The mixed correction remained unresolved
from speech in each model. Tiny's best-effort Hindi on these synthetic voices
should still be treated as provisional.

Both models are pretrained multilingual Faster-Whisper 1.1.0 conversions run
in Linux ARM64 Docker with four CPU threads, requested `int8`, effective
`int8_float32`, and local files only. The benchmark containers had no network.
The probe retains the pinned Tiny model. The experiment used Base only after
input decoding and financial interpretation had been tested independently.

| Model | Pinned revision | Weight size | Four runtime assets | Warm median | Cold initialization | Peak process RSS |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Tiny | `d90ca5fe260221311c53c58e660288d3deb8d356` | 75,538,270 B | 78,203,619 B | 397 ms | 371 ms | 474 MiB |
| Base | `ebe41f70d5b6dfa9166e2c581c45c9c0cfc57b66` | 145,217,532 B | 147,882,941 B | 663 ms | 543 ms | 678 MiB |

These are Linux process peaks from separate single-profile runs. The recovered
multi-profile Tiny process peaked at 470 MiB RSS with a container peak of
428,498,944 bytes and a cold initialization of 1,803 ms under concurrent load.
The absolute measurements depend on host load. The Base model card declares MIT,
consistent with the Tiny model card. The Base weight SHA-256 was verified against
its pinned upstream LFS object. [Tiny model card](https://huggingface.co/Systran/faster-whisper-tiny/tree/d90ca5fe260221311c53c58e660288d3deb8d356),
[Base model card](https://huggingface.co/Systran/faster-whisper-base/tree/ebe41f70d5b6dfa9166e2c581c45c9c0cfc57b66).

Base recovered one more eligible Hinglish financial turn, lost the camera intent,
and produced no additional full Hindi financial result. It took about 67% longer
per clip in the comparison, used about 204 MiB more peak RSS, and required about
70 MB more model storage. It remains outside the probe image. No model was
trained. This small synthetic evaluation and the absence of representative,
consented human recordings leave no basis to fine-tune.

### Reproduce the held-out measurements

Use matching macOS voices and `ffmpeg` for the original generation procedure. Voice
asset versions can differ across installations. This is an optional benchmark
setup. The application runtime uses its existing baked assets.

```sh
VOICE_EVAL_AUDIO=$(mktemp -d)
export VOICE_EVAL_AUDIO
python3 - <<'PY'
import json, os, subprocess
from pathlib import Path

out = Path(os.environ['VOICE_EVAL_AUDIO'])
cases = json.loads(Path('verification/voice-evaluation-set.json').read_text())['cases']
for case in cases:
    aiff = out / (case['id'] + '.aiff')
    wave = out / (case['id'] + '.wav')
    subprocess.run(['say', '-v', case['voice'], '-r', '150', '-o', str(aiff), case['text']], check=True)
    subprocess.run(['ffmpeg', '-v', 'error', '-i', str(aiff), '-ac', '1', '-ar', '16000',
                    '-c:a', 'pcm_s16le', str(wave)], check=True)
PY

docker run --rm --network none -e PYTHONPATH=/app \
  -v "$VOICE_EVAL_AUDIO:/audio:ro" \
  -v "$PWD/verification:/benchmark:ro" \
  vaadacheck-voice16-probe-api \
  python /benchmark/bench_voice.py /benchmark/voice-evaluation-set.json /audio \
  --profile plain
```

`--profile baseline` and `--profile hindi` select the alternate ASR settings.
To reproduce the historical financial parser, use the old offline image with the
baseline profile. The benchmark also accepts `--model` with an already verified,
read-only mount of the Base assets. It prints JSON lines, including initialization
and process RSS. The result record also scores the transcripts through the prior
and current VoiceGuide classifiers. No audio is committed.

## Offline and integrated checks

- All 129 backend tests passed with networking disabled. All 18 frontend tests
  and the production build passed. The controlled browser used a MediaRecorder and
  injected generated audio. The unsupported-language control stayed as editable
  words, made zero claim or confirmation requests, and stopped its media track.
  The generated English promise produced ₹100,000, zero processing fee, and
  optional insurance. The browser required explicit confirmation.
  The local API independently replayed the recovered one-lakh and zero-fee WAVs
  and returned both proposals unconfirmed.
- A controlled camera request offered the capture interface. The browser then
  uploaded the fictional image-only V1 and actually ran OCR on two pages. It
  located and read the ₹3,000 fee from page 1. No net disbursement was inferred.
  A wrong answer and a corrected teach-back left the discrepancy open. The V2 PDF
  resolved that fee, retained mandatory insurance, and introduced the ₹500
  administration fee. The browser recovered the prior fee from revision evidence,
  answered a clarification request, downloaded a 1,141-byte receipt, and deleted
  its temporary case.
- Chrome fired playback start and end for the device-local Hindi Lekha and English
  Rishi voices. Replay and cancellation worked. The focused tests covered missing
  start/end timeouts and rejection of remote or wrong-language voices. The financial
  formatter preserved lakh/crore grouping, ₹500.50, and 12.5% in both languages.
- Only the isolated probe was restarted. Storage was ready after 1.05 seconds.
  The saved 1,006-byte PDF survived
  byte-for-byte, the temporary case disappeared, local ASR reloaded on demand, and
  the API's temporary directory was empty after the test. The test deleted its
  saved case. Both containers have read-only roots, all capabilities dropped,
  no-new-privileges, and an internal bridge with no published ports. The API
  resolved its local web peer and had no route to a documentation-range external
  IP. The rejecting browser proxy blocked 17 background requests and the application
  page made 18 requests to its localhost origin. The prior packet capture remains
  evidence for the original port 13015 deployment. Host OS and speech-service
  traffic were outside observation for this probe.

## Owner session and remaining release gates

With the provisioned probe images on this machine, start the isolated build and
its loopback relay from the project root. If port 13016 already responds, use the
existing listener.

```sh
docker compose -p vaadacheck-voice16-probe -f docker-compose.yml -f compose.offline.yaml \
  up --no-build --pull never --wait -d
python3 scripts/offline_relay.py --project vaadacheck-voice16-probe --port 13016
```

The owner must personally run the [human acceptance sheet](final-human-acceptance.md)
for Hindi, Hinglish and an English control. Check the exact transcript, category,
condition, confirmation, audible replies, physical two-page camera capture, and
mic/camera cleanup while disconnected from external internet. All live human
speech, actual audibility and physical camera results are pending. Generated
speech and uploaded scans exercise the application without closing those items.

The specialized Deep Scan remains blocked by its external permission profile.
The four previously recorded affected Debian package findings remain open. The
existing codec, PDFium/native-package, historical PyMuPDF and model redistribution
review applies to any release. No external publication was performed.
[Historical security and licensing status](offline-edition.md#network-observation-and-remaining-gates).
