#!/usr/bin/env python3
"""A build a restart killed is adopted and said to have failed — at once, not after fifteen minutes.

A deploy swaps the process and the background asyncio task goes with it, leaving the newest event
a "build_progress" note that nothing will ever advance. On 4 Dec that is exactly what a live test
campaign looked like: fourteen posts written, zero designs, "Team Review" on the card, no error, no
email, no card in the build room — a paid customer would have waited for ever.

`adopt_orphaned_builds(process_started_at)` is what runs at startup: any build whose newest event is
older than this process is marked failed with the true reason, through the normal failure path.
"""
from __future__ import annotations

import asyncio
import os
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

FAILS = 0


def check(label: str, ok: bool, detail: str = "") -> None:
    global FAILS
    print(("ok   " if ok else "FAIL ") + label + (f" — {detail}" if detail and not ok else ""))
    if not ok:
        FAILS += 1


def main() -> int:
    dbdir = tempfile.mkdtemp(prefix="resmara_build_watchdog_")
    os.environ["DATABASE_URL"] = f"sqlite:///{dbdir}/app.db"
    os.environ["UPLOAD_DIR"] = str(Path(dbdir) / "uploads")
    for key in ("RESMARA_ENGINE_BASE_URL", "RESMARA_ENGINE_API_KEY", "OPENAI_API_KEY", "OPENAI_BASE_URL",
                "RESEND_API_KEY", "SMTP_HOST", "SMTP_USER", "SMTP_PASSWORD", "RESMARA_SIMULATE"):
        os.environ.pop(key, None)
    for mod in [m for m in list(sys.modules) if m.startswith("app.")]:
        del sys.modules[mod]

    from app.db.migrate import migrate
    migrate()

    from app.db.session import Boost, Event, Post, SessionLocal, User
    from app.services.build_watchdog import ORPHAN_REASON, adopt_orphaned_builds

    now = datetime.now(timezone.utc)
    s = SessionLocal()
    try:
        user = User(email=f"watchdog{int(time.time())}@example.com", name="Watchdog Agent",
                    hashed_password="x", brand={"agent": "Watchdog Agent"})
        s.add(user)
        s.commit()

        # A: the real shape — a build that got as far as writing posts, then the process died.
        orphan = Boost(user_id=user.id, address="1753 Milo Ave, Redding CA", tier="standard",
                       campaign_days=14, main_status="Team Review")
        # B: a campaign that finished before the restart, so nothing is wrong with it.
        finished = Boost(user_id=user.id, address="1 Finished St", tier="standard",
                         campaign_days=14, main_status="Approved")
        # C: a build this process started — the watchdog must not touch it.
        alive = Boost(user_id=user.id, address="2 Running Rd", tier="standard",
                      campaign_days=14, main_status="Team Review")
        # D: paid from a prepaid credit when the process died — the money must come back inside
        # the event loop (asyncio.run there raises, and the refund was silently lost).
        paid = Boost(user_id=user.id, address="4 Paid Then Killed Ave", tier="standard",
                     campaign_days=14, main_status="Team Review",
                     paid_at=now - timedelta(hours=1), paid_amount_cents=0)
        s.add_all([orphan, finished, alive, paid])
        s.commit()
        for b in (orphan, finished, alive, paid):
            s.add(Post(boost_id=b.id, day=1, slot=1, caption="a caption", image_url="photo.jpg"))
        s.commit()

        def event(boost_id, kind, when, payload=None):
            e = Event(user_id=user.id, boost_id=boost_id, event_type=kind,
                      payload=payload or {}, created_at=when)
            s.add(e)
            s.commit()
            return e

        event(orphan.id, "build_started", now - timedelta(minutes=40))
        event(orphan.id, "build_progress", now - timedelta(minutes=35), {"stage": "designing the posts"})
        event(finished.id, "build_started", now - timedelta(minutes=40))
        event(finished.id, "campaign_built", now - timedelta(minutes=30), {"posts": 14})
        event(alive.id, "build_started", now)
        event(alive.id, "build_progress", now, {"stage": "planning the calendar"})
        event(paid.id, "build_started", now - timedelta(minutes=20))
        ids = (orphan.id, finished.id, alive.id, paid.id)
    finally:
        s.close()

    process_started_at = (now - timedelta(seconds=1)).timestamp()
    adopted = asyncio.run(adopt_orphaned_builds(process_started_at))

    s = SessionLocal()
    try:
        check("only the builds a previous process left running are adopted",
              sorted(adopted) == sorted([ids[0], ids[3]]), str(adopted))
        orphan = s.query(Boost).filter(Boost.id == ids[0]).first()
        finished = s.query(Boost).filter(Boost.id == ids[1]).first()
        alive = s.query(Boost).filter(Boost.id == ids[2]).first()

        check("the dead campaign stops claiming to be in review", orphan.main_status == "Build failed",
              orphan.main_status)
        last = (s.query(Event).filter(Event.boost_id == ids[0])
                .order_by(Event.id.desc()).first())
        check("its newest event is a failure", last.event_type == "error", last.event_type)
        check("  ...that names the restart as the cause",
              "restart" in (last.payload or {}).get("error", ""), str(last.payload))
        check("  ...and never says the deadline was the reason",
              "deadline" not in (last.payload or {}).get("error", ""), str(last.payload))
        check("the reason is the shared wording, not a copy", ORPHAN_REASON in (last.payload or {}).get("error", ""),
              str(last.payload))
        check("posts already written are kept, not deleted",
              s.query(Post).filter(Post.boost_id == ids[0], Post.caption == "a caption").count() == 1)

        check("a campaign that finished is untouched", finished.main_status == "Approved", finished.main_status)
        check("  ...and gets no failure event",
              s.query(Event).filter(Event.boost_id == ids[1], Event.event_type == "error").count() == 0)

        check("a build this process started is left running", alive.main_status == "Team Review",
              alive.main_status)
        check("  ...with its own progress as the newest event",
              (s.query(Event).filter(Event.boost_id == ids[2]).order_by(Event.id.desc()).first()).event_type
              == "build_progress")

        # The bug the first live boot hit: inside the event loop asyncio.run() raises, the refund
        # never happens and a refund_failed event lands on a campaign nobody charged.
        paid = s.query(Boost).filter(Boost.id == ids[3]).first()
        check("a paid build a restart killed is failed too", paid.main_status == "Build failed",
              paid.main_status)
        owner = s.query(User).filter(User.id == paid.user_id).first()
        check("  ...and its prepaid credit is handed back, from inside the event loop",
              int(owner.campaign_credits or 0) == 1, str(owner.campaign_credits))
        check("  ...with no refund_failed noise",
              s.query(Event).filter(Event.event_type == "refund_failed").count() == 0,
              str([e.payload for e in s.query(Event).filter(Event.event_type == "refund_failed")]))
        unpaid = s.query(Event).filter(Event.boost_id == ids[0],
                                       Event.event_type == "refund_failed").count()
        check("  ...and an unpaid build claims no refund failure either", unpaid == 0, str(unpaid))
    finally:
        s.close()

    check("a second startup adopts nothing (no repeat, no double refund)",
          asyncio.run(adopt_orphaned_builds(process_started_at)) == [], "second call")

    # --- the wiring: the app's own startup runs it -------------------------------------------
    from app.main import app, PROCESS_STARTED_AT, _startup_adopt_orphaned_builds

    names = [getattr(f, "__name__", "") for f in app.router.on_startup]
    check("the app starts the watchdog on every boot", "_startup_adopt_orphaned_builds" in names, str(names))
    check("  ...with the process's own start time", PROCESS_STARTED_AT <= time.time(), str(PROCESS_STARTED_AT))

    s = SessionLocal()
    try:
        user_id = s.query(User).order_by(User.id).first().id
        late = Boost(user_id=user_id, address="3 Killed By Deploy Ave", tier="standard",
                     campaign_days=14, main_status="Team Review")
        s.add(late)
        s.commit()
        s.add(Event(user_id=user_id, boost_id=late.id, event_type="build_started", payload={},
                    created_at=datetime.now(timezone.utc) - timedelta(minutes=30)))
        s.commit()
        late_id = late.id
    finally:
        s.close()
    asyncio.run(_startup_adopt_orphaned_builds())
    s = SessionLocal()
    try:
        late = s.query(Boost).filter(Boost.id == late_id).first()
        check("a build a deploy killed is failed by the startup itself, not by a poll",
              late.main_status == "Build failed", late.main_status)
    finally:
        s.close()

    # --- a real boot: FastAPI's own startup, inside its own event loop -------------------------
    s = SessionLocal()
    try:
        user_id = s.query(User).order_by(User.id).first().id
        booted = Boost(user_id=user_id, address="5 Died Before Boot Ave", tier="standard",
                       campaign_days=14, main_status="Team Review")
        s.add(booted)
        s.commit()
        s.add(Event(user_id=user_id, boost_id=booted.id, event_type="build_started", payload={},
                    created_at=datetime.now(timezone.utc) - timedelta(minutes=10)))
        s.commit()
        booted_id = booted.id
    finally:
        s.close()
    from fastapi.testclient import TestClient
    with TestClient(app) as client:
        check("the app still comes up with a dead build to adopt", client.get("/openapi.json").status_code == 200)
    s = SessionLocal()
    try:
        booted = s.query(Boost).filter(Boost.id == booted_id).first()
        check("  ...and the boot itself fails that build, in the real startup path",
              booted.main_status == "Build failed", booted.main_status)
    finally:
        s.close()

    print()
    if FAILS:
        print(f"{FAILS} FAILED")
        return 1
    print("BUILD WATCHDOG CHECKS PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
