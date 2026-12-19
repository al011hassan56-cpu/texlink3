from fastapi import APIRouter, Depends, HTTPException
from app.database import get_db
from app.security import get_current_user

router = APIRouter(prefix="/api/notifications", tags=["Notifications"])


@router.get("")
def list_notifications(user: dict = Depends(get_current_user)):
    with get_db() as db:
        rows = db.execute(
            """
            SELECT * FROM notifications
            WHERE user_id = ?
            ORDER BY id DESC
            LIMIT 50
            """,
            (user["id"],),
        ).fetchall()
        unread = db.execute(
            "SELECT COUNT(*) AS c FROM notifications WHERE user_id = ? AND is_read = 0",
            (user["id"],),
        ).fetchone()["c"]
    return {"unread_count": unread, "items": [dict(r) for r in rows]}


@router.post("/{notif_id}/read")
def mark_read(notif_id: int, user: dict = Depends(get_current_user)):
    with get_db() as db:
        row = db.execute("SELECT user_id FROM notifications WHERE id = ?", (notif_id,)).fetchone()
        if not row or row["user_id"] != user["id"]:
            raise HTTPException(status_code=404, detail="الإشعار غير موجود")
        db.execute("UPDATE notifications SET is_read = 1 WHERE id = ?", (notif_id,))
    return {"message": "تم تعليم الإشعار كمقروء"}


@router.post("/read-all")
def mark_all_read(user: dict = Depends(get_current_user)):
    with get_db() as db:
        db.execute("UPDATE notifications SET is_read = 1 WHERE user_id = ?", (user["id"],))
    return {"message": "تم تعليم جميع الإشعارات كمقروءة"}
