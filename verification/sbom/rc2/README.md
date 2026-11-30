# RC2 software inventory and vulnerability review

Generated 2026-11-28 for source commit `7a867788525c5cfd065c53f4e03e46ec0ce8d6e9`, version `1.0.0-rc.2`. The candidate was built and tested as Linux ARM64 containers on Apple Silicon.

## Artifacts

| File | Target | Inventory |
| --- | --- | ---: |
| `api-linux-arm64.cdx.json` | API image `sha256:486901d93dd7e5edf13ac0e53c2d5a2ff8ebd4ae16500466943eee29a8c1a1e3` | 316 CycloneDX components |
| `web-linux-arm64.cdx.json` | Web image `sha256:28e59cb7ea4e766b3ace2d65d8bd3238eef14e252831eb620810c39657adbb09` | 26 CycloneDX components |
| `frontend-production-lock.cdx.json` | Frontend production lockfile, `vaadacheck-x-ui@1.0.0-rc.2` | 71 CycloneDX components |
| `api-cves-all.sarif.json` | Exact API image digest above | Full Docker Scout CVE results |
| `web-cves-all.sarif.json` | Exact web image digest above | Full Docker Scout CVE results |

Docker Scout CLI v1.27.0 generated the image inventories and SARIF reports. The inventories use CycloneDX 1.5; `npm sbom --sbom-format cyclonedx` generated the frontend lockfile inventory. Image tags resolve to the exact digests listed here. Dockerfile base references remain mutable tags.

## Vulnerability outcome

The existing API scan found 30 vulnerable packages and 116 reported CVEs: 5 high, 18 medium, 91 low, and 2 unspecified; none were critical. The five high result records affect Debian `expat` and `libxml2`: `CVE-2026-86140`, `CVE-2026-117610`, `CVE-2026-118370`, `CVE-2026-74860`, and `CVE-2026-137992`. Docker Scout reports severity HIGH and fixed version `not fixed` for each scanned Trixie package. Vendor review classifies four as package-level AFFECTED with function-level runtime reachability unresolved. `CVE-2026-74860` requires the separate Python bindings, absent from the image; classify only that binding condition NOT_AFFECTED, while retaining the raw result. Thus there are five raw HIGH records, four affected package findings with reachability uncertainty, and one component-absence determination. See [`rc3-triage.md`](../../security/rc3-triage.md) for package versions and Debian tracker evidence. No suppressions were applied.

Codex Security Deep Scan status is `BLOCKED_EXTERNAL_PERMISSION_PROFILE`; no Deep Scan started. This does not change or refresh the existing Docker Scout artifact. It was not retried, bypassed, or replaced by another scanner.

The web scan reports one high finding, `CVE-2026-107891`, for installed Alpine `musl` `1.2.6-r3`. Docker Scout generic fixed-version field says `1.2.6-r6`, but Alpine official security tracker specifically marks `1.2.6-r3` fixed for the `3.24-main` branch. The candidate is Alpine `3.24.4` and contains `musl-1.2.6-r3`. This is a branch-version mismatch in scanner metadata, not an unapplied package upgrade. The raw finding is retained in SARIF, with no suppression; verify again if the image or Alpine branch changes. [Alpine security tracker](https://security.alpinelinux.org/vuln/CVE-2026-107891)

The existing web SARIF contains one HIGH `CVE-2026-107891` record for Alpine `musl` `1.2.6-r3` in Alpine `3.24.4`. Alpine's official tracker marks `1.2.6-r3` fixed for `3.24-main`; Scout's generic fixed version is `1.2.6-r6`. Preserve the raw record and document this vendor/scanner branch-metadata disagreement; do not suppress it. The web report has no critical finding. The four affected Debian package findings still block promotion absent remediation or security-owner risk acceptance. Docker Scout output is package-advisory evidence, not a complete application security assessment.

`npm audit --omit=dev --audit-level=moderate` found 0 vulnerabilities in production frontend dependencies. This does not cover Python packages, native code, container images, or model files.

## Coverage and limits

- The API and web inventories are bound to the exact final image digests above and include detected OS, Python, and Nginx runtime components. The frontend lockfile inventory is separate.
- Whisper tiny model weights are files downloaded during the API image build from pinned revision `d90ca5fe260221311c53c58e660288d3deb8d356`; Docker Scout does not inventory weights as package components. See `DEPENDENCIES.md` for model and OCR asset provenance.
- The installed `pypdfium2==5.15.0` ARM64 wheel includes `dist-info/licenses`; source notices are preserved in `licenses/pypdfium2-5.15.0/`. The checked-in copy matched the installed notice tree except for its generated README.
- No x86-64 image was built or tested. These inventories do not establish license clearance. PDFium/native/model obligations, the MIT project-license scope, and historical PyMuPDF distribution remain owner/legal review items.
