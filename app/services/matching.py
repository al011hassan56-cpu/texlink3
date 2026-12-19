import sqlite3


def match_suppliers_for_rfq(db: sqlite3.Connection, rfq_id: int) -> list[dict]:
    rfq = db.execute("SELECT * FROM rfqs WHERE id = ?", (rfq_id,)).fetchone()
    if not rfq:
        return []

    candidates = db.execute(
        """
        SELECT o.id, o.name, o.org_type, o.governorate, o.verification_status,
               o.rating_avg, o.rating_count, o.specialties, o.phone
        FROM organizations o
        WHERE o.is_active = 1
          AND o.id != ?
          AND o.org_type IN ('supplier', 'factory', 'wholesaler')
        """,
        (rfq["buyer_org_id"],),
    ).fetchall()

    results = []
    cat_lower = (rfq["category"] or "").lower()
    spec_lower = (rfq["specifications"] or "").lower()

    for c in candidates:
        score = 35
        reasons = []
        if c["verification_status"] == "verified":
            score += 20
            reasons.append("منشأة موثقة")
        if c["governorate"] == rfq["delivery_governorate"]:
            score += 15
            reasons.append("نفس المحافظة")

        spec_text = (c["specialties"] or "").lower()
        if cat_lower and cat_lower in spec_text:
            score += 20
            reasons.append("تطابق الفئة")

        # Check catalog match
        cat_match = db.execute(
            "SELECT COUNT(*) AS cnt FROM catalog_items WHERE org_id = ? AND (LOWER(category) LIKE ? OR LOWER(name) LIKE ?)",
            (c["id"], f"%{cat_lower}%", f"%{cat_lower}%"),
        ).fetchone()
        if cat_match and cat_match["cnt"] > 0:
            score += 15
            reasons.append("منتج متاح بالكتالوج")
        elif any(word in spec_text for word in spec_lower.split()[:4] if len(word) > 2):
            score += 10
            reasons.append("تخصص مناسب")

        if c["rating_avg"] >= 4.0:
            score += 5
            reasons.append(f"تقييم {c['rating_avg']:.1f}")

        results.append(
            {
                "org_id": c["id"],
                "name": c["name"],
                "org_type": c["org_type"],
                "governorate": c["governorate"],
                "verification_status": c["verification_status"],
                "rating_avg": c["rating_avg"],
                "rating_count": c["rating_count"],
                "specialties": c["specialties"],
                "match_score": min(score, 100),
                "match_reasons": reasons,
            }
        )

    results.sort(key=lambda x: x["match_score"], reverse=True)
    return results
