FROM python:3.12-slim
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 && rm -rf /var/lib/apt/lists/*
COPY deployment/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir torch==2.11.0 --index-url https://download.pytorch.org/whl/cpu && pip install --no-cache-dir -r /tmp/requirements.txt pylatexenc requests
COPY exploration/implementations/researchpilot /app/exploration/implementations/researchpilot
COPY exploration/data_pipeline/scripts /app/exploration/data_pipeline/scripts
COPY deployment/fallbacks /app/deployment/fallbacks
RUN useradd --create-home --uid 10001 rag && mkdir /cache && chown rag /cache
ENV PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=4 MKL_NUM_THREADS=4 TOKENIZERS_PARALLELISM=false HF_HOME=/cache/huggingface
USER rag
EXPOSE 8501
CMD ["python", "-m", "streamlit", "run", "deployment/fallbacks/app.py", "--server.address=127.0.0.1", "--server.port=8501", "--server.headless=true", "--browser.gatherUsageStats=false"]
