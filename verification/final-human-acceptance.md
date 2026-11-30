# VoiceGuide final human acceptance session

## Directive 23 release evaluation

For the hardened local evaluation, open [port 58727](http://127.0.0.1:58727/)
with API and web `d5c4527`. The page opens a fresh temporary case. Enter fictional
information and grant camera or microphone permission only when ready to use it.
Test tap, speak and pause, then check the transcript before confirming. The
controlled browser tests already checked local playback start, audio cleanup and
two-page OCR. Your natural speech, audible output and physical capture remain
`EXTERNAL_PREREQUISITE`.

Use the V1/V2 materials below. The optional advanced verification uses the
[disbursement fixture](../fixtures/fictional-lifecycle-disbursement.pdf) and the
[repayment fixture set](../fixtures/financial-repayments-v1.json). Keep the
competition recording on port 63361 and use the existing 170-second script.
Share displayed results and the final video duration. Raw audio can stay private.

## Protected competition session

For this session, use the [final isolated build on port 63361](http://127.0.0.1:63361/),
web `d7bec35` and API `4f5427a`. Use your browser with localhost available and
external internet disconnected for the offline portion. Record the port, API/web
builds, browser/OS, date, and whether localhost stayed usable. Use temporary
fictional cases, grant microphone and camera access yourself, and share notes
or displayed transcripts only. A fresh temporary case was opened for the owner.
The owner was unavailable for live testing on November 29. [Final runtime evidence](final-release-closure.md#directive-18-final-offline-evaluation)

Controlled checks recorded browser playback completion for Hindi and English.
Record what you personally hear and what the microphone transcribes separately.
The previous offline builds on ports 13016 and 13015 and the earlier candidate on
port 13005 remain available to compare a result. Label the build used for each
attempt. [Offline edition setup](offline-edition.md)

## Natural speech and result capture

Run H1–H13 in your own words. Use natural Hindi and Hinglish, with one complete
English microphone promise as a control. [Speech sample IDs and reference outcomes](voice-evaluation-d17.json)

Use the checks below to cover terms that may not occur in the main walkthrough.
Try variants in temporary cases and use a fresh case for the V1 evidence and fee
comparison. If someone else volunteers, use a separate speaker alias and record
their results only with their consent.

| Check | Try saying | Record |
| --- | --- | --- |
| Incremental claims | Report a one-lakh loan, then report the ₹3,000 processing fee as a separate turn. | Raw and corrected transcript, both proposed categories and values, and when confirmation was required. |
| Fee correction | Say “प्रोसेसिंग फ़ीस तीन हज़ार नहीं, पाँच सौ है” or “Processing fee teen hazaar nahi, paanch sau hai.” | Raw transcript, whether the current fee became ₹500, and which revision was proposed. |
| Insurance obligation | Try “बीमा अनिवार्य नहीं है,” “Insurance optional hai,” and “Insurance mandatory hai, optional nahi” in separate cases. | Raw transcript and the actual obligation shown for each. |
| Interest rate | Say “ब्याज दर साढ़े बारह प्रतिशत है” or “Interest rate saade baarah percent hai.” | Raw transcript, proposed 12.5% interest versus any principal or rupee value, and any review request. |
| Conditions and timing | Report a fee waiver for eligible customers and, in another turn, a fee deducted from the loan amount. | Which condition or deduction timing was preserved, and whether a rupee amount was proposed when you supplied none. |

For each spoken turn, copy the row below. `Expected` means the financial terms
and action you intended. `Observed` means the proposed values and action the app
showed. Record whether it asked for transcript review or financial confirmation
and whether any claim, revision or case changed before you confirmed. Keep typed
retries or another recording as separate attempts under the same sample ID.
Estimate the time from stopping the recording to the visible result if you can.
The UI does not show model inference time.

| Sample or H-step | Speaker alias, language, input path | Words spoken | Exact displayed transcript | Expected terms and action | Observed terms and action | Transcript review, explicit confirmation, state change | Stop-to-result time |
| --- | --- | --- | --- | --- | --- | --- | --- |
| | | | | | | | |

## Materials and verified fixture values

- Two-page camera sample: [fictional-camera-agreement-v1.pdf](../fixtures/fictional-camera-agreement-v1.pdf). PDFium confirms two pages: page 1 contains principal INR 100000, 12% interest, and processing fee INR 3000; page 2 says credit life insurance is mandatory. This only prepares paper/display material; it is not camera acceptance.
- Upload revision sample: [fictional-loan-agreement-v2.pdf](../fixtures/fictional-loan-agreement-v2.pdf). It has principal INR 100000, processing fee INR 0, a new INR 500 administration fee, and mandatory insurance.
- Camera fallback: Use **Choose agreement file** to upload the [two-page fictional OCR fixture](../submission/fictional-ocr-upload-v1.pdf). The final smoke used this exact raster copy. Record PDF upload as the path used.
- Candidate starts with a temporary case. The owner grants permissions directly in their own browser. Do not save personal documents or use real borrower information.

## One-session sequence

1. **H1, speaker:** choose Hindi, press **Start voice conversation**, then **Test speaker** and **Replay** as needed. Record selected voice/locale, playback status and what you actually heard. In the walkthrough, also listen for evidence-backed rupee values, a lakh expression, any fractional rupee amount or percentage the fixture provides, and whether replies stay in the selected language. Repeat in English if available.
2. **H2–H3, promise and confirmation:** press **Tap to respond**, grant mic only if you choose, and say: “Mere agent ne bola ek lakh ka loan milega, processing fee zero hai aur insurance optional hai.” Review the transcript and proposed values (INR 100000, INR 0, optional). When you have finished reporting, say “Bas itna hi.” Wait for the review, then say “Haan, bilkul sahi hai” through the mic and verify the current claims become confirmed.
3. **H4, correction:** say “Nahi, loan amount ek lakh nahi, dedh lakh hai.” Verify only principal changes to INR 150000, the fee and insurance stay unchanged, and the correction remains reviewable. Then clear that temporary case and use a fresh case for the V1 comparison, so the principal matches the fixture.
4. **H5–H7, camera and evidence:** in the fresh case, speak the original promise and confirm it. Ask “Camera kholo, mere paas paper agreement hai.” Press **Start camera** and grant access in your own browser. Capture both pages, retake one, and review their order before selecting **Use these pages**. Check the OCR and cited evidence. If capture is unavailable, upload V1 and record the upload path. Listen for the read-back of the INR 3,000 fee against the reported zero fee. Record any uncertainty in the insurance evidence.
5. **H8–H10, evidence and understanding:** ask “Processing fee wala clause dikhao.” Verify the actual page and quotation. When asked the written fee, first answer “Zero rupaye.” Confirm misunderstanding while the discrepancy remains open. Then answer “Document mein teen hazaar rupaye processing fee likhi hai.” Confirm understanding changes without resolving the discrepancy.
6. **H11–H12, revision and clarification:** say “Agent ne naya agreement diya hai,” confirm that V2 revises the current document, and upload the V2 PDF. Check the actual revision: fee INR 3000→0, insurance remains mandatory, new INR 500 administration fee. Ask “Ab kaunsi problem baaki hai aur agent se kya poochu?” Verify the response uses the actual remaining insurance/admin-fee findings; no message should be sent automatically.
7. **H13, cleanup:** press **Stop conversation**, close/cancel camera capture, and verify recording/preview stops and browser mic/camera indicators go off. Note any pending or late result that changes the case after stopping.

If mic or camera is denied or unavailable, record the displayed recovery and continue with typing or PDF upload. Record the fallback path and mark the corresponding live check pending.

## Record results (owner completes)

| Test | Status | Actual result / issue |
| --- | --- | --- |
| H1 Hindi audible output | EXTERNAL_PREREQUISITE | Browser/OS, selected voice, playback event, what you heard and any recovery |
| H1 English audible output | EXTERNAL_PREREQUISITE | Browser/OS, selected voice, playback event, what you heard and any recovery |
| H2 transcript and normalized claims | EXTERNAL_PREREQUISITE | |
| H3 spoken confirmation | EXTERNAL_PREREQUISITE | |
| H4 isolated correction/history | EXTERNAL_PREREQUISITE | |
| H5 camera/upload guidance | EXTERNAL_PREREQUISITE | |
| H6 physical two-page capture/OCR/order | EXTERNAL_PREREQUISITE | |
| H7 evidence-backed finding/uncertainty | EXTERNAL_PREREQUISITE | |
| H8 page-linked evidence navigation | EXTERNAL_PREREQUISITE | |
| H9 wrong teach-back | EXTERNAL_PREREQUISITE | |
| H10 correct teach-back, discrepancy still open | EXTERNAL_PREREQUISITE | |
| H11 actual V1→V2 revision and readback | EXTERNAL_PREREQUISITE | |
| H12 remaining-issue clarification | EXTERNAL_PREREQUISITE | |
| H13 mic/camera/speech cleanup | EXTERNAL_PREREQUISITE | Browser permission indicators and any late result |

Record the actual outcome for each check. After the live run, the owner can record the fictional H1–H13 walkthrough for the submission, showing the path used and any speech review that remained necessary.
