# VoiceGuide final human acceptance session

**Candidate:** [Open VaadaCheck X](http://127.0.0.1:13005/) · VoiceGuide `1.0.0-rc.3-voiceguide-2.1` · web `75773ee` · API `cbf48a5`.

**State:** Owner session invited. Hindi and English have reached browser playback completion during controlled checks. Actual hearing and live interaction are pending.

**Use:** One owner-led session with fictional material only. Do not share raw audio or real agreements.

**Offline edition:** Use [port 13015](http://127.0.0.1:13015/) via the
[offline startup guide](offline-edition.md). Open it from your own browser,
then disconnect external internet yourself while keeping localhost available.
Use the same H1–H13 steps and record whether the entire session stayed usable.
An installed Hindi voice can read replies even when a separate Hindi recording
needs transcript review. Record the exact words heard and the actual transcript
separately. Fallback typing or uploading a PDF is useful and should be recorded
as the path you used.

## Directive 16 voice probe

For the improved build, open [port 13016](http://127.0.0.1:13016/) using
[the isolated startup instructions](voice-optimization.md). Record the port and
build used. Run H1–H13 there, then repeat the short speech checks below in both
Hindi and Hinglish using your own natural phrasing. Use a temporary case for these
checks and a fresh case for the V1 evidence and fee comparison. Try one complete
English promise through the mic as a control. A typed retry can establish whether
interpretation works after you correct the transcript.

| Check | Try saying | Record |
| --- | --- | --- |
| Incremental claims | Report a one-lakh loan, then report the ₹3,000 processing fee as a separate turn. | Raw and corrected transcript, both proposed categories and values, and when confirmation was required. |
| Fee correction | Say “प्रोसेसिंग फ़ीस तीन हज़ार नहीं, पाँच सौ है” or “Processing fee teen hazaar nahi, paanch sau hai.” | Raw transcript, whether the current fee became ₹500, and which revision was proposed. |
| Insurance obligation | Try “बीमा अनिवार्य नहीं है” and “Insurance optional hai” in separate cases. | Raw transcript and the actual `not_required` or `optional` label for each. |
| Interest rate | Say “ब्याज दर साढ़े बारह प्रतिशत है” or “Interest rate saade baarah percent hai.” | Raw transcript, proposed 12.5% interest versus any principal or rupee value, and any review request. |

For each spoken H2–H12 step, record the language, exact transcript shown, actual
result or selected action, and any retry. For H1, include what you personally
heard. For H6, record whether you physically captured both pages. Return the
completed table or notes using fictional transcripts.

## Materials and verified fixture values

- Two-page camera sample: [fictional-camera-agreement-v1.pdf](../fixtures/fictional-camera-agreement-v1.pdf). PDFium confirms two pages: page 1 contains principal INR 100000, 12% interest, and processing fee INR 3000; page 2 says credit life insurance is mandatory. This only prepares paper/display material; it is not camera acceptance.
- Upload revision sample: [fictional-loan-agreement-v2.pdf](../fixtures/fictional-loan-agreement-v2.pdf). It has principal INR 100000, processing fee INR 0, a new INR 500 administration fee, and mandatory insurance.
- Camera fallback: [fictional-loan-agreement-v1.pdf](../fixtures/fictional-loan-agreement-v1.pdf). Use the **Choose agreement file** control and record which path you used.
- Candidate starts with a temporary case. The owner grants permissions directly in their own browser. Do not save personal documents or use real borrower information.

## One-session sequence

1. **H1, speaker:** choose Hindi, press **Start voice conversation**, then **Test speaker** and **Replay** as needed. Record selected voice/locale, playback status and whether you actually heard it. Repeat in English if available. Browser completion is not a hearing confirmation.
2. **H2–H3, promise and confirmation:** press **Tap to respond**, grant mic only if you choose, and say: “Mere agent ne bola ek lakh ka loan milega, processing fee zero hai aur insurance optional hai.” Review the transcript and proposed values (INR 100000, INR 0, optional). When you have finished reporting, say “Bas itna hi.” Wait for the review, then say “Haan, bilkul sahi hai” through the mic and verify the current claims become confirmed.
3. **H4, correction:** say “Nahi, loan amount ek lakh nahi, dedh lakh hai.” Verify only principal changes to INR 150000, the fee and insurance stay unchanged, and the correction remains reviewable. Then clear that temporary case and use a fresh case for the V1 comparison, so the principal matches the fixture.
4. **H5–H7, camera and evidence:** in the fresh case, speak the original promise and confirm it. Ask “Camera kholo, mere paas paper agreement hai.” Press **Start camera** and grant access in your own browser. Capture both pages, retake one, and review their order before selecting **Use these pages**. Check the OCR and cited evidence. If capture is unavailable, upload V1 and record the upload path. Listen for the read-back of the INR 3,000 fee against the reported zero fee. Record any uncertainty in the insurance evidence.
5. **H8–H10, evidence and understanding:** ask “Processing fee wala clause dikhao.” Verify the actual page and quotation. When asked the written fee, first answer “Zero rupaye.” Confirm misunderstanding while the discrepancy remains open. Then answer “Document mein teen hazaar rupaye processing fee likhi hai.” Confirm understanding changes without resolving the discrepancy.
6. **H11–H12, revision and clarification:** say “Agent ne naya agreement diya hai,” confirm that V2 revises the current document, and upload the V2 PDF. Check the actual revision: fee INR 3000→0, insurance remains mandatory, new INR 500 administration fee. Ask “Ab kaunsi problem baaki hai aur agent se kya poochu?” Verify the response uses the actual remaining insurance/admin-fee findings; no message should be sent automatically.
7. **H13, cleanup:** press **Stop conversation**, close/cancel camera capture, and verify recording/preview stops and browser mic/camera indicators go off. Note any pending or late result that changes the case after stopping.

If mic or camera is denied/unavailable, record the displayed recovery and continue with typing or PDF upload. That verifies fallback behavior only; it does not pass live mic or physical-camera acceptance. Do not accept permission for another device or site.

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

Do not convert an expected result into a pass. Keep human audibility, device acceptance and upload fallback distinct in the final report.
