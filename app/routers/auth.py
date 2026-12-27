import hashlib
import json
import re
import secrets
from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from app.config import settings
from app.database import get_db
from app.models import (
    LoginRequest,
    PasswordResetConfirm,
    PasswordResetRequest,
    ProfileUpdateRequest,
    SignUpRequest,
)
from app.security import create_access_token, get_current_user, hash_password, optional_current_user, verify_password
import os
from app.services.audit import log_audit, notify_user
from app.services.common import is_expired
from app.services.email_service import send_password_reset_email, send_verification_email

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


def _make_slug(name: str) -> str:
    base = re.sub(r"[^a-zA-Z0-9\u0600-\u06FF]+", "-", name.strip()).strip("-").lower()
    if not base:
        base = "org"
    return f"{base}-{secrets.token_hex(3)}"


@router.post("/signup", status_code=status.HTTP_201_CREATED)
def signup(payload: SignUpRequest, request: Request, response: Response):
    with get_db() as db:
        existing = db.execute("SELECT id FROM users WHERE email = ?", (payload.email,)).fetchone()
        if existing:
            raise HTTPException(status_code=409, detail="البريد الإلكتروني مسجل بالفعل")

        pw_hash = hash_password(payload.password)
        derived_account_type = payload.account_type or (
            "brand_owner" if payload.org_type == "brand"
            else payload.org_type if payload.org_type in ("factory", "supplier", "wholesaler", "retailer", "service_provider")
            else "regular_user"
        )
        acq_source = (payload.acquisition_source or "organic").strip()[:80]
        camp_code = (payload.campaign_code or "").strip()[:60]
        ref_code = (payload.referral_code or "").strip().upper()[:40]
        ip_raw = request.client.host if request.client else ""
        ip_hash = hashlib.sha256(f"{settings.SECRET_KEY}:{ip_raw}".encode("utf-8")).hexdigest()[:24] if ip_raw else ""

        inv_row = None
        referred_by_uid = None
        if ref_code:
            inv_row = db.execute(
                "SELECT * FROM growth_invitations WHERE upper(code) = ? AND is_active = 1",
                (ref_code,),
            ).fetchone()
            if inv_row and not (inv_row["expires_at"] and is_expired(inv_row["expires_at"])):
                if int(inv_row["uses_count"]) < int(inv_row["max_uses"]):
                    referred_by_uid = inv_row["inviter_user_id"]
                    if not camp_code and inv_row["campaign_code"]:
                        camp_code = inv_row["campaign_code"]
                    if acq_source == "organic":
                        acq_source = "referral"

        cur = db.execute(
            """
            INSERT INTO users (
                full_name, email, phone, password_hash, platform_role, account_type,
                governorate, is_verified, identity_type, acquisition_source, campaign_code, referred_by_user_id
            )
            VALUES (?, ?, ?, ?, 'user', ?, ?, 0, 'real_user', ?, ?, ?)
            """,
            (
                payload.full_name.strip(),
                payload.email,
                payload.phone or "",
                pw_hash,
                derived_account_type,
                payload.governorate or "القاهرة",
                acq_source,
                camp_code,
                referred_by_uid,
            ),
        )
        user_id = cur.lastrowid

        # Record referral attribution with anti-abuse protections (no self-referral, burst cap per IP hash)
        if inv_row and referred_by_uid and referred_by_uid != user_id:
            recent_same_ip = 0
            if ip_hash:
                recent_same_ip = int(
                    db.execute(
                        """
                        SELECT COUNT(*) AS c FROM growth_referral_attributions
                        WHERE referral_code = ? AND signup_ip_hash = ? AND created_at >= datetime('now', '-1 day')
                        """,
                        (inv_row["code"], ip_hash),
                    ).fetchone()["c"]
                )
            attr_status = "rejected_abuse" if recent_same_ip >= 5 else "pending_verification"
            abuse_reason = "ip_burst_limit_exceeded" if recent_same_ip >= 5 else ""
            db.execute(
                """
                INSERT OR IGNORE INTO growth_referral_attributions (
                    invitation_id, referral_code, inviter_user_id, invited_user_id,
                    org_id, campaign_code, signup_ip_hash, status, abuse_reason
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    inv_row["id"],
                    inv_row["code"],
                    referred_by_uid,
                    user_id,
                    inv_row["org_id"],
                    camp_code,
                    ip_hash,
                    attr_status,
                    abuse_reason,
                ),
            )
            if attr_status != "rejected_abuse":
                db.execute(
                    "UPDATE growth_invitations SET uses_count = uses_count + 1 WHERE id = ?",
                    (inv_row["id"],),
                )

        # Record real analytics event for DAU/WAU/MAU & acquisition funnels
        db.execute(
            "INSERT INTO analytics_events (user_id, event_name, entity_type, entity_id, meta_json) VALUES (?, 'user_signup', 'user', ?, ?)",
            (user_id, user_id, json.dumps({"source": acq_source, "campaign": camp_code}, ensure_ascii=False)),
        )

        # Email verification token
        v_token = secrets.token_urlsafe(24)
        expires_at = (datetime.now(timezone.utc) + timedelta(hours=48)).strftime("%Y-%m-%d %H:%M:%S")
        db.execute(
            "INSERT INTO email_verifications (user_id, token, expires_at) VALUES (?, ?, ?)",
            (user_id, v_token, expires_at),
        )

        created_org_id = None
        if payload.org_name and payload.org_type:
            slug = _make_slug(payload.org_name)
            org_cur = db.execute(
                """
                INSERT INTO organizations (name, slug, org_type, governorate, phone, email, created_by)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    payload.org_name.strip(),
                    slug,
                    payload.org_type,
                    payload.governorate or "القاهرة",
                    payload.phone or "",
                    payload.email,
                    user_id,
                ),
            )
            created_org_id = org_cur.lastrowid
            db.execute(
                "INSERT INTO organization_members (org_id, user_id, role, status) VALUES (?, ?, 'owner', 'active')",
                (created_org_id, user_id),
            )
            if payload.org_type == "factory":
                db.execute(
                    "INSERT INTO factory_profiles (org_id, specialties) VALUES (?, ?)",
                    (created_org_id, "تصنيع ملابس جاهزة"),
                )
            db.execute("UPDATE users SET active_org_id = ? WHERE id = ?", (created_org_id, user_id))

        notify_user(
            db,
            user_id,
            "system",
            "مرحباً بك في TEXLINK 4.0",
            "تم إنشاء حسابك بنجاح. يمكنك إكمال ملفك المهني، تفعيل البريد الإلكتروني، والبدء في التواصل مع مصانع وموردي الصناعة.",
            org_id=created_org_id,
            link_target="#profile",
        )
        log_audit(
            db,
            user_id,
            created_org_id,
            "USER_SIGNUP",
            "user",
            user_id,
            f"email={payload.email}",
            request.client.host if request.client else "",
        )

    pub_base = (os.getenv("TEXLINK_PUBLIC_URL") or str(request.base_url)).rstrip("/")
    email_res = send_verification_email(payload.email, payload.full_name.strip(), f"{pub_base}/#settings", v_token)

    token = create_access_token(user_id, "user", token_version=1)
    is_prod = settings.is_production
    response.set_cookie(
        "texlink_token",
        token,
        httponly=True,
        secure=is_prod,
        samesite="lax",
        max_age=settings.TOKEN_EXPIRE_MINUTES * 60,
    )
    resp = {
        "access_token": token,
        "token_type": "bearer",
        "user_id": user_id,
        "active_org_id": created_org_id,
        "email_verification_sent": bool(email_res.get("sent")),
        "message": "تم تسجيل الحساب بنجاح",
    }
    if settings.DEBUG_RETURN_AUTH_TOKENS:
        resp["verification_token"] = v_token
    return resp


@router.post("/resend-verification")
def resend_verification(request: Request, user: dict = Depends(get_current_user)):
    if user.get("is_verified"):
        return {"message": "البريد الإلكتروني مفعّل بالفعل", "sent": False}
    v_token = secrets.token_urlsafe(24)
    expires_at = (datetime.now(timezone.utc) + timedelta(hours=48)).strftime("%Y-%m-%d %H:%M:%S")
    with get_db() as db:
        db.execute(
            "INSERT INTO email_verifications (user_id, token, expires_at) VALUES (?, ?, ?)",
            (user["id"], v_token, expires_at),
        )
    pub_base = (os.getenv("TEXLINK_PUBLIC_URL") or str(request.base_url)).rstrip("/")
    res = send_verification_email(user["email"], user["full_name"], f"{pub_base}/#settings", v_token)
    out = {
        "sent": bool(res.get("sent")),
        "provider": res.get("provider", "unconfigured"),
        "message": "تم إرسال رابط التفعيل إلى بريدك الإلكتروني" if res.get("sent") else "خدمة البريد الإلكتروني غير مفعلة حالياً على الخادم",
    }
    if settings.DEBUG_RETURN_AUTH_TOKENS:
        out["verification_token"] = v_token
    return out


@router.post("/login")
def login(payload: LoginRequest, request: Request, response: Response):
    identifier = payload.email.strip().lower()
    with get_db() as db:
        row = db.execute("SELECT * FROM users WHERE lower(email) = ?", (identifier,)).fetchone()
        if not row and "@" not in identifier:
            row = db.execute(
                "SELECT * FROM users WHERE lower(email) = ? OR lower(email) = ?",
                (f"{identifier}@texlink.eg", f"{identifier}@texlink.local"),
            ).fetchone()
        if not row or not verify_password(payload.password, row["password_hash"]):
            raise HTTPException(status_code=401, detail="اسم المستخدم/البريد الإلكتروني أو كلمة المرور غير صحيحة")
        if not row["is_active"]:
            raise HTTPException(status_code=403, detail="تم إيقاف هذا الحساب من قبل الإدارة")

        log_audit(
            db,
            row["id"],
            row["active_org_id"],
            "USER_LOGIN",
            "user",
            row["id"],
            f"email={row['email']}",
            request.client.host if request.client else "",
        )
        user_id = row["id"]
        platform_role = row["platform_role"]
        tv = int(row["token_version"]) if "token_version" in row.keys() else 1

    token = create_access_token(user_id, platform_role, token_version=tv)
    is_prod = settings.is_production
    response.set_cookie(
        "texlink_token",
        token,
        httponly=True,
        secure=is_prod,
        samesite="lax",
        max_age=settings.TOKEN_EXPIRE_MINUTES * 60,
    )
    return {"access_token": token, "token_type": "bearer", "user_id": user_id, "platform_role": platform_role}


@router.post("/logout")
def logout(response: Response, user: dict | None = Depends(optional_current_user)):
    if user:
        with get_db() as db:
            db.execute("UPDATE users SET token_version = COALESCE(token_version, 1) + 1 WHERE id = ?", (user["id"],))
            log_audit(db, user["id"], user.get("active_org_id"), "USER_LOGOUT", "user", user["id"])
    response.delete_cookie("texlink_token")
    return {"message": "تم تسجيل الخروج وإبطال الجلسة بنجاح"}


@router.get("/me")
def get_me(user: dict = Depends(get_current_user)):
    return user


@router.put("/profile")
def update_profile(payload: ProfileUpdateRequest, user: dict = Depends(get_current_user)):
    with get_db() as db:
        if payload.active_org_id is not None:
            member = db.execute(
                "SELECT id FROM organization_members WHERE org_id = ? AND user_id = ? AND status = 'active'",
                (payload.active_org_id, user["id"]),
            ).fetchone()
            if not member and user["platform_role"] != "admin":
                raise HTTPException(status_code=403, detail="لست عضواً في هذه المنشأة")
        db.execute(
            """
            UPDATE users
            SET full_name = ?, phone = ?, active_org_id = COALESCE(?, active_org_id), updated_at = datetime('now')
            WHERE id = ?
            """,
            (payload.full_name.strip(), payload.phone or "", payload.active_org_id, user["id"]),
        )
        log_audit(db, user["id"], payload.active_org_id or user.get("active_org_id"), "PROFILE_UPDATED", "user", user["id"])
    return {"message": "تم تحديث الملف الشخصي بنجاح"}


@router.post("/verify-email")
def verify_email(token: str | None = None, payload: dict | None = None):
    raw_token = (token or ((payload or {}).get("token") if isinstance(payload, dict) else "") or "").strip()
    if not raw_token:
        raise HTTPException(status_code=400, detail="رمز التحقق مطلوب")
    with get_db() as db:
        row = db.execute(
            "SELECT * FROM email_verifications WHERE token = ? AND used_at IS NULL",
            (raw_token,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=400, detail="رمز التحقق غير صالح أو مستخدم مسبقاً")
        if is_expired(row["expires_at"]):
            raise HTTPException(status_code=400, detail="انتهت صلاحية رمز التحقق، يرجى طلب رمز جديد")
        db.execute("UPDATE users SET is_verified = 1, updated_at = datetime('now') WHERE id = ?", (row["user_id"],))
        db.execute("UPDATE email_verifications SET used_at = datetime('now') WHERE id = ?", (row["id"],))
        # Promote any pending referral attribution for this newly verified user
        db.execute(
            """
            UPDATE growth_referral_attributions
            SET status = 'verified', verified_at = datetime('now')
            WHERE invited_user_id = ? AND status = 'pending_verification'
            """,
            (row["user_id"],),
        )
        log_audit(db, row["user_id"], None, "EMAIL_VERIFIED", "user", row["user_id"])
    return {"message": "تم تفعيل البريد الإلكتروني بنجاح"}


from pydantic import BaseModel as _BaseModel, Field as _Field


class _ChangePasswordRequest(_BaseModel):
    current_password: str = _Field(..., min_length=1)
    new_password: str = _Field(..., min_length=8, max_length=128)


@router.post("/change-password")
def change_password(payload: _ChangePasswordRequest, response: Response, user: dict = Depends(get_current_user)):
    if payload.current_password == payload.new_password:
        raise HTTPException(status_code=400, detail="يجب أن تكون كلمة المرور الجديدة مختلفة عن الحالية")
    with get_db() as db:
        row = db.execute("SELECT id, password_hash, platform_role, COALESCE(token_version, 1) AS tv FROM users WHERE id = ?", (user["id"],)).fetchone()
        if not row or not verify_password(payload.current_password, row["password_hash"]):
            raise HTTPException(status_code=400, detail="كلمة المرور الحالية غير صحيحة")
        new_tv = int(row["tv"]) + 1
        db.execute(
            "UPDATE users SET password_hash = ?, token_version = ?, updated_at = datetime('now') WHERE id = ?",
            (hash_password(payload.new_password), new_tv, user["id"]),
        )
        log_audit(db, user["id"], user.get("active_org_id"), "PASSWORD_CHANGED", "user", user["id"])
    new_token = create_access_token(user["id"], row["platform_role"], token_version=new_tv)
    response.set_cookie(
        "texlink_token",
        new_token,
        httponly=True,
        secure=settings.is_production,
        samesite="lax",
        max_age=settings.TOKEN_EXPIRE_MINUTES * 60,
    )
    return {"message": "تم تغيير كلمة المرور بنجاح وتحديث الجلسة", "access_token": new_token}


@router.post("/password-reset/request")
def request_password_reset(payload: PasswordResetRequest, request: Request):
    email = payload.email.strip().lower()
    with get_db() as db:
        user = db.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()
        if not user:
            # Generic response to prevent account enumeration
            return {"message": "إذا كان البريد مسجلاً لدينا، تم إنشاء رمز استعادة كلمة المرور"}
        r_token = secrets.token_urlsafe(24)
        expires_at = (datetime.now(timezone.utc) + timedelta(hours=2)).strftime("%Y-%m-%d %H:%M:%S")
        db.execute(
            "INSERT INTO password_resets (user_id, token, expires_at) VALUES (?, ?, ?)",
            (user["id"], r_token, expires_at),
        )
        log_audit(db, user["id"], None, "PASSWORD_RESET_REQUESTED", "user", user["id"])
    pub_base = (os.getenv("TEXLINK_PUBLIC_URL") or str(request.base_url)).rstrip("/")
    send_password_reset_email(email, r_token, pub_base)
    resp = {"message": "إذا كان البريد مسجلاً لدينا، تم إنشاء رمز استعادة كلمة المرور"}
    if settings.DEBUG_RETURN_AUTH_TOKENS:
        resp["reset_token"] = r_token
    return resp


@router.post("/password-reset/confirm")
def confirm_password_reset(payload: PasswordResetConfirm):
    with get_db() as db:
        row = db.execute(
            "SELECT * FROM password_resets WHERE token = ? AND used_at IS NULL",
            (payload.token,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=400, detail="رمز الاستعادة غير صالح أو منتهي")
        if is_expired(row["expires_at"]):
            raise HTTPException(status_code=400, detail="انتهت صلاحية رمز الاستعادة، يرجى طلب رمز جديد")
        pw_hash = hash_password(payload.new_password)
        db.execute(
            "UPDATE users SET password_hash = ?, token_version = COALESCE(token_version, 1) + 1, updated_at = datetime('now') WHERE id = ?",
            (pw_hash, row["user_id"]),
        )
        db.execute("UPDATE password_resets SET used_at = datetime('now') WHERE id = ?", (row["id"],))
        log_audit(db, row["user_id"], None, "PASSWORD_RESET_COMPLETED", "user", row["user_id"])
    return {"message": "تم تغيير كلمة المرور بنجاح"}
