"""Posts are drawn three at a time, and the calendar keeps the plan's order.

1 Dec meeting with Adam: a full campaign build took 17 minutes, one post at a time at roughly
50 seconds a post. Both agreed the fix is ~3 posts at a time, with 10 at a time risking the
provider's rate limit. These checks pin the behaviour without spending anything: `_edit` and
`check_design` are stood in for, and what is measured is how many calls are in flight at once
and that the results still come back in day order.

Run:  python tests/test_design_parallel.py
"""
import asyncio
import io
import os
import sys

os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PIL import Image  # noqa: E402

from app.services import design  # noqa: E402

FAILS = []


def check(name, ok, detail=""):
    print(("ok   " if ok else "FAIL ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok:
        FAILS.append(name)


def jpeg(color=(180, 160, 140)):
    buf = io.BytesIO()
    Image.new("RGB", (240, 320), color).save(buf, format="JPEG", quality=80)
    return buf.getvalue()


PHOTO = jpeg()
state = {"active": 0, "peak": 0, "order": []}


async def fake_edit(files, brief, *, model_name=""):
    state["active"] += 1
    state["peak"] = max(state["peak"], state["active"])
    await asyncio.sleep(0.02)
    state["active"] -= 1
    # Each design carries the overlay it was asked for, so order can be checked end to end.
    return jpeg()


async def fake_check(designed, expected, also_allowed=None):
    return {"ok": True}


def run_case(posts, concurrency):
    state.update(active=0, peak=0)
    os.environ["RESMARA_DESIGN_CONCURRENCY"] = str(concurrency)
    design.model = lambda: "gpt-image-test"
    design.design_available = lambda: True
    design._edit = fake_edit
    design.check_design = fake_check
    plan_posts = [{"overlay": f"Day {i}", "day": i, "photo_file": "a.jpg"} for i in range(1, posts + 1)]
    out = asyncio.run(design.design_posts(plan_posts, object(), {},
                                          photo_for=lambda post: (PHOTO, "image/jpeg")))
    return out


print("\n[three at a time by default]")
out = run_case(9, 3)
check("every post came back designed", len(out["designed"]) == 9, str(len(out["designed"])))
check("never more than three calls in flight", state["peak"] == 3, str(state["peak"]))
check("the results are in plan order, not finish order",
      [d["index"] for d in out["designed"]] == list(range(9)),
      str([d["index"] for d in out["designed"]]))
check("nine calls were reported", out["calls"] == 9, str(out["calls"]))

print("\n[one at a time still available]")
out = run_case(5, 1)
check("serial keeps a single call in flight", state["peak"] == 1, str(state["peak"]))
check("serial still designs every post", len(out["designed"]) == 5, str(len(out["designed"])))

print("\n[a missing photo is skipped, not drawn]")
os.environ["RESMARA_DESIGN_CONCURRENCY"] = "3"
design.model = lambda: "gpt-image-test"
design.design_available = lambda: True
design._edit = fake_edit
design.check_design = fake_check
state.update(active=0, peak=0)
rows = [{"overlay": "Day 1", "day": 1, "photo_file": "a.jpg"},
        {"overlay": "Day 2", "day": 2, "photo_file": "missing.jpg"}]
out = asyncio.run(design.design_posts(rows, object(), {},
                                      photo_for=lambda post: (PHOTO, "image/jpeg")
                                      if post.get("photo_file") == "a.jpg" else None))
check("the post with a photo is designed", [d["index"] for d in out["designed"]] == [0], str(out["designed"]))
check("the post without one is reported as skipped", [s["index"] for s in out["skipped"]] == [1], str(out["skipped"]))

print(f"\n{len(FAILS)} failed")
if FAILS:
    print("FAILURES: " + ", ".join(FAILS))
    sys.exit(1)
print("ALL DESIGN PARALLEL CHECKS PASSED")
