FROM python:3.12-slim AS runtime-base
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng tesseract-ocr-hin && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
RUN python -c "from huggingface_hub import snapshot_download; snapshot_download(repo_id='Systran/faster-whisper-tiny', revision='d90ca5fe260221311c53c58e660288d3deb8d356', local_dir='/models/whisper-tiny', allow_patterns=['config.json','model.bin','tokenizer.json','vocabulary.txt'])"
ENV VAADACHECK_WHISPER_MODEL=/models/whisper-tiny
ARG VAADACHECK_APP_VERSION=1.0.0-rc.3-voiceguide-2.1
ARG VAADACHECK_SOURCE_COMMIT=unknown
ENV VAADACHECK_APP_VERSION=${VAADACHECK_APP_VERSION} VAADACHECK_SOURCE_COMMIT=${VAADACHECK_SOURCE_COMMIT}
LABEL org.opencontainers.image.version=${VAADACHECK_APP_VERSION} org.opencontainers.image.revision=${VAADACHECK_SOURCE_COMMIT}
COPY main.py voice.py persistence.py revision.py consent_loop.py financial_intelligence.py financial_consequences.py cost_document_terms.py evidence_lifecycle.py portable_evidence.py .
RUN python -c "from voice import MODEL_PATH, verify_model_assets; verify_model_assets(MODEL_PATH)"
RUN python -c "import hashlib,pathlib; root=pathlib.Path('/app'); files=sorted([p for p in root.iterdir() if p.is_file() and p.name not in {'BUILD_ID'}]); h=hashlib.sha256(); [h.update(p.name.encode()+b'\\0'+p.read_bytes()) for p in files]; pathlib.Path('/app/BUILD_ID').write_text('sha256:'+h.hexdigest()+'\\n')"

FROM runtime-base AS test
COPY requirements-dev.txt .
RUN pip install --no-cache-dir -r requirements-dev.txt
COPY test_*.py .
CMD ["python", "-m", "pytest", "-q"]

FROM runtime-base AS runtime
RUN pip uninstall -y pip setuptools
ENV ORT_DISABLE_TELEMETRY=1 HF_HUB_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1
EXPOSE 8000
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
