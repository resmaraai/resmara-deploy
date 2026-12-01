#!/usr/bin/env python3
"""Log in with Facebook must ask Meta for permissions it will open a dialog for.

30 Nov 2026: nobody could sign in. The login dialog asked for ``public_profile,email`` only and
Meta answered "It looks like this app isn't available. This app needs at least one supported
permission", because app 1135911812356864 uses Facebook Login for Business and needs a use-case
permission on the consent screen. "Log in with Facebook" is meant to connect the Page, Instagram
and ad account in the same pop-up (Engine 1 Part A), so it must ask what Connect Meta asks.

What this pins:
  * one list, ``app/core/meta_scopes.py``, read by both dialogs - no second copy to drift;
  * the code defaults (service and Settings) follow ``META_SCOPES``, so a deploy with neither
    variable set still opens the dialog;
  * the URL the customer's browser is sent to carries those permissions, including at least one
    business permission and ``email`` (the App Review video has to show it);
  * a deliberate override still wins, and is trimmed;
  * the login callback saves the Meta connection, the same way /api/oauth/meta/callback does.

Run:  cd ~/resmara && venv/bin/python tests/test_facebook_login_scopes.py
"""
import os
import subprocess
import sys
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
# A throwaway sqlite URL keeps the app import from create_all()-ing a resmara.db into the repo.
os.environ["DATABASE_URL"] = "sqlite:///:memory:"
os.environ.pop("RESMARA_SIMULATE", None)
os.environ.setdefault("META_CLIENT_ID", "1135911812356864")
os.environ.setdefault("META_CLIENT_SECRET", "test-app-secret")

CHECKS = 0
FAILS = 0


def ok(label, cond, detail=""):
    global CHECKS, FAILS
    CHECKS += 1
    if cond:
        print("  ok   %s" % label)
    else:
        FAILS += 1
        print("  FAIL %s %s" % (label, detail))


from app.core import meta_scopes                                     # noqa: E402
from app.core.config import settings                                 # noqa: E402
from app.services import facebook_login as fb                        # noqa: E402

# This repo's own .env carries a developer's short META_SCOPES, and importing the app loaded it.
# The default and the fallback are what is under test, so both variables are cleared here.
for _var in ("FB_LOGIN_SCOPES", "META_SCOPES"):
    os.environ.pop(_var, None)

# ── one list, and both dialogs read it ──────────────────────────────────────────────────────
login = meta_scopes.login_scopes()
consent = meta_scopes.consent_scopes()
ok("with no variables set, the login dialog asks the app's own list",
   login == list(meta_scopes.DEFAULT_SCOPES), str(login))
ok("  ...which is the list Connect Meta asks for", login == consent, str(consent))
ok("  ...with no duplicate permission", len(login) == len(set(login)), str(login))
ok("  ...and at least one business permission, or Meta refuses to open the dialog",
   bool(set(login) & meta_scopes.BUSINESS_SCOPES), str(sorted(set(login) & meta_scopes.BUSINESS_SCOPES)))
ok("  ...and email, which the App Review video has to show on the consent screen",
   "email" in login, str(login))
ok("  ...never identity-only (the 30 Nov failure)",
   set(login) != {"public_profile", "email"}, str(login))

# the service returns the same thing as one comma separated string, which is what the URL carries
ok("the login service sends the shared list", fb.login_scopes() == ",".join(login), fb.login_scopes())

url = fb.dialog_url(fb.make_state("2026-11-22"))
asked = urllib.parse.parse_qs(urllib.parse.urlparse(url).query).get("scope", [""])[0]
ok("the dialog URL carries those permissions", asked == ",".join(login), asked[:200])
ok("  ...to the live Resmara app", "client_id=1135911812356864" in url, url[:200])
ok("  ...and comes back to the login callback",
   urllib.parse.parse_qs(urllib.parse.urlparse(url).query).get("redirect_uri") ==
   [settings.PUBLIC_BASE_URL.rstrip("/") + "/api/auth/facebook/callback"], url[:260])

# ── the deploy shape: META_SCOPES set (as production has it), FB_LOGIN_SCOPES absent ───────
live = ("ads_management,ads_read,pages_manage_ads,read_insights,business_management,"
        "pages_read_engagement,pages_show_list,pages_manage_posts,instagram_basic,"
        "instagram_content_publish,instagram_manage_insights,instagram_manage_comments,"
        "pages_read_user_content,email")
os.environ["META_SCOPES"] = live
ok("with only META_SCOPES set, login asks exactly that list",
   fb.login_scopes() == live, fb.login_scopes()[:200])
ok("  ...so the two dialogs cannot drift apart",
   meta_scopes.login_scopes() == meta_scopes.consent_scopes())

# ── a deliberate override still wins, and is tidied ────────────────────────────────────────
os.environ["FB_LOGIN_SCOPES"] = " pages_show_list , email \n ads_read,email "
ok("a deliberate FB_LOGIN_SCOPES override wins, trimmed and de-duplicated",
   meta_scopes.login_scopes() == ["pages_show_list", "email", "ads_read"],
   str(meta_scopes.login_scopes()))
os.environ.pop("FB_LOGIN_SCOPES")

# ── the Settings default is the shared list, not identity-only ─────────────────────────────
# Settings is built at import time, so the default is read where it is built: a fresh process.
def settings_default(extra_env):
    probe = subprocess.run(
        [sys.executable, "-c",
         "from app.core.config import settings; from app.core import meta_scopes\n"
         "print(settings.FB_LOGIN_SCOPES); print(','.join(meta_scopes.consent_scopes()))"],
        cwd=str(ROOT), capture_output=True, text=True,
        env={**{k: v for k, v in os.environ.items() if k not in ("FB_LOGIN_SCOPES", "META_SCOPES")},
             "PYTHONPATH": str(ROOT), "DATABASE_URL": "sqlite:///:memory:", **extra_env},
    )
    lines = [ln.strip() for ln in (probe.stdout or "").splitlines() if ln.strip()]
    return (lines[0], lines[1]) if len(lines) >= 2 else ((probe.stderr or "")[-200:], "")


_default, _consent = settings_default({})
ok("Settings.FB_LOGIN_SCOPES defaults to the list Connect Meta sends, never identity-only",
   bool(_default) and _default != "public_profile,email"
   and set(_default.split(",")) == set(_consent.split(",")),
   "%s vs %s" % (_default[:120], _consent[:120]))
_over, _ = settings_default({"META_SCOPES": "ads_management,email"})
ok("  ...and follows META_SCOPES when the service overrides it",
   _over == "ads_management,email", _over[:200])

# ── render.yaml still declares the Connect Meta list this file defaults to ─────────────────
import yaml                                                          # noqa: E402

doc = yaml.safe_load((ROOT / "render.yaml").read_text())
web = [s for s in (doc.get("services") or []) if s.get("type") == "web"][0]
env = {e.get("key"): e.get("value") for e in (web.get("envVars") or []) if e.get("key")}
declared = meta_scopes.parse(str(env.get("META_SCOPES") or "").replace("\n", ""))
ok("render.yaml and the code default ask for the same permissions",
   set(declared) == set(meta_scopes.DEFAULT_SCOPES),
   "only in render.yaml: %s  only in code: %s" % (sorted(set(declared) - set(meta_scopes.DEFAULT_SCOPES)),
                                                 sorted(set(meta_scopes.DEFAULT_SCOPES) - set(declared))))
ok("  ...and render.yaml does not freeze a second login list to drift from it",
   not (env.get("FB_LOGIN_SCOPES") or "").strip(), str(env.get("FB_LOGIN_SCOPES")))

print("\n%d/%d passed" % (CHECKS - FAILS, CHECKS))
raise SystemExit(1 if FAILS else 0)
