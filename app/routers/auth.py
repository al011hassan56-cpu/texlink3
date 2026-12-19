import re
import secrets
from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from app.database import get_db
from app.models import (
    LoginRequest,
    PasswordResetConfirm,
    PasswordResetRequest,
    ProfileUpdateRequest,
    SignUpRequest,
)
from app.security import create_access_token, get_current_user, hash_password, verify_password
from app.services.audit import log_audit, notify_user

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
        cur = db.execute(
            """
            INSERT INTO users (full_name, email, phone, password_hash, platform_role, account_type, governorate, is_verified)
            VALUES (?, ?, ?, ?, 'user', ?, ?, 0)
            """,
            (
                payload.full_name.strip(),
                payload.email,
                payload.phone or "",
                pw_hash,
                derived_account_type,
                payload.governorate or "القاهرة",
            ),
        )
        user_id = cur.lastrowid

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
            "مرحباً بك في TEXLINK 3.0",
            "تم إنشاء حسابك بنجاح. يمكنك تفعيل البريد الإلكتروني وإدارة منشأتك من لوحة التحكم.",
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

    token = create_access_token(user_id, "user")
    response.set_cookie("texlink_token", token, httponly=True, samesite="lax", max_age=86400)
    return {
        "access_token": token,
        "token_type": "bearer",
        "user_id": user_id,
        "active_org_id": created_org_id,
        "verification_token": v_token,
        "message": "تم تسجيل الحساب بنجاح",
    }


@router.post("/login")
def login(payload: LoginRequest, request: Request, response: Response):
    email = payload.email.strip().lower()
    with get_db() as db:
        row = db.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        if not row or not verify_password(payload.password, row["password_hash"]):
            raise HTTPException(status_code=401, detail="البريد الإلكتروني أو كلمة المرور غير صحيحة")
        if not row["is_active"]:
            raise HTTPException(status_code=403, detail="تم إيقاف هذا الحساب من قبل الإدارة")

        log_audit(
            db,
            row["id"],
            row["active_org_id"],
            "USER_LOGIN",
            "user",
            row["id"],
            f"email={email}",
            request.client.host if request.client else "",
        )
        user_id = row["id"]
        platform_role = row["platform_role"]

    token = create_access_token(user_id, platform_role)
    response.set_cookie("texlink_token", token, httponly=True, samesite="lax", max_age=86400)
    return {"access_token": token, "token_type": "bearer", "user_id": user_id, "platform_role": platform_role}


@router.post("/logout")
def logout(response: Response):
    response.delete_cookie("texlink_token")
    return {"message": "تم تسجيل الخروج بنجاح"}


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
def verify_email(token: str):
    with get_db() as db:
        row = db.execute(
            "SELECT * FROM email_verifications WHERE token = ? AND used_at IS NULL",
            (token,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=400, detail="رمز التحقق غير صالح أو مستخدم مسبقاً")
        db.execute("UPDATE users SET is_verified = 1, updated_at = datetime('now') WHERE id = ?", (row["user_id"],))
        db.execute("UPDATE email_verifications SET used_at = datetime('now') WHERE id = ?", (row["id"],))
        log_audit(db, row["user_id"], None, "EMAIL_VERIFIED", "user", row["user_id"])
    return {"message": "تم تفعيل البريد الإلكتروني بنجاح"}


@router.post("/password-reset/request")
def request_password_reset(payload: PasswordResetRequest):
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
    return {
        "message": "تم إنشاء رمز استعادة كلمة المرور (جاهز للاستخدام المباشر في بيئة الاختبار)",
        "reset_token": r_token,
    }


@router.post("/password-reset/confirm")
def confirm_password_reset(payload: PasswordResetConfirm):
    with get_db() as db:
        row = db.execute(
            "SELECT * FROM password_resets WHERE token = ? AND used_at IS NULL",
            (payload.token,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=400, detail="رمز الاستعادة غير صالح أو منتهي")
        pw_hash = hash_password(payload.new_password)
        db.execute("UPDATE users SET password_hash = ?, updated_at = datetime('now') WHERE id = ?", (pw_hash, row["user_id"]))
        db.execute("UPDATE password_resets SET used_at = datetime('now') WHERE id = ?", (row["id"],))
        log_audit(db, row["user_id"], None, "PASSWORD_RESET_COMPLETED", "user", row["user_id"])
    return {"message": "تم تغيير كلمة المرور بنجاح"}
