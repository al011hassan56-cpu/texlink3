import base64
import hashlib
import hmac
import json
import secrets
import time
from typing import Any
from fastapi import Depends, HTTPException, Request, status
from app.config import settings
from app.database import get_db


# --- Password Hashing (PBKDF2-HMAC-SHA256 with random 16-byte salt) ---
def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000)
    return f"pbkdf2_sha256${salt}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        algo, salt, hex_dk = stored_hash.split("$", 2)
        if algo != "pbkdf2_sha256":
            return False
        dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000)
        return hmac.compare_digest(dk.hex(), hex_dk)
    except Exception:
        return False


# --- HMAC-SHA256 Signed JWT-compatible Token ---
def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(data: str) -> bytes:
    padding = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(data + padding)


def create_access_token(user_id: int, platform_role: str, token_version: int = 1) -> str:
    header = _b64url_encode(json.dumps({"alg": "HS256", "typ": "JWT"}).encode("utf-8"))
    now = int(time.time())
    payload_dict = {
        "sub": str(user_id),
        "role": platform_role,
        "tv": int(token_version),
        "iat": now,
        "exp": now + settings.TOKEN_EXPIRE_MINUTES * 60,
    }
    payload = _b64url_encode(json.dumps(payload_dict).encode("utf-8"))
    signing_input = f"{header}.{payload}".encode("ascii")
    sig = hmac.new(settings.SECRET_KEY.encode("utf-8"), signing_input, hashlib.sha256).digest()
    return f"{header}.{payload}.{_b64url_encode(sig)}"


def decode_access_token(token: str) -> dict[str, Any]:
    try:
        parts = token.split(".")
        if len(parts) != 3:
            raise ValueError("Invalid token format")
        header_b64, payload_b64, sig_b64 = parts
        signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
        expected_sig = hmac.new(settings.SECRET_KEY.encode("utf-8"), signing_input, hashlib.sha256).digest()
        actual_sig = _b64url_decode(sig_b64)
        if not hmac.compare_digest(expected_sig, actual_sig):
            raise ValueError("Invalid token signature")
        payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
        if payload.get("exp", 0) < int(time.time()):
            raise ValueError("Token expired")
        return payload
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="جلسة الدخول غير صالحة أو منتهية، يرجى تسجيل الدخول مجدداً",
        ) from exc


def extract_token(request: Request) -> str | None:
    auth_header = request.headers.get("Authorization")
    if auth_header and auth_header.startswith("Bearer "):
        return auth_header.split(" ", 1)[1].strip()
    cookie_token = request.cookies.get("texlink_token")
    if cookie_token:
        return cookie_token
    return None


def _load_user_dict(db, user_id: int) -> dict[str, Any] | None:
    cols = {r["name"] for r in db.execute("PRAGMA table_info(users)").fetchall()}
    ext_parts = []
    for c in ("account_type", "bio", "avatar_url", "governorate", "token_version"):
        if c in cols:
            ext_parts.append(c)
    ext_select = (", " + ", ".join(ext_parts)) if ext_parts else ""
    row = db.execute(
        f"""
        SELECT id, full_name, email, phone, platform_role, is_verified, is_active, active_org_id, created_at{ext_select}
        FROM users WHERE id = ?
        """,
        (user_id,),
    ).fetchone()
    if not row or not row["is_active"]:
        return None
    user = dict(row)
    user.setdefault("account_type", "super_admin" if user["platform_role"] == "admin" else "regular_user")
    user.setdefault("token_version", 1)
    memberships = db.execute(
        """
        SELECT om.org_id, om.role, o.name AS org_name, o.org_type, o.verification_status, o.governorate
        FROM organization_members om
        JOIN organizations o ON o.id = om.org_id
        WHERE om.user_id = ? AND om.status = 'active' AND o.is_active = 1
        ORDER BY om.id ASC
        """,
        (user_id,),
    ).fetchall()
    user["organizations"] = [dict(m) for m in memberships]
    if user["active_org_id"]:
        active = next((m for m in user["organizations"] if m["org_id"] == user["active_org_id"]), None)
        if not active and user["organizations"]:
            user["active_org_id"] = user["organizations"][0]["org_id"]
    elif user["organizations"]:
        user["active_org_id"] = user["organizations"][0]["org_id"]
    user["active_org"] = next(
        (m for m in user["organizations"] if m["org_id"] == user["active_org_id"]),
        None,
    )
    effective_role = (
        "super_admin"
        if user["platform_role"] == "admin" and user["account_type"] in ("super_admin", "regular_user")
        else user["account_type"]
    )
    try:
        perm_rows = db.execute(
            "SELECT permission_code FROM role_permissions WHERE role_code = ?",
            (effective_role,),
        ).fetchall()
        user["permissions"] = sorted({r["permission_code"] for r in perm_rows})
    except Exception:
        user["permissions"] = []
    user["is_master_admin"] = bool(
        (user.get("email") or "").strip().lower() == settings.MASTER_ADMIN_EMAIL
        and (user.get("platform_role") == "admin" or user.get("account_type") == "super_admin")
    )
    return user


def get_current_user(request: Request) -> dict[str, Any]:
    token = extract_token(request)
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="مطلوب تسجيل الدخول للوصول إلى هذه الخدمة",
        )
    payload = decode_access_token(token)
    user_id = int(payload["sub"])
    token_tv = int(payload.get("tv", 1))
    with get_db() as db:
        user = _load_user_dict(db, user_id)
        if not user:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="الحساب غير نشط أو غير موجود")
        if int(user.get("token_version", 1)) != token_tv:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="تم تسجيل الخروج من هذه الجلسة، يرجى تسجيل الدخول مجدداً")
        return user


def optional_current_user(request: Request) -> dict[str, Any] | None:
    token = extract_token(request)
    if not token:
        return None
    try:
        payload = decode_access_token(token)
        user_id = int(payload["sub"])
        token_tv = int(payload.get("tv", 1))
        with get_db() as db:
            user = _load_user_dict(db, user_id)
            if user and int(user.get("token_version", 1)) != token_tv:
                return None
            return user
    except Exception:
        return None


ADMIN_ROLE_CODES = (
    "super_admin",
    "admin",
    "content_manager",
    "verification_manager",
    "marketplace_manager",
    "support_manager",
    "analyst",
)


def is_super_admin_user(user: dict[str, Any] | None) -> bool:
    if not user:
        return False
    acct = user.get("account_type") or ""
    if acct == "super_admin":
        return True
    return user.get("platform_role") == "admin" and acct in ("", "regular_user")


def is_any_admin_role(user: dict[str, Any] | None) -> bool:
    if not user:
        return False
    return is_admin_user(user) or (user.get("account_type") or "") in ADMIN_ROLE_CODES


def require_admin(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    if user.get("platform_role") != "admin" and user.get("account_type") not in ("super_admin", "admin"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="صلاحيات مدير النظام مطلوبة لتنفيذ هذا الإجراء",
        )
    return user


def require_super_admin(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    if not is_super_admin_user(user):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="صلاحيات المدير الأعلى (Super Admin) مطلوبة لهذا الإجراء",
        )
    return user


def require_admin_perm(permission_code: str):
    """Strict server-side RBAC dependency for the Enterprise Admin Control Center."""
    def _dep(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
        if is_super_admin_user(user):
            return user
        if not is_any_admin_role(user):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="غير مصرح لك بالوصول إلى لوحة إدارة TEXLINK",
            )
        if permission_code not in (user.get("permissions") or []):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"دورك الإداري لا يملك الصلاحية المطلوبة: {permission_code}",
            )
        return user
    return _dep


def is_master_admin(user: dict[str, Any] | None) -> bool:
    if not user:
        return False
    return bool(
        (user.get("email") or "").strip().lower() == settings.MASTER_ADMIN_EMAIL
        and (user.get("platform_role") == "admin" or user.get("account_type") == "super_admin")
    )


def require_master_admin(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    if not is_master_admin(user):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="هذه اللوحة مقصورة على المدير الرئيسي للنظام (TEXLINK Master Admin) فقط",
        )
    return user


def require_permission(permission_code: str):
    def _dep(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
        if user.get("platform_role") == "admin" or user.get("account_type") == "super_admin":
            return user
        if permission_code not in (user.get("permissions") or []):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"لا تملك الصلاحية المطلوبة: {permission_code}",
            )
        return user
    return _dep


def is_admin_user(user: dict[str, Any] | None) -> bool:
    if not user:
        return False
    return user.get("platform_role") == "admin" or user.get("account_type") in ("super_admin", "admin")


def require_active_org(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    if not user.get("active_org"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="يرجى تسجيل أو اختيار منشأة تجارية نشطة أولاً",
        )
    return user


def assert_org_role(user: dict[str, Any], org_id: int, allowed_roles: tuple[str, ...] = ("owner", "manager", "operator", "viewer")) -> str:
    if is_admin_user(user):
        return "admin"
    for m in user.get("organizations", []):
        if m["org_id"] == org_id:
            if m["role"] not in allowed_roles:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="صلاحياتك داخل المنشأة لا تسمح بهذا الإجراء",
                )
            return m["role"]
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="غير مصرح لك بالوصول إلى بيانات هذه المنشأة (RLS)",
    )
