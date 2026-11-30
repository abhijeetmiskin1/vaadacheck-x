# Third-party notices index

This index records notice locations for release and development components. The project’s [MIT license](LICENSE) covers project-authored material. Dependencies, model weights, base-image packages and historical binaries carry their own terms. See the [publication review](submission/source-publication-manifest.md#release-decisions-by-scope) for artifact-specific decisions.

## PyAV, FFmpeg and bundled encoders

The Linux ARM64 Directive 22 API image at revision `060c594` contains PyAV 18.1.1 from `av-18.1.1-cp311-abi3-manylinux_2_28_aarch64.whl`, SHA-256 `86564224ad0029241181db8721093b8858d914ac0218cbe61c5575a172c4d80b`. All 256 hashed wheel entries match the installed bytes, including 29 bundled shared libraries. PyAV's installed BSD-3-Clause notice matches the notice at the source tag. [PyPI wheel](https://pypi.org/project/av/18.1.1/#av-18.1.1-cp311-abi3-manylinux_2_28_aarch64.whl) · [PyAV source notice](https://github.com/PyAV-Org/PyAV/blob/v18.1.1/LICENSE.txt)

The installed FFmpeg 8.1.3 reports `LGPL version 3 or later` and build flags `--enable-version3`, `--enable-libx264` and `--enable-libx265`. Both video encoders are available. The PyAV tag selects vendor build `8.1.3-1`, which pins x264 revision `b35605ace3ddf7c1a5d67a2eb553f034aef41d55` and x265 4.3. Its patch moves the two encoders from FFmpeg's GPL classification to the version-3 group. That explains the observed runtime label. FFmpeg identifies both open-source encoders as GPL version 2 or later for its standard build. [PyAV vendor manifest](https://github.com/PyAV-Org/PyAV/blob/v18.1.1/scripts/ffmpeg-latest.json) · [Tagged vendor build](https://github.com/PyAV-Org/pyav-ffmpeg/tree/8.1.3-1) · [Vendor patch](https://github.com/PyAV-Org/pyav-ffmpeg/blob/8.1.3-1/patches/ffmpeg.patch) · [FFmpeg codec documentation](https://ffmpeg.org/general.html#External-libraries)

The PyAV maintainer describes GPL and commercial-exception paths in general. The wheel's notice directory has PyAV's own license and author files. Downstream redistribution rights for both encoders, the applicable terms for this exact build, and a verified corresponding-source and notice bundle remain open. Before providing the wheel or an image containing it to a third party, resolve the license path for the complete linked work and retain the exact native source, patches, build and installation scripts, applicable notices, and any required source-delivery mechanism. Review applicable codec patent rights separately. [PyAV maintainer's explanation](https://github.com/PyAV-Org/PyAV/issues/2270) · [x265 rights-holder licensing FAQ](https://www.x265.org/#licensing) · [FFmpeg distribution guidance](https://ffmpeg.org/legal.html)

## PDFium and pypdfium2

The installed pypdfium2 5.15.0 ARM64 wheel contained wrapper and PDFium/bundled-component notices. The authentic, unmodified notice files from that wheel are preserved in [`licenses/pypdfium2-5.15.0/`](licenses/pypdfium2-5.15.0/), including `LICENSES/` and `BUILD_LICENSES/`. The copy is tied to that wheel/runtime; verify notices for any other platform artifact and ensure they accompany any distributed image or binary.

Official project guidance: <https://pypdfium2-team.github.io/pypdfium2/readme.html>

## Speech and OCR

- The API recipe downloads `Systran/faster-whisper-tiny` at immutable revision `d90ca5fe260221311c53c58e660288d3deb8d356`. The pinned model card declares MIT. The tested API image contains the four model payload files and Hugging Face download metadata. A model license file was absent from the model directory. The repository and competition source archive contain the recipe. Before distributing weights or the built API image, establish applicable rights and retain the exact rights-holder notice for the converted weights, plus the license notices for separately shipped inference components. [Pinned model card](https://huggingface.co/Systran/faster-whisper-tiny/blob/d90ca5fe260221311c53c58e660288d3deb8d356/README.md) · [CTranslate2 4.9.1 license](https://github.com/OpenNMT/CTranslate2/blob/v4.9.1/LICENSE)
- Tesseract and the `tessdata_fast` English/Hindi trained data identify Apache-2.0 notices upstream: <https://github.com/tesseract-ocr/tesseract/blob/main/LICENSE> and <https://github.com/tesseract-ocr/tessdata_fast/blob/main/LICENSE>.
- Browser/OS speech voices are host-provided and are not bundled by this repository.

## Development-only PDF tools

- The pitch-deck generator uses ReportLab 4.5.1, listed in [`submission/requirements.txt`](submission/requirements.txt). Its authentic wheel license is preserved at [`licenses/reportlab-4.5.1/LICENSE`](licenses/reportlab-4.5.1/LICENSE). ReportLab is not installed in the application runtime image.
- The fictional agreement generator uses only Python’s standard library. It does not import PyMuPDF.
- Current application source and active scripts do not import PyMuPDF. Older Git history and the still-running pre-RC2 production image contain earlier PyMuPDF use; distribution of complete history remains an owner-reviewed licensing decision. No history was rewritten.

## Browser and Android notices

The [Lucide and Feather-derived icon notices](licenses/lucide-react-0.468.0/LICENSE) accompany the competition source. Review the exact bundled frontend and its transitive notices for any distributed web image or hosted build. The separate [Android milestone](android/README.md) uses AndroidX Compose and CameraX, plus device-provided speech and PDF APIs. Distribution of an APK requires its own dependency and notice inventory. Android's model path and license review are independent of the desktop API image.

## Inventory and advisory review

The [RC2 SBOMs and lockfile inventory](verification/sbom/rc2/) are historical snapshots. The [dependency inventory](DEPENDENCIES.md#directive-22-api-verification) records the exact Directive 22 image observations, including both Expat copies. Review the exact intended distribution and its architecture before relying on either inventory.
