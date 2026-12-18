FROM python:3.12-slim-trixie
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 TOKENIZERS_PARALLELISM=false HF_HUB_OFFLINE=1
RUN pip install --no-cache-dir 'torch==2.9.1' --index-url https://download.pytorch.org/whl/cpu && \
    pip install --no-cache-dir 'transformers==4.57.3' 'numpy==2.2.6' 'psycopg[binary]==3.2.12' 'safetensors==0.7.0' 'pgvector==0.4.2'
WORKDIR /app
