"""The Meta permissions Resmara asks for, in one place, for both dialogs.

Two dialogs ask Meta for permissions and they must never drift apart again:

  * **Connect Meta** (``app/api/oauth.py`` -> ``/api/oauth/meta/connect``), which sends
    ``META_SCOPES``;
  * **Log in with Facebook** (``app/services/facebook_login.py`` -> ``/api/auth/facebook/start``),
    which sent ``FB_LOGIN_SCOPES``, defaulting to ``public_profile,email``.

On 30 Nov 2026 the second one broke every sign-in: app 1135911812356864 uses *Facebook Login for
Business*, and Meta refuses a dialog that asks for no use-case permission with
"This app isn't available. This app needs at least one supported permission." The login dialog
now defaults to the same list Connect Meta sends - one pop-up both signs the customer in and
connects their Page, Instagram and ad account - and a deploy with neither variable set still asks
for the permissions App Review is recording.

Both readers take the environment at call time, so a value changed on the service applies without
the module having been imported with an older one. Configuration still wins, deliberately: Meta
fails the WHOLE dialog with *Invalid Scopes* if one permission is not enabled for the app, so the
list stays an operational decision and the code never adds to it on its own.
"""
from __future__ import annotations

import os

# The permissions the app's use cases entitle it to, in the order the App Review videos show.
# public_profile is granted automatically and is not asked for; a business permission is required.
DEFAULT_SCOPES: tuple = (
    "ads_management", "business_management", "pages_read_engagement", "pages_show_list",
    "pages_manage_posts", "instagram_basic", "instagram_content_publish",
    "read_insights", "ads_read", "pages_manage_ads", "instagram_manage_insights",
    "instagram_manage_comments", "pages_read_user_content",
    "email",
)

# A permission that only exists with the business use cases. Meta's dialog refuses to open at all
# without one, which is the failure this module exists to prevent.
BUSINESS_SCOPES = frozenset({
    "ads_management", "ads_read", "business_management", "pages_manage_ads",
    "pages_manage_posts", "pages_read_engagement", "pages_show_list", "pages_read_user_content",
    "read_insights", "instagram_basic", "instagram_content_publish",
    "instagram_manage_comments", "instagram_manage_insights",
})


def parse(raw: str) -> list:
    """A comma separated list from the environment, trimmed, de-duplicated, order kept."""
    out: list = []
    for part in str(raw or "").replace("\n", ",").split(","):
        scope = part.strip()
        if scope and scope not in out:
            out.append(scope)
    return out


def consent_scopes() -> list:
    """What Connect Meta asks for: ``META_SCOPES`` when set, else the app's own list."""
    return parse(os.getenv("META_SCOPES", "")) or list(DEFAULT_SCOPES)


def login_scopes() -> list:
    """What Log in with Facebook asks for.

    Defaults to the *same* list as Connect Meta rather than to identity-only, because Facebook
    Login for Business will not open a dialog that asks for no business permission, and because
    signing in with Facebook is meant to connect Meta in the same pop-up (Engine 1 Part A).
    """
    return parse(os.getenv("FB_LOGIN_SCOPES", "")) or consent_scopes()
