import os
from dotenv import load_dotenv

load_dotenv()


def _env(name: str, default: str = "") -> str:
    value = os.getenv(name, default).strip()
    # forgive common pasting mistakes: NAME=value, or the value wrapped in quotes
    if value.startswith(f"{name}="):
        value = value[len(name) + 1:].strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        value = value[1:-1].strip()
    return value


def origins(value: str) -> list[str]:
    return [o.strip().rstrip("/") for o in value.split(",") if o.strip()]


def api_docs_enabled(env=None) -> bool:
    """Swagger, ReDoc and openapi.json (a map of every route, admin ones included) are for development: off on Railway
    unless API_DOCS=true is set there."""
    env = os.environ if env is None else env
    on_railway = any(env.get(k) for k in ("RAILWAY_ENVIRONMENT", "RAILWAY_PROJECT_ID", "RAILWAY_PUBLIC_DOMAIN"))
    return str(env.get("API_DOCS", "")).strip().lower() == "true" or not on_railway


class Settings:
    SUPABASE_URL = _env("SUPABASE_URL")
    SUPABASE_SERVICE_KEY = _env("SUPABASE_SERVICE_KEY")

    KITE_API_KEY = _env("KITE_API_KEY")
    KITE_API_SECRET = _env("KITE_API_SECRET")
    # Optional automatic daily login (see kite_auto.py). Leave empty to log in by hand.
    KITE_USER_ID = _env("KITE_USER_ID")
    KITE_PASSWORD = _env("KITE_PASSWORD")
    KITE_TOTP_SECRET = _env("KITE_TOTP_SECRET")
    KITE_AUTO_LOGIN_AT = _env("KITE_AUTO_LOGIN_AT", "08:00")        # IST, after Kite's ~6 am token reset
    KITE_RESTART_AFTER_LOGIN = _env("KITE_RESTART_AFTER_LOGIN", "true").lower() != "false"

    # Connect once (app/connect): the key that encrypts users' stored passwords and broker tokens (Fernet; see docs/ADMIN.md)
    CONNECT_SECRET_KEY = _env("CONNECT_SECRET_KEY")
    # social103: Admin → Emails and posts → LinkedIn posts the day's theme on X and LinkedIn as the owner (app/social.py); each network's app's own keys
    SOCIAL_X = _env("SOCIAL_X", "false").lower() == "true"     # X off until the owner wants it (it charges per post); LinkedIn always on
    X_CLIENT_ID = _env("X_CLIENT_ID")
    X_CLIENT_SECRET = _env("X_CLIENT_SECRET")
    # social104: the Company Page's own LinkedIn app (Community Management API, which LinkedIn allows only alone on an app); posts go out
    # as the StratLab page only. social103's LINKEDIN_CLIENT_ID / LINKEDIN_CLIENT_SECRET (the personal sign-in) are no longer read.
    LINKEDIN_PAGE_CLIENT_ID = _env("LINKEDIN_PAGE_CLIENT_ID")
    LINKEDIN_PAGE_CLIENT_SECRET = _env("LINKEDIN_PAGE_CLIENT_SECRET")
    # Statement inbox: mail to u-<random>@INBOUND_DOMAIN reaches /inbound/email/<provider>?k=<INBOUND_WEBHOOK_SECRET>
    INBOUND_DOMAIN = _env("INBOUND_DOMAIN").lower().lstrip("@")
    INBOUND_PROVIDER = _env("INBOUND_PROVIDER", "brevo").lower()          # "brevo" (inbound parsing) or "signed" (HMAC-signed JSON)
    INBOUND_WEBHOOK_SECRET = _env("INBOUND_WEBHOOK_SECRET")
    # Zerodha login for every user needs Zerodha's approval of the multi-user Kite app; until the owner sets this to
    # "true", only admins can connect Zerodha (KITE_API_KEY and KITE_API_SECRET are used unless these two are set)
    KITE_MULTIUSER_APPROVED = _env("KITE_MULTIUSER_APPROVED", "false").lower() == "true"
    KITE_CONNECT_API_KEY = _env("KITE_CONNECT_API_KEY")
    # broker148: a Kite Publisher app's key (free, public by design: Zerodha's pages put it in the page itself) for "Place on Zerodha" baskets
    # the person reviews and places in Kite; StratLab never places an order. Unset: the button is hidden
    KITE_PUBLISHER_KEY = _env("KITE_PUBLISHER_KEY")
    KITE_CONNECT_API_SECRET = _env("KITE_CONNECT_API_SECRET")
    # Upstox and Dhan: read-only holdings logins like Zerodha's (app/connect/brokers.py). Each is admin-only
    # until its *_FOR_ALL flag is "true"; without its keys its card says "Not set up yet"
    UPSTOX_API_KEY = _env("UPSTOX_API_KEY")
    UPSTOX_API_SECRET = _env("UPSTOX_API_SECRET")
    UPSTOX_FOR_ALL = _env("UPSTOX_FOR_ALL", "false").lower() == "true"
    # Dhan: an individual app (app id + secret + the owner's Dhan client id) works only for that one account; the partner
    # credentials (from Dhan) let other users connect. With DHAN_FOR_ALL on and no partner credentials, anyone may try, and
    # a login Dhan refuses ends on Settings in plain words
    DHAN_APP_ID = _env("DHAN_APP_ID")
    DHAN_APP_SECRET = _env("DHAN_APP_SECRET")
    DHAN_CLIENT_ID = _env("DHAN_CLIENT_ID")
    DHAN_PARTNER_ID = _env("DHAN_PARTNER_ID")
    DHAN_PARTNER_SECRET = _env("DHAN_PARTNER_SECRET")
    DHAN_FOR_ALL = _env("DHAN_FOR_ALL", "false").lower() == "true"

    RAZORPAY_KEY_ID = _env("RAZORPAY_KEY_ID")
    RAZORPAY_KEY_SECRET = _env("RAZORPAY_KEY_SECRET")
    RAZORPAY_WEBHOOK_SECRET = _env("RAZORPAY_WEBHOOK_SECRET")
    # Release 266: both set, every payment goes through Cashfree (cashfree.py); either unset, through Razorpay
    CASHFREE_APP_ID = (_env("CASHFREE_APP_ID") or "").strip()
    CASHFREE_SECRET_KEY = (_env("CASHFREE_SECRET_KEY") or "").strip()
    # "true" pauses new payments whatever Admin's switch says (pay_pause.py); prices, renewals, webhooks and refunds go on
    PAYMENTS_PAUSED = _env("PAYMENTS_PAUSED", "false").strip().lower() in ("true", "1", "yes", "on")
    RAZORPAY_PLAN_BASIC = _env("RAZORPAY_PLAN_BASIC")
    RAZORPAY_PLAN_PRO = _env("RAZORPAY_PLAN_PRO")
    RAZORPAY_PLAN_BASIC_YEAR = _env("RAZORPAY_PLAN_BASIC_YEAR")     # Basic's old ₹6,999 year: only to know a subscription already on it (price210, billing.plan_ids)
    RAZORPAY_PLAN_PRO_YEAR = _env("RAZORPAY_PLAN_PRO_YEAR")
    # price102 (offers.py): the founding-member and student yearly plans, when they are set as Railway variables rather than in
    # Admin -> Prices (Admin's value wins)
    RAZORPAY_PLAN_BASIC_YEAR_FOUNDING = _env("RAZORPAY_PLAN_BASIC_YEAR_FOUNDING")
    RAZORPAY_PLAN_PRO_YEAR_FOUNDING = _env("RAZORPAY_PLAN_PRO_YEAR_FOUNDING")
    RAZORPAY_PLAN_BASIC_YEAR_STUDENT = _env("RAZORPAY_PLAN_BASIC_YEAR_STUDENT")

    # AI strategy builder: providers are tried in order until one answers (see ai_providers.py)
    AI_PROVIDERS = _env("AI_PROVIDERS", "auto")         # "auto" = every provider with a key, or e.g. "groq,gemini"
    AI_PROVIDERS_RESEARCH = _env("AI_PROVIDERS_RESEARCH", "auto")  # order for long research reads; "auto" = built-in order
    AI_PROVIDER = _env("AI_PROVIDER", "gemini")          # older setting: "anthropic" puts Claude first
    GROQ_API_KEY = _env("GROQ_API_KEY")
    GROQ_MODEL = _env("GROQ_MODEL", "auto")
    SAMBANOVA_API_KEY = _env("SAMBANOVA_API_KEY")
    SAMBANOVA_MODEL = _env("SAMBANOVA_MODEL", "auto")
    MISTRAL_API_KEY = _env("MISTRAL_API_KEY")
    MISTRAL_MODEL = _env("MISTRAL_MODEL", "auto")
    OPENROUTER_API_KEY = _env("OPENROUTER_API_KEY")
    OPENROUTER_MODEL = _env("OPENROUTER_MODEL", "auto")  # "auto" uses only models marked :free
    GEMINI_API_KEY = _env("GEMINI_API_KEY")
    GEMINI_MODEL = _env("GEMINI_MODEL", "auto")        # "auto" picks the newest Flash model your key can use
    # more free providers (each optional; see ai_catalog.py and docs/ADMIN.md for their free limits)
    CLOUDFLARE_API_TOKEN = _env("CLOUDFLARE_API_TOKEN")             # Workers AI: 10,000 neurons a day free
    CLOUDFLARE_ACCOUNT_ID = _env("CLOUDFLARE_ACCOUNT_ID")
    CLOUDFLARE_MODEL = _env("CLOUDFLARE_MODEL", "auto")
    ZAI_API_KEY = _env("ZAI_API_KEY")                               # Z.ai: the GLM Flash models are free
    ZAI_MODEL = _env("ZAI_MODEL", "auto")
    HF_TOKEN = _env("HF_TOKEN")                                     # Hugging Face: small free monthly credit
    HUGGINGFACE_MODEL = _env("HUGGINGFACE_MODEL", "auto")
    NVIDIA_API_KEY = _env("NVIDIA_API_KEY")                         # NVIDIA API catalog: free for development (asked late)
    NVIDIA_MODEL = _env("NVIDIA_MODEL", "auto")
    ANTHROPIC_API_KEY = _env("ANTHROPIC_API_KEY")
    ANTHROPIC_MODEL = _env("ANTHROPIC_MODEL", "auto")               # "auto": this month's spend picks Sonnet 5.5 or Haiku 5.5
    ANTHROPIC_MONTHLY_CAP_USD = float(_env("ANTHROPIC_MONTHLY_CAP_USD", "99") or 99)     # Claude is skipped from here until the month turns
    ANTHROPIC_SONNET_UNTIL_USD = float(_env("ANTHROPIC_SONNET_UNTIL_USD", "75") or 75)   # research/long use Sonnet 5.5 below this, Haiku 5.5 above
    # a second Claude key with its own monthly credit: asked first, until ANTHROPIC_2_CREDIT_USD is spent this month or the API says its
    # credit is gone, then ANTHROPIC_API_KEY under the rules above (ai_spend). Unset: one key, exactly as before
    ANTHROPIC_API_KEY_2 = _env("ANTHROPIC_API_KEY_2")
    ANTHROPIC_2_CREDIT_USD = float(_env("ANTHROPIC_2_CREDIT_USD", "100") or 100)
    AI_QUICK_BEFORE_CLAUDE = _env("AI_QUICK_BEFORE_CLAUDE", "groq")  # free providers quick jobs ask before Claude Haiku
    OLLAMA_API_KEY = _env("OLLAMA_API_KEY")                         # Ollama Cloud: a light free plan
    OLLAMA_MODEL = _env("OLLAMA_MODEL", "auto")

    # Research: US company data (free key at finnhub.io). India uses Screener.in, Yahoo and Kite, no key needed.
    FINNHUB_API_KEY = _env("FINNHUB_API_KEY")
    RESEARCH_AI_PER_DAY = int(_env("RESEARCH_AI_PER_DAY", "60") or 60)   # Basic's fresh AI analyses per user per day (Free's: plans.py)
    # FREE-TIER: when the smaller Free plan starts (the deploy that brings it; the coordinator sets it at deploy). Accounts made before it
    # keep Free's old counts for 14 days after it (plans.free_grace_until); accounts made after get the new ones at once
    FREE_TIER_CHANGE_AT = _env("FREE_TIER_CHANGE_AT", "2026-11-16T00:00:00+05:30")

    TELEGRAM_BOT_TOKEN = _env("TELEGRAM_BOT_TOKEN")
    SMTP_HOST = _env("SMTP_HOST")
    SMTP_PORT = int(_env("SMTP_PORT", "465") or 465)
    SMTP_USER = _env("SMTP_USER")
    SMTP_PASSWORD = _env("SMTP_PASSWORD")
    ALERT_FROM_EMAIL = _env("ALERT_FROM_EMAIL")
    # where replies to any app email go (a real inbox; ALERT_FROM_EMAIL may be a send-only address)
    REPLY_TO_EMAIL = _env("REPLY_TO_EMAIL", "support@stratlab.studio")
    # rel114 (owner, 5 Dec: "automate the switches"): the owner's choices kept in the service's settings, so no Admin click is needed.
    # GROWTH_ON: growth switches on unless Admin turned one off ("emails,weekly_index"); MAKER_NAME / MAKER_BACKGROUND: "Who makes
    # StratLab" when Admin holds no name. Unset: as before (switches off, the block hidden)
    GROWTH_ON = _env("GROWTH_ON")
    # mail188: lifecycle emails not sent, a comma list of kinds ("results_note,xray_weekly"); each is on unless named here or turned off in Admin
    LIFECYCLE_OFF = _env("LIFECYCLE_OFF")
    MAKER_NAME = _env("MAKER_NAME")
    MAKER_BACKGROUND = _env("MAKER_BACKGROUND")
    # outreach138: StratLab's approved outreach email (app/outreach.py), from outreach@ through the Zoho Mail API. OUTREACH_ON is the
    # switch (off unless "on"); the Zoho values come from a Self Client and are set in Railway, never anywhere else
    OUTREACH_ON = _env("OUTREACH_ON")
    OUTREACH_DAILY = _env("OUTREACH_DAILY", "10")
    # Release 233: who gets which campaign, JSON {campaign id: [{"email", "greeting", "topic"}]}. Set on the server only: people's
    # addresses are never in the repository
    OUTREACH_PEOPLE = _env("OUTREACH_PEOPLE")
    ZOHO_CLIENT_ID = _env("ZOHO_CLIENT_ID")
    ZOHO_CLIENT_SECRET = _env("ZOHO_CLIENT_SECRET")
    ZOHO_GRANT_CODE = _env("ZOHO_GRANT_CODE")
    RESEND_API_KEY = _env("RESEND_API_KEY")                       # email over HTTPS (hosts that block SMTP, like Railway)
    BREVO_API_KEY = _env("BREVO_API_KEY")                         # email over HTTPS; tried before Resend and SMTP
    # signs unsubscribe and email-confirmation links; when unset, one is derived from SUPABASE_SERVICE_KEY
    MAIL_TOKEN_SECRET = _env("MAIL_TOKEN_SECRET")

    FRONTEND_ORIGIN = _env("FRONTEND_ORIGIN", "http://localhost:5500")
    # comma-separated, e.g. "https://stratlab.studio,http://localhost:5500"
    FRONTEND_ORIGINS = origins(FRONTEND_ORIGIN)
    PUBLIC_SITE_URL = (_env("PUBLIC_SITE_URL", "https://stratlab.studio") or "").rstrip("/")   # where public verdict links point
    # public company pages: fresh builds a minute from the data sources (the rest are served from storage)
    STOCK_PAGE_BUILDS_PER_MINUTE = int(_env("STOCK_PAGE_BUILDS_PER_MINUTE", "6") or 6)
    # the backend's own public address, for links in emails that the server answers itself (unsubscribe, confirm);
    # on Railway it defaults to the service's public domain
    PUBLIC_API_URL = (_env("PUBLIC_API_URL") or (f"https://{_env('RAILWAY_PUBLIC_DOMAIN')}" if _env("RAILWAY_PUBLIC_DOMAIN")
                      else "http://localhost:8000")).rstrip("/")
    ADMIN_EMAILS = _env("ADMIN_EMAILS")                           # comma-separated Google emails that can open /admin
    ADMIN_TELEGRAM_CHAT_ID = _env("ADMIN_TELEGRAM_CHAT_ID")      # gets a message if the auto-login fails
    # Help & feedback (owner, 4 Nov): each new report is emailed to the ADMIN_EMAILS addresses ("0" turns it off; the inbox in
    # Admin → People → Feedback always has them), at most this many a day so the mail service's free daily allowance isn't eaten
    FEEDBACK_EMAILS = (_env("FEEDBACK_EMAILS", "1") or "1") != "0"
    FEEDBACK_EMAILS_PER_DAY = int(_env("FEEDBACK_EMAILS_PER_DAY", "30") or 30)
    # option chains recorded every few minutes in market hours, for options backtesting later and the Positioning page's
    # history ("" turns it off); FINNIFTY and MIDCPNIFTY have monthly expiries only, so they add less than the others
    OPTION_SNAPSHOTS = _env("OPTION_SNAPSHOTS", "NFO:NIFTY,NFO:BANKNIFTY,NFO:FINNIFTY,NFO:MIDCPNIFTY,BFO:SENSEX") or ""
    OPTION_SNAPSHOT_MINUTES = int(_env("OPTION_SNAPSHOT_MINUTES", "5") or 5)
    # days of recorded option chains kept (about 70 MB a month for NIFTY, BANKNIFTY and SENSEX; FINNIFTY and MIDCPNIFTY,
    # monthly expiries only, add roughly a third more): 120 days of all five is a few hundred MB, so the market
    # database (MARKET_DATABASE_URL) is the place for them
    OPTION_SNAPSHOT_KEEP_DAYS = int(_env("OPTION_SNAPSHOT_KEEP_DAYS", "120") or 120)
    # a second Postgres (on Railway) for the bulky market-wide data, so the main database stays small (app/market_store.py)
    MARKET_DATABASE_URL = _env("MARKET_DATABASE_URL")
    # private Pro links (pro_pass.py), as JSON: {"<code>": {"label", "days", "seats", "ends"}}. Codes are secret: never in the code base
    PRO_LINKS = _env("PRO_LINKS")
    # the main database's size limit in MB (Supabase's free plan: 500), for the warning in Admin and the daily check
    DB_LIMIT_MB = int(_env("DB_LIMIT_MB", "500") or 500)
    # the size of the Railway Postgres volume in MB, when set: the server can't read it (it is the volume's, not the
    # database's), so without it Admin links to Railway, where the volume's size and disk use are shown (DJ-020)
    RAILWAY_VOLUME_MB = int(_env("RAILWAY_VOLUME_MB", "0") or 0)
    RAILWAY_PROJECT_ID = _env("RAILWAY_PROJECT_ID")              # set by Railway on every service: the dashboard link
    # phone and browser notifications: generate a pair with `python -m app.push keys`
    VAPID_PUBLIC_KEY = _env("VAPID_PUBLIC_KEY")
    VAPID_PRIVATE_KEY = _env("VAPID_PRIVATE_KEY")
    VAPID_SUBJECT = _env("VAPID_SUBJECT")
    SENTRY_DSN = _env("SENTRY_DSN")                               # optional: send server errors to Sentry
    SENTRY_ENV = _env("SENTRY_ENV", "production")
    # Google AdSense on the public server-rendered pages (app/ads.py, ADS-1). Nothing is drawn unless the switch is on AND the
    # publisher ID (ca-pub-…) and the slot ID are both set; docs/ADMIN.md has the steps. The app (frontend) has its own
    # VITE_ADSENSE_* settings for the same values.
    ADS_ENABLED = _env("ADS_ENABLED", "false").lower() == "true"
    ADSENSE_CLIENT = _env("ADSENSE_CLIENT", "ca-pub-8125241692814953")      # the owner's publisher ID (public, not a secret); the env can override it
    ADSENSE_SLOT_PUBLIC = _env("ADSENSE_SLOT_PUBLIC")
    # optional usage analytics: the PostHog project key (phc_…) sends "payment completed" from the server
    POSTHOG_KEY = _env("POSTHOG_KEY")
    POSTHOG_HOST = _env("POSTHOG_HOST", "https://us.i.posthog.com").rstrip("/")
    # conv101 (T2): more of StratLab's own accounts to leave out of analytics, comma-separated, beside the ADMIN_EMAILS addresses and the
    # admins' "+sl-" test accounts, which are left out without being listed (optional)
    ANALYTICS_INTERNAL_EMAILS = _env("ANALYTICS_INTERNAL_EMAILS")


settings = Settings()
