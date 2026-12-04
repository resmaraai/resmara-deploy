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
        s.add_all([orphan, finished, alive])
        s.commit()
        for b in (orphan, finished, alive):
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
        ids = (orphan.id, finished.id, alive.id)
    finally:
        s.close()

    process_started_at = (now - timedelta(seconds=1)).timestamp()
    adopted = adopt_orphaned_builds(process_started_at)

    s = SessionLocal()
    try:
        check("only the build a previous process left running is adopted", adopted == [ids[0]], str(adopted))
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
    finally:
        s.close()

    check("a second startup adopts nothing (no repeat, no double refund)",
          adopt_orphaned_builds(process_started_at) == [], "second call")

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
    _startup_adopt_orphaned_builds()
    s = SessionLocal()
    try:
        late = s.query(Boost).filter(Boost.id == late_id).first()
        check("a build a deploy killed is failed by the startup itself, not by a poll",
              late.main_status == "Build failed", late.main_status)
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
