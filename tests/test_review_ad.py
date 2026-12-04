"""The campaign's ad, on the campaign page.

The 1 Dec meeting with Adam produced one finding the review screen could not have shown:
"no digital ad was built at all". The ad's hook graphics were in the store, but the API never
answered "what is this campaign's ad?" - only the built-in sample campaigns ever drew one - so
a real campaign showed fourteen posts and no ad. These checks pin the answer:

  * GET /api/boosts/{id}/ad returns the copy, the three hooks and their 6 graphics;
  * every hook carries its own 4:5 and 9:16 image, and the images are the plan's own;
  * a locked (unpaid) campaign gets no creative back;
  * another account cannot read someone else's ad;
  * a campaign with no ad graphics says so instead of returning an empty card.
"""
import os
import sys
import tempfile

_tmp = tempfile.NamedTemporaryFile(prefix="resmara-ad-", suffix=".db", delete=False)
_tmp.close()
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp.name}"
os.environ["RESMARA_ADMIN_EMAILS"] = "owner@example.com"
os.environ["RESMARA_SIGNUP_CODE"] = "beta-code-123"
os.environ["RESMARA_SIGNUP_EMAILS"] = ""
for _key in ("RESEND_API_KEY", "SMTP_HOST", "SMTP_USER", "MAIL_FROM", "OPENAI_API_KEY",
             "RESMARA_ENGINE_API_KEY", "RESMARA_ENGINE_BASE_URL"):
    os.environ.pop(_key, None)

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from app.db.session import Base, engine, SessionLocal, Ad, Boost, User  # noqa: E402
from app.db.migrate import migrate  # noqa: E402

Base.metadata.create_all(bind=engine)
migrate()

client = TestClient(app)
FAILS = []


def check(name, ok, detail=""):
    print(("ok   " if ok else "FAIL ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok:
        FAILS.append(name)


def login(email, password="long enough"):
    token = client.post("/api/auth/login", data={"username": email,
                                                 "password": password}).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


client.post("/api/auth/register", json={"terms_accepted": True, "email": "agent@example.com",
                                        "password": "long enough", "name": "Agent",
                                        "invite_code": "beta-code-123"})
client.post("/api/auth/register", json={"terms_accepted": True, "email": "other@example.com",
                                        "password": "long enough", "name": "Other",
                                        "invite_code": "beta-code-123"})
AGENT = login("agent@example.com")
OTHER = login("other@example.com")

HOOKS = [
    {"hook": "Have you seen a pool like this?", "primaryText": "A pool with the hill behind it.",
     "headline": "892 Coggins Street", "description": "", "ctaButton": "Learn more",
     "photoFile": "pool.jpg", "backedBy": "pool",
     "images": {"4:5": "/uploads/post-00-pool45.png", "9:16": "/uploads/post-00-pool916.png"}},
    {"hook": "This kitchen doesn't look like the rest", "primaryText": "The kitchen is the surprise.",
     "headline": "892 Coggins Street", "description": "", "ctaButton": "Learn more",
     "photoFile": "kitchen.jpg", "backedBy": "kitchen",
     "images": {"4:5": "/uploads/post-00-kit45.png", "9:16": "/uploads/post-00-kit916.png"}},
    {"hook": "The driveway is the first clue", "primaryText": "Three cars, no shuffling.",
     "headline": "892 Coggins Street", "description": "", "ctaButton": "Learn more",
     "photoFile": "drive.jpg", "backedBy": "driveway",
     "images": {"4:5": "/uploads/post-00-drive45.png", "9:16": "/uploads/post-00-drive916.png"}},
]

db = SessionLocal()
user = db.query(User).filter(User.email == "agent@example.com").first()
boost = Boost(user_id=user.id, address="892 Coggins Street, Redding, CA 96003",
              stage="PENDING", campaign_days=14, ad_budget_usd=50,
              plan={"ad": {"primaryText": "Start at the front approach.",
                           "headline": "Come see Coggins Street",
                           "description": "Private showing available",
                           "ctaButton": "Learn more",
                           "placements": "Facebook and Instagram feeds, Marketplace, Stories and Reels",
                           "creativeDays": [1, 8, 13], "hooks": HOOKS}})
db.add(boost)
db.commit()
db.add(Ad(boost_id=boost.id, kind="photo", primary_text="Start at the front approach.",
          headline="Come see Coggins Street", description="Private showing available",
          cta_button="Learn more", status="draft"))
db.commit()
BOOST_ID = boost.id
UID = user.id
db.close()

print("\n[the ad the campaign page reads]")
r = client.get(f"/api/boosts/{BOOST_ID}/ad", headers=AGENT)
check("200 for the campaign's owner", r.status_code == 200, r.text[:300])
ad = r.json() if r.status_code == 200 else {}
check("the copy is the plan's copy", ad.get("primary_text") == "Start at the front approach.", str(ad.get("primary_text")))
check("the headline comes back", ad.get("headline") == "Come see Coggins Street", str(ad.get("headline")))
check("the CTA comes back", ad.get("cta_button") == "Learn more", str(ad.get("cta_button")))
check("the ad is a photo carousel (no video on this listing)", ad.get("format") == "carousel", str(ad.get("format")))
check("three hook versions come back", len(ad.get("hooks") or []) == 3, str(len(ad.get("hooks") or [])))
check("all six hook graphics come back", len(ad.get("images") or []) == 6, str(ad.get("images")))
check("every hook carries its own 4:5 and 9:16 image",
      all(h.get("image_45") and h.get("image_916") for h in ad.get("hooks") or []),
      str([(h.get("image_45"), h.get("image_916")) for h in ad.get("hooks") or []]))
check("the hooks are not the same picture three times",
      len({h.get("image_45") for h in ad.get("hooks") or []}) == 3,
      str([h.get("image_45") for h in ad.get("hooks") or []]))
check("the ad hours are the platform rule", ad.get("hours") == "6 AM to 11 PM", str(ad.get("hours")))
check("the campaign's own budget comes back", ad.get("budget_usd") == 50, str(ad.get("budget_usd")))

print("\n[someone else's campaign]")
r = client.get(f"/api/boosts/{BOOST_ID}/ad", headers=OTHER)
check("404 for another account", r.status_code == 404, str(r.status_code))

print("\n[a campaign with no ad graphic]")
db = SessionLocal()
bare = Boost(user_id=UID, address="1 Nowhere Lane", stage="PENDING", campaign_days=14,
             ad_budget_usd=50, plan={})
db.add(bare)
db.commit()
BARE_ID = bare.id
db.close()
r = client.get(f"/api/boosts/{BARE_ID}/ad", headers=AGENT)
check("200 with no creative", r.status_code == 200, r.text[:200])
bare_ad = r.json() if r.status_code == 200 else {}
check("no images", bare_ad.get("images") == [], str(bare_ad.get("images")))
check("it says why instead of showing an empty card",
      "No ad graphic" in str(bare_ad.get("note") or ""), str(bare_ad.get("note")))

print("\n[a built campaign that has not been paid for stays blurred]")
db = SessionLocal()
from app.db.session import Post, Event  # noqa: E402
paid_test = db.query(Boost).filter(Boost.id == BOOST_ID).first()
paid_test.stage = "PENDING"
db.add(Post(boost_id=paid_test.id, day=1, slot=1, kind="static", caption="c",
            image_url="/uploads/post-01.png", publish_status="scheduled"))
db.add(Event(user_id=UID, boost_id=paid_test.id, event_type="campaign_built",
              payload={"posts": 14}))
db.commit()
locked_now = db.query(Boost).filter(Boost.id == BOOST_ID).first()
locked_now.stage = "APPROVED"
db.commit()
db.close()
r = client.get(f"/api/boosts/{BOOST_ID}/ad", headers=AGENT)
locked_ad = r.json() if r.status_code == 200 else {}
check("the unpaid campaign comes back locked", r.status_code == 200 and locked_ad.get("locked") is True,
      str(r.status_code) + " " + str(locked_ad.get("locked")))
check("no creative is handed to an unpaid campaign", locked_ad.get("images") == []
      and locked_ad.get("hooks") == [], str(locked_ad.get("images")))

print(f"\n{len(FAILS)} failed")
if FAILS:
    print("FAILURES: " + ", ".join(FAILS))
    sys.exit(1)
print("ALL REVIEW-AD CHECKS PASSED")
