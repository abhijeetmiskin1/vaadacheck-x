# VaadaCheck X

![VaadaCheck X. Hear it. Understand it. Then agree. The app compares a zero-fee promise with a processing fee of INR 3,000 and cites page 1 of the fictional agreement.](submission/screenshots/github-hero.png)

**A voice-first loan agreement check for borrowers who want to verify what they were told before signing.** Tell VaadaCheck what the agent promised, upload the written agreement, and see which terms match, differ, or need clarification. Each supported finding links back to its source page.

[Run locally](#run-locally) · [Try the guided demo](#try-the-guided-demo) · [Pitch deck (PDF)](submission/pitch-deck.pdf) · [Offline setup](verification/offline-edition.md)

Built for **India Runs on Voice | Wispr Flow × Scaler**, in the **Everyday access for all** track.

## Why it matters

A promise like “there’s no processing fee” is easy to remember and harder to check in a multi-page agreement. RBI’s Key Facts Statement framework calls for covered lenders to explain key terms in a language the borrower understands. VaadaCheck focuses on the borrower’s next step: comparing what they heard with what is in writing and preparing questions before agreeing. The [pitch deck](submission/pitch-deck.pdf) includes the RBI sources and recent complaint data.

## Run locally

You’ll need Docker Desktop or Docker Engine with the Compose plugin, plus a browser. The first build needs internet access to download dependencies and the speech model.

```sh
git clone https://github.com/abhijeetmiskin1/vaadacheck-x.git
cd vaadacheck-x
VAADACHECK_SOURCE_COMMIT="$(git rev-parse --short HEAD)" docker compose up --build
```

Open **[http://localhost:3000](http://localhost:3000)** after the services start. You can complete the demo by typing. For voice input, choose **Start voice conversation**, then **Tap to respond**, and grant microphone access when prompted. Spoken replies use available device-local browser voices.

From a second terminal, confirm the API is ready and serving the commit you built. The response should include `"status":"ok"`, `"storage":"ready"`, and the short commit SHA in `source_commit`.

```sh
curl -fsS http://localhost:3000/api/health
```

Use `Ctrl+C` to stop the attached session. Cases you explicitly save remain in the local SQLite volume. The [offline setup guide](verification/offline-edition.md) covers running with prebuilt images and an isolated local relay.

## Try the guided demo

Use this fictional case to see a mismatch, a revised agreement, and a teach-back check in one session.

**Before presenting:** Start the app, open a fresh temporary case, and have both fixture PDFs ready. For a live voice demo, use **Microphone check** and **Test speaker** before the timer starts. If the mic is unavailable or the transcript misses a term, type the same line and verify the extracted promises before confirming.

| Time | What to do | What to show |
| --- | --- | --- |
| **0:00–0:15** | Open with “The agent said there was no processing fee. What does the agreement actually say?” | Introduce the reported promise and the agreement as the two sources the app compares. |
| **0:15–0:45** | Say or type “My agent promised no processing fee and said insurance was optional.” Then say or type “That’s all.” Review and confirm both promises. | Point to the confirmed **₹0 processing fee** and **optional insurance**. |
| **0:45–1:15** | Upload [Agreement V1](fixtures/fictional-loan-agreement-v1.pdf). Select **Compare promises with agreement** if the results haven’t appeared. Open the processing fee evidence. | The written **₹3,000 processing fee** and **mandatory insurance** differ from the promises. Show the fee on **page 1**. |
| **1:15–1:45** | Start the processing fee understanding check. Answer “Zero rupees,” then try again with “₹3,000 will be deducted.” | The second answer reflects the written fee. The discrepancy stays open until the agreement changes. |
| **1:45–2:20** | Upload [Agreement V2](fixtures/fictional-loan-agreement-v2.pdf) in the same case. | The fee is now **₹0**, insurance is still mandatory, and a **₹500 administration fee** appears. |
| **2:20–2:50** | Ask “What should I ask the agent now?” and select **Download .txt** in the case summary. | Open the receipt and point out the page evidence and the questions to take back to the lender. |

**OCR variation:** Use the [scanned V1 fixture](fixtures/fictional-loan-agreement-scan.pdf) in the comparison step to show that the page citation also works for an image-only PDF.

**Offline presentation:** Build the images while connected, then start the isolated Compose profile and its loopback relay before the demo. The [offline runtime guide](verification/offline-edition.md#provision-once-then-start-without-internet) includes the setup, readiness checks, and shutdown commands.

## Product walkthrough

| Page-level evidence | Agreement revision |
| --- | --- |
| <img src="submission/screenshots/voiceguide-ocr-finding.png" width="356" alt="The processing fee differs: zero reported versus INR 3,000 in the agreement, with local OCR text from page 1."> | <img src="submission/screenshots/rc2-agreement-revision.png" width="470" alt="The agreement history shows the processing fee resolved, mandatory insurance unchanged, and an INR 500 administration fee added."> |
| The finding links to extracted text and the original page. | Compare the two versions and see which questions remain open. |

[See the understanding check](submission/screenshots/voiceguide-understanding.png) · [See a case receipt](submission/screenshots/rc2-case-receipt.png)

## How it works

| Stage | What runs locally |
| --- | --- |
| **Voice and text** | Whisper transcribes speech. The borrower reviews the transcript and confirms terms before comparison. |
| **Document reading** | PDFium extracts PDF text. Tesseract handles scanned pages and images in English and Hindi. |
| **Comparison and teach-back** | Rules compare supported terms using page evidence. ConsentLoop checks the borrower’s explanation against the active agreement version. |
| **Export and storage** | A plain-text receipt can be downloaded. The case stays temporary unless the borrower saves it. |

The browser interface uses React and TypeScript. FastAPI runs the local processing pipeline, with SQLite for saved cases. Docker Compose binds the app to loopback by default and the core workflow needs no cloud AI key.

## Verification and limits

VaadaCheck X is a single-user prototype for local evaluation. It provides page evidence and comprehension feedback. Regulatory determinations and financial or legal advice are outside its scope. Speech recognition and OCR can make mistakes, so check the transcript, extracted values, and original page. Human microphone, physical camera, device-specific playback, and screen-reader acceptance are tracked in the [human acceptance sheet](verification/final-human-acceptance.md).

<details>
<summary>Developer checks</summary>

Run from the repository root.

```sh
docker build --target test -t vaadacheck-x-api-tests:local backend
docker run --rm --mount type=bind,src="$PWD/fixtures",dst=/fixtures,readonly \
  -e VAADACHECK_DB_PATH=/tmp/vaadacheck-tests.sqlite3 vaadacheck-x-api-tests:local
cd frontend
npm ci
npm run build
node --experimental-strip-types --test tests/*.test.mjs
```

</details>

[Release audit](verification/sol-audit.md) · [Dependencies](DEPENDENCIES.md) · [Third-party notices](THIRD_PARTY_NOTICES.md) · [MIT license](LICENSE)
