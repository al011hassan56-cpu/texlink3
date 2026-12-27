"""TEXLINK — Real Cloudflare R2 (Private Bucket) Acceptance Test.

Reads credentials strictly from environment variables (never prints keys or secrets):
  - S3_ENDPOINT_URL
  - S3_BUCKET (expected: texlink-private)
  - S3_ACCESS_KEY_ID
  - S3_SECRET_ACCESS_KEY
  - S3_REGION (default: auto)

Tests:
  1. Upload test object
  2. Download byte-exact match
  3. Presigned GET URL returns 200 with exact bytes
  4. Unsigned public GET is BLOCKED (must return 400/401/403/404 — never 200)
  5. Cleanup DELETE removes test object and subsequent GET returns None
"""

from __future__ import annotations

import os
import sys
import uuid
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.services import storage  # noqa: E402


def main() -> int:
    required = ("S3_ENDPOINT_URL", "S3_BUCKET", "S3_ACCESS_KEY_ID", "S3_SECRET_ACCESS_KEY")
    missing = [k for k in required if not (os.getenv(k) or "").strip()]
    if missing:
        print(f"BLOCKED: Missing R2 environment variables: {', '.join(missing)}")
        return 2

    status = storage.get_storage_status()
    print(f"Storage status: {status}")
    if not status.get("persistent"):
        print("FAIL: Storage is not reporting persistent=True")
        return 1

    key = f"_texlink_acceptance/{uuid.uuid4().hex}.txt"
    payload = f"texlink-r2-acceptance-{uuid.uuid4().hex}".encode("utf-8")

    try:
        # 1. Upload
        backend = storage.put_object(key, payload, "text/plain", allow_ephemeral=False)
        print(f"OK [1/5] Upload succeeded via backend={backend}")

        # 2. Byte-exact download
        got = storage.get_object_bytes(key)
        if got != payload:
            print("FAIL [2/5] Downloaded bytes did not match uploaded payload")
            return 1
        print("OK [2/5] Authenticated download matched byte-for-byte")

        # 3. Signed URL download
        signed_url = storage.generate_signed_url(key, expires_in=90)
        if not signed_url:
            print("FAIL [3/5] Presigned URL generation returned None")
            return 1
        r_signed = httpx.get(signed_url, timeout=15.0)
        if r_signed.status_code != 200 or r_signed.content != payload:
            print(f"FAIL [3/5] Presigned URL returned HTTP {r_signed.status_code}")
            return 1
        print("OK [3/5] Presigned GET URL returned HTTP 200 with exact bytes")

        # 4. Unsigned public GET must be blocked
        unsigned_url = signed_url.split("?", 1)[0]
        r_pub = httpx.get(unsigned_url, timeout=15.0)
        if r_pub.status_code == 200:
            print("FAIL [4/5] SECURITY ISSUE: Bucket object is publicly readable (HTTP 200 without signature)!")
            return 1
        print(f"OK [4/5] Unsigned public access blocked (HTTP {r_pub.status_code})")

        return 0
    finally:
        # 5. Always attempt cleanup
        storage.delete_object(key)
        after = storage.get_object_bytes(key)
        if after is None:
            print("OK [5/5] Cleanup DELETE verified (object no longer readable)")
        else:
            print("WARN [5/5] Object still readable after cleanup DELETE")


if __name__ == "__main__":
    raise SystemExit(main())
