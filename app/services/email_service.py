"""TEXLINK Transactional Email Service (Resend API / Standard SMTP).

Honest behavior:
- Never fakes delivery when no provider is configured (returns sent=False, provider='unconfigured').
- Never logs tokens, passwords, or API keys.
- Supports Resend (RESEND_API_KEY + EMAIL_FROM) or SMTP (SMTP_HOST, SMTP_PORT, SMTP_USERNAME, SMTP_PASSWORD, EMAIL_FROM).
"""

from __future__ import annotations

import logging
import os
import smtplib
from email.message import EmailMessage
from html import escape as _html_esc

import httpx

logger = logging.getLogger("texlink.email")


def get_email_status() -> dict:
    if os.getenv("RESEND_API_KEY") and os.getenv("EMAIL_FROM"):
        return {"provider": "resend", "configured": True}
    if os.getenv("SMTP_HOST") and os.getenv("EMAIL_FROM"):
        return {"provider": "smtp", "configured": True}
    return {"provider": "unconfigured", "configured": False}


def send_email(to_email: str, subject: str, html_body: str, text_body: str) -> dict:
    recipient = (to_email or "").strip()
    if not recipient or "@" not in recipient:
        return {"sent": False, "provider": "invalid_recipient"}

    sender = (os.getenv("EMAIL_FROM") or "").strip()
    resend_key = (os.getenv("RESEND_API_KEY") or "").strip()
    if resend_key and sender:
        try:
            r = httpx.post(
                "https://api.resend.com/emails",
                headers={"Authorization": f"Bearer {resend_key}", "Content-Type": "application/json"},
                json={"from": sender, "to": [recipient], "subject": subject, "html": html_body, "text": text_body},
                timeout=15.0,
            )
            if r.status_code in (200, 201, 202):
                return {"sent": True, "provider": "resend"}
            logger.warning("Resend email delivery failed with status %s", r.status_code)
            return {"sent": False, "provider": "resend", "error": f"http_{r.status_code}"}
        except Exception:
            logger.warning("Resend email delivery raised network error")
            return {"sent": False, "provider": "resend", "error": "network_error"}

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
