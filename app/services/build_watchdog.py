"""A build that a restart killed must not go on looking alive.

A deploy, a crash or a Render restart replaces the process, and the background task that was
writing the campaign goes with it. Everything the app knows about a build lives in the events
table, so nothing is left to notice the death: the only detector was a fifteen-minute deadline
inside /build-status, and only when someone happened to poll. That is how a real campaign sat on
"Team Review" with fourteen posts and no designs at 12:49 while a deploy had landed one second
after the design step began — no error, no email, no card in the build room, and an agent looking
at a campaign that would never finish.

`adopt_orphaned_builds` runs once at startup, before the app answers a request. Any boost whose
newest build event is a start or a progress note written by an *earlier* process is marked failed
with the true reason, through the same path a failed build already takes (status, event, refund
when paid, build-room card). The campaign is then honestly retryable instead of quietly dead.
"""
from __future__ import annotations

import time
from datetime import timezone

from app.db.session import Boost, Event, SessionLocal

# The events that tell a build's story, in order. Same tuple the API reads status from.
LIFECYCLE_EVENTS = ("build_started", "build_progress", "campaign_built", "error")
RUNNING_EVENTS = ("build_started", "build_progress")

ORPHAN_REASON = (
    "the server restarted while this campaign was being built (a deploy landed mid-build), "
    "so the build stopped where it was; nothing was published"
)


def _latest_lifecycle(db, boost_id: int):
    return (db.query(Event)
            .filter(Event.boost_id == boost_id, Event.event_type.in_(LIFECYCLE_EVENTS))
            .order_by(Event.id.desc())
            .first())


async def adopt_orphaned_builds(process_started_at: float | None = None) -> list[int]:
    """Mark every build a previous process left running. Returns the boost ids adopted.

    `process_started_at` is when this process came up (epoch seconds). A build whose newest event
    is older than that belonged to a process that no longer exists: this one never started it, so
    nothing is going to finish it. A build started after it is this process's own and is left
    alone.

    Async because the failure path refunds a paid build, and that refund is awaited: called from
    the startup hook we are already inside the event loop, where `asyncio.run` refuses to run and
    the money would never come back.
    """
    from app.api.engine import _mark_interrupted_async  # late: the API owns the failure vocabulary

    started = process_started_at if process_started_at is not None else time.time()
    db = SessionLocal()
    adopted: list[int] = []
    try:
        rows = (db.query(Event.boost_id)
                .filter(Event.event_type.in_(RUNNING_EVENTS))
                .order_by(Event.id.desc())
                .limit(400)
                .all())
        seen: set[int] = set()
        for (boost_id,) in rows:
            if boost_id in seen:
                continue
            seen.add(boost_id)
            last = _latest_lifecycle(db, boost_id)
            if last is None or last.event_type not in RUNNING_EVENTS:
                continue  # it finished, or a failure was already recorded
            when = last.created_at
            if when is None:
                continue
            if when.tzinfo is None:
                when = when.replace(tzinfo=timezone.utc)
            if when.timestamp() >= started:
                continue  # this process started it; leave the run alone
            boost = db.query(Boost).filter(Boost.id == boost_id).first()
            if boost is None:
                continue
            await _mark_interrupted_async(db, boost, ORPHAN_REASON)
            adopted.append(boost_id)
    finally:
        db.close()
    return adopted
