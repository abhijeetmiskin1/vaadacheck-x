# Dependency and model notices

This is a preliminary inventory for the pinned runtime, not legal advice or a complete transitive dependency bill of materials. Recheck package licenses before public distribution.

| Component | Pinned version / source | Reported license |
| --- | --- | --- |
| FastAPI | 0.115.6 | MIT |
| Uvicorn | 0.34.0 | BSD-3-Clause |
| PyMuPDF | 1.25.1 | AGPL-3.0 (commercial license is also offered) |
| python-multipart | 0.0.20 | Apache-2.0 |
| Pydantic | 2.10.4 | MIT |
| faster-whisper | 1.1.0 | MIT |
| CTranslate2 | 4.9.1 | MIT |
| PyAV | 18.1.1 | BSD-3-Clause |
| Requests | 2.32.3 | Apache-2.0 |
| pytesseract | 0.3.13 | Apache-2.0 |
| Pillow | 11.1.0 | MIT-CMU |
| Tesseract OCR | Debian image package | Apache-2.0 |
| Systran faster-whisper-tiny | pinned Hugging Face revision in `backend/Dockerfile` | MIT (model card) |
| React / React DOM | 18.3.1 | MIT |
| TypeScript | 5.7.2 | Apache-2.0 |
| Vite | 6.4.6 | MIT |
| lucide-react | 0.468.0 | ISC |

## Distribution review needed

PyMuPDF is offered under AGPL-3.0 or commercial license terms; see the [official licensing page](https://pymupdf.readthedocs.io/en/latest/about.html). This project currently uses the PyMuPDF Python package for PDF processing. The project maintainer should review the applicable license obligations or obtain appropriate licensing advice before publishing or distributing the application. The project-level MIT `LICENSE` does not replace the notices or terms for third-party dependencies.

This table lists selected direct runtime and UI dependencies. It does not yet include every transitive package, operating-system package, font, or test dependency. Preserve the upstream notices when redistributing those components.
