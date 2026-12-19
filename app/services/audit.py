import sqlite3


def log_audit(
    db: sqlite3.Connection,
    actor_user_id: int | None,
    actor_org_id: int | None,
    action: str,
    entity_type: str,
    entity_id: int | None = None,
    details: str = "",
    ip_address: str = "",
) -> None:
    db.execute(
        """
        INSERT INTO audit_logs (actor_user_id, actor_org_id, action, entity_type, entity_id, details, ip_address)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (actor_user_id, actor_org_id, action, entity_type, entity_id, details, ip_address),
    )


def notify_user(
    db: sqlite3.Connection,
    user_id: int,
    category: str,
    title: str,
    message: str,
    org_id: int | None = None,
    link_target: str = "",
) -> None:
    db.execute(
        """
        INSERT INTO notifications (user_id, org_id, category, title, message, link_target)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (user_id, org_id, category, title, message, link_target),
    )


def notify_org_members(
    db: sqlite3.Connection,
    org_id: int,
    category: str,
    title: str,
    message: str,
    link_target: str = "",
    exclude_user_id: int | None = None,
) -> None:
    members = db.execute(
        "SELECT user_id FROM organization_members WHERE org_id = ? AND status = 'active'",
        (org_id,),
    ).fetchall()
    for m in members:
        if exclude_user_id and m["user_id"] == exclude_user_id:
            continue
        notify_user(db, m["user_id"], category, title, message, org_id=org_id, link_target=link_target)
