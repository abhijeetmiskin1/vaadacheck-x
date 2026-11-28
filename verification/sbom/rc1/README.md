# RC1 supply-chain snapshots

Generated 2026-11-28 (Asia/Kolkata). These are snapshots of the currently running RC1 ARM64 candidate and the frontend lockfile, not an SBOM for a later rebuilt RC2 image.

| Artifact | Scanner/input | Result | Scope |
| --- | --- | --- | --- |
| `api-linux-arm64.cdx.json` | Docker Scout CLI 1.27.0; local image digest `sha256:7b3ee8c2983dfb606ca7a64ee57d1dde8c73f7a85ffaf18995e550a2d7e3e1ea` | CycloneDX 1.5, 293 components | RC1 API image, linux/arm64 |
| `web-linux-arm64.cdx.json` | Docker Scout CLI 1.27.0; local image digest `sha256:e4d37b8b33287d71bfdc7bd46943ef18733f938af52cd4a91b38197348aa7446` | CycloneDX 1.5, 83 components | RC1 web image, linux/arm64 |
| `frontend-production-lock.cdx.json` | npm 10.9.2 `npm sbom --sbom-format=cyclonedx --omit=dev --package-lock-only` | CycloneDX 1.5, 117 components | Frontend package lock; not an image inventory |

Docker Scout obtained image provenance attestations, but the local Compose image labels do not identify a source commit. Native/system package coverage is limited to what Scout detects. The Whisper model files and their license are not represented as package components in these snapshots and require the separate model inventory in `DEPENDENCIES.md`. Re-generate both image SBOMs after rebuilding the final candidate.

A separate Docker Scout CVE analysis of these same candidate image digests reported 35 vulnerable API packages (195 findings) and 21 vulnerable web packages (198 findings). These are untriaged scanner matches, including base-image and application packages; they are not a finding of exploitability or a clean security review. Re-scan final image digests after reviewing and updating affected dependencies.
