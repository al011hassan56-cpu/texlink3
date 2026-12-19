FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    TEXLINK_ENV=production \
    TEXLINK_DB_PATH=/app/data/texlink.db \
    TEXLINK_UPLOAD_DIR=/app/data/uploads \
    TEXLINK_BACKUP_DIR=/app/data/backups \
    TEXLINK_ALLOWED_ORIGINS=https://*.hf.space \
    TEXLINK_ALLOW_HF_IFRAME=true \
    TEXLINK_AUTO_SEED=false \
    TEXLINK_DEBUG_RETURN_TOKENS=false \
    TEXLINK_RATE_LIMIT_ENABLED=true

# Hugging Face Spaces requires running as non-root UID 1000
RUN useradd -m -u 1000 user

WORKDIR /app

COPY --chown=user:user requirements.txt .
RUN pip install --upgrade pip && pip install -r requirements.txt

COPY --chown=user:user app ./app
COPY --chown=user:user scripts ./scripts
COPY --chown=user:user static ./static
COPY --chown=user:user templates ./templates
COPY --chown=user:user run.py .

RUN mkdir -p /app/data/uploads /app/data/backups && chown -R user:user /app/data

USER user

EXPOSE 7860

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "7860"]
