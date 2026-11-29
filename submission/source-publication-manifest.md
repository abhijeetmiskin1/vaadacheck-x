# VaadaCheck X source publication review

**Decision requested after review** · Publish the reviewed current-source checkout only if the signed-in Round 2 rules accept it and the source and dependency recipe scope is approved. The original private repository preserves authentic development history. The [ZIP generator](prepare_source_review.py) reads committed application files and has no publishing step.

## Current private Offline Edition preview

- `directive-18-source-review/vaadacheck-x-source-review.zip` contains 96 files and is 897,442 bytes. SHA-256 `2f59045dd2627eec8a9546b0888ef7527df385e2ced0d9624a62a302c38860de`.
- Companion `vaadacheck-x-source-review.files.sha256` records every exported path and hash. Manifest SHA-256 `a75f2a83f229e2b1d9dfea89386a036788e4bc50f4740e5e47324478f5f39338`.
- Export base `2ab4853`. The `backend/` contents match API `4f5427a8da2ad06f6630c7c89abb45d819564004`. The `frontend/`, Compose files and relay match web/runtime `d7bec358299d9082b3c50391fd7625f4b0e2645e`.
- Compared with the historical allowlist, the export adds `compose.offline.yaml` and `scripts/offline_relay.py`. Its README documents both startup paths from within the checkout and describes the current transcript and financial-ambiguity behavior. No Git history, weights, prebuilt images, wheels, case storage, credentials or owner settings are included.
- Reproduce the archive in a new output directory using `python3 submission/prepare_source_review.py NEW_DIRECTORY --source 2ab4853 --runtime d7bec35 --offline-api-runtime 4f5427a`. The legacy arguments regenerate the 94-file archive byte for byte.

### Current checkout startup

A fresh extraction with no `.git`, `.env`, or `node_modules` verified all 96 hashes and passed Compose config checks for the default and offline profiles. Both images built from that extraction on Linux ARM64 with cached layers, including the pinned Tiny model and dependency installation. The exact root Compose config declares published port 3000 on loopback. A temporary host-port override exercised the same published-port path on an OS-assigned loopback port without touching the running app on port 3000. The same images then started using the internal offline profile with no build or pull. The included relay provided the app and health endpoint. No provider key or model cache was mounted.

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

## Owner decisions by artifact

| Artifact | Status | Evidence and decision |
| --- | --- | --- |
| Original source license | VERIFIED | Retain the project MIT license, copyright and permission text for project-authored material. |
| Current-source recipe and third-party notices | BLOCKED | Review the exact source recipe, including upstream downloads judges initiate for base images, OS packages, PyAV wheels, npm dependencies and pinned Whisper weights. Retain the verified ARM64 PDFium and Lucide notice text. Review each new architecture or artifact separately. |
| Full-history publication | BLOCKED | Requires separate review of older PyMuPDF builds and machine-local Git metadata. The owner must approve repository-local public Git identity. No full-history requirement was stated in the authenticated rules viewed for Directive 18. |
| Prebuilt image, wheel and model distribution | BLOCKED | Requires review of codec rights, corresponding source, exact model terms and authentic notices. The private preview includes source and a provisioning recipe. [PyAV vendor recipe](https://github.com/PyAV-Org/pyav-ffmpeg/blob/8.1.3-1/patches/ffmpeg.patch) · [FFmpeg guidance](https://ffmpeg.org/legal.html) |
| Public hosting | DEFERRED | The authenticated rules list a live link as optional. A separate deployment would require public user isolation and security and distribution approval. |

Git has no configured remote. The connected GitHub login returned no matching installed or public repository, and the exact-name lookup under that login returned 404. A private repository outside the connection remains possible. The available connector has no repository-create action. Once the source scope and exact content are approved, use an owner-confirmed existing repository or have the owner create or authorize a destination through GitHub.

## Submission readiness

| Scope | Status | Remaining condition |
| --- | --- | --- |
| Controlled fictional workflow | VERIFIED | The final isolated candidate and fictional upload path were exercised. The owner-recorded walkthrough is external. |
| Human acceptance | EXTERNAL | Record actual hearing, live voice and hardware outcomes in the [existing owner session](../verification/final-human-acceptance.md). |
| Local production promotion | BLOCKED | Requires owner acceptance, a residual security decision and a tested data migration or rollback plan. |
| Reviewed source publication | BLOCKED | Clear the exact recipe scope, approve public Git identity and authorize the specific public repository. |
| Prebuilt image distribution | BLOCKED | Codec, corresponding-source and notice review remains open. |
| Public hosting | DEFERRED | Needs a separate deployment with public user isolation. |
| Competition submission | BLOCKED | `DEMO_NOT_RECORDED`. No finished duration or verified GitHub/YouTube URL. See the [submission metadata](metadata-draft.md) for the authenticated requirements and remaining owner decisions. |

The four Trixie package findings still apply at the package level. The source build retains container hardening and the targeted telemetry opt-out. The earlier remediation and exposure evidence is recorded in the [release review](../verification/sol-audit.md#package-fixes-and-hardening-disposition). The [submission draft](metadata-draft.md), [verified deck](vaadacheck-x-pitch-deck.pdf) and [170-second script](demo-script.md) remain the competition materials.
