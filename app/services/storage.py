"""TEXLINK Persistent Object Storage Service.

Supports real cloud object storage via environment variables ONLY (zero mocks):
  1. Supabase Storage (SUPABASE_URL + SUPABASE_SERVICE_ROLE_KEY + SUPABASE_STORAGE_BUCKET)
  2. S3-Compatible (Cloudflare R2 / AWS S3): S3_ENDPOINT_URL, S3_BUCKET, S3_ACCESS_KEY_ID, S3_SECRET_ACCESS_KEY, S3_REGION
  3. Local filesystem fallback (settings.UPLOAD_DIR) for local dev/testing (flagged ephemeral on Vercel)

Includes real AWS SigV4 presigned GET URL generation for private Cloudflare R2 / S3 buckets
and signed URL support for Supabase Storage. Never exposes bucket credentials or public URLs.
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import os
from datetime import datetime, timezone
from urllib.parse import quote, urlencode, urlparse

import httpx

from app.config import settings

logger = logging.getLogger("texlink.storage")


def get_storage_status() -> dict:
    if os.getenv("SUPABASE_URL") and os.getenv("SUPABASE_SERVICE_ROLE_KEY"):
        return {
            "provider": "supabase_storage",
            "persistent": True,
            "bucket": (os.getenv("SUPABASE_STORAGE_BUCKET") or "texlink-private").strip(),
        }
    if all(os.getenv(k) for k in ("S3_ENDPOINT_URL", "S3_BUCKET", "S3_ACCESS_KEY_ID", "S3_SECRET_ACCESS_KEY")):
        endpoint = (os.getenv("S3_ENDPOINT_URL") or "").lower()
        provider = "cloudflare_r2" if "r2.cloudflarestorage.com" in endpoint else "s3_compatible"
        return {
            "provider": provider,
            "persistent": True,
            "bucket": (os.getenv("S3_BUCKET") or "").strip(),
        }
    is_ephemeral = str(settings.UPLOAD_DIR).startswith("/tmp") or os.getenv("VERCEL") == "1"
    return {"provider": "local_filesystem", "persistent": not is_ephemeral}


def _supabase_cfg() -> tuple[str, str, str] | None:
    url = (os.getenv("SUPABASE_URL") or "").rstrip("/")
    key = (os.getenv("SUPABASE_SERVICE_ROLE_KEY") or "").strip()
    bucket = (os.getenv("SUPABASE_STORAGE_BUCKET") or "texlink-private").strip()
    if url and key:
        return url, key, bucket
    return None


def _s3_cfg() -> dict | None:
    endpoint = (os.getenv("S3_ENDPOINT_URL") or "").rstrip("/")
    bucket = (os.getenv("S3_BUCKET") or "").strip()
    ak = (os.getenv("S3_ACCESS_KEY_ID") or "").strip()
    sk = (os.getenv("S3_SECRET_ACCESS_KEY") or "").strip()
    region = (os.getenv("S3_REGION") or "auto").strip()
    if endpoint and bucket and ak and sk:
        return {"endpoint": endpoint, "bucket": bucket, "ak": ak, "sk": sk, "region": region}
    return None


def _hmac_sha256(key: bytes, msg: str) -> bytes:
    return hmac.new(key, msg.encode("utf-8"), hashlib.sha256).digest()


def _sigv4_signing_key(secret_key: str, date_stamp: str, region: str, service: str = "s3") -> bytes:
    k_date = _hmac_sha256(("AWS4" + secret_key).encode("utf-8"), date_stamp)
    k_region = _hmac_sha256(k_date, region)
    k_service = _hmac_sha256(k_region, service)
    return _hmac_sha256(k_service, "aws4_request")


def _s3_signed_headers(cfg: dict, method: str, key: str, payload: bytes = b"", content_type: str = "") -> tuple[str, dict[str, str]]:
    now = datetime.now(timezone.utc)
    amz_date = now.strftime("%Y%m%dT%H%M%SZ")
    date_stamp = now.strftime("%Y%m%d")
    parsed = urlparse(cfg["endpoint"])
    host = parsed.netloc
    encoded_key = quote(key.lstrip("/"), safe="/-_.~")
    canonical_uri = f"/{cfg['bucket']}/{encoded_key}"
    url = f"{cfg['endpoint']}{canonical_uri}"
    payload_hash = hashlib.sha256(payload).hexdigest()

    headers: dict[str, str] = {
        "host": host,
        "x-amz-content-sha256": payload_hash,
        "x-amz-date": amz_date,
    }
    if content_type:
        headers["content-type"] = content_type

    sorted_names = sorted(headers.keys())
    canonical_headers = "".join(f"{k}:{headers[k]}\n" for k in sorted_names)
    signed_headers = ";".join(sorted_names)
    canonical_req = "\n".join([method, canonical_uri, "", canonical_headers, signed_headers, payload_hash])
    scope = f"{date_stamp}/{cfg['region']}/s3/aws4_request"
    string_to_sign = "\n".join(["AWS4-HMAC-SHA256", amz_date, scope, hashlib.sha256(canonical_req.encode("utf-8")).hexdigest()])

    k_signing = _sigv4_signing_key(cfg["sk"], date_stamp, cfg["region"], "s3")
    sig = hmac.new(k_signing, string_to_sign.encode("utf-8"), hashlib.sha256).hexdigest()

    auth = f"AWS4-HMAC-SHA256 Credential={cfg['ak']}/{scope}, SignedHeaders={signed_headers}, Signature={sig}"
    req_headers = {k: v for k, v in headers.items() if k != "host"}
    req_headers["Authorization"] = auth
    return url, req_headers


def build_s3_presigned_get_url(cfg: dict, key: str, expires_in: int = 120, now: datetime | None = None) -> str:
    """Generate an AWS SigV4 presigned GET URL for private Cloudflare R2 / S3 objects."""
    ttl = max(30, min(int(expires_in), 3600))
    ts = now or datetime.now(timezone.utc)
    amz_date = ts.strftime("%Y%m%dT%H%M%SZ")
    date_stamp = ts.strftime("%Y%m%d")
    parsed = urlparse(cfg["endpoint"])
    host = parsed.netloc
    encoded_key = quote(key.lstrip("/"), safe="/-_.~")
    canonical_uri = f"/{cfg['bucket']}/{encoded_key}"
    scope = f"{date_stamp}/{cfg['region']}/s3/aws4_request"

    query_params = [
        ("X-Amz-Algorithm", "AWS4-HMAC-SHA256"),
        ("X-Amz-Credential", f"{cfg['ak']}/{scope}"),
        ("X-Amz-Date", amz_date),
        ("X-Amz-Expires", str(ttl)),
        ("X-Amz-SignedHeaders", "host"),
    ]
    canonical_qs = "&".join(f"{quote(k, safe='-_.~')}={quote(v, safe='-_.~')}" for k, v in sorted(query_params))
    canonical_headers = f"host:{host}\n"
    canonical_req = "\n".join(["GET", canonical_uri, canonical_qs, canonical_headers, "host", "UNSIGNED-PAYLOAD"])
    string_to_sign = "\n".join(["AWS4-HMAC-SHA256", amz_date, scope, hashlib.sha256(canonical_req.encode("utf-8")).hexdigest()])

    k_signing = _sigv4_signing_key(cfg["sk"], date_stamp, cfg["region"], "s3")
    sig = hmac.new(k_signing, string_to_sign.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{cfg['endpoint']}{canonical_uri}?{canonical_qs}&X-Amz-Signature={sig}"


def generate_signed_url(key: str, expires_in: int = 120) -> str | None:
    """Return a short-lived signed GET URL for cloud storage, or None when using local fallback."""
    ttl = max(30, min(int(expires_in), 3600))
    sb = _supabase_cfg()
    if sb:
        base_url, service_key, bucket = sb
        sign_url = f"{base_url}/storage/v1/object/sign/{bucket}/{quote(key.lstrip('/'), safe='/-_.~')}"
        try:
            r = httpx.post(
                sign_url,
                json={"expiresIn": ttl},
                headers={"Authorization": f"Bearer {service_key}", "apikey": service_key},
                timeout=10.0,
            )
            if r.status_code == 200:
                signed_path = (r.json() or {}).get("signedURL") or ""
                if signed_path:
                    return f"{base_url}/storage/v1{signed_path}" if signed_path.startswith("/") else signed_path
        except Exception:
            logger.warning("Supabase signed URL generation failed")
        return None

    s3 = _s3_cfg()
    if s3:
        return build_s3_presigned_get_url(s3, key, expires_in=ttl)
    return None


def put_object(key: str, raw: bytes, content_type: str, allow_ephemeral: bool = True) -> str:
    """Persist bytes and return the storage backend identifier used.
    When allow_ephemeral=False in production/Vercel, refuses silent writes to /tmp without cloud storage.
    """
    sb = _supabase_cfg()
    if sb:
        base_url, service_key, bucket = sb
        obj_url = f"{base_url}/storage/v1/object/{bucket}/{quote(key.lstrip('/'), safe='/-_.~')}"
        r = httpx.put(
            obj_url,
            content=raw,
            headers={
                "Authorization": f"Bearer {service_key}",
                "apikey": service_key,
                "Content-Type": content_type,
                "x-upsert": "false",
            },
            timeout=20.0,
        )
        if r.status_code not in (200, 201):
            logger.error("Supabase storage upload failed (%s)", r.status_code)
            raise RuntimeError("تعذر حفظ الملف في وحدة التخزين الدائمة")
        return "supabase_storage"

    s3 = _s3_cfg()
    if s3:
        url, headers = _s3_signed_headers(s3, "PUT", key, raw, content_type)
        r = httpx.put(url, content=raw, headers=headers, timeout=20.0)
        if r.status_code not in (200, 201, 204):
            logger.error("S3/R2 storage upload failed (%s)", r.status_code)
            raise RuntimeError("تعذر حفظ الملف في وحدة التخزين الدائمة")
        return "cloudflare_r2" if "r2.cloudflarestorage.com" in s3["endpoint"].lower() else "s3_compatible"

    # Local filesystem fallback (dev/tests only — guarded for sensitive prod writes)
    is_ephemeral = str(settings.UPLOAD_DIR).startswith("/tmp") or os.getenv("VERCEL") == "1"
    if is_ephemeral and not allow_ephemeral and os.getenv("TEXLINK_ALLOW_EPHEMERAL_UPLOADS", "false").lower() != "true":
        logger.error("Refusing to write private object to ephemeral filesystem on production")
        raise RuntimeError("وحدة التخزين الدائمة (Cloudflare R2) غير مفعلة حالياً")
    upload_dir = settings.UPLOAD_DIR
    upload_dir.mkdir(parents=True, exist_ok=True)
    resolved_dir = upload_dir.resolve()
    dest = (resolved_dir / key).resolve()
    if resolved_dir not in dest.parents:
        raise ValueError("Invalid storage key")
    dest.write_bytes(raw)
    return "local_filesystem"


def get_object_bytes(key: str) -> bytes | None:
    """Fetch persisted bytes from configured backend; returns None if missing."""
    sb = _supabase_cfg()
    if sb:
        base_url, service_key, bucket = sb
        obj_url = f"{base_url}/storage/v1/object/authenticated/{bucket}/{quote(key.lstrip('/'), safe='/-_.~')}"
        r = httpx.get(
            obj_url,
            headers={"Authorization": f"Bearer {service_key}", "apikey": service_key},
            timeout=20.0,
        )
        return r.content if r.status_code == 200 else None

    s3 = _s3_cfg()
    if s3:
        url, headers = _s3_signed_headers(s3, "GET", key)
        r = httpx.get(url, headers=headers, timeout=20.0)
        return r.content if r.status_code == 200 else None

    upload_dir = settings.UPLOAD_DIR
    if not upload_dir.exists():
        return None
    resolved_dir = upload_dir.resolve()
    path = (resolved_dir / key).resolve()
    if resolved_dir not in path.parents or not path.is_file():
        return None
    return path.read_bytes()


def delete_object(key: str) -> None:
    """Best-effort delete across configured storage backend."""
    sb = _supabase_cfg()
    if sb:
        base_url, service_key, bucket = sb
        obj_url = f"{base_url}/storage/v1/object/{bucket}/{quote(key.lstrip('/'), safe='/-_.~')}"
        try:
            httpx.delete(obj_url, headers={"Authorization": f"Bearer {service_key}", "apikey": service_key}, timeout=15.0)
        except Exception:
            pass
        return

    s3 = _s3_cfg()
    if s3:
        try:
            url, headers = _s3_signed_headers(s3, "DELETE", key)
            httpx.delete(url, headers=headers, timeout=15.0)
        except Exception:
            pass
        return

    try:
        resolved_dir = settings.UPLOAD_DIR.resolve()
        path = (resolved_dir / key).resolve()
        if resolved_dir in path.parents and path.is_file():
            path.unlink()
    except OSError:
        pass
