import os
from pathlib import Path
from typing import ClassVar
from pydantic_settings import BaseSettings
from dotenv import load_dotenv
from app.core.meta_scopes import consent_scopes as _meta_consent_scopes

# Load this app's own .env first, whatever directory uvicorn was started from. The bare
# load_dotenv() used to follow that with a search upward from the working directory, which on
# this Mac found /Users/dan/.env - a stray file from September holding a Stripe key. Any test or
# script run from a fresh clone (a worktree has no .env of its own) silently inherited it, and
# the billing tests failed in ways that had nothing to do with billing. Project files only.
load_dotenv(Path(__file__).resolve().parents[2] / ".env")
load_dotenv(Path.cwd() / ".env")

class Settings(BaseSettings):
    SECRET_KEY: str = os.getenv("SECRET_KEY", "resmara-dev-secret-key-change-in-prod")
    ALGORITHM: str = "HS256"
    # How long a sign-in lasts. One hour was shorter than a campaign takes to build, so a
    # customer was signed out mid-setup and the next request came back "Could not validate
    # credentials" - which reads as a Meta failure. Seven days covers a 14-day campaign
    # being set up across a couple of sittings; override with ACCESS_TOKEN_EXPIRE_MINUTES.
    ACCESS_TOKEN_EXPIRE_MINUTES: int = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "10080"))
    DATABASE_URL: str = os.getenv("DATABASE_URL", "sqlite:///./resmara.db")
    ENV: str = os.getenv("RESMARA_ENV", "development")
    OPENAI_API_KEY: str = os.getenv("OPENAI_API_KEY", "")
    OPENAI_MODEL: str = os.getenv("RESMARA_OPENAI_MODEL", "gpt-4.1-mini")
    # Content-engine models, verbatim from the handoff spec (docs 10/11/12):
    # R1/R3 research + R4 plan = responses/chat on the big model, R2 brand = the mini model,
    # D1 design = image edit, C1 check = vision. Each is overridable without a code change.
    OPENAI_MODEL_RESEARCH: str = os.getenv("RESMARA_MODEL_RESEARCH", "gpt-5.5")
    OPENAI_MODEL_PLAN: str = os.getenv("RESMARA_MODEL_PLAN", "gpt-5.5")
    OPENAI_MODEL_BRAND: str = os.getenv("RESMARA_MODEL_BRAND", "gpt-5.4-mini")
    OPENAI_MODEL_DESIGN: str = os.getenv("RESMARA_MODEL_DESIGN", "gpt-image-2.6-sunburst")
    OPENAI_MODEL_CHECK: str = os.getenv("RESMARA_MODEL_CHECK", "gpt-5.4-mini")
    # Photo tagging is the one job that needs eyes. A text-only model cannot tag a photo, so
    # this names the vision model explicitly when the engine's default has none.
    OPENAI_MODEL_VISION: str = os.getenv("RESMARA_MODEL_VISION", "")
    # Offline/mock mode: no outbound OpenAI or Meta calls, deterministic fixtures.
    # Never silently on in production — the engine reports source="offline" when it is.
    SIMULATE: bool = os.getenv("RESMARA_SIMULATE", "").lower() in ("1", "true", "yes")

    # Private beta: the site is on a public domain before launch, so creating an account is
    # gated. Either the address is on the allowlist, or the caller knows SIGNUP_CODE. Both
    # unset = open signup (local development and tests). See app/services/access.py.
    # ADMIN_EMAILS is a pass for the operators only — it never gates anyone else out.
    SIGNUP_EMAILS: str = os.getenv("RESMARA_SIGNUP_EMAILS", "")
    SIGNUP_CODE: str = os.getenv("RESMARA_SIGNUP_CODE", "")

    # Search engines. Off until launch: an open signup (live testing) is not the same as
    # wanting a half-built product indexed, and robots.txt used to ride on the beta gate.
    INDEXABLE: bool = os.getenv("RESMARA_INDEXABLE", "").lower() in ("1", "true", "yes")

    # Owners. An address here can always sign up (no invite code) and comes out of
    # registration as an operator, and an existing account on this list is promoted at
    # login — so adding a second operator is an env-var edit, not a database script.
    ADMIN_EMAILS: str = os.getenv("RESMARA_ADMIN_EMAILS", "")

    # Where this app is publicly reachable. Needed for Meta callbacks AND for Instagram,
    # which fetches post media by URL (Graph has no direct file upload for IG feed posts).
    # Hosts that inject their own public origin need no configuration at all: Render sets
    # RENDER_EXTERNAL_URL, Railway RAILWAY_PUBLIC_DOMAIN. A reverse-proxied box sets the var.
    PUBLIC_BASE_URL: str = (
        os.getenv("RESMARA_PUBLIC_BASE_URL")
        or os.getenv("RENDER_EXTERNAL_URL")
        or (os.getenv("RAILWAY_PUBLIC_DOMAIN") and "https://" + os.getenv("RAILWAY_PUBLIC_DOMAIN"))
        or "https://sport.taila73942.ts.net/resmara"
    ).rstrip("/")

    # Graph API. Base is overridable so tests can point at a local mock server.
    META_API_VERSION: str = os.getenv("META_API_VERSION", "v26.0")
    GRAPH_API_BASE: str = os.getenv("GRAPH_API_BASE", "")
    # Page + IG account the Boost posts to when the ad account row doesn't carry them.
    META_PAGE_ID: str = os.getenv("META_PAGE_ID", "")
    META_IG_ID: str = os.getenv("META_IG_ID", "")
    # Bearer for the scheduler-triggered publisher/report entrypoints.
    PUBLISH_TOKEN: str = os.getenv("RESMARA_PUBLISH_TOKEN", "")
    TIKTOK_CLIENT_ID: str = os.getenv("TIKTOK_CLIENT_ID", "")
    TIKTOK_CLIENT_SECRET: str = os.getenv("TIKTOK_CLIENT_SECRET", "")
    GOOGLE_CLIENT_ID: str = os.getenv("GOOGLE_CLIENT_ID", "")
    GOOGLE_CLIENT_SECRET: str = os.getenv("GOOGLE_CLIENT_SECRET", "")

    # The Team room's Releases page reads the deploy mirror and the host. Both are read-only
    # credentials: a GitHub token that can see pull requests, and a Render key scoped to the
    # service. Unset means the page says it cannot reach them, not that nothing shipped.
    GITHUB_TOKEN: str = os.getenv("RESMARA_GITHUB_TOKEN", "")
    GITHUB_REPO: str = os.getenv("RESMARA_GITHUB_REPO", "resmaraai/resmara-deploy")
    RENDER_API_KEY: str = os.getenv("RESMARA_RENDER_API_KEY", "")
    RENDER_SERVICE_ID: str = os.getenv("RESMARA_RENDER_SERVICE_ID", "")
    # The clock is a second service with its own image, and Render never redeploys a cron job on a
    # commit. Its id is what lets the web service keep the two on the same build (clock_image.py).
    RENDER_CRON_SERVICE_ID: str = os.getenv("RESMARA_RENDER_CRON_SERVICE_ID", "")
    RENDER_GIT_COMMIT: str = os.getenv("RENDER_GIT_COMMIT", "")
    RENDER_API_BASE: str = os.getenv("RESMARA_RENDER_API_BASE", "https://api.render.com/v1")
    # A free PageSpeed Insights key: anonymous calls are rate-limited to the point of a 429.
    PAGESPEED_KEY: str = os.getenv("RESMARA_PAGESPEED_KEY", "")
    GITHUB_API_BASE: str = os.getenv("RESMARA_GITHUB_API_BASE", "https://api.github.com")
    # Pull-request preview environments are created by Render for pull requests opened against
    # the repository the Blueprint is linked to — which is the code repo, not the deploy mirror.
    # The build room's Preview button asks GitHub for the deployment on the PR's head commit, and
    # a preview link is short-lived, so the answer is cached for a minute rather than trusted.
    PREVIEW_REPO: str = os.getenv("RESMARA_PREVIEW_REPO", "resmaraai/resmara")
    PREVIEW_CACHE_SECONDS: int = int(os.getenv("RESMARA_PREVIEW_CACHE_SECONDS", "60"))

    # Models that must not be used for this workload, whatever the env says. glm-5.3 spent its
    # entire output budget on the trace and returned empty content on the hosted endpoint, and
    # it costs several times a flash model per call. Dan's rule: deepseek for anything that
    # needs AI. A stale env var must not quietly put it back.
    RETIRED_MODELS: ClassVar[tuple] = ("glm",)

    @property
    def research_model(self) -> str:
        """The model for research, style and the supporting plan calls.

        Falls back to the plan model when the configured name is empty or retired, so the
        engine builds with the model that is proven to answer, instead of the one that is
        merely configured.
        """
        name = (self.OPENAI_MODEL_RESEARCH or "").strip()
        if not name or name.lower().startswith(self.RETIRED_MODELS):
            return (self.OPENAI_MODEL_PLAN or "").strip() or name
        return name

    @property
    def graph_base(self) -> str:
        return self.GRAPH_API_BASE or f"https://graph.facebook.com/{self.META_API_VERSION}"

    UPLOAD_DIR: str = os.getenv("UPLOAD_DIR", "./uploads")
    META_CLIENT_ID: str = os.getenv("META_CLIENT_ID", "")
    META_CLIENT_SECRET: str = os.getenv("META_CLIENT_SECRET", "")
    # The app is mounted behind the router at /resmara/, so the callback must carry
    # that prefix or Meta's redirect 404s. Override with META_REDIRECT_URI for a real domain.
    META_REDIRECT_URI: str = os.getenv("META_REDIRECT_URI") or PUBLIC_BASE_URL + "/api/oauth/meta/callback"
    # Engine 1 Part A: "Log in with Facebook" needs its own callback, because Facebook refuses a
    # redirect URI that is not registered on the app. Scopes are the identity only - the Page,
    # Instagram and ad permissions are added here once Meta's App Review grants them.
    FB_LOGIN_REDIRECT_URI: str = os.getenv("FB_LOGIN_REDIRECT_URI") or PUBLIC_BASE_URL + "/api/auth/facebook/callback"
    # Log in with Facebook asks for the permissions Connect Meta asks for (app/core/meta_scopes.py).
    # Facebook Login for Business refuses a dialog that asks only for identity scopes - "This app
    # needs at least one supported permission" - which locked every sign-in out on 30 Nov 2026.
    # Override only when the Meta app's use cases actually change, never to trim the dialog.
    FB_LOGIN_SCOPES: str = os.getenv("FB_LOGIN_SCOPES", "") or ",".join(_meta_consent_scopes())
    TIKTOK_CLIENT_ID: str = os.getenv("TIKTOK_CLIENT_ID", "")
    TIKTOK_CLIENT_SECRET: str = os.getenv("TIKTOK_CLIENT_SECRET", "")
    GOOGLE_CLIENT_ID: str = os.getenv("GOOGLE_CLIENT_ID", "")
    GOOGLE_CLIENT_SECRET: str = os.getenv("GOOGLE_CLIENT_SECRET", "")

    # --- Engine 9 · Marketing ---------------------------------------------------
    # Mailchimp (Resmara's own account). One API key, which carries its data-centre suffix
    # (e.g. "abc123-us21"); the audience id names the "Resmara clients" list. Unset means the
    # Email campaigns page says "not connected" rather than pretending a list is empty.
    MAILCHIMP_API_KEY: str = os.getenv("MAILCHIMP_API_KEY", "")
    MAILCHIMP_AUDIENCE_ID: str = os.getenv("MAILCHIMP_AUDIENCE_ID", "")
    # The two costs that cannot be measured from here; Settings can override them.
    MAILCHIMP_MONTHLY_USD: str = os.getenv("MAILCHIMP_MONTHLY_USD", "")
    MARKETING_HOSTING_MONTHLY_USD: str = os.getenv("MARKETING_HOSTING_MONTHLY_USD", "")

settings = Settings()
