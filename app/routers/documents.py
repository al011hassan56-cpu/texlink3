"""Secure Document & File Upload Router.

Files are stored outside static/ under settings.UPLOAD_DIR using UUID filenames.
Strict allowlist for extensions, MIME check, max size, and authorization checks.
"""

import hashlib
import mimetypes
import uuid
from pathlib import Path
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import Response
from urllib.parse import quote
from app.config import settings
from app.database import get_db
from app.security import get_current_user, is_admin_user, optional_current_user
from app.services.audit import log_audit
from app.services import storage as obj_storage

router = APIRouter(prefix="/api/documents", tags=["Documents & Secure Uploads"])

ALLOWED_EXTENSIONS = {
    ".pdf", ".png", ".jpg", ".jpeg", ".webp",
    ".dxf", ".ai", ".svg", ".zip", ".csv", ".xlsx", ".xls", ".txt", ".doc", ".docx",
}

BLOCKED_PREFIXES = ("text/html", "application/javascript", "text/javascript", "application/x-executable")


def _check_magic_bytes(ext: str, raw: bytes) -> bool:
    head = raw[:16]
    if ext == ".pdf":
        return head.startswith(b"%PDF-")
    if ext == ".png":
        return head.startswith(b"\x89PNG\r\n\x1a\n")
    if ext in (".jpg", ".jpeg"):
        return head.startswith(b"\xff\xd8\xff")
    if ext == ".webp":
        return len(head) >= 12 and head[:4] == b"RIFF" and head[8:12] == b"WEBP"
    if ext in (".zip", ".xlsx", ".docx"):
        return head.startswith(b"PK\x03\x04") or head.startswith(b"PK\x05\x06")
    return True


def _ensure_upload_dir() -> Path:
    settings.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    return settings.UPLOAD_DIR.resolve()


@router.post("/upload", status_code=status.HTTP_201_CREATED)
async def upload_document(
    file: UploadFile = File(...),
    entity_type: str = Form("general"),
    entity_id: int | None = Form(None),
    visibility: str = Form("private"),
    user: dict = Depends(get_current_user),
):
    if visibility not in ("public", "authenticated", "private", "admin_only"):
        raise HTTPException(status_code=400, detail="مستوى صلاحية الملف غير صالح")
    if visibility == "admin_only" and not is_admin_user(user):
        raise HTTPException(status_code=403, detail="صلاحية المدير مطلوبة للملفات الإدارية")

    orig_name = (file.filename or "file").replace("\\", "/").split("/")[-1][:180]
    ext = Path(orig_name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"نوع الملف ({ext or 'غير معروف'}) غير مسموح به. الصيغ المسموحة: {', '.join(sorted(ALLOWED_EXTENSIONS))}",
        )

    content_type = (file.content_type or mimetypes.guess_type(orig_name)[0] or "application/octet-stream").lower()
    if any(content_type.startswith(p) for p in BLOCKED_PREFIXES):
        raise HTTPException(status_code=400, detail="نوع محتوى الملف غير مسموح لأسباب أمنية")

    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="الملف فارغ")
    if len(raw) > settings.MAX_UPLOAD_BYTES:
        mb = settings.MAX_UPLOAD_BYTES // (1024 * 1024)
        raise HTTPException(status_code=413, detail=f"حجم الملف يتجاوز الحد الأقصى ({mb} ميجابايت)")
    if not _check_magic_bytes(ext, raw):
        raise HTTPException(status_code=400, detail="محتوى الملف لا يطابق امتداده المعلن (فحص التوقيع الرقمي للملف)")

    stored_name = f"{uuid.uuid4().hex}{ext}"
    try:
        storage_backend = obj_storage.put_object(stored_name, raw, content_type, allow_ephemeral=(visibility == "public"))
    except Exception as exc:
        raise HTTPException(status_code=503 if "Cloudflare R2" in str(exc) else 502, detail=str(exc) if "Cloudflare R2" in str(exc) else "تعذر حفظ الملف حالياً، يرجى المحاولة مجدداً") from exc
    sha256_hex = hashlib.sha256(raw).hexdigest()

    with get_db() as db:
        cur = db.execute(
            """
            INSERT INTO documents (
                owner_user_id, org_id, entity_type, entity_id,
                original_filename, stored_filename, mime_type, file_size, visibility, sha256_hex
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                user["id"],
                user.get("active_org_id"),
                entity_type.strip()[:50],
                entity_id,
                orig_name,
                stored_name,
                content_type,
                len(raw),
                visibility,
                sha256_hex,
            ),
        )
        doc_id = cur.lastrowid
        log_audit(db, user["id"], user.get("active_org_id"), "DOCUMENT_UPLOADED", entity_type, entity_id or doc_id, f"{orig_name} ({len(raw)} bytes)")

    return {
        "id": doc_id,
        "original_filename": orig_name,
        "mime_type": content_type,
        "file_size": len(raw),
        "visibility": visibility,
        "url": f"/api/documents/{doc_id}/download",
        "message": "تم رفع الملف وحفظه بأمان",
    }


@router.get("/mine")
def list_my_documents(entity_type: str | None = None, user: dict = Depends(get_current_user)):
    sql = "SELECT id, owner_user_id, org_id, entity_type, entity_id, original_filename, mime_type, file_size, visibility, created_at FROM documents WHERE 1=1"
    params: list = []
    if not is_admin_user(user):
        oid = user.get("active_org_id") or -1
        sql += " AND (owner_user_id = ? OR org_id = ?)"
        params.extend([user["id"], oid])
    if entity_type:
        sql += " AND entity_type = ?"
        params.append(entity_type)
    sql += " ORDER BY id DESC LIMIT 100"
    with get_db() as db:
        rows = db.execute(sql, params).fetchall()
    return [dict(r) | {"url": f"/api/documents/{r['id']}/download"} for r in rows]


def _assert_document_access(db, doc, user: dict | None) -> None:
    vis = doc["visibility"]
    if vis == "public":
        return
    if not user:
        raise HTTPException(status_code=401, detail="يلزم تسجيل الدخول لتحميل هذا الملف")
    if vis == "admin_only" and not is_admin_user(user):
        raise HTTPException(status_code=403, detail="غير مصرح لك بتحميل هذا الملف")
    if vis == "private" and not is_admin_user(user):
        same_owner = doc["owner_user_id"] == user["id"]
        same_org = bool(doc["org_id"] and user.get("active_org_id") == doc["org_id"])
        # Allow granted digital pattern buyers to download pattern files
        has_purchase = False
        if doc["entity_type"] == "pattern_file" and doc["entity_id"]:
            pr = db.execute(
                "SELECT id FROM digital_purchases WHERE digital_product_id = ? AND user_id = ? AND access_status = 'granted'",
                (doc["entity_id"], user["id"]),
            ).fetchone()
            has_purchase = pr is not None
        # Allow financing request party / assigned financier to download financing docs
        has_fin_access = False
        if doc["entity_type"] == "financing_request" and doc["entity_id"]:
            fr = db.execute(
                """
                SELECT fr.requester_user_id, fr.buyer_org_id, fr.supplier_org_id, f.user_id AS fin_user_id
                FROM financing_requests fr
                LEFT JOIN financiers f ON f.id = fr.financier_id
                WHERE fr.id = ?
                """,
                (doc["entity_id"],),
            ).fetchone()
            if fr and (
                fr["requester_user_id"] == user["id"]
                or fr["fin_user_id"] == user["id"]
                or (user.get("active_org_id") and user.get("active_org_id") in (fr["buyer_org_id"], fr["supplier_org_id"]))
            ):
                has_fin_access = True
        if not (same_owner or same_org or has_purchase or has_fin_access):
            raise HTTPException(status_code=403, detail="غير مصرح لك بالوصول إلى هذا الملف")


@router.get("/{doc_id}/signed-url")
def get_document_signed_url(doc_id: int, expires_in: int = 120, user: dict | None = Depends(optional_current_user)):
    """Issue a short-lived signed GET URL for cloud storage after full RBAC/RLS verification."""
    with get_db() as db:
        doc = db.execute("SELECT * FROM documents WHERE id = ?", (doc_id,)).fetchone()
        if not doc:
            raise HTTPException(status_code=404, detail="الملف غير موجود")
        _assert_document_access(db, doc, user)

    ttl = max(30, min(int(expires_in), 600))
    signed = obj_storage.generate_signed_url(doc["stored_filename"], expires_in=ttl)
    if signed:
        return {"url": signed, "expires_in": ttl, "storage": obj_storage.get_storage_status()["provider"]}
    return {"url": f"/api/documents/{doc_id}/download", "expires_in": ttl, "storage": "local_filesystem"}


@router.get("/{doc_id}/download")
def download_document(doc_id: int, user: dict | None = Depends(optional_current_user)):
    with get_db() as db:
        doc = db.execute("SELECT * FROM documents WHERE id = ?", (doc_id,)).fetchone()
        if not doc:
            raise HTTPException(status_code=404, detail="الملف غير موجود")
        _assert_document_access(db, doc, user)

    raw = obj_storage.get_object_bytes(doc["stored_filename"])
    if raw is None:
        raise HTTPException(status_code=404, detail="الملف الفعلي غير متوفر على الخادم")

    # Track real authorized download counts for digital pattern files
    if doc["entity_type"] == "pattern_file" and doc["entity_id"] and doc["visibility"] != "public":
        with get_db() as db:
            db.execute(
                "UPDATE digital_products SET downloads_count = downloads_count + 1 WHERE id = ?",
                (doc["entity_id"],),
            )

    disp = "attachment" if doc["visibility"] in ("private", "admin_only") else "inline"
    safe_fn = quote(doc["original_filename"], safe="")
    return Response(
        content=raw,
        media_type=doc["mime_type"],
        headers={
            "Content-Disposition": f"{disp}; filename*=UTF-8''{safe_fn}",
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store" if doc["visibility"] != "public" else "public, max-age=3600",
        },
    )


@router.delete("/{doc_id}")
def delete_document(doc_id: int, user: dict = Depends(get_current_user)):
    with get_db() as db:
        doc = db.execute("SELECT * FROM documents WHERE id = ?", (doc_id,)).fetchone()
        if not doc:
            raise HTTPException(status_code=404, detail="الملف غير موجود")
        if not is_admin_user(user) and doc["owner_user_id"] != user["id"]:
            raise HTTPException(status_code=403, detail="غير مصرح لك بحذف هذا الملف")
        db.execute("DELETE FROM documents WHERE id = ?", (doc_id,))
        log_audit(db, user["id"], user.get("active_org_id"), "DOCUMENT_DELETED", doc["entity_type"], doc_id, doc["original_filename"])

    obj_storage.delete_object(doc["stored_filename"])
    return {"message": "تم حذف الملف بنجاح"}
