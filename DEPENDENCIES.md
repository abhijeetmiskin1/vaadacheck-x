# Dependency, model, and asset inventory

Inventory based on the current RC2 source requirements and frontend lockfile. Historical RC1 image observations are identified as such; `verification/sbom/rc1/` contains the actual RC1 image SBOM snapshots. License names below reflect upstream/package metadata and notices; they are not a legal clearance. Retain applicable license and copyright notices when redistributing. This document is a targeted inventory, not a complete image SBOM. Python transitive dependencies and OS package versions are not fully locked in source, and Docker base tags are not digest-pinned, so rebuilds can change this inventory. Generate the final RC2 SBOM against the final image digests before distribution.

## Python application and runtime packages

Direct pins come from [`backend/requirements.txt`](backend/requirements.txt). Direct versions below come from source requirements. Transitive versions are from the earlier built API image and may differ from the post-PDF-migration rebuild; they are an image snapshot rather than a reproducible lock. All linked package sources are upstream project/package pages.

| Package | Role | Observed version | License metadata | Upstream/source |
| --- | --- | ---: | --- | --- |
| fastapi | direct API | 0.165.0 | MIT | [FastAPI](https://github.com/fastapi/fastapi) |
| starlette | direct API framework | 1.10.0 | BSD-3-Clause | [Starlette](https://github.com/encode/starlette) |
| uvicorn | direct ASGI server | 0.34.0 | BSD-3-Clause | [Uvicorn](https://github.com/encode/uvicorn) |
| pypdfium2 | direct PDF extraction in backend | 5.15.0 | Apache-2.0 OR BSD-3-Clause (package metadata); bundled PDFium and other binary components have separate notices to review | [pypdfium2](https://github.com/pypdfium2-team/pypdfium2) and [license details](https://github.com/pypdfium2-team/pypdfium2/blob/main/README.md) |
| python-multipart | direct form uploads | 0.0.34 | Apache-2.0 | [python-multipart](https://github.com/Kludex/python-multipart) |
| pydantic | direct validation | 2.10.4 | MIT | [Pydantic](https://github.com/pydantic/pydantic) |
| faster-whisper | direct speech recognition | 1.1.0 | MIT | [faster-whisper](https://github.com/SYSTRAN/faster-whisper) |
| av | direct media decoding | 18.1.1 | BSD-3-Clause | [PyAV](https://github.com/PyAV-Org/PyAV) |
| requests | direct HTTP client | 2.34.2 | Apache-2.0 | [Requests](https://github.com/psf/requests) |
| pytesseract | direct OCR wrapper | 0.3.13 | Apache-2.0 | [pytesseract](https://github.com/madmaze/pytesseract) |
| Pillow | direct image handling | 13.0.0 | MIT-CMU | [Pillow](https://github.com/python-pillow/Pillow) |
| pytest | development/test target only | 8.3.4 | MIT | [pytest](https://github.com/pytest-dev/pytest) |
| ReportLab | development-only pitch-deck generator | 4.5.1 | BSD license; wheel notice to retain for tooling redistribution | [ReportLab](https://pypi.org/project/reportlab/4.5.1/) |
| annotated-types | transitive | 0.8.0 | MIT | [project](https://github.com/annotated-types/annotated-types) |
| anyio | transitive | 4.16.0 | MIT | [project](https://github.com/agronholm/anyio) |
| certifi | transitive | 2026.11.20 | MPL-2.0 | [project](https://github.com/certifi/python-certifi) |
| charset-normalizer | transitive | 3.5.3 | MIT | [PyPI](https://pypi.org/project/charset-normalizer/) |
| click | transitive | 8.5.1 | BSD-3-Clause | [project](https://github.com/pallets/click) |
| ctranslate2 | transitive | 4.9.1 | MIT | [project](https://github.com/OpenNMT/CTranslate2) |
| filelock | transitive | 4.3.2 | MIT | [project](https://github.com/tox-dev/filelock) |
| flatbuffers | transitive | 25.12.19 | Apache-2.0 | [project](https://github.com/google/flatbuffers) |
| fsspec | transitive | 2026.9.0 | BSD-3-Clause | [project](https://github.com/fsspec/filesystem_spec) |
| h11 | transitive | 0.16.0 | MIT | [PyPI](https://pypi.org/project/h11/) |
| hf-xet | transitive | 1.8.0 | Apache-2.0 | [project](https://github.com/huggingface/xet-core) |
| httpcore2 | transitive | 2.16.2 | BSD-3-Clause | [project](https://github.com/pydantic/httpx2) |
| httptools | transitive | 0.9.0 | MIT | [project](https://github.com/MagicStack/httptools) |
| httpx2 | transitive | 2.16.2 | BSD-3-Clause | [project](https://github.com/pydantic/httpx2) |
| huggingface_hub | transitive | 2.5.0 | Apache-2.0 | [project](https://github.com/huggingface/huggingface_hub) |
| idna | transitive | 3.20 | BSD-3-Clause | [project](https://github.com/kjd/idna) |
| iniconfig | transitive | 2.3.1 | MIT | [project](https://github.com/pytest-dev/iniconfig) |
| numpy | transitive | 2.5.5 | BSD-3-Clause, 0BSD, MIT, Zlib, CC0-1.0 | [project](https://github.com/numpy/numpy) |
| onnxruntime | transitive | 1.32.0 | MIT | [project](https://github.com/microsoft/onnxruntime) |
| packaging | transitive | 26.4 | Apache-2.0 OR BSD-2-Clause | [project](https://github.com/pypa/packaging) |
| pluggy | transitive | 1.7.0 | MIT | [project](https://github.com/pytest-dev/pluggy) |
| protobuf | transitive | 7.36.2 | BSD-3-Clause | [project](https://github.com/protocolbuffers/protobuf) |
| pydantic_core | transitive | 2.27.2 | MIT | [project](https://github.com/pydantic/pydantic-core) |
| python-dotenv | transitive | 1.2.4 | BSD-3-Clause | [project](https://github.com/theskumar/python-dotenv) |
| PyYAML | transitive | 6.0.4 | MIT | [project](https://github.com/yaml/pyyaml) |
| starlette | transitive | 0.41.3 | BSD-3-Clause | [project](https://github.com/encode/starlette) |
| tokenizers | transitive | 0.23.3 | Apache-2.0 | [project](https://github.com/huggingface/tokenizers) |
| tqdm | transitive | 4.70.1 | MPL-2.0 AND MIT | [PyPI](https://pypi.org/project/tqdm/) |
| truststore | transitive | 0.10.5 | MIT | [project](https://github.com/sethmlarson/truststore) |
| typing_extensions | transitive | 4.16.0 | PSF-2.0 | [PyPI](https://pypi.org/project/typing-extensions/) |
| urllib3 | transitive | 2.8.0 | MIT | [project](https://github.com/urllib3/urllib3) |
| uvloop | transitive/uvicorn extra | 0.23.0 | MIT and Apache-2.0 | [project](https://github.com/MagicStack/uvloop) |
| watchfiles | transitive/uvicorn extra | 1.3.0 | MIT | [project](https://github.com/samuelcolvin/watchfiles) |
| websockets | transitive/uvicorn extra | 17.4 | BSD-3-Clause | [project](https://github.com/python-websockets/websockets) |
| pip | image tooling | 25.0.1 | MIT | [project](https://github.com/pypa/pip) |

The RC1 image snapshot also contained `pip` and `pytest`; the RC2 Dockerfile now removes pip/setuptools from the runtime stage and has a separate test target. The earlier pre-migration image snapshot included PyMuPDF 1.25.1. Current fixture generation uses the standard library and the deck generator uses ReportLab; neither current script imports PyMuPDF. Historical Git commits and the still-running old production image contain/require earlier PyMuPDF use. `pydantic_core` is the Rust implementation package. No license conclusion is made here for every native library statically or dynamically linked into binary wheels; the final image SBOM and notices still require review before distribution.

## Frontend packages

`frontend/package-lock.json` is the exact Node dependency lock. The local install reported 72 packages (plus 49 optional platform-specific packages represented in the lock); the frontend build stage compiles these into static files and the final image receives `frontend/dist`, not `node_modules`.

| Package | Use | Version | License metadata | Upstream/source |
| --- | --- | ---: | --- | --- |
| react | runtime/UI | 18.3.1 | MIT | [React](https://github.com/facebook/react) |
| react-dom | runtime/UI | 18.3.1 | MIT | [React](https://github.com/facebook/react) |
| lucide-react | bundled icon components | 0.468.0 | ISC package; Lucide icons MIT | [Lucide](https://github.com/lucide-icons/lucide/blob/main/LICENSE) |
| @vitejs/plugin-react | build | 4.3.4 | MIT | [plugin](https://github.com/vitejs/vite-plugin-react) |
| typescript | build | 5.7.2 | Apache-2.0 | [TypeScript](https://github.com/microsoft/TypeScript) |
| vite | build | 6.4.6 | MIT | [Vite](https://github.com/vitejs/vite) |
| @types/react | build types | 18.3.12 | MIT | [DefinitelyTyped](https://github.com/DefinitelyTyped/DefinitelyTyped) |
| @types/react-dom | build types | 18.3.1 | MIT | [DefinitelyTyped](https://github.com/DefinitelyTyped/DefinitelyTyped) |
| caniuse-lite | browser compatibility data | 1.0.30001828 | CC-BY-4.0 | [project](https://github.com/browserslist/caniuse-lite) |
| esbuild / platform packages | build | lockfile-resolved | MIT | [esbuild](https://github.com/evanw/esbuild) |
| Rollup / platform packages | build | lockfile-resolved | MIT | [Rollup](https://github.com/rollup/rollup) |
| Other transitive frontend packages | build and bundled runtime | lockfile-resolved | package-specific; review each lockfile entry | [package-lock.json](frontend/package-lock.json) |

The final browser bundle includes React/React DOM, `scheduler`, and Lucide components used by the application. Build tools and type packages are not copied into the static runtime image. `package-lock.json` is the evidence for exact transitive versions and optional platform variants. Keep Lucide's icon attribution/license notice applicable to distributed icons.

## Native OS packages and container bases

| Component | Observed version/source | License evidence | Distribution status |
| --- | --- | --- | --- |
| Python base | `python:3.12-slim`; observed image digest `sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016`; Debian 13.8 | [Docker Official Image packaging](https://github.com/docker-library/python); image contains Debian and Python components with their own licenses | Base is referenced by mutable tag, not digest-pinned in Dockerfile |
| Tesseract OCR | Debian `5.5.0-1+b1` (Tesseract 5.5.0, Leptonica 1.84.1) | Debian copyright metadata identifies Apache-2.0; upstream [Tesseract](https://github.com/tesseract-ocr/tesseract) | Installed in API image |
| English traineddata | Debian `1:4.1.0-2`, tessdata_fast | [upstream license](https://github.com/tesseract-ocr/tessdata_fast/blob/main/LICENSE): Apache-2.0 | Installed in API image |
| Hindi traineddata | Debian `1:4.1.0-2`, tessdata_fast | [upstream license](https://github.com/tesseract-ocr/tessdata_fast/blob/main/LICENSE): Apache-2.0 | Installed in API image |
| osd traineddata | present through Debian package dependency; version 1:4.1.0-2 | [tessdata_fast](https://github.com/tesseract-ocr/tessdata_fast/blob/main/LICENSE): Apache-2.0 | Present in image; not explicitly named in Dockerfile |
| DejaVu core fonts | Debian `fonts-dejavu-core 2.37-8` | [upstream](https://github.com/dejavu-fonts/dejavu-fonts); DejaVu/Bitstream Vera notice requires retaining license/attribution | Installed in API image; CSS otherwise uses system font fallbacks |
| Node build base | `node:22-alpine`; observed build digest `sha256:1314fb30ec37592d5845e5a160d522c0e680972aa534549b8d73bde88481a` | [Docker Official Image packaging](https://github.com/nodejs/docker-node); Alpine and included software carry their own notices | Build stage only; tag not digest-pinned |
| Nginx static server base | RC1 used `nginx:1.27-alpine`; RC2 source now references `nginx:1.30.8-alpine3.24-slim` | [Docker Official Image packaging](https://github.com/nginxinc/docker-nginx); Alpine and included software carry their own notices | Final frontend image; RC2 image digest pending |

These are specifically observed components, not the complete Debian/Alpine package inventories. A complete redistribution review requires a generated SBOM and retained notices for every image package and linked native library. OS package versions may change as base tags and apt repositories move.

## Model and media assets

| Asset | Version/source | License evidence | Included where |
| --- | --- | --- | --- |
| Whisper tiny model | `Systran/faster-whisper-tiny`, revision `d90ca5fe260221311c53c58e660288d3deb8d356`; `config.json`, `model.bin`, `tokenizer.json`, `vocabulary.txt` | Model card declares MIT: [Hugging Face model files/card](https://huggingface.co/Systran/faster-whisper-tiny/tree/main) | Downloaded during API image build into `/models/whisper-tiny`; not checked into repository |
| User uploaded documents and audio | runtime inputs | User-supplied; ownership/rights depend on user | Runtime storage; not a shipped project fixture/model |
| Browser text-to-speech voices | host/browser provided | Browser/OS-specific; not bundled by this repository | Client host |

## Fixtures and project assets

`fixtures/fictional-loan-agreement-v1.pdf` and `fixtures/fictional-loan-agreement-v2.pdf` are generated from [`fixtures/create_demo_documents.py`](fixtures/create_demo_documents.py), a standard-library-only PDF writer. Their sample borrower/document content is fictional and generated for this project; no third-party photos, fonts, or artwork were identified in them. The pitch deck generator uses ReportLab 4.5.1, a development-only dependency listed in `submission/requirements.txt`; it is not in the app image. No remote font files or external stock images are bundled. Icons are provided by `lucide-react` as described above.

## Unresolved distribution conditions

- **PDFium notices are inventoried, not legally cleared.** The 5.15.0 ARM64 wheel's authentic `LICENSES/` and `BUILD_LICENSES/` files are preserved in [`licenses/pypdfium2-5.15.0/`](licenses/pypdfium2-5.15.0/). Check that notices accompany each intended platform image and distribution. PyMuPDF is absent from current runtime and current active scripts, but older Git history and the old production image retain its prior use. Any public-history distribution choice needs owner review. See [pypdfium2 upstream](https://pypdfium2-team.github.io/pypdfium2/readme.html) and [PyMuPDF licensing](https://pymupdf.io/licensing). The project MIT license does not grant rights to these dependencies.
- Python `requirements.txt` pins direct packages but not the complete transitive resolution. The observed container list above is a snapshot; reproduce and review it from the exact release image.
- Dockerfiles use version tags, not immutable digests. Pin base images and rebuild inventory/SBOM for a release candidate.
- The OS table is targeted, not exhaustive. Generate and retain a complete container SBOM and relevant upstream notices, including native wheel/linking dependencies, before public redistribution.
- Frontend package license metadata is recorded from package manifests/upstream projects. Review the precise locked transitive set and include its notices in the distributed artifact where required.
