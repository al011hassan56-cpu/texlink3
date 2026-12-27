"""TEXLINK — Real Resend Transactional Email Acceptance Test.

Reads credentials strictly from environment variables (never prints keys or secrets):
  - RESEND_API_KEY
  - EMAIL_FROM (must be on a verified domain with SPF/DKIM/DMARC)
  - TEST_EMAIL_TO (or TEXLINK_ADMIN_ALERT_EMAIL)

Tests:
  1. Honest provider configuration check
  2. Invalid recipient error handling
  3. Real transactional test send to authorized recipient (returns message_id)
  4. Duplicate-send prevention (dedupe window)
"""

from __future__ import annotations

import os
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.services import email_service  # noqa: E402


def main() -> int:
    missing = [k for k in ("RESEND_API_KEY", "EMAIL_FROM") if not (os.getenv(k) or "").strip()]
    recipient = (os.getenv("TEST_EMAIL_TO") or os.getenv("TEXLINK_ADMIN_ALERT_EMAIL") or "").strip()
    if not recipient:
        missing.append("TEST_EMAIL_TO (or TEXLINK_ADMIN_ALERT_EMAIL)")
    if missing:
        print(f"BLOCKED: Missing Resend environment variables: {', '.join(missing)}")
        return 2

    st = email_service.get_email_status()
    print(f"Email status: {st}")
    if st.get("provider") != "resend" or not st.get("configured"):
        print("FAIL: Resend is not configured as the active email provider")
        return 1

    # 1. Invalid recipient handling
    bad = email_service.send_email("not-an-email", "Bad", "<p>x</p>", "x")
    if bad.get("sent") is not False:
        print("FAIL [1/3] Invalid recipient should fail safely")
        return 1
    print("OK [1/3] Invalid recipient rejected safely")

    # 2. Real send
    idem = f"acceptance-{uuid.uuid4().hex[:12]}"
    res = email_service.send_email(
        recipient,
        "TEXLINK Production Acceptance Test",
        "<div dir='rtl'><h3>اختبار قبول خدمة البريد — TEXLINK</h3><p>تم الإرسال بنجاح عبر Resend.</p></div>",
        f"TEXLINK Production Acceptance Test ({idem})",
        idempotency_key=idem,
    )
    if not res.get("sent"):
        print(f"FAIL [2/3] Real send failed: provider={res.get('provider')}, error={res.get('error')}")
        return 1
    print(f"OK [2/3] Real email accepted by Resend (id_present={bool(res.get('message_id'))})")

    # 3. Dedupe check
    dup = email_service.send_email(
        recipient,
        "TEXLINK Production Acceptance Test",
        "<div dir='rtl'><p>dup</p></div>",
        "dup",
        idempotency_key=idem,
    )
    if not dup.get("deduplicated"):
        print("FAIL [3/3] Duplicate send was not deduplicated")
        return 1
    print("OK [3/3] Duplicate send blocked cleanly within dedupe window")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
