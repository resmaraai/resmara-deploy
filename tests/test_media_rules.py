"""Two rules from the 1 Dec meeting with Adam, pinned as functions.

  * The agent's headshot is never a listing photo. In that run the headshot was imported as a
    photo and became the main listing image, and it turned up across the posts.
  * The ad's three hook versions must not all be the same photograph. Every hook used to fall
    back to the gallery's first photo, so the "three hooks" were one picture three times.

Run:  python tests/test_media_rules.py
"""
import os
import sys
from types import SimpleNamespace

os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.services.content_engine import hook_photo_picker, listing_photos  # noqa: E402

FAILS = []


def check(name, ok, detail=""):
    print(("ok   " if ok else "FAIL ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok:
        FAILS.append(name)


def asset(filename, kind="photo", url="", original_name=""):
    return SimpleNamespace(filename=filename, kind=kind, url=url or f"/uploads/{filename}",
                           original_name=original_name)


print("\n[the agent's face is not a listing photo]")
gallery = [asset("front.jpg"), asset("kitchen.jpg"), asset("agent-headshot.jpg"),
           asset("pool.jpg"), asset("headshot.png", kind="headshot"),
           asset("portrait.jpg", url="/uploads/brand/al777-headshot-url.jpg")]
photos, dropped = listing_photos(gallery, {"headshotUrl": "https://cdn.example/brand/al777-headshot-url.jpg"})
names = [p.filename for p in photos]
check("the home's photos survive", names == ["front.jpg", "kitchen.jpg", "pool.jpg"], str(names))
check("the upload named as a headshot is dropped", "agent-headshot.jpg" not in names, str(names))
check("a row already marked headshot never enters the gallery", "headshot.png" not in names, str(names))
check("the brand kit's own headshot file is dropped", "portrait.jpg" not in names, str(names))
check("the dropped ones are reported", len(dropped) == 2, str([d.filename for d in dropped]))

print("\n[a gallery with only the headshot is honestly empty]")
photos, dropped = listing_photos([asset("agent-headshot.jpg")], {})
check("no photos, one dropped", photos == [] and len(dropped) == 1, str((photos, dropped)))

print("\n[three hooks, three different photographs]")
gallery = [asset("front.jpg"), asset("kitchen.jpg"), asset("pool.jpg"), asset("drive.jpg")]
named = {a.filename: a for a in gallery}
pick = hook_photo_picker(gallery, named, lambda a: b"bytes")
picks = [pick("")[0].filename for _ in range(3)]
check("no hook repeats the photograph before it", len(set(picks)) == 3, str(picks))
check("the first hook uses the gallery's lead photo", picks[0] == "front.jpg", str(picks))

print("\n[a hook that names its photo gets that one]")
pick = hook_photo_picker(gallery, named, lambda a: b"bytes")
first = pick("pool.jpg")[0].filename
second = pick("")[0].filename
check("the named photo wins", first == "pool.jpg", first)
check("the next hook does not repeat it", second != "pool.jpg", second)

print("\n[a photo with no bytes is passed over, not handed back empty]")
pick = hook_photo_picker(gallery, named, lambda a: None if a.filename == "front.jpg" else b"bytes")
got = pick("")[0]
check("an unreadable photo is skipped for a readable one", got.filename == "kitchen.jpg", got.filename)

print("\n[one photo in the gallery still produces an ad]")
single = [asset("only.jpg")]
pick = hook_photo_picker(single, {"only.jpg": single[0]}, lambda a: b"bytes")
check("the single photo is used rather than nothing", pick("")[0].filename == "only.jpg")

print(f"\n{len(FAILS)} failed")
if FAILS:
    print("FAILURES: " + ", ".join(FAILS))
    sys.exit(1)
print("ALL MEDIA RULES CHECKS PASSED")
