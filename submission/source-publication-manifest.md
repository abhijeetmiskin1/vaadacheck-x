# VaadaCheck X source publication review

**Decision requested after review** · Publish the reviewed current-source checkout only if the signed-in Round 2 rules accept it and the source and dependency recipe scope is approved. The original private repository preserves authentic development history. The [ZIP generator](prepare_source_review.py) reads committed application files and has no publishing step.

## Exact local preview

- Archive `vaadacheck-x-source-review.zip` · 94 files · 883,794 bytes · SHA-256 `8dfcd20489fe44c00f9bbf7f364938d4a1f2def27aa2d14cc0fb58a37facbb09`.
- Companion `vaadacheck-x-source-review.files.sha256` lists every relative path and its hash. Manifest SHA-256 `a147ed30840d756fd5c38489707859397da3448be5cbaefc9a7201524cf8f542`.
- Export base `8b33ab7`. Backend, frontend and Compose files match runtime source checkpoint `45581abe462e4d770f40f8b587d69f2454ee4478`, including the telemetry opt-out.
- The reviewed set contains tracked `backend/`, `frontend/`, `fixtures/`, `licenses/pypdfium2-5.15.0/`, the five `submission/screenshots/voiceguide-*.png` images, `docker-compose.yml`, `.gitignore`, `.gitattributes`, and the original `LICENSE`. It adds the exact upstream Lucide license plus a revised README, a comment-only `.env.example`, third-party notices and a source provenance note. [Lucide 0.468.0 license](https://raw.githubusercontent.com/lucide-icons/lucide/0.468.0/LICENSE)
- The preview excludes Git history, older screenshots and internal verification/SBOM records. The deck is a separate competition artifact. Case stores, private media, credentials, local settings, model files, wheels, images and compiled web assets are outside this checkout. The export checked 94 hashes, local links in the three preview Markdown files, and selected credential and local path markers.

## Startup evidence

A fresh extraction without `.git`, `.env`, or `node_modules` passed `docker compose config --quiet` and `docker compose up --build -d --wait` in an isolated project. The test override disabled host port mapping, used fresh tmpfs storage, and set an internal runtime network. The default configuration binds the web UI to port 3000 on loopback. Build-time internet access is needed for uncached upstream dependencies. Docker reused available build layers. No provider keys, local model mount or GPU was needed.

The main page and proxied health endpoint responded from Linux ARM64. Both test images carry revision `45581ab`. The API reported `1.0.0-rc.3-voiceguide-2.1`, ready storage, and `ORT_DISABLE_TELEMETRY=1`. API image `sha256:2fc67d9760554c6532a6c5ece4393363caf4a7f0f077995d8bcccaeac928a1df`. Web image `sha256:a5858658e4585f764a25323760048e0df5a98627b75382aed0c4121efe775485`. Both roots were read-only with all capabilities dropped and no new privileges. No x86-64 run was performed.

The owner's port 13005 remains frontend `75773ee` and API `cbf48a5`. Its API does not include the telemetry opt-out. The isolated source test did not replace any owner or production service.

## Owner decisions by artifact

| Artifact | Status | Evidence and decision |
| --- | --- | --- |
| Original source license | ESTABLISHED | Retain the project MIT license, copyright and permission text. It applies to project-authored material. |
| Third-party source and notices | REQUIRES ACTION | Keep the preview notice text, exact ARM64 PDFium notices and verified Lucide notice. Review any later architecture or artifact separately. |
| Build-time downloads | REQUIRES LEGAL REVIEW | Judges running Compose fetch base images, APT/APK packages, Python wheels including the PyAV bundle, npm dependencies and pinned Whisper weights. Review whether publishing this source and recipe with independent upstream downloads satisfies the applicable terms for the exact proposed distribution. |
| Bundled binary distribution | NOT INCLUDED IN PROPOSED DISTRIBUTION | Hold image or wheel redistribution until the exact codec rights, corresponding source and authentic notices are resolved. [PyAV vendor recipe](https://github.com/PyAV-Org/pyav-ffmpeg/blob/8.1.3-1/patches/ffmpeg.patch) · [FFmpeg guidance](https://ffmpeg.org/legal.html) |
| Model redistribution | NOT INCLUDED IN PROPOSED DISTRIBUTION | The recipe fetches the pinned model into the local API image. If publishing weights or an image later, obtain and review the exact model rights-holder notice. |
| Historical Git publication | NOT INCLUDED IN PROPOSED DISTRIBUTION | Confirm whether the rules require public development history. Full-history disclosure requires review of older PyMuPDF builds and machine-local Git metadata. Record the owner's approved repository-local GitHub name and email for future public commits. |
| Public hosting | NOT INCLUDED IN PROPOSED DISTRIBUTION | The API is for a single local evaluator and lacks public user isolation. No live URL is proposed. |

Git has no configured remote. The connected GitHub login returned no matching installed or public repository, and the exact-name lookup under that login returned 404. A private repository outside the connection remains possible. The available connector has no repository-create action. Once the source scope and exact content are approved, use an owner-confirmed existing repository or have the owner create or authorize a destination through GitHub.

## Submission readiness

| Scope | Status | Remaining condition |
| --- | --- | --- |
| Fictional local demonstration | VERIFIED | Current candidate and verified fictional upload path are available. |
| Human acceptance | EXTERNAL_PREREQUISITE | Record actual hearing, live voice and hardware outcomes in the [existing owner session](../verification/final-human-acceptance.md). |
| Local production promotion | BLOCKED | Requires owner acceptance, a residual security decision and a tested data migration or rollback plan. |
| Reviewed source publication | BLOCKED | Confirm history rules, clear the exact recipe scope, approve public Git identity and authorize the specific repository. |
| Prebuilt image distribution | BLOCKED | Codec, corresponding-source and notice review remains open. |
| Public hosting | DEFERRED | Needs a separate deployment with public user isolation. |
| Competition submission | BLOCKED | `DEMO_NOT_RECORDED`. No finished duration or verified GitHub/YouTube URL. The signed-in dashboard is needed to verify the exact cutoff, timezone, history and live link rules. |

The four Trixie package findings still apply at the package level. The source build retains container hardening and the targeted telemetry opt-out. The earlier remediation and exposure evidence is recorded in the [release review](../verification/sol-audit.md#package-fixes-and-hardening-disposition). The [submission draft](metadata-draft.md), [verified deck](vaadacheck-x-pitch-deck.pdf) and [170-second script](demo-script.md) remain the competition materials.
