# TEXLINK 3.0 — Deployment Instructions

## 1. المتطلبات الأساسية (Prerequisites)
- Python 3.11+
- `pip`

## 2. التشغيل المحلي (Local Production-Like Run)
```bash
cd texlink3
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# عدّل TEXLINK_SECRET_KEY في ملف .env قبل التشغيل
python3 run.py
```
افتح المتصفح على: `http://localhost:8000`

## 3. التشغيل الإنتاجي (Production Server with Uvicorn / Systemd)
```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 2
```
يوصى بوضع خادم **Nginx** أو **Caddy** كـ Reverse Proxy أمام التطبيق مع تفعيل شهادة SSL (HTTPS).

## 4. تشغيل الاختبارات الآلية (Verification)
```bash
python3 -m unittest discover -s tests -v
```
