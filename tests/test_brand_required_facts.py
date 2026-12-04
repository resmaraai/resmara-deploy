#!/usr/bin/env python3
"""A campaign does not run until the brand kit holds the five required facts.

Name, email, phone, license number and brokerage print on every post (or are how a lead reaches
the agent). The browser asks for them at + Campaign and on My Brand, but a stale tab or a direct
call must not get past it, so POST /api/boosts/{id}/build refuses with 409 ``brand_incomplete`` and
names what is missing. Everything else - website, Instagram, markets, broker licence - is optional:
the agent can say they don't have it and nothing asks again.
"""
from __future__ import annotations

import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

FAILS = 0


def check(label: str, ok: bool, detail="") -> None:
    global FAILS
    print(("ok   " if ok else "FAIL ") + label + (f" — {detail}" if detail and not ok else ""))
    if not ok:
        FAILS += 1


def main() -> int:
    dbdir = tempfile.mkdtemp(prefix="resmara_required_facts_")
    os.environ["DATABASE_URL"] = f"sqlite:///{dbdir}/app.db"
    os.environ["UPLOAD_DIR"] = str(Path(dbdir) / "uploads")
    for key in ("RESMARA_ENGINE_BASE_URL", "RESMARA_ENGINE_API_KEY", "OPENAI_API_KEY", "OPENAI_BASE_URL",
                "RESEND_API_KEY", "SMTP_HOST", "SMTP_USER", "SMTP_PASSWORD"):
        os.environ.pop(key, None)
    for mod in [m for m in list(sys.modules) if m.startswith("app.")]:
        del sys.modules[mod]

    # --- the rule itself ---------------------------------------------------------------
    from app.services import brand_investigator as bi

    complete = {"agent": "Jamie Carter", "email": "jamie@example.com", "phone": "530-555-0101",
                "license": "02123456", "brokerage": "Shasta SIR", "instagram": "jamiecarterhomes"}
    check("a complete kit is missing nothing", bi.missing_post_facts(complete) == [], bi.missing_post_facts(complete))
    check("no website, market or broker licence is required",
           bi.missing_post_facts({**complete, "website": "", "market": "",
                                  "brokerLicense": "", "noWebsite": True}) == [])
    thin = bi.missing_post_facts({"agent": "Jamie", "phone": "", "email": "", "license": "",
                                  "company": "", "instagram": ""})
    check("name, email, phone, license, brokerage and Instagram are the required six",
           thin == ["email", "phone", "license", "brokerage", "instagram"], thin)
    check("a profile link answers the Instagram requirement, and a plain domain does not",
           bi.missing_post_facts({**complete, "instagram": "", "brandLink": "https://www.instagram.com/jamiecarterhomes"}) == []
           and bi.missing_post_facts({**complete, "instagram": "", "brandLink": "https://jamiecarter.example"}) == ["instagram"],
           bi.missing_post_facts({**complete, "instagram": "", "brandLink": "https://jamiecarter.example"}))
    check("an agent name in the kit is enough even with no email on the account",
           bi.missing_post_facts({**complete, "agent": ""}) == ["agent"],
           bi.missing_post_facts({**complete, "agent": " "}) )
    check("a Facebook placeholder address is not an email",
           bi.missing_post_facts({**complete, "email": "fb-123@facebook.resmara.invalid"}) == ["email"])
    check("the brokerage is read from either name for it",
           bi.missing_post_facts({**complete, "brokerage": "", "company": "Shasta SIR"}) == [])

    # --- the build endpoint refuses ----------------------------------------------------
    from fastapi.testclient import TestClient
    from app.core.config import settings
    from app.main import app

    settings.SIMULATE = True
    settings.OPENAI_API_KEY = ""

    with TestClient(app) as client:
        email = f"required{int(time.time())}@example.com"
        reg = client.post("/api/auth/register", json={"terms_accepted": True, "email": email,
                                                      "password": "required-pass-12345", "name": "Jamie Carter"})
        check("register", reg.status_code in (200, 201), str(reg.status_code))
        login = client.post("/api/auth/login", data={"username": email, "password": "required-pass-12345"})
        token = login.json().get("access_token")
        h = {"Authorization": f"Bearer {token}"}

        from datetime import datetime, timezone
        from app.db.session import SessionLocal, Boost, User

        s = SessionLocal()
        try:
            user = s.query(User).filter(User.email == email).first()
            user.meta_connected_at = datetime.now(timezone.utc)
            # A kit Resmara built, which found the name and email but not the printed facts.
            user.brand = {"agent": "Jamie Carter", "email": email, "phone": "", "license": "",
                          "company": "", "instagram": "jamiecarterhomes",
                          "palette": [["Primary", "#123456"]], "fonts": ["Playfair Display", "Jost"],
                          "build": {"status": "done", "finished": "2026-12-04T00:00:00+00:00"},
                          "missing": ["phone", "license", "brokerage"]}
            s.commit()
        finally:
            s.close()

        made = client.post("/api/boosts", headers=h, json={
            "address": "706 Congress Ave, Austin TX", "tier": "standard",
            "campaign_days": 14, "ad_budget_usd": 250})
        check("create a boost", made.status_code in (200, 201), str(made.status_code))
        boost_id = made.json()["id"]
        s = SessionLocal()
        try:
            row = s.query(Boost).filter(Boost.id == boost_id).first()
            row.paid_at = datetime.utcnow()
            row.paid_amount_cents = 4900
            s.commit()
        finally:
            s.close()

        refused = client.post(f"/api/boosts/{boost_id}/build", headers=h, json={"photo_permission": True})
        detail = refused.json().get("detail") if refused.headers.get("content-type", "").startswith("application/json") else {}
        check("an incomplete kit refuses the build with 409", refused.status_code == 409, str(refused.status_code))
        check("  ...naming the machine-readable reason", isinstance(detail, dict) and detail.get("error") == "brand_incomplete", str(detail))
        check("  ...and exactly what is missing", isinstance(detail, dict) and detail.get("missing") == ["phone", "license", "brokerage"],
              str(detail and detail.get("missing")))
        check("  ...in words the agent can act on", isinstance(detail, dict) and "phone number" in (detail.get("message") or ""),
              str(detail and detail.get("message")))

        # The agent answers the form: the kit is complete, and the build is allowed through.
        client.put("/api/auth/me/brand", headers=h, json={"brand": {
            "agent": "Jamie Carter", "email": email, "phone": "530-555-0101", "license": "02123456",
            "company": "Shasta SIR", "instagram": "jamiecarterhomes", "noWebsite": True,
            "build": {"status": "done", "finished": "2026-12-04T00:00:00+00:00"}}})
        s = SessionLocal()
        try:
            user = s.query(User).filter(User.email == email).first()
            check("the 'I don't have a website' answer is kept on the account",
                  bool((user.brand or {}).get("noWebsite")) and (user.brand or {}).get("missing") == [],
                  str((user.brand or {}).get("missing")))
        finally:
            s.close()

        allowed = client.post(f"/api/boosts/{boost_id}/build", headers=h, json={"photo_permission": True})
        check("a complete kit builds", allowed.status_code in (200, 202), str(allowed.status_code))

    print()
    if FAILS:
        print(f"{FAILS} FAILED")
        return 1
    print("ALL BRAND REQUIRED-FACT CHECKS PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
