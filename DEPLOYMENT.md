# TEXLINK 3.0 — Free Cloud Deployment Guide (Render)

> **تنويه مهم عن التخزين المجاني:** خطة **Render Free** لا تطلب بطاقة بنكية وتدعم **FastAPI** و**HTTPS** تلقائياً، لكن القرص المحلي مؤقت (**Ephemeral Disk**). سيتم مسح أي ملفات مرفوعة أو بيانات `SQLite` محلية عند إعادة التشغيل أو السكون (بعد 15 دقيقة خمول). لذلك هي مناسبة حالياً للنشر **التجريبي / المعاينة (Staging / Demo)** حتى يتم ربط قاعدة بيانات خارجية دائمة مثل **Neon PostgreSQL** (مجانية دائماً بدون بطاقة بنكية) بعد ترحيل طبقة SQL إلى PostgreSQL.

## 1. المتطلبات
- حساب **GitHub** مربوط بالمستودع: `https://github.com/al011hassan56-cpu/texlink3.git` (يفضّل أن يكون `Private`).
- حساب **Render** مجاني بدون بطاقة بنكية: https://dashboard.render.com/

## 2. ملفات النشر المجهزة
- `Procfile` — أمر التشغيل الإنتاجي (`--workers 1` للحفاظ على سلامة SQLite، وقراءة `$PORT` تلقائياً).
- `render.yaml` — Blueprint مجاني بالكامل (`plan: free`) مع `healthCheckPath: /api/health` وتوليد تلقائي لـ `TEXLINK_SECRET_KEY`.
- `.python-version` — تثبيت إصدار `Python 3.12.8`.
- `requirements.txt` — جميع مكتبات التشغيل (`fastapi`, `uvicorn`, `pydantic`, `Jinja2`, `python-multipart`, `cryptography`, `httpx`).

## 3. خطوات النشر على Render (Blueprint أو Web Service)
1. سجّل الدخول إلى **Render** باستخدام **GitHub**.
2. اختر **New → Blueprint** (أو **New → Web Service**).
3. اختر المستودع `al011hassan56-cpu/texlink3` (فرع `main`).
4. تأكد أن الخطة المختارة هي **Free ($0/month)** — لا تضف أي بطاقة بنكية.
5. في **Environment Variables** داخل لوحة Render، اضبط:
   - `TEXLINK_ALLOWED_ORIGINS`: رابط موقعك على Render بعد إنشائه (مثال: `https://texlink-3.onrender.com`).
   - `TEXLINK_SECRET_KEY`: يُولّد تلقائياً عبر `generateValue: true` (لا تضعه أبداً داخل الكود أو GitHub).
   - *(اختياري لمعاينة حسابات تجريبية فقط)*: اضبط `TEXLINK_ENV=development` مؤقتاً أو نفّذ بذر قاعدة البيانات بمتغير `TEXLINK_DEMO_PASSWORD` قوي.
6. اضغط **Apply / Create Web Service**.
7. انتظر اكتمال البناء واختبر الرابط: `https://<service-name>.onrender.com/api/health`.

## 4. خطة الانتقال إلى قاعدة بيانات دائمة مجانية (المرحلة التالية)
- **Neon PostgreSQL (مجاني دائم بدون بطاقة بنكية):** `1 GB` لكل مشروع، `100 CU-hours/شهر`.
- يتطلب ذلك ترحيل طبقة `sqlite3` الخام في `app/database.py` و`app/routers/*.py` إلى `SQLAlchemy 2 + psycopg` مع `Alembic` ونقل نسخة احتياطية من `texlink.db` بعد موافقتك.
