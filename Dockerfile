# GST Saathi app on CPU. Works as a Hugging Face Docker Space (free CPU: 2 vCPU, 16 GB) or any container host.
# The adapted model runs in float32 with the LoRA merged; answers stop after the HSN line (the part that is
# checked against the official table) and the source line is added from the official entry.
FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 HF_HOME=/tmp/hf PORT=7860 \
    MODEL_ID=Qwen/Qwen3.5-2B ADAPTER_ID=TechAZsure/gst-saathi-qwen3.5-2b MODEL_VERSION=v5 PIPELINE=v3 \
    DEVICE=cpu MERGE_LORA=1 ANSWER_MODE=short TORCH_THREADS=2 MAX_NEW_TOKENS=100 LOAD_IN_BACKGROUND=1
WORKDIR /app
COPY requirements-app.txt requirements-model.txt ./
RUN pip install --no-cache-dir "torch==2.15.0" --index-url https://download.pytorch.org/whl/cpu \
 && pip install --no-cache-dir -r requirements-app.txt -r requirements-model.txt
COPY app ./app
COPY data/processed/rate_table.csv ./data/processed/rate_table.csv
RUN useradd -m appuser && mkdir -p /app/data/app && chown -R appuser /app
USER appuser
EXPOSE 7860
HEALTHCHECK CMD python -c "import urllib.request,os;urllib.request.urlopen(f'http://localhost:{os.environ[\"PORT\"]}/health')"
# Keep the workspace: docker run -v saathi-data:/app/data/app ...   Private: -e SAATHI_PASSWORD_HASH=$(python -m app.auth '<pw>')
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT} --proxy-headers --forwarded-allow-ips '*'"]
