# Third-party notices index

This index records notice locations for identified release and development components. It is not a legal opinion and does not claim that every repository-history or platform-specific distribution question is resolved. The project’s [MIT license](LICENSE) applies only to project-authored material under that license, not to dependencies, model weights, OS packages, or historical binaries.

## PDFium and pypdfium2

The installed pypdfium2 5.15.0 ARM64 wheel contained wrapper and PDFium/bundled-component notices. The authentic, unmodified notice files from that wheel are preserved in [`licenses/pypdfium2-5.15.0/`](licenses/pypdfium2-5.15.0/), including `LICENSES/` and `BUILD_LICENSES/`. The copy is tied to that wheel/runtime; verify notices for any other platform artifact and ensure they accompany any distributed image or binary.

Official project guidance: <https://pypdfium2-team.github.io/pypdfium2/readme.html>

## Speech and OCR

- The application provisions `Systran/faster-whisper-tiny` at immutable revision `d90ca5fe260221311c53c58e660288d3deb8d356` during the API image build. The upstream model card declares MIT. Model weights are downloaded into the image and are not checked into this repository. Review the exact revision and include its notice if distributing the image.
- Tesseract and the `tessdata_fast` English/Hindi trained data identify Apache-2.0 notices upstream: <https://github.com/tesseract-ocr/tesseract/blob/main/LICENSE> and <https://github.com/tesseract-ocr/tessdata_fast/blob/main/LICENSE>.
- Browser/OS speech voices are host-provided and are not bundled by this repository.

## Development-only PDF tools

- The pitch-deck generator uses ReportLab 4.5.1, listed in [`submission/requirements.txt`](submission/requirements.txt). Its authentic wheel license is preserved at [`licenses/reportlab-4.5.1/LICENSE`](licenses/reportlab-4.5.1/LICENSE). ReportLab is not installed in the application runtime image.
- The fictional agreement generator uses only Python’s standard library. It does not import PyMuPDF.
- Current application source and active scripts do not import PyMuPDF. Older Git history and the still-running pre-RC2 production image contain earlier PyMuPDF use; distribution of complete history remains an owner-reviewed licensing decision. No history was rewritten.

## Inventory and advisory review

The RC2 ARM64 API and web image SBOMs and lockfile inventory are in [`verification/sbom/rc2/`](verification/sbom/rc2/). The API image carries the pypdfium2 wheel's license tree under its installed `dist-info/licenses` directory; the checked-in notice bundle matches the actual wheel's files (except its generated README). This establishes notice presence, not legal clearance for every platform or the complete container.

Docker Scout v1.27.0 on the final RC2 image digests reports five high API findings in Debian `expat` and `libxml2`, with no fixed version reported, plus one high web finding for Alpine `musl` 1.2.6-r3 (CVE-2026-107891). Alpine’s official tracker marks r3 fixed for the 3.24 branch; Scout’s r6 threshold appears branch-specific. The raw finding remains in SARIF with no suppression. The earlier zlib critical finding is absent from the final image; no critical finding remained. The five API highs are unresolved and block distribution pending remediation or documented security-owner acceptance. This is not a complete security audit. The project MIT license remains unchanged and covers only project-authored material. Publication scope and historical PyMuPDF distribution still require owner review.
