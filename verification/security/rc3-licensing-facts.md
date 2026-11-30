# RC3 licensing and distribution facts

Date: 2026-11-28 · Inspected source: `1cc60d505d039664591c723bced75f9c877280e7` · Running RC2 image source label: `7a867788525c5cfd065c53f4e03e46ec0ce8d6e9` · Architecture: Linux ARM64.

This is an evidence inventory, not a legal opinion or a declaration that distribution is cleared.

## PDFium / pypdfium2

- Running API image contains `pypdfium2==5.15.0`; `pypdfium2_raw/libpdfium.so` is present and linked by the Python binding. Package metadata reports `BSD-3-Clause, Apache-2.0, dependency licenses`.
- The runtime wheel contains 35 files at `pypdfium2-5.15.0.dist-info/licenses/`. The checked-in `licenses/pypdfium2-5.15.0/` contains those 35 exact files plus a project inventory README; byte comparison found only the extra README. This ties the notice copy to this ARM64 wheel, not to other platforms or future builds.
- The wheel notice directories include common `Apache-2.0`, `BSD-3-Clause`, and `CC-BY-4.0` license texts and build notices for PDFium and its bundled build components. Named notices include PDFium, `pdfium-binaries`, Abseil, AGG, FreeType, HarfBuzz, ICU, lcms, libjpeg-turbo, OpenJPEG, libpng, libtiff, simdutf, zlib, and V8/XFA-related files. Other files explicitly describe platform/build variants (including musl, Android, and LLVM libc). Presence of a build notice does not prove that the corresponding component is linked in this particular ARM64 build; the full list and original text remain under the checked-in notice directory.
- `ldd` on `libpdfium.so` showed runtime links to glibc, `libm`, `libpthread`, `libgcc_s`, and the ELF loader; the other named native code is carried within the PDFium binary or its package. This was a dependency listing, not a full binary license/linkage analysis.
- Upstream describes pypdfium2 as an ABI-level binding to PDFium and notes that PDFium binaries are external packages commonly bundled with the Python package: [pypdfium2 documentation](https://pypdfium2-team.github.io/pypdfium2/readme.html). The project MIT `LICENSE` does not replace these notices. Exact attribution/redistribution duties, especially the CC-BY and bundled-component notices, still require distribution-specific review.

## Other native runtime packages

- The RC2 API image contains `av==18.1.1` (PyAV) as an `abi3` extension plus an `av.libs/` directory. `ldd` on the PyAV extension showed it loads bundled FFmpeg libraries (`libavformat`, `libavcodec`, `libavdevice`, `libavfilter`, `libavutil`, `libswscale`, `libswresample`) and associated shared libraries. The same directory includes `libx264` and `libx265` binaries, as well as bundled Opus, dav1d, SVT-AV1, VPx, WebP, GnuTLS, nettle, libdrm, and XCB libraries. The PyAV wheel also has `sboms/auditwheel.cdx.json`, but this small SBOM lists only seven components, has no license fields for them, and does not inventory the complete `av.libs` tree.
- Directive 09 runtime-path review: `backend/voice.py` directly imports PyAV to validate the uploaded recording's audio stream and duration, then passes encoded bytes to faster-whisper. The installed `faster-whisper==1.1.0` decoder also uses PyAV when given encoded bytes, so removing the application's preflight import or changing `MediaRecorder`'s MIME type would not remove PyAV from the dependency path. A bounded PCM-WAV path using Python `wave`, 16 kHz mono samples, and a NumPy input to faster-whisper appears technically possible because the model accepts sample arrays without its encoded-audio decoder; this has not been built or validated with browser audio and real microphone transcription. Keep PyAV and its distribution restriction until an isolated replacement path is tested and the exact runtime dependency graph is rechecked.
- PyAV's own installed `LICENSE.txt` and package metadata identify the PyAV source package as BSD-3-Clause; that alone does not characterize the bundled FFmpeg/codec binaries. In PyAV upstream issue #2270, a maintainer says its binary-wheel license options are “LGPLv2.1 or later + Commercial exceptions” or “GPLv2 or later”; the discussion points downstream distributors to the x264/x265 terms and documents that the exact exception materials were being requested. This is a material unresolved distribution question for this exact PyAV wheel; no exact applicable x264/x265 exception file was found in the installed wheel's notice directory. See [PyAV issue #2270](https://github.com/PyAV-Org/PyAV/issues/2270), [PyAV FFmpeg build project](https://github.com/PyAV-Org/pyav-ffmpeg), and [FFmpeg licensing notes](https://github.com/FFmpeg/FFmpeg/blob/master/LICENSE.md). The precise license mode/provenance for `av-18.1.1-cp311-abi3-manylinux_2_28_aarch64.whl` has not been independently proven from its build configuration. Do not distribute the API image until an owner/legal reviewer resolves this or the build is changed to a verified, suitably licensed FFmpeg configuration with matching notices.
- Pillow 13.0.0 is also a native binary wheel with a `pillow.libs` directory (including FreeType, HarfBuzz, lcms, PNG, Brotli and related libraries); the complete image SBOM is not a substitute for checking each wheel's bundled notices. CTranslate2 4.9.1 and the speech stack also contain native binaries. No exhaustive linkage/license clearance was performed for those wheels.

## Tesseract OCR assets

- Runtime package versions reported by `dpkg-query`: Tesseract and `libtesseract5` `5.5.0-1+b1`; English and Hindi `tesseract-ocr-eng` / `tesseract-ocr-hin` trained-data packages `1:4.1.0-2`; OSD trained data is also installed at `1:4.1.0-2`.
- Data files are `/usr/share/tesseract-ocr/5/tessdata/eng.traineddata`, `hin.traineddata`, and `osd.traineddata`.
- Debian copyright metadata for the English and Hindi packages identifies their upstream source as `tessdata_fast` and states Apache-2.0 for the data and Debian packaging. The installed engine package copyright file identifies Tesseract as Apache-2.0 (with an additional MIT-licensed `nsis/find_deps.py`). See the packaged copyright files in `/usr/share/doc/tesseract-ocr-eng/copyright`, `/usr/share/doc/tesseract-ocr-hin/copyright`, and `/usr/share/doc/tesseract-ocr/copyright`. Their notices are supplied by the Debian packages in the container; a redistributed image/notice bundle still needs a precise notice-presence check.

## Whisper model and speech runtime

- API image includes files under `/models/whisper-tiny`: `config.json`, `model.bin` (75,538,270 bytes), `tokenizer.json` (2,203,239 bytes), and `vocabulary.txt` (459,861 bytes). The build pins `Systran/faster-whisper-tiny` revision `d90ca5fe260221311c53c58e660288d3deb8d356`; files are not checked into Git.
- The model card at that immutable Hugging Face revision declares MIT: [pinned model revision](https://huggingface.co/Systran/faster-whisper-tiny/tree/d90ca5fe260221311c53c58e660288d3deb8d356). The artifact's license statement is established; it does not independently resolve training-data provenance or any downstream voice/model limitations.
- Installed Python metadata reports `faster-whisper==1.1.0` (MIT) and `ctranslate2==4.9.1` (MIT). `av==18.1.1` and its bundled FFmpeg are a separate licensing issue above.

## Development-only deck generator

- `submission/requirements.txt` pins `reportlab==4.5.1`. `submission/generate_pitch_deck.py` imports ReportLab and generates the committed nine-page PDF; ReportLab is not in the running API/web images.
- The local `licenses/reportlab-4.5.1/LICENSE` is the preserved ReportLab wheel license notice. Retain it if publishing the generator/source or redistributing artifacts in a context where the tool's license notice applies; no legal determination is made for the PDF alone.

## PyMuPDF current and historical scope

- Current RC2 application source and active Python scripts contain no PyMuPDF requirement or `fitz` import; current `backend/requirements.txt` pins pypdfium2. The running RC2 image contains pypdfium2 5.15.0 and no `fitz` module.
- The historical first prototype commit `9dd47ed` contains `pymupdf==1.25.1` in `backend/requirements.txt` and `import fitz` / `fitz.open(...)` in `backend/main.py`. Commit `927dad5` replaces the requirement with `pypdfium2==5.15.0` and removes those active-code imports. Commit `ea3491c` continues the pypdfium2 implementation.
- PyMuPDF 1.25.1 remains in the separately running production V0.4.0 image on port 3000. The official PyMuPDF documentation says PyMuPDF/MuPDF are offered under AGPL or commercial agreements and directs users to review the applicable license: [PyMuPDF license and copyright](https://pymupdf.readthedocs.io/en/latest/about.html#license-and-copyright).
- No history was rewritten, and no PyMuPDF binary was found in the RC2 runtime. Publishing current source with the full existing Git history would retain commits containing the old PyMuPDF dependency and importing code. Owner/legal review must decide whether that history is within intended distribution scope and, if so, what license route applies. No permission to rewrite or replace Git history was given.

## Decisions still required from the owner/reviewer

1. Resolve distribution terms/provenance for the exact PyAV/FFmpeg wheel and its bundled x264/x265 components, or authorize a targeted replacement/rebuild that has verified compatible terms and notices.
2. Review the complete pypdfium2/PDFium/build-component notices and the rest of the native wheel inventory for the intended ARM64 public distribution.
3. Decide whether the current MIT project license accurately reflects contributor rights and intended source distribution; the repository contains no separate legal opinion.
4. Decide whether full history is in the public distribution, accounting for PyMuPDF/MuPDF's AGPL-or-commercial licensing. Do not rewrite history without express authorization.
5. Approve a final notice bundle for the exact production image(s) and confirm that model/OCR/data notices accompany each distribution target. Current evidence is ARM64 only; no x86-64 image was reviewed.
