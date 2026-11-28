# VaadaCheck X

**Hear it. Understand it. Then agree.**

VaadaCheck is an early local-first prototype for comparing what a borrower
reports being promised with readable terms in a loan agreement. It extracts a
small set of financial claims from typed or browser-recognized speech, extracts
text from an uploaded PDF, and compares matching terms with page-level evidence.
The borrower can also explain a finding in their own words in a small
understanding check.

This is a prototype, not legal or financial advice. A reported promise is the
borrower's account, not independent proof of what an agent said.

## Start

Requirements: Docker Desktop or Docker Engine with the Compose plugin.

```sh
docker compose up --build
```

Open [http://localhost:3000](http://localhost:3000). No `.env` file or API key
is required. Stop with `Ctrl+C`; use `docker compose down` to remove containers.

For local development, run the API from `backend` with
`uvicorn main:app --reload --port 8000`, and the UI from `frontend` with
`npm ci && npm run dev`. Vite proxies API requests to `localhost:8000`.

## Try the workflow

1. Speak or type: “Agent ne bola mujhe ek lakh ka loan milega, processing fee
   zero hai, insurance optional hai aur interest rate 12 percent rahega.”
2. Review and correct extracted values.
3. Upload a text-based PDF loan agreement.
4. Compare terms and inspect the quoted source text and page number.
5. Start the understanding check and explain a term in your own words.

The repository includes fictional text-PDF agreements at
`fixtures/fictional-loan-agreement-v1.pdf` and `fixtures/fictional-loan-agreement-v2.pdf`.
The current interface compares one agreement at a time; it does not yet diff
the two versions. To regenerate them, run `python create_demo_documents.py`
from `fixtures` in an environment with the backend requirements installed.

Voice recognition is provided by the browser's Web Speech API. Browser support,
Hindi language packs, microphone permission, network policy, and recognition
quality depend on the browser and device. Recognition may use a browser vendor's
service; this prototype does not bundle an offline speech model. Typed input is
available when voice recognition is unavailable.

The PDF stays in the local API process during the session. Voice recognition
may send audio to the browser vendor's service; it is not guaranteed to remain
on device.

## Implemented scope

- Local rules extract loan amount, processing fee, interest percentage, and
  insurance optional/required claims from common English/Hinglish phrases.
- PDF text is extracted with PyMuPDF. Each finding links to the page and exact
  line of extracted text; the document SHA-256 is returned with results.
- Deterministic rules distinguish some exact numeric differences and explicit
  optional/required insurance terms. Missing clauses are reported as not found.
- Consent check prompts the user to explain a finding. Its current assessment
  is intentionally heuristic and is not a validated understanding model.
- Browser speech synthesis can read the summary aloud.
- File size and MIME checks are applied; uploaded documents are held in API
  process memory and can be deleted from the interface.

## Not implemented yet

Scanned-document OCR, image ingestion, broad Hindi numeric parsing, robust
negation and conditional-clause reasoning, session persistence, multi-document
and revision comparison, true clause conflict resolution, multilingual semantic
understanding, offline speech recognition, durable case deletion, report export,
and isolation for a public multi-user deployment are not implemented. A process
restart clears uploaded documents. Do not upload real financial documents to a
publicly hosted instance. There is no hosted instance in this repository.

The optional provider entries in `.env.example` are placeholders and are not
connected to the application. The code and interface have not been reviewed for
regulatory compliance or production security.

## Checks

Run backend unit checks with `docker compose run --rm api pytest -q`. Build the
frontend with `cd frontend && npm ci && npm run build`. Run Compose with
`docker compose up --build` and check `http://localhost:3000/api/health` through
the web service.

## Privacy and safety

Core extraction runs in the API container and does not call an LLM provider.
The browser speech-recognition implementation may send audio to the browser
vendor. Do not treat the extracted promise as proof of the agent's statement.
Inspect source clauses and seek qualified advice for consequential decisions.
