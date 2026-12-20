"""WhatsApp Business API Integration Adapter (Architecture Stub — INACTIVE).

IMPORTANT: This adapter does NOT send live WhatsApp messages unless valid
WHATSAPP_API_TOKEN and WHATSAPP_PHONE_NUMBER_ID credentials are configured
and verified externally.
"""

import os
from typing import Any


def get_whatsapp_status() -> dict[str, Any]:
    token_set = bool(os.getenv("WHATSAPP_API_TOKEN", "").strip())
    phone_id_set = bool(os.getenv("WHATSAPP_PHONE_NUMBER_ID", "").strip())
    enabled = os.getenv("WHATSAPP_INTEGRATION_ENABLED", "false").lower() == "true"
    configured = token_set and phone_id_set
    return {
        "enabled": enabled and configured,
        "configured": configured,
        "credentials_present": {"api_token": token_set, "phone_number_id": phone_id_set},
        "notice": (
            "التكامل غير مفعّل بعد — يتطلب بيانات اعتماد WhatsApp Business API رسمية واختبار إرسال فعلي."
            if not (enabled and configured)
            else "بيانات الاعتماد مهيأة؛ يلزم تنفيذ اختبار إرسال فعلي للتأكد من الجاهزية."
        ),
    }


def queue_whatsapp_notification(to_phone: str, template_name: str, params: list[str]) -> dict[str, Any]:
    status = get_whatsapp_status()
    if not status["enabled"]:
        return {"sent": False, "reason": "integration_not_configured", "notice": status["notice"]}
    # Intentionally no fake success response: real HTTP dispatch requires verified Meta Graph API credentials.
    return {"sent": False, "reason": "dispatch_not_activated", "to": to_phone, "template": template_name}
