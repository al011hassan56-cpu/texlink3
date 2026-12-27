"""TEXLINK Transactional Email Service (Resend API / Standard SMTP).

Honest behavior:
- Never fakes delivery when no provider is configured (returns sent=False, provider='unconfigured').
- Never logs tokens, passwords, recipient PII, or API keys.
- Bounded retry policy (up to 2 retries) on transient 429/5xx or network errors for Resend.
- Supports Resend (RESEND_API_KEY + EMAIL_FROM) or SMTP (SMTP_HOST, SMTP_PORT, SMTP_USERNAME, SMTP_PASSWORD, EMAIL_FROM).
"""

from __future__ import annotations

import logging
import os
import smtplib
import time
from email.message import EmailMessage
from html import escape as _html_esc

import httpx

logger = logging.getLogger("texlink.email")

_RETRYABLE_STATUSES = {429, 500, 502, 503, 504}
_RECENT_SENT: dict[str, float] = {}
_DEDUPE_TTL_SEC = 60.0


def _dedupe_key(recipient: str, subject: str, text_body: str, explicit_key: str = "") -> str:
    import hashlib
    if explicit_key:
        return f"k:{explicit_key}"
    raw = f"{recipient.lower()}|{subject}|{text_body[:200]}"
    return "h:" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


def _check_and_prune_dedupe(key: str) -> bool:
    now = time.monotonic()
    expired = [k for k, ts in _RECENT_SENT.items() if (now - ts) > _DEDUPE_TTL_SEC]
    for k in expired:
        _RECENT_SENT.pop(k, None)
    return key in _RECENT_SENT


def get_email_status() -> dict:
    if os.getenv("RESEND_API_KEY") and os.getenv("EMAIL_FROM"):
        return {"provider": "resend", "configured": True}
    if os.getenv("SMTP_HOST") and os.getenv("EMAIL_FROM"):
        return {"provider": "smtp", "configured": True}
    return {"provider": "unconfigured", "configured": False}


def send_email(
    to_email: str,
    subject: str,
    html_body: str,
    text_body: str,
    max_retries: int = 2,
    idempotency_key: str = "",
) -> dict:
    recipient = (to_email or "").strip()
    if not recipient or "@" not in recipient:
        return {"sent": False, "provider": "invalid_recipient"}

    dkey = _dedupe_key(recipient, subject, text_body, idempotency_key)
    if _check_and_prune_dedupe(dkey):
        logger.info("Skipping duplicate email send within dedupe window")
        return {"sent": True, "provider": "deduplicated", "deduplicated": True}

    sender = (os.getenv("EMAIL_FROM") or "").strip()
    resend_key = (os.getenv("RESEND_API_KEY") or "").strip()
    if resend_key and sender:
        last_err = "unknown"
        attempts = max(1, min(int(max_retries) + 1, 3))
        for attempt in range(attempts):
            try:
                r = httpx.post(
                    "https://api.resend.com/emails",
                    headers={"Authorization": f"Bearer {resend_key}", "Content-Type": "application/json"},
                    json={"from": sender, "to": [recipient], "subject": subject, "html": html_body, "text": text_body},
                    timeout=15.0,
                )
                if r.status_code in (200, 201, 202):
                    msg_id = ""
                    try:
                        msg_id = str((r.json() or {}).get("id") or "")
                    except Exception:
                        msg_id = ""
                    logger.info("Resend email accepted (status=%s, id_present=%s)", r.status_code, bool(msg_id))
                    _RECENT_SENT[dkey] = time.monotonic()
                    out = {"sent": True, "provider": "resend"}
                    if msg_id:
                        out["message_id"] = msg_id
                    return out
                last_err = f"http_{r.status_code}"
                logger.warning("Resend email delivery failed (status=%s, attempt=%s/%s)", r.status_code, attempt + 1, attempts)
                if r.status_code not in _RETRYABLE_STATUSES:
                    break
            except Exception:
                last_err = "network_error"
                logger.warning("Resend email delivery raised network error (attempt=%s/%s)", attempt + 1, attempts)
            if attempt + 1 < attempts:
                time.sleep(0.25 * (attempt + 1))
        return {"sent": False, "provider": "resend", "error": last_err}

    smtp_host = (os.getenv("SMTP_HOST") or "").strip()
    if smtp_host and sender:
        smtp_port = int(os.getenv("SMTP_PORT", "587"))
        smtp_user = (os.getenv("SMTP_USERNAME") or "").strip()
        smtp_pass = os.getenv("SMTP_PASSWORD") or ""
        use_ssl = os.getenv("SMTP_SSL", "false").lower() == "true" or smtp_port == 465
        msg = EmailMessage()
        msg["From"] = sender
        msg["To"] = recipient
        msg["Subject"] = subject
        msg.set_content(text_body)
        msg.add_alternative(html_body, subtype="html")
        try:
            if use_ssl:
                with smtplib.SMTP_SSL(smtp_host, smtp_port, timeout=15) as srv:
                    if smtp_user and smtp_pass:
                        srv.login(smtp_user, smtp_pass)
                    srv.send_message(msg)
            else:
                with smtplib.SMTP(smtp_host, smtp_port, timeout=15) as srv:
                    srv.starttls()
                    if smtp_user and smtp_pass:
                        srv.login(smtp_user, smtp_pass)
                    srv.send_message(msg)
            logger.info("SMTP email accepted")
            _RECENT_SENT[dkey] = time.monotonic()
            return {"sent": True, "provider": "smtp"}
        except Exception:
            logger.warning("SMTP email delivery failed")
            return {"sent": False, "provider": "smtp", "error": "smtp_error"}

    return {"sent": False, "provider": "unconfigured"}


def send_verification_email(to_email: str, full_name: str, verify_url: str, token: str) -> dict:
    subject = "تفعيل حسابك في TEXLINK"
    text = f"مرحباً {full_name},\n\nلتفعيل بريدك الإلكتروني في TEXLINK استخدم الرمز أو الرابط التالي:\n{verify_url}\nالرمز: {token}\n"
    html = (
        f'<div dir="rtl" style="font-family:sans-serif;line-height:1.8;">'
        f"<h2>مرحباً {_html_esc(full_name)}</h2>"
        f"<p>شكراً لانضمامك إلى TEXLINK. لتفعيل بريدك الإلكتروني اضغط على الرابط أدناه:</p>"
        f'<p><a href="{_html_esc(verify_url, quote=True)}" style="background:#10B981;color:#fff;padding:10px 18px;border-radius:8px;text-decoration:none;">تفعيل البريد الإلكتروني</a></p>'
        f"<p style='font-size:12px;color:#64748B;'>أو استخدم الرمز يدوياً: <code>{_html_esc(token)}</code></p></div>"
    )
    return send_email(to_email, subject, html, text)


def send_password_reset_email(to_email: str, token: str, app_url: str) -> dict:
    subject = "استعادة كلمة المرور — TEXLINK"
    text = f"تم طلب استعادة كلمة المرور لحسابك في TEXLINK.\n\nرمز الاستعادة (صالح لمدة ساعتين): {token}\nالرابط: {app_url}\n\nإذا لم تطلب ذلك، يمكنك تجاهل هذه الرسالة."
    html = (
        f'<div dir="rtl" style="font-family:sans-serif;line-height:1.8;">'
        f"<h2>استعادة كلمة المرور — TEXLINK</h2>"
        f"<p>رمز الاستعادة (صالح لمدة ساعتين):</p>"
        f"<p style='font-size:18px;font-weight:bold;background:#F1F5F9;padding:10px 14px;border-radius:8px;'><code>{_html_esc(token)}</code></p>"
        f"<p>أو افتح <a href='{_html_esc(app_url, quote=True)}'>TEXLINK</a> واختر «نسيت كلمة المرور» لإدخال الرمز.</p>"
        f"<p style='font-size:12px;color:#64748B;'>إذا لم تطلب ذلك، تجاهل هذه الرسالة بأمان.</p></div>"
    )
    return send_email(to_email, subject, html, text)


def send_invitation_email(to_email: str, inviter_name: str, org_name: str, invite_url: str) -> dict:
    subject = f"دعوة للانضمام إلى {org_name or 'TEXLINK'}"
    text = f"دعاك {inviter_name} للانضمام إلى {org_name or 'منصة TEXLINK'}.\n\nاقبل الدعوة عبر الرابط:\n{invite_url}\n"
    html = (
        f'<div dir="rtl" style="font-family:sans-serif;line-height:1.8;">'
        f"<h2>دعوة للانضمام إلى {_html_esc(org_name or 'TEXLINK')}</h2>"
        f"<p>قام <strong>{_html_esc(inviter_name)}</strong> بدعوتك للانضمام إلى الشبكة المهنية لصناعة الملابس والمنسوجات.</p>"
        f'<p><a href="{_html_esc(invite_url, quote=True)}" style="background:#10B981;color:#fff;padding:10px 18px;border-radius:8px;text-decoration:none;">قبول الدعوة</a></p>'
        f"</div>"
    )
    return send_email(to_email, subject, html, text)


def send_order_status_update_email(to_email: str, order_number: str, new_status: str, app_url: str = "https://texlink3.vercel.app") -> dict:
    subject = f"تحديث حالة الطلب ({order_number}) — TEXLINK"
    text = f"تم تحديث حالة طلبك رقم {order_number} إلى: {new_status}\n\nلمتابعة التفاصيل افتح: {app_url}\n"
    html = (
        f'<div dir="rtl" style="font-family:sans-serif;line-height:1.8;">'
        f"<h3>تحديث حالة الطلب: {_html_esc(order_number)}</h3>"
        f"<p>الحالة الجديدة: <strong>{_html_esc(new_status)}</strong></p>"
        f'<p><a href="{_html_esc(app_url, quote=True)}" style="background:#10B981;color:#fff;padding:10px 18px;border-radius:8px;text-decoration:none;">عرض الطلب في TEXLINK</a></p>'
        f"</div>"
    )
    return send_email(to_email, subject, html, text, idempotency_key=f"ord:{order_number}:{new_status}")


def send_admin_order_alert(admin_email: str, req_number: str, product_type: str, quantity: float, delivery_date: str) -> dict:
    if not admin_email:
        return {"sent": False, "provider": "unconfigured"}
    subject = f"طلب تصنيع جديد ({req_number}) — TEXLINK"
    text = f"وصل طلب تصنيع جديد.\nالرقم: {req_number}\nنوع القطعة: {product_type}\nالكمية: {quantity:g}\nالتسليم: {delivery_date}\n\nراجع التفاصيل ورقم واتساب العميل من لوحة الإدارة الآمنة."
    html = (
        f'<div dir="rtl" style="font-family:sans-serif;line-height:1.8;">'
        f"<h3>طلب تصنيع جديد: {_html_esc(req_number)}</h3>"
        f"<p><strong>نوع القطعة:</strong> {_html_esc(product_type)}<br/><strong>الكمية:</strong> {quantity:g}<br/><strong>التسليم المطلوب:</strong> {_html_esc(delivery_date)}</p>"
        f"<p style='font-size:12px;color:#64748B;'>لأسباب أمنية، لا يُرسل رقم واتساب العميل عبر البريد. افتح لوحة الإدارة لعرضه.</p></div>"
    )
    return send_email(admin_email, subject, html, text)
