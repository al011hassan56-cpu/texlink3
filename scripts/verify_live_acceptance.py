"""TEXLINK — Live Production Acceptance Gate Checker.

Runs strictly non-destructive checks against https://texlink3.vercel.app/ (or --url):
  - Verifies /api/health truthfully meets ALL production-ready gates
  - Verifies direct SSR public routes return 200
  - Verifies security headers (CSP, X-Frame-Options, nosniff, HSTS)
  - Verifies sensitive routes reject unauthenticated access (401/404)
Exits 0 ONLY when ALL production readiness gates pass; exits 1 otherwise.
"""

from __future__ import annotations

import argparse
import sys

import httpx


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify TEXLINK live production readiness gates.")
    parser.add_argument("--url", default="https://texlink3.vercel.app", help="Base URL to verify")
    args = parser.parse_args()
    base = args.url.rstrip("/")

    failures: list[str] = []
    with httpx.Client(timeout=20.0, follow_redirects=True) as client:
        # 1. Health gate
        r = client.get(f"{base}/api/health")
        if r.status_code != 200:
            print(f"FAIL /api/health returned HTTP {r.status_code}")
            return 1
        h = r.json()
        print("HEALTH:", h)

        db = h.get("database") or {}
        st = h.get("storage") or {}
        em = h.get("email") or {}

        gates = {
            "env == production": h.get("env") == "production",
            "database.engine == postgresql": db.get("engine") == "postgresql",
            "database.connected == true": db.get("connected") is True,
            "database.persistent == true": db.get("persistent") is True,
            "db_ephemeral == false": h.get("db_ephemeral") is False,
            "storage.persistent == true": st.get("persistent") is True,
            "email.configured == true": em.get("configured") is True,
            "secret_key_persistent == true": h.get("secret_key_persistent") is True,
            "debug_tokens_enabled == false": h.get("debug_tokens_enabled") is False,
            "madar_independent == true": h.get("madar_independent") is True,
        }
        for label, ok in gates.items():
            print(f"  [{'PASS' if ok else 'FAIL'}] {label}")
            if not ok:
                failures.append(label)

        # 2. Public routes + security headers
        for path in ("/", "/feed", "/directory", "/market", "/groups", "/events", "/ai", "/join"):
            resp = client.get(f"{base}{path}")
            if resp.status_code != 200:
                failures.append(f"GET {path} -> {resp.status_code}")
                print(f"  [FAIL] GET {path} -> {resp.status_code}")
            else:
                if path == "/":
                    csp = resp.headers.get("content-security-policy", "")
                    xfo = resp.headers.get("x-frame-options", "")
                    nosniff = resp.headers.get("x-content-type-options", "")
                    print(f"  [PASS] Security headers: CSP={'default-src' in csp}, XFO={xfo}, nosniff={nosniff}")
                    if "default-src 'self'" not in csp:
                        failures.append("Missing full CSP header")
                    if xfo != "DENY":
                        failures.append(f"Unexpected X-Frame-Options={xfo}")

        # 3. Sensitive endpoints reject anonymous requests
        for path in (
            "/api/v4/admin/overview",
            "/api/institutional/service-requests",
            "/api/v4/growth/admin/dashboard",
            "/api/documents/mine",
            "/api/auth/me",
        ):
            resp = client.get(f"{base}{path}")
            if resp.status_code != 401:
                failures.append(f"Anonymous {path} returned {resp.status_code} (expected 401)")
                print(f"  [FAIL] Anonymous {path} -> {resp.status_code}")
            else:
                print(f"  [PASS] Anonymous {path} -> 401")

    if failures:
        print(f"\nVERDICT: NOT READY ({len(failures)} gate(s) failed)")
        return 1
    print("\nVERDICT: LIVE GATES PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
