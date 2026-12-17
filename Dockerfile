# GST Saathi app (CPU). Works as a Hugging Face Docker Space or any container host.
FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 HF_HOME=/tmp/hf PORT=7860 \
    MODEL_ID=Qwen/Qwen3.5-2B ADAPTER_ID=TechAZsure/gst-saathi-qwen3.5-2b MAX_NEW_TOKENS=140
WORKDIR /app
RUN pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu \
 && pip install --no-cache-dir "transformers>=5.0" peft accelerate pandas fastapi uvicorn
COPY app ./app
COPY data/processed/rate_table.csv ./data/processed/rate_table.csv
RUN useradd -m appuser && chown -R appuser /app
USER appuser
EXPOSE 7860
HEALTHCHECK CMD python -c "import urllib.request,os;urllib.request.urlopen(f'http://localhost:{os.environ[\"PORT\"]}/health')"
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT}"]
