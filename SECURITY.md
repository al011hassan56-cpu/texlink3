# TEXLINK 2.0 — SECURITY SUMMARY

Full audit details live in [SECURITY_AUDIT.md](SECURITY_AUDIT.md). Key verified protections across Layer A & Layer B:
- `PBKDF2-HMAC-SHA256` password hashing + `HS256` JWT with server-side `token_version` revocation on logout/password reset.
- Enforced `expires_at` checks on email verification, password reset, and org invitations; raw tokens suppressed when `TEXLINK_ENV=production`.
- 12-role RBAC + multi-tenant RLS isolation on orders, RFQs, quotation negotiations, order messages, financing records/history, documents, saved items, and admin endpoints.
- Secure uploads outside `static/` with UUID filenames, extension allowlist, MIME blocklist, magic-byte sniffing, and 10 MB cap.
- Rate limiting (`429`), security headers (`nosniff`, `X-Frame-Options` / HF CSP, `Referrer-Policy`, prod `HSTS`), parameterized SQL, CSV formula-injection escaping, and append-only `audit_logs`.
- Zero automatic billing (`billing_enabled = 0`) and zero fake WhatsApp dispatch.
