# RC3 container and runtime hardening review

Date: 2026-11-28 · Read-only review of candidate `1.0.0-rc.2` at `127.0.0.1:13003` (Linux ARM64). No files, containers, or volumes were changed by this review.

## Observed configuration

| Control | Observed state | Evidence |
| --- | --- | --- |
| Host exposure | Web binds only `127.0.0.1:13003`; API port 8000 is `expose`d to the Compose network and has no host port. | `docker port`, container port inspection, `docker-compose.yml`, candidate override. |
| Host mounts / Docker socket | API has one named volume at `/data`; web has no mount. No host path bind, device, privileged mode, or Docker socket. | Container inspect: `vaadacheck-x-rc1_vaadacheck_data:/data`; no socket at `/var/run/docker.sock`. |
| API identity | API process runs as UID/GID 0. Root filesystem is writable. All default capabilities remain; `NoNewPrivs=0`. No memory, CPU, or PID limits are set. | `docker top`, `/proc/1/status`, container HostConfig. |
| Web identity | Nginx master runs as root; workers run as UID/GID 101. Root filesystem is writable. No capability drops, no-new-privileges, resource limits, or mounts are configured. | `docker top`, container HostConfig. |
| Filesystem writes | SQLite and uploaded saved document blobs write under `/data`; the candidate directory is `0:0 755` and its database is `0:0 644`. SQLite journal files are colocated with the database. OCR calls pytesseract's `NamedTemporaryFile`-based save helper, so the API needs writable `/tmp`. | `VAADACHECK_DB_PATH=/data/vaadacheck.sqlite3`, `SQLiteStore`, `stat`/`ls`, and installed pytesseract `save()` source. |
| Upload limits | Nginx limits request bodies to 13 MiB. The API accepts document files up to 12 MiB, PDFs up to 100 pages, images up to 20 megapixels, and audio up to 15 MiB / 60 seconds. | `frontend/nginx.conf`, `backend/main.py`, `backend/voice.py`. |
| Document processing bounds | PDF OCR render scale is capped at 180 DPI and page pixel area at approximately 20 MP. Image dimensions are checked before conversion. These are per-page limits, not an aggregate work or wall-time limit. | `extract_pdf` and `extract_image` in `backend/main.py`. |
| Processing timeout | No application-level deadline was found for PDFium page loops, Tesseract OCR, or Whisper transcription. The SQLite connection has a 10-second busy timeout. | `backend/main.py`, `backend/voice.py`, `backend/persistence.py`. |
| Nginx writable paths | Nginx PID is `/run/nginx.pid`; compiled client-body and proxy temp locations are under `/var/cache/nginx/`, owned by UID 101. | Runtime `nginx -V`, `nginx -T`, and `stat`; Compose has no tmpfs mounts. |

## Attack-surface observations

Uploaded PDF/image bytes are accepted by the FastAPI API and processed in the API process. PDFium receives in-memory bytes; scanned-page OCR invokes the installed Tesseract executable through pytesseract. Image decoding uses Pillow. Audio decoding and local Whisper inference also run in the API process. These paths handle untrusted input while the API process runs as root and with the default container capability set. No host bind or Docker socket was found, and the API has no host-published port; Nginx is the public-to-host entry point and is loopback-only in this candidate.

The upload-size and page/image-pixel guards limit individual inputs, but do not by themselves bound total CPU time, aggregate OCR work across 100 pages, concurrent requests, or all multipart parser buffering. Nginx's 13 MiB request limit protects the browser path; the API's port is internal to the Compose network, so that proxy limit does not apply to another container that can reach port 8000. I did not inspect every framework multipart default or measure peak memory under concurrent hostile inputs.

## Narrow, testable hardening recommendations

1. **First low-risk test candidate:** add `security_opt: ["no-new-privileges:true"]` and `cap_drop: ["ALL"]` to API and web Compose services. Both services listen above privileged port 1024, and the API's inspected paths show no need for added Linux capabilities. Test startup, health, OCR, PDF text extraction, ASR initialization, and Nginx proxying on a disposable RC3 project before adopting. No such setting was applied in this read-only review.
2. **Bound OCR execution:** pass a finite timeout to each `pytesseract.image_to_data` call and return a handled error on timeout. Exercise normal and synthetic slow/large OCR fixtures. The current 12 MiB, page-count, and per-page pixel checks do not establish a processing deadline. Do not kill or alter production data while evaluating this.
3. **Evaluate read-only root filesystems only with explicit writable paths:** API needs writable `/data` and `/tmp`; pytesseract creates a temporary image file. Web Nginx needs writable `/run` for its PID and `/var/cache/nginx/{client_temp,proxy_temp,fastcgi_temp,uwsgi_temp,scgi_temp}` paths. A read-only-root test therefore requires bounded tmpfs mounts for those paths while keeping the existing named data volume writable. Verify an existing volume's ownership and database startup before changing API identity or permissions.
4. **Do not select CPU, memory, or PID ceilings from guesswork.** Benchmark OCR, first ASR model initialization, and transcription at the intended concurrency on ARM64 before setting Compose resource limits. The observed configuration currently sets none.
5. **Non-root API remains desirable but is a migration task, not a safe one-line switch.** The current `/data` mount and candidate SQLite file are root-owned. A non-root user requires an explicit ownership/permission plan that preserves saved cases and documents, plus temp-directory and OCR/ASR checks. No `chown`, ownership change, volume recreation, or user switch was performed.

## Limits and status

This is a configuration review, not an exploitability assessment or successful hardening test. No service, Dockerfile, Compose file, candidate data, or production deployment was modified. The actual five Debian CVE package paths and vendor status are being assessed separately in the RC3 security triage; this review does not infer whether those particular components are reachable or fixed. Minimum low-risk recommendation is to test capability dropping and no-new-privileges in an isolated candidate, then handle OCR execution timeouts. Root execution, writable root filesystems, and absent resource ceilings remain residual risks until changed and verified.
