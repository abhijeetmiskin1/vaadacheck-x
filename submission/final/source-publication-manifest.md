# VaadaCheck X source publication review

The 96-file Offline Edition checkout remains the private Round 2 source candidate. The original private repository preserves the development history. The [ZIP generator](prepare_source_review.py) reads committed files and writes a local ZIP and hash manifest.

## Protected private Offline Edition preview

- `directive-18-source-review/vaadacheck-x-source-review.zip` contains 96 files and is 897,442 bytes. SHA-256 `2f59045dd2627eec8a9546b0888ef7527df385e2ced0d9624a62a302c38860de`.
- Companion `vaadacheck-x-source-review.files.sha256` records every exported path and hash. Manifest SHA-256 `a75f2a83f229e2b1d9dfea89386a036788e4bc50f4740e5e47324478f5f39338`.
- Export base `2ab4853`. The `backend/` contents match API `4f5427a8da2ad06f6630c7c89abb45d819564004`. The `frontend/`, Compose files and relay match web/runtime `d7bec358299d9082b3c50391fd7625f4b0e2645e`.
- The root contains `docker-compose.yml`, optional `compose.offline.yaml`, a comment-only `.env.example` and a README for both startup paths. The allowlist contains application source, build recipes, dependency pins and lockfile, fictional PDFs, five project screenshots, provenance and notice text. Git history, Android application sources and APK, model payloads, prebuilt images, wheels, compiled web output, caches, case storage, credentials and owner settings are outside the export.
- Reproduce the archive in a new output directory using `python3 submission/prepare_source_review.py NEW_DIRECTORY --source 2ab4853 --runtime d7bec35 --offline-api-runtime 4f5427a`. The legacy arguments regenerate the 94-file archive byte for byte.

Directive 23 regenerated the archive and manifest byte for byte, verified all 96 payload hashes, reran the generator's privacy-marker and local-link checks, and checked all entries for 10 common credential patterns. The pattern checks found zero matches. A fresh extraction passed both resolved Compose configuration checks with the subprocess environment restricted to `PATH` and `HOME`. The root profile declares `127.0.0.1:3000:3000`; the offline override declares an internal network and no published ports. Compose uses a named case volume. There is no `.env`, secrets block, `env_file` or host model/cache bind mount. This pass covered the allowlist and selected markers.

### Current checkout startup

In the original startup check, both images built from a fresh extraction on Linux ARM64 with cached layers, including the pinned Tiny model and dependency installation. A temporary host-port override exercised the root Compose published-port path on an OS-assigned loopback port. The same images started in the internal offline profile with build and pull disabled. The relay served the main screen and health endpoint without a provider key or host model cache mount.

| Rebuilt preview image | Source | Exact image ID |
| --- | --- | --- |
| API | `4f5427a` | `sha256:bf8a2175ead52c71bb5af334ef621751a399754f5f154b86ab8ca4b8e3b8ef49` |
| Web | `d7bec35` | `sha256:e5b70ce70fa729c4bc5158f73968c5bc9afb1ebab5fb918c450813b7476cf347` |

The images use the same runtime filesystem layers and configuration as the corresponding reviewed D17 images, with the Compose project label changed. The offline profile retains read-only roots, all capabilities dropped, no-new-privileges, and no published container port. An uncached build needs upstream access during provisioning. There is no x86-64 build result for this preview.

## Historical 94-file preview

- Archive `vaadacheck-x-source-review.zip` · 94 files · 883,794 bytes · SHA-256 `8dfcd20489fe44c00f9bbf7f364938d4a1f2def27aa2d14cc0fb58a37facbb09`.
- Companion `vaadacheck-x-source-review.files.sha256` lists every relative path and its hash. Manifest SHA-256 `a147ed30840d756fd5c38489707859397da3448be5cbaefc9a7201524cf8f542`.
- Export base `8b33ab7`. Backend, frontend and Compose files match runtime source checkpoint `45581abe462e4d770f40f8b587d69f2454ee4478`, including the telemetry opt-out.
- The reviewed set contains tracked `backend/`, `frontend/`, `fixtures/`, `licenses/pypdfium2-5.15.0/`, the five `submission/screenshots/voiceguide-*.png` images, `docker-compose.yml`, `.gitignore`, `.gitattributes`, and the original `LICENSE`. It adds the exact upstream Lucide license plus a revised README, a comment-only `.env.example`, third-party notices and a source provenance note. [Lucide 0.468.0 license](https://raw.githubusercontent.com/lucide-icons/lucide/0.468.0/LICENSE)
- The preview excludes Git history, older screenshots and internal verification/SBOM records. The deck is a separate competition artifact. Case stores, private media, credentials, local settings, model files, wheels, images and compiled web assets are outside this checkout. The export checked 94 hashes, local links in the three preview Markdown files, and selected credential and local path markers.

### Historical startup evidence

A fresh extraction without `.git`, `.env`, or `node_modules` passed `docker compose config --quiet` and `docker compose up --build -d --wait` in an isolated project. The test override disabled host port mapping, used fresh tmpfs storage, and set an internal runtime network. The default configuration binds the web UI to port 3000 on loopback. Build-time internet access is needed for uncached upstream dependencies. Docker reused available build layers. No provider keys, local model mount or GPU was needed.

The main page and proxied health endpoint responded from Linux ARM64. Both test images carry revision `45581ab`. The API reported `1.0.0-rc.3-voiceguide-2.1`, ready storage, and `ORT_DISABLE_TELEMETRY=1`. API image `sha256:2fc67d9760554c6532a6c5ece4393363caf4a7f0f077995d8bcccaeac928a1df`. Web image `sha256:a5858658e4585f764a25323760048e0df5a98627b75382aed0c4121efe775485`. Both roots were read-only with all capabilities dropped and no new privileges. No x86-64 run was performed.

The owner's port 13005 remains frontend `75773ee` and API `cbf48a5`. Its API does not include the telemetry opt-out. The isolated source test did not replace any owner or production service.

## Release decisions by scope

| Scope | Status | Evidence and decision |
| --- | --- | --- |
| A. Fictional local evaluation | AVAILABLE | Use the protected competition preview for the fictional walkthrough and the isolated repayment preview for the lifecycle evaluation. Owner H1–H13 and genuine recording remain open. [Owner worksheet](../verification/final-human-acceptance.md) |
| B. Public current-source repository | BLOCKED | The private checkout contains original MIT-licensed source, fictional fixtures, notices and a provisioning recipe. Review the exact recipe and residual dependency risk since judges build from upstream Docker, Debian, PyPI, npm and Hugging Face artifacts. Retain PDFium and Lucide notices. Obtain the owner's target repository, public Git identity and publication authorization. [Dependency inventory](../DEPENDENCIES.md) |
| C. Complete historical Git publication | BLOCKED | Historical commits reference PyMuPDF and contain machine-local Git metadata. Earlier history checks found no tracked PyMuPDF wheel or binary. Review the history independently and obtain explicit owner approval for the complete scope and identities. The recorded signed-in brief calls for public source and did not specify complete history. [Historical review](../verification/sol-audit.md#exact-binaries-and-licensing) |
| D. Docker images | BLOCKED | Distributing a prebuilt image conveys the PyAV wheel and linked FFmpeg and codec libraries, installed model, base OS and other components. The exact codec redistribution path, corresponding source, notices, model rights and artifact-specific security disposition are open. The measured API carries both Debian and CPython copies of Expat. [Binary notices](../THIRD_PARTY_NOTICES.md#pyav-ffmpeg-and-bundled-encoders) · [API inventory](../DEPENDENCIES.md#directive-22-api-verification) |
| E. Pretrained model weights | BLOCKED | The immutable model card declares MIT. Confirm the exact converted model provenance and rights-holder notice before distributing the weights. The private archive carries the build recipe. [Pinned model card](https://huggingface.co/Systran/faster-whisper-tiny/blob/d90ca5fe260221311c53c58e660288d3deb8d356/README.md) |
| F. Android APK | PAUSED | Checkpoint `9e4ac9e` produced the debug APK for local evaluation. A release requires an independent exact Android dependency and notice review, device acceptance and owner authorization. [Android milestone](../verification/final-release-closure.md#android-milestone) |
| G. Public hosted application | DEFERRED | Optional in the signed-in brief. The local single-evaluator deployment needs public user isolation, security and privacy review, and hosting authorization before public exposure. |
| H. Production promotion | BLOCKED | Requires owner acceptance, decision on the remaining dependency and scan findings, and verified migration, recovery and rollback of existing case data before switching the production deployment. [Current dependency findings](../DEPENDENCIES.md#directive-22-api-verification) |

Git has no configured remote or repository-local public identity. The earlier connected GitHub review found no matching repository accessible to that login. An owner-confirmed destination remains necessary for publication.

## Round 2 requirements and readiness

The signed-in brief observed November 29 displays November 30, 2026 at 11:59 p.m. with no timezone shown and allows one submission per team. The public event schedule still gives November 29 as the Round 2 submission date. The authenticated timestamp and current form status were not independently rechecked in this pass. [Participant dashboard](https://hackos.scaler.com/wispr/dashboard.html) · [Public schedule](https://hackos.scaler.com/wispr/#rounds)

The recorded signed-in requirements are a public GitHub source repository, root `docker-compose.yml` that opens the main screen on a published port without `.env` or secret keys, a public or unlisted YouTube walkthrough of at most 180 seconds, and a PDF pitch deck with selectable text covering the problem, users and audience size, dependencies and fallbacks, and launch plan. A public live link is optional. [Round 2 metadata draft](metadata-draft.md) · [Participant dashboard](https://hackos.scaler.com/wispr/dashboard.html)

The private source candidate, [verified nine-page deck](vaadacheck-x-pitch-deck.pdf) and [170-second script](demo-script.md) are ready for review. Human acceptance H1–H13 remains pending. The demonstration is `DEMO_NOT_RECORDED`. Submission requires a real recording with a measured duration, a verified URL for the public GitHub repository and the YouTube video, and owner authorization to publish and submit.
