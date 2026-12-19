# TEXLINK 3.0 — Environment Variables Documentation

| المتغير | القيمة الافتراضية | الوصف |
|---|---|---|
| `TEXLINK_ENV` | `development` | بيئة التشغيل (`development` أو `production`) |
| `TEXLINK_DB_PATH` | `./texlink.db` | مسار ملف قاعدة البيانات SQLite |
| `TEXLINK_SECRET_KEY` | (مولد عشوائياً) | مفتاح التوقيع السري لتوكنات JWT (يجب تثبيته في الإنتاج) |
| `TEXLINK_TOKEN_EXPIRE_MINUTES` | `1440` | مدة صلاحية جلسة الدخول بالدقائق (افتراضياً 24 ساعة) |
| `TEXLINK_PLATFORM_FEE_RATE` | `0.025` | نسبة رسوم المنصة المرجعية (2.5%) |
| `TEXLINK_CURRENCY` | `EGP` | العملة الافتراضية |
| `TEXLINK_HOST` | `0.0.0.0` | عنوان الاستماع للخادم |
| `TEXLINK_PORT` | `8000` | منفذ التشغيل |
| `TEXLINK_ALLOWED_ORIGINS` | `*` | نطاقات CORS المسموح بها مفصولة بفاصلة |
| `TEXLINK_AUTO_SEED` | `true` | تعبئة البيانات الأولية تلقائياً إذا كانت قاعدة البيانات فارغة |
