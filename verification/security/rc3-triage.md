# RC3 API vulnerability triage

**Scope:** exact five Docker Scout high findings retained in the RC2 API SARIF; no suppressions, exceptions, exploit payloads, or application changes were made for this review.

**Codex Security Deep Scan status: `BLOCKED_EXTERNAL_PERMISSION_PROFILE`. No scan started.** This review uses only the already-existing Docker Scout SARIF/SBOM artifacts and public Debian tracker evidence. The restricted Deep Scan was not retried, bypassed, or replaced by another scanner. The five findings below each have scanner severity HIGH and scanner-reported fixed version `not fixed` for the scanned Trixie packages. The existing raw results are the source of these scanner fields; vendor branch status is assessed separately below.

## Scan identity

| Field | Observed value |
| --- | --- |
| Scanner | Docker Scout CLI v1.27.0 |
| Recorded scan artifact time | 2026-11-28 17:06:52 IST (SARIF write time; exact scanner start time is not recorded) |
| Candidate | VaadaCheck X 1.0.0-rc.2; source `7a867788525c5cfd065c53f4e03e46ec0ce8d6e9` |
| API image | `sha256:486901d93dd7e5edf13ac0e53c2d5a2ff8ebd4ae16500466943eee29a8c1a1e3` |
| Platform / OS | `linux/arm64`; Debian GNU/Linux 13 (Trixie), `/etc/debian_version` 13.8 |
| Raw result | [`api-cves-all.sarif.json`](../sbom/rc2/api-cves-all.sarif.json) |
| Package inventory | [`api-linux-arm64.cdx.json`](../sbom/rc2/api-linux-arm64.cdx.json) |

The SARIF contains five distinct CVE IDs and five high results, grouped over two binary packages. This is not five duplicate observations of one CVE. Four findings have Debian Trixie vulnerable package status; the fifth maps a Python-bindings-only issue to the shared-library package even though the binding binary is absent from this image (details below).

## Finding table

| CVE | Binary package / installed version | Debian source package / Trixie status | Debian fix evidence available on 2026-11-28 | Finding classification and scope |
| --- | --- | --- | --- | --- |
| CVE-2026-86140 | `libxml2:arm64` `2.12.7+dfsg+really2.9.14-2.1+deb13u3` | `libxml2`; vulnerable | Debian tracker lists the Trixie package as vulnerable; fixed in forky/sid at `2.15.4+dfsg-1`. No Trixie fixed version is listed. | **AFFECTED at package level.** The bug is a stack buffer overflow in `xmlSnprintfElements` (`valid.c`). Runtime call reachability from supported PDF/image processing was not established; see attack-surface notes. |
| CVE-2026-117610 | `libexpat1:arm64` `2.9.0-1~deb13u1` | `expat`; vulnerable | Debian tracker lists Trixie as vulnerable; fixed in forky at `2.10.0-1` and sid at `2.11.0-1`. No Trixie fixed version is listed. | **AFFECTED at package level.** NULL dereference in external-entity subparser initialization, requiring attacker-controlled incremental/stream chunking of an external entity. App XML-parser reachability is unproven. |
| CVE-2026-118370 | `libexpat1:arm64` `2.9.0-1~deb13u1` | `expat`; vulnerable | Debian tracker lists Trixie as vulnerable; fixed in forky at `2.10.0-1` and sid at `2.11.0-1`. No Trixie fixed version is listed. | **AFFECTED at package level.** Signed integer overflow in `storeAtts`; the upstream description requires an extremely large XML start tag (over 2^30 attributes). The app has a 12 MiB upload limit and does not parse uploaded XML, but that alone is not proof of non-reachability. |
| CVE-2026-74860 | `libxml2:arm64` `2.12.7+dfsg+really2.9.14-2.1+deb13u3` | `libxml2`; source tracker says vulnerable | Debian tracker lists Trixie as vulnerable and forky/sid fixed at `2.15.4+dfsg-1`; upstream fix is associated with 2.15.3. No Trixie fixed version is listed. | **NOT_AFFECTED for the advisory’s Python-binding condition in this image.** The CVE description is specifically in libxml2 Python bindings. Debian ships those as a separate `python3-libxml2` binary package; it is not installed, `dpkg-query` finds no binding files, and project source has no libxml2/lxml import. The scanner’s source/package-level match is retained; this conclusion is limited to the missing binding component, not a blanket statement about the shared library. |
| CVE-2026-137992 | `libexpat1:arm64` `2.9.0-1~deb13u1` | `expat`; vulnerable | Debian’s expat source tracker lists this CVE as open/vulnerable in bookworm, Trixie, forky, and sid. No fixed version is listed. | **AFFECTED at package level.** Quadratic CPU denial of service through repeated duplicate `ATTLIST` declarations in an XML DTD. The candidate package version is within the CNA’s reported affected range. App XML-parser reachability is unproven. |

## Debian backport and version assessment

The scanner findings include distro-specific PURLs (`os_distro=trixie`, `os_version=13`) and package versions. Debian’s own tracker independently identifies the installed Trixie versions as vulnerable for CVE-2026-86140, -117610, -118370, and -137992. Therefore, these four are **not** dismissed as “old upstream-looking version” false positives; Debian has no Trixie backport/fixed version recorded for them at the observation time. Debian lists fixed package versions in forky/sid for the first three, while CVE-2026-137992 remains open even in sid at the tracked version.

For CVE-2026-74860, the Debian source tracker status is vulnerable, but the advisory’s affected code is the Python binding. Debian’s package catalog separates `python3-libxml2` from `libxml2`; the RC2 image contains only the latter. This is a component-presence distinction, not a version-comparison disagreement. The raw Docker Scout result remains in SARIF and was not suppressed.

At image build time the installed packages were the only versions recorded in the container’s apt status database after apt lists were removed. A live `apt-cache policy` after build could not prove repository availability (only installed status remained). The Debian tracker is the authoritative evidence used here for whether a Trixie fix was recorded.

## Runtime exposure observations

Observed in the final candidate image and source:

- The API accepts PDF, JPEG, and PNG files with a 12 MiB limit. PDF parsing is performed by pypdfium2/PDFium. Scanned-page OCR sends rendered page images to the Tesseract command. The relevant code path is in `backend/main.py`; the current app source does not import `xml`, `pyexpat`, `lxml`, or `libxml2`, and it does not parse user-supplied XML.
- `python3-libxml2` and `lxml` are absent. The `libxml2` shared library is present and is in the dynamic dependency closure of Tesseract through `libarchive`; Tesseract is invoked for OCR. The review did not establish that the supported image/PDF OCR calls reach `xmlSnprintfElements` or the affected Python-binding code. Keep CVE-2026-86140 classified as package-affected with function-level reachability unresolved; do not convert absence of an explicit import into a “not affected” conclusion.
- `libexpat1` is installed. The running API process did not have `libexpat.so` mapped at inspection time. Debian `libfontconfig` depends on the shared expat library, but fontconfig was not observed in the Tesseract dynamic-dependency output. Python’s `pyexpat` extension reports `expat_2.9.0` but has no dynamic `libexpat.so` dependency; its exact build/link provenance was not established. App code does not call that extension. This is an additional runtime inventory uncertainty, not evidence that the expat advisories are fixed or unreachable.
- The CVE-2026-118370 upstream condition requires an extremely large XML attribute count; 12 MiB accepted uploads cannot carry the described multi-gigabyte XML payload as a single file. The app also does not expose an XML upload type. This narrows the described attack path, but is not a fix for the installed package or proof against every indirect path.
- API PID 1 did not have `libxml2.so` or `libexpat.so` mapped at the inspected idle time. The OCR child process has a different dynamic dependency set; no live exploit or crafted attack payload was run.

These checks establish package presence and some dependency paths, but do not form a full native call graph or prove that attacker-controlled document bytes cannot reach every vulnerable function. The residual reachable attack surface for CVE-2026-86140 and the three expat findings remains **under investigation**. No claim of “not affected” is made for those four findings.

## Current security decision

- Four Debian package-level findings are vendor-confirmed vulnerable for the installed Trixie package versions. Their app-specific function reachability remains unproven, and Debian has no Trixie fix recorded for them at review time. Treat as material residual risk; no risk acceptance or waiver was given in this triage.
- CVE-2026-74860 is not applicable to the current image’s missing `python3-libxml2` binding condition, while its raw source-package scanner result remains preserved.
- The Alpine musl result is handled separately in [`verification/sbom/rc2/README.md`](../sbom/rc2/README.md).
- No remediation, scanner suppression, base-image change, source-history change, or risk acceptance was performed by this investigation.

## Authoritative references

- [Debian Security Tracker: libxml2](https://security-tracker.debian.org/tracker/source-package/libxml2)
- [Debian Security Tracker: expat](https://security-tracker.debian.org/tracker/source-package/expat)
- [Debian CVE-2026-86140](https://security-tracker.debian.org/tracker/CVE-2026-86140)
- [Debian CVE-2026-74860](https://security-tracker.debian.org/tracker/CVE-2026-74860)
- [Debian CVE-2026-117610](https://security-tracker.debian.org/tracker/CVE-2026-117610)
- [Debian CVE-2026-118370](https://security-tracker.debian.org/tracker/CVE-2026-118370)
- [Debian Trixie `libxml2` binary package](https://packages.debian.org/en/trixie/libs/libxml2)
- [Debian Trixie `python3-libxml2` binding package](https://packages.debian.org/trixie/python3-libxml2)
- [Debian tracker source-package file includes CVE-2026-137992 status](https://security-tracker.debian.org/tracker/source-package/expat)
- [Docker Scout CLI](https://docs.docker.com/scout/)
