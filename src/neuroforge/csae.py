"""CSAE · Client Self-Service & Admin Experience (NF-20).

Customer-operated product architecture: derive a project-specific Admin Capability Map,
roles/permission matrix, validated configuration schema, integration configuration and
change-lifecycle rules from the real business domain, then assess Client Independence
(weighted by important customer operations, never by raw settings count).

Design principle: Client Independence by Design — not a universal admin template and not
Client Independence by Adding Settings. Static planning/audit only: CSAE never produces
frontend/admin code, never executes connections or changes secrets, and never labels an
operation 'verified' without executed evidence recorded elsewhere (e.g. observability ledger).
"""
from __future__ import annotations

import re
from collections import Counter
from pathlib import Path
from typing import Any

from .analyzer import scan_project
from .nfutil import clip, is_test_file, now, read, safe_neuroforge_path, safe_project_state_path, write_json

CSAE_MODES = ["run", "map", "classify", "config", "roles", "independence", "verify"]

INDEPENDENCE_LEVELS = ["FULLY_SELF_SERVICE", "SELF_SERVICE_WITH_APPROVAL", "PARTIALLY_SELF_SERVICE", "DEVELOPER_REQUIRED", "NOT_APPLICABLE"]
INDEPENDENCE_FACTOR = {"FULLY_SELF_SERVICE": 1.0, "SELF_SERVICE_WITH_APPROVAL": 0.85, "PARTIALLY_SELF_SERVICE": 0.5, "DEVELOPER_REQUIRED": 0.0}
STATUS_FACTOR = {"verified": 1.0, "tested_static_evidence": 0.85, "implemented_in_code": 0.7, "planned": 0.4, "recommended": 0.0}
CHANGE_CLASSES = ["content", "business_config", "integration_config", "structural", "deployment_dependent"]
CHANGE_LABELS = {
    "content": "A · Content change", "business_config": "B · Business configuration change", "integration_config": "C · Integration configuration change",
    "structural": "D · Structural change", "deployment_dependent": "E · Deployment-dependent change",
}

CATEGORY_KEYWORDS = {
    "ecommerce": ["shop", "store", "ecommerce", "e-commerce", "product", "cart", "checkout", "order", "فروشگاه", "محصول", "سبد خرید", "سفارش", "پرداخت"],
    "restaurant": ["restaurant", "cafe", "menu", "table", "reservation", "delivery", "رستوران", "کافه", "منو", "میز", "رزرو", "تحویل"],
    "corporate_site": ["corporate", "company website", "landing", "portfolio", "agency", "about us", "blog", "سایت شرکتی", "سایت", "وبسایت", "شرکت", "درباره ما", "وبلاگ", "لندینگ"],
    "saas": ["saas", "subscription", "plan", "tenant", "billing", "usage limit", "multi-tenant", "سازمانی", "اشتراک", "پلن", "صورتحساب", "مستاجر"],
    "education": ["lms", "course", "student", "instructor", "lesson", "آموزش", "دوره", "دانشجو", "مدرس", "درس"],
    "service_app": ["booking", "appointment", "technician", "field service", "cleaning", "خدمات", "نوبت", "رزرو خدمات", "تکنسین", "اپراتور"],
    "fintech": ["fintech", "wallet", "ledger", "loan", "kyc", "کیف پول", "وام", "مالی", "تراکنش"],
}

MODULE_TITLES = {
    "pages": "صفحات و بخش‌ها", "sections": "سکشن‌های صفحه", "blog": "مقالات و وبلاگ", "media": "کتابخانهٔ رسانه", "navigation": "منو و لینک‌ها",
    "contact_info": "اطلاعات تماس", "seo": "تنظیمات سئو و متادیتا", "localization": "چندزبانه", "forms_inbox": "پیام‌ها و فرم‌ها",
    "theme": "رنگ، فونت و قالب", "products": "محصولات", "inventory": "موجودی و انبار", "pricing": "قیمت‌گذاری", "orders": "سفارش‌ها",
    "customers": "مشتریان", "discounts": "تخفیف‌ها و کدها", "payments": "درگاه‌های پرداخت", "shipping": "ارسال و ارسال‌کننده‌ها",
    "menu": "منوی غذا و نوشیدنی", "availability": "موجودی و فعال/غیرفعال بودن آیتم‌ها", "hours": "ساعات کاری", "tables": "میزها",
    "reservations": "رزروها", "delivery": "ارسال و مناطق", "notifications": "اعلان‌ها و پیامک", "plans": "پلن‌های اشتراک",
    "subscriptions": "اشتراک‌ها", "billing": "صورتحساب و پرداخت", "users": "کاربران و ادمین‌ها", "usage_limits": "محدودیت‌ها و سهمیه‌ها",
    "feature_flags": "قابلیت‌های فعال", "integrations": "سرویس‌های متصل", "courses": "دوره‌ها", "instructors": "مدرس‌ها", "lessons": "درس‌ها",
    "enrollments": "ثبت‌نام‌ها", "certificates": "گواهی‌ها", "services": "خدمات", "areas": "مناطق پوشش", "operators": "اپراتورها",
    "appointments": "نوبت‌ها", "wallet": "کیف پول", "transactions": "تراکنش‌ها", "settings": "تنظیمات عمومی", "roles": "نقش‌ها و دسترسی‌ها",
    "health": "وضعیت سلامت سرویس‌ها",
}

ROLE_DEFS: dict[str, dict[str, Any]] = {
    "owner": {"title": "مالک / مدیر ارشد", "description": "دسترسی کامل شامل کاربران، نقش‌ها، درگاه‌ها و تنظیمات حساس.", "permissions": ["view", "create", "edit", "delete", "publish", "approve", "configure", "manage_users", "manage_integrations", "export"]},
    "administrator": {"title": "مدیر سیستم", "description": "مدیریت روزمرهٔ پنل بدون تغییر مالکیت یا حذف دائمی داده‌ها.", "permissions": ["view", "create", "edit", "publish", "approve", "configure", "manage_users", "export"]},
    "content_manager": {"title": "مدیر محتوا", "description": "مدیریت صفحات، رسانه، وبلاگ و متادیتا مطابق سیاست برند.", "permissions": ["view", "create", "edit", "delete", "publish", "approve"]},
    "editor": {"title": "نویسنده / ویرایشگر", "description": "ساخت و ویرایش پیش‌نویس؛ انتشار نهایی توسط مدیر محتوا یا مالک.", "permissions": ["view", "create", "edit"]},
    "store_manager": {"title": "مدیر فروشگاه", "description": "محصولات، قیمت‌ها، موجودی، سفارش‌ها و تخفیف‌ها.", "permissions": ["view", "create", "edit", "delete", "publish", "approve", "export"]},
    "order_operator": {"title": "اپراتور سفارش", "description": "بررسی و به‌روزرسانی وضعیت سفارش‌ها بدون تغییر قیمت یا درگاه.", "permissions": ["view", "edit"]},
    "finance_manager": {"title": "مدیر مالی", "description": "قیمت‌ها، تخفیف‌ها، گزارش مالی و درگاه‌های پرداخت (با تأیید مالک برای تغییر درگاه).", "permissions": ["view", "edit", "approve", "configure", "export"]},
    "integration_manager": {"title": "مدیر اتصال‌ها", "description": "پیکربندی و تست سرویس‌های خارجی؛ دیدن مقدار ماسک‌شدهٔ کلیدها بدون دسترسی به مقدار خام.", "permissions": ["view", "edit", "configure", "manage_integrations"]},
    "support_operator": {"title": "کارشناس پشتیبانی", "description": "مشاهده و پاسخ به مشتریان/رزروها؛ بدون تغییر تنظیمات مالی یا امنیتی.", "permissions": ["view", "edit"]},
    "auditor": {"title": "بازبین (فقط خواندن)", "description": "مشاهدهٔ گزارش‌ها و تاریخچهٔ تغییرات بدون امکان ویرایش.", "permissions": ["view", "export"]},
}


def _ops(cat: str) -> list[dict[str, Any]]:
    """Customer-owned operations derived from the business domain (not a universal settings list)."""
    # each: label, module, independence, importance(1-3), change_class, risk, approval, lifecycle, keywords (evidence in code)
    def op(label: str, module: str, indep: str, imp: int, change: str = "content", risk: str = "low", approval: bool = False, lifecycle: str = "draft_publish", keywords: list[str] | None = None) -> dict[str, Any]:
        return {
            "label": label, "module": module, "independence": indep, "importance": imp, "change_class": change, "risk": risk,
            "requires_approval": approval, "lifecycle": lifecycle, "detect_keywords": keywords or [module],
        }
    common_content = [
        op("ویرایش متن‌ها، عنوان‌ها و توضیحات صفحات", "pages", "FULLY_SELF_SERVICE", 3, keywords=["page", "section", "content"]),
        op("افزودن/ویرایش مقاله یا خبر و انتشار آن", "blog", "SELF_SERVICE_WITH_APPROVAL", 2, keywords=["post", "blog", "article"]),
        op("آپلود، جایگزینی و حذف تصاویر/ویدیوها با متن جایگزین", "media", "FULLY_SELF_SERVICE", 3, keywords=["media", "upload", "image", "file"]),
        op("تغییر منو، هدر و فوتر", "navigation", "FULLY_SELF_SERVICE", 2, keywords=["menu", "navigation", "footer", "header"]),
        op("به‌روزرسانی اطلاعات تماس، آدرس و شبکه‌های اجتماعی", "contact_info", "FULLY_SELF_SERVICE", 2, keywords=["contact", "phone", "address"]),
        op("مدیریت عنوان/توضیح سئو و Open Graph هر صفحه", "seo", "FULLY_SELF_SERVICE", 2, change="content", keywords=["seo", "meta", "og:"]),
        op("مدیریت ترجمه‌ها و زبان‌های محصول", "localization", "PARTIALLY_SELF_SERVICE", 2, keywords=["locale", "i18n", "translation"]),
        op("مشاهده و پاسخ به پیام‌های فرم تماس", "forms_inbox", "FULLY_SELF_SERVICE", 2, keywords=["contact_message", "inquiry", "form"]),
        op("تغییر رنگ‌ها، فونت و قالب در محدودهٔ طراحی‌شده", "theme", "PARTIALLY_SELF_SERVICE", 1, keywords=["theme", "color", "font"]),
        op("مدیریت کاربران پنل و نقش‌ها", "roles", "SELF_SERVICE_WITH_APPROVAL", 3, change="business_config", risk="high", approval=True, keywords=["role", "permission", "rbac", "user"]),
        op("مشاهدهٔ تاریخچهٔ تغییرات و بازگردانی نسخهٔ قبلی محتوا", "settings", "FULLY_SELF_SERVICE", 2, change="business_config", lifecycle="version_rollback", keywords=["audit", "revision", "history", "version"]),
        op("افزودن نوع سکشن یا قابلیت کاملاً جدید", "pages", "DEVELOPER_REQUIRED", 1, change="structural", risk="medium", lifecycle="developer_change", keywords=["__never_auto__"]),
    ]
    if cat == "corporate_site":
        return common_content + [
            op("ویرایش جزئیات خدمات/نمونه‌کارها", "pages", "FULLY_SELF_SERVICE", 2),
            op("پیکربندی ایمیل/فرم تماس و تست اتصال", "integrations", "SELF_SERVICE_WITH_APPROVAL", 2, change="integration_config", risk="high", approval=True, lifecycle="validate_test_activate", keywords=["smtp", "email", "mail"]),
            op("افزودن اسکریپت تحلیلی/آنالیتیکس", "integrations", "SELF_SERVICE_WITH_APPROVAL", 1, change="integration_config", risk="medium", lifecycle="validate_test_activate", keywords=["analytics", "gtag", "ga4"]),
        ]
    if cat == "ecommerce":
        return common_content + [
            op("افزودن/ویرایش محصول، تصاویر، دسته‌بندی و توضیحات", "products", "FULLY_SELF_SERVICE", 3, keywords=["product", "catalog"]),
            op("به‌روزرسانی قیمت و موجودی", "pricing", "FULLY_SELF_SERVICE", 3, change="business_config", keywords=["price", "stock", "inventory"]),
            op("مدیریت سفارش‌ها و تغییر وضعیت ارسال", "orders", "FULLY_SELF_SERVICE", 3, change="business_config", keywords=["order", "shipment", "fulfillment"]),
            op("ساخت و مدیریت کد تخفیف و قوانین فروش", "discounts", "SELF_SERVICE_WITH_APPROVAL", 2, change="business_config", risk="medium", approval=True, keywords=["coupon", "discount", "promotion"]),
            op("انتخاب/تغییر درگاه پرداخت، کلیدها و تست اتصال", "payments", "SELF_SERVICE_WITH_APPROVAL", 3, change="integration_config", risk="critical", approval=True, lifecycle="validate_test_activate_rollback", keywords=["payment", "gateway", "zarinpal", "zibal", "stripe"]),
            op("پیکربندی هزینه و روش‌های ارسال", "shipping", "SELF_SERVICE_WITH_APPROVAL", 2, change="business_config", keywords=["shipping", "delivery", "postage"]),
            op("تنظیم پیامک سفارش و OTP و تست ارسال", "notifications", "SELF_SERVICE_WITH_APPROVAL", 2, change="integration_config", risk="high", approval=True, lifecycle="validate_test_activate", keywords=["sms", "otp", "kavenegar", "ghasedak", "twilio"]),
            op("مشاهده/manage مشتریان و آدرس‌ها (با حداقل دادهٔ لازم)", "customers", "PARTIALLY_SELF_SERVICE", 2, change="business_config", risk="high", keywords=["customer", "address"]),
            op("افزودن درگاه پرداخت یا ویژگی سبد خرید جدید", "products", "DEVELOPER_REQUIRED", 2, change="structural", lifecycle="developer_change", keywords=["__never_auto__"]),
        ]
    if cat == "restaurant":
        return common_content + [
            op("افزودن/ویرایش آیتم منو، عکس، توضیح و دسته", "menu", "FULLY_SELF_SERVICE", 3, keywords=["menu", "dish", "food"]),
            op("قیمت‌گذاری و فعال/غیرفعال کردن آیتم‌ها", "availability", "FULLY_SELF_SERVICE", 3, change="business_config", keywords=["price", "available", "stock"]),
            op("تنظیم ساعات کاری و روزهای تعطیل", "hours", "FULLY_SELF_SERVICE", 3, change="business_config", keywords=["hours", "opening", "schedule"]),
            op("مدیریت میزها و ظرفیت سالن", "tables", "FULLY_SELF_SERVICE", 2, change="business_config", keywords=["table", "capacity", "floor"]),
            op("مدیریت میزها و رزروها", "reservations", "FULLY_SELF_SERVICE", 3, change="business_config", keywords=["reservation", "booking"]),
            op("بررسی و به‌روزرسانی سفارش‌ها", "orders", "FULLY_SELF_SERVICE", 3, change="business_config", keywords=["order", "kitchen"]),
            op("ساخت تخفیف و پیشنهاد ویژه", "discounts", "SELF_SERVICE_WITH_APPROVAL", 2, change="business_config", risk="medium", approval=True, keywords=["discount", "coupon", "offer"]),
            op("تنظیم مناطقی که ارسال می‌شود و هزینهٔ ارسال", "delivery", "FULLY_SELF_SERVICE", 2, change="business_config", keywords=["delivery", "zone", "shipping"]),
            op("پیکربندی پیامک سفارش/رزرو و تست آن", "notifications", "SELF_SERVICE_WITH_APPROVAL", 2, change="integration_config", risk="high", approval=True, lifecycle="validate_test_activate", keywords=["sms", "otp", "kavenegar"]),
            op("تغییر درگاه پرداخت و کلیدهای آن", "payments", "SELF_SERVICE_WITH_APPROVAL", 3, change="integration_config", risk="critical", approval=True, lifecycle="validate_test_activate_rollback", keywords=["payment", "gateway", "zarinpal", "zibal"]),
            op("افزودن نوع سفارش یا جریان کاری جدید", "orders", "DEVELOPER_REQUIRED", 1, change="structural", lifecycle="developer_change", keywords=["__never_auto__"]),
        ]
    if cat == "saas":
        return common_content + [
            op("ساخت و ویرایش پلن‌ها، قیمت و امکانات هر پلن", "plans", "SELF_SERVICE_WITH_APPROVAL", 3, change="business_config", risk="high", approval=True, keywords=["plan", "pricing", "tier"]),
            op("مدیریت اشتراک‌ها و وضعیت صورت‌حساب", "subscriptions", "SELF_SERVICE_WITH_APPROVAL", 3, change="business_config", risk="high", keywords=["subscription", "billing", "invoice"]),
            op("تنظیم مشخصات صورت‌حساب، مالیات و ارز", "billing", "SELF_SERVICE_WITH_APPROVAL", 2, change="business_config", risk="medium", approval=True, keywords=["billing", "invoice", "tax"]),
            op("تغییر درگاه پرداخت، کلیدها و تست اتصال", "payments", "SELF_SERVICE_WITH_APPROVAL", 3, change="integration_config", risk="critical", approval=True, lifecycle="validate_test_activate_rollback", keywords=["payment", "gateway", "stripe", "zarinpal"]),
            op("مدیریت کاربران سازمان، نقش‌ها و دعوت‌ها", "users", "SELF_SERVICE_WITH_APPROVAL", 3, change="business_config", risk="high", approval=True, keywords=["user", "member", "invite"]),
            op("تعیین محدودیت‌ها و سهمیهٔ هر پلن", "usage_limits", "SELF_SERVICE_WITH_APPROVAL", 2, change="business_config", risk="medium", approval=True, keywords=["limit", "quota", "usage"]),
            op("فعال/غیرفعال کردن قابلیت‌ها برای مشتریان", "feature_flags", "SELF_SERVICE_WITH_APPROVAL", 2, change="business_config", risk="high", approval=True, keywords=["flag", "feature", "toggle"]),
            op("پیکربندی SMTP/پیامک و تست اتصال", "integrations", "SELF_SERVICE_WITH_APPROVAL", 2, change="integration_config", risk="high", approval=True, lifecycle="validate_test_activate", keywords=["smtp", "sms", "email"]),
            op("افزودن ماژول محصولی یا تغییر معماری چندمستاجری", "settings", "DEVELOPER_REQUIRED", 2, change="deployment_dependent", lifecycle="developer_change", keywords=["__never_auto__"]),
        ]
    if cat == "education":
        return common_content + [
            op("ساخت/ویرایش دوره، سرفصل‌ها و قیمت", "courses", "FULLY_SELF_SERVICE", 3, change="business_config", keywords=["course", "lesson", "curriculum"]),
            op("مدیریت مدرس‌ها و دسترسی آن‌ها", "instructors", "SELF_SERVICE_WITH_APPROVAL", 2, change="business_config", keywords=["instructor", "teacher"]),
            op("ثبت‌نام‌ها، دانشجویان و وضعیت دسترسی", "enrollments", "FULLY_SELF_SERVICE", 3, change="business_config", keywords=["enrollment", "student"]),
            op("پرداخت دوره، تخفیف و تست درگاه", "payments", "SELF_SERVICE_WITH_APPROVAL", 3, change="integration_config", risk="critical", approval=True, lifecycle="validate_test_activate_rollback", keywords=["payment", "gateway"]),
            op("صدور و مدیریت گواهی پایان دوره", "certificates", "PARTIALLY_SELF_SERVICE", 1, keywords=["certificate"]),
            op("افزودن نوع محتوای آموزشی جدید (آزمون تعاملی و ...)", "courses", "DEVELOPER_REQUIRED", 1, change="structural", lifecycle="developer_change", keywords=["__never_auto__"]),
        ]
    if cat == "service_app":
        return common_content + [
            op("مدیریت خدمات، قیمت‌گذاری و مدت زمان", "services", "FULLY_SELF_SERVICE", 3, change="business_config", keywords=["service", "price"]),
            op("تعریف مناطق پوشش و هزینهٔ سفر", "areas", "FULLY_SELF_SERVICE", 2, change="business_config", keywords=["area", "zone", "region"]),
            op("مدیریت اپراتورها، شیفت‌ها و تخصیص کار", "operators", "SELF_SERVICE_WITH_APPROVAL", 3, change="business_config", risk="medium", approval=True, keywords=["operator", "technician", "staff"]),
            op("بررسی/تأیید/لغو نوبت‌ها", "appointments", "FULLY_SELF_SERVICE", 3, change="business_config", keywords=["appointment", "booking"]),
            op("اعلان پیامکی/ایمیلی و تست آن", "notifications", "SELF_SERVICE_WITH_APPROVAL", 2, change="integration_config", risk="high", approval=True, lifecycle="validate_test_activate", keywords=["sms", "notification"]),
            op("افزودن نوع سرویس یا قاعدهٔ زمان‌بندی جدید", "services", "DEVELOPER_REQUIRED", 1, change="structural", lifecycle="developer_change", keywords=["__never_auto__"]),
        ]
    return common_content + [
        op("پیکربندی درگاه پرداخت (در صورت وجود)", "payments", "SELF_SERVICE_WITH_APPROVAL", 2, change="integration_config", risk="critical", approval=True, lifecycle="validate_test_activate_rollback", keywords=["payment", "gateway"]),
        op("پیکربندی پیامک/ایمیل و تست اتصال", "integrations", "SELF_SERVICE_WITH_APPROVAL", 2, change="integration_config", risk="high", approval=True, lifecycle="validate_test_activate", keywords=["smtp", "sms", "email"]),
        op("افزودن قابلیت یا موجودیت جدید محصول", "settings", "DEVELOPER_REQUIRED", 2, change="structural", lifecycle="developer_change", keywords=["__never_auto__"]),
    ]


def detect_category(request: str, files: list[str], scanned: dict[str, Any] | None = None) -> dict[str, Any]:
    haystack = (str(request or "") + " " + " ".join(files) + " " + " ".join(str(m.get("name")) for m in ((scanned or {}).get("public", {}).get("models") or []))).lower()
    scores = {cat: sum(1 for kw in kws if kw in haystack) for cat, kws in CATEGORY_KEYWORDS.items()}
    # strong request signals weigh double
    req_low = str(request or "").lower()
    for cat, kws in CATEGORY_KEYWORDS.items():
        scores[cat] += sum(1 for kw in kws if kw in req_low)
    best = sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))[0]
    category = best[0] if best[1] > 0 else "generic_business"
    return {"category": category, "confidence": "high" if best[1] >= 3 else ("medium" if best[1] >= 1 else "low"), "scores": {k: v for k, v in scores.items() if v > 0}, "basis": "request keywords + project file/model names; confirm with the owner when confidence is low"}


def _profile_for(category: str, request: str) -> dict[str, Any]:
    integrations: list[str] = ["email_smtp", "analytics"]
    if category in {"ecommerce", "restaurant", "saas", "education", "service_app", "fintech"}:
        integrations = ["payment_gateway", "sms", "email_smtp"] + (["maps"] if category in {"restaurant", "service_app"} else []) + (["analytics"] if category != "saas" else [])
    elif category == "corporate_site":
        integrations = ["email_smtp", "analytics", "maps"]
    low = str(request or "").lower()
    if any(k in low for k in ("sms", "پیامک", "otp")):
        if "sms" not in integrations:
            integrations.append("sms")
    if any(k in low for k in ("payment", "درگاه", "پرداخت")) and "payment_gateway" not in integrations:
        integrations.insert(0, "payment_gateway")
    return {"integrations": integrations}


def _config_schema(category: str, profile: dict[str, Any]) -> list[dict[str, Any]]:
    def field(key: str, label: str, group: str, ftype: str, *, change: str, default: Any = "", validation: dict[str, Any] | None = None, approval: bool = False, secret: bool = False, roles: list[str] | None = None, effect: str = "اعمال فوری پس از اعتبارسنجی", risky: bool = False, options: list[str] | None = None) -> dict[str, Any]:
        return {"key": key, "label": label, "group": group, "type": ftype, "default": default, "validation": validation or {"required": False}, "change_class": change, "requires_approval": approval, "secret": secret, "editable_by": roles or (["owner"] if (secret or risky) else ["owner", "administrator", "content_manager"]), "runtime_effect": effect, "risky": risky, "options": options or [], "lifecycle": "draft_publish_rollback" if change == "content" else ("validate_apply_versioned" if change == "business_config" else "validate_test_activate_versioned")}

    fields: list[dict[str, Any]] = [
        field("site.name", "نام محصول/برند", "content", "text", change="content", validation={"required": True, "max_length": 80}),
        field("site.tagline", "شعار / توضیح کوتاه", "content", "text", change="content", validation={"max_length": 160}),
        field("contact.phone", "تلفن تماس", "content", "text", change="content", validation={"pattern": "^[0-9+\\-() ]{6,20}$"}),
        field("contact.email", "ایمیل تماس", "content", "email", change="content", validation={"format": "email"}),
        field("contact.address", "آدرس", "content", "textarea", change="content"),
        field("contact.working_hours", "ساعات کاری", "content", "json", change="content", default=[]),
        field("seo.default_title", "عنوان پیش‌فرض سئو", "content", "text", change="content", validation={"max_length": 70}),
        field("seo.default_description", "توضیح پیش‌فرض سئو", "content", "textarea", change="content", validation={"max_length": 180}),
        field("seo.og_image", "تصویر اشتراک‌گذاری (OG)", "content", "image", change="content"),
        field("locale.default", "زبان پیش‌فرض", "content", "select", change="business_config", default="fa", options=["fa", "en", "ar"]),
        field("locale.enabled", "زبان‌های فعال", "content", "multi_select", change="business_config", default=["fa"], options=["fa", "en", "ar"]),
    ]
    if category in {"ecommerce", "restaurant", "service_app"}:
        fields += [
            field("business.hours", "ساعات کاری و روزهای تعطیل", "business", "json", change="business_config", default={"open": "09:00", "close": "21:00", "closed_days": ["friday"]}),
            field("business.currency", "واحد پول", "business", "select", change="business_config", default="IRR", options=["IRR", "IRT", "USD", "EUR"]),
            field("business.tax_percent", "درصد مالیات", "business", "number", change="business_config", default=0, validation={"min": 0, "max": 100}),
        ]
    if category in {"ecommerce", "restaurant"}:
        fields += [
            field("business.min_order_amount", "حداقل مبلغ سفارش", "business", "number", change="business_config", default=0, validation={"min": 0}),
            field("business.delivery_fee", "هزینهٔ ارسال", "business", "number", change="business_config", default=0, validation={"min": 0}),
            field("business.free_delivery_threshold", "سقف ارسال رایگان", "business", "number", change="business_config", default=0, validation={"min": 0}),
        ]
    if category == "restaurant":
        fields += [field("business.accept_orders", "پذیرش سفارش آنلاین", "business", "boolean", change="business_config", default=True), field("business.reservation_enabled", "رزرو میز فعال باشد", "business", "boolean", change="business_config", default=True), field("business.table_count", "تعداد میزها", "business", "number", change="business_config", default=0, validation={"min": 0, "max": 500})]
    if category == "saas":
        fields += [
            field("billing.trial_days", "روزهای آزمایشی پیش‌فرض", "business", "number", change="business_config", default=14, validation={"min": 0, "max": 90}, approval=True),
            field("billing.grace_period_days", "مهلت تمدید پس از سررسید", "business", "number", change="business_config", default=3, validation={"min": 0, "max": 30}, approval=True),
            field("billing.default_plan", "پلن پیش‌فرض", "business", "text", change="business_config", default="starter", validation={"required": True}),
        ]
    # Integration settings (secrets are write-only and never returned by API)
    fields += [
        field("integrations.payment.enabled", "درگاه پرداخت فعال باشد", "integration", "boolean", change="integration_config", default=False, approval=True, risky=True, roles=["owner", "finance_manager"], effect="بلافاصله در جریان پرداخت استفاده می‌شود؛ فقط پس از تست موفق فعال شود"),
        field("integrations.payment.provider", "ارائه‌دهندهٔ درگاه پرداخت", "integration", "select", change="integration_config", default="", options=["zarinpal", "zibal", "idpay", "payir", "stripe", "manual"], approval=True, roles=["owner", "finance_manager"], effect="مسیر پرداخت فعال را تغییر می‌دهد؛ نیازمند تست اتصال"),
        field("integrations.payment.merchant_id", "شناسهٔ پذیرنده / Merchant", "integration", "text", change="integration_config", default="", roles=["owner", "finance_manager", "integration_manager"], effect="در ساخت درخواست پرداخت استفاده می‌شود"),
        field("integrations.payment.api_key", "کلید API درگاه (محرمانه)", "integration", "secret", change="integration_config", secret=True, approval=True, risky=True, roles=["owner", "integration_manager"], effect="رمزنگاری‌شده ذخیره و فقط سمت سرور برای درخواست به درگاه استفاده می‌شود؛ در API/UI/لاگ/خروجی نمایش داده نمی‌شود", validation={"write_only": True, "masked": True}),
        field("integrations.sms.enabled", "پیامک فعال باشد", "integration", "boolean", change="integration_config", default=False, approval=True, roles=["owner", "integration_manager"], effect="پیامک‌های OTP/سفارش ارسال می‌شوند؛ ابتدا تست ارسال"),
        field("integrations.sms.provider", "ارائه‌دهندهٔ پیامک", "integration", "select", change="integration_config", default="", options=["kavenegar", "ghasedak", "farazsms", "twilio", "custom"], approval=True, roles=["owner", "integration_manager"], effect="سرویس ارسال پیامک را تغییر می‌دهد"),
        field("integrations.sms.sender_number", "شمارهٔ ارسال‌کننده", "integration", "text", change="integration_config", default="", roles=["owner", "integration_manager"]),
        field("integrations.sms.api_key", "کلید API پیامک (محرمانه)", "integration", "secret", change="integration_config", secret=True, approval=True, risky=True, roles=["owner", "integration_manager"], effect="رمزنگاری‌شده؛ فقط سمت سرور استفاده می‌شود", validation={"write_only": True, "masked": True}),
        field("integrations.sms.otp_template", "الگوی پیامک OTP", "integration", "text", change="integration_config", default="{code} کد ورود شما است", roles=["owner", "integration_manager"]),
        field("integrations.sms.order_template", "الگوی پیامک سفارش/رزرو", "integration", "text", change="integration_config", default="سفارش {order_id} ثبت شد", roles=["owner", "integration_manager"]),
        field("integrations.smtp.host", "میزبان SMTP", "integration", "text", change="integration_config", default="", roles=["owner", "integration_manager"]),
        field("integrations.smtp.port", "پورت SMTP", "integration", "number", change="integration_config", default=587, validation={"min": 1, "max": 65535}, roles=["owner", "integration_manager"]),
        field("integrations.smtp.username", "نام کاربری SMTP", "integration", "text", change="integration_config", default="", roles=["owner", "integration_manager"]),
        field("integrations.smtp.password", "رمز SMTP (محرمانه)", "integration", "secret", change="integration_config", secret=True, approval=True, risky=True, roles=["owner", "integration_manager"], effect="رمزنگاری‌شده؛ هرگز در پاسخ API یا لاگ برنمی‌گردد", validation={"write_only": True, "masked": True}),
        field("integrations.analytics.measurement_id", "شناسهٔ آنالیتیکس", "integration", "text", change="integration_config", default="", roles=["owner", "integration_manager"]),
        field("integrations.maps.api_key", "کلید نقشه (محرمانه)", "integration", "secret", change="integration_config", secret=True, approval=True, risky=True, roles=["owner", "integration_manager"], validation={"write_only": True, "masked": True}),
    ]
    allowed = set(profile.get("integrations") or []) | {"payment_gateway", "sms", "email_smtp", "analytics", "maps"}
    if "payment_gateway" not in allowed:
        fields = [f for f in fields if not f["key"].startswith("integrations.payment.")]
    return fields


def _roles_for(category: str, operations: list[dict[str, Any]]) -> dict[str, Any]:
    modules = sorted({op["module"] for op in operations})
    role_modules = {
        "owner": modules,
        "administrator": [m for m in modules if m not in {"payments", "roles"}] + (["payments"] if category in {"ecommerce", "restaurant", "saas"} else []),
        "content_manager": [m for m in modules if m in {"pages", "sections", "blog", "media", "navigation", "contact_info", "seo", "localization", "forms_inbox", "theme"}],
        "editor": [m for m in modules if m in {"pages", "sections", "blog", "media"}],
        "store_manager": [m for m in modules if m in {"products", "inventory", "pricing", "orders", "discounts", "menu", "availability", "hours", "tables", "reservations", "delivery", "services", "areas", "appointments", "courses", "enrollments"}],
        "order_operator": [m for m in modules if m in {"orders", "reservations", "appointments", "customers", "enrollments"}],
        "finance_manager": [m for m in modules if m in {"pricing", "discounts", "payments", "billing", "subscriptions", "plans"}],
        "integration_manager": [m for m in modules if m in {"integrations", "notifications", "payments", "health"}],
        "support_operator": [m for m in modules if m in {"orders", "reservations", "appointments", "customers", "forms_inbox", "enrollments"}],
        "auditor": modules,
    }
    used_names = [name for name, mods in role_modules.items() if mods or name == "owner"]
    roles: list[dict[str, Any]] = []
    for name in used_names:
        base = ROLE_DEFS[name]
        perms = [p for p in base["permissions"] if not (name in {"editor", "support_operator", "auditor"} and p in {"delete", "configure", "manage_users", "manage_integrations", "approve"})]
        if name == "auditor":
            perms = ["view", "export"]
        if name == "integration_manager":
            perms = ["view", "edit", "configure", "manage_integrations"]
        roles.append({"name": name, "title": base["title"], "description": base["description"], "permissions": perms, "modules": role_modules[name], "deny_by_default": True, "separate_duties": name in {"finance_manager", "integration_manager", "auditor"}})
    matrix: dict[str, dict[str, list[str]]] = {}
    for module in modules:
        matrix[module] = {}
        for role in roles:
            if module in role["modules"]:
                matrix[module][role["name"]] = role["permissions"]
    return {
        "roles": roles,
        "matrix": matrix,
        "enforcement": ["Backend must authorize every admin endpoint; hiding a menu item is not security.", "Deny by default; grant least privilege per module and action.", "Sensitive operations (payments, secrets, roles, destructive deletes, bulk actions, publishing) require explicit permission and are written to an append-only audit log.", "Field-level masking for secret fields; frontend only ever receives has-mask + last-updated metadata.", "Session protection, rate limiting on login/OTP/test-connection endpoints, re-auth or approval for critical changes."],
        "separation_of_duties": {"content_publish": ["content_manager", "owner"], "payment_or_refund": ["finance_manager", "owner"], "integration_secrets": ["integration_manager", "owner"], "roles_and_users": ["owner", "administrator"]},
    }


def _integration_schema() -> dict[str, Any]:
    def entry(name: str, title: str, fields: list[dict[str, Any]], test: str) -> dict[str, Any]:
        return {"id": name, "title": title, "fields": fields, "test_connection": {"action": test, "method": "POST", "uses_stored_secret_server_side": True, "returns": ["ok", "latency_ms", "safe_error_message"], "never_returns_or_logs_secret": True}, "enable_requires_test": True, "disable_keeps_last_good_config": True, "rollback": "previous validated config snapshot restored after owner approval", "health_status": ["configured", "enabled", "last_success_at", "last_failure_at", "safe_error"], "secret_policy": "encrypted at rest (reuse OS vault/KMS or equivalent); write-only API; masked indicator only; excluded from logs, exports and AI context; rotatable and revocable"}

    def f(key: str, label: str, *, secret: bool = False, required: bool = True, validation: dict[str, Any] | None = None) -> dict[str, Any]:
        return {"key": key, "label": label, "secret": secret, "required": required, "validation": validation or ({"min_length": 8} if secret else {"required": required}), "masked_in_responses": secret}

    return {
        "providers": {
            "payment_gateway": {"title": "درگاه پرداخت", "options": ["zarinpal", "zibal", "idpay", "payir", "stripe", "manual"], "providers": {
                "zarinpal": entry("zarinpal", "زرین‌پال", [f("merchant_id", "Merchant ID"), f("api_key", "کلید API (محرمانه)", secret=True, required=False), f("callback_url", "آدرس بازگشت", required=False)], "test_payment_gateway"),
                "zibal": entry("zibal", "زیبال", [f("merchant", "Merchant"), f("api_key", "کلید API (محرمانه)", secret=True, required=False), f("callback_url", "آدرس بازگشت", required=False)], "test_payment_gateway"),
                "stripe": entry("stripe", "Stripe", [f("publishable_key", "Publishable key"), f("secret_key", "Secret key (محرمانه)", secret=True), f("webhook_secret", "Webhook secret (محرمانه)", secret=True, required=False)], "test_payment_gateway"),
                "manual": entry("manual", "پرداخت کارت‌به‌کارت/دستی", [f("instructions", "توضیح روش پرداخت", secret=False, validation={"max_length": 500})], "test_payment_gateway"),
            }},
            "sms": {"title": "پنل پیامک", "options": ["kavenegar", "ghasedak", "farazsms", "twilio", "custom"], "providers": {
                "kavenegar": entry("kavenegar", "کاوه‌نگار", [f("api_key", "API Key (محرمانه)", secret=True), f("sender", "شمارهٔ ارسال‌کننده"), f("otp_template", "الگوی OTP", required=False)], "test_sms_provider"),
                "ghasedak": entry("ghasedak", "قاصدک", [f("api_key", "API Key (محرمانه)", secret=True), f("sender", "شمارهٔ ارسال‌کننده")], "test_sms_provider"),
                "twilio": entry("twilio", "Twilio", [f("account_sid", "Account SID"), f("auth_token", "Auth Token (محرمانه)", secret=True), f("sender", "شمارهٔ ارسال‌کننده")], "test_sms_provider"),
                "custom": entry("custom", "سرویس دلخواه HTTP (فقط endpoint از پیش تأییدشده)", [f("api_key", "API Key (محرمانه)", secret=True), f("base_url", "آدرس سرویس", validation={"format": "https_url"}), f("sender", "شمارهٔ ارسال‌کننده")], "test_sms_provider"),
            }},
            "email_smtp": {"title": "ایمیل / SMTP", "options": ["smtp"], "providers": {"smtp": entry("smtp", "SMTP", [f("host", "میزبان"), f("port", "پورت", secret=False, validation={"min": 1, "max": 65535}), f("username", "نام کاربری"), f("password", "رمز (محرمانه)", secret=True), f("from_address", "آدرس فرستنده")], "test_smtp")}},
            "maps": {"title": "نقشه", "options": ["google_maps", "neshan", "openstreetmap"], "providers": {"google_maps": entry("google_maps", "Google Maps", [f("api_key", "کلید API (محرمانه)", secret=True)], "test_maps"), "neshan": entry("neshan", "نشان", [f("api_key", "کلید API (محرمانه)", secret=True)], "test_maps")}},
            "analytics": {"title": "تحلیل و آمار", "options": ["ga4", "plausible", "matomo"], "providers": {"ga4": entry("ga4", "Google Analytics 4", [f("measurement_id", "Measurement ID")], "test_analytics")}},
        },
        "lifecycle": ["select provider", "enter server-validated fields (secrets write-only)", "test connection server-side", "validate + save as new version", "activate/enable (approval for critical)", "monitor health; on failure show safe error and allow rollback to last good config"],
        "secret_management": {"reuse_existing": "Use the project's existing encrypted secret vault (e.g. OS credential vault / env vault) — do not build a second secret store.", "at_rest": "encrypted", "in_transit": "HTTPS only", "api": "write-only; responses expose {has_secret: boolean, masked: '••••••••', updated_at}", "logs": "never log request bodies for secret routes; redact errors", "exports": "exclude secrets and ciphertext", "ai_context": "never include secret values", "rotate_and_revoke": True},
    }


def _detect_evidence(project: Path, scanned: dict[str, Any]) -> dict[str, Any]:
    files = [str(f).replace("\\", "/") for f in scanned["files"]]
    routes = scanned["public"].get("routes") or []
    admin_files = [f for f in files if re.search(r"(?i)(^|/)(admin|dashboard|panel|backoffice|cms)(/|[-_.]|$)", f) and not is_test_file(f)]
    admin_routes = [r for r in routes if re.search(r"(?i)^/(api/)?(admin|dashboard|panel|manage)", str(r.get("path") or ""))]
    test_files = [f for f in files if is_test_file(f)]
    admin_tests = [f for f in test_files if re.search(r"(?i)(admin|dashboard|panel|rbac|permission)", f)]
    settings_models = [m.get("name") for m in (scanned["public"].get("models") or []) if re.search(r"(?i)(setting|config|option|preference)", str(m.get("name") or ""))]
    audit_hits: list[str] = []
    auth_hits = 0
    secret_risks: list[str] = []
    for f in files[:1500]:
        if Path(f).suffix.lower() not in {".py", ".js", ".ts", ".tsx", ".jsx", ".php"}:
            continue
        text = read(project / f, 120_000)
        if re.search(r"(?i)\baudit[_ -]?(log|trail|event)", text) or re.search(r"class\s+\w*Audit(Log|Trail|Event)", text):
            audit_hits.append(f)
        if re.search(r"(?i)(@login_required|Depends\(\s*(?:require|get_current|verify|auth)|permission_required|require_admin|is_staff|authorize\(|can\()", text):
            auth_hits += 1
        for m in re.finditer(r"(?i)['\"](?:api[_-]?key|secret[_-]?key|auth[_-]?token|password|smtp[_-]?password)['\"]\s*:\s*(?!['\"]\s*['\"])?([a-zA-Z_][\w.\[\]'\"]{0,40})", text):
            if re.search(r"(?i)(mask|redact|\*\*\*|has_secret|getattr\([^,]+,\s*['\"]has)", text[max(0, m.start() - 80): m.end() + 80]):
                continue
            secret_risks.append(f"{f}: potential non-secret field '{m.group(1)[:30]}' in response/serializer — verify it is masked")
            break
    admin_module_keywords = {m: any(re.search(rf"(?i)\b{re.escape(m)}\b", f) for f in admin_files) for m in set(MODULE_TITLES)}
    return {
        "admin_files": admin_files[:40], "admin_files_count": len(admin_files), "admin_routes": admin_routes[:30], "admin_route_count": len(admin_routes),
        "admin_tests": admin_tests[:20], "admin_tests_count": len(admin_tests), "settings_models": settings_models[:20],
        "audit_log_files": audit_hits[:20], "auth_guard_files_count": auth_hits, "potential_secret_exposures": secret_risks[:15],
        "module_keywords_detected": sorted(k for k, v in admin_module_keywords.items() if v),
        "has_any_admin_implementation": bool(admin_files or admin_routes),
        "limitations": ["Static evidence only: admin files/routes do not prove UI usability or working workflows.", "Authorization must be verified against the running backend (401/403 tests) before claiming protected operations.", "Secret deserialization patterns are heuristic; real API responses must be inspected to confirm masking."],
    }


def _status_for(op: dict[str, Any], evidence: dict[str, Any], category: str) -> tuple[str, list[str]]:
    if op["change_class"] == "structural" and op["independence"] == "DEVELOPER_REQUIRED":
        return "recommended", ["structural changes are intentionally developer-owned"]
    if not evidence.get("has_any_admin_implementation"):
        return "recommended", ["no admin implementation detected in project evidence"]
    module = op["module"]
    hits: list[str] = []
    if module in (evidence.get("module_keywords_detected") or []):
        hits.append("module keyword found in admin source files")
    admin_files_blob = " ".join(evidence.get("admin_files") or []).lower()
    if module in admin_files_blob or any(k in admin_files_blob for k in (op.get("detect_keywords") or [])):
        hits.append("matching admin file/module path")
    if not hits:
        return "recommended", ["admin surface exists but no matching module evidence for this operation"]
    if evidence.get("admin_tests_count"):
        return "tested_static_evidence", hits + ["admin test files exist, but runtime/E2E admin verification must still be executed"]
    return "implemented_in_code", hits + ["implementation evidence detected; no admin test evidence found"]


def build_admin_capability_map(project_path: str | Path, request: str = "") -> dict[str, Any]:
    project = Path(project_path).expanduser().resolve()
    if not project.is_dir():
        raise FileNotFoundError(f"Project directory not found: {project}")
    scanned = scan_project(project)
    files = [str(f).replace("\\", "/") for f in scanned["files"]]
    category_info = detect_category(request, files, scanned)
    category = category_info["category"]
    profile = _profile_for(category, request)
    evidence = _detect_evidence(project, scanned)
    operations: list[dict[str, Any]] = []
    for index, raw in enumerate(_ops(category), start=1):
        status, status_evidence = _status_for(raw, evidence, category)
        operations.append({
            "id": f"OP-{index:02d}", "label": raw["label"], "module": raw["module"], "module_title": MODULE_TITLES.get(raw["module"], raw["module"]),
            "change_class": raw["change_class"], "change_label": CHANGE_LABELS[raw["change_class"]], "independence": raw["independence"],
            "importance": raw["importance"], "risk": raw["risk"], "requires_approval": bool(raw["requires_approval"]), "lifecycle": raw["lifecycle"],
            "status": status, "implementation_evidence": status_evidence, "evidence": [f"domain_profile:{category}"],
        })
    modules_used = sorted({op["module"] for op in operations}, key=lambda m: (-sum(o["importance"] for o in operations if o["module"] == m), m))
    modules = []
    for module in modules_used:
        mod_ops = [o for o in operations if o["module"] == module]
        modules.append({
            "id": module, "title": MODULE_TITLES.get(module, module), "operations": [o["id"] for o in mod_ops],
            "entities": sorted({e for e in _entities_for(category, module)}), "change_classes": sorted({o["change_class"] for o in mod_ops}),
            "highest_risk": max((o["risk"] for o in mod_ops), key=lambda r: {"low": 0, "medium": 1, "high": 2, "critical": 3}.get(r, 0)),
            "requires_approval_for": [o["label"] for o in mod_ops if o["requires_approval"]],
        })
    excluded = [m for m in sorted(MODULE_TITLES) if m not in modules_used]
    return {
        "ok": True, "domain": "CSAE", "project": str(project), "request": request, "generated_at": now(),
        "engine": "neuroforge-v2-csae",
        "philosophy": "Client Independence by Design — not a universal admin template and not Client Independence by Adding Settings.",
        "product_context": category_info, "domain_label": {"corporate_site": "سایت شرکتی", "ecommerce": "فروشگاه اینترنتی", "restaurant": "رستوران/کافه", "saas": "پلتفرم SaaS", "education": "سیستم آموزشی", "service_app": "اپلیکیشن خدمات", "fintech": "فین‌تک", "generic_business": "کسب‌وکار عمومی"}.get(category, category),
        "admin_modules": modules, "excluded_modules": excluded,
        "operations": operations,
        "roles_permissions": _roles_for(category, operations),
        "configuration_schema": _config_schema(category, profile),
        "integrations": _integration_schema(),
        "change_classification": {cls: {"label": CHANGE_LABELS[cls], "requires_deploy": cls in {"structural", "deployment_dependent"}, "examples": [o["label"] for o in operations if o["change_class"] == cls][:4]} for cls in CHANGE_CLASSES},
        "sensitive_operations": [o["label"] for o in operations if o["risk"] in {"high", "critical"} or o["requires_approval"]],
        "project_evidence": evidence,
        "limitations": [
            "Capability map is derived from domain profile + request + static project evidence; confirm the business category and owner expectations before implementing.",
            "Recommended modules/operations are a design blueprint, not proof that an admin UI exists or works.",
            "No admin code is generated automatically: host AI implements the map within the project's real stack and conventions.",
        ],
        "source_modified": False,
    }


def _entities_for(category: str, module: str) -> list[str]:
    mapping = {
        "corporate_site": {"pages": ["Page", "Section"], "blog": ["Post", "Category"], "media": ["Media"], "navigation": ["Menu", "MenuItem"], "contact_info": ["ContactInfo"], "seo": ["SeoMeta"], "localization": ["Translation"], "forms_inbox": ["ContactMessage"], "theme": ["ThemeSetting"], "roles": ["AdminUser", "Role"], "integrations": ["IntegrationConfig", "ConnectionHealth"], "settings": ["Revision", "AuditEvent"]},
        "ecommerce": {"products": ["Product", "Category"], "pricing": ["Price", "ProductVariant"], "inventory": ["InventoryItem"], "orders": ["Order", "OrderItem", "Shipment"], "discounts": ["Coupon", "PromotionRule"], "payments": ["PaymentGatewayConfig", "PaymentTransaction"], "shipping": ["ShippingMethod", "ShippingZone"], "notifications": ["SmsConfig", "SmsTemplate"], "customers": ["Customer", "Address"]},
        "restaurant": {"menu": ["MenuItem", "MenuCategory"], "availability": ["MenuItemAvailability"], "pricing": ["MenuItemPrice"], "hours": ["BusinessHours", "Holiday"], "tables": ["DiningTable"], "reservations": ["Reservation"], "orders": ["Order", "OrderItem"], "discounts": ["Coupon"], "delivery": ["DeliveryZone", "DeliveryFee"], "notifications": ["SmsConfig"], "payments": ["PaymentGatewayConfig"], "customers": ["Customer"]},
        "saas": {"plans": ["Plan", "PlanFeature"], "subscriptions": ["Subscription", "Invoice"], "billing": ["BillingSettings"], "payments": ["PaymentGatewayConfig"], "users": ["User", "Membership", "Role"], "usage_limits": ["UsageLimit", "UsageCounter"], "feature_flags": ["FeatureFlag"], "integrations": ["IntegrationConfig", "ConnectionHealth"]},
        "education": {"courses": ["Course", "Chapter", "Lesson"], "instructors": ["Instructor"], "enrollments": ["Enrollment", "Student"], "certificates": ["Certificate"], "payments": ["PaymentGatewayConfig"], "notifications": ["SmsConfig"]},
        "service_app": {"services": ["Service", "ServicePrice"], "areas": ["ServiceArea"], "operators": ["Operator", "Shift"], "appointments": ["Appointment", "Booking"], "notifications": ["NotificationConfig"]},
    }
    return mapping.get(category, {}).get(module, []) or [MODULE_TITLES.get(module, module)]


def assess_independence(project_path: str | Path, request: str = "") -> dict[str, Any]:
    project = Path(project_path).expanduser().resolve()
    cmap = build_admin_capability_map(project, request)
    operations = cmap["operations"]
    rows: list[dict[str, Any]] = []
    for op in operations:
        factor = INDEPENDENCE_FACTOR.get(op["independence"], 0.0)
        status_factor = STATUS_FACTOR.get(op["status"], 0.0)
        applicable = op["independence"] != "NOT_APPLICABLE"
        rows.append({
            **{k: op[k] for k in ("id", "label", "module", "module_title", "importance", "independence", "change_class", "risk", "requires_approval", "lifecycle", "status")},
            "applicable": applicable, "target_factor": factor, "status_factor": status_factor,
            "target_contribution": round(op["importance"] * factor, 3) if applicable else 0.0,
            "current_contribution": round(op["importance"] * factor * status_factor, 3) if applicable else 0.0,
        })
    applicable = [r for r in rows if r["applicable"]]
    total_weight = sum(r["importance"] for r in applicable)
    target_score = round(sum(r["target_contribution"] for r in applicable) / total_weight, 3) if total_weight else 0.0
    current_score = round(sum(r["current_contribution"] for r in applicable) / total_weight, 3) if total_weight else 0.0
    by_level = Counter(r["independence"] for r in rows)
    by_status = Counter(r["status"] for r in rows)
    missing = []
    for r in applicable:
        if r["status"] == "recommended" and r["independence"] != "DEVELOPER_REQUIRED":
            gain = round((r["target_contribution"] - r["current_contribution"]) / max(1, total_weight), 3)
            missing.append({"operation_id": r["id"], "label": r["label"], "module": r["module"], "change_class": r["change_class"], "gain_if_implemented": gain})
    missing.sort(key=lambda x: (-x["gain_if_implemented"], x["module"]))
    developer_required = [r["label"] for r in rows if r["independence"] == "DEVELOPER_REQUIRED"]
    approvals = [r["label"] for r in rows if r["requires_approval"]]
    return {
        "ok": True, "domain": "CSAE", "project": str(project), "product_category": cmap["product_context"]["category"], "domain_label": cmap["domain_label"],
        "generated_at": now(),
        "client_independence": {
            "current_score": current_score, "target_score": target_score, "scale": "0..1 (weighted share of important, realistic customer-owned operations that can be done without a developer)",
            "current_percent": round(current_score * 100, 1), "target_percent": round(target_score * 100, 1),
            "status_factor_model": {"verified": 1.0, "tested_static_evidence": 0.85, "implemented_in_code": 0.7, "planned": 0.4, "recommended": 0.0},
            "independence_factor_model": INDEPENDENCE_FACTOR,
            "weight_model": "each operation has importance 1..3; score = Σ(importance × independence_factor × status_factor) / Σ(importance) over applicable operations; NOT_APPLICABLE excluded",
            "not_measured_by_settings_count": True,
            "basis": "Expectations come from the detected business category; current score only counts static admin implementation evidence. Verified requires executed admin tests/E2E evidence, not self-reporting.",
        },
        "levels": {level: by_level.get(level, 0) for level in INDEPENDENCE_LEVELS},
        "status_counts": dict(by_status),
        "operations": rows,
        "can_manage_independently": [r["label"] for r in rows if r["independence"] == "FULLY_SELF_SERVICE" and r["status"] in {"implemented_in_code", "tested_static_evidence"}],
        "self_service_with_approval": approvals,
        "still_requires_developer": developer_required,
        "missing_capabilities_by_impact": missing[:12],
        "explanations": {
            "fully_self_service": [r["label"] for r in rows if r["independence"] == "FULLY_SELF_SERVICE"],
            "partially_self_service": [r["label"] for r in rows if r["independence"] == "PARTIALLY_SELF_SERVICE"],
            "developer_required_reasons": ["Structural or deployment-dependent changes (new entity, new workflow, new integration type, architecture/infrastructure change) are intentionally outside self-service."],
        },
        "verified_operations": [r["id"] for r in rows if r["status"] == "verified"],
        "evidence_source": "static project scan + domain profile; no admin E2E was executed by this command",
    }


def classify_change(change: str, category: str = "generic_business") -> dict[str, Any]:
    text = str(change or "").strip()
    if not text:
        return {"ok": False, "error": "change description is required."}
    low = text.lower()
    # explicit deterministic decision table
    if re.search(r"(?i)(deploy|server|infrastructure|kubernetes|docker|cloud region|database engine|dns|ssl|runtime version|dependency upgrade|سرور|زیرساخت|استقرار|دیتابیس جدید|آپدیت وابستگی)", low):
        cls = "deployment_dependent"
    elif re.search(r"(?i)(new\s+(?:\w+\s+){0,2}(?:entity|model|workflow|feature|module)|new payment method|new integration type|new admin page type|architecture change|new database table|افزودن موجودیت|ویژگی جدید|جریان کاری جدید|معماری جدید|جدول جدید|ماژول جدید)", low):
        cls = "structural"
    elif re.search(r"(?i)(payment gateway|payment provider|sms provider|smtp|api key|merchant|webhook|twilio|kavenegar|zarinpal|zibal|stripe|درگاه|پیامک|اس ام اس|کلید api|رمزی|سرویس خارجی)", low):
        cls = "integration_config"
    elif re.search(r"(?i)(price|pricing|discount|coupon|tax|shipping fee|delivery fee|minimum order|working hours|business hours|trial days|plan limit|quota|currency|قیمت|تخفیف|مالیات|هزینه ارسال|ساعات کاری|سهمیه|واحد پول)", low):
        cls = "business_config"
    elif re.search(r"(?i)(text|copy|title|description|image|photo|video|logo|menu|page|post|article|blog|banner|about us|contact info|theme|seasonal|event|campaign|nowruz|yalda|christmas|creative|redesign|متن|عکس|تصویر|ویدیو|لوگو|منو|صفحه|مقاله|نوشته|بنر|درباره ما|اطلاعات تماس|تم|فصل|مناسبتی|ایونت|رویداد|کمپین|نوروز|یلدا|خلاق)", low):
        cls = "content"
    else:
        cls = "business_config"
    deploy = cls in {"structural", "deployment_dependent"}
    lifecycle = {
        "content": ["save draft", "preview", "publish (role: content_manager/owner)", "keep revision history for rollback"],
        "business_config": ["validate typed schema + invariants", "preview impact/effective time", "save as versioned snapshot", "apply at runtime; rollback available", "approval required if pricing/risk rules demand"],
        "integration_config": ["select provider from supported list", "enter fields (secrets write-only, encrypted in existing vault)", "server-side test connection", "validate + save version", "activate (approval for payment/critical)", "monitor health; rollback to last good config"],
        "structural": ["requires engineering work: update domain model/API/admin module/tests", "run migrations + regression tests", "deploy through normal release process (ERE)", "customer cannot do this from admin"],
        "deployment_dependent": ["requires engineering/infrastructure change and release approval", "not exposed as a customer setting", "use ERE migration/rollback plan"],
    }[cls]
    return {
        "ok": True, "domain": "CSAE", "change": clip(text, 300), "category": category, "change_class": cls, "label": CHANGE_LABELS[cls],
        "deploy_required": deploy, "code_change_required": deploy, "admin_setting_possible": not deploy and cls != "structural",
        "requires_approval": cls in {"integration_config", "business_config"} and bool(re.search(r"(?i)(payment|gateway|refund|price|discount|plan|tax|role|permission|درگاه|قیمت|تخفیف|نقش|دسترسی)", low)) or cls == "structural",
        "risk": "critical" if re.search(r"(?i)(payment|gateway|secret|api key|credential|درگاه|کلید|رمز)", low) else ("high" if cls in {"integration_config", "structural", "deployment_dependent"} else ("medium" if cls == "business_config" else "low")),
        "lifecycle": lifecycle, "requires_connection_test": cls == "integration_config",
        "secret_handling": "Secrets must be encrypted at rest, write-only via API, masked in UI, excluded from logs/exports/AI context, rotatable/revocable, and tested server-side." if cls == "integration_config" else "No new secret handling required.",
        "supported_by_admin": not deploy and cls != "structural",
        "honesty_rule": "Never promise a customer can change something in the admin panel when the underlying application does not support it; structural/deployment changes stay developer-owned.",
    }


def verify_admin_implementation(project_path: str | Path, request: str = "") -> dict[str, Any]:
    project = Path(project_path).expanduser().resolve()
    cmap = build_admin_capability_map(project, request)
    ev = cmap["project_evidence"]
    checks = [
        {"check": "admin_surface_detected", "status": "passed" if ev["admin_files"] or ev["admin_routes"] else "not_implemented", "evidence": f"{ev['admin_files_count']} admin files, {ev['admin_route_count']} admin routes"},
        {"check": "backend_auth_guard_patterns", "status": "passed" if ev["auth_guard_files_count"] else "unverified", "evidence": f"{ev['auth_guard_files_count']} files contain auth/permission guard patterns; runtime 401/403 tests not executed"},
        {"check": "audit_log_detected", "status": "passed" if ev["audit_log_files"] else "missing", "evidence": ", ".join(ev["audit_log_files"][:5]) or "no audit log implementation detected"},
        {"check": "secret_masking_static", "status": "failed" if ev["potential_secret_exposures"] else ("passed" if ev["has_any_admin_implementation"] else "unverified"), "evidence": "; ".join(ev["potential_secret_exposures"][:4]) or "no obvious secret field exposure pattern found (static heuristic only)"},
        {"check": "admin_tests_detected", "status": "passed" if ev["admin_tests_count"] else "missing", "evidence": f"{ev['admin_tests_count']} admin-related test files"},
        {"check": "runtime_admin_e2e", "status": "not_run", "evidence": "CSAE static command never executes the app; run real admin E2E (role allowed/denied, publish/rollback, integration test, masked secrets) before claiming verified."},
    ]
    passed = [c["check"] for c in checks if c["status"] == "passed"]
    return {
        "ok": True, "domain": "CSAE", "project": str(project), "generated_at": now(), "checks": checks,
        "verification_level": "static_evidence_only", "passed_checks": passed,
        "operations_verified": 0, "operations_implemented_in_code": sum(1 for o in cmap["operations"] if o["status"] in {"implemented_in_code", "tested_static_evidence"}),
        "rule": "A capability is 'verified' only after executed admin tests/E2E and runtime authorization/secret-masking evidence. Plan/UI presence is never verification.",
        "required_runtime_checks": ["unauthorized role gets 403 on protected admin endpoints and secrets never appear in response", "content draft -> preview -> publish -> rollback works", "price/hours update takes effect at runtime", "payment/SMS provider test fails safely and succeeds with valid sandbox creds", "secret masked in GET and omitted from logs/exports", "audit log records actor/action/before-after for sensitive operations"],
    }


def planner_advice(project_path: str | Path, request: str, *, scanned: dict[str, Any] | None = None) -> dict[str, Any]:
    text = str(request or "").lower()
    keywords = ["admin", "panel", "dashboard", "cms", "self-service", "manage content", "management", "settings", "payment gateway", "sms", "store", "shop", "ecommerce", "restaurant", "menu", "saas", "subscription", "deliver", "handoff", "client", "customer", "پنل مدیریت", "پنل ادمین", "مدیریت محتوا", "فروشگاه", "رستوران", "سایت شرکتی", "مشتری", "تحویل", "درگاه", "پیامک", "تنظیمات", "مدیریت"]
    hits = [k for k in keywords if k in text]
    commercial = bool(re.search(r"(?i)(website|web app|store|shop|restaurant|saas|platform|portal|landing|product|app|application|سایت|وب اپ|فروشگاه|رستوران|اپلیکیشن|محصول|پلتفرم|پنل)", text))
    adminish = any(k in text for k in ("admin", "panel", "dashboard", "cms", "self-service", "manage", "settings", "پنل", "مدیریت", "تنظیمات"))
    if hits:
        apply = True
    elif commercial and not re.search(r"(?i)(internal algorithm|refactor internal|unit test only|library only|cli tool|microservice only|میکروسرویس)", text):
        apply = True
    else:
        apply = False
    depth = "light" if apply and not adminish and not commercial else ("deep" if apply and (commercial or adminish) else "not_needed")
    if apply and not hits:
        hits = ["commercial_product_request"]
    return {
        "available": True, "domain": "CSAE", "apply": apply, "depth": depth, "triggers": hits if apply else [],
        "principle": "Client Independence by Design — derive the admin architecture from the product's domain model; never generate one generic admin template.",
        "route_card": "19_client_self_service_admin_experience/CONTEXT.md",
        "command": "neuroforge csae run --project <path> --request <request> --json",
        "design_questions": ["What will the customer need to change after delivery?", "Which operations must not depend on the developer?", "Which settings belong in admin?", "What roles/permissions are required?", "Which changes require approval or deployment?", "Which settings are dangerous and must be restricted?"],
        "when_not": "Pure libraries, internal algorithm refactors or CLI-only utilities with no customer-operated product surface.",
        "policy": "Design/audit only: no admin code generation, no connection execution, no secret changes, no claim of verification without executed tests.",
    }


def run_csae(project_path: str | Path, request: str = "", *, mode: str = "run", change: str = "", output_dir: str | Path | None = None) -> dict[str, Any]:
    project = Path(project_path).expanduser().resolve()
    if not project.is_dir():
        raise FileNotFoundError(f"Project directory not found: {project}")
    mode = mode if mode in CSAE_MODES else "run"
    out_dir = Path(output_dir).expanduser().resolve() if output_dir else safe_project_state_path(project, "csae")
    if mode == "classify":
        payload = classify_change(change or request, detect_category(request, [])["category"])
        payload["mode"] = mode
        return payload
    cmap = build_admin_capability_map(project, request)
    if mode == "map":
        return {**cmap, "mode": mode}
    if mode == "config":
        return {"ok": True, "domain": "CSAE", "mode": mode, "product_category": cmap["product_context"]["category"], "configuration_schema": cmap["configuration_schema"], "integrations": cmap["integrations"], "secret_policy": {"never_return_secret_values": True, "write_only": True, "masked_indicator": True, "excluded_from_logs_exports_ai_context": True, "encrypted_at_rest": True}}
    if mode == "roles":
        return {"ok": True, "domain": "CSAE", "mode": mode, "roles_permissions": cmap["roles_permissions"], "sensitive_operations": cmap["sensitive_operations"]}
    independence = assess_independence(project, request)
    verification = verify_admin_implementation(project, request)
    if mode == "independence":
        return {**independence, "mode": mode}
    if mode == "verify":
        return {**verification, "mode": mode}
    # full run + artifacts
    out_dir.mkdir(parents=True, exist_ok=True)
    write_json(out_dir / "ADMIN_CAPABILITY_MAP.json", cmap)
    write_json(out_dir / "CLIENT_INDEPENDENCE_ASSESSMENT.json", independence)
    write_json(out_dir / "ADMIN_VERIFICATION_REPORT.json", verification)
    write_json(out_dir / "ROLE_PERMISSION_MATRIX.json", cmap["roles_permissions"])
    write_json(out_dir / "CONFIGURATION_SCHEMA.json", {"product_category": cmap["product_context"]["category"], "fields": cmap["configuration_schema"], "integrations": cmap["integrations"]})
    md = ["# Admin Capability Map (CSAE)", "", f"- Project: `{project}`", f"- Product category: **{cmap['product_context']['category']}** ({cmap['domain_label']}) · confidence {cmap['product_context']['confidence']}", f"- Generated: {cmap['generated_at']}", "", "> " + cmap["philosophy"], "", "## Admin modules (derived from this domain — no generic template)", ""]
    for m in cmap["admin_modules"]:
        md.append(f"### {m['title']} (`{m['id']}`) · entities: {', '.join(m['entities'])} · risk: {m['highest_risk']}")
        md += [f"- {op['label']} — {op['independence']} · {op['change_class']} · status: {op['status']}" for op in cmap["operations"] if op["module"] == m["id"]]
        md.append("")
    md += ["## Not applicable for this product (excluded to avoid a fixed template)", "", "- " + (", ".join(cmap["excluded_modules"]) or "—"), "", "## Roles & permissions", ""]
    md += [f"- **{r['title']}** (`{r['name']}`): {r['description']} — permissions: {', '.join(r['permissions'])}" for r in cmap["roles_permissions"]["roles"]]
    md += ["", "## Client Independence", "", f"- Current: **{independence['client_independence']['current_percent']}%** · Target (after implementing recommended admin capabilities): **{independence['client_independence']['target_percent']}%**", f"- Model: {independence['client_independence']['weight_model']}", "", "### Highest-impact missing capabilities", ""]
    md += [f"- {m['operation_id']} · {m['label']} (+{round(m['gain_if_implemented'] * 100, 1)} pts if implemented)" for m in independence["missing_capabilities_by_impact"][:8]]
    md += ["", "## Still developer-owned (by design)", ""] + [f"- {x}" for x in independence["still_requires_developer"]]
    md += ["", "## Limitations", ""] + [f"- {x}" for x in cmap["limitations"]] + [f"- Verification level: **{verification['verification_level']}** — {verification['rule']}", ""]
    safe_neuroforge_path(out_dir / "ADMIN_CAPABILITY_MAP.md").write_text("\n".join(md), encoding="utf-8")
    safe_neuroforge_path(out_dir / "CLIENT_INDEPENDENCE_ASSESSMENT.md").write_text("# Client Independence Assessment\n\n" + "\n".join(md[md.index("## Client Independence"):]), encoding="utf-8")
    safe_neuroforge_path(out_dir / "ADMIN_VERIFICATION_REPORT.md").write_text("# Admin Verification Report (static)\n\n- Verification level: **static_evidence_only**\n\n" + "\n".join(f"- **{c['check']}**: {c['status']} — {c['evidence']}" for c in verification["checks"]) + "\n\n## Required runtime checks before claiming verified\n\n" + "\n".join(f"- {x}" for x in verification["required_runtime_checks"]) + "\n", encoding="utf-8")
    artifacts = {"directory": str(out_dir), "map_md": str(out_dir / "ADMIN_CAPABILITY_MAP.md"), "map_json": str(out_dir / "ADMIN_CAPABILITY_MAP.json"), "config_schema_json": str(out_dir / "CONFIGURATION_SCHEMA.json"), "roles_json": str(out_dir / "ROLE_PERMISSION_MATRIX.json"), "independence_json": str(out_dir / "CLIENT_INDEPENDENCE_ASSESSMENT.json"), "verification_md": str(out_dir / "ADMIN_VERIFICATION_REPORT.md")}
    return {"ok": True, "domain": "CSAE", "mode": "run", "project": str(project), "generated_at": now(), "product_context": cmap["product_context"], "domain_label": cmap["domain_label"], "admin_modules": [{"id": m["id"], "title": m["title"], "entities": m["entities"], "highest_risk": m["highest_risk"]} for m in cmap["admin_modules"]], "excluded_modules": cmap["excluded_modules"], "total_operations": len(cmap["operations"]), "roles": [r["name"] for r in cmap["roles_permissions"]["roles"]], "client_independence": independence["client_independence"], "missing_capabilities_by_impact": independence["missing_capabilities_by_impact"][:8], "verification": {"verification_level": verification["verification_level"], "passed_checks": verification["passed_checks"], "operations_verified": verification["operations_verified"]}, "artifacts": artifacts, "source_modified": False, "limitations": cmap["limitations"]}


__all__ = ["CATEGORY_KEYWORDS", "CHANGE_CLASSES", "CSAE_MODES", "INDEPENDENCE_LEVELS", "ROLE_DEFS", "assess_independence", "build_admin_capability_map", "classify_change", "detect_category", "planner_advice", "run_csae", "verify_admin_implementation"]
