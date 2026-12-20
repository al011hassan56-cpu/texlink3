# TEXLINK — دليل الترحيل من SQLite إلى PostgreSQL (Neon / Supabase)

يوفر هذا الدليل مساراً آمناً وقابلاً للتحقق لنقل قاعدة البيانات من `texlink.db` إلى **PostgreSQL** (مثل Neon أو Supabase) لتمكين التخزين الدائم على Vercel أو أي استضافة Serverless.

> [!IMPORTANT]
> الأداة `scripts/export_sqlite_to_postgres.py` تفتح `texlink.db` بوضع **القراءة فقط (`mode=ro`)** ولا تعدّل أو تحذف أي بيانات من القاعدة الأصلية.
> لا تقم برفع ملفات `postgres_data.sql` أو روابط اتصال `DATABASE_URL` إلى GitHub.

## 1) إنشاء نسخة احتياطية وتصدير ملفات الترحيل
```powershell
# 1) احتفظ بنسخة احتياطية
Copy-Item texlink.db "backups\texlink_pre_pg_$(Get-Date -Format 'yyyyMMdd_HHmmss').db"

# 2) تصدير المخطط (DDL) والبيانات إلى exports/pg_migration (خارج Git)
python scripts/export_sqlite_to_postgres.py --db texlink.db --out exports/pg_migration
```

## 2) إنشاء قاعدة PostgreSQL مجانية (بدون بطاقة بنكية)
- **Neon** (`https://neon.tech`) أو **Supabase** (`https://supabase.com`)
- احصل على رابط الاتصال `DATABASE_URL` وضعه في متغيرات البيئة فقط (**لا تضعه في الكود أو Git**).

## 3) استيراد المخطط ثم البيانات
```powershell
psql "$env:DATABASE_URL" -f exports/pg_migration/postgres_schema.sql
psql "$env:DATABASE_URL" -f exports/pg_migration/postgres_data.sql
```

## 4) خطوات مطلوبة في الكود عند التبديل الفعلي
- استبدال اتصال `sqlite3` في `app/database.py` بطبقة `psycopg` / `SQLAlchemy` عند ضبط `DATABASE_URL`.
- تحويل استعلامات `?` و `INSERT OR IGNORE` / `ON CONFLICT` الخاصة بـ SQLite إلى صيغة PostgreSQL.
- تخزين الملفات المرفوعة في **S3 / Cloudflare R2 / Supabase Storage** بدلاً من نظام الملفات المؤقت `/tmp` على Vercel.
- تشغيل كامل حزمة الاختبارات ضد قاعدة اختبار PostgreSQL قبل تحويل الإنتاج.
