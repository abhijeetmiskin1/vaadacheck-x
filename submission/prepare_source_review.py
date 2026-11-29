"""Create a local-only current-source preview and per-file hashes."""
import argparse
from hashlib import sha256
from pathlib import Path, PurePosixPath
import re
import subprocess
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
TOP_LEVEL = {".gitattributes", ".gitignore", "LICENSE", "docker-compose.yml"}
OFFLINE_FILES = {"compose.offline.yaml", "scripts/offline_relay.py"}
PREFIXES = ("backend/", "frontend/", "fixtures/", "licenses/pypdfium2-5.15.0/",
            "submission/screenshots/voiceguide-")
ICON_LICENSE = "licenses/lucide-react-0.468.0/LICENSE"
ICON_LICENSE_SHA = "1e7290b35280a048667bbf0ebabac1c7fd52a75300e8b2946ac165715997f2bc"
NOTICES = """# Third-party notices

The repository [MIT license](LICENSE) covers original VaadaCheck X material.
External packages, native components and model weights have their own terms.

- The [PDFium notice tree](licenses/pypdfium2-5.15.0/README.md) preserves the pypdfium2 5.15.0 wheel notices verified for Linux ARM64. Review the installed artifacts on other architectures. [pypdfium2 upstream](https://github.com/pypdfium2-team/pypdfium2)
- [Python dependencies](backend/requirements.txt) include PyAV 18.1.1. PyAV source uses BSD-3-Clause. Its ARM64 wheel bundles FFmpeg and the x264/x265 encoders. Codec rights, corresponding source and notices require separate review before distributing a built image or wheel. [Vendor patch](https://github.com/PyAV-Org/pyav-ffmpeg/blob/8.1.3-1/patches/ffmpeg.patch) · [FFmpeg guidance](https://ffmpeg.org/legal.html)
- The [API Dockerfile](backend/Dockerfile) installs Tesseract with English and Hindi trained data from Debian and downloads the pinned multilingual faster-whisper model. The pinned model card declares MIT. Review applicable model and trained-data notices before distributing a built image. [Tesseract](https://github.com/tesseract-ocr/tesseract) · [Pinned model card](https://huggingface.co/Systran/faster-whisper-tiny/blob/d90ca5fe260221311c53c58e660288d3deb8d356/README.md)
- The [frontend lockfile](frontend/package-lock.json) identifies npm dependencies for the browser build. The UI and screenshots use Lucide icons. [Lucide and Feather-derived icon notices](licenses/lucide-react-0.468.0/LICENSE)

The checkout contains application source, fictional fixtures, screenshots and
notice text. Building it downloads Docker base images, OS packages, Python
wheels, npm dependencies and pinned model files. Installed dependencies and
generated assets remain in the locally built images.
"""


def git(*args: str) -> bytes:
    return subprocess.check_output(["git", *args], cwd=ROOT)


def proposed_files(source: str, runtime: str, offline_api_runtime: str | None = None) -> dict[str, bytes]:
    if offline_api_runtime:
        git("diff", "--exit-code", offline_api_runtime, source, "--", "backend")
        git("diff", "--exit-code", runtime, source, "--", "frontend", "docker-compose.yml", *sorted(OFFLINE_FILES))
    else:
        git("diff", "--exit-code", runtime, source, "--", "backend", "frontend", "docker-compose.yml")
    selected_paths = TOP_LEVEL | OFFLINE_FILES if offline_api_runtime else TOP_LEVEL
    tracked = git("ls-tree", "-r", "--name-only", "-z", source).decode().rstrip("\0").split("\0")
    files = {name: git("show", f"{source}:{name}") for name in tracked
             if name in selected_paths or name.startswith(PREFIXES)}
    readme = git("show", f"{source}:README.md").decode()
    replacements = (
        (" The current VoiceGuide 2.1 evaluation runs on [port 13005](http://127.0.0.1:13005). Its source and image identities are recorded in the [release audit](verification/sol-audit.md).",
         " This checkout contains VoiceGuide 2.1. See [source provenance](SOURCE_PROVENANCE.md)."),
        ("The synthetic speech and scanned-page checks in `verification/acceptance-report.md` are small engineering checks, not representative accuracy studies. ", ""),
        ("See the [owner acceptance sheet](verification/final-human-acceptance.md) and the [release audit](verification/sol-audit.md) for the verified checks and distribution gates.", "Use fictional examples for evaluation."),
        ("The [release audit](verification/sol-audit.md) records the tested runtime and sample sizes.",
         "See [third-party notices](THIRD_PARTY_NOTICES.md) for the dependencies installed by Docker."),
    )
    if offline_api_runtime:
        offline_start = """Provision once while connected, then use the offline profile. Python 3 runs
the loopback relay through the local Docker CLI. Use Docker Engine with the
Compose plugin that supports the `!reset` tag and isolated bridge gateway mode.

```sh
offline() { docker compose -p vaadacheck-offline-eval -f docker-compose.yml -f compose.offline.yaml "$@"; }
offline build
offline up --no-build --pull never --wait -d
python3 scripts/offline_relay.py --project vaadacheck-offline-eval --port 0
```

Open the loopback URL printed by the relay. The containers publish no host ports
and use an isolated internal bridge. Runtime requires no model download, API
key, personal model cache, or GPU. Install device-local Hindi or English voices
during provisioning for spoken replies. Text remains available on devices
without a matching local voice. Stop the relay with `Ctrl+C`, then run
`offline stop` to stop the containers while retaining the saved-case volume."""
        replacements += (
            ("Use the [offline setup and verification guide](verification/offline-edition.md)\n"
             "to provision the Docker images, start the isolated containers without building\n"
             "or pulling, and connect your browser through the local relay on port 13015.\n"
             "Python 3 on the host runs the relay using the local Docker CLI. Choose an\n"
             "installed Hindi or English voice for spoken replies. Text remains available\n"
             "when your device has no matching local voice.", offline_start),
            ("Local multilingual faster-whisper tiny transcription with financial vocabulary hotwords and a typed fallback.",
             "Local multilingual Faster-Whisper Tiny with automatic language detection, editable transcript review and a typed fallback."),
            ("If ASR reports “one lock rupees,” VaadaCheck keeps that raw wording, shows “one lakh rupees” only as a suggestion, and leaves the amount unconfirmed until you resolve or skip it.",
             "Review unclear speech in the editable transcript. When an ambiguous spoken amount would change existing claims, repeat the amount or edit the transcript before updating the case."),
        )
    for old, new in replacements:
        if readme.count(old) != 1:
            raise ValueError("The source README changed. Review the public copy before exporting.")
        readme = readme.replace(old, new)
    files["README.md"] = readme.encode()
    files[".env.example"] = b"# VaadaCheck X needs no environment variables. Run docker compose up --build.\n"
    files["THIRD_PARTY_NOTICES.md"] = NOTICES.encode()
    runtime_provenance = (f"The API matches `{offline_api_runtime}` and the web and offline runtime files match `{runtime}`.\n"
                          "The default ASR uses the pinned multilingual Whisper Tiny model. The API opts out of provider and runtime telemetry."
                          if offline_api_runtime else
                          f"The runtime files match commit `{runtime}`, including the ONNX Runtime telemetry opt-out.")
    files["SOURCE_PROVENANCE.md"] = f"""# Source provenance

VaadaCheck X VoiceGuide 2.1 prepared for review as a current-source checkout.
The application files come from development commit `{source}`.
{runtime_provenance}
The original repository retains the authentic development history. This preview does not supply that history.
The README and third-party notices describe this checkout.
""".encode()
    icons = git("show", f"{source}:{ICON_LICENSE}") if offline_api_runtime else (ROOT / ICON_LICENSE).read_bytes()
    if sha256(icons).hexdigest() != ICON_LICENSE_SHA:
        raise ValueError("The Lucide notice differs from the verified upstream tag.")
    files[ICON_LICENSE] = icons
    return files


def check_files(files: dict[str, bytes]) -> None:
    blocked_parts = {".git", "dist", "node_modules", ".venv", ".data", "uploads", "cache"}
    allowed_suffixes = {".py", ".txt", ".json", ".ts", ".tsx", ".css", ".mjs",
                        ".html", ".conf", ".md", ".yml", ".yaml", ".pdf", ".png", ".ijg", ""}
    marker = re.compile(rb"-----BEGIN (?:OPENSSH |RSA |EC )?PRIVATE KEY-----|"
                        rb"github_pat_[A-Za-z0-9_]{35,}|sk-(?:proj-)?[A-Za-z0-9_-]{24,}|"
                        rb"/Users/|@[a-z0-9.-]+\.local\b", re.I)
    for name, data in files.items():
        path = PurePosixPath(name)
        if ((name != ".env.example" and path.suffix not in allowed_suffixes)
                or blocked_parts.intersection(path.parts)):
            raise ValueError(f"Unreviewed path: {name}")
        if path.suffix == ".pdf":
            if not name.startswith("fixtures/fictional-") or not data.startswith(b"%PDF-"):
                raise ValueError(f"Unreviewed PDF: {name}")
        elif path.suffix == ".png":
            if not name.startswith("submission/screenshots/voiceguide-") or not data.startswith(b"\x89PNG"):
                raise ValueError(f"Unreviewed screenshot: {name}")
        elif b"\0" in data or marker.search(data):
            raise ValueError(f"Unreviewed binary or private marker: {name}")

    for name in ("README.md", "THIRD_PARTY_NOTICES.md", "SOURCE_PROVENANCE.md"):
        links = re.findall(rb"!?\[[^\]]*\]\(([^) ]+)\)", files[name])
        for link in links:
            destination = link.decode().split("#", 1)[0]
            if destination and "://" not in destination and destination not in files:
                raise ValueError(f"Missing local target in {name}: {destination}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--source", default="8b33ab7")
    parser.add_argument("--runtime", default="45581ab", help="Runtime source, or web source for a split offline build")
    parser.add_argument("--offline-api-runtime", help="API source for an Offline Edition split build")
    args = parser.parse_args()
    source = git("rev-parse", args.source).decode().strip()
    runtime = git("rev-parse", args.runtime).decode().strip()
    offline_api_runtime = git("rev-parse", args.offline_api_runtime).decode().strip() if args.offline_api_runtime else None
    files = proposed_files(source, runtime, offline_api_runtime)
    check_files(files)
    args.output.mkdir(parents=True, exist_ok=True)
    archive = args.output / "vaadacheck-x-source-review.zip"
    hashes = args.output / "vaadacheck-x-source-review.files.sha256"
    with ZipFile(archive, "w") as output:
        for name, data in sorted(files.items()):
            info = ZipInfo(f"vaadacheck-x/{name}", date_time=(2026, 11, 29, 0, 0, 0))
            info.external_attr = 0o100644 << 16
            output.writestr(info, data, compress_type=ZIP_DEFLATED, compresslevel=9)
    with ZipFile(archive) as staged:
        if staged.testzip() or len(staged.namelist()) != len(files):
            raise ValueError("Source archive failed integrity checking.")
    hashes.write_text("".join(f"{sha256(data).hexdigest()}  {name}\n"
                              for name, data in sorted(files.items())), encoding="utf-8")
    print(f"{len(files)} files · {archive.stat().st_size} bytes")
    print(f"archive  {sha256(archive.read_bytes()).hexdigest()}")
    print(f"manifest {sha256(hashes.read_bytes()).hexdigest()}")


if __name__ == "__main__":
    main()
