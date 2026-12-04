#!/usr/bin/env python3
"""The Finance tab has to survive Postgres's timezone-aware timestamps.

Why this exists: ``orders.paid_at`` is ``timestamptz``, so psycopg2 hands the row back with
``tzinfo=UTC`` while SQLite (every test, every local run) returns naive values. The endpoint
compared ``o.paid_at >= month_ago`` (naive), and that line only runs when a paid order exists, so
no suite ever reached it. On 4 Dec 2026, at the first real sale, ``GET /api/admin/finance``
answered 500 ``TypeError: can't compare offset-naive and offset-aware datetimes`` and the
console's Finance tab went blank — with a green suite.

The fake shape is the point: rows are fetched from sqlite and then stamped aware, exactly as
psycopg2 would return them, so this fails on the old comparison and passes on the fix. The daily
bar chart is pinned too because it reads the same columns.
"""
from __future__ import annotations

import os
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

FAILS = 0


def check(label: str, cond: bool, detail: str = "") -> None:
    global FAILS
    if cond:
        print("  ok   %s" % label)
    else:
        FAILS += 1
        print("  FAIL %s  <- %s" % (label, detail))


def main() -> int:
    tmp = tempfile.mkdtemp(prefix="resmara-finance-tz-")
    os.environ["RESMARA_UPLOAD_DIR"] = tmp
    os.environ["DATABASE_URL"] = "sqlite:///" + os.path.join(tmp, "finance-tz.db")
    os.environ.setdefault("SECRET_KEY", "test-secret-key-for-finance-tz")
    os.environ["RESMARA_ADMIN_EMAILS"] = "owner@example.com"

    from fastapi.testclient import TestClient
    from sqlalchemy.orm import Query

    from app.main import app
    from app.core.security import get_password_hash
    from app.db.session import Base, engine, SessionLocal, Order, User, Boost, get_db
    from app.db.migrate import migrate

    Base.metadata.create_all(bind=engine)
    migrate()
    client = TestClient(app)

    def account(email: str, admin: bool = False) -> dict:
        with SessionLocal() as db:
            if not db.query(User).filter(User.email == email).first():
                db.add(User(email=email, name=email,
                            hashed_password=get_password_hash("finance-tz-pass-123"),
                            is_active=True, is_admin=admin, subscription_status="active"))
                db.commit()
        r = client.post("/api/auth/login",
                        data={"username": email, "password": "finance-tz-pass-123"})
        return {"Authorization": "Bearer %s" % r.json().get("access_token", "")}

    admin = account("owner@example.com", admin=True)
    account("agent@agent-realty.com")

    paid_at = datetime.now(timezone.utc) - timedelta(hours=2)   # what Postgres returns: aware
    with SessionLocal() as db:
        agent = db.query(User).filter(User.email == "agent@agent-realty.com").first()
        boost = Boost(user_id=agent.id, address="1753 Milo Ave, Redding CA")
        db.add(boost)
        db.commit()
        db.refresh(boost)
        db.add(Order(user_id=agent.id, boost_id=boost.id, amount_cents=4900, status="paid",
                     paid_at=paid_at, stripe_session_id="cs_test_tz_1"))
        db.commit()

    # ---- the production shape: every datetime the driver hands back carries tzinfo=UTC ------
    holder = {"db": None}

    def aware(obj):
        """Stamp the row's timestamps aware, as psycopg2 does for a timestamptz column."""
        if isinstance(obj, tuple):
            return tuple(aware(o) for o in obj)
        if obj is None:
            return None
        for attr in ("paid_at", "created_at"):
            stamp = getattr(obj, attr, None)
            if isinstance(stamp, datetime) and stamp.tzinfo is None:
                try:
                    holder["db"].expunge(obj)
                except Exception:  # noqa: BLE001 - already detached is fine
                    pass
                setattr(obj, attr, stamp.replace(tzinfo=timezone.utc))
        return obj

    class _AwareQuery:
        def __init__(self, q):
            self._q = q

        def __getattr__(self, name):
            attr = getattr(self._q, name)
            if not callable(attr):
                return attr

            def call(*a, **k):
                out = attr(*a, **k)
                if name in ("all", "first"):
                    if isinstance(out, list):
                        return [aware(o) for o in out]
                    return aware(out)
                if isinstance(out, Query):
                    return _AwareQuery(out)
                return out

            return call

    class _AwareSession:
        """A real session whose datetime columns come back the way Postgres returns them."""

        def __init__(self, db):
            self._db = db

        def __getattr__(self, name):
            return getattr(self._db, name)

        def query(self, *a, **k):
            return _AwareQuery(self._db.query(*a, **k))

    def override_db():
        db = SessionLocal()
        holder["db"] = db
        try:
            yield _AwareSession(db)
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_db
    try:
        r = client.get("/api/admin/finance", headers=admin)
        check("an aware paid_at answers 200 instead of 500", r.status_code == 200,
              "%s %s" % (r.status_code, r.text[:200]))
        body = r.json() if r.status_code == 200 else {}
        actuals = body.get("actuals") or {}
        check("the sale is counted as collected", abs(actuals.get("gross_usd", 0) - 49.0) <= 0.01,
              str(actuals.get("gross_usd")))
        check("the buyer row carries an aware 'last paid' without raising",
              bool((body.get("customers") or [{}])[0].get("last_paid")),
              str(body.get("customers")))
        check("volume basis is the real sale", (body.get("volume") or {}).get("basis") == "actual",
              str(body.get("volume")))
        check("the campaign itself is counted", actuals.get("paid_campaigns") == 1,
              str(actuals.get("paid_campaigns")))

        r = client.get("/api/admin/finance/daily", headers=admin)
        check("the daily bar chart also answers 200", r.status_code == 200,
              "%s %s" % (r.status_code, r.text[:200]))
        days = (r.json().get("days") or []) if r.status_code == 200 else []
        check("and the sale lands on a day bucket",
              sum(1 for d in days if d.get("orders")) == 1,
              str([d.get("date") for d in days if d.get("orders")]))
    finally:
        app.dependency_overrides.pop(get_db, None)

    # ---- a naive value (sqlite, and every pre-existing test) still counts -------------------
    r = client.get("/api/admin/finance", headers=admin)
    check("a naive timestamp still answers 200", r.status_code == 200, str(r.status_code))
    check("and the same sale is still counted",
          abs(((r.json().get("actuals") or {}).get("gross_usd") or 0) - 49.0) <= 0.01,
          str(r.json().get("actuals")))

    # ---- the normaliser itself --------------------------------------------------------------
    from app.api import finance as finance_api
    aware_dt = datetime(2026, 12, 4, 21, 52, tzinfo=timezone.utc)
    check("an aware value passes through unchanged", finance_api._utc(aware_dt) == aware_dt)
    check("a naive value is read as UTC",
          finance_api._utc(datetime(2026, 12, 4, 21, 52)) == aware_dt)
    check("None stays None", finance_api._utc(None) is None)
    check("_since survives both shapes",
          finance_api._since(datetime(2026, 12, 4, 21, 52), aware_dt - timedelta(days=1))
          and finance_api._since(aware_dt, aware_dt - timedelta(days=1))
          and not finance_api._since(None, aware_dt))

    print()
    if FAILS:
        print("FAILED: %d check(s)" % FAILS)
        return 1
    print("FINANCE TIMEZONE TEST PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
