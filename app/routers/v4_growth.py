"""TEXLINK 4.0 Community Seeding, Real User Acquisition, Referral & Growth Engine Router.

Strictly Ethical Rules:
- Zero fake users, zero fake companies, zero fake comments, zero fake reactions, zero fake metrics.
- Every editorial/platform post is transparently labeled (`is_official=1`, `editorial_type`).
- All referral leaderboards count VERIFIED registrations only, with anti-abuse protections.
- Every dashboard KPI reflects live database records only.
- 100% independent from MADAR.
"""

import json
import secrets
from datetime import datetime, timedelta, timezone
from typing import Literal, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from app.database import get_db
from app.security import assert_org_role, get_current_user, is_admin_user, optional_current_user, require_admin
from app.services.audit import log_audit, notify_user

router = APIRouter(prefix="/api/v4/growth", tags=["TEXLINK 4.0 Growth Engine"])


# ---------- Static Definitions: 12 Target Audiences ----------
AUDIENCE_SEGMENTS: list[dict] = [
    {
        "slug": "factory-owners", "code": "acq_factory_owners", "target_role": "factory", "org_type": "factory",
        "name_ar": "أصحاب مصانع الملابس", "name_en": "Clothing Factory Owners",
        "value_prop_ar": "اعرض طاقتك الإنتاجية وتخصصاتك واستقبل استفسارات براندات وتجار حقيقيين.",
        "value_prop_en": "Showcase your production capabilities and connect directly with brands and buyers.",
        "first_action_prompt": "أكمل ملف مصنعك وأضف خطوط الإنتاج والتخصصات (CMT/FOB).",
        "recommended_group_cat": "manufacturing",
        "followup_message": "مرحباً! نصيحة سريعة: المصانع التي تعرض تخصصاتها والحد الأدنى للطلب تحصل على استفسارات أكثر.",
    },
    {
        "slug": "workshop-owners", "code": "acq_workshop_owners", "target_role": "factory", "org_type": "factory",
        "name_ar": "أصحاب الورش والمشاغل", "name_en": "Garment Workshop Owners",
        "value_prop_ar": "اربط ورشتك بمصانع أكبر وبراندات ناشئة تبحث عن تشغيل مرن وكميات متوسطة.",
        "value_prop_en": "Connect your workshop with brands and manufacturers seeking flexible production.",
        "first_action_prompt": "انشر تخصص الورشة (حياكة، قص، تشطيب، أو أوفر) والمنطقة الصناعية.",
        "recommended_group_cat": "manufacturing",
        "followup_message": "شارك صورة نموذج من شغلك (بدون أسعار سرية) ليتعرف عليك أصحاب البراندات.",
    },
    {
        "slug": "fabric-suppliers", "code": "acq_fabric_suppliers", "target_role": "supplier", "org_type": "supplier",
        "name_ar": "موردو الأقمشة", "name_en": "Fabric Suppliers",
        "value_prop_ar": "اعرض خاماتك بالمواصفات الفنية (GSM، العرض، التركيب، MOQ) لتصل لمشتريين جاهزين.",
        "value_prop_en": "List fabrics with technical specs (GSM, width, composition, MOQ) for direct inquiries.",
        "first_action_prompt": "أضف أول 3 خامات في كتالوج شركتك مع تحديد الحد الأدنى للطلب.",
        "recommended_group_cat": "sourcing",
        "followup_message": "حدد المحافظات التي تغطيها بالشحن لتسهيل اكتشافك في البحث الذكي.",
    },
    {
        "slug": "yarn-suppliers", "code": "acq_yarn_suppliers", "target_role": "supplier", "org_type": "supplier",
        "name_ar": "موردو الغزول والخيوط", "name_en": "Yarn Suppliers",
        "value_prop_ar": "تواصل مع مصانع التريكو والنسيج والصباغة التي تبحث عن مصادر غزل مستقرة.",
        "value_prop_en": "Reach knitting mills, weavers, and textile factories seeking reliable yarn sources.",
        "first_action_prompt": "اذكر نمر الغزول المتوفرة (قطن، مخلوط، بوليستر) ومواعيد التسليم.",
        "recommended_group_cat": "sourcing",
        "followup_message": "شارك في نقاشات سوق الخامات للإجابة عن أسئلة الجودة ومقارنات الغزل.",
    },
    {
        "slug": "accessories-suppliers", "code": "acq_accessories_suppliers", "target_role": "supplier", "org_type": "supplier",
        "name_ar": "موردو الإكسسوارات ومستلزمات الإنتاج", "name_en": "Accessories & Trims Suppliers",
        "value_prop_ar": "سوّق السحابات، الأزرار، التيكت، الكرتون ومواد التغليف مباشرة للمصانع والبراندات.",
        "value_prop_en": "Showcase zippers, buttons, labels, and packaging directly to factories and brands.",
        "first_action_prompt": "أضف قائمة مستلزمات الإنتاج المتاحة مع الحد الأدنى للكمية.",
        "recommended_group_cat": "sourcing",
        "followup_message": "تابع مجتمع البراندات لتقديم حلول تيكت وتغليف احترافية.",
    },
    {
        "slug": "clothing-brands", "code": "acq_clothing_brands", "target_role": "brand_owner", "org_type": "brand",
        "name_ar": "أصحاب البراندات والعلامات التجارية", "name_en": "Clothing Brands",
        "value_prop_ar": "اكتشف مصانع موثقة وموردي خامات وخدمات طباعة وتطريز في مكان واحد.",
        "value_prop_en": "Discover verified factories, fabric suppliers, printing, and embroidery partners.",
        "first_action_prompt": "تابع 3 مصانع و3 موردي أقمشة، وانضم لمجتمع البراندات.",
        "recommended_group_cat": "brands",
        "followup_message": "استخدم TEXLINK Intelligence للبحث عن مصانع تناسب نوع الكولكشن القادم.",
    },
    {
        "slug": "wholesale-traders", "code": "acq_wholesale_traders", "target_role": "wholesaler", "org_type": "wholesaler",
        "name_ar": "تجار الجملة والتوزيع", "name_en": "Wholesale Traders",
        "value_prop_ar": "ابنِ علاقات مباشرة مع المصانع والموردين في كل المحافظات دون وسطاء.",
        "value_prop_en": "Build direct sourcing relationships with factories across all governorates.",
        "first_action_prompt": "أضف تخصصات التوزيع والمحافظات التي تخدمها.",
        "recommended_group_cat": "sourcing",
        "followup_message": "احفظ الشركات المهمة في قائمتك وتابع تحديثاتهم الموسمية.",
    },
    {
        "slug": "retail-businesses", "code": "acq_retail_businesses", "target_role": "retailer", "org_type": "retailer",
        "name_ar": "متاجر التجزئة والبوتيكات", "name_en": "Retail Businesses",
        "value_prop_ar": "اكتشف علامات محلية ومصادر توريد جديدة وتابع اتجاهات المواسم.",
        "value_prop_en": "Discover local apparel brands, suppliers, and seasonal market trends.",
        "first_action_prompt": "تابع البراندات والموردين المتوافقين مع فئة متجرك.",
        "recommended_group_cat": "brands",
        "followup_message": "تصفح تقارير الإعلام الصناعي لتخطيط تشكيلات الموسم القادم.",
    },
    {
        "slug": "fashion-designers", "code": "acq_fashion_designers", "target_role": "regular_user", "org_type": None,
        "name_ar": "مصممو الأزياء والباترون", "name_en": "Fashion Designers & Pattern Makers",
        "value_prop_ar": "ابنِ ملفك المهني، اعرض أعمالك، وتواصل مباشرة مع براندات ومصانع تبحث عن خبرتك.",
        "value_prop_en": "Build your portfolio profile and connect with brands and factories hiring talent.",
        "first_action_prompt": "أضف عنوانك المهني، مهاراتك (CAD/باترون/ستريت وير)، ورابط معرض أعمالك.",
        "recommended_group_cat": "brands",
        "followup_message": "انشر تجربة تصميم أو نصيحة تقنية لبناء حضورك داخل الشبكة.",
    },
    {
        "slug": "printing-embroidery", "code": "acq_printing_embroidery", "target_role": "service_provider", "org_type": "service_provider",
        "name_ar": "خدمات الطباعة والتطريز والصباغة", "name_en": "Printing, Embroidery & Dyeing Services",
        "value_prop_ar": "اعرض خدماتك (DTF، سلك سكرين، تطريز كمبيوتر، صباغة) أمام المصانع والبراندات.",
        "value_prop_en": "Showcase DTF, screen printing, embroidery, and dyeing services to brands and factories.",
        "first_action_prompt": "أضف خدماتك في دليل الخدمات وحدد مدة التنفيذ والمحافظة.",
        "recommended_group_cat": "manufacturing",
        "followup_message": "أجب على أسئلة الجودة وثبات الألوان في الموجز لبناء الثقة مع العملاء.",
    },
    {
        "slug": "textile-professionals", "code": "acq_textile_professionals", "target_role": "regular_user", "org_type": None,
        "name_ar": "مهندسو وخبراء النسيج والجودة (QC)", "name_en": "Textile & QC Professionals",
        "value_prop_ar": "شارك خبراتك الميدانية، وسّع شبكتك المهنية، وشارك في نقاشات الجودة والتصنيع.",
        "value_prop_en": "Share field expertise, grow your network, and lead quality & production discussions.",
        "first_action_prompt": "أكمل مهاراتك وانضم إلى مجموعة الجودة (QC) أو التصنيع.",
        "recommended_group_cat": "quality",
        "followup_message": "أجب على سؤال واحد في الموجز هذا الأسبوع لرفع ظهور ملفك المهني.",
    },
    {
        "slug": "students-researchers", "code": "acq_students_researchers", "target_role": "student_graduate", "org_type": None,
        "name_ar": "الطلاب والخريجون والباحثون", "name_en": "Students & Researchers",
        "value_prop_ar": "تعلّم من دورات الأكاديمية المجانية، احصل على شهادات، وتواصل مع خبراء الصناعة.",
        "value_prop_en": "Learn from free Academy courses, earn certificates, and connect with industry leaders.",
        "first_action_prompt": "سجّل في أول دورة مجانية في أكاديمية TEXLINK وأكمل ملفك التعليمي.",
        "recommended_group_cat": "manufacturing",
        "followup_message": "تابع الشركات والمصانع للتعرف على متطلبات سوق العمل الحقيقية.",
    },
]

_DEFAULT_DISCUSSION_PROMPTS: list[dict] = [
    {
        "editorial_type": "question", "category": "discussion", "target_audience": "factory-owners",
        "title": "أكبر تحدٍ يواجه مصانع الملابس حاليًا",
        "content": "إيه أكبر تحدي بيواجه مصانع الملابس حاليًا؟ شاركنا رأيك من واقع شغلك الفعلي — سواء كان في توافر الخامات، تكلفة التشغيل، العمالة الفنية، أو الوصول لعملاء جادين.",
        "tags": "مصانع_الملابس,نقاش_صناعي,TEXLINK",
    },
    {
        "editorial_type": "poll", "category": "discussion", "target_audience": "all",
        "title": "التحدي الأول في سوق الملابس المصري",
        "content": "هل المشكلة الأكبر في سوق الملابس حاليًا في الخامات، ولا تكلفة التشغيل، ولا الوصول للعملاء؟ صوّت وشاركنا سبب اختيارك في التعليقات.",
        "poll_options": ["توافر وجودة الخامات", "تكلفة التشغيل والطاقة", "الوصول لعملاء جادين", "العمالة الفنية المدربة"],
        "tags": "استطلاع,صناعة_الملابس",
    },
    {
        "editorial_type": "question", "category": "discussion", "target_audience": "clothing-brands",
        "title": "أهم مواصفة عند اختيار مورد الأقمشة",
        "content": "إيه أهم مواصفة بتدور عليها لما تختار مورد أقمشة؟ هل ثبات اللون والانكماش، ولا السعر والـ MOQ، ولا التزام مواعيد التسليم، ولا جودة الفحص قبل التوريد؟",
        "tags": "أقمشة,موردون,جودة",
    },
    {
        "editorial_type": "question", "category": "discussion", "target_audience": "all",
        "title": "الخدمة الأصعب في سوق الملابس",
        "content": "إيه أكتر خدمة مساندة محتاج تلاقيها بسهولة وموثوقية في السوق؟ (باترون، قص، صباغة، طباعة DTF/سلك سكرين، تطريز، فحص جودة QC، تغليف، أو شحن)",
        "tags": "خدمات_صناعية,دليل_TEXLINK",
    },
    {
        "editorial_type": "discussion", "category": "discussion", "target_audience": "all",
        "title": "تطوير صناعة الملابس المصرية",
        "content": "لو هتطور حاجة واحدة في صناعة الملابس المصرية هذا العام، هتبدأ بإيه؟ ولماذا؟",
        "tags": "تطوير_الصناعة,مصر,TEXLINK4",
    },
]

_DEFAULT_CALENDAR_ITEMS: list[tuple] = [
    # (day, week, pillar, platform, audience, hook, caption, creative, cta, hashtags, link, campaign)
    (1, 1, "product_education", "LinkedIn/Facebook", "all", "الصناعة واحدة... والآن متصلة في مكان واحد", "نعلن إطلاق TEXLINK 4.0 — الشبكة المهنية المستقلة لصناعة الملابس والمنسوجات بدون وسطاء أو تعقيد.", "بطاقة بصرية داكنة بشعار TEXLINK وأيقونات المصانع والموردين والبراندات", "أنشئ حسابك المجاني الآن", "#TEXLINK #صناعة_الملابس", "/#feed", "launch_w1"),
    (2, 1, "community_discussions", "TEXLINK", "factory-owners", "إيه أكبر تحدي بيواجه مصانع الملابس حاليًا؟", "سؤال مفتوح لأصحاب المصانع ومديري الإنتاج: شارك التحدي الأهم من واقع التشغيل اليومي.", "تصميم سؤال بخط Cairo واضح وخلفية Graphite", "شارك برأيك في التعليقات", "#مصانع_الملابس #نقاش_TEXLINK", "/#feed", "launch_w1"),
    (3, 1, "industry_education", "LinkedIn/TEXLINK", "clothing-brands", "الفرق العملي بين CMT و FOB في 60 ثانية", "قبل ما تتفق مع أي مصنع، اعرف إمتى تختار شراء الخامة بنفسك وإمتى تطلب منتج كامل.", "كاروسيل مقارنة 4 شرائح", "اقرأ الدليل الكامل في الإعلام الصناعي", "#CMT #FOB #براندات_ملابس", "/#media", "launch_w1"),
    (4, 1, "product_education", "Facebook/Instagram", "factory-owners", "ليه ملف المصنع المكتمل بيجذب استفسارات أكتر؟", "خطوات سريعة لإبراز تخصصك، المحافظة، والحد الأدنى للطلب MOQ داخل دليل TEXLINK.", "فيديو قصير Screencast 45 ثانية", "حدّث ملف شركتك", "#مصانع_الملابس #دليل_TEXLINK", "/#join/factory-owners", "acq_factory_owners"),
    (5, 1, "business_discovery", "TEXLINK", "fabric-suppliers", "كيف تعرض أثواب الأقمشة بمواصفات فنية مقنعة؟", "أضف العرض، الوزن GSM، معدل الفرد، والتركيب لتظهر في البحث الذكي بوضوح.", "بطاقة نموذج كتالوج قماش", "أضف خاماتك إلى السوق", "#موردي_الأقمشة #خامات", "/#market", "acq_fabric_suppliers"),
    (6, 1, "market_intelligence", "LinkedIn", "all", "التحول نحو Low MOQ وسرعة الاستجابة", "لماذا تتجه العلامات التجارية لمرونة الكميات الأولى ومعايير الفحص المرحلي؟", "إنفوجرافيك مبسط بدون أرقام غير موثقة", "انضم للنقاش في TEXLINK", "#سلاسل_الإمداد #نسيج", "/#media", "launch_w1"),
    (7, 1, "community_discussions", "TEXLINK", "all", "استطلاع: الخامات أم تكلفة التشغيل أم الوصول للعملاء؟", "صوّت لأكبر عقبة تواجه نمو أعمالك هذا الموسم.", "منشور استطلاع رأي داخل الموجز", "صوّت وشارك السبب", "#استطلاع_TEXLINK", "/#feed", "launch_w1"),
    (8, 2, "product_education", "WhatsApp/Facebook", "all", "ادعُ زميلاً حقيقياً من الصناعة عبر رابطك الخاص", "كلما كبرت شبكة المحترفين الحقيقيين، زادت قيمة الاكتشاف للجميع.", "تصميم يوضح ميزة رابط الدعوة الشخصي", "احصل على رابط الدعوة", "#مجتمع_TEXLINK #صناعة_الملابس", "/#growth", "referral_w2"),
    (9, 2, "industry_education", "TEXLINK", "fabric-suppliers", "دليل اختيار GSM الميلتون والفرينش تيري", "280 مقابل 340 مقابل 380 جرام — كيف توازن بين الدفء ومعدل الفرد والتكلفة؟", "جدول بصري للمقارنة بين الأوزان", "اقرأ المقال في المنصة", "#ميلتون #GSM #أقمشة", "/#media", "acq_fabric_suppliers"),
    (10, 2, "community_discussions", "TEXLINK", "clothing-brands", "إيه أهم مواصفة عند اختيار مورد الأقمشة؟", "ثبات اللون؟ الـ MOQ؟ التزام الموعد؟ شارك تجربتك العملية.", "بطاقة سؤال مباشر", "أضف تعليقك", "#موردي_الأقمشة", "/#feed", "acq_clothing_brands"),
    (11, 2, "business_discovery", "Facebook/LinkedIn", "printing-embroidery", "هل تقدم طباعة DTF أو تطريز كمبيوتر؟", "البراندات والمصانع تبحث يومياً عن ورش تجهيز موثوقة في محافظتها.", "كاروسيل خدمات مساندة", "سجّل خدمتك في الدليل", "#طباعة_DTF #تطريز #خدمات_صناعية", "/#join/printing-embroidery", "acq_printing_embroidery"),
    (12, 2, "product_education", "Instagram/TikTok", "fashion-designers", "ابنِ ملفك المهني كمصمم أو صانع باترون", "لا حاجة لسجل تجاري: يمكنك التسجيل كمحترف مستقل وعرض معرض أعمالك.", "لقطات UI لملف مصمم", "أنشئ ملفك المهني", "#مصممي_الأزياء #باترون", "/#join/fashion-designers", "acq_fashion_designers"),
    (13, 2, "industry_education", "TEXLINK", "students-researchers", "كيف تعد ملف مواصفات فنية Tech Pack بلا أخطاء؟", "الملف الواضح يقلل أخطاء العينات ويوفر وقت المصنع والبراند.", "نموذج قائمة فحص Tech Pack", "ابدأ الدورة المجانية في الأكاديمية", "#TechPack #أكاديمية_TEXLINK", "/#academy", "acq_students_researchers"),
    (14, 2, "community_discussions", "TEXLINK", "all", "ملخص نقاشات الأسبوع الثاني", "أبرز الآراء والملاحظات الحقيقية التي شاركها أعضاء الشبكة.", "بطاقة ملخص نصية شفافة", "تصفح النقاشات", "#ملخص_الأسبوع #TEXLINK", "/#feed", "launch_w2"),
    (15, 3, "business_discovery", "TEXLINK/LinkedIn", "workshop-owners", "ورش التشغيل المتخصصة تستحق أن تُكتشف بسهولة", "الورش الصغيرة والمتوسطة هي عمود الإنتاج. عرّف السوق بتخصص ورشتك.", "تصميم إبراز ورش الملابس", "أضف ورشتك للدليل", "#ورش_الملابس #تشغيل", "/#join/workshop-owners", "acq_workshop_owners"),
    (16, 3, "community_discussions", "TEXLINK", "all", "إيه أكتر خدمة محتاج تلاقيها بسهولة في السوق؟", "ساعدنا في تحديد أولويات التوسع في الدليل الصناعي.", "سؤال مجتمعي مع وسوم", "اكتب الخدمة التي تنقصك", "#خدمات_صناعية", "/#feed", "launch_w3"),
    (17, 3, "industry_education", "TEXLINK", "textile-professionals", "فحص QC المرحلي أثناء القص والحياكة", "لماذا لا يكفي الفحص النهائي فقط لتقليل الهالك؟", "رسم تخطيطي لنقاط الفحص", "انضم لمجموعة الجودة QC", "#جودة_الملابس #QC", "/#groups", "acq_textile_professionals"),
    (18, 3, "business_discovery", "LinkedIn", "yarn-suppliers", "مساحة لموردي الغزول والخيوط ومستلزمات الإنتاج", "اربط منتجاتك بالمصانع مباشرة عبر استفسارات أعمال واضحة.", "تصميم موجه لموردي الغزول", "سجّل شركتك الآن", "#غزول #خيوط #نسيج", "/#join/yarn-suppliers", "acq_yarn_suppliers"),
    (19, 3, "product_education", "Facebook", "all", "كيف تستخدم TEXLINK Intelligence للبحث بالعربية؟", "مساعد بحث مرتبط بقاعدة البيانات الفعلية فقط بدون اختلاق أي شركات.", "فيديو قصير لاستعلام بحث حقيقي", "جرّب البحث الذكي", "#TEXLINK_AI #بحث_ذكي", "/#ai", "launch_w3"),
    (20, 3, "market_intelligence", "TEXLINK", "wholesale-traders", "التوزيع المباشر بين المحافظات الصناعية", "كيف تقلل تكلفة البحث عن موردين جدد في المحلة والعاشر وشبرا.", "خريطة صناعية مبسطة", "تصفح الدليل بالمحافظة", "#تجارة_الجملة #المحلة #العاشر", "/#directory", "acq_wholesale_traders"),
    (21, 3, "community_discussions", "TEXLINK", "all", "تحدي الأسبوع: عرّف عملك في 3 أسطر", "من أنت؟ ما تخصصك؟ وما الشراكة أو المعرفة التي تبحث عنها؟", "بطاقة تحدي أسبوعي", "شارك بتعريفك في الموجز", "#تحدي_TEXLINK", "/#feed", "launch_w3"),
    (22, 4, "industry_education", "TEXLINK", "clothing-brands", "قائمة التحقق قبل اعتماد العينة الذهبية", "المقاسات، الانكماش، ثبات اللون، والغرز قبل بدء القص.", "إنفوجرافيك قائمة فحص", "احفظ المنشور لوقت الإنتاج", "#العينة_الذهبية #براندات", "/#academy", "acq_clothing_brands"),
    (23, 4, "business_discovery", "Facebook", "accessories-suppliers", "السحابات، الأزرار، التيكت، والتغليف في مكان واحد", "لا تترك تفاصيل الإكسسوار للصدفة — اكتشف موردين متخصصين.", "تصميم مستلزمات الإنتاج", "استكشف السوق", "#إكسسوارات_ملابس #مستلزمات", "/#join/accessories-suppliers", "acq_accessories_suppliers"),
    (24, 4, "community_discussions", "TEXLINK", "all", "لو هتطور حاجة واحدة في صناعة الملابس المصرية هتبدأ بإيه؟", "نجمع مقترحات الصناع لبناء محتوى وفعاليات الشهر القادم.", "سؤال مفتوح بصيغة نقاش", "شارك اقتراحك", "#مستقبل_الصناعة", "/#feed", "launch_w4"),
    (25, 4, "product_education", "TEXLINK", "retail-businesses", "كيف تكتشف براندات مصرية جديدة لمتجرك؟", "استخدم فلاتر الدليل وتواصل مباشرة عبر استفسار الأعمال.", "دليل بصري للفلترة", "اكتشف البراندات", "#تجزئة #براندات_مصرية", "/#join/retail-businesses", "acq_retail_businesses"),
    (26, 4, "market_intelligence", "LinkedIn", "all", "أكثر الموضوعات بحثاً داخل TEXLINK هذا الشهر", "نشارك أنماط البحث الحقيقية فقط (بدون أرقام مبالغ فيها) لدعم خطط الموردين.", "بطاقة رؤى شهرية", "راجع تحليلات السوق", "#تحليلات_السوق #TEXLINK", "/#media", "launch_w4"),
    (27, 4, "industry_education", "TEXLINK", "students-researchers", "كيف تحوّل شهادتك من الأكاديمية لقيمة حقيقية في ملفك؟", "أضف مهاراتك وشارك ملاحظاتك التطبيقية بعد إتمام الدورات.", "تصميم شهادة إتمام", "استعرض دورات الأكاديمية", "#أكاديمية_TEXLINK #شهادات", "/#academy", "acq_students_researchers"),
    (28, 4, "business_discovery", "TEXLINK", "all", "دعوة لمؤسسي الشركات الموثّقة", "أبرز إنجازاتك المهنية وتخصصك عبر مركز التوثيق.", "بطاقة شارة التوثيق", "قدّم طلب التوثيق", "#توثيق_الشركات #TEXLINK", "/#verification", "launch_w4"),
    (29, 4, "community_discussions", "TEXLINK", "all", "ما الفعالية أو الندوة التي ترغب بحضورها الشهر القادم؟", "ساعد فريق TEXLINK في اختيار مواضيع الفعاليات القادمة.", "استطلاع أو سؤال مجتمعي", "تصفح الفعاليات", "#فعاليات_TEXLINK #معارض", "/#events", "launch_w4"),
    (30, 4, "product_education", "All Channels", "all", "حصاد أول 30 يوماً — ونحو المرحلة القادمة", "تحديث مؤسس شفاف حول ما تعلمناه من الأعضاء الحقيقيين وخططنا للشهر القادم.", "رسالة مؤسس بسيطة وصادقة", "انضم وأخبرنا برأيك", "#TEXLINK4 #مجتمع_الصناعة", "/#feed", "launch_w4"),
]


# ---------- Schemas ----------
class InvitationCreate(BaseModel):
    invite_type: Literal["personal", "company", "team", "campaign"] = "personal"
    org_id: Optional[int] = None
    campaign_code: str = Field(default="", max_length=60)
    label: str = Field(default="", max_length=120)
    max_uses: int = Field(default=100, ge=1, le=5000)
    expires_days: Optional[int] = Field(default=None, ge=1, le=365)


class AttributionModerate(BaseModel):
    status: Literal["verified", "rejected_abuse", "pending_verification"]
    abuse_reason: str = Field(default="", max_length=200)


class ScheduledPostCreate(BaseModel):
    editorial_type: Literal[
        "discussion", "education", "company_intro", "question", "market_observation",
        "interview", "product_discovery", "poll", "announcement", "challenge", "founder_update",
    ] = "discussion"
    category: str = Field(default="discussion", max_length=40)
    target_audience: str = Field(default="all", max_length=80)
    title: str = Field(default="", max_length=200)
    content: str = Field(..., min_length=5, max_length=5000)
    poll_options: list[str] = Field(default_factory=list, max_length=6)
    tags: str = Field(default="", max_length=300)
    media_url: str = Field(default="", max_length=500)
    campaign_code: str = Field(default="", max_length=60)
    group_id: Optional[int] = None
    is_official: bool = True
    is_pinned: bool = False
    status: Literal["draft", "scheduled", "cancelled"] = "scheduled"
    scheduled_for: Optional[str] = None


class ScheduledPostUpdate(BaseModel):
    title: Optional[str] = Field(default=None, max_length=200)
    content: Optional[str] = Field(default=None, min_length=5, max_length=5000)
    status: Optional[Literal["draft", "scheduled", "cancelled"]] = None
    scheduled_for: Optional[str] = None
    is_pinned: Optional[bool] = None
    campaign_code: Optional[str] = None


class CalendarItemCreate(BaseModel):
    day_number: int = Field(..., ge=1, le=365)
    week_number: int = Field(..., ge=1, le=52)
    pillar: Literal[
        "industry_education", "market_intelligence", "community_discussions",
        "business_discovery", "product_education",
    ]
    platform: str = Field(default="TEXLINK", max_length=80)
    target_audience: str = Field(default="all", max_length=80)
    hook: str = Field(..., min_length=3, max_length=240)
    caption: str = Field(..., min_length=5, max_length=3000)
    creative_direction: str = Field(default="", max_length=400)
    cta: str = Field(default="", max_length=160)
    hashtags: str = Field(default="", max_length=300)
    destination_link: str = Field(default="/", max_length=300)
    campaign_code: str = Field(default="", max_length=60)
    status: Literal["planned", "ready", "published", "skipped"] = "planned"
    scheduled_date: str = Field(default="", max_length=30)


class CalendarStatusUpdate(BaseModel):
    status: Literal["planned", "ready", "published", "skipped"]


class OutreachCreate(BaseModel):
    contact_name: str = Field(..., min_length=2, max_length=140)
    role_title: str = Field(default="", max_length=120)
    org_name: str = Field(default="", max_length=140)
    segment: str = Field(default="factory", max_length=60)
    channel: str = Field(default="linkedin", max_length=60)
    contact_ref: str = Field(default="", max_length=200)
    notes: str = Field(default="", max_length=1000)
    next_followup_date: str = Field(default="", max_length=30)


class OutreachUpdate(BaseModel):
    status: Literal["identified", "contacted", "interested", "joined", "declined", "active_contributor"]
    notes: Optional[str] = Field(default=None, max_length=1000)
    next_followup_date: Optional[str] = Field(default=None, max_length=30)


class ExperimentCreate(BaseModel):
    title: str = Field(..., min_length=3, max_length=160)
    hypothesis: str = Field(..., min_length=5, max_length=1000)
    target_segment: str = Field(default="all", max_length=80)
    channel: str = Field(default="organic", max_length=80)
    expected_outcome: str = Field(default="", max_length=400)
    budget_egp: float = Field(default=0, ge=0)
    duration_days: int = Field(default=14, ge=1, le=365)
    primary_kpi: str = Field(default="verified_registrations", max_length=80)
    baseline_value: str = Field(default="", max_length=100)
    campaign_code: str = Field(default="", max_length=60)


class ExperimentUpdate(BaseModel):
    status: Optional[Literal["planned", "running", "completed", "stopped"]] = None
    decision: Optional[Literal["pending", "scale", "iterate", "kill"]] = None
    actual_result: Optional[str] = Field(default=None, max_length=500)


class InsightCreate(BaseModel):
    post_id: int
    summary_text: str = Field(..., min_length=10, max_length=2000)
    is_highlighted: bool = True


# ---------- Helpers ----------
def _make_invite_code(prefix: str = "TX") -> str:
    return f"{prefix}-{secrets.token_urlsafe(5).replace('-', '').replace('_', '').upper()[:6]}"


def _safe_url(url: str) -> str:
    u = (url or "").strip()
    return u if (u.startswith("/") or u.startswith("https://") or u.startswith("http://")) else ""


def _publish_scheduled_row(db, row, actor_id: int) -> int:
    post_type_map = {
        "poll": "poll",
        "question": "question",
        "company_intro": "showcase",
        "product_discovery": "showcase",
        "education": "insight",
        "market_observation": "insight",
        "interview": "article",
    }
    post_type = post_type_map.get(row["editorial_type"], "update")
    cur = db.execute(
        """
        INSERT INTO community_posts (
            author_user_id, author_org_id, category, post_type, title, content,
            tags, media_url, group_id, visibility, is_pinned, status,
            is_official, campaign_code, editorial_type
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'published', ?, ?, ?)
        """,
        (
            row["author_user_id"],
            row["author_org_id"],
            row["category"] or "discussion",
            post_type,
            (row["title"] or row["content"][:72]).strip(),
            row["content"],
            row["tags"] or "",
            _safe_url(row["media_url"] or ""),
            row["group_id"],
            "group" if row["group_id"] else "public",
            int(row["is_pinned"] or 0),
            int(row["is_official"] if row["is_official"] is not None else 1),
            row["campaign_code"] or "",
            row["editorial_type"],
        ),
    )
    post_id = cur.lastrowid
    if row["group_id"]:
        db.execute("UPDATE social_groups SET posts_count = posts_count + 1 WHERE id = ?", (row["group_id"],))

    try:
        opts = json.loads(row["poll_options_json"] or "[]")
    except Exception:
        opts = []
    if row["editorial_type"] == "poll" and len(opts) >= 2:
        pcur = db.execute(
            "INSERT INTO post_polls (post_id, question, total_votes) VALUES (?, ?, 0)",
            (post_id, (row["title"] or row["content"][:160]).strip()),
        )
        poll_id = pcur.lastrowid
        for opt in opts[:6]:
            if str(opt).strip():
                db.execute("INSERT INTO poll_options (poll_id, option_text, votes_count) VALUES (?, ?, 0)", (poll_id, str(opt).strip()[:120]))

    db.execute(
        """
        UPDATE growth_scheduled_posts
        SET status = 'published', published_post_id = ?, published_at = datetime('now')
        WHERE id = ?
        """,
        (post_id, row["id"]),
    )
    db.execute(
        "INSERT INTO analytics_events (user_id, event_name, entity_type, entity_id, meta_json) VALUES (?, 'editorial_post_published', 'community_post', ?, ?)",
        (actor_id, post_id, json.dumps({"editorial_type": row["editorial_type"], "campaign": row["campaign_code"] or ""})),
    )
    log_audit(db, actor_id, row["author_org_id"], "GROWTH_POST_PUBLISHED", "community_post", post_id, row["campaign_code"] or "")
    return post_id


# ---------- 1. Public Audience Landing Pages (12 Target Segments) ----------
@router.get("/audiences")
def list_audiences():
    return {"items": AUDIENCE_SEGMENTS, "count": len(AUDIENCE_SEGMENTS)}


@router.get("/audiences/{slug}")
def get_audience_landing(slug: str, user: dict | None = Depends(optional_current_user)):
    seg = next((a for a in AUDIENCE_SEGMENTS if a["slug"] == slug), None)
    if not seg:
        raise HTTPException(status_code=404, detail="شريحة الجمهور غير موجودة")
    with get_db() as db:
        groups = [
            dict(r) for r in db.execute(
                "SELECT id, name, category, description, members_count FROM social_groups WHERE is_active = 1 AND privacy = 'public' AND (category = ? OR ? = '') ORDER BY members_count DESC LIMIT 4",
                (seg["recommended_group_cat"], seg["recommended_group_cat"]),
            ).fetchall()
        ]
        org_type = seg["org_type"]
        companies = []
        if org_type:
            companies = [
                dict(r) for r in db.execute(
                    "SELECT id, name, org_type, governorate, verification_status, specialties FROM organizations WHERE is_active = 1 AND org_type = ? ORDER BY (verification_status = 'verified') DESC, id DESC LIMIT 4",
                    (org_type,),
                ).fetchall()
            ]
        professionals = [
            dict(r) for r in db.execute(
                """
                SELECT u.id, u.full_name, u.account_type, u.is_verified, u.governorate, mp.headline
                FROM users u LEFT JOIN member_profiles mp ON mp.user_id = u.id
                WHERE u.is_active = 1 AND COALESCE(mp.visibility, 'public') = 'public'
                  AND COALESCE(u.identity_type, 'real_user') != 'test_account'
                  AND u.account_type = ?
                ORDER BY u.is_verified DESC, u.id DESC LIMIT 4
                """,
                (seg["target_role"],),
            ).fetchall()
        ]
    return {
        "audience": seg,
        "recommended_groups": groups,
        "recommended_companies": companies,
        "recommended_professionals": professionals,
    }


# ---------- 2. Real Invitation & Referral Engine ----------
@router.get("/invitations/validate/{code}")
def validate_invitation(code: str):
    c = code.strip().upper()
    with get_db() as db:
        row = db.execute(
            """
            SELECT gi.code, gi.invite_type, gi.campaign_code, gi.label, gi.max_uses, gi.uses_count, gi.is_active, gi.expires_at,
                   u.full_name AS inviter_name, o.name AS org_name
            FROM growth_invitations gi
            JOIN users u ON u.id = gi.inviter_user_id
            LEFT JOIN organizations o ON o.id = gi.org_id
            WHERE upper(gi.code) = ?
            """,
            (c,),
        ).fetchone()
    if not row or not row["is_active"]:
        raise HTTPException(status_code=404, detail="رمز الدعوة غير صالح أو موقوف")
    if int(row["uses_count"]) >= int(row["max_uses"]):
        raise HTTPException(status_code=409, detail="تم استنفاذ الحد الأقصى لاستخدام رمز الدعوة")
    return {
        "valid": True,
        "code": row["code"],
        "invite_type": row["invite_type"],
        "campaign_code": row["campaign_code"],
        "inviter_name": row["inviter_name"],
        "org_name": row["org_name"],
        "label": row["label"],
    }


@router.get("/invitations/mine")
def my_invitations(user: dict = Depends(get_current_user)):
    uid = user["id"]
    with get_db() as db:
        invs = [
            dict(r) for r in db.execute(
                "SELECT * FROM growth_invitations WHERE inviter_user_id = ? ORDER BY id DESC LIMIT 30",
                (uid,),
            ).fetchall()
        ]
        if not invs:
            code = _make_invite_code("TX")
            db.execute(
                "INSERT INTO growth_invitations (code, inviter_user_id, invite_type, label, max_uses) VALUES (?, ?, 'personal', 'دعوتي الشخصية', 100)",
                (code, uid),
            )
            invs = [dict(r) for r in db.execute("SELECT * FROM growth_invitations WHERE inviter_user_id = ? ORDER BY id DESC", (uid,)).fetchall()]
        stats = db.execute(
            """
            SELECT
                COUNT(*) AS total,
                SUM(CASE WHEN status = 'verified' THEN 1 ELSE 0 END) AS verified,
                SUM(CASE WHEN status = 'pending_verification' THEN 1 ELSE 0 END) AS pending,
                SUM(CASE WHEN status = 'rejected_abuse' THEN 1 ELSE 0 END) AS rejected_abuse
            FROM growth_referral_attributions WHERE inviter_user_id = ?
            """,
            (uid,),
        ).fetchone()
        recent = [
            dict(r) for r in db.execute(
                """
                SELECT gra.referral_code, gra.status, gra.created_at, gra.verified_at, u.full_name AS invited_name, u.account_type
                FROM growth_referral_attributions gra
                JOIN users u ON u.id = gra.invited_user_id
                WHERE gra.inviter_user_id = ?
                ORDER BY gra.id DESC LIMIT 20
                """,
                (uid,),
            ).fetchall()
        ]
    return {
        "invitations": [i | {"invite_path": f"/?ref={i['code']}#signup"} for i in invs],
        "stats": {
            "total": int(stats["total"] or 0),
            "verified": int(stats["verified"] or 0),
            "pending": int(stats["pending"] or 0),
            "rejected_abuse": int(stats["rejected_abuse"] or 0),
        },
        "recent_attributions": recent,
    }


@router.post("/invitations", status_code=status.HTTP_201_CREATED)
def create_invitation(payload: InvitationCreate, user: dict = Depends(get_current_user)):
    org_id = None
    if payload.invite_type in ("company", "team"):
        org_id = payload.org_id or user.get("active_org_id")
        if not org_id:
            raise HTTPException(status_code=400, detail="يرجى تحديد الشركة لإنشاء دعوة فريق أو شركة")
        assert_org_role(user, org_id, ("owner", "manager"))
    if payload.invite_type == "campaign" and not is_admin_user(user):
        raise HTTPException(status_code=403, detail="روابط الحملات الرسمية مقصورة على الإدارة")

    prefix = {"personal": "TX", "company": "ORG", "team": "TM", "campaign": "CMP"}[payload.invite_type]
    code = _make_invite_code(prefix)
    expires_at = None
    if payload.expires_days:
        expires_at = (datetime.now(timezone.utc) + timedelta(days=payload.expires_days)).strftime("%Y-%m-%d %H:%M:%S")
    with get_db() as db:
        cur = db.execute(
            """
            INSERT INTO growth_invitations (code, inviter_user_id, org_id, invite_type, campaign_code, label, max_uses, expires_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (code, user["id"], org_id, payload.invite_type, payload.campaign_code.strip(), payload.label.strip(), payload.max_uses, expires_at),
        )
        log_audit(db, user["id"], org_id, "GROWTH_INVITE_CREATED", "growth_invitation", cur.lastrowid, code)
    return {"id": cur.lastrowid, "code": code, "invite_path": f"/?ref={code}#signup"}


@router.get("/leaderboard")
def referral_leaderboard(limit: int = Query(default=15, ge=1, le=50)):
    """Strictly counts VERIFIED real registrations only (anti-gaming)."""
    with get_db() as db:
        rows = db.execute(
            """
            SELECT u.id, u.full_name, u.account_type, u.is_verified, u.governorate,
                   COUNT(gra.id) AS verified_referrals
            FROM growth_referral_attributions gra
            JOIN users u ON u.id = gra.inviter_user_id
            WHERE gra.status = 'verified' AND u.is_active = 1
              AND COALESCE(u.identity_type, 'real_user') != 'test_account'
            GROUP BY u.id
            ORDER BY verified_referrals DESC, u.id ASC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
    return {"items": [dict(r) for r in rows], "metric": "verified_registrations_only"}


@router.put("/admin/attributions/{attr_id}")
def admin_moderate_attribution(attr_id: int, payload: AttributionModerate, admin: dict = Depends(require_admin)):
    with get_db() as db:
        row = db.execute("SELECT * FROM growth_referral_attributions WHERE id = ?", (attr_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="السجل غير موجود")
        db.execute(
            """
            UPDATE growth_referral_attributions
            SET status = ?, abuse_reason = ?, verified_at = CASE WHEN ? = 'verified' THEN datetime('now') ELSE verified_at END
            WHERE id = ?
            """,
            (payload.status, payload.abuse_reason.strip(), payload.status, attr_id),
        )
        log_audit(db, admin["id"], admin.get("active_org_id"), "REFERRAL_ATTR_MODERATED", "growth_referral_attribution", attr_id, payload.status)
    return {"id": attr_id, "status": payload.status}


# ---------- 3. Community Activation Checklist & Personalized Recommendations ----------
@router.get("/activation")
def get_activation_status(user: dict = Depends(get_current_user)):
    uid = user["id"]
    with get_db() as db:
        prof = db.execute("SELECT headline, skills, bio FROM member_profiles WHERE user_id = ?", (uid,)).fetchone()
        profile_done = bool(prof and (prof["headline"] or "").strip() and ((prof["bio"] or "").strip() or (prof["skills"] or "").strip()))
        followed_users = int(db.execute("SELECT COUNT(*) AS c FROM follows WHERE follower_user_id = ? AND target_type = 'user'", (uid,)).fetchone()["c"])
        followed_orgs = int(db.execute("SELECT COUNT(*) AS c FROM follows WHERE follower_user_id = ? AND target_type = 'org'", (uid,)).fetchone()["c"])
        joined_groups = int(db.execute("SELECT COUNT(*) AS c FROM social_group_members WHERE user_id = ? AND status = 'active'", (uid,)).fetchone()["c"])
        published_posts = int(db.execute("SELECT COUNT(*) AS c FROM community_posts WHERE author_user_id = ? AND status = 'published'", (uid,)).fetchone()["c"])
        has_org = bool(user.get("active_org_id"))
        has_intro = has_org or bool(db.execute("SELECT 1 FROM community_posts WHERE author_user_id = ? AND status = 'published' AND post_type IN ('showcase', 'article', 'insight')", (uid,)).fetchone())

        steps = [
            {"key": "complete_profile", "label": "أكمل ملفك المهني (العنوان والنبذة أو المهارات)", "current": 1 if profile_done else 0, "target": 1, "completed": profile_done, "link": "profile"},
            {"key": "follow_users", "label": "تابع 5 محترفين أو خبراء في الصناعة", "current": followed_users, "target": 5, "completed": followed_users >= 5, "link": "directory"},
            {"key": "follow_companies", "label": "تابع 3 شركات أو مصانع أو موردين", "current": followed_orgs, "target": 3, "completed": followed_orgs >= 3, "link": "directory"},
            {"key": "join_groups", "label": "انضم إلى مجتمعين تخصصيين", "current": joined_groups, "target": 2, "completed": joined_groups >= 2, "link": "groups"},
            {"key": "first_post", "label": "انشر أول منشور أو سؤال مهني", "current": published_posts, "target": 1, "completed": published_posts >= 1, "link": "feed"},
            {"key": "introduce_business", "label": "عرّف عملك أو أضف منشأتك أو دراسة حالة", "current": 1 if has_intro else 0, "target": 1, "completed": has_intro, "link": "company_dash" if has_org else "feed"},
        ]
        completed_count = sum(1 for s in steps if s["completed"])
        pct = round((completed_count / len(steps)) * 100)

        rec_users = [
            dict(r) for r in db.execute(
                """
                SELECT u.id, u.full_name, u.account_type, u.is_verified, u.governorate, mp.headline
                FROM users u LEFT JOIN member_profiles mp ON mp.user_id = u.id
                WHERE u.is_active = 1 AND u.id != ? AND COALESCE(mp.visibility,'public') = 'public'
                  AND COALESCE(u.identity_type,'real_user') != 'test_account'
                  AND u.id NOT IN (SELECT target_id FROM follows WHERE follower_user_id = ? AND target_type = 'user')
                ORDER BY u.is_verified DESC, (u.governorate = ?) DESC, u.id DESC LIMIT 6
                """,
                (uid, uid, user.get("governorate") or ""),
            ).fetchall()
        ]
        rec_companies = [
            dict(r) for r in db.execute(
                """
                SELECT id, name, org_type, governorate, verification_status, specialties
                FROM organizations
                WHERE is_active = 1 AND id NOT IN (SELECT target_id FROM follows WHERE follower_user_id = ? AND target_type = 'org')
                ORDER BY (verification_status = 'verified') DESC, id DESC LIMIT 6
                """,
                (uid,),
            ).fetchall()
        ]
        rec_groups = [
            dict(r) for r in db.execute(
                """
                SELECT id, name, category, description, members_count
                FROM social_groups
                WHERE is_active = 1 AND privacy = 'public'
                  AND id NOT IN (SELECT group_id FROM social_group_members WHERE user_id = ?)
                ORDER BY members_count DESC LIMIT 4
                """,
                (uid,),
            ).fetchall()
        ]
        rec_discussions = [
            dict(r) for r in db.execute(
                """
                SELECT id, title, content, comments_count, reactions_count, is_official
                FROM community_posts
                WHERE status = 'published' AND COALESCE(visibility,'public') = 'public' AND post_type IN ('question', 'poll', 'update')
                ORDER BY is_pinned DESC, comments_count DESC, id DESC LIMIT 4
                """
            ).fetchall()
        ]
    return {
        "steps": steps,
        "completed_count": completed_count,
        "total_steps": len(steps),
        "completion_pct": pct,
        "is_activated": completed_count >= 4,
        "recommendations": {
            "professionals": rec_users,
            "companies": rec_companies,
            "groups": rec_groups,
            "discussions": rec_discussions,
        },
    }


# ---------- 4. Community Seeding & Scheduled Editorial Posts (Admin Only) ----------
@router.get("/admin/scheduled-posts")
def list_scheduled_posts(status_filter: str | None = Query(default=None), _admin: dict = Depends(require_admin)):
    sql = """
        SELECT gsp.*, u.full_name AS author_name, cp.reactions_count, cp.comments_count, cp.shares_count, cp.views_count
        FROM growth_scheduled_posts gsp
        JOIN users u ON u.id = gsp.author_user_id
        LEFT JOIN community_posts cp ON cp.id = gsp.published_post_id
        WHERE 1=1
    """
    params: list = []
    if status_filter:
        sql += " AND gsp.status = ?"
        params.append(status_filter)
    sql += " ORDER BY (gsp.status = 'scheduled') DESC, gsp.id DESC LIMIT 100"
    with get_db() as db:
        rows = db.execute(sql, params).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        try:
            d["poll_options"] = json.loads(d.pop("poll_options_json") or "[]")
        except Exception:
            d["poll_options"] = []
        out.append(d)
    return out


@router.post("/admin/scheduled-posts", status_code=status.HTTP_201_CREATED)
def create_scheduled_post(payload: ScheduledPostCreate, admin: dict = Depends(require_admin)):
    with get_db() as db:
        cur = db.execute(
            """
            INSERT INTO growth_scheduled_posts (
                author_user_id, author_org_id, editorial_type, category, target_audience,
                title, content, poll_options_json, tags, media_url, campaign_code,
                group_id, is_official, is_pinned, status, scheduled_for, created_by
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                admin["id"],
                admin.get("active_org_id"),
                payload.editorial_type,
                payload.category.strip(),
                payload.target_audience.strip(),
                payload.title.strip(),
                payload.content.strip(),
                json.dumps([o.strip() for o in payload.poll_options if o.strip()], ensure_ascii=False),
                payload.tags.strip(),
                _safe_url(payload.media_url),
                payload.campaign_code.strip(),
                payload.group_id,
                1 if payload.is_official else 0,
                1 if payload.is_pinned else 0,
                payload.status,
                payload.scheduled_for or datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
                admin["id"],
            ),
        )
        log_audit(db, admin["id"], admin.get("active_org_id"), "GROWTH_POST_SCHEDULED", "growth_scheduled_post", cur.lastrowid, payload.editorial_type)
    return {"id": cur.lastrowid, "status": payload.status, "message": "تم حفظ المنشور في جدول النشر الرسمي"}


@router.post("/admin/scheduled-posts/seed-prompts")
def load_default_discussion_prompts(admin: dict = Depends(require_admin)):
    added = 0
    with get_db() as db:
        for p in _DEFAULT_DISCUSSION_PROMPTS:
            exists = db.execute("SELECT 1 FROM growth_scheduled_posts WHERE title = ?", (p["title"],)).fetchone()
            if exists:
                continue
            db.execute(
                """
                INSERT INTO growth_scheduled_posts (
                    author_user_id, editorial_type, category, target_audience, title, content,
                    poll_options_json, tags, campaign_code, is_official, status, created_by
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'community_prompts', 1, 'draft', ?)
                """,
                (
                    admin["id"],
                    p["editorial_type"],
                    p["category"],
                    p["target_audience"],
                    p["title"],
                    p["content"],
                    json.dumps(p.get("poll_options", []), ensure_ascii=False),
                    p.get("tags", ""),
                    admin["id"],
                ),
            )
            added += 1
    return {"added": added, "message": f"تم تجهيز {added} مسودة نقاش صناعي رسمية (بدون تعليقات أو تفاعلات وهمية)"}


@router.put("/admin/scheduled-posts/{item_id}")
def update_scheduled_post(item_id: int, payload: ScheduledPostUpdate, admin: dict = Depends(require_admin)):
    with get_db() as db:
        row = db.execute("SELECT * FROM growth_scheduled_posts WHERE id = ?", (item_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="المنشور غير موجود")
        if row["status"] == "published":
            raise HTTPException(status_code=409, detail="تم نشر هذا المنشور بالفعل")
        db.execute(
            """
            UPDATE growth_scheduled_posts
            SET title = COALESCE(?, title), content = COALESCE(?, content),
                status = COALESCE(?, status), scheduled_for = COALESCE(?, scheduled_for),
                is_pinned = COALESCE(?, is_pinned), campaign_code = COALESCE(?, campaign_code)
            WHERE id = ?
            """,
            (
                payload.title,
                payload.content,
                payload.status,
                payload.scheduled_for,
                int(payload.is_pinned) if payload.is_pinned is not None else None,
                payload.campaign_code,
                item_id,
            ),
        )
    return {"id": item_id, "message": "تم التحديث"}


@router.post("/admin/scheduled-posts/{item_id}/publish")
def publish_scheduled_post(item_id: int, admin: dict = Depends(require_admin)):
    with get_db() as db:
        row = db.execute("SELECT * FROM growth_scheduled_posts WHERE id = ?", (item_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="المنشور غير موجود")
        if row["status"] == "published":
            return {"published_post_id": row["published_post_id"], "status": "published", "message": "منشور بالفعل"}
        post_id = _publish_scheduled_row(db, row, admin["id"])
    return {"published_post_id": post_id, "status": "published", "message": "تم نشر المنشور رسمياً في الموجز"}


@router.post("/admin/scheduled-posts/publish-due")
def publish_due_scheduled_posts(admin: dict = Depends(require_admin)):
    published_ids = []
    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    with get_db() as db:
        due = db.execute(
            "SELECT * FROM growth_scheduled_posts WHERE status = 'scheduled' AND scheduled_for <= ? ORDER BY scheduled_for ASC LIMIT 20",
            (now_str,),
        ).fetchall()
        for row in due:
            published_ids.append(_publish_scheduled_row(db, row, admin["id"]))
    return {"published_count": len(published_ids), "published_post_ids": published_ids}


# ---------- 5. Content Marketing Calendar (30-Day / 5 Pillars) ----------
@router.get("/admin/calendar")
def list_calendar(week: int | None = Query(default=None), pillar: str | None = Query(default=None), _admin: dict = Depends(require_admin)):
    sql = "SELECT * FROM growth_content_calendar WHERE 1=1"
    params: list = []
    if week:
        sql += " AND week_number = ?"
        params.append(week)
    if pillar:
        sql += " AND pillar = ?"
        params.append(pillar)
    sql += " ORDER BY day_number ASC, id ASC LIMIT 120"
    with get_db() as db:
        return [dict(r) for r in db.execute(sql, params).fetchall()]


@router.post("/admin/calendar/load-30-day")
def load_30_day_calendar(admin: dict = Depends(require_admin)):
    with get_db() as db:
        existing = int(db.execute("SELECT COUNT(*) AS c FROM growth_content_calendar").fetchone()["c"])
        if existing > 0:
            return {"added": 0, "existing": existing, "message": "خطة الـ 30 يوماً محمّلة بالفعل"}
        base_date = datetime.now(timezone.utc).date()
        for item in _DEFAULT_CALENDAR_ITEMS:
            day_no, week_no, pillar, plat, aud, hook, cap, cr, cta, tags, dest, camp = item
            sdate = (base_date + timedelta(days=day_no - 1)).isoformat()
            db.execute(
                """
                INSERT INTO growth_content_calendar (
                    day_number, week_number, pillar, platform, target_audience, hook,
                    caption, creative_direction, cta, hashtags, destination_link, campaign_code, scheduled_date
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (day_no, week_no, pillar, plat, aud, hook, cap, cr, cta, tags, dest, camp, sdate),
            )
    return {"added": len(_DEFAULT_CALENDAR_ITEMS), "message": "تم تحميل تقويم محتوى 30 يوماً (5 ركائز) بنجاح"}


@router.post("/admin/calendar", status_code=status.HTTP_201_CREATED)
def create_calendar_item(payload: CalendarItemCreate, _admin: dict = Depends(require_admin)):
    with get_db() as db:
        cur = db.execute(
            """
            INSERT INTO growth_content_calendar (
                day_number, week_number, pillar, platform, target_audience, hook,
                caption, creative_direction, cta, hashtags, destination_link, campaign_code, status, scheduled_date
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                payload.day_number, payload.week_number, payload.pillar, payload.platform.strip(),
                payload.target_audience.strip(), payload.hook.strip(), payload.caption.strip(),
                payload.creative_direction.strip(), payload.cta.strip(), payload.hashtags.strip(),
                payload.destination_link.strip(), payload.campaign_code.strip(), payload.status, payload.scheduled_date.strip(),
            ),
        )
    return {"id": cur.lastrowid, "message": "تم إضافة العنصر للتقويم"}


@router.put("/admin/calendar/{item_id}")
def update_calendar_status(item_id: int, payload: CalendarStatusUpdate, _admin: dict = Depends(require_admin)):
    with get_db() as db:
        row = db.execute("SELECT id FROM growth_content_calendar WHERE id = ?", (item_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="العنصر غير موجود")
        db.execute("UPDATE growth_content_calendar SET status = ? WHERE id = ?", (payload.status, item_id))
    return {"id": item_id, "status": payload.status}


# ---------- 6. Unanswered Questions & Discussion Insights ----------
@router.get("/admin/unanswered-questions")
def unanswered_questions(_admin: dict = Depends(require_admin)):
    with get_db() as db:
        rows = db.execute(
            """
            SELECT p.id, p.title, p.content, p.post_type, p.created_at, p.comments_count, u.full_name AS author_name
            FROM community_posts p JOIN users u ON u.id = p.author_user_id
            WHERE p.status = 'published' AND p.post_type IN ('question', 'rfq') AND p.comments_count = 0
            ORDER BY p.id DESC LIMIT 40
            """
        ).fetchall()
    return [dict(r) for r in rows]


@router.post("/admin/discussion-insights", status_code=status.HTTP_201_CREATED)
def add_discussion_insight(payload: InsightCreate, admin: dict = Depends(require_admin)):
    with get_db() as db:
        post = db.execute("SELECT id FROM community_posts WHERE id = ?", (payload.post_id,)).fetchone()
        if not post:
            raise HTTPException(status_code=404, detail="المنشور غير موجود")
        cur = db.execute(
            "INSERT INTO growth_discussion_insights (post_id, summary_text, is_highlighted, created_by) VALUES (?, ?, ?, ?)",
            (payload.post_id, payload.summary_text.strip(), 1 if payload.is_highlighted else 0, admin["id"]),
        )
    return {"id": cur.lastrowid, "message": "تم نشر ملخص النقاش"}


@router.get("/insights")
def list_highlighted_insights():
    with get_db() as db:
        rows = db.execute(
            """
            SELECT di.*, p.title AS post_title, p.comments_count, u.full_name AS author_name
            FROM growth_discussion_insights di
            JOIN community_posts p ON p.id = di.post_id
            LEFT JOIN users u ON u.id = di.created_by
            WHERE di.is_highlighted = 1
            ORDER BY di.id DESC LIMIT 20
            """
        ).fetchall()
    return [dict(r) for r in rows]


# ---------- 7. Expert & Influencer Outreach CRM ----------
@router.get("/admin/outreach")
def list_outreach(_admin: dict = Depends(require_admin)):
    with get_db() as db:
        rows = db.execute("SELECT * FROM growth_expert_outreach ORDER BY id DESC LIMIT 100").fetchall()
    return [dict(r) for r in rows]


@router.post("/admin/outreach", status_code=status.HTTP_201_CREATED)
def create_outreach(payload: OutreachCreate, admin: dict = Depends(require_admin)):
    with get_db() as db:
        cur = db.execute(
            """
            INSERT INTO growth_expert_outreach (contact_name, role_title, org_name, segment, channel, contact_ref, owner_user_id, notes, next_followup_date)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                payload.contact_name.strip(), payload.role_title.strip(), payload.org_name.strip(),
                payload.segment.strip(), payload.channel.strip(), payload.contact_ref.strip(),
                admin["id"], payload.notes.strip(), payload.next_followup_date.strip(),
            ),
        )
    return {"id": cur.lastrowid, "message": "تم إضافة جهة الاتصال لمتابعة الدعوة"}


@router.put("/admin/outreach/{oid}")
def update_outreach(oid: int, payload: OutreachUpdate, _admin: dict = Depends(require_admin)):
    with get_db() as db:
        row = db.execute("SELECT id FROM growth_expert_outreach WHERE id = ?", (oid,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="السجل غير موجود")
        db.execute(
            """
            UPDATE growth_expert_outreach
            SET status = ?, notes = COALESCE(?, notes), next_followup_date = COALESCE(?, next_followup_date), updated_at = datetime('now')
            WHERE id = ?
            """,
            (payload.status, payload.notes, payload.next_followup_date, oid),
        )
    return {"id": oid, "status": payload.status}


# ---------- 8. Growth Experiments Management ----------
@router.get("/admin/experiments")
def list_experiments(_admin: dict = Depends(require_admin)):
    with get_db() as db:
        rows = db.execute("SELECT * FROM growth_experiments ORDER BY (status = 'running') DESC, id DESC LIMIT 100").fetchall()
    return [dict(r) for r in rows]


@router.post("/admin/experiments", status_code=status.HTTP_201_CREATED)
def create_experiment(payload: ExperimentCreate, admin: dict = Depends(require_admin)):
    with get_db() as db:
        cur = db.execute(
            """
            INSERT INTO growth_experiments (
                title, hypothesis, target_segment, channel, expected_outcome, budget_egp,
                duration_days, primary_kpi, baseline_value, campaign_code, created_by
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                payload.title.strip(), payload.hypothesis.strip(), payload.target_segment.strip(),
                payload.channel.strip(), payload.expected_outcome.strip(), payload.budget_egp,
                payload.duration_days, payload.primary_kpi.strip(), payload.baseline_value.strip(),
                payload.campaign_code.strip(), admin["id"],
            ),
        )
        log_audit(db, admin["id"], admin.get("active_org_id"), "GROWTH_EXPERIMENT_CREATED", "growth_experiment", cur.lastrowid, payload.title)
    return {"id": cur.lastrowid, "message": "تم إنشاء تجربة النمو"}


@router.put("/admin/experiments/{exp_id}")
def update_experiment(exp_id: int, payload: ExperimentUpdate, _admin: dict = Depends(require_admin)):
    with get_db() as db:
        row = db.execute("SELECT id FROM growth_experiments WHERE id = ?", (exp_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="التجربة غير موجودة")
        db.execute(
            """
            UPDATE growth_experiments
            SET status = COALESCE(?, status), decision = COALESCE(?, decision),
                actual_result = COALESCE(?, actual_result), updated_at = datetime('now')
            WHERE id = ?
            """,
            (payload.status, payload.decision, payload.actual_result, exp_id),
        )
    return {"id": exp_id, "message": "تم تحديث نتيجة التجربة"}


# ---------- 9. Admin Growth Control Center Dashboard (100% Real Metrics) ----------
@router.get("/admin/dashboard")
def admin_growth_dashboard(
    days: int = Query(default=30, ge=1, le=365),
    account_type: str | None = Query(default=None),
    governorate: str | None = Query(default=None),
    source: str | None = Query(default=None),
    campaign_code: str | None = Query(default=None),
    exclude_test: bool = Query(default=True),
    _admin: dict = Depends(require_admin),
):
    u_where = "1=1"
    u_params: list = []
    if exclude_test:
        u_where += " AND COALESCE(u.identity_type, 'real_user') != 'test_account' AND COALESCE(u.is_demo, 0) = 0"
    if account_type:
        u_where += " AND u.account_type = ?"
        u_params.append(account_type)
    if governorate:
        u_where += " AND u.governorate = ?"
        u_params.append(governorate)
    if source:
        u_where += " AND COALESCE(u.acquisition_source, 'organic') = ?"
        u_params.append(source)
    if campaign_code:
        u_where += " AND COALESCE(u.campaign_code, '') = ?"
        u_params.append(campaign_code)

    with get_db() as db:
        def cnt(sql: str, p: list | tuple = ()) -> int:
            return int(db.execute(sql, p).fetchone()["c"])

        total_users = cnt(f"SELECT COUNT(*) AS c FROM users u WHERE {u_where}", u_params)
        verified_users = cnt(f"SELECT COUNT(*) AS c FROM users u WHERE {u_where} AND u.is_verified = 1", u_params)
        new_regs = cnt(
            f"SELECT COUNT(*) AS c FROM users u WHERE {u_where} AND u.created_at >= datetime('now', ?)",
            [*u_params, f"-{days} days"],
        )
        companies_total = cnt(
            "SELECT COUNT(*) AS c FROM organizations WHERE is_active = 1 AND COALESCE(is_demo, 0) = 0"
            if exclude_test else "SELECT COUNT(*) AS c FROM organizations WHERE is_active = 1"
        )
        profile_completed = cnt(
            f"""
            SELECT COUNT(*) AS c FROM users u
            JOIN member_profiles mp ON mp.user_id = u.id
            WHERE {u_where} AND COALESCE(mp.headline,'') != '' AND (COALESCE(mp.bio,'') != '' OR COALESCE(mp.skills,'') != '')
            """,
            u_params,
        )
        activated_users = cnt(
            f"""
            SELECT COUNT(*) AS c FROM users u
            WHERE {u_where} AND (
                EXISTS (SELECT 1 FROM community_posts cp WHERE cp.author_user_id = u.id AND cp.status = 'published')
                OR (
                    (SELECT COUNT(*) FROM follows f WHERE f.follower_user_id = u.id) >= 2
                    AND EXISTS (SELECT 1 FROM social_group_members sgm WHERE sgm.user_id = u.id AND sgm.status = 'active')
                )
            )
            """,
            u_params,
        )

        # Real active users (DAU/WAU/MAU) across real interactions
        def active_within(win: str) -> int:
            return cnt(
                """
                SELECT COUNT(DISTINCT uid) AS c FROM (
                    SELECT author_user_id AS uid FROM community_posts WHERE created_at >= datetime('now', ?)
                    UNION SELECT author_user_id FROM community_comments WHERE created_at >= datetime('now', ?)
                    UNION SELECT user_id FROM community_reactions WHERE created_at >= datetime('now', ?)
                    UNION SELECT sender_user_id FROM dm_messages WHERE created_at >= datetime('now', ?)
                    UNION SELECT user_id FROM analytics_events WHERE user_id IS NOT NULL AND created_at >= datetime('now', ?)
                )
                """,
                (win, win, win, win, win),
            )

        dau = active_within("-1 day")
        wau = active_within("-7 days")
        mau = active_within("-30 days")

        posts_published = cnt("SELECT COUNT(*) AS c FROM community_posts WHERE status = 'published'")
        official_posts = cnt("SELECT COUNT(*) AS c FROM community_posts WHERE status = 'published' AND COALESCE(is_official, 0) = 1")
        real_comments = cnt("SELECT COUNT(*) AS c FROM community_comments WHERE status = 'published'")
        real_reactions = cnt("SELECT COUNT(*) AS c FROM community_reactions")
        new_connections = cnt("SELECT COUNT(*) AS c FROM user_connections WHERE status = 'accepted'")
        group_memberships = cnt("SELECT COUNT(*) AS c FROM social_group_members WHERE status = 'active'")

        inv_total = cnt("SELECT COUNT(*) AS c FROM growth_invitations")
        ref_verified = cnt("SELECT COUNT(*) AS c FROM growth_referral_attributions WHERE status = 'verified'")
        ref_pending = cnt("SELECT COUNT(*) AS c FROM growth_referral_attributions WHERE status = 'pending_verification'")
        ref_rejected = cnt("SELECT COUNT(*) AS c FROM growth_referral_attributions WHERE status = 'rejected_abuse'")

        # 7-day retention approximation: users older than 7 days who performed any action in last 7 days
        cohort_gt7 = cnt(f"SELECT COUNT(*) AS c FROM users u WHERE {u_where} AND u.created_at <= datetime('now', '-7 days')", u_params)
        retained_7d = cnt(
            f"""
            SELECT COUNT(*) AS c FROM users u
            WHERE {u_where} AND u.created_at <= datetime('now', '-7 days')
              AND (
                  EXISTS (SELECT 1 FROM community_posts cp WHERE cp.author_user_id = u.id AND cp.created_at >= datetime('now', '-7 days'))
                  OR EXISTS (SELECT 1 FROM community_comments cc WHERE cc.author_user_id = u.id AND cc.created_at >= datetime('now', '-7 days'))
                  OR EXISTS (SELECT 1 FROM community_reactions cr WHERE cr.user_id = u.id AND cr.created_at >= datetime('now', '-7 days'))
                  OR EXISTS (SELECT 1 FROM dm_messages dm WHERE dm.sender_user_id = u.id AND dm.created_at >= datetime('now', '-7 days'))
              )
            """,
            u_params,
        )

        by_source = [
            dict(r) for r in db.execute(
                f"SELECT COALESCE(u.acquisition_source, 'organic') AS source, COUNT(*) AS count FROM users u WHERE {u_where} GROUP BY source ORDER BY count DESC LIMIT 12",
                u_params,
            ).fetchall()
        ]
        by_campaign = [
            dict(r) for r in db.execute(
                f"SELECT COALESCE(NULLIF(u.campaign_code,''), 'none') AS campaign, COUNT(*) AS count FROM users u WHERE {u_where} GROUP BY campaign ORDER BY count DESC LIMIT 12",
                u_params,
            ).fetchall()
        ]
        by_role = [
            dict(r) for r in db.execute(
                f"SELECT u.account_type AS role, COUNT(*) AS count FROM users u WHERE {u_where} GROUP BY role ORDER BY count DESC",
                u_params,
            ).fetchall()
        ]
        by_identity = [
            dict(r) for r in db.execute(
                "SELECT COALESCE(identity_type, 'real_user') AS identity_type, COUNT(*) AS count FROM users GROUP BY identity_type"
            ).fetchall()
        ]
        sched_pending = cnt("SELECT COUNT(*) AS c FROM growth_scheduled_posts WHERE status IN ('draft', 'scheduled')")
        unanswered = cnt("SELECT COUNT(*) AS c FROM community_posts WHERE status = 'published' AND post_type IN ('question', 'rfq') AND comments_count = 0")

    return {
        "ethics_notice": "جميع المؤشرات مستخرجة مباشرة من قاعدة البيانات الحقيقية بدون أي بيانات أو تفاعلات وهمية.",
        "filters": {"days": days, "account_type": account_type, "governorate": governorate, "source": source, "campaign_code": campaign_code, "exclude_test": exclude_test},
        "metrics": {
            "total_users": total_users,
            "verified_users": verified_users,
            "registered_companies": companies_total,
            "dau": dau,
            "wau": wau,
            "mau": mau,
            "new_registrations": new_regs,
            "profile_completion_rate": round((profile_completed / max(total_users, 1)) * 100, 1),
            "activation_rate": round((activated_users / max(total_users, 1)) * 100, 1),
            "retention_7d_rate": round((retained_7d / max(cohort_gt7, 1)) * 100, 1) if cohort_gt7 > 0 else 0.0,
            "posts_published": posts_published,
            "official_editorial_posts": official_posts,
            "organic_member_posts": max(0, posts_published - official_posts),
            "real_comments": real_comments,
            "real_reactions": real_reactions,
            "new_connections": new_connections,
            "group_memberships": group_memberships,
            "invitations_created": inv_total,
            "referrals_verified": ref_verified,
            "referrals_pending": ref_pending,
            "referrals_rejected_abuse": ref_rejected,
            "scheduled_posts_pending": sched_pending,
            "unanswered_questions": unanswered,
        },
        "breakdowns": {
            "by_source": by_source,
            "by_campaign": by_campaign,
            "by_role": by_role,
            "by_identity": by_identity,
        },
    }
