#!/usr/bin/env python3
""""Your campaign is ready" and "we hit a snag" — the two emails the build owed the agent.

Why this file exists: a campaign build is a background run of minutes that the agent is now told
they can close, and a build that stops is a customer who has paid and would otherwise hear
nothing at all. Both emails are asserted here against a real (sqlite) database, with the mail
transport replaced, because the wording is the product: the second email may never say "failure"
and may never promise a refund that did not happen.
"""
import os
import tempfile

_tmp = tempfile.NamedTemporaryFile(prefix="resmara-buildmail-", suffix=".db", delete=False)
_tmp.close()
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp.name}"
os.environ.pop("RESEND_API_KEY", None)
os.environ.pop("SMTP_HOST", None)
os.environ.pop("SMTP_USER", None)
os.environ.pop("SMTP_PASSWORD", None)
os.environ["RESMARA_SIMULATE"] = "1"

from app.db.session import (Base, Boost, BuildroomTask, Post, SessionLocal, User, engine)  # noqa: E402
from app.services import buildroom_sync, campaign_emails, mail  # noqa: E402

Base.metadata.create_all(bind=engine)

checks, failures = 0, 0


def ok(name, cond, extra=""):
    global checks, failures
    checks += 1
    print(("  PASS  " if cond else "  FAIL  ") + name + ("" if cond else f"  ({extra})"))
    if not cond:
        failures += 1


SENT = []
REAL_SEND = mail.send_email          # kept so the "no provider" case can use the real one
mail.send_email = lambda to, subject, body: SENT.append((to, subject, body)) or True


def fresh_boost(db, address="892 Coggins Street, Redding, CA", email="agent@example.com"):
    user = db.query(User).filter(User.email == email).first()
    if user is None:
        user = User(email=email, name="Karli Agent", is_active=True, hashed_password="x")
        db.add(user)
        db.commit()
    boost = Boost(user_id=user.id, address=address, campaign_days=14, tier="standard")
    db.add(boost)
    db.commit()
    db.refresh(boost)
    return boost


db = SessionLocal()

# ---- the ready email ---------------------------------------------------------------------
SENT.clear()
boost = fresh_boost(db)
ok("ready: first send goes", campaign_emails.ready(db, boost) is True)
ok("ready: exactly one email", len(SENT) == 1, len(SENT))
to, subject, body = SENT[0]
ok("ready: to the owner", to == "agent@example.com", to)
ok("ready: subject names the street", "Coggins" in subject, subject)
ok("ready: body carries a link to the campaign", f"#campaign-{boost.id}" in body, body)
ok("ready: promises nothing is published yet", "approve" in body.lower(), body)
SENT.clear()
ok("ready: second call is a no-op", campaign_emails.ready(db, boost) is True and not SENT,
   len(SENT))

# A rebuild is a new build: forget() must let the same email go again.
campaign_emails.forget(db, boost, *campaign_emails.BUILD_KEYS)
ok("ready: a rebuild emails again", campaign_emails.ready(db, boost) is True and len(SENT) == 1,
   len(SENT))

# ---- the "we hit a snag" email -----------------------------------------------------------
SENT.clear()
boost2 = fresh_boost(db, address="55 Market Street, Redding, CA", email="agent2@example.com")
ok("snag: first send goes", campaign_emails.incomplete(db, boost2, "the provider stopped", refunded=False) is True)
ok("snag: exactly one email", len(SENT) == 1, len(SENT))
_, subject, body = SENT[0]
low = body.lower()
ok("snag: never says failure", "fail" not in low, body)
ok("snag: never blames the agent", "nothing you did caused it" in low, body)
ok("snag: no refund claim when nothing was refunded", "refund" not in low, body)
ok("snag: tells them the team is on it", "team has been flagged" in low, body)
ok("snag: says the saved work is safe", "saved" in low, body)
ok("snag: promises the ready email", "email you the moment" in low, body)
ok("snag: subject does not say failure", "fail" not in subject.lower(), subject)
SENT.clear()
ok("snag: second call is a no-op", campaign_emails.incomplete(db, boost2, "again") is True and not SENT,
   len(SENT))

SENT.clear()
boost3 = fresh_boost(db, address="9 Pine Court, Redding, CA", email="agent3@example.com")
campaign_emails.incomplete(db, boost3, "x", refunded=True)
ok("snag: refunded build says so", "refunded" in SENT[0][2].lower(), SENT[0][2])

# ---- the team card -----------------------------------------------------------------------
task = buildroom_sync.flag(db, marker=f"build-stopped:boost-{boost2.id}",
                           title="Campaign build stopped: 55 Market Street", area="back_end",
                           notes="first stop")
ok("flag: one card written", task.id is not None)
ok("flag: card is blocked, not idle", task.status == "blocked", task.status)
ok("flag: card carries its marker", f"[flag:build-stopped:boost-{boost2.id}]" in (task.notes or ""))
again = buildroom_sync.flag(db, marker=f"build-stopped:boost-{boost2.id}",
                            title="ignored", notes="second stop")
ok("flag: same event reuses the card", again.id == task.id, (again.id, task.id))
ok("flag: the second stop is appended", "second stop" in (again.notes or ""), again.notes)
ok("flag: no duplicate row", db.query(BuildroomTask).filter(
    BuildroomTask.notes.contains(f"[flag:build-stopped:boost-{boost2.id}]")).count() == 1)

# ---- the engine's own report: email only when no post was written --------------------------
from app.api.engine import _tell_agent_and_team  # noqa: E402

SENT.clear()
boost4 = fresh_boost(db, address="1 Empty Road, Redding, CA", email="agent4@example.com")
_tell_agent_and_team(db, boost4, "provider stopped", {"refunded": True})
ok("engine: empty build emails the agent", len(SENT) == 1, len(SENT))
ok("engine: empty build flags the team", db.query(BuildroomTask).filter(
    BuildroomTask.notes.contains(f"[flag:build-stopped:boost-{boost4.id}]")).count() == 1)

SENT.clear()
boost5 = fresh_boost(db, address="2 Half Road, Redding, CA", email="agent5@example.com")
db.add(Post(boost_id=boost5.id, day=1, title="Day one", caption="Caption", client_status="draft"))
db.commit()
_tell_agent_and_team(db, boost5, "stopped at design", {"refunded": False})
ok("engine: a partly-built campaign does not say it is unbuilt", not SENT, len(SENT))
ok("engine: a partly-built campaign still reaches the board", db.query(BuildroomTask).filter(
    BuildroomTask.notes.contains(f"[flag:build-stopped:boost-{boost5.id}]")).count() == 1)

# ---- no provider --------------------------------------------------------------------------
# the real function, with no provider configured in this process
mail.send_email = REAL_SEND
boost6 = fresh_boost(db, address="3 Quiet Lane, Redding, CA", email="agent6@example.com")
ok("no provider: reports not sent instead of pretending", campaign_emails.ready(db, boost6) is False)
mail.send_email = lambda to, subject, body: SENT.append((to, subject, body)) or True

db.close()
print(f"{checks - failures}/{checks} checks passed")
raise SystemExit(1 if failures else 0)
