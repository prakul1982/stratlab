"""StratLab API."""
import base64
from collections import OrderedDict
import hashlib
from contextlib import contextmanager
import binascii
from concurrent.futures import ThreadPoolExecutor, wait as wait_all
import json
import os
import math
import logging
from html import escape as html_escape
import re
from types import SimpleNamespace
import secrets
import sys
import textwrap
import threading
import time
import traceback
import uuid
import urllib.parse
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta, timezone
from typing import Literal
from zoneinfo import ZoneInfo

from fastapi.exception_handlers import http_exception_handler
from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from . import follow_mail  # noqa: E402  (follow211: a company followed by email)
from . import refunds  # noqa: E402  (Release 229: what is still refunded on a change of mind)
from . import engine_door  # noqa: E402  (ov252: the last check of every file)
from . import cashfree, indexnow, plan_pass  # noqa: E402  (Release 266: payments through Cashfree, one payment a plan)
from . import deck_pass  # noqa: E402  (follow211: one company's deck for one payment)
from . import tax_pass  # noqa: E402  (pass146: the tax pass unlocks the tax features)
from . import family
from . import rule_alerts  # noqa: E402  (Release 240: an alert on a notebook's own rules)
from . import dividends  # noqa: E402  (invest236: the regular dividends' yield, a special one apart)
from fastapi.concurrency import run_in_threadpool
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.gzip import GZipMiddleware
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from kiteconnect import exceptions as kite_exc
from pydantic import BaseModel, Field, ValidationError
from razorpay import errors as rz_errors
from razorpay.errors import SignatureVerificationError

from . import closes, holdings, holdings_file, holdings_history, instrument_kinds, money_calendar, paper_view, quote_share, tax_brokers, tax_export, tax_lots, tax_total
from . import autofix, daily_reads, job_status, job_watch, source_health, typed_tables
from . import product_analytics  # noqa: E402  (conv101: sign-up and checkout events from the server)
from . import sitemap_cache  # noqa: E402  (seo161: the sitemaps as last built)
from . import guest_try  # noqa: E402  (conv101: try one idea without signing in)
from . import outreach  # noqa: E402  (outreach138: StratLab's approved outreach email, from outreach@)
from . import tax_tryout  # noqa: E402  (tax122: the advance-tax try-out, no sign-in)
from . import tax_remind  # noqa: E402  (remind145: advance tax reminders for a visitor, no sign-in)
from . import tax_calendar  # noqa: E402  (feat207cal: the tax due dates as a calendar file and Google links, no sign-in)
from . import exit_survey  # noqa: E402  (feat207cal: "What stopped you?" after a cancel, a delete or leaving Plans)
from . import social
from . import money_mf
from . import offers  # noqa: E402  (price102: founding-member and student prices)
from . import pay_pause  # noqa: E402  (the owner's switch: no new payment while it is on)
from . import growth, pro_pass, pro_trial, share_card  # noqa: E402  (auto105: hands-free growth loops and share preview pictures)
from . import money_mf_nav
from . import money_mf_ter
from . import money_mf_behaviour
from . import money_mf_index
from . import money_dividends, xray, xray_line
from . import mf_portfolio, mf_routes  # noqa: E402  (feat207mf: mutual fund schemes, their monthly portfolios and the company block)
from . import engine_mail  # noqa: E402  (mail188: the company engine's results-day note and weekly X-ray emails)
from . import sip_test
from . import news_links  # noqa: E402  (Release 246: a headline's link on our own address)
from . import seo_kit, ipo_pages, company_subpages, daily_pages  # noqa: E402  (seo208: public IPO pages, company sub-pages and daily market pages)
from . import run_marks
from . import fixed_income
from . import loan_check
from . import money_advance_tax, money_routes, tax_filed
from . import journal_routes
from . import user_data
from .connect import brokers as connect_brokers, routes as connect_routes, sync as connect_sync, jobs as connect_jobs, kite_user as connect_kite, redact as connect_redact
from . import chart_routes
from . import drawings_routes, watch_routes
from . import saved_routes
from . import maindb, market_store, memguard, storage, usage_slots
from . import official_close
from . import ads
from . import last_session
from . import money_itr, money_us_routes
from . import rules, rules_watch
from . import suggest
from . import admin, admin_waiting, audit, compute, invoices, pricing, basket, platform_check, billing, checklist, db, deepdive, fixtures, importer, industry, investor, report_card, universes
from .ai_providers import last_from_cache
from .ai_providers import health as ai_health
from . import ai_admin, ai_providers, library_admin
from . import ai_writer
from .ai_writer import AIBusy, AIError, _anthropic, _gemini, ask_json, write_strategy
from . import alerts
from .auth import current_profile, warm_keys as auth_warm_keys
from .config import api_docs_enabled, settings
from .branding import for_the_owner, public_text
from .errors import report
from . import errors as error_alerts           # Admin → System: is Sentry on, and its test message
from . import feedback                          # Help & feedback: the reports and Admin's inbox
from .responses import err, ok
from .guard import UPLOADS, Guard, HeavyGate, Window, address as caller_address
from . import research
from .engine import walkforward
from . import rule_check
from .engine.verdict import restate_empty, restated as verdict_restated, with_notes, with_yearly
from .data import DataError, Registry, split_id
from .data.stored_india import StoredIndia
from .data import calendar as trading_calendar
from .intel import routes as research_routes
from .intel.company import Research, at_live_price
from .intel.net import RequestWaits, TTLCache, with_rate_wait
from .intel import filings, sec, theme_routes
from .intel.sec import SEC
from .intel.us_calendar import USCalendar, second_ipo_rows
from .intel.net import SourceError
from .docs import Docs
from .intel.screener import summary as screener_summary
from .kite_auto import AutoLogin, AutoLoginError, configured as auto_login_configured, login_time as auto_login_time, restart_process
from .kite_service import bse_code_in, bse_only_rows, bse_twin_codes, IST, KiteNotReady, KiteService, TickHub, today_ist as kite_today
from .live import LimitError, LiveManager, describe, needs_fno, needs_indicators, stopped_snapshot as live_stopped
from .options import charges as opt_charges, greeks as opt_greeks, importer as opt_importer, recorded as opt_recorded, strikes as opt_strikes
from .options.data import NO_LIVE, OptionsData, freeze as freeze_limit, no_live_quote
from .options.engine import fill_price, from_last, tick_for, margin_units as opt_margin_units
from .options.session import stopped_snapshot as options_stopped
from .options.recorder import Recorder, parse_targets
from . import breadth, breadth_live, build_info, redflags, redflags_routes, scan_grid, scan_presets
from . import plan_interest
from . import email_kit
from . import mail_pages
from . import leader
from . import swr
from . import ask, blog_pages, company_cards, daily_report, deals, first_steps, ideas, invite_rewards, library, lifecycle, mail_tokens, newsletter_prefs, old_quarters, public, push, referrals, risk, rotation, scan, screens, stock_alerts, stock_pages, weekly
from .newsletter import job as news
from .newsletter import write as news_write
from . import results as results_calendar
from . import corp_actions, demergers
from . import surveillance
from . import etf_nav
from . import heatmap
from . import data_status, movers
from . import vix
from . import mood_job
from . import biz_updates, library_seed, shareholders
from . import positioning
from . import fo_changes_routes
from . import options_bt_routes
from . import closing_auction
from . import replay_routes, signals_routes
from . import market_events_routes
from . import ipo
from . import ipo_history
from . import mcp_server
from . import mtf, slb, stock_desks, stock_futures     # the per-stock market desks: futures, lending, margin funding
from .models import (ReferralReq, ShareReq, GroupLiveReq, OptionStartReq, OptGreeksReq, OptRollReq, HoldingsImportReq, HoldingsReq)
from .models import BreadthAlertReq, DeleteMyDataReq
from .models import CorpActionReq, TaxFmvReq, TaxImportReq, TaxInputsReq
from .models import (AdminPlanReq, AIReq, EmailPrefsReq, FirstStepsReq, NewsletterReq, OnboardingReq, AuditReq, MarketAuditReq, PricesReq, SellerReq, BillingDetailsReq, HolidaysReq, ModerateReq, PromoReq, ReportReq, ScanAlertReq, ScanReq, CustomScanReq, ScreenRunReq, ScreenSaveReq, StockAlertReq, RuleAlertReq, IdeasReq, LibraryReq, PlanInterestReq, PrefsReq, PushReq, ImportReq, AlertsReq, TelegramCodeReq, ExperimentReq, LiveStartReq, NotebookReq, SaveStrategyReq,
                     Strategy, SubscribeReq, VerifyReq, ViewAsReq)
from .models import OfferPlansReq, StudentDecisionReq, StudentReq
from .models import FormulaDescribeReq, FormulaRunReq, FormulaSaveReq, ScreenBacktestReq
from .plans import holdings_limit
from . import money_networth
from .plans import networth_items
from .plans import FEATURE_PLAN, PLANS, allows, offer_state, promo_active, promo_until, set_promo, group_size, has_fno, has_indicators, plan_info, public_plans, trial_state
from .plans import stock_alerts as stock_alert_limit
from .plans import access_plan, ai_reads_per_day, bigger_plan, free_basic_until, screens as screens_limit
from .plans import decks as decks_limit, deepdives as deepdives_limit, payments_live  # noqa: F401  (tests set main.payments_live)
from .plans import limit_message as plan_limit_message, limit_of, not_on_plan, allows_for, free_change_notice, deck_refusal, deck_rules

kite = KiteService()
hub = TickHub(kite)
markets = Registry(kite)
options_data = OptionsData(kite)
manager = LiveManager(kite, hub, markets, options_data)
recorder = Recorder(options_data, db.add_option_snapshot, parse_targets(settings.OPTION_SNAPSHOTS), settings.OPTION_SNAPSHOT_MINUTES,
                    prune=db.delete_option_snapshots_before, keep_days=settings.OPTION_SNAPSHOT_KEEP_DAYS)
research_hub = Research(kite, yahoo=markets.providers["US"].yahoo)   # one Yahoo client (and cache) for both
# LIVE11B-013: India's daily tests on the stored daily closes while the broker's data login is off (data/stored_india.py)
markets.providers["IN"].stored = StoredIndia(lambda sym: research_hub.chart("IN", sym, "max", "1d")["candles"],
                                             kept_fn=lambda token: kite.kept_instrument(token),
                                             known_fn=lambda sym: (stock_pages.find("IN", sym) or (None, None))[1])
# a currency option's underlying when its future has no live quote: the spot pair it settles against (R13-002)
options_data.spot_source = lambda pair: (lambda m: {"price": m.get("price"), "at": m.get("at")})(research_hub.yahoo.meta(pair))
options_data.spot_close = lambda pair, day: next((b["c"] for b in research_hub.yahoo.chart(pair, "1d", 7, ttl=60, exact=True)["candles"]
                                                  if b["t"][:10] == day), None)


def after_login() -> str:
    """Bring market data and live sessions online with the new Kite token."""
    if hub.started:
        if settings.KITE_RESTART_AFTER_LOGIN:
            manager.persist(only_dirty=False)
            restart_process()
            return "Kite login saved. The server is restarting to reconnect the live feed; it's back in about a minute."
        return "Kite login saved. The live feed was already running on yesterday's token: restart the server now."
    manager.resume()
    threading.Thread(target=warm_caches, daemon=True).start()
    return "Kite login saved. Market data and live sessions are online."


def warm_caches():
    """Fill the caches the busiest pages share (instrument lists, the NIFTY 50 and US scans, sector rotation, the
    option contracts), so the first people after a restart or the morning login don't all wait on them at once.
    Each step is independent; one failing (a source down, the broker not logged in yet) skips only itself."""
    steps = [("pulse", lambda: [(research_hub.indices_now(r, wait=0), research_hub.headlines_now(r, wait=0)) for r in ("IN", "US")]),
             ("stored company pages", db.warm_mirror),     # read whole once, here rather than on someone's page view
             ("company pages' lists", lambda: [stock_pages.load_lists(r) for r in ("IN", "US")]),      # peers, ranks, A to Z, themes
             ("IPO lists", lambda: ipo.warm()),            # stored rows only: the first open after a restart waited for them (31 Dec 2026)
             ("filings", lambda: redflags.warm()),
             ("company list", lambda: isin_list()),         # full names and ISINs, for search by name
             ("instruments", lambda: kite.ready() and kite.search("RELIANCE", False, 1)),
             ("option contracts", lambda: options_data.ready() and options_data.underlyings()),
             ("market list", lambda: markets.markets()),
             ("scan IN", lambda: markets.provider("IN").ready() and scan.run(markets, "IN", [{"symbol": x} for x in universes.symbols("IN", "nifty50")])),
             ("rotation IN", lambda: markets.provider("IN").ready() and rotation.run(markets, "IN", "sectors", None, "weekly", 5)),
             ("scan US", lambda: scan.run(markets, "US", [{"symbol": x} for x in universes.PRESETS["US"][0]["symbols"]])),
             ("rotation US", lambda: rotation.run(markets, "US", "sectors", None, "weekly", 5))]
    for name, fn in steps:
        try:
            fn()
        except Exception as e:
            print(f"warm-up: {name} skipped:", str(e)[:120])


auto_login = AutoLogin(kite, after_login)


def _scan_alert_ok(profile: dict) -> bool:
    from .plans import plan_of
    return allows(plan_of(profile), "scans") and bool(alerts.jobs_for(profile, "", ""))


def alert_quotes(region: str, syms: list[str]) -> dict:
    """Quotes for a batch of stocks: one broker call for India when the feed is up, else the research quotes. Those are marked `delayed` for
    India, and an alert that fires on one says so with the time of that price (stock_alerts.evaluate, Release 242). Never a kept price."""
    if region == "IN" and kite.ready():
        try:
            return kite.quote(syms)
        except Exception:
            pass
    return research_hub.quotes(region, syms)


def alert_bars(region: str, sym: str) -> list[dict]:
    """Daily candles (shared with the scans' cache) for the alerts on moving averages, RSI, Stage and 52-week levels."""
    ids, _ = universes.resolve(markets, region, [{"symbol": sym}])
    return scan._bars(markets, ids[0]) if ids else []


def _alert_limit(profile: dict) -> int:
    return stock_alert_limit(profile)        # its plan (plans.plan_of), and a Free account's grace (plans._limit)


ALERT_FEATURE = {"etfgap": "etf_gaps", "bizupdate": "biz_updates", "mwpl": "stock_futures", "mtf": "mtf"}     # kinds of alert on a paid plan


def _alert_kind_ok(profile: dict, kind: str) -> bool:
    """Alerts on an ETF's price against its NAV, on business updates, on MWPL use and on margin funding are Basic and up;
    after a downgrade they wait."""
    from .plans import plan_of
    return kind not in ALERT_FEATURE or allows(plan_of(profile), ALERT_FEATURE[kind])


stock_checker = stock_alerts.Checker(lambda r, s: alert_quotes(r, s), lambda r, s: alert_bars(r, s), _alert_limit,
                                     gaps=lambda s, p: etf_nav.gap_now(s, p), kind_ok=_alert_kind_ok)
def rule_bars(strategy: Strategy, iid: str) -> list[dict]:
    """The daily candles an alert on a person's own rules reads: a backtest's own (research.load), so the two agree."""
    return research.load(markets, strategy, basket._Req(iid, rule_alerts.DAYS))["bars"]


def _rules_ok(profile: dict, strategy: Strategy) -> bool:
    from .plans import plan_of
    return has_indicators(plan_of(profile)) or not needs_indicators(strategy)


rule_alerts_job = rule_alerts.Job(lambda s, iid: rule_bars(s, iid), _alert_limit, allowed=_rules_ok)
scan_alerts_job = scan.Alerts(markets, notify=lambda p, subject, text, url: alerts.notify(p, subject, text, url=url),
                              can_alert=_scan_alert_ok, checks=[lambda now: stock_checker.tick(now), lambda now: rule_alerts_job.tick(now)])


def _filing_alert_ok(profile: dict) -> bool:
    from .plans import plan_of
    return allows(plan_of(profile), "filings") and bool(alerts.jobs_for(profile, "", ""))


us_market_calendar = USCalendar()      # the US companies reporting, and the dividends going ex, each day (DE-025, DE-028)
filings_feed = filings.IndiaFilings(filings.NSEFilings(), filings.BSEFilings(), lambda s: bse_code(s), lambda s: bse_twin(s))
filing_alerts_job = filings.Alerts(filings_feed, notify=lambda p, subject, text, url: alerts.notify(p, subject, text, url=url),
                                   can_alert=_filing_alert_ok)
def _kite_cancelled(msg: str) -> None:
    """Zerodha refused the data login's token. Before today's automatic login that is its daily reset ending yesterday's
    login: no alert, and the reason says the login comes by itself (R49-008: three "press Run the automatic login now"
    emails in two days, each followed by the automatic login a few hours later). Any other time it is worth an email."""
    now = datetime.now(IST)
    due = auto_login.next_login(now)
    if due is not None and due.date() == now.date():
        kite.invalid_reason = (f"Zerodha ended the data login at {now:%H:%M} IST (its daily reset). The automatic login at "
                               f"{due:%H:%M} IST logs in again; nothing to do.")
        return
    auto_login.alert_once("kite-token-cancelled:" + (kite.token_day or ""), "StratLab: " + msg)


kite.on_invalid = _kite_cancelled
newsletter_job = news.Job("newsletters")      # its status is kept for Admin → Data → Jobs
# the results calendar reads the feeds at call time, so the tests' fakes (and sec_feed, made further down) are used
deals_job = deals.Job(lambda: filings_feed, lambda rows, now: stock_alerts.fire_events(rows, now, _alert_limit))
results_job = results_calendar.Job(lambda: {"in": filings_feed, "us": research_hub.finnhub, "cal": us_market_calendar, "sec": sec_feed})
# corporate actions: the exchange's list for India, the price history's dividends and splits for the US
money_calendar_job = money_calendar.Job()
corp_job = corp_actions.Job(lambda: {"in": filings_feed, "us": research_hub.yahoo, "cal": us_market_calendar})
demergers.setup(corp_job.sources)      # the one rule for a demerger in the prices of a test, a replay, a SIP test or a paper position
# red-flag filings of every company (India: the exchange's list; US: the SEC's 8-K items) and US 13D/13G holders, read each evening
redflags_runner = redflags.Runner(lambda: {"in": filings_feed, "sec": sec_feed})
redflags_job = redflags.Job(redflags_runner)
# the exchange's surveillance lists, twice a trading day; stocks entering or leaving one fire the stock alerts
surv_job = surveillance.Job(lambda: filings_feed, lambda changes, now: stock_alerts.fire_events(
    [{**c, "kind": "surveillance"} for c in changes], now, _alert_limit))
lifecycle_job = lifecycle.Job()
advance_tax_job = money_advance_tax.Job()       # advance tax reminders, for those who turned them on
invite_job = invite_rewards.Job()
# derivatives positioning: the exchange's evening files, read through the exchange client (tests swap filings_feed)
positioning_runner = positioning.Runner(lambda: filings_feed)
positioning_job = positioning.Job(positioning_runner)
etf_nav.setup(lambda: filings_feed)              # ETF prices against their NAV: the exchange's ETF list
# ...and each ETF's five years of daily closes for the one-off long history (ttl 0: read once, never kept in the price cache)
etf_nav.setup_history(lambda sym: research_hub.yahoo.chart(f"{sym}.NS", "1d", 1830, ttl=0)["candles"])


def _exchange_files():
    from . import exchange_days            # imported here: it loads the newsletter job, which main loads first
    return exchange_days.files_of(lambda: filings_feed, pace=0)


# one official close per Indian symbol across the public pages, the screens and ETF vs NAV (R7O-004, R7O-007)
official_close.setup(_exchange_files, lambda syms, max_wait=None: kite.quote(syms, max_wait=max_wait) if kite.ready() else {},
                     all_quotes_fn=lambda: kite.day_quotes() if kite.ready() else {})
# ...and in every daily candle read from the broker: charts, scans, briefs, My Stocks, alerts, backtests (R8B-001)
kite.day_close = official_close.history_close
etf_job = etf_nav.Job(lambda: filings_feed)
closing_auction.setup(lambda: filings_feed)      # the closing auction desk: the exchange's CAS data
closing_auction_job = closing_auction.Job(lambda: filings_feed)
vix.setup(lambda: filings_feed)                  # India VIX: the exchange's index list, its chart and history
vix.use_options(lambda: options_data)
vix_job = vix.Job(lambda: filings_feed)
rules_watch_job = rules_watch.Job(lambda: filings_feed, lambda subject, text: tell_admins(subject, text),
                                  news=lambda: research_hub.news)   # official rate sources, daily
# monthly and quarterly business updates read into numbers, and named holders above 1% (the exchange's filings)
biz_updates.setup(lambda: filings_feed, lambda: deep_docs, lambda: (_gemini, _anthropic))
# data lane: the sector figures the engine's lens pages read, from the companies' latest presentations (the re-check's idle turn; the AI is
# ai_providers' own, as a background job)
from .intel import kpi_collect  # noqa: E402
kpi_collect.setup(feed=lambda: filings_feed, docs=lambda: deep_docs)
from .intel import us_release  # noqa: E402
us_release.setup(sec=lambda: sec_feed)           # R211: a US company's own measures, from its earnings release (an 8-K's exhibits)
# search inside filings and call transcripts: the nightly index (off until Admin turns it on) reads with the same sources
from . import doc_index, doc_search  # noqa: E402
doc_index.setup(lambda: filings_feed, lambda: sec_feed, lambda: deep_docs)
# the customer and supplier map: links named in filings, read each night (off until Admin turns it on) with the same sources
from . import supply_links  # noqa: E402
supply_links.setup(lambda: filings_feed, lambda: sec_feed, lambda: deep_docs)
biz_job = biz_updates.Job(lambda rows, now: stock_alerts.fire_events(rows, now, _alert_limit, kind_ok=_alert_kind_ok),
                          biz_updates.alert_symbols)
# IPOs: India's from the exchanges' public-issue pages and SEBI's lists, the US's from the public IPO calendar and the SEC's filings
def ipo_listed(row: dict) -> dict | None:
    """A closed Indian issue's stock in the broker's instrument list (NSE by symbol, else by company name on either exchange) with its
    first trading day in the last 50 days (an older first day is another company of a like name): None while it isn't listed."""
    if not kite.ready():
        return None
    found = [x for x in ((kite.equity(row["symbol"]) if row.get("symbol") else None), kite.equity_by_name(row.get("name") or "")) if x]
    # a name the broker shortened ("CARVER ROBOW" for Carver Roboweld Limited, LIVE4-003): taken only with a first trading day after
    # the bidding closed, so an older company of a like name is never taken for the issue
    found += kite.equities_named_like(row.get("name") or "")
    seen = set()
    for inst in found:
        if inst["token"] in seen or len(seen) >= 3:
            continue
        seen.add(inst["token"])
        bars = kite.history(inst["token"], "1d", 50, store=False)
        first = str(bars[0]["t"])[:10] if bars else None
        if first and first > (row.get("close") or ""):
            return {"symbol": inst.get("symbol"), "exchange": inst.get("exchange"), "code": inst.get("bse_code"), "first": first}
    return None


ipo.setup(lambda: filings_feed, lambda: us_market_calendar, lambda: (_gemini, _anthropic), lambda: markets.providers["US"].yahoo,
          listed_fn=ipo_listed, second_fn=lambda first, last: second_ipo_rows(research_hub.finnhub.ipos_between(first, last)))
shareholders.setup(lambda: filings_feed)
holders_job = shareholders.Job(lambda: filings_feed, notify=lambda p, subject, text, url: alerts.notify(p, subject, text, url=url),
                               can_alert=lambda p: allows(access_plan(p), "holders") and bool(alerts.jobs_for(p, "", "")))


# rel224: what the first page after a start would wait for (the day's list of instruments, the company names) is read before the host sends anyone
# here: its health check is told "starting" until then, or for READY_WITHIN seconds at most, and the old container serves meanwhile. Requests
# that do come are served. Only on the host: elsewhere nothing waits on the check.
READY_WITHIN = 45.0
_started_at: list = [None]
_first_warm = threading.Event()


def warm_first() -> None:
    began, said = time.monotonic(), []
    for name, fn in (("instruments", lambda: kite.ready() and kite.search("RELIANCE", False, 1)), ("company names", lambda: isin_list()),
                     # speed260: both markets' index of companies: every theme, company page and screen reads it, and the first after a start waited for it
                     ("companies", lambda: [screens.load_index(r) for r in ("IN", "US")])):
        t = time.monotonic()
        try:
            fn()
            said.append(f"{name} {time.monotonic() - t:.1f}s")
        except Exception as e:
            said.append(f"{name} not read: {str(e)[:80]}")
    _first_warm.set()
    print(f"startup: ready for people in {time.monotonic() - began:.1f}s ({', '.join(said)})")


def starting() -> bool:
    """Whether this container should not be sent people yet."""
    at = _started_at[0]
    return at is not None and not _first_warm.is_set() and time.monotonic() - at < READY_WITHIN


@asynccontextmanager
async def lifespan(app: FastAPI):
    # rel223: what freezes the process is watched from its first second, in every container (it began once the container led the others, after the
    # slow minute that follows a deploy; deck139)
    _start("stall-watch", lambda: threading.Thread(target=memguard.stall_watch, daemon=True, name="stall-watch").start())
    # first, before anything reads the database: where users' data is (moving it to Railway when Admin asked to)
    print("startup: users' data is on", maindb.start())
    auto_login.load_last()
    _load_errors()
    try:
        kite.load_saved_token()
    except Exception as e:
        print("startup: Kite not ready:", e)
    try:                         # the official rates the owner took up from Admin, in every container (Release 242)
        from . import owner_rates
        owner_rates.apply_stored()
    except Exception as e:
        print("startup: the owner's rates weren't read:", str(e)[:120])
    if os.getenv("RAILWAY_DEPLOYMENT_ID"):
        _started_at[0] = time.monotonic()
        threading.Thread(target=warm_first, daemon=True, name="warm-first").start()
    threading.Thread(target=trading_calendar.warm, daemon=True).start()   # ~2 s, kept off the first request
    threading.Thread(target=warm_when_alone, daemon=True, name="warm-caches").start()
    # every container serves requests; only the lease's holder runs the jobs and live sessions (a deploy overlaps two)
    leader.current.start(on_gain=lead, on_lose=follow)
    print(pro_pass.startup_line())
    pro_trial.mark_start()       # auto105: accounts made from the first start with this code on get the 7-day Pro trial (once, kept)
    yield
    if leader.current.leading():
        try:
            manager.persist(only_dirty=False)     # a restart or deploy keeps every live session's latest state
        except Exception as e:
            print("shutdown: could not save live sessions:", e)
    leader.current.release()     # the jobs' loops see it and stop; the next container takes over now


_jobs_started = False
# mem100 (live R99, 27 Nov 17:45 UTC: 1.97 GB of the 2.0 GB limit in the deploy's minute, 1.0 GB an hour later with the theme re-check still
# running): a deploy runs the new container beside the old one until the old stops (17:45:11 started, 17:45:24 the old one stopped), and
# Railway counts both. The new one read every stored company page and filled its price caches (warm_caches) in that overlap, on top of the
# old one's whole day of caches. Now it warms once it holds the lease (the old container gave it up on stopping), or after WARM_ALONE_WAIT
# seconds without it (another container keeps it); it serves requests meanwhile, as it did while warming
WARM_ALONE_WAIT = 120.0
_alone = threading.Event()
_warm_now = threading.Event()        # a public company page may start reading its market's lists from here on (stock_pages._lists_ready)
stock_pages.lists_may_load = lambda: _started_at[0] is None or _warm_now.is_set()


def warm_when_alone(wait: float | None = None) -> None:
    _alone.wait(WARM_ALONE_WAIT if wait is None else wait)
    _warm_now.set()
    warm_caches()


def lead():
    """This container holds the lease: start everything that must run in one place only, once."""
    global _jobs_started
    db.reload_mirror()           # the settings the old container wrote since this one booted (read in the background,
                                 # the copy there is served meanwhile)
    _alone.set()                 # mem100: the old container is gone: the caches are warmed now (warm_when_alone), the pages read once
    try:                         # ...among them today's Kite token, when it logged in after this one booted
        if kite.token_day != kite_today():      # (a token of today's that was cancelled stays off)
            kite.load_saved_token()
    except Exception as e:
        print("leader: could not read the saved Kite token:", e)
    if _jobs_started:            # leading again after a lapse: the jobs are running; the live loop re-attaches the sessions
        if _failed_starts:       # ...except any whose start raised: they get another try
            threading.Thread(target=start_failed_jobs, daemon=True, name="start-failed-jobs").start()
        return
    _jobs_started = True
    # on its own thread: resuming sessions reads history and can take a while; the lease thread must keep renewing
    threading.Thread(target=start_jobs, daemon=True, name="start-jobs").start()


def follow():
    """The lease is gone (another container holds it, or it couldn't be renewed in time): stop the live sessions
    without saving them; the jobs check leader.leading() before each run."""
    log.error("leader: this container lost the lease; live sessions dropped, jobs paused")
    manager.drop_all()


_failed_starts: dict[str, object] = {}      # job name -> its start function, for a job whose start raised


def _start(name: str, fn) -> None:
    """Start one job. One that raises is logged and left for the next lease gain; the others still start."""
    try:
        fn()
        _failed_starts.pop(name, None)
        job_watch.started(name, fn)            # its loop is watched from here on (Admin's row, the self-fixer)
    except Exception as e:
        _failed_starts[name] = fn
        job_watch.started(name, fn, str(e) or type(e).__name__)
        print(f"startup: could not start {name}:", str(e)[:200])
        try:
            log.exception("startup: could not start %s", name)
        except Exception:
            pass


def start_failed_jobs() -> None:
    """Start again the jobs whose start raised (the lease was gained again, or the first try hit a passing fault)."""
    for name, fn in list(_failed_starts.items()):
        _start(name, fn)


def _theme_recheck_start():
    from .intel import theme_recheck
    theme_recheck.job.start()


def _check_kept_start():
    from .intel import theme_routes
    theme_routes.start_checking_kept()


def start_jobs():
    try:
        manager.resume()  # crypto sessions always; India ones once Kite is logged in
    except Exception as e:
        print("startup: could not resume sessions:", e)
    _start("live-loop", manager.start_loop)
    _start("auto_login", auto_login.start)
    _start("recorder", recorder.start)
    _start("scan_alerts_job", scan_alerts_job.start)
    _start("filing_alerts_job", filing_alerts_job.start)
    _start("deals_job", deals_job.start)
    _start("mf-nav", lambda: threading.Thread(target=money_mf_nav.keep_fresh, kwargs={"also": lambda now: daily_reads.tick(now)}, daemon=True, name="mf-nav").start())   # the mutual fund NAV file, read ahead of the pages (R9P-008)
    _start("holidays", lambda: threading.Thread(target=holiday_job, daemon=True, name="holidays").start())
    _start("fx-rates", lambda: threading.Thread(target=rates_job, daemon=True, name="fx-rates").start())
    _start("platform-check", lambda: threading.Thread(target=platform_job, daemon=True, name="platform-check").start())
    _start("weekly-summary", lambda: threading.Thread(target=weekly_job, daemon=True, name="weekly-summary").start())
    _start("connect_job", connect_job.start)                  # daily Interactive Brokers read; the statement inbox's 40-day reminder
    _start("newsletter_job", newsletter_job.start)
    _start("results_job", results_job.start)
    _start("corp_job", corp_job.start)
    _start("redflags_job", redflags_job.start)
    _start("money_calendar_job", money_calendar_job.start)
    _start("surv_job", surv_job.start)
    _start("lifecycle_job", lifecycle_job.start)
    _start("outreach_setup", outreach.start)                  # trades a new Zoho grant code once; ends within 15 minutes
    _start("advance_tax_job", advance_tax_job.start)
    _start("invite_job", invite_job.start)
    _start("rules_watch_job", rules_watch_job.start)
    _start("positioning_job", positioning_job.start)
    _start("stock_desks.job", stock_desks.job.start)                     # stock futures, lending fees and margin funding: the evening files
    _start("fo_changes_routes.job", fo_changes_routes.job.start)               # F&O contract changes, twice a trading day
    _start("market_events_routes.job", market_events_routes.job.start)            # market events calendar, twice a day, and its reminders
    _start("networth_job", networth_job.start)
    _start("market-audit", lambda: threading.Thread(target=market_audit.loop, daemon=True, name="market-audit").start())
    _start("market-audit-us", lambda: threading.Thread(target=market_audit_us.loop, daemon=True, name="market-audit-us").start())
    _start("stock-list", lambda: threading.Thread(target=stock_list_job, daemon=True, name="stock-list").start())
    _start("screens-index", lambda: threading.Thread(target=screen_indexer.loop, daemon=True, name="screens-index").start())
    _start("stock-prices", lambda: threading.Thread(target=stock_price_refresh_job, daemon=True, name="stock-prices").start())   # pages follow each close
    _start("rotation", lambda: threading.Thread(target=rotation_job, daemon=True, name="rotation").start())   # sector charts at each close
    _start("screen_job", screen_job.start)
    _start("breadth_job", breadth_job.start)
    _start("library-seed-once", lambda: threading.Thread(target=library_seed_once, daemon=True, name="library-seed-once").start())
    _start("breadth_live_job", breadth_live_job.start)          # breadth every ~15 minutes while the Indian market is open
    _start("etf_job", etf_job.start)
    _start("closing_auction_job", closing_auction_job.start)       # the closing auction, every 30 s from 15:14 to 15:40 on trading days
    _start("vix_job", vix_job.start)
    _start("mood_job", mood_job.job.start)              # the market mood read after each close, once the closes settle (LIVE8A-006)
    _start("biz_job", biz_job.start)
    _start("holders_job", holders_job.start)
    _start("doc_index.job", doc_index.job.start)          # the filings search index, once a night when switched on
    _start("supply_links.job", supply_links.job.start)    # the customer and supplier map, once a night when switched on
    _start("ipo.job", ipo.job.start)                    # IPOs: the exchanges' and regulators' pages, the bids through the day, the alerts
    _start("ai_providers.job", ai_providers.job.start)          # measures the AI models every 6 hours
    _start("memory-janitor", lambda: threading.Thread(target=memguard.janitor, daemon=True, name="memory-janitor").start())   # expired cache entries out, the heap trimmed (MEM-001)
    _start("auth-keys", lambda: threading.Thread(target=auth_warm_keys, daemon=True, name="auth-keys").start())   # auth141: sign-in keys read at start
    _start("kept_pages", _check_kept_start)               # speed260: once a release that changed the checks: ends when every kept page was looked at
    _start("theme_recheck.job", _theme_recheck_start)     # r66e: every stored theme checked again after a version change, one at a time
    _start("social.job", social.job.start)           # social103: X and LinkedIn's daily theme post, once a day when switched on
    _start("autofix", lambda: threading.Thread(target=autofix.loop, daemon=True, name="autofix").start())   # self-healing: retries what failed, emails the owner only when that fails (owner, 4 Nov)


log = logging.getLogger("stratlab")
if settings.SENTRY_DSN:
    try:
        import sentry_sdk
        sentry_sdk.init(dsn=settings.SENTRY_DSN, environment=settings.SENTRY_ENV, traces_sample_rate=0, send_default_pii=False)
    except Exception as e:
        print("Sentry not started:", e)
_docs = api_docs_enabled()
app = FastAPI(title="StratLab API", lifespan=lifespan, docs_url="/docs" if _docs else None, redoc_url="/redoc" if _docs else None,
              openapi_url="/openapi.json" if _docs else None)
research_routes.setup(research_hub, _gemini, _anthropic)
research_routes.corp_sources = corp_job.sources          # a US company page's dividend yield from its listed payments
app.include_router(research_routes.router)
from . import sample_deck  # noqa: E402  (FREE-TIER: the public sample deck, /pricing/sample-deck)
app.include_router(sample_deck.router)
from . import streak_page  # noqa: E402  (Release 235: the page for people who used Zerodha's Streak)
app.include_router(streak_page.router)
from . import ask_deck  # noqa: E402  (feat207ask: ask the deck, /ask-deck and /admin/ask-deck; on since 23 Dec, switched in Admin)
app.include_router(ask_deck.router)
app.include_router(ask_deck.admin_router)
app.include_router(family.router)            # /family: Settings -> Family (feat111)
app.include_router(money_mf.router)          # /money/mutual-funds
app.include_router(social.router)            # /admin/social: X and LinkedIn's daily theme post (social103)
app.include_router(feedback.router)          # /feedback from anyone, /admin/feedback the inbox (owner, 4 Nov)
app.include_router(exit_survey.router)       # feat207cal: /me/exit-survey, /public/exit-survey (after a delete), /admin/exit-survey
app.include_router(money_mf_ter.router)      # /money/mutual-funds/costs
app.include_router(money_mf_ter.admin_router)  # /admin/ter
app.include_router(money_mf_behaviour.router)  # /money/mutual-funds/behaviour
app.include_router(money_mf_index.router)      # /money/mutual-funds/benchmarks
app.include_router(sip_test.router)            # /invest/sip-test
app.include_router(blog_pages.router)          # /blog, /blog/<post>, /blog/feed.xml: the public blog's pages (BLOG-1)
app.include_router(blog_pages.admin_router)    # /admin/blog: its posts and the research generator
app.include_router(fixed_income.router)        # /money/rates
app.include_router(loan_check.router)          # /money/loans/check
app.include_router(money_routes.router)
app.include_router(money_calendar.router)
app.include_router(journal_routes.router)     # /trade/journal
app.include_router(connect_routes.router)     # /connect: statement inbox, Zerodha login, IBKR, EPF/NPS/AIS uploads
app.include_router(connect_routes.hook_router)  # /inbound/email/<provider>: the mail service's webhook (no sign-in, signed)
app.include_router(fo_changes_routes.router)  # /trade/fo-changes
app.include_router(options_bt_routes.router)  # /options/backtest: options backtests on end-of-day prices (Pro)
app.include_router(replay_routes.router)      # /trade/replay: chart replay practice
app.include_router(signals_routes.router)     # /trade/signals: forward-testing outside signals
app.include_router(signals_routes.hook_router)  # /hooks/signal/<token>: the signal webhook (no sign-in)
app.include_router(market_events_routes.router)  # /trade/events
from . import email_previews as _email_previews  # noqa: E402
app.include_router(_email_previews.router)       # /admin/email-previews
from . import admin_jobs as _admin_jobs  # noqa: E402
app.include_router(_admin_jobs.router)           # /admin/jobs: every background job, for Admin -> Data -> Jobs
app.include_router(job_watch.router)             # /admin/jobs/run: one more pass of a job, or its loop started again
autofix.attach(app)                              # the self-healing sweep re-runs a failed job through its own Run now route
app.include_router(chart_routes.router)       # /chart: candles and drawings for the price chart
app.include_router(drawings_routes.router)    # /me/drawings/{region}/{symbol}: drawings and layout saved per user
app.include_router(saved_routes.router)       # /me/saved: saved searches and AI reads (R19)
app.include_router(saved_routes.admin_router)  # /admin/saved-searches: their counts by kind
app.include_router(watch_routes.router)       # /watch: Market Watch lists, prices and the live stream (MW-1)
app.include_router(watch_routes.public_router)  # /public/markets/watch: the visitor's fixed board
from . import watch_import                     # noqa: E402  /watch/import: a watchlist pasted or from a file (owner, 12 Nov)
app.include_router(watch_import.router)
app.include_router(money_us_routes.router)     # /money/us-tax
app.include_router(money_itr.router)           # /money/itr
app.include_router(tax_filed.router)           # /tax/filed (a filed return's losses), /money/tax-paid/read (AIS, Form 26AS)
app.include_router(etf_nav.router)             # /invest/etf-gaps
app.include_router(closing_auction.router)     # /trade/closing-auction
app.include_router(vix.router)                 # /trade/vix
app.include_router(biz_updates.router)         # /research/business-updates, /invest/business-updates
app.include_router(shareholders.router)        # /research/holders, /invest/holders
app.include_router(mf_routes.router)           # /invest/funds, /invest/funds/<fund>, /research/fund-moves/<symbol> (feat207mf)
app.include_router(mf_routes.admin_router)     # /admin/funds (feat207mf)
app.include_router(ipo.router)                 # /invest/ipos
app.include_router(ipo_history.router)         # /admin/ipos/history
app.include_router(redflags_routes.router)     # /research/redflags, /research/holders-us
from . import concalls_routes  # noqa: E402
app.include_router(concalls_routes.router)     # /research/earnings-calls, /invest/groups (f5)
app.include_router(stock_futures.router)       # /trade/stock-futures
app.include_router(slb.router)                 # /invest/stock-lending
app.include_router(mtf.router)                 # /invest/margin-funding
app.include_router(heatmap.router)             # /invest/heatmap: the stock heatmap's tiles, from the daily run's stored rows
app.include_router(movers.router)              # /invest/movers: gainers, losers, most traded, volume spikes, 52-week highs and lows
app.include_router(movers.public_router)       # /stocks/<in|us>/movers: the same lists as a public page (before /stocks/<region>/<symbol>)
app.include_router(news_links.router)          # /stocks/news/<id>: a headline's link, sent on to its publisher (before /stocks/<region>/<symbol>)
app.include_router(seo_kit.router)             # seo208: /stocks/sort.js, the public data pages' table sorting (before /stocks/<region>)
app.include_router(ipo_pages.router)           # seo208: /ipo/in, /ipo/in/listed, /ipo/in/<issue>: public IPO pages
app.include_router(company_subpages.router)    # seo208: /stocks/in/<SYM>/dividends, /shareholding, /results, /peers, /corporate-actions
app.include_router(daily_pages.router)         # seo208: /market/in, /market/in/fo-ban-list, /fii-dii, /india-vix...
app.include_router(data_status.router)         # /status and /public/data-status: each dataset's last update and next due time, for anyone
app.include_router(stock_desks.admin_router)   # /admin/stock-desks
app.include_router(ai_admin.router)            # /admin/ai: the AI panel
app.include_router(library_admin.router)       # /admin/stored: everything kept once for every user (R19)
app.include_router(mcp_server.router)          # /mcp and /me/assistant: StratLab in your AI assistant
app.include_router(doc_search.router)          # /research/docs/search: search inside filings and call transcripts (signed in)
app.include_router(doc_search.admin_router)    # /admin/doc-index: the nightly index's switch and runs
from . import embeds, public_themes, share  # noqa: E402  (bet 3: public, shareable research)
app.include_router(share.router)               # /research/share/..., /research/shares: share links to a deep dive or a theme
app.include_router(share.page_router)          # /r/<token>: a share link's public page
app.include_router(public_themes.router)       # /themes, /themes/<in|us>/<slug>: public theme pages
from . import investors  # noqa: E402  (feat108: public pages of individuals named above 1%)
app.include_router(investors.router)           # /investors/in, /investors/in/<slug>: public investor pages
app.include_router(investors.api_router)       # /invest/investors/<slug>: a listed person's spellings, for Follow this holder
from . import golden_inputs  # noqa: E402  (r1c: the golden set's read-only capture of a theme's stored inputs)
app.include_router(golden_inputs.router)        # /admin/theme-engine/golden-inputs
from .company_engine import inputs as company_inputs  # noqa: E402  (cdeck0: the company golden set's read-only capture of one company)
app.include_router(company_inputs.router)       # /admin/company-engine/inputs/{region}/{symbol}
from .company_engine import serve as company_serve, switch as company_switch  # noqa: E402  (cdeck1b: the company deck's modes)
app.include_router(company_switch.router)       # /admin/company-engine/modes, /mode, /rollback, /known-issues, /compare (one company's grades)
from .company_engine.flags import holds as company_flag_holds  # noqa: E402  (cdeck3b: the owner's holds on the checks of the filings)
app.include_router(company_flag_holds.router)  # /admin/company-engine/flags, /flags/hold
app.include_router(theme_routes.admin_router)  # /admin/themes/industries/repick: the owner's switch to have the AI pick a theme's industries again (ex49)
from .theme_engine import overrides as _engine_overrides  # noqa: E402
app.include_router(_engine_overrides.router)   # /admin/theme-engine/overrides and /revalidate: the owner's membership overrides and re-validation reports (r1a)
from .theme_engine import rollup_view as _engine_rollup  # noqa: E402  (cdeck4a: a theme's companies' checks and trends, admin only)
app.include_router(_engine_rollup.router)      # /admin/theme-engine/rollup, /rollup/deck
from .theme_engine import switch as _engine_switch  # noqa: E402
app.include_router(_engine_switch.router)      # /admin/theme-engine/modes, /mode, /rollback, /switch: the per-theme switch-over (r3c)
from .theme_engine import best as _engine_best  # noqa: E402
app.include_router(_engine_best.router)        # /admin/theme-engine/known-issues: the themes served with known issues, worst first (serve170)
app.include_router(embeds.router)              # /embed/price/..., /embed/theme/...: charts other sites may frame
app.include_router(supply_links.router)        # /research/links: customers and suppliers named in filings
app.include_router(supply_links.admin_router)  # /admin/supply-links: the nightly job's switch, AI cap and review queue


RECENT_ERRORS: list[dict] = []   # the last crashes, shown on the admin page
# when this server started, in India time like each error's "at": errors kept from before it are told apart (R7O-006)
SERVER_STARTED_AT = datetime.now(IST).isoformat()


@app.middleware("http")
async def unexpected_errors(request: Request, call_next):
    """Turn crashes into a normal JSON error. Registered before CORS, so the browser can still read it."""
    if request.headers.get("authorization") or request.url.path.startswith(("/stocks/", "/themes", "/public/")):
        memguard.note_person()            # rev140: a person is using the site: the market audits slow down (audit.MarketAudit.loop)
    try:
        return await call_next(request)
    except Exception as e:
        print(connect_redact.mask(traceback.format_exc()), file=sys.stderr)       # a library's error can carry a URL with a key in it
        ref = secrets.token_hex(3).upper()
        tb = traceback.extract_tb(e.__traceback__)
        own = [f for f in tb if "site-packages" not in f.filename and f.name != "unexpected_errors"] or tb   # the deepest frame of our own code
        where = f"{own[-1].filename.rsplit('/', 1)[-1]}:{own[-1].lineno} in {own[-1].name}" if own else ""
        # with the build it happened on: the list is kept across deploys, so an error a later build fixed is told apart from one on the live
        # build (ops49: two errors already fixed in later releases read as live ones)
        RECENT_ERRORS.append({"ref": ref, "at": datetime.now(IST).isoformat(), "method": request.method,
                              "path": request.url.path, "error": connect_redact.mask(f"{type(e).__name__}: {str(e)[:300]}"), "where": where,
                              "build": build_info.info().get("short")})
        del RECENT_ERRORS[:-25]
        _save_errors()
        report(e, ref=ref, path=f"{request.method} {request.url.path}")
        if _source_failed(e, tb):
            return JSONResponse(status_code=503, content={"detail": {"code": "data_unavailable",
                                "message": "A market data source failed while answering this. Try again in a minute "
                                           f"(ref {ref})."}})
        if _database_failed(e, tb):
            return JSONResponse(status_code=503, content={"detail": {"code": "database_unavailable",
                                "message": "StratLab's database isn't answering right now. Nothing you saved is lost; "
                                           f"try again in a minute (ref {ref})."}})
        return JSONResponse(status_code=500, content={"detail": {"code": "server_error",
                            "message": f"Something went wrong on our side ({request.method} {request.url.path}, ref {ref}). "
                                       "Try again in a moment; the admin page lists what failed."}})


SOURCE_FILES = ("/app/kite_service.py", "/app/data/", "/app/intel/net.py", "/app/intel/yahoo.py", "/app/intel/screener.py",
                "/app/intel/finnhub.py", "/app/intel/filings.py", "/app/intel/news.py", "/app/options/data.py", "/app/docs.py")


def _source_failed(e: Exception, tb) -> bool:
    """The crash came from inside a call to a market data source (its library or our client for it), not from
    StratLab's own logic: the user gets "try again", the admin page still lists it."""
    deepest = [f for f in tb if "site-packages" not in f.filename]
    return bool(deepest) and any(x in deepest[-1].filename for x in SOURCE_FILES)


def _database_failed(e: Exception, tb) -> bool:
    """The crash was the database (or the network to it) failing during a database call, not StratLab's code."""
    import httpx
    try:
        from postgrest.exceptions import APIError
    except ImportError:
        APIError = ()
    network = isinstance(e, (httpx.TransportError, ConnectionError, TimeoutError)) or (APIError and isinstance(e, APIError))
    return bool(network) and any(f.filename.endswith(("/app/db.py", "/app/admin.py")) or "/postgrest/" in f.filename for f in tb)


ERRORS_SAVE_AFTER = 2.0       # seconds between two writes of the error list: the rest of a burst goes in one write
_errors_saving = threading.Lock()
_errors_due = [False]          # a write is waiting to go
_errors_saved_at = [float("-inf")]     # monotonic time of the last write


def _save_errors():
    """Keep the error list in the database too, so a restart doesn't wipe it. The first error is written at once; the
    errors after it within ERRORS_SAVE_AFTER seconds go in one later write, of the list as it is then (an error storm
    used to be a write storm: a thread and a write per error)."""
    with _errors_saving:
        if _errors_due[0]:
            return
        _errors_due[0] = True
        delay = max(0.0, _errors_saved_at[0] + ERRORS_SAVE_AFTER - time.monotonic())

    def work():
        with _errors_saving:
            _errors_due[0] = False
            _errors_saved_at[0] = time.monotonic()
            snapshot = json.dumps(RECENT_ERRORS[-25:])
        try:
            db.set_setting("recent_errors", snapshot)
        except Exception as x:
            print("could not save errors:", x)
    t = threading.Timer(delay, work)
    t.daemon = True
    t.start()


ERRORS_KEEP_DAYS = 7          # r58 (the owner: 25 errors from 2 Oct to 12 Nov on the overview, every one fixed since): an error ages out after this


def fresh_errors(errors: list, now: datetime | None = None) -> tuple[list, int]:
    """(the errors of the last ERRORS_KEEP_DAYS days, how many older ones were left out). An error with no readable time is kept: never
    hidden while it may be fresh."""
    now = now or datetime.now(timezone.utc)
    keep, old = [], 0
    for e in errors:
        try:
            at = datetime.fromisoformat(str(e.get("at")))
            at = at if at.tzinfo else at.replace(tzinfo=timezone.utc)
        except (TypeError, ValueError):
            keep.append(e)
            continue
        if (now - at).total_seconds() > ERRORS_KEEP_DAYS * 86400:
            old += 1
        else:
            keep.append(e)
    return keep, old


def _load_errors():
    try:
        saved = json.loads(db.get_setting("recent_errors") or "[]")
        if isinstance(saved, list):
            RECENT_ERRORS[:0] = fresh_errors([e for e in saved if isinstance(e, dict)][-25:])[0]
    except Exception as x:
        print("could not load errors:", x)


app.add_middleware(RequestWaits)      # innermost: a request's source calls don't sleep long on the rate limit
app.add_middleware(db.SettingsMemo)   # each request reads a setting from the database once
app.add_middleware(HeavyGate)   # inside the guard: heavy work takes turns, ordinary pages don't wait behind it
app.add_middleware(HeavyGate, routes=UPLOADS, slots_env="UPLOAD_SLOTS")   # file imports take turns too, in their own gate


class ErrorsAsJson:
    """(acc113, LIVE20-028: the WBHC AI read's "CORS error" on a 5xx) an exception no handler took becomes a JSON 500 here, inside the CORS
    middleware, so the browser reads the error (and the page shows "AI read unavailable") instead of a blocked cross-origin response.
    Starlette's own last-resort 500 is sent outside CORS and carries no CORS headers. Plain ASGI."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        started = False

        async def watch(message):
            nonlocal started
            started = started or message["type"] == "http.response.start"
            await send(message)
        try:
            await self.app(scope, receive, watch)
        except Exception as e:
            if started:
                raise
            print("server error:", scope.get("method"), scope.get("path"), type(e).__name__, str(e)[:160])
            report(e, path=scope.get("path"))
            body = json.dumps({"detail": {"code": "server_error", "message": "Something went wrong on our side. Try again in a moment."}}).encode()
            await send({"type": "http.response.start", "status": 500, "headers": [(b"content-type", b"application/json"),
                                                                                (b"content-length", str(len(body)).encode())]})
            await send({"type": "http.response.body", "body": body})


app.add_middleware(ErrorsAsJson)   # inside CORS: a 500's reply carries the CORS headers too
app.add_middleware(Guard)   # size cap, rate limit, security headers; inside CORS so its replies stay readable
app.add_middleware(CORSMiddleware, allow_origins=settings.FRONTEND_ORIGINS,
                   allow_methods=["*"], allow_headers=["*"], max_age=7200)   # a browser asks before each call only every 2 h, not 10 min


HEAD_PATHS = re.compile(r"^/(?:stocks(?:/.*)?|ipo(?:/.*)?|market(?:/.*)?|blog(?:/.*)?|themes(?:/.*)?|investors(?:/.*)?|r/[^/]+|embed/.+|status|sample-deck|streak-alternative|sitemap\.xml|sitemaps/[^/]+|robots\.txt|\.well-known/assetlinks\.json)$")


class HeadAsGet:
    """HEAD on a public page (company pages, sitemaps, robots) is answered as GET is, with the same status and headers
    and no body, its Content-Length that of what GET sends: link checkers and crawlers probe with HEAD (DK-033:
    /stocks/... answered 405). Plain ASGI, so every other request passes straight through."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] != "HEAD" or not HEAD_PATHS.match(scope["path"]):
            return await self.app(scope, receive, send)
        start, size = {}, 0

        async def drop_body(message):
            nonlocal size
            if message["type"] == "http.response.start":
                start.update(message)
            elif message["type"] == "http.response.body":
                size += len(message.get("body") or b"")
                if not message.get("more_body"):
                    headers = [(k, v) for k, v in start["headers"] if k.lower() != b"content-length"]
                    await send({**start, "headers": headers + [(b"content-length", str(size).encode())]})
                    await send({"type": "http.response.body", "body": b""})

        await self.app({**scope, "method": "GET"}, receive, drop_body)


# seo102: an ETag on every public page, sitemap and robots.txt, and 304 Not Modified when the asker already holds that copy
# (If-None-Match), so a crawler re-reading 13,000 company pages spends its visit on the pages that changed (Search Console:
# "Discovered, currently not indexed"); the tag is of the page as the server writes it, before compression (weak: W/)
CONDITIONAL_TYPES = (b"text/html", b"application/xml", b"text/xml", b"text/plain")


def etag_of(body: bytes) -> str:
    return 'W/"' + hashlib.sha1(body).hexdigest()[:20] + '"'


def etag_matches(header: str | None, tag: str) -> bool:
    """Whether an If-None-Match header names `tag` (weak comparison, RFC 9110 13.1.2), or is "*"."""
    if not header:
        return False
    want = tag.removeprefix("W/")
    return any(t.strip() == "*" or t.strip().removeprefix("W/") == want for t in header.split(","))


class Conditional:
    """Plain ASGI, for GET on a public page (HEAD_PATHS): a 200 HTML, XML or text answer is sent with its ETag, or as an empty 304 with
    the same headers when the request's If-None-Match names it. Anything else (another status or type, a cookie, no-store, a tag
    already set) passes through untouched."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] != "GET" or not HEAD_PATHS.match(scope["path"]):
            return await self.app(scope, receive, send)
        asked = next((v.decode("latin-1") for k, v in scope.get("headers") or [] if k == b"if-none-match"), None)
        start: dict = {}
        chunks: list[bytes] = []
        through = False

        async def hold(message):
            nonlocal through
            if message["type"] == "http.response.start":
                heads = {k.lower(): v for k, v in message.get("headers") or []}
                if (message.get("status") != 200 or not heads.get(b"content-type", b"").startswith(CONDITIONAL_TYPES)
                        or b"set-cookie" in heads or b"etag" in heads or b"no-store" in heads.get(b"cache-control", b"")):
                    through = True
                    return await send(message)
                start.update(message)
                return
            if message["type"] != "http.response.body" or through:
                return await send(message)
            chunks.append(message.get("body") or b"")
            if message.get("more_body"):
                return
            body = b"".join(chunks)
            tag = etag_of(body)
            headers = [(k, v) for k, v in start.get("headers") or [] if k.lower() != b"etag"] + [(b"etag", tag.encode())]
            if etag_matches(asked, tag):
                kept = [(k, v) for k, v in headers if k.lower() not in (b"content-length", b"content-type")]
                await send({"type": "http.response.start", "status": 304, "headers": kept})
                return await send({"type": "http.response.body", "body": b""})
            await send({**start, "headers": headers})
            await send({"type": "http.response.body", "body": body})

        await self.app(scope, receive, hold)


app.add_middleware(Conditional)   # inside the compression: the tag is of the page itself, whatever encoding it goes out in
app.add_middleware(GZipMiddleware, minimum_size=1000, compresslevel=6)   # JSON and pages go compressed (a chart is 5x smaller)
app.add_middleware(HeadAsGet)     # outside even the compression, so HEAD sees what GET sends


# ---------- helpers ----------
def upgrade(message: str, code: str = "upgrade_required"):
    err(402, code, message)


def need(profile, feature: str, what: str):
    """Stop with an upgrade message when the plan doesn't include a feature (pass146: nor a tax pass, for the tax features)."""
    if not tax_pass.allows(profile, feature):
        upgrade(f"{what} {'is' if not what.endswith('s') else 'are'} on the {PLANS[FEATURE_PLAN[feature]]['name']} plan.")


def check_group_size(profile, n: int):
    cap = group_size(profile)       # a Free account in the grace keeps the old 10 (plans._limit)
    if n > cap:
        bigger = next((PLANS[p]["name"] for p in ("basic", "pro") if PLANS[p]["group_size"] >= n), None)
        upgrade(f"Your plan tests groups of up to {cap} instruments; this one has {n}."
                + (f" {bigger} goes up to {PLANS['pro' if bigger == 'Pro' else 'basic']['group_size']}." if bigger else ""))


def month_start_iso() -> str:
    return datetime.now(IST).replace(day=1, hour=0, minute=0, second=0, microsecond=0).isoformat()


def backtests_used(profile) -> int:
    return db.count_usage(profile["id"], "backtest", month_start_iso())


def all_indicators(profile) -> bool:
    """Every indicator, not just price, SMA, EMA and RSI (Basic and up)."""
    return has_indicators(profile["_plan"])


def fno(profile) -> bool:
    """Indian futures and options (Pro)."""
    return has_fno(profile["_plan"])


def lift(plan: str, key: str, what: str) -> str:
    """The end of an upgrade message: which plan lifts a count limit, and to what (" Basic gives 100 a month.")."""
    nxt = bigger_plan(plan, key)
    if not nxt:
        return ""
    cap = PLANS[nxt.lower()][key]
    return f" {nxt} has no limit on {what}." if cap is None else f" {nxt} gives {cap}."


def check_id(sid: str) -> str:
    """Saved strategy and session ids are UUIDs; anything else would make Postgres error out."""
    try:
        return str(uuid.UUID(sid))
    except ValueError:
        err(404, "not_found", "Not found.")


def get_instrument(inst_id: str) -> tuple:
    prov, inst = markets.resolve(inst_id)
    if prov is None:
        err(400, "market_unavailable", "That market isn't connected yet.")
    if not prov.ready():
        raise KiteNotReady("Market data for this market is offline right now.")
    if not inst:
        err(404, "instrument_not_found", "That instrument was not found. Search again.")
    return prov, inst


def sip_closes(inst_id: str) -> tuple[dict, list[dict]]:
    """(the instrument, its daily candles over the SIP test's ten years) for a SIP leg: from the broker while its session
    is on; else, or for an id by symbol ("IN:RELIANCE", from the company search), the stored company list and the daily
    closes the company pages chart offline (DG-030, DP2-002: the test only needs past closes, but needed a live broker
    session and answered "offline" from Saturday 01:30 to Sunday 08:00)."""
    prov, inst = markets.resolve(inst_id)
    market, key = split_id(inst_id)
    if prov is not None and prov.ready() and inst:
        return inst, prov.history(inst, "1d", sip_test.HISTORY_DAYS) or []
    if market != "IN":
        return get_instrument(inst_id)[1], []
    sym = (inst or {}).get("symbol")
    if not sym and key.isdigit():
        sym = (_quiet(kite.instrument, int(key)) or {}).get("symbol")      # the day's list, while it is still held
    sym = (sym or ("" if key.isdigit() else key)).strip().upper()
    hit = _quiet(suggester.find, sym, "IN") if sym else None
    if not sym or not (hit or stock_pages.find("IN", sym)):
        if not kite.ready():
            raise KiteNotReady("Indian market data is offline right now, and that stock isn't on the stored list.")
        err(404, "instrument_not_found", "That instrument was not found. Search again.")
    name = (hit or {}).get("name") or (inst or {}).get("name") or sym
    kind = instrument_kinds.base(instrument_kinds.classify(sym, None, name))
    found = {"symbol": sym, "name": name, "market": "IN", "exchange": "NSE", "type": "ETF" if kind == "etf" else "EQ"}
    try:
        bars = research_hub.chart("IN", sym, "max", "1d")["candles"]
    except Exception:
        bars = []
    return found, bars


def check_features(profile, strategy: Strategy, inst: dict | None):
    never = rule_check.problems(strategy)["never"]
    if never:      # R18-002: "Price is below 0" never holds, and the other rule of an "any of these" list traded alone
        err(400, "rule_never_true", f"{'These rules' if len(never) > 1 else 'This rule'} can never be true, so nothing was run: "
            + "; ".join(f"\"{t}\"" for t in dict.fromkeys(never)) + ". Change or remove it in the rules.")
    if not fno(profile) and needs_fno(inst):
        upgrade("Indian F&O is on the Pro plan.")
    if not all_indicators(profile) and needs_indicators(strategy):
        upgrade("This strategy uses indicators beyond price, SMA, EMA and RSI (MACD, Bollinger Bands, VWAP, Supertrend, ADX, "
                "Stochastic, Donchian and more). Basic unlocks all of them.")


def offline_when(message: str) -> str:
    """An offline answer that says when Indian data comes back: the next automatic data login, in India time (R48-002/003:
    "offline right now. Try again soon." on a Saturday night, when it comes back on Monday morning)."""
    try:
        nxt = next_auto_login()
    except Exception:
        nxt = None
    if not nxt or "comes back" in message:
        return message
    at = datetime.fromisoformat(nxt)
    # the day by name, as the banner says it (DE-002: "today at 08:00 IST" while it was still Saturday where the reader is)
    day = f"on {at:%a} {at.day} {at:%b}"
    return f"{message.rstrip('.').replace(' Try again soon', '').replace(' right now', '')}. Indian market data comes back with the daily data login, {day} at {at:%H:%M} IST."


@app.exception_handler(KiteNotReady)
def _kite_not_ready(request, exc):
    return JSONResponse(status_code=503, content={"detail": {"code": "data_offline", "message": public_text(offline_when(str(exc)))}})


@app.exception_handler(research.ResearchError)
def _research_error(request, exc):
    return JSONResponse(status_code=exc.status, content={"detail": {"code": exc.code, "message": public_text(exc.message, owner=for_the_owner(request.url.path))}})


@app.exception_handler(HTTPException)
async def _http_error(request, exc):
    """Release 236: an error raised with responses.err: a server setting it names is said to the owner alone (branding.for_the_owner)."""
    d = exc.detail
    if isinstance(d, dict) and isinstance(d.get("message"), str):
        exc = HTTPException(exc.status_code, {**d, "message": public_text(d["message"], owner=for_the_owner(request.url.path))}, exc.headers)
    return await http_exception_handler(request, exc)


PUBLIC_PAGES = ("/stocks", "/themes", "/investors", "/ipo", "/market", "/blog", "/embed", "/v/", "/c/", "/r/")      # the addresses vercel.json sends here


@app.exception_handler(StarletteHTTPException)
async def _no_such_address(request, exc):
    """An address no page answers, under the public pages: the site's own page saying so, with the ways on. Every other market or mistyped name there
    ("/market/us", "/market/in/fii") was answered {"detail":"Not Found"} in the visitor's browser (31 Dec 2026). The app's own calls keep their answer."""
    if exc.status_code == 404 and request.method in ("GET", "HEAD") and request.url.path.startswith(PUBLIC_PAGES) and "text/html" in request.headers.get("accept", ""):
        return HTMLResponse(seo_kit.missing("No page at this address", "The address may be mistyped, or the page has moved.",
                                            [("/stocks", "Companies"), ("/themes", "Themes"), ("/market/in", "Indian market data today"), ("/ipo/in", "IPOs in India"),
                                             ("/blog", "The blog")]), status_code=404)
    return await http_exception_handler(request, exc)


@app.exception_handler(db.DatabaseUnavailable)
def _database_unavailable(request, exc):
    """A database read for this request ran out of time (app/db.py): said in seconds, not a hang until the proxy's 502."""
    print("database unavailable:", request.method, request.url.path, str(exc)[:160])
    return JSONResponse(status_code=503, headers={"Retry-After": "5"}, content={"detail": {
        "code": "db_unavailable", "message": "Couldn't reach the database, try again."}})


@app.exception_handler(DataError)
def _data_error(request, exc):
    return JSONResponse(status_code=502, content={"detail": {"code": "data_error", "message": public_text(str(exc))}})


def _finite_json(v):
    """A value safe to send as JSON: NaN and ±Infinity (which Python's JSON reader accepts in a request body) become
    text, so echoing a bad input back in a 422 can't crash the reply."""
    if isinstance(v, float) and not math.isfinite(v):
        return str(v)
    if isinstance(v, dict):
        return {k: _finite_json(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_finite_json(x) for x in v]
    return v


@app.exception_handler(RequestValidationError)
def _invalid_request(request, exc):
    """FastAPI's own 422, with any NaN or Infinity in the echoed input made safe to send."""
    return JSONResponse(status_code=422, content={"detail": _finite_json(jsonable_encoder(exc.errors()))})


@app.exception_handler(kite_exc.KiteException)
def _kite_error(request, exc):
    print("market data request failed:", exc)
    return JSONResponse(status_code=502, content={"detail": {"code": "data_error",
                        "message": "The market data request failed. Try again in a moment."}})


# ---------- account ----------
@app.get("/health")
def health():
    """Public: only whether things are up. Provider details are on the admin page.
    `data_online`: the Indian market data login is valid, so Indian prices (quotes, charts, company pages) are read live.
    `feed`: the streaming tick connection that only live paper-trading sessions on Indian instruments use. It opens with
    the first such session and stays shut while there is none ("idle"), which says nothing about prices elsewhere;
    "disconnected" means it was opened and has dropped. `feed_connected` is kept for monitors that read it.
    503 while a new container reads what its first page needs (`starting`): the host sends people to it once this answers 200."""
    if starting():
        return JSONResponse({"ok": False, "starting": True, "version": build_info.info()["short"]}, status_code=503)
    return {"ok": True, "data_online": kite.ready(), "feed_connected": hub.connected,
            "feed": "connected" if hub.connected else "disconnected" if hub.started else "idle",
            "ai_configured": any(p["in_use"] for p in ai_health()), "version": build_info.info()["short"]}


@app.get("/public/data-online")
def data_status():
    """Public: whether Indian prices are read live and, while they aren't, the same note /me carries (India closed today
    anyway, when the next data login runs). The app asks for it as it starts, beside the sign-in check, so the page's first
    frame already carries the offline line instead of pushing the page down when /me answers later (LIVE11B-004)."""
    return {"data_online": kite.ready(), "data_note": data_note()}


@app.get("/version")
def version():
    """Public: which build is running (the commit, its branch, when it was built if the deploy says, when this server
    started). From the host's deploy variables only, never a key (app/build_info.py, R24-009)."""
    return build_info.info()


@app.get("/plans")
def plans():
    return PLANS


@app.get("/pricing")
def prices():
    """Prices in every currency StratLab shows, which currency each is charged in, country → currency, and the offer
    in force today (payments on or not, the launch offer), so the public pages say what the app does."""
    # `invoice.gst`: invoices carry GST (a GSTIN is set in Admin → Money), so the pages only promise a GST invoice then (R7M-001)
    return {**pricing.public(), "offer": offer_state(), "invoice": {"gst": invoices.gst_registered()},
            "tax_pass": tax_pass.offer() if billing.enabled() else None,       # pass146: the price and the day a pass bought today runs to
            "deck_pass": deck_pass.offer() if billing.enabled() else None}     # follow211: one company's deck: its price and its days


def fx_rate(code: str) -> float:
    """Rupees per unit of a currency, from the market data source (e.g. EURINR=X). A currency the source has no rupee
    pair for (SAR, NOK, QAR: "Couldn't read" in Admin, R7O-008) goes through the dollar: rupees per dollar over its
    units per dollar ("SAR=X"); for a currency pegged to the dollar, the peg when that read fails too."""
    return pricing.cross_rate(code, lambda pair: research_hub.yahoo.meta(pair).get("price"))


def rates_pass() -> bool | None:
    """One read of the exchange rates; whether it failed (any currency without an answer counts). None: another
    container leads, so nothing was read (the loop asks again soon, it is not a finished pass)."""
    try:
        if not leader.leading():      # another container leads: it runs this pass
            return None
        return bool(pricing.refresh_rates(fx_rate).get("errors"))
    except Exception as e:
        print("exchange rate refresh failed:", e)
        return True


def rates_job():
    """Once a day: exchange rates, so prices in other currencies follow the rupee price. A failed read is asked again in an hour."""
    time.sleep(120)
    tries = 0
    while True:
        failed = rates_pass()
        if failed is not None:
            job_status.pass_ended("fx-rates", "Some currencies' rates couldn't be read; prices use the last ones." if failed else None)
        tries = tries + 1 if failed else 0
        time.sleep(next_pass_in(failed, tries))


def prices_view() -> dict:
    try:
        fx = json.loads(db.get_setting(pricing.RATES) or "{}")
    except Exception:
        fx = {}
    # each rate's own time of reading (one kept from before has its older time), and the oldest of them: "at" moves only
    # when every rate was read, so it stays still (or None on a first read with an error) while one currency keeps failing
    read = {c: pricing.rate_at(c) for c in (fx.get("rates") or {})}
    read = {c: t for c, t in read.items() if t}
    return {"currencies": pricing.table(), "fixed_on": pricing.FIXED_ON, "rates_at": min(read.values()) if read else None, "rates_read_at": read,
            "rate_errors": fx.get("errors") or []}


@app.get("/admin/prices")
def admin_prices(_=Depends(admin.admin_profile)):
    """Every currency's prices (automatic from the rupee price unless fixed), rates and Razorpay plan IDs."""
    return prices_view()


@app.post("/admin/prices/rates")
def admin_prices_rates(_=Depends(admin.admin_profile)):
    """Read today's exchange rates now instead of waiting for the daily run."""
    pricing.refresh_rates(fx_rate)
    return prices_view()


@app.put("/admin/prices")
def admin_set_prices(req: PricesReq, _=Depends(admin.admin_profile)):
    try:
        pricing.save(req.currencies)
    except ValueError as e:
        err(400, "bad_price", str(e))
    return prices_view()


class CurrencyPlansReq(BaseModel):
    currencies: list[str] = Field(default_factory=lambda: ["USD", "EUR", "GBP"], max_length=5)


class PaymentsPauseReq(BaseModel):
    on: bool


@app.get("/admin/payments-pause")
def admin_payments_pause(_=Depends(admin.admin_profile)):
    """Admin → Money → Payments: whether new payments are paused, who set the switch and when, and its earlier changes (pay_pause.py)."""
    return pay_pause.admin_view()


@app.put("/admin/payments-pause")
def admin_set_payments_pause(req: PaymentsPauseReq, who=Depends(admin.admin_profile)):
    """Pause new payments, or take them again. Nothing changes at Razorpay: renewals, webhooks, cancelling and refunds go on either way."""
    if not req.on and pay_pause.forced():
        err(409, "payments_forced", "The server's own setting (PAYMENTS_PAUSED) holds the pause on. Remove it in Railway, then turn payments on here.")
    out = pay_pause.set_on(req.on, who.get("email"))
    log.info("admin %s: new payments %s", who.get("email"), "paused" if req.on else "on again")
    return out


@app.get("/admin/offers")
def admin_offers(_=Depends(admin.admin_profile)):
    """price102: the founding-member offer (its plans, deadline, paying customers against the 100, why it is closed) and the student
    requests."""
    return offers.admin_view()


@app.put("/admin/offers/plans")
def admin_offer_plans(req: OfferPlansReq, who=Depends(admin.admin_profile)):
    """price102: the founding-member and student Razorpay plan IDs, pasted from the Razorpay dashboard (a blank one clears it)."""
    try:
        offers.save_plan_ids(req.model_dump(exclude_unset=True))
    except ValueError as e:
        err(400, "bad_plan_id", str(e))
    log.info("admin %s: offer plans %s", who.get("email"), sorted(req.model_dump(exclude_unset=True)))
    return offers.admin_view()


@app.post("/admin/offers/razorpay-plans")
def admin_make_offer_plans(who=Depends(admin.admin_profile)):
    """price102: make the three offer plans at Razorpay with the app's own key, in rupees, every year (as "Make the currency plans" does),
    and store their IDs. A plan already set is kept. Pressed by the owner in Admin → Money → Prices outside India; nothing calls it by itself."""
    if cashfree.on():
        err(409, "not_needed", "Cashfree needs no plans made: prices are charged as they stand.")
    made, error, have = {}, None, offers.plan_ids()
    for field in offers.FIELDS:
        if have[field]:
            continue
        plan = field.split("_")[1]
        # price210: Basic's ₹4,999 is its yearly price for everyone, not an offer
        kind = "founding member" if field == "founding_pro_year" else "student" if field.startswith("student") else ""
        try:
            got = billing.client().plan.create({
                "period": "yearly", "interval": 1,
                "item": {"name": f"StratLab {plan.title()} ({kind + ', ' if kind else ''}yearly)", "amount": offers.AMOUNT[field] * 100, "currency": "INR",
                         "description": f"StratLab {plan.title()} plan, billed yearly" + (f", {kind} price" if kind else "")},
                "notes": {"plan": plan, "period": "year", "currency": "INR", **({"offer": field.split("_")[0]} if kind else {})}})
            made[field] = got["id"]
        except Exception as e:
            error = public_text(str(e))[:200]
            break
    if made:
        offers.save_plan_ids(made)
    log.info("admin %s: offer plans made %s", who.get("email"), sorted(made))
    return {"made": made, **({"error": error} if error else {}), **offers.admin_view()}


@app.post("/admin/students/{user_id}")
def admin_student_decision(user_id: str, req: StudentDecisionReq, who=Depends(admin.admin_profile)):
    """price102: approve a student's request at the student price ("price") or with Basic for a year given by hand ("grant"), or turn it down."""
    try:
        row = offers.decide(user_id, req.decision, who.get("email"))
    except LookupError as e:
        err(404, "no_request", str(e))
    except ValueError as e:
        err(400, "bad_decision", str(e))
    log.info("admin %s: student %s %s", who.get("email"), user_id, req.decision)
    return {"request": row, "students": offers.requests()}


@app.post("/student/apply")
def student_apply(req: StudentReq, profile=Depends(current_profile)):
    """price102 (GTM P3): ask for the student price of Basic (₹2,499 a year). The owner checks the college email or ID note by hand."""
    throttle(profile, "student_apply", 3, 3600, "That's a lot of requests in an hour. Try again later.")
    try:
        offers.apply(profile, req.college, req.college_email, req.note)
    except ValueError as e:
        err(400, "bad_request", str(e))
    return {"student": offers.student_public(profile["id"])}


@app.post("/admin/prices/razorpay-plans")
def admin_make_currency_plans(req: CurrencyPlansReq, who=Depends(admin.admin_profile)):
    """Make the Razorpay plans that let a currency be charged in that currency at its fixed price (the owner, 25 Oct:
    "$8 should be what a US card pays"), one per plan and period, and store their IDs. A plan already stored is kept.
    Razorpay refuses a currency the account can't charge (International Payments off): that currency's error is
    returned and nothing is stored for it, so it stays charged in rupees."""
    if cashfree.on():
        err(409, "not_needed", "Cashfree needs no plans made: every price is charged in rupees.")
    out = {}
    names = {"basic": "Basic", "pro": "Pro"}
    for code in req.currencies:
        row = pricing.table().get(code)
        if not row or code == "INR":
            out[code] = {"error": "Not a currency StratLab prices in."}
            continue
        made, error = {}, None
        for plan in ("basic", "pro"):
            for period, suffix in (("monthly", ""), ("yearly", "_year")):
                field = f"plan_{plan}{suffix}"
                if row.get(field):
                    continue
                amount = row[f"{plan}{suffix}"]
                try:
                    got = billing.client().plan.create({
                        "period": period, "interval": 1,
                        "item": {"name": f"StratLab {names[plan]} ({code}, {period})", "amount": int(round(float(amount) * 100)),
                                 "currency": code, "description": f"StratLab {names[plan]} plan, billed {period} in {code}"},
                        "notes": {"plan": plan, "period": "year" if suffix else "month", "currency": code}})
                    made[field] = got["id"]
                except Exception as e:
                    error = public_text(str(e))[:200]
                    break
            if error:
                break
        if made:
            pricing.save({code: made})
        out[code] = {"made": made, **({"error": error} if error else {})}
    log.info("admin %s: currency plans %s", who.get("email"), {c: sorted((v.get("made") or {})) for c, v in out.items()})
    return {"result": out, **prices_view()}


@app.get("/me")
def me(profile=Depends(current_profile)):
    uid = profile["id"]
    # the person's settings read below one by one, in one database call (R11E: 11 to 18 round trips on a cold /me)
    db.prefetch_settings([alerts.ALERT_OFF + uid, daily_report.PREFS + uid, holdings.KEY + uid, user_data.WATCHLIST + uid,
                          push.KEYS, feedback.NOTE_KEY + uid, admin.TEST_ACCOUNTS,       # (conv101: the test accounts, for `internal`)
                          offers.STUDENT_KEY + uid,                                      # (price102: the person's student request)
                          growth.BONUS_KEY + uid,                                        # (auto105: extra backtests from invites)
                          deck_pass.KEY + uid,                                           # (follow211: the companies whose deck was bought)
                          tax_pass.KEY + uid])                                           # (pass146: the tax pass)
    try:
        lifecycle.seen(profile)       # remembers the visit; welcomes a brand-new account
    except Exception as e:
        print("lifecycle visit failed:", str(e)[:160])
    plan = profile["_plan"]
    # the site owner's "View as": every plan field below reads as that plan (no launch offer, no stored plan); the real
    # plan and billing are untouched in the database, and billing changes are refused while it is on
    seen = profile.get("_view_as") if profile.get("_view_as") in PLANS else None
    paid = seen or (profile.get("_paid_plan", plan) if profile.get("_paid_plan", plan) in PLANS else "free")
    info = plan_info(plan, profile)          # a Free account in the grace: the counts it still has (plans.free_grace_until)
    reads_today = _usage_pool.submit(research_routes.ai_reads_today, profile)
    used = month_usage(profile["id"], ("backtest", "ai", "deepdive", "deck", "theme"))
    reads_cap = research_routes.ai_cap(profile)
    return ok({
        "id": profile["id"], "email": profile.get("email"),
        # conv101 (T2): one of StratLab's own accounts (an admin or a test account): the browser then sends no analytics, and marks the device
        "internal": product_analytics.internal(profile),
        "plan": plan, "plan_info": info, "paid_plan": seen or profile.get("_paid_plan", plan),
        "view_as": seen,
        "promo": {"until": until.isoformat()} if not seen and (until := promo_until()) and promo_active() else None,
        "free_basic_until": fb.isoformat() if not seen and profile.get("_paid_plan") == "free" and (fb := free_basic_until(profile)) else None,
        # auto105: the 7-day Pro trial of a new account while it runs ({until, days_left, days}), else None
        "pro_trial": pro_trial.public(profile) if not seen and profile.get("_paid_plan") == "free" and not promo_active() else None,
        "billing": ({"subscribed_plan": None if seen == "free" else seen, "status": None if seen == "free" else "active",
                     "renews_or_ends": None, "cancel_at_period_end": False, "given_by_owner": False} if seen else
                    {"subscribed_plan": profile.get("plan"), "status": profile.get("plan_status"),
                     "renews_or_ends": profile.get("current_period_end"),
                     "cancel_at_period_end": bool(profile.get("cancel_at_period_end")),
                     # Release 266: bought as one payment (Cashfree): it ends by itself; near its end it can be paid for again
                     "one_payment": plan_pass.one_payment(profile), "pay_again": cashfree.on() and plan_pass.can_pay_again(profile),
                     "pending_order": p if cashfree.on() and str(p := profile.get("pending_subscription_id") or "").startswith("sl_") else None,
                     # a paid plan the site owner gave by hand (Admin → Change plan): nothing renews and nothing to cancel
                     "given_by_owner": profile.get("_paid_plan", plan) != "free" and not profile.get("razorpay_subscription_id")}),
        "signed_in_with": profile.get("_signed_in_with"),
        "deck_passes": deck_pass.held(uid),        # follow211: the companies whose deck was bought and still runs
        "deck_orders": deck_pass.waiting(uid),     # ...and those with an order not settled yet: their page asks once if it was paid
        "tax_pass": tax_pass.status(uid),          # pass146: {"until", "features"} while a tax pass runs, else None
        "usage": {"backtests_used": used["backtest"], "backtests_limit": info["backtests_per_month"],
                  "ai_used": used["ai"], "ai_limit": info["ai_builds_per_month"],
                  "deepdive_used": used["deepdive"], "deepdive_limit": info["deepdives_per_month"],
                  "deck_used": used["deck"], "deck_limit": info["decks_per_month"],
                  # FREE-TIER: new themes mapped this month (a theme already in the library never counts); the site's admins have no limit
                  "theme_used": used["theme"], "theme_limit": None if admin.is_admin(profile) else info["themes_per_month"],
                  # the plan's own limits (what the Plans page lists), and why they're lifted now when they are
                  "deepdive_plan_limit": PLANS[paid]["deepdives_per_month"], "deck_plan_limit": PLANS[paid]["decks_per_month"],
                  # fresh AI reads today against the person's daily cap (None: no cap), said on Account (R8O-002)
                  "ai_reads_today": reads_today.result(), "ai_reads_limit": reads_cap,
                  "ai_reads_cap_for": "admin" if admin.is_admin(profile) else None,
                  # the viewed plan's own cap, so an admin's "View as Free or Basic" can say "35 of 60 (not enforced for you)" (R9P-005)
                  "ai_reads_plan_limit": ai_reads_per_day(paid),
                  # the daily safety cap on unlimited AI builds (Pro's), said beside the month's count like the Plans card
                  "ai_builds_per_day": AI_BUILDS_PER_DAY if info["ai_builds_per_month"] is None else None,
                  "lifted_by": "the launch offer" if promo_active() and not seen else None},
        "trial": trial_state(profile) if plan == "free" else None,
        # FREE-TIER: an account made before the smaller Free plan: when its counts change and exactly what changes (Account, My space)
        "free_change": None if seen else free_change_notice(profile),
        # a follower runs no sessions: the running rows are in the database
        "live_running": len(manager.user_running(profile["id"])) if leader.leading() else db.count_running(profile["id"]),
        "live_limit": info["live_limit"],
        "alerts": {"channels": alerts.ready_channels(), "enabled": bool(profile.get("alerts_enabled")), "telegram_chat_id": profile.get("telegram_chat_id"),
                   "telegram_verified": alerts.telegram_verified(profile),
                   "email": profile.get("alert_email"), "email_off": not alerts.alert_emails_on(profile["id"]), "daily_report": daily_report.wants_report(db, profile["id"])},
        "prefs": prefs_out(prefs_of(profile["id"])),
        "data_online": kite.ready(),
        "data_note": data_note(),
        "billing_enabled": billing.enabled(), "yearly_enabled": billing.yearly_enabled(), "plans": public_plans(),
        "offer": offer_state(promo=not seen),
        # price102: the person's student request and, once approved at it, the price their Basic yearly checkout is at
        "student": None if seen else offers.student_public(uid),
        "onboarding": onboarding_of(profile["id"]),
        "notes": feedback.notes_for(uid),          # one-line notes for the person: a figure they reported was fixed
        "established": established_of(profile["id"]),
        # whether My Holdings has any stock, so the Money space's main button says "Update holdings", not "Add your holdings" (LIVE1C-055)
        "has_holdings": has_holdings(profile["id"]),
        "is_admin": admin.is_admin(profile),
    })


@app.get("/me/limits")
def my_limits(profile=Depends(current_profile)):
    """Every kept-count limit the Plans page lists, with what the account holds against it, for Account and Settings' "Your usage"
    (DP2-031: it showed the monthly counts only). Its own call, so /me, which every page opens with, reads no more. A
    limit of None is none; `used` is None where a count can't be read."""
    plan, uid = profile["_plan"], profile["id"]

    def n(fn):
        try:
            return fn()
        except Exception:
            return None
    jobs = {"stock_alerts": lambda: sum(1 for a in stock_alerts.items(uid) if a.get("status") == "active"),
            "screens": lambda: len(screens.items(uid)), "holdings": lambda: len(holdings.load(uid)["items"]),
            "mf_schemes": lambda: len(money_mf.load(uid)["schemes"]), "networth_items": lambda: len(money_networth.load(uid)["items"]),
            # LIVE14B-014: the journal's closed trades (chart replay practice aside), as its page counts them: "–" stood beside 9 trades
            "journal_trades": lambda: _journal_count(uid)}
    got = {k: _usage_pool.submit(n, f) for k, f in jobs.items()}
    rows = [{"key": k, "used": got[k].result() if k in got else None, "limit": limit_of(profile, k), "next": bigger_plan(plan, k)}
            for k in ("stock_alerts", "screens", "holdings", "mf_schemes", "networth_items", "journal_trades")]
    return ok({"plan": PLANS[plan]["name"], "rows": rows})


def _journal_count(uid: str) -> int:
    """The closed trades the journal holds (practice trades aside), as Trade: journal counts them against the plan's limit."""
    from . import journal as J
    from .journal_routes import today as j_today
    return sum(1 for t in J.trades(uid, J.load(uid), j_today())["trades"] if t["src"] != "practice")


# LIVE7B-002: a Refresh of a stored read is a fresh AI read, held to that one daily count (no separate refresh count)
USAGE_LABELS = {"research_ai": "Fresh AI reads, refreshes included", "search_ai": "AI answers in the search box",
                "theme": "New themes mapped", "backtest": "Backtests", "ai": "AI strategy builds", "ai_day": "AI strategy builds today",
                "deepdive": "Company analyses", "deck": "Decks (PDF or PowerPoint)", "stock_alerts": "Active stock alerts",
                "screens": "Saved screens", "holdings": "Stocks in My Holdings", "mf_schemes": "Mutual fund schemes",
                "networth_items": "Net worth entries", "journal_trades": "Journal trades kept"}


@app.get("/me/usage")
def my_usage(profile=Depends(current_profile)):
    """Every per-person limit the app enforces, each with what's used, the limit (None: no limit) and when it starts again ("day":
    midnight India time, "month": the 1st, None: a kept count that goes down when something is removed). R19 (owner, 7 Nov: "tell them
    about their daily quota left"): Settings' "Your usage" table and the note beside every Refresh button read this one call."""
    plan, uid = profile["_plan"], profile["id"]
    info = plan_info(plan, profile)
    is_admin = admin.is_admin(profile)

    def n(fn):
        try:
            return fn()
        except Exception:
            return None
    day, month = research_routes.ai_day_start(), month_start_iso()
    counts = {"research_ai": _usage_pool.submit(n, lambda: research_routes.ai_reads_today(profile)),
              "search_ai": _usage_pool.submit(n, lambda: db.count_usage(uid, research_routes.SEARCH_KIND, day)),
              **{k: _usage_pool.submit(n, lambda k=k: db.count_usage(uid, k, month)) for k in ("theme", "backtest", "ai", "deepdive", "deck")}}
    limits = {"research_ai": research_routes.ai_cap(profile),
              "backtest": info["backtests_per_month"], "ai": info["ai_builds_per_month"], "deepdive": info["deepdives_per_month"],
              "deck": info["decks_per_month"], "search_ai": research_routes.search_cap(profile),
              "theme": None if is_admin else info["themes_per_month"]}
    resets = {"research_ai": "day", "search_ai": "day", "theme": "month", "backtest": "month", "ai": "month", "deepdive": "month",
              "deck": "month"}
    rows = [{"key": k, "label": USAGE_LABELS[k], "used": counts[k].result(), "limit": limits[k], "resets": resets[k]} for k in counts]
    if info["ai_builds_per_month"] is None and not is_admin:
        # LIVE16B-008: unlimited builds a month still have the daily safety cap (ai_allowance), as /new and Plans say ("up to 200 a day"):
        # the table showed "AI strategy builds 5 (no limit)" with no daily row
        rows.insert(next(i for i, r in enumerate(rows) if r["key"] == "ai") + 1,
                    {"key": "ai_day", "label": USAGE_LABELS["ai_day"], "used": n(lambda: db.count_usage(uid, "ai", day)), "limit": AI_BUILDS_PER_DAY, "resets": "day"})
    try:
        kept = json.loads(my_limits(profile).body)["rows"]
    except Exception:
        kept = []
    rows += [{"key": r["key"], "label": USAGE_LABELS.get(r["key"], r["key"]), "used": r["used"], "limit": r["limit"], "resets": None} for r in kept]
    for r in rows:
        r["left"] = None if r["limit"] is None or r["used"] is None else max(0, r["limit"] - r["used"])
    # FREE-TIER: a plan with no Refresh of a stored read (Free outside its grace): the note beside Refresh says where it is
    from . import computed
    from .plans import refreshes_allowed
    word = computed.plan_word(profile)
    # LIVE9A-003: a Free account made before the smaller Free plan keeps the old counts until a date (plans.free_grace_until); every note that
    # shows such a count ("60 left today", the decks left) says until when and what Free has after, so it never reads as Free's own limit
    from .plans import free_grace_until
    end = free_grace_until(profile) if plan == "free" else None
    grace = {"until": end.isoformat(), "reads_after": PLANS["free"]["ai_reads_per_day"], "decks_after": PLANS["free"]["decks_per_month"]} if end else None
    return ok({"plan": PLANS[plan]["name"], "rows": rows, "refresh_off": word != "admin" and not refreshes_allowed(word, profile), "grace": grace})


_usage_pool = ThreadPoolExecutor(max_workers=8, thread_name_prefix="usage-counts")


def month_usage(uid: str, kinds: tuple[str, ...]) -> dict[str, int]:
    """This month's count of each kind of use, the counts asked for at the same time: every page opens with /me, and
    one database round trip after another made it the slowest call of the first load."""
    since = month_start_iso()
    jobs = {k: _usage_pool.submit(db.count_usage, uid, k, since) for k in kinds}
    return {k: f.result() for k, f in jobs.items()}


def data_note() -> dict | None:
    """While Indian data is offline: whether India is closed today anyway, and when data comes back by itself."""
    if kite.ready():
        return None
    now = datetime.now(IST)
    today = now.date()
    closed = "weekend" if today.weekday() >= 5 else "holiday" if trading_calendar.is_holiday("IN", today) else None
    back = auto_login.next_login(now)
    return {"closed": closed, "back_at": back.isoformat() if back else None}


def next_auto_login() -> str | None:
    """The next automatic data login (India time): today's if it hasn't run yet, else tomorrow's."""
    if not auto_login_configured():
        return None
    now = datetime.now(IST)
    return (auto_login.next_login(now) or auto_login_time(now + timedelta(days=1))).isoformat(timespec="minutes")


PREF_KEYS = ("level", "focus", "space", "mine", "broker", "companies", "market", "pins")
SAVED_ONLY = ("mine", "broker", "companies", "market", "pins")       # in the answer only once one was saved


def prefs_out(prefs: dict) -> dict:
    """The preferences the app reads; My space's layout, the broker picked and the companies choice only once one was saved."""
    return {k: prefs.get(k) for k in PREF_KEYS if k not in SAVED_ONLY or prefs.get(k) or (k == "pins" and prefs.get(k) is not None)}


def prefs_of(uid: str) -> dict:
    try:
        p = json.loads(db.get_setting(daily_report.PREFS + uid) or "{}")
        return p if isinstance(p, dict) else {}
    except Exception:
        return {}


def change_prefs(uid: str, fn) -> dict:
    """prefs:<uid> changed atomically (db.update_setting): fn(current prefs) returns the new ones, None to leave them."""
    def go(raw):
        new = fn(db.json_value(raw, {}))
        return None if new is None else json.dumps(new)
    return db.json_value(db.update_setting(daily_report.PREFS + uid, go), {})


@app.get("/me/export")
def export_my_data(profile=Depends(current_profile)):
    """Your own copy of everything StratLab keeps for you, as one JSON file (no tokens or passwords)."""
    throttle(profile, "export-my-data", 10, 3600, "Too many downloads. Try again in an hour.")
    body = json.dumps(user_data.export(profile), ensure_ascii=False, indent=1, default=str)
    return Response(body, media_type="application/json",
                    headers={"Content-Disposition": 'attachment; filename="stratlab-my-data.json"', "Cache-Control": "no-store"})


@app.post("/me/delete-data")
def delete_my_data(req: DeleteMyDataReq, profile=Depends(current_profile)):
    """Erase your own app data (the same steps as Admin's "Delete this user's data"), once the account's email is typed
    in to confirm. The sign-in account and the plan and payment records stay: closing the sign-in account is done by
    the site owner on request, and payment records are kept as the law asks."""
    email = (profile.get("email") or "").strip().lower()
    if not email or req.confirm.strip().lower() != email:
        err(400, "confirm_mismatch", "Type your account's email exactly to confirm.")
    throttle(profile, "delete-my-data", 5, 3600, "Too many tries. Try again in an hour.")
    out = user_data.erase(profile["id"])
    log.info("user %s erased their own app data: %d areas done, %d failed", profile["id"], len(out["done"]), len(out["failed"]))
    return {"ok": not out["failed"], **out}


@app.post("/me/delete-account")
def delete_my_account(req: DeleteMyDataReq, profile=Depends(current_profile)):
    """Close your own account (RC2B-031): the same erasing as "Delete all my data", then the sign-in account itself, once
    the account's email is typed in to confirm. Invoices and the payment records behind them are kept, as tax law asks. A
    plan that would still be billed is cancelled first, so a closed account is never charged; the owner's account is
    closed from the sign-in service, not here."""
    not_viewing(profile)
    email = (profile.get("email") or "").strip().lower()
    if not email or req.confirm.strip().lower() != email:
        err(400, "confirm_mismatch", "Type your account's email exactly to confirm.")
    if admin.is_admin(profile):
        err(403, "owner_account", "This is the site owner's account, so it can't be closed from here.")
    sub, status = profile.get("razorpay_subscription_id"), profile.get("plan_status")
    if sub and status not in billing.FINAL and not profile.get("cancel_at_period_end"):
        err(409, "cancel_first", "Your plan is still billed. Cancel it first (Account, Your plan, Cancel subscription), "
                                 "then delete your account, so you aren't charged again.")
    throttle(profile, "delete-my-account", 5, 3600, "Too many tries. Try again in an hour.")
    out = user_data.close_account(profile["id"])
    log.info("user %s closed their account: closed=%s, %d areas done, %d failed", profile["id"], out["closed"], len(out["done"]), len(out["failed"]))
    # feat207cal: the page may ask "What stopped you?" once the account is gone; this one-hour ticket lets it send the one answer
    survey = exit_survey.ticket_for(profile["id"]) if out["closed"] and not product_analytics.internal(profile) else None
    return {"ok": out["closed"], **out, "survey": survey}


@app.put("/me/prefs")
def set_prefs(req: PrefsReq, profile=Depends(current_profile)):
    """Experience level, what the user came for (trading, investing, their money or all of it) and the space last picked
    in the menu: they only change defaults (what's expanded, what's suggested first, which menu shows), never what's
    allowed. `mine`: My space's cards in the person's order, kept on the account rather than one browser (DI-006). `companies`:
    which companies the calendars and Invest home open on, every company ("all", the default) or only the person's stocks ("mine"). `market`:
    the market pages with both open on (Release 225). `pins`: the pages pinned to My space's menu; the last one taken off leaves an empty list."""
    given = {k: getattr(req, k) for k in PREF_KEYS}
    if req.mine is not None:
        given["mine"] = req.mine.model_dump(exclude_none=True)
    prefs = change_prefs(profile["id"], lambda cur: {**cur, **{k: v for k, v in given.items() if v or (k == "pins" and v is not None)}})
    return {"prefs": prefs_out(prefs)}


@app.get("/me/plan-interest")
def my_plan_interest(profile=Depends(current_profile)):
    """Whether this person asked to be told when paid plans open."""
    return plan_interest.get(profile["id"])


@app.put("/me/plan-interest")
def ask_plan_interest(req: PlanInterestReq, profile=Depends(current_profile)):
    """"Tell me when plans open": put the person on the list (asking twice changes nothing)."""
    out = plan_interest.add(profile["id"], req.source)
    forget_overview()          # Admin's count of the list is read again, not held for 45 seconds (it showed 0 after someone joined)
    return out


@app.delete("/me/plan-interest")
def drop_plan_interest(profile=Depends(current_profile)):
    out = plan_interest.remove(profile["id"])
    forget_overview()
    return out


def onboarding_of(uid: str) -> dict:
    """Where this account is in the first-run guide, kept on the account (not the browser), so it shows once per person
    rather than once per device: `welcome` when the "What brings you here?" question was answered or closed, `tour`
    "done" or "skipped" once the short tour was finished or closed."""
    o = prefs_of(uid).get("onboarding")
    o = o if isinstance(o, dict) else {}
    return {"welcome": o.get("welcome") if isinstance(o.get("welcome"), str) else None,
            "tour": o.get("tour") if o.get("tour") in ("done", "skipped") else None}


def has_holdings(uid: str) -> bool:
    try:
        return bool(holdings.load(uid)["items"])
    except Exception:
        return False


def established_of(uid: str) -> bool:
    """The account already has holdings, notebooks, a paper session or a watchlist, so the "What brings you here?" question
    is not asked of it. Only looked up while the question is still pending (it costs a few reads); otherwise false."""
    prefs = prefs_of(uid)
    o = prefs.get("onboarding")
    if isinstance(o, dict) and o.get("welcome"):
        return False
    if prefs.get("level") and prefs.get("focus"):
        return False
    return first_steps.has_activity(uid)


@app.put("/me/onboarding")
def set_onboarding(req: OnboardingReq, profile=Depends(current_profile)):
    """Remember that the welcome question or the tour was seen. Only moves forward: a tour that was done stays done."""
    def go(prefs):
        cur = prefs.get("onboarding") if isinstance(prefs.get("onboarding"), dict) else {}
        nxt = dict(cur)
        if req.welcome and not cur.get("welcome"):
            nxt["welcome"] = db.now_iso()
        if req.tour and cur.get("tour") != "done":
            nxt["tour"] = req.tour
        return {**prefs, "onboarding": nxt} if nxt != cur else None
    change_prefs(profile["id"], go)
    return {"onboarding": onboarding_of(profile["id"])}


@app.get("/push/key")
def push_key(profile=Depends(current_profile)):
    return {"enabled": push.enabled(), "key": push.public_key(), "devices": len(push.devices(profile["id"]))}


@app.post("/push/subscribe")
def push_subscribe(req: PushReq, profile=Depends(current_profile)):
    """Remember this device for notifications (trade alerts and the daily report, as the plan allows)."""
    if not push.enabled():
        err(503, "push_off", "Phone notifications aren't set up on the server yet.")
    if not push.valid_endpoint(req.subscription.endpoint):
        err(400, "bad_push_endpoint", "This browser's notification service isn't supported. Try Chrome, Safari, Firefox or Edge.")
    push.add(profile["id"], req.subscription.model_dump())
    return {"devices": len(push.devices(profile["id"]))}


@app.post("/push/test")
def push_test(profile=Depends(current_profile)):
    if not push.enabled():
        err(503, "push_off", "Phone notifications aren't set up on the server yet.")
    throttle(profile, "push_test", 5, 3600, "You've sent 5 test notifications this hour. Try again later.")
    sent = push.send(profile["id"], "StratLab", "Notifications work. Paper-trade alerts and the daily report will arrive like this.", url="/account", tag="test")
    return {"sent": sent}


@app.post("/push/unsubscribe")
def push_unsubscribe(req: PushReq, profile=Depends(current_profile)):
    push.remove(profile["id"], req.subscription.endpoint)
    return {"devices": len(push.devices(profile["id"]))}


@app.put("/me/alerts")
def set_alerts(req: AlertsReq, profile=Depends(current_profile)):
    # turning things off or clearing a field works on any plan; each field is empty or the one already saved
    same = lambda new, old: not new or (new or "").strip().lower() == (old or "").strip().lower()
    off_only = (not req.alerts_enabled and not req.daily_report and not req.alert_emails
                and same(req.telegram_chat_id, profile.get("telegram_chat_id")) and same(req.alert_email, profile.get("alert_email")))
    if not off_only:
        need(profile, "daily_report", "Alerts and the daily report")
    if req.alerts_enabled:
        need(profile, "alerts", "Trade alerts")
    new_chat = (req.telegram_chat_id or "").strip()
    old_chat = (profile.get("telegram_chat_id") or "").strip().lower()
    chat_changed = bool(new_chat) and new_chat.lower() != old_chat
    if chat_changed and alerts.telegram_ready():
        throttle(profile, "telegram_code", 5, 3600, "You've asked for 5 Telegram codes this hour. Try again later.")
    db.update_profile(profile["id"], alerts_enabled=req.alerts_enabled,
                      telegram_chat_id=(req.telegram_chat_id or None), alert_email=(req.alert_email or None))
    code_sent = None
    # a new chat, or the saved chat cleared: the save above clears it for "" and for null (the form sends null for an
    # emptied field) alike, so the verification goes with it
    if chat_changed or (not new_chat and old_chat):
        alerts.reset_telegram(profile["id"])       # a new chat starts unverified; nothing is sent there until its code is entered
    if chat_changed and alerts.telegram_ready():
        try:
            alerts.send_telegram_code(profile["id"], new_chat)
            code_sent = True
        except Exception as e:
            print("telegram code send failed:", str(e)[:200])
            code_sent = False
    new_addr = (req.alert_email or "").strip().lower()
    # a new address, or the "turn them back on" button, turns alert emails back on after an unsubscribe; saving the
    # same address with another setting doesn't
    if (req.alert_emails or (new_addr and new_addr != (profile.get("alert_email") or "").strip().lower())) and not alerts.alert_emails_on(profile["id"]):
        alerts.set_alert_emails(profile["id"], True)
    if req.daily_report is not None:
        change_prefs(profile["id"], lambda cur: {**cur, "daily_report": req.daily_report})
    return {"saved": True, "telegram_code_sent": code_sent}


@app.post("/me/alerts/telegram/code")
def telegram_code(profile=Depends(current_profile)):
    """Send a new code to the saved Telegram chat (5 an hour)."""
    need(profile, "daily_report", "Alerts and the daily report")
    chat = profile.get("telegram_chat_id")
    if not chat:
        err(400, "no_chat", "Save a Telegram chat ID first.")
    if not alerts.telegram_ready():
        err(503, "telegram_off", "Telegram isn't set up on the server yet.")
    throttle(profile, "telegram_code", 5, 3600, "You've asked for 5 Telegram codes this hour. Try again later.")
    try:
        alerts.send_telegram_code(profile["id"], chat)
    except Exception as e:
        print("telegram code send failed:", str(e)[:200])
        err(502, "code_failed", "The code couldn't be sent to that chat.")
    return {"sent": True}


@app.post("/me/alerts/telegram/verify")
def telegram_verify(req: TelegramCodeReq, profile=Depends(current_profile)):
    """Turn on Telegram alerts for the saved chat with the code sent to it (5 wrong tries void the code)."""
    got = alerts.confirm_telegram(profile, req.code)
    if got == "wrong":
        err(400, "wrong_code", "That code is wrong.")
    if got == "locked":
        err(400, "code_void", "Too many wrong tries. Send a new code.")
    if got == "expired":
        err(400, "code_expired", "There's no valid code for this chat (they last 15 minutes). Send a new code.")
    return {"verified": True}


@app.post("/me/alerts/test")
def test_alert(profile=Depends(current_profile)):
    need(profile, "daily_report", "Alerts and the daily report")
    throttle(profile, "alert_test", 5, 3600, "You've sent 5 test alerts this hour. Try again later.")
    sent, failed = alerts.test(profile, admin.is_admin(profile))
    if not sent and not failed:
        if profile.get("telegram_chat_id") and alerts.telegram_ready() and not alerts.telegram_verified(profile):
            err(400, "no_channels", "Your Telegram chat isn't confirmed yet: enter the code sent to it on this page, "
                "or send a new code. Test alerts go only to a confirmed chat.")
        err(400, "no_channels", "Turn on phone notifications on this device, or add a Telegram chat ID"
            + (" or an email" if alerts.email_ready() else "") + ", first.")
    if not sent:
        err(502, "alert_failed", "The test couldn't be sent: " + "; ".join(f"{k}: {v}" for k, v in failed.items()))
    return {"sent": sent, "failed": failed}


# ---------- newsletter email: confirming the address, unsubscribing from a link ----------
def mail_page(title: str, text: str, status: int = 200) -> HTMLResponse:
    """A small page for links opened from an email, in the site's look (R7M-004)."""
    return HTMLResponse(status_code=status, content=mail_pages.notice(title, text))


def _unsubscribe(t: str, act: bool = True) -> str | None:
    """The newsletter a link names (turned off when `act`); None for a bad link."""
    got = mail_tokens.read(t, "unsubscribe")
    if got and got[1] == tax_remind.UNSUB and got[0].startswith("v:"):         # remind145: a visitor's advance tax reminders
        if act:
            tax_remind.off(got[0])
        return tax_remind.NAME
    if got and (named := follow_mail.link_name(got[1])):          # follow211: one followed company, or all of them
        if act:
            follow_mail.unsubscribe(got[0], got[1])
        return named
    if not got or got[1] not in alerts.NEWSLETTER_NAMES:
        return None
    uid, what = got
    if act and what == "all":
        follow_mail.unsubscribe(uid, follow_mail.CATEGORY)
    if act and what in ("tips", "all"):
        lifecycle.set_tips(uid, False)
    if act and what in engine_mail.NAMES:                  # mail188: one of the engine's emails, the rest stay
        engine_mail.unsubscribe(uid, what)
    if act and what in ("screens", "all"):
        screens.mute(uid)
    if act and what in ("advance_tax", "all"):
        money_advance_tax.set_remind(uid, False)
    if act and what == alerts.ALERT_EMAILS:
        alerts.set_alert_emails(uid, False)
    if act and what == "daily_report":
        change_prefs(uid, lambda cur: {**cur, "daily_report": False})
    if act and what not in ("tips", "screens", "advance_tax", alerts.ALERT_EMAILS, "daily_report", *engine_mail.NAMES):
        newsletter_prefs.set(uid, {k: "off" for k in newsletter_prefs.KEYS} if what == "all" else {what: "off"})
    return alerts.NEWSLETTER_NAMES[what]


WHERE_EMAILS = "in Settings → Notifications"       # where a reader changes their emails (the real path, R7M-004)


@app.get("/unsubscribe", response_class=HTMLResponse)
def unsubscribe_page(t: str = ""):
    """Asks before unsubscribing: mail scanners open every link in an email, and shouldn't unsubscribe anyone."""
    if t == email_kit.PREVIEW_TOKEN:          # the link in Admin → Emails and posts: what it does for a reader, nothing changed
        return mail_page("Unsubscribe (preview)", "In a real email this link opens a page with one Unsubscribe button: no "
                         "sign-in, and that one email type is turned off. This is a preview, so nothing was changed.")
    name = _unsubscribe(t, act=False)
    if not name:
        return mail_page("This link doesn't work", f"It may be incomplete. You can turn emails off any time {WHERE_EMAILS}.", 400)
    return HTMLResponse(content=mail_pages.ask(f"Unsubscribe from {name}?", f"/unsubscribe?t={t}&page=1", "Unsubscribe"))


@app.post("/unsubscribe")
def unsubscribe_one_click(t: str = "", page: int = 0):
    """Mail apps' own unsubscribe button (RFC 8058 one-click), and the button on the page above."""
    name = _unsubscribe(t)
    if page:
        return (mail_page("Unsubscribed", f"You're unsubscribed from {name}. Change this any time {WHERE_EMAILS}.") if name
                else mail_page("This link doesn't work", f"It may be incomplete. You can turn emails off any time {WHERE_EMAILS}.", 400))
    if not name:
        return Response("This unsubscribe link isn't valid.", status_code=400, media_type="text/plain")
    return Response("Unsubscribed.", media_type="text/plain")


# ---------- remind145: advance tax reminders for a visitor (tax_remind) ----------
class TaxRemindReq(BaseModel):
    email: str = Field("", max_length=254)
    consent: bool = False


@app.post("/public/tax-reminder")
def tax_reminder_ask(req: TaxRemindReq, request: Request):
    """The advance tax page's "email me before each due date": a confirmation email first (tax_remind), nothing else until it is pressed."""
    if not alerts.email_ready():
        err(503, "email_off", "Email reminders aren't available right now. Sign in free to see the due dates in the app.")
    try:
        return ok(tax_remind.ask(req.email, req.consent, caller_address(request.scope),
                                 lambda to, subject, text, html, headers: alerts.send_email(to, subject, text, html=html, headers=headers)))
    except tax_remind.Refused as e:
        err(e.status, e.code, e.message)
    except Exception as e:
        print("tax reminder confirmation failed:", type(e).__name__, str(e)[:120])
        err(502, "email_failed", "The confirmation email couldn't be sent. Try again in a few minutes.")


@app.get("/reminders/tax/confirm", response_class=HTMLResponse)
def tax_reminder_confirm_page(t: str = ""):
    """Asks before starting the reminders: mail scanners open every link, and shouldn't sign anyone up."""
    to = tax_remind.address_of(t)
    if not to:
        return mail_page("This link doesn't work", "It may be incomplete or more than 7 days old. Ask again on stratlab.studio/tax/advance-tax.", 400)
    return HTMLResponse(content=mail_pages.ask(f"Email advance tax reminders to {to}?", f"/reminders/tax/confirm?t={t}", "Start my reminders",
                                               "A week before and the day before each due date. Every email has a one-click unsubscribe. "
                                               "If you didn't ask for this, close this page.", manage=False))


@app.post("/reminders/tax/confirm", response_class=HTMLResponse)
def tax_reminder_confirm(t: str = ""):
    to = tax_remind.confirm(t)
    if not to:
        return mail_page("This link doesn't work", "It may be incomplete or more than 7 days old. Ask again on stratlab.studio/tax/advance-tax.", 400)
    return mail_page("Reminders on", f"Advance tax reminders will go to {to} a week before and the day before each due date. "
                     "Every email has a one-click unsubscribe.")


@app.post("/me/email/confirm")
def send_email_confirmation(profile=Depends(current_profile)):
    """Email a link that confirms the address newsletters would go to."""
    to = alerts.newsletter_email(profile)
    if not to:
        err(400, "no_email", "Add an email address in Settings, under Notifications, first.")
    if alerts.email_confirmed(profile):
        return {"confirmed": True, "sent_to": None}
    if not alerts.email_ready():
        err(503, "email_off", "Email isn't set up on the server yet.")
    throttle(profile, "email_confirm", 5, 3600, "You've asked for 5 confirmation emails this hour. Try again later.")
    # the address can be anyone's (alert_email is typed in): each gets a few of these a day, whoever asks
    throttle({"id": "to:" + to.strip().lower()}, "email_confirm_to", 3, 86400,
             "That address has already been sent several confirmation emails today. Try again tomorrow.")
    link = alerts.confirm_url(profile["id"], to)
    from . import email_previews as previews
    try:
        _, html, text = previews.confirm_email(to, link)
        alerts.send_email(to, "Confirm your StratLab email", text, html=html)
    except Exception as e:
        err(502, "email_failed", "The email couldn't be sent right now." if not admin.is_admin(profile) else f"The email couldn't be sent: {str(e)[:200]}")
    return {"confirmed": False, "sent_to": to}


def _confirm_link_bad() -> HTMLResponse:
    return mail_page("This link doesn't work", f"It may have expired (links work for 3 days). Ask for a new one {WHERE_EMAILS}.", 400)


def _confirm_token(t: str):
    """(uid, address) of a confirmation link that is still for the reader's current newsletter address, else None: a link
    sent to an address they have since changed confirms nothing."""
    got = mail_tokens.read(t, "confirm")
    if not got or not got[1]:
        return None
    prof = db.find_profile(got[0])            # a link for a deleted account confirms nothing and makes no new profile
    current = alerts.newsletter_email(prof) if prof else None
    return got if current and current.strip().lower() == got[1].strip().lower() else None


@app.get("/email/confirm", response_class=HTMLResponse)
def confirm_email_page(t: str = ""):
    """Asks before confirming: mail scanners open every link, and shouldn't sign anyone up for newsletters."""
    got = _confirm_token(t)
    if not got:
        return _confirm_link_bad()
    return HTMLResponse(content=mail_pages.ask(f"Send StratLab emails to {got[1]}?", f"/email/confirm?t={t}", "Confirm my email",
                                               "Confirming also lets StratLab send the alert emails you turned on, not only newsletters. If you didn't ask for this, close this page.", manage=False))


@app.post("/email/confirm", response_class=HTMLResponse)
def confirm_email(t: str = ""):
    got = _confirm_token(t)
    if not got:
        return _confirm_link_bad()
    uid, address = got
    db.set_setting(alerts.CONFIRMED + uid, address.strip().lower())
    return mail_page("Email confirmed", f"The newsletters and alert emails you choose {WHERE_EMAILS} will go to {address}.")


# ---------- markets and instruments ----------
@app.get("/markets")
def list_markets():
    return markets.markets()


@app.get("/instruments/defaults")
def instrument_defaults(profile=Depends(current_profile)):
    return markets.defaults()


@app.get("/instruments/search")
def instrument_search(q: str = Query(..., min_length=2, max_length=40), market: str | None = Query(None, max_length=10),
                      profile=Depends(current_profile)):
    m = market.upper() if market else None
    rows = markets.search(q, m, allow_fno=fno(profile))
    if m in (None, "IN") and not kite.ready():
        rows = _offline_india(q) + rows
    # DG-003: an ETF the broker lists as "EQ" is named an ETF in the suggestions, not a stock
    return [{**r, "etf": True} if r.get("market") == "IN" and r.get("type") == "EQ" and instrument_kinds.base(
        instrument_kinds.classify(r.get("symbol"), None, r.get("name"))) == "etf" else r for r in rows]


def _offline_india(q: str) -> list[dict]:
    """Indian stocks and ETFs for a search while the broker's session is off, from the stored company list, by symbol
    (DP2-002: the SIP test's search answered nothing for every query on a Saturday, its own placeholder included). Only a
    tool that works from stored history (the SIP test) can run them then."""
    out = []
    for r in _quiet(suggester.search, q, "IN", 12) or []:
        sym = str(r.get("symbol") or "").upper()
        if not sym or sym.isdigit():
            continue                      # a BSE code alone reads as a broker token
        kind = instrument_kinds.base(instrument_kinds.classify(sym, None, r.get("name")))
        out.append({"id": f"IN:{sym}", "token": None, "symbol": sym, "name": r.get("name") or sym, "exchange": "NSE",
                    "type": "ETF" if kind == "etf" else "EQ", "lot": 1, "step": 1, "expiry": None, "strike": None, "fno": False,
                    "market": "IN", "currency": "INR", "tz": "Asia/Kolkata", "stored": True})
    return out


@app.get("/instruments/{inst_id}")
def instrument_info(inst_id: str, profile=Depends(current_profile)):
    return get_instrument(inst_id)[1]


@app.post("/export/strategy")
def export_strategy(req: SaveStrategyReq, profile=Depends(current_profile)):
    need(profile, "export", "Strategy export")
    iid = req.instrument or (f"IN:{req.instrument_token}" if req.instrument_token else None)
    inst = markets.resolve(iid)[1] if iid else None
    payload = {"format": "stratlab-strategy-v1", "exported_at": datetime.now(IST).isoformat(),
               "instrument": None if req.group else inst, "summary": describe(req.strategy), "strategy": req.strategy.model_dump()}
    if req.group:
        payload["group"] = group_body(req.group)      # the group the notebook tests on, so an import sets it up again (R11C-013)
    name = "".join(ch if ch.isalnum() else "-" for ch in req.strategy.name).strip("-") or "strategy"
    return Response(json.dumps(payload, separators=(",", ":")), media_type="application/json",
                    headers={"Content-Disposition": f'attachment; filename="{name}.json"'})


TRADE_COLUMNS = ("symbol", "side", "opened", "closed", "qty", "entry_price", "exit_price", "pnl_after_costs", "return_pct", "why_closed")


def _px(v):
    """A price as a file holds it: a ten-thousandth is the smallest step any market here quotes in, bar coins worth less than one."""
    return round(v, 4) if isinstance(v, float) and abs(v) >= 1 else v


def trades_csv(exp: dict) -> str:
    """One experiment's trades as CSV, oldest first: the rows its verdict page lists (a still-open one valued at the last
    close, with no close time), in the instrument's own currency. Plain values, no formulas: a cell starting with = + - @
    is quoted with a ' in front so a spreadsheet never runs it."""
    import csv
    import io
    inst = exp.get("instrument") or {}
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(TRADE_COLUMNS)
    safe = (lambda v: f"'{v}" if isinstance(v, str) and v[:1] in ("=", "+", "-", "@") else v)
    for t in exp.get("trades") or []:
        qty, entry, pnl = t.get("qty") or 0, t.get("entry") or 0, t.get("pnl") or 0
        ret = round(pnl / (qty * entry) * 100, 4) if qty and entry else t.get("ret")
        w.writerow([safe(x) for x in (t.get("symbol") or inst.get("symbol") or "", t.get("side") or "long", t.get("entry_t") or "",
                                      t.get("exit_t") or "", qty, _px(entry), _px(t.get("exit")), round(pnl, 2), ret,
                                      t.get("why") if t.get("exit_t") else "Still open: valued at the last close")])
    return buf.getvalue()


@app.get("/notebooks/{nid}/experiments/{version}/trades.csv")
def export_trades(nid: str, version: int, profile=Depends(current_profile)):
    """A run's trades as a CSV file (Pro, with the rules' export): what Plans promises as "rules and trades" (DA-041)."""
    need(profile, "export", "Trade export")
    nb = get_notebook(profile, nid)
    exp = next((e for e in nb.get("experiments") or [] if e["v"] == version), None)
    if exp is None:
        err(404, "not_found", "Test not found.")
    name = "".join(ch if ch.isalnum() else "-" for ch in (nb.get("name") or "trades")).strip("-") or "trades"
    return Response(trades_csv(exp), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{name}-v{version}-trades.csv"'})


def ai_allowance(profile, held: int = 0) -> tuple[int, int | None]:
    """AI builds used this month and the plan's limit; errors out when either cap is reached. `held`: builds running
    right now that will be counted when they finish."""
    limit = limit_of(profile, "ai_builds_per_month")
    used = db.count_usage(profile["id"], "ai", month_start_iso())
    if limit is not None and used + held >= limit:
        # the one lock wording, with when the count starts again (DP2-022, DP1-018)
        err(429, "ai_limit", plan_limit_message(profile["_plan"], "ai_builds_per_month", f"You've used all {limit} AI builds this month", "AI builds", monthly=True))
    since = research_routes.ai_day_start()         # India's day, like the research cap
    # a safety cap on Pro's unlimited builds, said on Plans; the site's admins have none (R8O-002)
    if not admin.is_admin(profile) and db.count_usage(profile["id"], "ai", since) + held >= AI_BUILDS_PER_DAY:
        err(429, "ai_daily_limit", f"You've used the AI builder {AI_BUILDS_PER_DAY} times today. The count starts again at midnight India time.")
    return used, limit


@contextmanager
def ai_slot(profile):
    """Holds one AI build for the length of the call (checked against the caps with the builds already running), so
    parallel requests can't all pass the check before any is counted. Yields (used, limit); record the usage inside the
    block. A call that fails leaves the allowance untouched."""
    box = {}
    def check(held):
        box["used"], box["limit"] = ai_allowance(profile, held)
    with usage_slots.hold(profile["id"], "ai", check):
        yield box["used"], box["limit"]


AI_BUILDS_PER_DAY = 200


def limit_notice(e: HTTPException) -> dict:
    """At the search box's daily limit the reader is told so ("You've used today's 40 AI answers…"), not given a bare fallback."""
    d = e.detail if isinstance(e.detail, dict) else {}
    return {"limit": True, "message": d.get("message") or ""} if d.get("code") == "search_ai_limit" else {}


@app.post("/search/ideas")
def search_ideas(req: IdeasReq, profile=Depends(current_profile)):
    """Testable strategy ideas for anything typed into search. Shared cache; built-in ideas if the AI is down."""
    q = req.q.strip()
    try:
        out = research_routes.ai_call(profile, "ideas", ideas.key(q), 7 * 86400, False, lambda: ideas.build(ask_json, q),
                                      kind_used=research_routes.SEARCH_KIND, cap=research_routes.search_cap(profile))
        return {"ideas": out["ideas"], "fallback": False}
    except HTTPException as e:
        if e.status_code in (422, 429, 503):
            return {"ideas": ideas.fallback(q), "fallback": True, **limit_notice(e)}
        raise


@app.post("/ask")
def ask_route(req: IdeasReq, profile=Depends(current_profile)):
    """One line from the search box, turned into one action the app then carries out."""
    q = req.q.strip()
    if ask.looks_like_code(q):
        return {"action": "import", "text": q, "title": "Import this strategy", "fallback": False}
    try:
        out = research_routes.ai_call(profile, "ask", ask.key(q), 7 * 86400, False, lambda: ask.build(ask_json, q),
                                      kind_used=research_routes.SEARCH_KIND, cap=research_routes.search_cap(profile))
        return {**out, "fallback": False}
    except HTTPException as e:
        if e.status_code in (422, 429, 503):
            return {**ask.guess(q), "fallback": True, **limit_notice(e)}
        raise


@app.post("/import/strategy")
def import_strategy(req: ImportReq, profile=Depends(current_profile)):
    """Turn an existing strategy (StratLab export, Pine Script, Python, MQL, AFL or plain words) into rules."""
    fmt = importer.detect(req.text, req.filename)
    base = {"source": fmt, "source_name": importer.FORMATS[fmt]}
    if opt_importer.from_export(req.text) or opt_importer.is_options(req.text, fmt):
        return {**base, **import_options(req.text, profile)}
    if fmt in ("stratlab", "json"):
        try:
            return {**base, **importer.from_json(req.text), "used_ai": False}
        except ValueError as e:
            if fmt == "stratlab":
                err(400, "bad_import", str(e))
            # a config from another system: the AI reads it as a strategy spec
    try:
        with ai_slot(profile) as (used, limit):
            out = write_strategy(importer.ai_prompt(fmt, req.text), pro=all_indicators(profile))
            out.pop("locked", None)             # an import keeps what it can read and says what it left out in the notes
            cached = last_from_cache()          # an answer served from the cache costs nothing
            # an import that finds no entry rule makes no notebook, so it costs no build (DP1-001)
            charged = not cached and bool(out["entry"] or out.get("shortEntry"))
            if charged:
                db.add_usage(profile["id"], "ai")
        used_ai, usage = True, {"ai_used": used + charged, "ai_limit": limit}
        if not out["entry"] and fmt == "pine":
            out, used_ai = importer.pine(req.text), False
    except AIError as e:
        if fmt != "pine":
            err(503 if isinstance(e, AIBusy) else 422, "ai_busy" if isinstance(e, AIBusy) else "ai_failed",
                "The AI translator couldn't run just now, so this couldn't be imported. Try again in a minute. "
                "(TradingView Pine Script can be read without the AI.)")
        out, used_ai, usage = importer.pine(req.text), False, None
    except HTTPException as e:
        if fmt != "pine" or e.status_code != 429:       # at the AI-build limit Pine Script is still read, without the AI
            raise
        out, used_ai, usage = importer.pine(req.text), False, None
    if not out["entry"]:
        err(422, "nothing_imported", "No entry rules could be found in that. "
            "Check it's a strategy (with buy or short conditions), or describe the idea in words instead.")
    return {**base, **out, "used_ai": used_ai, "usage": usage}


@app.post("/ai/strategy")
def ai_strategy(req: AIReq, profile=Depends(current_profile)):
    if ai_writer.options_idea(req.text):
        # a single option, a straddle or any multi-leg idea can't be tested as rules on a price series: said before any AI
        # build is used, and the same whether or not the month's builds are left (DA-001, DA-009)
        err(422, "options_idea", ai_writer.OPTIONS_IDEA_MESSAGE)
    pro = all_indicators(profile)
    if not pro and (named := ai_writer.locked_named(req.text)):
        # an idea built on Basic's indicators is said to be so, by name, before any build is used (DP1-002, DP1-003)
        upgrade(ai_writer.locked_message(named), "indicator_plan")
    with ai_slot(profile) as (used, limit):
        try:
            out = write_strategy(req.text, pro=pro)
        except AIBusy as e:
            err(503, "ai_busy", str(e))
        except AIError as e:
            err(422, "ai_failed", str(e))
        if locked := out.pop("locked", []):
            upgrade(ai_writer.locked_message(locked), "indicator_plan")     # the rules came back with them: refused, not charged
        out = ai_writer.check_against_text(out, req.text)     # the rules checked against the words they came from (R11C-004)
        cached = last_from_cache()              # an answer served from the cache costs nothing
        # only a build that makes rules is counted: a sentence that isn't a strategy ("the weather in Paris") or one the AI
        # gave back nothing for makes no notebook, so it costs nothing (DP1-001)
        charged = not cached and bool(out.get("entry") or out.get("shortEntry"))
        if charged:
            db.add_usage(profile["id"], "ai")
    out["usage"] = {"ai_used": used + charged, "ai_limit": limit}
    return out


_recent: dict[tuple[str, str], list[float]] = {}
_recent_lock = threading.Lock()


def throttle(profile, what: str, times: int, per_seconds: float, message: str):
    """Allow an action a few times per window per user: test sends and other things that reach outside services."""
    now = datetime.now().timestamp()
    key = (profile["id"], what)
    with _recent_lock:
        hits = [t for t in _recent.get(key, []) if now - t < per_seconds]
        if len(hits) >= times:
            err(429, "slow_down", message)
        _recent[key] = hits + [now]
        if len(_recent) > 20000:
            _recent.clear()


money_mf.setup(throttle)


def heavy_read_throttle(profile):
    """One account's scans, sector charts and watchlist pages share one allowance, so it can't keep the few heavy slots busy."""
    throttle(profile, "heavy_read", 20, 60, "You're running scans and research pages very quickly. Wait a minute, then try again.")


# ---------- backtests and notebooks ----------
def use_backtest(profile, held: int = 0) -> int | None:
    """Check the monthly backtest limit before running one (`held`: runs of theirs already going); returns the limit."""
    limit = limit_of(profile, "backtests_per_month")
    if limit is not None and backtests_used(profile) + held >= limit:
        upgrade(plan_limit_message(profile["_plan"], "backtests_per_month", f"You've used all {limit} backtests this month", "backtests", monthly=True),
                "backtest_limit")
    return limit


@contextmanager
def backtest_slot(profile):
    """Holds one backtest for the length of the run, like ai_slot, so parallel runs can't all pass the monthly check
    before any is counted. Yields the limit; record the usage inside the block."""
    box = {}
    def check(held):
        box["limit"] = use_backtest(profile, held)
    with usage_slots.hold(profile["id"], "backtest", check):
        yield box["limit"]


def run_test(profile, strategy: Strategy, req, hint: dict | None = None) -> dict:
    if not strategy.entry:
        err(400, "no_entry_rules", "Add at least one buy rule first.")
    with backtest_slot(profile) as limit:
        data = research.load(markets, strategy, req, **({"hint": hint} if hint else {}))
        check_features(profile, strategy, data["inst"])
        out = compute.run(strategy, data)                   # in a worker process: other pages stay quick meanwhile
        db.add_usage(profile["id"], "backtest")
    if data.get("stored_through"):
        out["stored_through"] = data["stored_through"]      # run on the stored daily closes while the live data was offline
    invite_rewards.safe_touch(profile, "backtest")
    growth.safe_on_backtest(profile)                       # auto105: the invite bonus on an invited friend's first backtest
    used = backtests_used(profile)
    out["usage"] = {"backtests_used": used, "backtests_limit": limit}
    return out


def run_group_test(profile, strategy: Strategy, group: dict, req, version: int) -> tuple[dict, dict]:
    """A portfolio experiment over the notebook's group of instruments."""
    if not strategy.entry and not strategy.shortEntry:
        err(400, "no_entry_rules", "Add at least one entry rule first.")
    market = group.get("market") or "IN"
    prov = markets.provider(market)
    if prov is None or not prov.ready():
        err(503, "data_offline", "Market data for this market is offline right now. Try again soon.")
    # a ready-made group is run on the index's members today, not the copy saved when it was picked (R52-001: a NIFTY
    # 50 run on 16 Oct still had WIPRO, out of the index since 30 Sep, and no BSE)
    preset = next((p for p in universes.presets(market) if p["id"] == group.get("id")), None)
    if preset:
        group = {**group, "members": [{"symbol": x} for x in preset["symbols"]]}
    check_group_size(profile, len(group.get("members") or []))
    with backtest_slot(profile) as limit:
        ids, missing = universes.resolve(markets, market, group.get("members") or [])
        dates = research.range_dates({"req_range": research.asked_range(req)})
        if dates:
            research.between(req, prov.max_days[strategy.tf])       # dates in the wrong order or too early are said once, not for each stock
        datasets, problems = universes.load_all(markets, strategy, ids, req.days, dates)
        problems = [f"{m}: not listed any more" for m in missing] + problems
        if len(datasets) < 2:
            err(400, "group_empty", "Fewer than two of this group's instruments had data for this period. "
                + (" ".join(problems[:3]) if problems else ""))
        for d in datasets:
            check_features(profile, strategy, d["inst"])
        max_days = min(d["max_days"] for d in datasets)
        result = research.run_group(datasets, strategy, group, datasets[0]["days"] if dates else min(req.days, max_days), max_days)
        db.add_usage(profile["id"], "backtest")
    invite_rewards.safe_touch(profile, "backtest")
    growth.safe_on_backtest(profile)                       # auto105: the invite bonus on an invited friend's first backtest
    rec = research.record_group(result, strategy, req.label, version, db.now_iso(), group, datasets, problems)
    return rec, {"backtests_used": backtests_used(profile), "backtests_limit": limit}


def notebook_from_row(row: dict) -> dict:
    """Notebooks live in the strategies table. Rows saved before notebooks existed hold a bare strategy."""
    body = row.get("body") or {}
    if body.get("kind") != "notebook":
        token = row.get("instrument_token")
        body = {"kind": "notebook", "question": row.get("name") or "", "notes": "", "strategy": body,
                "instrument": {"id": f"IN:{token}"} if token else None, "experiments": [],
                "summary": research.summary([])}
    return {"id": row["id"], "name": row.get("name"), "updated_at": row.get("updated_at"), **body}


def get_notebook(profile, nid: str) -> dict:
    row = db.get_strategy(profile["id"], check_id(nid))
    if not row:
        err(404, "not_found", "Notebook not found.")
    return notebook_from_row(row)


def save_notebook(profile, nb: dict) -> dict:
    body = {k: nb.get(k) for k in ("kind", "question", "notes", "strategy", "instrument", "experiments", "summary", "pinned", "group", "gaps", "next_v", "folder")}
    body["kind"] = "notebook"
    body["tf"] = (nb.get("strategy") or {}).get("tf")
    inst = nb.get("instrument") or {}
    token = inst.get("token") if inst.get("market") == "IN" else None
    row = db.save_strategy(profile["id"], nb.get("name") or "Untitled notebook", body, token, nb.get("id"))
    if not row:
        err(404, "not_found", "Notebook not found.")
    return notebook_from_row(row)


def instrument_summary(inst_id: str | None, currency: str | None = None) -> dict | None:
    """What a notebook keeps of the instrument it tests on. An uploaded CSV keeps the currency picked for the upload
    (the file can't say), so its money reads in that currency (R5B: it was stored as "")."""
    if not inst_id:
        return None
    if inst_id.startswith("CSV:"):
        name = inst_id[4:].strip()[:60] or "Uploaded data"
        return {"id": "CSV:upload", "symbol": name, "name": name, "market": "CSV", "currency": (currency or "").upper()[:8], "tz": "UTC"}
    try:
        return get_instrument(inst_id)[1]
    except (HTTPException, KiteNotReady, DataError):
        # market data is briefly offline: the stored record of a stock, an ETF or an index when there is one (LIVE11B-013), else keep the
        # id, details fill in on the next save
        prov = markets.provider(split_id(inst_id)[0])
        got = _quiet(getattr(prov, "stored", None).resolve, split_id(inst_id)[1]) if getattr(prov, "stored", None) else None
        return got or {"id": inst_id}


@app.get("/notebooks")
def list_notebooks(profile=Depends(current_profile)):
    out = []
    for r in db.list_notebook_rows(profile["id"]):
        if r.get("kind") != "notebook":  # an older saved strategy
            r.update({"question": r.get("name"), "summary": research.summary([]),
                      "instrument": {"id": f"IN:{r['instrument_token']}"} if r.get("instrument_token") else None})
        row = {**{k: r.get(k) for k in ("id", "name", "question", "instrument", "summary", "updated_at", "tf")},
               "pinned": r.get("pinned") in (True, "true"), "folder": r.get("folder") or None}
        g = r.get("group")
        if isinstance(g, dict) and g.get("members"):
            row["instrument"] = {"id": f"GROUP:{g.get('id')}", "symbol": f"{g.get('name')} ({len(g['members'])})", "market": g.get("market"), "type": "GROUP"}
        out.append(row)
    out.sort(key=lambda n: not n["pinned"])      # pinned first, most recent first within each group
    return out


@app.get("/notebooks/lines")
def notebook_lines(profile=Depends(current_profile)):
    """Each notebook's last run drawn small: its line and buying and holding's in percent, its figures and its four checks (GET /notebooks has the rest)."""
    return {"runs": {r["id"]: x for r in db.list_notebook_runs(profile["id"]) if (x := research.small_run(r))}}


def unique_name(profile, name: str) -> str:
    """A new notebook's name, numbered when another notebook already has it ("Ride the trend 2"), so two notebooks
    from the same template can be told apart in the sidebar."""
    name = (name or "Untitled notebook").strip()[:80]
    try:
        taken = {str(r.get("name") or "").strip().lower() for r in db.list_notebook_rows(profile["id"])}
    except Exception:
        return name
    if name.lower() not in taken:
        return name
    n = 2
    while f"{name} {n}".lower() in taken:
        n += 1
    return f"{name[:76]} {n}"


def with_rule_problems(nb: dict) -> dict:
    """The notebook, plus `rule_problems` when its rules include one that can never be true (it can't be run) or is true on
    every candle: saved as written, said with the notebook, never silently run (R18-002)."""
    try:
        found = {k: v for k, v in rule_check.problems(Strategy(**(nb.get("strategy") or {}))).items() if v}
    except (ValidationError, TypeError):
        return nb
    return {**nb, "rule_problems": found} if found else nb


DEFAULT_RISK_IN = (500000.0, 20.0)       # the rules' starting capital and brokerage, both in rupees


def risk_in_currency(nb: dict) -> dict:
    """A notebook on a market that isn't priced in rupees with the rupee starting figures untouched (₹5,00,000 and ₹20 an
    order read as $500,000 and $20 an order) gets the ones the page gives such a market: 10,000 and no brokerage, as
    the app's own riskForCurrency does when an instrument is picked (R62-004: a US notebook paid $20 an order)."""
    cur = ((nb.get("instrument") or {}).get("currency") or "").upper()
    risk = (nb.get("strategy") or {}).get("risk") or {}
    if cur and cur != "INR" and (float(risk.get("capital") or 0), float(risk.get("brokerage") or 0)) == DEFAULT_RISK_IN:
        nb["strategy"] = {**nb["strategy"], "risk": {**risk, "capital": 10000.0, "brokerage": 0.0}}
    return nb


@app.post("/notebooks")
def create_notebook(req: NotebookReq, profile=Depends(current_profile)):
    # a new notebook has no stop loss until its person picks one (owner, 26 Dec 2026); models.Risk keeps its 2 for rows saved without the field
    strategy = req.strategy or Strategy(name=req.name or "Untitled notebook", risk={"sl": 0})
    nb = {"name": unique_name(profile, req.name or strategy.name), "question": req.question or "", "notes": req.notes or "",
          "strategy": strategy.model_dump(), "instrument": instrument_summary(req.instrument, req.currency),
          "experiments": [], "summary": research.summary([])}
    if req.group is not None and not req.instrument:
        nb["group"] = group_body(req.group)     # e.g. "Backtest ST S2 on this group" from a scan
    if req.gaps is not None:
        nb["gaps"] = req.gaps.model_dump()      # the questions still open, there when the person comes back
    return with_rule_problems(save_notebook(profile, risk_in_currency(nb)))


@app.get("/notebooks/{nid}")
def read_notebook(nid: str, profile=Depends(current_profile)):
    nb = get_notebook(profile, nid)
    # an experiment stored with a claim for a headline ("Likely a real edge.") shows its facts instead (R11C-009)
    # ...and one saved before an account stopped at zero shows its account held to what it had (R18-008: -352.6%)
    # ...and one saved before the yearly rates were said gets its "A year at a time" line (LIVE10B-031)
    nb["experiments"] = [{**e, "verdict": with_yearly(verdict_restated(e.get("verdict"), e.get("stats")), e.get("stats"),
                                                    [(e.get("range") or {}).get("from"), (e.get("range") or {}).get("to")])}
                         for e in map(demergers.with_note, map(restate_empty, nb.get("experiments") or []))]
    nb["summary"] = research.summary(nb["experiments"])      # a summary stored before R38-001 is read afresh
    return ok(with_rule_problems(nb))


@app.put("/notebooks/{nid}")
def update_notebook(nid: str, req: NotebookReq, profile=Depends(current_profile)):
    nb = get_notebook(profile, nid)
    if req.name is not None:
        nb["name"] = req.name or "Untitled notebook"
    if req.question is not None:
        nb["question"] = req.question
    if req.notes is not None:
        nb["notes"] = req.notes
    if req.strategy is not None:
        nb["strategy"] = req.strategy.model_dump()
    if req.instrument is not None:
        nb["instrument"] = instrument_summary(req.instrument or None, req.currency)
    if req.pinned is not None:
        nb["pinned"] = req.pinned
    if req.folder is not None:
        nb["folder"] = " ".join(req.folder.split()) or None
    if req.instrument is not None or req.clearGroup:
        nb.pop("group", None)                 # picking one instrument replaces a group
    if req.group is not None:
        nb["group"] = group_body(req.group)
    if req.gaps is not None:
        nb["gaps"] = req.gaps.model_dump()
    if req.clearGaps:
        nb.pop("gaps", None)
    if req.instrument is not None or req.strategy is not None:
        nb = risk_in_currency(nb)
    return ok(with_rule_problems(save_notebook(profile, nb)))


def group_body(g) -> dict:
    return {"id": g.id, "name": g.name, "market": g.market.upper(), "maxOpen": min(g.maxOpen, len(g.members)),
            "members": [m.model_dump(exclude_none=True) for m in g.members]}


@app.get("/groups")
def list_groups(market: str = "IN", profile=Depends(current_profile)):
    """Ready-made groups of instruments for a market."""
    return universes.presets(market.upper())


@app.post("/notebooks/{nid}/duplicate")
def duplicate_notebook(nid: str, profile=Depends(current_profile)):
    """A fresh copy of the notebook's question, rules, market and notes, without its experiments."""
    nb = get_notebook(profile, nid)
    copy = {"name": f"{nb.get('name') or 'Notebook'} (copy)"[:80], "question": nb.get("question") or "",
            "notes": nb.get("notes") or "", "strategy": nb.get("strategy"), "instrument": nb.get("instrument"),
            "experiments": [], "summary": research.summary([])}
    for k in ("group", "gaps", "folder"):
        if nb.get(k):
            copy[k] = nb[k]
    return ok(save_notebook(profile, copy))


@app.delete("/notebooks/{nid}")
def delete_notebook(nid: str, profile=Depends(current_profile)):
    nid = check_id(nid)                                   # the stored entries name the canonical id
    row = db.get_strategy(profile["id"], nid)
    if not row:
        err(404, "not_found", "Notebook not found.")
    library.take_down(notebook_from_row(row).get("experiments") or [])   # its public links and library entries go with it
    library.remove_of_notebook(profile["id"], nid)                       # and entries whose experiment was deleted earlier
    db.delete_strategy(profile["id"], nid)
    return {"deleted": True}


@app.post("/notebooks/{nid}/experiments")
def run_experiment(nid: str, req: ExperimentReq, profile=Depends(current_profile)):
    """Test the notebook's current rules and keep the result as its next experiment."""
    nb = get_notebook(profile, nid)
    strategy = Strategy(**(nb.get("strategy") or {}))
    experiments = list(nb.get("experiments") or [])
    version = (experiments[-1]["v"] + 1) if experiments else 1
    group = nb.get("group")
    defaulted = None
    if not req.bars and not group and not req.instrument and not (nb.get("instrument") or {}).get("id"):
        # nothing picked yet: test on the default instrument (the first one the market picker offers) and say so
        first = next(iter(markets.defaults()), None)
        if first is None:
            err(400, "no_instrument", "Pick an instrument or upload candles first.")
        nb["instrument"] = instrument_summary(first["id"])
        defaulted = first.get("symbol") or first["id"]
    same = research.unchanged(experiments, strategy, f"GROUP:{group.get('id') or 'custom'}" if group else (nb.get("instrument") or {}).get("id"),
                              req.days, db.now_iso(), research.asked_range(req)) if not req.bars and not req.instrument else None
    if same is not None:
        last_v = experiments[-1].get("v") if experiments else None
        err(409, "unchanged", f"{'Nothing has changed since' if same == last_v else 'This is the same set-up as'} v{same}: the same rules, "
            f"market and period, already run today. Its result stands, and no backtest was used. Change something to run a new one.")
    if group and not req.bars:
        rec, usage = run_group_test(profile, strategy, group, req, version)
        out = {"usage": usage}
    else:
        if not req.bars and not req.instrument:
            req.instrument = (nb.get("instrument") or {}).get("id")
        # the notebook's own record names its instrument only while that market's live data is off (a stored daily test, LIVE11B-013)
        held = markets.provider(split_id(req.instrument)[0]) if req.instrument else None
        out = run_test(profile, strategy, req, **({"hint": nb.get("instrument")} if held is not None and not held.ready() else {}))
        rec = research.record(out, strategy, req.label, version, db.now_iso())
        if out.get("stored_through") and isinstance(rec.get("verdict"), dict):
            # LIVE11B-013: said on the verdict, with the last close it read
            day = date.fromisoformat(out["stored_through"])
            rec["verdict"] = with_notes(rec["verdict"], [f"Indian live data was offline, so this ran on the stored daily closes, up to the close of {day.day} {day:%b %Y}."])
    rec["req_days"] = req.days
    if asked := research.asked_range(req):
        rec["req_range"] = asked
    stop_note = research.assumed_stop_note(nb.get("gaps"), strategy)
    if stop_note and isinstance(rec.get("verdict"), dict):
        rec["verdict"] = with_notes(rec["verdict"], [stop_note])
    if not req.label.strip():
        rec["label"] = research.describe_change(experiments[-1] if experiments else None, rec)
    # the run took a while: add to the notebook as it is now, so an edit made meanwhile isn't written over
    cur = get_notebook(profile, nid)
    prev = list(cur.get("experiments") or [])
    # a run that finished meanwhile took the number counted at the start; a deleted version's number is never handed out again
    rec["v"] = max(cur.get("next_v") or 1, max((e["v"] for e in prev), default=0) + 1)
    cur["next_v"] = rec["v"] + 1
    full = prev + [rec]
    library.take_down(full[:-50])             # a dropped experiment's link and library entry could not be turned off any more
    experiments = research.slim(full[-50:])
    cur["experiments"], cur["summary"] = experiments, research.summary(experiments)
    if defaulted:
        cur["instrument"] = nb["instrument"]
    up_inst = cur.get("instrument") or {}
    if req.upload and req.upload.currency and up_inst.get("market") == "CSV" and not up_inst.get("currency"):
        # a notebook set to an upload before its currency was kept: the run's own upload says it
        cur["instrument"] = {**up_inst, "currency": req.upload.currency.upper()[:8]}
    nb = save_notebook(profile, cur)
    return ok({"experiment": rec, "usage": out["usage"], "summary": nb["summary"], "defaulted": defaulted,
               "instrument": nb.get("instrument") if defaulted else None})


def merge_run(profile, nid: str, version: int, key: str, out: dict):
    """Keep a check's result on its experiment in the notebook as it is now (it was edited while the check ran)."""
    cur = get_notebook(profile, nid)
    exps = cur.get("experiments") or []
    if any(e["v"] == version for e in exps):
        cur["experiments"] = [{**e, key: out} if e["v"] == version else e for e in exps]
        save_notebook(profile, cur)


@app.post("/notebooks/{nid}/experiments/{version}/basket")
def run_basket(nid: str, version: int, profile=Depends(current_profile)):
    """Run one experiment's exact rules and period on ~10 similar instruments in the same market."""
    nb = get_notebook(profile, nid)
    exps = list(nb.get("experiments") or [])
    exp = next((e for e in exps if e["v"] == version), None)
    if exp is None:
        err(404, "not_found", "Test not found.")
    if (exp.get("instrument") or {}).get("type") == "GROUP":
        err(400, "group_experiment", "This check runs on one instrument. Open the notebook on a single stock to use it.")
    strategy = Strategy(**exp["strategy"])
    inst = exp.get("instrument") or {}
    with backtest_slot(profile) as limit:          # the whole check counts as one experiment
        check_features(profile, strategy, inst)
        try:
            out = basket.run(markets, strategy, inst.get("market", "IN"), inst.get("id"), exp.get("days") or 365, research.range_dates(exp))
        except research.ResearchError as e:
            err(e.status, e.code, e.message)
        db.add_usage(profile["id"], "backtest")
    exp["basket"] = out
    merge_run(profile, nid, version, "basket", out)
    return ok({"basket": out, "usage": {"backtests_used": backtests_used(profile), "backtests_limit": limit}})


@app.post("/notebooks/{nid}/experiments/{version}/walkforward")
def run_walkforward(nid: str, version: int, profile=Depends(current_profile)):
    """Re-tune the indicator lengths on a rolling window of the past and trade them on the next,
    unseen stretch, over the experiment's own period. Counts as one experiment."""
    nb = get_notebook(profile, nid)
    exps = list(nb.get("experiments") or [])
    exp = next((e for e in exps if e["v"] == version), None)
    if exp is None:
        err(404, "not_found", "Test not found.")
    inst = exp.get("instrument") or {}
    if not inst.get("id") or inst.get("market") == "CSV":
        err(400, "no_walkforward", "Walk-forward needs market data StratLab can fetch again, so it isn't available for uploaded CSVs.")
    if (exp.get("instrument") or {}).get("type") == "GROUP":
        err(400, "group_experiment", "This check runs on one instrument. Open the notebook on a single stock to use it.")
    strategy = Strategy(**exp["strategy"])
    with backtest_slot(profile) as limit:
        check_features(profile, strategy, inst)
        data = research.load(markets, strategy, basket._Req(inst["id"], exp.get("days") or 365, **research.range_dates(exp)))
        out = walkforward.run(data["bars"], strategy, data["start"], data["lot"], data["kind"])
        db.add_usage(profile["id"], "backtest")
    exp["walkforward"] = out
    merge_run(profile, nid, version, "walkforward", out)
    return ok({"walkforward": out, "usage": {"backtests_used": backtests_used(profile), "backtests_limit": limit}})


@app.post("/notebooks/{nid}/experiments/{version}/share")
def share_experiment(nid: str, version: int, req: ShareReq, profile=Depends(current_profile)):
    """Turn on (or refresh) a public link to this verdict."""
    nb = get_notebook(profile, nid)
    exps = list(nb.get("experiments") or [])
    exp = next((e for e in exps if e["v"] == version), None)
    if exp is None:
        err(404, "not_found", "Test not found.")
    had = exp.get("public")
    token = public.publish(nb, exp, req.image)
    cur = get_notebook(profile, nid)          # a share made meanwhile keeps its token; ours is switched off again
    now = next((e for e in cur.get("experiments") or [] if e["v"] == version), None)
    if now is None:
        if not had:
            public.unpublish(token)
        err(404, "not_found", "Test not found.")
    if now.get("public") and now["public"] not in (had, token):    # another tab's link (or one made again meanwhile) stays
        public.unpublish(token)
        token = now["public"]
    else:
        now["public"] = token
        save_notebook(profile, cur)
    return {"token": token, "url": public.url(token)}


# ---------- Stage 2 + Supertrend scans (Basic and up) ----------
def scan_members(profile, region: str, set_id: str) -> tuple[str, list[dict]]:
    if set_id == "watchlist":
        return "Your watchlist", scan.watchlist_members(profile["id"], region)
    preset = next((p for p in universes.presets(region) if p["id"] == set_id), None)
    if not preset:
        err(404, "not_found", "That group isn't available.")
    return preset["name"], [{"symbol": s} for s in preset["symbols"]]


@app.get("/research/scan/sets")
def scan_sets(region: str = "IN", profile=Depends(current_profile)):
    region = "US" if region.upper() == "US" else "IN"
    big = []
    for b in universes.BIG[region]:        # the groups worked out once a day: their size is what the last run checked
        doc = scan_presets.load(b["id"])
        big.append({"id": b["id"], "name": b["name"], "count": (doc or {}).get("checked", 0), "stored": True, "as_of": (doc or {}).get("as_of")})
    return {"sets": [{"id": "watchlist", "name": "Your watchlist", "count": len(scan.watchlist_members(profile["id"], region))}]
            + [{"id": p["id"], "name": p["name"], "count": p["count"], "as_of": p.get("as_of")} for p in universes.presets(region)] + big,
            "alerts": scan.alert_on(profile["id"]), "alert_rules": scan.alert_rules(profile["id"]), "channels": stock_alerts.channels(profile), "template": scan.ST_S2, "fresh_days": scan.FRESH,
            "scans": scan_presets.listing(), "own": [{"id": x["id"], "name": x["name"]} for x in scan_presets.saved(profile["id"]) if x.get("region") == region],
            "rotation_sets": [{"id": k, "name": v["name"]} for k, v in rotation.index_sets(region).items()]}


@app.get("/research/scan/custom")
def scan_custom_list(profile=Depends(current_profile)):
    need(profile, "scans", "Trend scans")
    return {"items": scan_presets.saved(profile["id"]), "limit": scan_presets.CUSTOM_SAVED, "rules_max": scan_presets.CUSTOM_RULES, "within_max": scan_presets.CUSTOM_WITHIN}


@app.put("/research/scan/custom")
def scan_custom_save(req: CustomScanReq, profile=Depends(current_profile)):
    """Keep a person's own scan on the account to run again later (up to 10; the rules are checked first)."""
    need(profile, "scans", "Trend scans")
    try:
        items = scan_presets.save_custom(profile["id"], req.name, req.region, req.rules, req.within, req.id)
    except scan_presets.RuleError as e:
        err(400, "bad_rules", str(e))
    return {"items": items, "limit": scan_presets.CUSTOM_SAVED}


@app.delete("/research/scan/custom/{sid}")
def scan_custom_delete(sid: str, profile=Depends(current_profile)):
    need(profile, "scans", "Trend scans")
    if sid in scan.alert_rules(profile["id"]) and sid not in scan_presets.BY_ID:
        scan.set_alert(profile["id"], False, sid)          # its alert goes with it
    return {"items": scan_presets.remove_custom(profile["id"], sid), "limit": scan_presets.CUSTOM_SAVED}


def _scan_names(region: str, symbols: list[str]) -> dict[str, dict]:
    """{symbol: {"name", "currency"}} for the rows of a stored scan: the S&P 500's list for the US, the instrument list for India."""
    out = {}
    if region == "US":
        names = universes.sp500_names()
        return {s: {"name": names.get(s), "currency": "USD"} for s in symbols}
    for s in symbols:
        inst = None
        try:
            inst = kite.equity(s)
        except Exception:
            pass
        out[s] = {"name": (inst or {}).get("name"), "currency": "INR"}
    return out


def _stored_scan(profile, region: str, group: str, preset: str, name: str) -> dict:
    """A preset's matches in a big group, from the daily run's stored answer: one read, no price requests."""
    got = scan_presets.stored_view(group, preset)
    if got is None or not got["checked"]:
        err(404, "not_stored", f"{name} hasn't been checked yet: it is read once a day after the market closes. Try a smaller group for now.")
    read_at = {r["symbol"]: r.get("price") for r in got["rows"][:SCAN_ROWS]}
    rows = with_nse_close(region, got["rows"][:SCAN_ROWS], "as_of", "chg")
    # a match read on the day's last trade, before the official close it now shows: the numbers say which price matched
    # (R11C-008: the row said 4,185.20, the detail "Closed at 4,244.30"); the list itself is read again once the day's
    # official closes are in (breadth.Job)
    rows = [{**r, "detail": scan_presets.on_last_trade(r.get("detail") or "", read_at[r["symbol"]], r["price"]), "read_on_last": True}
            if r.get("price_source") and not r.get("days_ago") and read_at.get(r["symbol"]) is not None
            and abs(float(read_at[r["symbol"]]) - float(r["price"])) >= 0.005 else r for r in rows]
    names = _scan_names(region, [r["symbol"] for r in rows])
    return {"rows": [{**r, **names.get(r["symbol"], {})} for r in rows], "matches": len(got["rows"]), "checked": got["checked"], "as_of": got["as_of"],
            "updated_at": got["at"], "missing": [], "problems": [], "stored": True}


def stored_st_s2(region: str, out: dict) -> dict:
    """A 500-stock group's stored Stage 2 + Supertrend matches in the shape of a small group's scan (scan.run): each match
    with its Stage and Supertrend days and the fresh / already signal, so every group shows one layout (DE-003: the S&P
    500 showed "Match the rule 103 · Stocks checked 501" and "The numbers", the 20 largest Fresh / Already with Stage
    and Supertrend columns). The daily run keeps matches only, so "Stage 2 only" isn't counted for these groups; a match
    stored before the days were kept has no fresh / already split until the next close's run."""
    rows = []
    for r in out["rows"]:
        st_days = r.get("st_days")
        rows.append({"id": f"{region}:{r['symbol']}", "symbol": r["symbol"], "name": r.get("name"), "currency": r.get("currency"),
                     "price": r.get("price"), "chg": r.get("chg"), "t": r.get("as_of"), "as_of": r.get("as_of"), "stage": 2,
                     "stage_days": r.get("stage_days"), "stage_capped": bool(r.get("stage_capped")), "st_up": True, "st_days": st_days,
                     "signal": "fresh" if st_days is not None and st_days <= scan.FRESH else "st_s2"})
    split = all(r["st_days"] is not None for r in rows)
    rows.sort(key=lambda r: (scan.RANK.get(r["signal"], 3), -(r["chg"] or 0)))
    fresh = sum(1 for r in rows if r["signal"] == "fresh")
    return {"kind": "st_s2", "rows": rows, "missing": [], "problems": [], "stored": True, "checked": out["checked"], "matches": out["matches"],
            "as_of": out["as_of"], "updated_at": out.get("updated_at"),
            "counts": {"fresh": fresh if split else None, "st_s2": len(rows) - fresh if split else None, "stage2": None},
            "price_day": out["as_of"], "settling": False}


SCAN_ROWS = 300       # the most rows one scan answer carries (the count of all matches is given beside them)
_nse_quotes = TTLCache(max_items=200)


def nse_quotes(symbols: list[str]) -> dict[str, dict]:
    """The exchange's quotes for Indian stocks (the company page's price), for up to 500 at once, kept a minute; none
    when the data login isn't ready or the call fails (the rows then keep their candle's close)."""
    syms = sorted({str(x).upper() for x in symbols if x})[:500]
    if not syms or not kite.ready():
        return {}
    key = tuple(syms)
    hit = _nse_quotes.get(key)
    if hit is not None:
        return hit
    try:
        got = kite.quote(syms) or {}
    except Exception as e:
        print("nse quotes:", str(e)[:120])
        got = {}
    _nse_quotes.set(key, got, 60)
    return got


def with_nse_close(region: str, rows: list[dict], day_key: str, change_key: str | None = None, closed: str | None = None) -> list[dict]:
    """Indian rows with the company page's close (R6O-009); other markets as they are. `closed`: see page_close.overlay."""
    if region != "IN" or not rows:
        return rows
    from . import page_close
    return page_close.overlay(rows, nse_quotes([r.get("symbol") for r in rows]), day_key, change_key, closed)


@app.post("/research/scan")
def run_scan(req: ScanReq, profile=Depends(current_profile)):
    """A trend scan over a group: the Stage 2 + Supertrend scan (fresh signals first), or one of the preset rule sets
    (52-week high breakout, golden cross, ...), each stock's match stated as a fact with its date. Never advice."""
    heavy_read_throttle(profile)
    need(profile, "scans", "Trend scans")
    custom = None
    if req.scan == scan_presets.CUSTOM:
        # "Build your own": a person's rules, checked before any chart is read, over the same groups and at the same pace as a preset; the
        # 500-stock groups are read once a day for the ready-made scans, so their stored answers can't hold someone's own rules
        try:
            custom = (scan_presets.custom_conds(req.rules), scan_presets.custom_within(req.within))
        except scan_presets.RuleError as e:
            err(400, "bad_rules", str(e))
    elif req.scan != "st_s2" and req.scan not in scan_presets.BY_ID:
        err(404, "not_found", "That scan isn't available.")
    big = next((b for b in universes.BIG[req.region] if b["id"] == req.set), None)
    if big and custom:
        err(400, "custom_group", f"Your own rules run on your watchlist or a ready-made group of up to {scan.MAX} stocks. {big['name']} is read once a day for the ready-made scans only.")
    if big:
        preset = scan_presets.BY_ID[req.scan]
        out = _stored_scan(profile, req.region, big["id"], req.scan, big["name"])
        if req.scan == "st_s2":            # the same layout as a small group's Stage 2 + Supertrend scan (DE-003)
            return ok({"name": big["name"], "market": req.region, **stored_st_s2(req.region, out)})
        return ok({"kind": "preset", "scan": req.scan, "scan_name": preset["name"], "name": big["name"], "market": req.region, **out})
    name, members = scan_members(profile, req.region, req.set)
    if not members:
        err(400, "empty", "Your watchlist has no stocks in this market yet. Star a few companies in Research first.")
    prov = markets.provider(req.region)
    registry, offline = markets, False
    if prov is None or not prov.ready():
        if req.region != "IN":
            raise KiteNotReady("Market data for this market is offline right now.")
        # DE-001: India's broker data is offline (nights, weekends): the scan reads each stock's daily candles up to the
        # last close from the public price history instead, and says so over the prices
        registry, offline = scan.LastCloseIndia(research_hub.yahoo), True
    # an answer from before the close settled isn't kept past it (R13-005)
    live = not offline and research_routes.market_open(req.region)          # trading now: the newest candle is today's, still forming
    key = ("scan", req.scan, req.region, tuple(_member_key(m) for m in members), scan.settled_at(req.region), offline, live,
           json.dumps([c.model_dump(mode="json") for c in custom[0]], sort_keys=True) + f"/{custom[1]}" if custom else "")
    out = _results.get(key)
    if out is None:                       # the same group gives everyone the same answer until prices move
        if req.scan == "st_s2":
            out = {"kind": "st_s2", **scan.run(registry, req.region, members, session=scan.session_day(req.region))}
        else:
            got = scan.run_preset(registry, req.region, members, req.scan, session=scan.session_day(req.region), live=live, custom=custom)
            out = {"kind": "preset", "scan": req.scan, "scan_name": "Your own rules" if custom else scan_presets.BY_ID[req.scan]["name"], "matches": len(got["rows"]),
                   "stored": False, **got, **({"rules": [scan_presets.cond_words(c) for c in custom[0]], "within": custom[1]} if custom else {})}
        if offline and not out.get("rows") and (out.get("problems") or out.get("missing")) and not out.get("checked", len(out.get("rows") or [])):
            raise KiteNotReady("Market data for this market is offline right now.")      # the price history didn't answer either
        _results.set(key, out, 300)
    out = dict(out)
    # a row's price and its "numbers" come from one candle: while the market trades, the quote is not laid over a scan's rows (RC2A-021: the
    # row said 1,645.20 and its numbers "Last price 1,642.90"); the exchange's close is, once the session is over (R6O-009)
    keep_read = out.get("kind") == "preset" and live
    if not keep_read:
        out["rows"] = with_nse_close(req.region, out.get("rows") or [], "t" if out.get("kind") == "st_s2" else "as_of", "chg")
    out["live"] = keep_read
    out["problems"] = [public_text(x) for x in out["problems"]]          # data-source errors can name the source
    # the session the prices are of, and whether its closing prints are still settling: the page says "Last close, 9 Oct"
    # or "Latest, closing prints still settling" over the prices, as the company page does (R13-005, R13-007)
    days = sorted(str(r.get("t") or r.get("as_of") or "")[:10] for r in out["rows"] if r.get("t") or r.get("as_of"))
    out["price_day"] = days[-1] if days else None
    out["settling"] = bool(out["price_day"]) and stock_pages.settling(req.region) == out["price_day"]
    out["last_close"] = offline          # read from the last close while the live data is offline (DE-001)
    return ok({"name": name, "market": req.region, **out})


@app.get("/research/scan/grid")
def scan_grid_read(region: str = "IN", set: str = "", now: bool = False, profile=Depends(current_profile)):
    """The trend scan's page: every ready-made rule for every company of a group (scan_grid). From the daily run's stored answers, which cover a ready-made group
    whole and most of a watchlist; a stock they don't cover has its chart read to the same day. `now`: a group of up to 100 has every chart read as it stands."""
    heavy_read_throttle(profile)
    need(profile, "scans", "Trend scans")
    region = "US" if region.upper() == "US" else "IN"
    big = next((b for b in universes.BIG[region] if b["id"] == set), None)
    doc = scan_presets.load(scan_presets.STORED[region])
    missing: list[str] = []
    problems: list[str] = []
    names: dict = {}
    live = offline = False
    if big:
        if not doc or not doc.get("checked"):
            err(404, "not_stored", f"{big['name']} hasn't been checked yet: it is read once a day after the market closes. Try a smaller group for now.")
        name, per, asked, stored = big["name"], scan_presets.read_doc(doc), doc["checked"], True
        checked = doc["checked"]
    else:
        name, members = scan_members(profile, region, set or "watchlist")
        if not members:
            err(400, "empty", "Your watchlist has no stocks in this market yet. Star a few companies in Research first.")
        held = scan_presets.read_doc(doc) if doc and doc.get("all") and not now else {}
        per = {m["symbol"]: held[m["symbol"]] for m in members if m["symbol"] in held}
        rest = [m for m in members if m["symbol"] not in per]
        asked, stored = len(members), not rest
        if rest:
            prov = markets.provider(region)
            registry = markets
            if prov is None or not prov.ready():
                if region != "IN" and not per:
                    raise KiteNotReady("Market data for this market is offline right now.")
                registry, offline = (scan.LastCloseIndia(research_hub.yahoo), True) if region == "IN" else (None, True)
            live = now and not offline and research_routes.market_open(region)
            if registry is None:
                problems = [f"{m['symbol']}: the live data is offline" for m in rest]
            else:
                key = ("scan-grid", region, tuple(m["symbol"] for m in rest), doc.get("as_of") if held else "", scan.settled_at(region), offline, live)
                got = _results.get(key)
                if got is None:
                    got = scan.read_all(registry, region, rest, session=scan.session_day(region), live=live, through=doc.get("as_of") if held else None)
                    if offline and not got["per"] and not per:
                        raise KiteNotReady("Market data for this market is offline right now.")
                    _results.set(key, got, 300)
                per = {**per, **got["per"]}
                missing, problems = got["missing"], [public_text(x) for x in got["problems"]]
                names = {s: {"name": n} for s, n in got["names"].items()}
        checked = len(per)
    matched = {s for s, r in per.items() if r["matches"]}
    known = scan_grid.facts(region, list(per), matched)
    names = {**_scan_names(region, [s for s in per if not (known.get(s) or {}).get("name") and s not in names]), **names}
    if region == "US":
        names = {s: {**(names.get(s) or {}), "currency": "USD"} for s in per}
    rows = scan_grid.rows_of(per, known, names)
    if not live:                       # the page's price is the company page's; a match read before the official close says which price it matched on (R11C-008)
        read_at = {r["symbol"]: r["price"] for r in rows}
        rows = with_nse_close(region, rows, "as_of", "chg")
        for r in rows:
            was = read_at.get(r["symbol"])
            if r.get("price_source") and was is not None and abs(float(was) - float(r["price"])) >= 0.005:
                r["matches"] = {k: [m[0], m[1], scan_presets.on_last_trade(m[2] or "", was, r["price"]) if m[0] == 0 else m[2]] for k, m in r["matches"].items()}
    days = sorted(str(r["as_of"])[:10] for r in rows if r.get("as_of"))
    day = days[-1] if days else None
    return ok({"set": set or "watchlist", "name": name, "market": region, "rows": rows, "counts": scan_grid.counts(rows), "checked": checked, "asked": asked, "as_of": day,
               "updated_at": doc.get("at") if stored and doc else None, "stored": stored, "live": live, "last_close": offline, "whole_session": live,
               "settling": bool(day) and stock_pages.settling(region) == day, "missing": missing, "problems": problems})


_results = TTLCache(max_items=300)        # scan and rotation answers, shared: weekly and daily charts move slowly


def _member_key(m) -> str:
    return json.dumps(m, sort_keys=True, default=str) if isinstance(m, dict) else str(m)


def rotation_run(region: str, set: str, members, interval: str, tail: int, keep_as: str | None = None) -> dict:
    """Work out a rotation chart and hold it ten minutes; a shared set (keep_as names it) also keeps a copy for the
    hours the market's data is offline."""
    out = rotation.run(markets, region, set, members, interval, tail)
    # LIVE11A-007: a chart made from the session's candles before its close is settled is made once more after it
    out = {**out, "settled": str(out.get("as_of") or "")[:10] <= stock_pages.last_close(region)[0].isoformat()}
    _results.set(("rotation", region, set, tuple(_member_key(m) for m in members or []), interval, tail), out, 600)
    if keep_as:
        try:
            db.set_setting(f"rotation:last:{region}:{set}:{interval}:{tail}",
                           json.dumps({"name": keep_as, "market": region, **out}, default=str))
        except Exception as e:                    # a page that worked isn't failed for want of a copy
            print("rotation copy not kept:", e)
    return out


ROTATION_AFTER = 15 * 60          # seconds after a close the sector chart is made with that session's candle (LIVE11A-007)


def rotation_day(region: str, now: datetime | None = None) -> str:
    """LIVE11A-007: the session a sector chart should run to: the latest one whose close is ROTATION_AFTER past. India's prices are taken as
    settled three hours after its close (18:30 IST), by when the broker may be offline for the night, so the copy kept at 16 Nov stood until
    the next morning ("Closes up to 16 Nov" at 04:40 IST, 13 h after the 17 Nov close)."""
    return stock_pages.last_session(region, now, ROTATION_AFTER)[0].isoformat()


def rotation_behind(kept: dict | None, region: str, now: datetime | None = None) -> bool:
    """Whether a kept sector chart is to be made again: behind the latest session, of an older version, or made from that session's candles
    before its close was settled while the settled close is in now."""
    k = kept or {}
    as_of = str(k.get("as_of") or "")[:10]
    if k.get("v") != rotation.VERSION or as_of < rotation_day(region, now):
        return True
    return not k.get("settled", True) and as_of <= stock_pages.last_close(region, now)[0].isoformat()


def rotation_after_close(now: datetime | None = None) -> list[str]:
    """Bring the kept sector charts up to each market's latest close. R84-003: the India copy was made only when
    someone opened the page while the broker was logged in, so after the evening logout it showed 21 Oct while every
    other India page had 22 Oct. Runs with the price job; a copy already at the close is left alone."""
    done = []
    for region in ("IN", "US"):
        prov = markets.provider(region)
        if prov is None or not prov.ready():
            continue
        name = rotation.index_sets(region)["sectors"]["name"]
        for interval in ("weekly", "daily"):
            kept = db.json_value(db.get_setting(f"rotation:last:{region}:sectors:{interval}:5"), {})
            if not rotation_behind(kept, region, now):
                continue
            try:
                rotation_run(region, "sectors", None, interval, 5, name)
                done.append(f"{region} {interval}")
            except Exception as e:                # the next pass tries again
                print("rotation after close:", region, interval, str(e)[:120])
    return done


ROTATION_START = 45               # seconds after startup of the first look for a sector chart behind its close (LIVE12A-003)
ROTATION_EVERY = 5 * 60           # ...and between looks


def rotation_job(sleep=time.sleep):
    """LIVE12A-003: the kept sector charts brought to each close by a job of their own, a few minutes after the close and after a restart.
    They were brought up at the end of the company pages' price pass, which waits 7 minutes after a start and then reads hundreds of
    pages first, so after a morning deploy the India page showed "Closes up to 16 Nov" at 09:40 IST until a visit made the chart.
    A look with nothing behind reads four stored copies and nothing else."""
    sleep(ROTATION_START)
    while True:
        if leader.leading():              # another container leads: it runs this look
            job_status.one_pass("rotation", rotation_after_close, None, "rotation after close")
        sleep(ROTATION_EVERY)


_rotation_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="rotation-behind")
ROTATION_BEHIND = os.environ.get("READ_BEHIND", "1").strip().lower() not in ("0", "false", "no", "off")    # off in the test suite
_rotation_busy: set = set()
_rotation_lock = threading.Lock()


def _rotation_behind(region: str, set_id: str, interval: str, tail: int, name: str) -> bool:
    """LIVE10A-011: a shared rotation chart worked out again on one worker (once per chart at a time, four waiting at most); False when full."""
    k = (region, set_id, interval, tail)
    with _rotation_lock:
        if k in _rotation_busy:
            return True
        if len(_rotation_busy) >= 4:
            return False
        _rotation_busy.add(k)

    def run():
        try:
            rotation_run(region, set_id, None, interval, tail, name)
        except Exception as e:
            print("rotation behind the page:", region, set_id, str(e)[:120])
        finally:
            with _rotation_lock:
                _rotation_busy.discard(k)
    _rotation_pool.submit(run)
    return True


def rotation_kept(region: str, last_key: str, now: datetime | None = None) -> dict | None:
    """The kept rotation chart when it is at the market's latest close and of this version, without its name and market; else None."""
    try:
        kept = db.json_value(db.get_setting(last_key), {})
        day = stock_pages.last_close(region, now)[0].isoformat()
    except Exception:
        return None
    if not isinstance(kept, dict) or not kept.get("rows") or kept.get("v") != rotation.VERSION or str(kept.get("as_of") or "")[:10] < day:
        return None
    if rotation_behind(kept, region, now):        # LIVE11A-007: the session that closed in the last hours isn't in it yet
        return None
    return {k: v for k, v in kept.items() if k not in ("name", "market")}


@app.get("/research/rotation")
def sector_rotation(region: str = "IN", set: str = "sectors", interval: str = "weekly", tail: int = 5,
                    profile=Depends(current_profile)):
    """Where each sector (or stock in a group) sits against the benchmark: relative strength and its momentum."""
    heavy_read_throttle(profile)
    region = "US" if region.upper() == "US" else "IN"
    interval = "daily" if interval == "daily" else "weekly"
    prov = markets.provider(region)
    set = set[:60]
    index_sets = rotation.index_sets(region)
    # the shared sets (indices, a sector's stocks) keep their last answer: while the broker's data is offline (nights,
    # weekends) the page shows it, dated by its own candles, instead of "couldn't be worked out" (R61-001)
    shared = set in index_sets or set.startswith("sector:")
    last_key = f"rotation:last:{region}:{set}:{interval}:{tail}"
    if prov is None or not prov.ready():
        kept = db.json_value(db.get_setting(last_key), {}) if shared else {}
        if isinstance(kept, dict) and kept.get("rows"):
            return ok({**kept, "skipped": [public_text(x) for x in kept.get("skipped") or []], "kept": True})
        raise KiteNotReady("Market data for this market is offline right now.")
    if set in index_sets:
        members, name = None, index_sets[set]["name"]
    elif set.startswith("sector:"):
        members, name = None, f"{rotation._label(region, set.split(':', 1)[1], None)} stocks"
    else:
        name, members = scan_members(profile, region, set)
        if len(members) < 2:
            err(400, "empty", "Pick a group with at least two stocks, or star more companies for your watchlist.")
    key = ("rotation", region, set, tuple(_member_key(m) for m in members or []), interval, tail)
    out = _results.get(key)
    if out is None and shared:
        # the copy the price job keeps after each close is already at the latest completed session (a session still trading is left out of
        # the chart either way): served at once instead of reading every member's prices again (rel1, LIVE9A-017: 15 s, and "Still
        # working" 9 h after the close)
        out = rotation_kept(region, last_key)
        if out is not None:
            _results.set(key, out, 600)
        else:
            # LIVE10A-011: a kept copy a close behind (the after-close copy not made yet, or made before the day's candles were out) is served
            # at once, dated by its own candles, and the chart is worked out again behind it (03:50 ET, 12 h after the close, the page said
            # "Still working…" while every member's prices were read again inside the request)
            # a store that can't be read is no older copy: the chart is worked out in the request, as before (Release 63 CI)
            try:
                older = db.json_value(db.get_setting(last_key), {}) if ROTATION_BEHIND else {}
            except Exception:
                older = {}
            if isinstance(older, dict) and older.get("rows") and older.get("v") == rotation.VERSION and _rotation_behind(region, set, interval, tail, name):
                return ok({**older, "skipped": [public_text(x) for x in older.get("skipped") or []], "updating": True})
    if out is None:
        try:
            out = rotation_run(region, set, members, interval, tail, name if shared else None)
        except LookupError as e:
            err(404 if set.startswith("sector:") else 503, "no_benchmark", str(e))
    out = dict(out)
    out["skipped"] = [public_text(x) for x in out["skipped"]]
    return ok({"name": name, "market": region, **out})


@app.put("/research/scan/alerts")
def scan_alerts(req: ScanAlertReq, profile=Depends(current_profile)):
    if req.on:
        need(profile, "scans", "ST S2 watchlist alerts")
    # a ready-made rule, or a scan the person keeps on the account (its own limit, scan_presets.CUSTOM_SAVED)
    if req.rule not in scan_presets.BY_ID and not any(x["id"] == req.rule for x in scan_presets.saved(profile["id"])):
        err(404, "not_found", "That scan isn't available.")
    scan.set_alert(profile["id"], req.on, req.rule)
    # where the alert would go, so the page can say when nothing is set up to reach the person (DE-008)
    return {"alerts": scan.alert_on(profile["id"]), "alert_rules": scan.alert_rules(profile["id"]), "channels": stock_alerts.channels(profile)}


# ---------- stock alerts people set (price, day move, moving average, RSI, Stage, 52-week high or low) ----------
ALERT_ID = re.compile(r"^[0-9a-f]{6,24}$")


def alert_view(a: dict) -> dict:
    return {**{k: v for k, v in a.items() if k not in ("state", "rev", "rule")}, "text": stock_alerts.describe(a),
            **({"rule": rule_alerts.view(a)} if a.get("kind") == stock_alerts.RULE else {})}


def alerts_page(profile) -> dict:
    mine = stock_alerts.items(profile["id"])
    active = sorted((a for a in mine if a.get("status") == "active"), key=lambda a: a.get("created_at") or "", reverse=True)
    done = sorted((a for a in mine if a.get("status") != "active"), key=lambda a: a.get("triggered_at") or "", reverse=True)
    to = alerts.newsletter_email(profile)
    return {"active": [alert_view(a) for a in active], "triggered": [alert_view(a) for a in done],
            "limit": stock_alert_limit(profile), "count": len(active), "channels": stock_alerts.channels(profile),
            "email": to, "email_confirmed": bool(to) and alerts.email_confirmed(profile),
            "ipos": ipo.reminders(profile), "scans": scan.alert_names(profile["id"])}          # the trend scan's daily alerts: set on that page, not counted here


def alert_seed(region: str, sym: str) -> dict | None:
    """The stock's quote now, to check it exists and to start a price alert on the right side of its level. A source
    that can't be reached doesn't block saving; a stock with no price does."""
    try:
        q = alert_quotes(region, [sym]) or {}
    except Exception:
        return None
    hit = q.get(sym)
    if not hit or not isinstance(hit.get("price"), (int, float)):
        err(400, "no_price", f"There's no price for {sym} in {'India' if region == 'IN' else 'the US'}. Check the ticker.")
    return hit


def alert_note(a: dict, q: dict | None) -> str | None:
    """Say so when the price is already past the level, since the alert waits for the next crossing."""
    p = (q or {}).get("price")
    if a["kind"] == "surveillance":
        now = [f["label"] for f in surveillance.flags_for(a["symbol"])]
        return (f"{a['symbol']} is on {', '.join(now)} now. " if now else f"{a['symbol']} isn't on an exchange surveillance list now. ") + \
            "The alert fires when it enters, leaves or changes stage on one."
    if a["kind"] == "mwpl":
        r = stock_futures.row_for(a["symbol"])
        return ((f"{a['symbol']}'s MWPL use was {r['m']:.1f}% on {r['as_of']}. " if r and r.get("m") is not None else "")
                + "The alert fires when it crosses 80%, either way, in the evening's file.")
    if a["kind"] == "mtf":
        r = mtf.for_symbol(a["symbol"])
        return ((f"{a['symbol']}'s margin-funded shares were {r['pct_shares']:.2f}% of shares issued on {r['as_of']}. "
                 if r.get("pct_shares") is not None else "") + "The alert fires when the daily disclosure crosses your level.")
    if a["kind"] != "price" or not isinstance(p, (int, float)) or (a.get("state") or {}).get("side") != a["op"]:
        return None
    m = stock_alerts.money
    late = stock_alerts.as_of(q, a["region"])
    at = f"{m(p, a['region'])}, {late}" if late else f"now {m(p, a['region'])}"
    return (f"{a['symbol']} is already {a['op']} {m(a['value'], a['region'])} ({at}), so the alert "
            f"fires the next time it crosses {a['op']} it.")


def save_alert(profile, req: StockAlertReq, aid: str | None = None) -> dict:
    limit = stock_alert_limit(profile)
    try:
        body = stock_alerts.clean(req.model_dump())
    except stock_alerts.AlertError as e:
        err(400, "bad_alert", str(e))
    if body["kind"] == "mwpl":                      # MWPL use crossing 80%: Basic and up, on a stock with futures
        need(profile, "stock_futures", "MWPL alerts")
        if stock_futures.DESK.store.days() and stock_futures.row_for(body["symbol"]) is None:
            err(400, "no_futures", f"{body['symbol']} has no stock futures in the newest F&O file.")
    if body["kind"] == "mtf":                       # margin-funded shares crossing a level: Basic and up
        need(profile, "mtf", "Margin funding alerts")
    if body["kind"] == "etfgap":                    # an ETF's price against its NAV: Basic and up, on a listed ETF
        need(profile, "etf_gaps", "ETF gap alerts")
        if not etf_nav.known(body["symbol"]):
            err(400, "not_etf", f"{body['symbol']} isn't on the exchange's ETF list.")
    if body["kind"] == "bizupdate":                 # a new monthly or quarterly business update: Basic and up
        need(profile, "biz_updates", "Business update alerts")
    q = alert_seed(body["region"], body["symbol"])
    try:
        a = (stock_alerts.update(profile["id"], aid, body, limit, q) if aid else stock_alerts.create(profile["id"], body, limit, q))
    except stock_alerts.AlertError as e:             # e.g. the same alert twice
        err(400, "bad_alert", str(e))
    except stock_alerts.LimitReached as e:
        alert_limit_reached(profile, e.limit)
    if a is None:
        err(404, "not_found", "That alert is gone. Reload the page.")
    return {"alert": alert_view(a), "note": alert_note(a, q), **alerts_page(profile)}


def alert_limit_reached(profile, n: int):
    # the one lock wording (DP2-022): the plan and its count, then what the next plan gives (the page adds the price)
    upgrade(plan_limit_message(profile["_plan"], "stock_alerts", f"Your {PLANS[profile['_plan']]['name']} plan has {n} "
                               f"alert{'s' if n != 1 else ''} on at a time. Delete one to add another", "alerts"), "alert_limit")


@app.get("/alerts")
def list_stock_alerts(profile=Depends(current_profile)):
    return ok(alerts_page(profile))


@app.get("/alerts/levels")
def stock_alert_levels(profile=Depends(current_profile)):
    """What the page needs to say how far each price is from its alert's level: stored closes and 52-week ranges of the companies a person's own alerts
    watch (alert_levels.py). No price source is asked."""
    from . import alert_levels
    return ok(alert_levels.levels(stock_alerts.items(profile["id"]), stock_page_store.peek))


@app.get("/alerts/fits")
def stock_alert_fits(region: str = "IN", symbol: str = "", profile=Depends(current_profile)):
    """Whether a symbol is an ETF and whether it has stock futures: the alert form offers only the kinds that fit (DD-024)."""
    if not re.match(r"^[A-Za-z0-9&._-]{1,20}$", symbol or ""):
        err(400, "bad_symbol", "That doesn't look like a ticker.")
    return ok(stock_alerts.fits(region, symbol))


@app.get("/alerts/rule")
def notebook_alert(notebook: str, profile=Depends(current_profile)):
    """The alert a notebook has on its own rules, and whether the notebook's rules have changed since it was set."""
    nb = get_notebook(profile, notebook)
    a = rule_alerts.for_notebook(profile["id"], nb)
    return ok({"alert": alert_view(a) if a else None, "changed": bool(a) and rule_alerts.changed(a, nb)})


@app.post("/alerts/rule")
def set_notebook_alert(req: RuleAlertReq, profile=Depends(current_profile)):
    """Alert me when this notebook's rules are met at a day's close (Release 240, the owner's pick). The alert keeps the
    rules as they are now; setting it again takes the notebook's newer ones."""
    throttle(profile, "stock_alert", 60, 3600, "That's a lot of alerts in an hour. Try again later.")
    nb = get_notebook(profile, req.notebook)
    try:
        a = rule_alerts.build(nb, req.on, req.repeat)
    except stock_alerts.AlertError as e:
        err(400, "bad_alert", str(e))
    strategy = rule_alerts.rules_of(a)
    check_features(profile, strategy, nb.get("instrument"))
    note = None
    try:                                             # how the rules stand now; a source that is down never blocks the alert
        note = rule_alerts.now_line(a, rule_bars(strategy, a["rule"]["instrument"]))
    except research.ResearchError as e:
        if e.status != 503:
            err(e.status, e.code, e.message)
    except Exception as e:
        print("rule alert: the last close couldn't be read:", type(e).__name__, str(e)[:120])
    try:
        saved = rule_alerts.save(profile["id"], a, stock_alert_limit(profile), last_session.latest_day(a["region"]))
    except stock_alerts.LimitReached as e:
        alert_limit_reached(profile, e.limit)
    return ok({"alert": alert_view(saved), "note": note, "next": rule_alerts.next_check(a["region"]), "channels": stock_alerts.channels(profile)})


@app.post("/alerts")
def create_stock_alert(req: StockAlertReq, profile=Depends(current_profile)):
    throttle(profile, "stock_alert", 60, 3600, "That's a lot of alerts in an hour. Try again later.")
    return ok(save_alert(profile, req))


@app.put("/alerts/{aid}")
def edit_stock_alert(aid: str, req: StockAlertReq, profile=Depends(current_profile)):
    if not ALERT_ID.match(aid):
        err(404, "not_found", "That alert is gone. Reload the page.")
    throttle(profile, "stock_alert", 60, 3600, "That's a lot of alert changes in an hour. Try again later.")
    return ok(save_alert(profile, req, aid))


@app.delete("/alerts/{aid}")
def delete_stock_alert(aid: str, profile=Depends(current_profile)):
    if not ALERT_ID.match(aid) or not stock_alerts.delete(profile["id"], aid):
        err(404, "not_found", "That alert is gone. Reload the page.")
    return ok(alerts_page(profile))


@app.delete("/alerts")
def clear_triggered_alerts(profile=Depends(current_profile)):
    """Clear the list of alerts that already fired."""
    stock_alerts.delete(profile["id"], triggered=True)
    return ok(alerts_page(profile))


# ---------- exchange filings and red flags (Pro, India) ----------
def filing_call(fn):
    try:
        return fn()
    except SourceError as e:
        err(503 if e.busy else 502, "filings_unavailable", str(e))


@app.get("/research/filings")
def filings_watchlist(profile=Depends(current_profile)):
    """Red flags in the last 3 months for each Indian stock the person holds or watches."""
    need(profile, "filings", "Watchlist red flags")
    syms = filings.followed_symbols(profile["id"])
    # with the evening's read of every company to show meanwhile, the page answers at once and each company's own list is read behind it: a
    # first open waited up to 8 seconds for the slowest of 25 (30 Dec 2026)
    stored = bool(syms) and bool(redflags.state("IN").get("through"))
    out = filings.overview(filings_feed, syms, filings.OVERVIEW_QUICK if stored else None, finish=stored) if syms else \
        {"rows": [], "problems": [], "days": filings.WINDOW_DAYS, "reading": []}
    # DE-032: a company whose own filings didn't answer in time (NTPC, TECHM and HEXT on two loads) shows its red flags
    # from the evening's stored read of every company instead of only "couldn't read"; it stays listed as unread
    have = {r["symbol"] for r in out["rows"]}
    unread = [s for s in dict.fromkeys(p.split(":", 1)[0].strip() for p in out["problems"]) if s and s not in have]
    kept = redflags.stored_rows(unread) if unread else {}
    out["rows"] = sorted(out["rows"] + [kept[s] for s in unread if s in kept],
                         key=lambda r: (-r["summary"]["red"], -r["summary"]["amber"], r["symbol"]))
    out["problems"] = [public_text(x) for x in out["problems"]]
    return ok({**out, "alerts": bool(filings.alert_state(profile["id"]).get("on")), "send_at": filings.SEND_AT})


@app.get("/research/filings/{symbol}")
def filings_company(symbol: str, profile=Depends(current_profile)):
    """One Indian company's filings for the last year (NSE, or BSE for a company listed only there), with red flags
    and the 3-month summary. For everyone: the watchlist view and its alert are the paid part."""
    sym = research_routes.symbol_of(symbol)
    return ok(filing_call(lambda: filings.report(filings_feed, sym)))


@app.get("/research/deals/{symbol}")
def deals_company(symbol: str, profile=Depends(current_profile)):
    """One Indian company's deals and insider trades over the last year, from exchange disclosures: promoters' and
    insiders' trades and pledges, substantial acquisitions, bulk and block deals. Facts as filed."""
    sym = research_routes.symbol_of(symbol)
    try:
        # the last answer at once, read again behind it after an hour (R46-004: 4 to 8 s each time the cache ran out)
        out = swr.get(("deals", sym), lambda: deals.report(filings_feed, sym))
    except SourceError as e:
        inst = _quiet(kite.equity, sym) if kite.ready() else None
        if not inst or inst.get("exchange") == "NSE":
            err(503 if e.busy else 502, "filings_unavailable", str(e))
        # listed only on BSE: the exchange's deal lists have nothing for it, which is an empty answer, not a fault
        out = {"symbol": sym, "days": deals.DEALS_DAYS, "items": [], "count": 0, "problems": [], "flow": None,
               "flow_days": deals.FLOW_DAYS, "source": deals.SOURCE}
    return ok({**out, "flow_text": deals.flow_text(out["flow"]) if out["flow"] else None})


@app.get("/research/surveillance")
def surveillance_lists(profile=Depends(current_profile)):
    """Every Indian stock on an exchange surveillance list now (ASM, GSM, ESM, trade-to-trade, F&O ban, a recent
    price-band change), the words for each flag, and the date of each list. One answer for every badge in the app."""
    return ok(surveillance.view())


@app.post("/admin/surveillance/refresh")
def admin_surveillance_refresh(_=Depends(admin.admin_profile)):
    """Read the surveillance lists now (no alerts are sent from here) and say what each list answered."""
    out = surveillance.refresh(filings_feed)
    surv_job.record(surveillance.ist_now(), out["problems"], len(surveillance.PARTS), changes=len(out["changes"]))
    return {"changes": len(out["changes"]), "problems": [public_text(p) for p in out["problems"]],
            "lists": surveillance.view()["lists"], "job": surv_job.status}


@app.put("/research/filings/alerts")
def filings_alerts(req: ScanAlertReq, profile=Depends(current_profile)):
    if req.on:
        need(profile, "filings", "Filing alerts")
    filings.set_alert(profile["id"], req.on)
    return {"alerts": req.on}


# ---------- results calendar (India and US) ----------
_results_built: set[str] = set()


def results_ready(region: str):
    """Build a region's calendar now when none is stored yet (the first visit after it ships), once per process."""
    if results_calendar.load(region)["at"] or region in _results_built:
        return
    _results_built.add(region)
    try:
        results_job.refresh(region)
    except Exception as e:
        print("results calendar build:", str(e)[:160])


@app.get("/research/results")
def results_page(region: str = "IN", scope: str = "mine", q: str = "", day: str = "", size: str = "", sector: str = "", index: str = "",
                 fo: bool = False, purpose: str = "", on: str = "", sort: str = "cap", desc: bool | None = None, day_rows: int = 0,
                 later: int = Query(results_calendar.LATER_ROWS, ge=0, le=results_calendar.MAX_ROWS), profile=Depends(current_profile)):
    """Results dates this week and next: the user's stocks (watchlist, notebooks, paper sessions) or every company,
    day by day, narrowed by company size (`size`: large, mid, small, micro, comma-separated), `sector`, `index`, `fo` (stocks with
    futures and options), `purpose` (results, or more than results) and `on` (today, tomorrow or a date), and sorted (`sort`).
    `day` opens more of one day of "All companies" (DE-026): its first `day_rows`, or all of it. `later`: how many of the companies announced for
    after next week to give (the Calendar's two and four weeks ask for all of them)."""
    r = research_routes.region_of(region)
    results_ready(r)
    return research_routes.ok(results_calendar.view(
        r, profile["id"], "all" if scope == "all" else "mine", q[:30], day=day[:10] or None, size=[x for x in size.split(",") if x][:4],
        sector=sector[:80], index=index[:20], fo=fo, purpose=purpose[:10], on=on[:10], sort=sort[:10], desc=desc,
        day_rows=max(0, min(day_rows, results_calendar.DAY_MAX)) or None, later_rows=later))


def _symbols_arg(symbols: str, region: str, most: int) -> list[str]:
    return [research_routes.symbol_of(x) for x in dict.fromkeys(x for x in symbols.split(",") if x.strip())][:most]


@app.get("/research/results/moves")
def results_moves(region: str = "IN", symbols: str = Query("", max_length=400), profile=Depends(current_profile)):
    """What each company's price did over its earlier results days (the close after the results day against the close before it),
    from its daily prices, kept once worked out. Up to 12 companies; the prices of 6 are read in one call, the rest on the next."""
    r = research_routes.region_of(region)
    throttle(profile, "results_moves", 90, 60, "That's a lot of reads in a minute. Wait a moment and try again.")
    pending: list[str] = []
    got = results_calendar.moves_for(r, _symbols_arg(symbols, r, 12), pending=pending)
    return research_routes.ok({"moves": got, "pending": list(dict.fromkeys(pending))})


@app.get("/research/results/implied")
def results_implied(symbols: str = Query("", max_length=200), day: str = "", profile=Depends(current_profile)):
    """For stocks with futures and options (India): the move their options price in to the first expiry on or after the results
    day, from the at-the-money straddle. Up to 8 stocks; none without the broker's option prices."""
    throttle(profile, "results_implied", 40, 60, "That's a lot of reads in a minute. Wait a moment and try again.")
    pending: list[str] = []
    got = results_calendar.implied_for(_symbols_arg(symbols, "IN", 8), day[:10] or None, pending=pending)
    # `available`: whether option prices can be read at all now (the broker connected); without them the page hides the column and
    # says so in one line, instead of a dash in every row (LIVE4-002)
    return research_routes.ok({"implied": got, "pending": list(dict.fromkeys(pending)), "available": bool(kite.ready())})


@app.get("/research/results/{region}/{symbol}")
def results_company(region: str, symbol: str, profile=Depends(current_profile)):
    """One company's next results date and its latest one (with the filing, once it's out)."""
    return research_routes.ok(results_calendar.lookup(research_routes.region_of(region), research_routes.symbol_of(symbol)))


@app.put("/research/results/alerts")
def results_alerts(req: ScanAlertReq, profile=Depends(current_profile)):
    results_calendar.set_alerts(profile["id"], req.on)
    return {"alerts": req.on}


@app.post("/admin/results/refresh")
def admin_results_refresh(_=Depends(admin.leader_admin)):
    """Refresh both regions' results calendars now, and say what each feed answered."""
    who = results_calendar.trackers()
    return {region: results_job.refresh(region, who) for region in results_calendar.REGIONS} | {"job": results_job.status}


# ---------- corporate actions (India and US) ----------
_corp_tried: dict[str, float] = {}


def corp_ready(region: str):
    """Build a region's corporate-actions calendar now when none is stored yet: tried again a minute after a feed
    that was busy, so one bad moment doesn't leave the page empty until the next scheduled refresh."""
    if corp_actions.load(region)["at"] or time.time() - _corp_tried.get(region, 0) < 60:
        return
    _corp_tried[region] = time.time()
    try:
        corp_job.refresh(region)
    except Exception as e:
        print("corporate actions build:", str(e)[:160])


@app.get("/research/corp-actions")
def corp_actions_page(region: str = "IN", scope: str = "mine", q: str = "", kind: str = "", size: str = "", sector: str = "", index: str = "",
                      fo: bool = False, on: str = "", sort: str = "date", desc: bool | None = None, part: str = "",
                      offset: int = Query(0, ge=0, le=20000), yield_min: float = Query(0, ge=0, le=100),
                      yield_max: float | None = Query(None, ge=0, le=100), frm: str = Query("", alias="from"), to: str = "", profile=Depends(current_profile)):
    """Dividends, bonus issues, splits, buybacks and rights issues by ex-date: the user's stocks or every company, narrowed by the kind
    of action, company size (`size`: large, mid, small, micro, comma-separated), `sector`, `index`, `fo` (stocks with futures and options)
    and `on` (today, tomorrow or an ex-date) or `from` and `to` (two days), and sorted within each day (`sort`: date, cap, yield, name). site89b: a page of each list
    (corp_actions.PAGE rows); `part` (ahead or recent) with `offset` is the next page of that list, asked for as the reader scrolls."""
    r = research_routes.region_of(region)
    corp_ready(r)
    return research_routes.ok(corp_actions.view(r, profile["id"], "all" if scope == "all" else "mine", q[:30], kind[:20], limit=corp_actions.PAGE,
                                                size=[x for x in size.split(",") if x][:4], sector=sector[:80], index=index[:20], fo=fo, on=on[:10],
                                                sort=sort[:10], desc=desc, part=part[:10], offset=offset, yield_min=yield_min,
                                                yield_max=yield_max, frm=frm[:10], to=to[:10]))


@app.get("/research/corp-actions/{region}/{symbol}/unadjusted")
def corp_actions_unadjusted(region: str, symbol: str, start: str, end: str, profile=Depends(current_profile)):
    """The company's actions in a test window that its prices aren't adjusted for (a demerger), for the backtest page's
    note (R6O-010). Facts as the exchange lists them."""
    r = research_routes.region_of(region)
    if " " in symbol.strip():             # an index ("NIFTY 50") has no corporate actions, and no ticker has a space (R31-021)
        return research_routes.ok({"rows": []})
    s = research_routes.symbol_of(symbol)
    if not (re.fullmatch(r"\d{4}-\d{2}-\d{2}", start or "") and re.fullmatch(r"\d{4}-\d{2}-\d{2}", end or "")):
        err(400, "bad_dates", "Give the start and end as YYYY-MM-DD.")
    return research_routes.ok({"rows": corp_actions.unadjusted(r, s, start, end, corp_job.sources())})


@app.get("/research/corp-actions/{region}/{symbol}")
def corp_actions_company(region: str, symbol: str, whole: bool = False, profile=Depends(current_profile)):
    """One company's corporate actions: those ahead and the last three years'; `whole`: every one the exchange lists (Release 241)."""
    r, s = research_routes.region_of(region), research_routes.symbol_of(symbol)
    return research_routes.ok(corp_actions.company(r, s, corp_job.sources(), whole=whole))


@app.put("/research/corp-actions/alerts")
def corp_actions_alerts(req: ScanAlertReq, profile=Depends(current_profile)):
    corp_actions.set_alerts(profile["id"], req.on)
    return {"alerts": req.on}


@app.post("/admin/corp-actions/refresh")
def admin_corp_actions_refresh(universe: bool = False, _=Depends(admin.leader_admin)):
    """Refresh both regions' corporate-actions calendars now, and say what each feed answered. With `universe`, also
    start the read of the whole US universe in the background (it takes several minutes)."""
    who = results_calendar.trackers()
    out = {region: corp_job.refresh(region, who) for region in corp_actions.REGIONS} | {"job": corp_job.status}
    if universe and not corp_job.universe_running:
        corp_job.start_universe(who)
        out["universe_started"] = True
    return out


# ---------- company deep dive: business, capex and growth (Pro, India) ----------
deep_docs = Docs()


def with_industry(sym: str, p: dict) -> dict:
    """The company page's industry classification, or the exchange's own when the page has none."""
    if p.get("industry_path") or not hasattr(filings_feed, "industry"):
        return p
    try:
        return {**p, "industry_path": filings_feed.industry(sym)}
    except Exception:            # a missing classification only means the general rules
        return p


sec_feed = SEC()
from .intel import sector_metrics as _sector_metrics  # noqa: E402
_sector_metrics.setup(nse=lambda: filings_feed.nse, sec=lambda: sec_feed)   # R23: banks' and insurers' results XBRL, US company facts
REGIONS = ("IN", "US")


def deep_region(region: str) -> str:
    r = (region or "IN").upper()
    if r not in REGIONS:
        err(400, "bad_region", "The full analysis covers Indian (IN) and US companies.")
    return r


def us_price_ratios(p: dict, sym: str) -> dict:
    """Today's quote for a US ticker (share classes and preferred series written the quote screens' way, BRK-B,
    BAC-PL) and the company's ratios from it, set on `p`; the quote is returned ({} without one). A preferred share,
    warrant or unit trades at its own price, not a slice of the company's value, so its price makes no market value,
    P/E or yield; the company's own figures stand."""
    try:
        m = research_hub.yahoo.meta(sec.price_symbol(sym))
    except Exception:                     # no price: the numbers still stand, the ratios that need a price don't
        m = {}
    if sec.non_common(sym):
        p["ratios"] = sec.ratios(p, None)
        p["share_note"] = (f"{sym.upper()} is a preferred share, warrant or unit of the company, not its common stock: "
                           "the figures are the company's, and its price isn't used for market value or P/E.")
    else:
        p.update(us_split_adjusted(p, sym))
        p.update(sec.price_ratios(p, m.get("price"), m.get("high52"), m.get("low52")))
    return m


def us_split_adjusted(p: dict, sym: str) -> dict:
    """`p` with its share count on today's basis after a split the price history lists since the count's date (sec.split_since);
    unchanged when the history can't be read. The same read as the page's dividends (one cached call)."""
    if not p.get("shares_at") or sec.non_common(sym):
        return p
    try:
        splits = research_hub.yahoo.events(sec.price_symbol(sym), 400)["splits"]
    except Exception:
        return p
    return sec.split_since(p, splits, date.today().isoformat())


def deep_base_us(sym: str, years: int = 2) -> dict:
    """A US company from its SEC filings: numbers, industry and filings, with ratios from today's share price."""
    p = sec.with_fx(dict(research_routes.source_call(lambda: sec_feed.company(sym))), usd_per)
    m = us_price_ratios(p, sym)
    # the market trading: the quote is a live price; the valuation stands on the last close, as on the public page (rel1)
    in_session = bool(m.get("price") and m.get("prev_close") and not sec.non_common(sym) and research_hub_market_open("US"))
    if in_session:
        p.update(sec.price_ratios(p, m["prev_close"], m.get("high52"), m.get("low52")))
    try:
        wiki = research_hub.wiki.company(p.get("name") or sym) or {}
        p["about"] = wiki.get("extract") or ""
    except Exception:
        p["about"] = ""
    try:                                  # insiders' own buying and selling (Form 4), for the checklist
        fh = research_hub.finnhub
        p["insider"] = (fh.insider(sym).get("data") or []) if fh and fh.ready() else None
    except Exception:
        p["insider"] = None
    cut = (datetime.now(IST).date() - timedelta(days=366 * years)).isoformat()
    docs = [d for d in p.get("documents") or [] if d["at"][:10] >= cut]
    trend, why = price_status(sym, "US")
    _keep_long_us(sym, p)                 # before the click's reads and its deck: the first deck has its ten years
    _deep_pool.submit(_keep_closes_us, sym)
    # rel225 (24 Dec 2026, 13:33 in New York: "Price, 23 Dec 2026 $466.63", the 24th's price): the ratios' price carries its own day, not the day of
    # the last settled candle, which the day's own close joins only once it settles
    from .intel.company import session_day
    price_day = None if in_session or not m.get("price") else session_day(m.get("at"), "US")
    return {"p": p, "docs": docs, "doc_note": None, "filings": None, "trend": trend, "trend_why": why, "in_session": in_session, "price_day": price_day,
            "quote": {k: m.get(k) for k in ("price", "prev_close", "high", "low", "at")} if m.get("price") else None}


def _keep_long_us(sym: str, p: dict, only_kept: bool = False) -> None:
    """R211: a US company's ten-year statements kept for its deck out of the figures just read (company_engine/figures/us_long), as an Indian
    company's whole read is (_keep_long). `only_kept`: refreshed only where a piece is kept already (a company whose deck was opened), so the
    public pages' builds don't fill the store. A preferred share or warrant is no company of its own. Never raises."""
    try:
        from .company_engine.figures import us_long
        if sec.non_common(sym) or p.get("no_numbers") or only_kept and not us_long.kept(sym):
            return
        try:
            splits = research_hub.yahoo.events(sec.price_symbol(sym), 400)["splits"]       # the read us_split_adjusted just made (cached)
        except Exception:
            splits = []
        us_long.keep(sym, p, splits)
    except Exception as e:
        print("company long: not kept: US", sym, type(e).__name__, str(e)[:100])


def _keep_closes_us(sym: str) -> None:
    """R211: the daily closes of a US company and of the S&P 500 the server already holds, kept for the company's deck as an Indian company's
    and the NIFTY 50's are (_keep_reads); the index is read once a day when the server holds none (upkeep.index_daily). Never raises."""
    try:
        from .company_engine.figures import kept, upkeep
        from .deckkit import market as market_cache
        if not sec.non_common(sym):
            kept.keep_closes("US", sym, market_cache.bars_from_cache(sym, "US"), "the server's daily candles")
        kept.keep_closes("US", market_cache.INDEX["US"][0], market_cache.index_from_cache("US"), "the server's daily candles")
        upkeep.index_daily("US", research_hub.chart)
    except Exception as e:
        print("company kept: not kept: US", sym, type(e).__name__, str(e)[:100])


def research_hub_market_open(region: str) -> bool:
    """Whether the market is trading now (its hours, on a trading day)."""
    from .intel.company import market_open
    try:
        return market_open(region)
    except Exception:
        return False


def usd_per(cur: str) -> float | None:
    """Today's US dollars to one unit of a currency, from the market data source's quote of the pair (or the
    other way round, turned over: pricing.usd_per)."""
    return pricing.usd_per(cur, lambda pair: research_hub.yahoo.meta(pair).get("price"))


def deep_years(years: int) -> int:
    lo, hi = report_card.YEARS
    return max(lo, min(hi, int(years or 2)))


BSE_WAIT = "Documents are not available from BSE right now (it is turning requests away). Try again later."


DEEP_WAIT = 6.0
DEEP_BUSY = ("The company's figures are being read: the source is taking requests slowly just now. This page asks again on its own "
             "in a few seconds, and this company isn't counted until it opens.")

_deep_pool = ThreadPoolExecutor(max_workers=12, thread_name_prefix="deep-dive")   # the deep dive's sources, read side by side


def _keep_long(sym: str, source_sym: str, p: dict) -> None:
    """The company engine's long piece of one whole Screener read (company_engine/figures/keep.py); never raises."""
    try:
        from .company_engine.figures import keep as company_keep
        company_keep.keep("IN", sym, p, research_hub.screener, source_sym)
    except Exception as e:
        print("company long: not kept:", sym, type(e).__name__, str(e)[:100])


def _long_held(region: str, sym: str) -> bool:
    """Whether the company's ten-year statements are kept as today's readers read them (company_engine/figures/keep.current: R218, a piece
    kept before a reader was corrected is read again). Never raises."""
    try:
        from .company_engine import inputs as company_inputs
        from .company_engine.figures import keep as company_keep
        return company_keep.current(company_inputs.long_piece(region, sym))
    except Exception:
        return False


def _keep_reads(sym: str, items, insider, days: int) -> None:
    """cdeck2a (company plan 3.7): what one deep dive already read, kept for the company's deck (company_engine/figures/kept.py): its
    announcements, its insider-trading disclosures (not a list served stale while the exchange was busy) and the month ends of the daily
    candles its price check left in the scan cache. No read of its own; never raises."""
    try:
        from .company_engine.figures import kept
        from .intel import filings as filings_mod
        kept.keep_filings("IN", sym, items, days)
        if insider is not None and not getattr(insider, "stale_at", None):
            kept.keep_trades("IN", sym, list(insider), filings_mod.DEALS_DAYS)
        from .deckkit import market as market_cache
        kept.keep_closes("IN", sym, market_cache.bars_from_cache(sym, "IN"), "the server's daily candles")
        kept.keep_closes("IN", market_cache.INDEX["IN"][0], market_cache.index_from_cache("IN"), "the server's daily candles")
    except Exception as e:
        print("company kept: not kept:", sym, type(e).__name__, str(e)[:100])


def india_lines(sym: str, p: dict) -> dict:
    """Release 236: an Indian company's read, completed one way for every page, theme, deck, workbook and calculator before its figures are worked
    out: its cash and its filed purchases of fixed assets (screener.with_lines), the purchases as last kept when the source is busy."""
    from .company_engine.figures import keep as company_keep
    try:
        p = research_hub.screener.with_lines(p)
    except Exception as e:
        print("company read: breakdowns not read:", sym, type(e).__name__, str(e)[:100])
        p = {**p, "capex_unread": True}
    return company_keep.with_kept_capex("IN", sym, p) if p.get("capex_unread") else p


def deep_base(sym: str, region: str = "IN", years: int = 2, trades: bool = True, page_candles: bool = True) -> dict:
    """Numbers and the list of readable documents for one company (no AI), documents from the last `years` years.
    `trades`: also read its insider-trading disclosures, for the checklist (the market audit leaves them out).
    `page_candles`: with the broker's login ended, the company page's candles give the trend and the last close (price_status_page; the audit, which
    reads every company, waits for the login)."""
    if region == "US":
        return deep_base_us(sym, years)
    code = bse_code(sym)                                  # listed only on BSE: its numbers are under the BSE code
    # the filings, insider trades and prices don't wait for the numbers: they are read alongside them (R5O-025: the
    # sources were read one after another)
    ahead = {"items": _deep_pool.submit(filings_feed.announcements, sym, max(deepdive.DOC_DAYS, 366 * years)),
             "trend": _deep_pool.submit(price_status_page if page_candles else price_status, sym)}
    if trades:
        ahead["insider"] = _deep_pool.submit(lambda: _quiet(lambda: filings_feed.insider_trades(sym)))
    # a person's deep dive waits its turn at the fundamentals source a little longer than a page does (DEEP_WAIT), ahead of the
    # background jobs (net.RateLimit.reserve); still busy, the company's last whole read stands in (Screener.kept), and with none
    # the answer says the page asks again on its own, never a bare error (rel1, CX1 problem 3)
    def read():
        try:
            return with_rate_wait(DEEP_WAIT, lambda: research_hub.screener.company(code or sym))()
        except SourceError as e:
            if getattr(e, "busy", False):
                err(503, "source_busy", DEEP_BUSY)
            raise
    p = with_industry(sym, research_routes.source_call(read))
    p = with_rate_wait(DEEP_WAIT, lambda: india_lines(sym, p))()
    if (p.get("pl") or {}).get("cols"):
        # cdeck1a (company plan 3.4): the whole read kept as the company's long piece (10 years, both bases when the other page is in the
        # source's cache), on this pool so the request never waits on the store; one entry a company, no read of its own
        # R217: kept before the answer the first time (as a US company's is), so the deck or the Excel model this click opened has its ten years
        if _long_held("IN", sym):
            _deep_pool.submit(_keep_long, sym, code or sym, p)
        else:
            _keep_long(sym, code or sym, p)
    try:
        items = ahead["items"].result()
        doc_note, fsum = None, filings.summarise(items)
    except SourceError as e:
        # a company listed only on BSE, and BSE turning this server away: its documents wait, they aren't missing
        note = BSE_WAIT if code and getattr(e, "busy", False) else str(e)
        items, doc_note, fsum = [], public_text(note), None
    insider = ahead["insider"].result() if trades else None
    trend, why = ahead["trend"].result()
    _deep_pool.submit(_keep_reads, sym, None if doc_note else items, insider, max(deepdive.DOC_DAYS, 366 * years))
    cut = (datetime.now(IST) - timedelta(days=366 * years)).strftime("%Y-%m-%dT%H:%M")
    told = None if doc_note else deepdive.meetings(items, cut)
    # four of each kind a year: a deck and a transcript a quarter, so a run of decks can't push the transcripts out
    return {"p": p, "docs": deepdive.documents(items, 4 * max(2, years)), "doc_note": doc_note, "filings": fsum, "trend": trend,
            "trend_why": why, "trades": insider, "told": told}


def price_status(sym: str, market: str = "IN") -> tuple[dict | None, str | None]:
    """(Stage and Supertrend on daily candles, or None; and when None, why): "untraded" (not on the exchange's
    trading list, or no trades in the window: suspended), "new" (under 30 days of prices), "sparse" (an older share that trades on fewer than 30 days), "stale" (no trade for a
    month) or "error" (the price source didn't answer: try again later)."""
    if market == "US":                    # share classes and preferred series are written with a dash for prices: BRK-B, BAC-PL
        sym = sec.price_symbol(sym)
    else:
        # a BSE code of a company NSE lists too is its NSE listing's prices, as its company page shows (DD-003): the audit read
        # BSE:532621's few recent BSE sessions as a share "listed recently", though it traded all year on NSE as MORARJEE-BZ (DATA)
        code = sym.split(":", 1)[1] if sym.upper().startswith("BSE:") else sym
        sym = (_quiet(nse_twin_of, code) or sym) if code.isdigit() and len(code) == 6 else sym
    try:
        ids, _ = universes.resolve(markets, market, [{"symbol": sym}])
    except Exception:
        return None, "error"
    if not ids:
        if market == "US":                # not found, or the price source didn't answer: only the first is a fact
            try:
                research_hub.yahoo.chart(sym, "1d", 30)
            except SourceError as e:
                return None, "error" if e.busy else "untraded"
            except Exception:
                return None, "error"
        return None, "untraded"
    try:
        bars = scan._bars(markets, ids[0])
    except LookupError:
        return None, "untraded"
    except Exception:
        return None, "error"
    if not bars:
        return None, "untraded"
    try:
        last = datetime.fromisoformat(str(bars[-1].get("t"))[:10]).date()
        if (datetime.now(IST).date() - last).days > 31:
            return None, "stale"
    except (TypeError, ValueError):
        pass
    try:
        got = scan.analyse(bars)
    except Exception:
        return None, "error"
    if got:
        return with_session(got, bars, market), None
    if len(bars) >= 30:
        return None, None
    # under 30 candles: a new listing, or an old share that trades on a handful of days a year (the broker's candles
    # skip days without a trade), told apart by how long ago its first candle is: 30 trading days is about six weeks
    try:
        first = datetime.fromisoformat(str(bars[0].get("t"))[:10]).date()
        return None, "new" if (datetime.now(IST).date() - first).days <= 60 else "sparse"
    except (TypeError, ValueError):
        return None, "new"


def price_status_page(sym: str) -> tuple[dict | None, str | None]:
    """price_status of an Indian company; when its candles can't be read (the broker's login ends each morning before the next one), from the
    candles its own page draws. Release 227 (25 Dec 2026, 5 am IST: HDFC Bank's full analysis, value calculator and decks at \u20b9860.00, the
    fundamentals source's whole-rupee price, with no trend, beside \u20b9859.80 at the top of the same page)."""
    trend, why = price_status(sym)
    if trend is not None or why != "error":
        return trend, why
    try:
        bars = research_hub.chart("IN", sym, "1y").get("candles") or []
        got = scan.analyse(bars) if len(bars) >= 30 else None
        if got and (datetime.now(IST).date() - date.fromisoformat(str(got["t"])[:10])).days <= 31:
            return with_session(got, bars, "IN"), None
    except Exception as e:
        print("deep dive: the page's candles not read:", sym, type(e).__name__, str(e)[:100])
    return trend, why


def with_session(trend: dict, bars: list[dict], market: str, now: datetime | None = None) -> dict:
    """The trend, and when its last daily candle is a session still trading (the market open, the candle dated after the latest
    completed session), that candle's price as `live` and the session before it as the close (`close`, `close_t`): a live price is
    never labelled "last close" (rel1, CX1 problem 9: the AAPL deep dive said "Last close as of 16 Nov" at an intraday price, P/E 39.2,
    while the public page said 13 Nov close, P/E 39.7)."""
    from . import last_session
    try:
        done = last_session.latest_day(market, now)
    except Exception:
        return trend
    day = str((bars[-1] if bars else {}).get("t") or "")[:10]
    if not day or day <= done or len(bars) < 2:
        return trend
    prev = bars[-2]
    return {**trend, "live": {"price": bars[-1].get("c"), "day": day}, "close": prev.get("c"), "close_t": prev.get("t")}


def price_trend(sym: str, market: str = "IN") -> dict | None:
    """Stage and Supertrend on daily candles, or None when prices aren't available."""
    return price_status(sym, market)[0]


def glance_trend(sym: str, market: str = "IN") -> dict | None:
    """At a glance's trend: Supertrend from the scans' candles, and the Stage worked out exactly as the company page's
    price trend does it, from the same year of daily candles (DD-071: "–" for ITC and TCS, whose pages showed a Stage,
    and "In Stage 2: 0" that couldn't be trusted). With the broker offline the scans' candles can't be read, and the
    company page's candles stand in for both."""
    from .intel import key_facts
    trend = price_trend(sym, market)
    try:
        bars = research_hub.chart(market, sym, "1y").get("candles") or []
    except Exception:
        bars = []
    if trend is None and len(bars) >= 30:
        trend = _quiet(scan.analyse, bars)
    if trend is not None and bars:
        st = key_facts.stage_now(key_facts.closes_of(bars))
        s2 = st == 2 and trend.get("st_up")             # the signal follows the Stage shown
        trend = {**trend, "stage": st, "signal": ("fresh" if (trend.get("st_days") or 99) <= scan.FRESH else "st_s2") if s2 else "stage2" if st == 2 else None}
    return trend


def candle_day(t) -> str | None:
    """A daily candle's time as its day ("2026-10-08"): the candle is stamped at midnight, so the page said "Last
    close as of 8 Oct 2026, 00:00 IST" (R5O-025). A time within the day stays as it is."""
    s = str(t or "")
    if not s:
        return None
    return s[:10] if len(s) <= 10 or s[11:19] in ("00:00:00", "") else s


def pre_issue_cap(snap: dict, p: dict, listed_on: str | None) -> dict:
    """A share that listed after its latest balance sheet: the source's own market value, on the shares in issue now, not the
    balance sheet's older share count (which lacks the shares issued in the IPO). The company page does this (DD-011); the
    deep dive and the public page counted the old shares, 4% low (LIVE1C-019: Paras Healthcare 7,410 against 7,719 cr)."""
    if not listed_on:
        return snap
    from .intel.company import balance_before, num as _num
    cap = _num((p.get("ratios") or {}).get("Market Cap"))
    return {**snap, "market_cap_cr": cap} if cap and balance_before(p, listed_on) else snap


def close_price(trend: dict | None):
    """The last close a page's valuation stands on: the session before one still trading, else the last candle's."""
    t = trend or {}
    return t.get("close") if t.get("live") else t.get("price")


def close_day(trend: dict | None) -> str | None:
    """The day of that close, for "Last close as of …"."""
    t = trend or {}
    return candle_day(t.get("close_t") if t.get("live") else t.get("t"))


def deep_live_price(base: dict) -> dict | None:
    """{"price", "at"} while the company's market is trading: the quote's own price and time when there is one (a US
    company's), else the live candle's price and when it was read."""
    t = base.get("trend") or {}
    q = base.get("quote") or {}
    if base.get("in_session") and q.get("price"):
        return {"price": q["price"], "at": q.get("at")}
    if t.get("live") and t["live"].get("price"):
        return {"price": t["live"]["price"], "at": datetime.now(timezone.utc).isoformat(timespec="minutes")}
    return None


def deep_view(sym: str, base: dict) -> dict:
    p = base["p"]
    us = p.get("region") == "US"
    key = f"US:{sym}" if us else sym          # stored AI reads: Indian symbols keep their old keys
    reads, card = deepdive.stored(key), report_card.stored(key)
    if reads and reads.get("problems"):          # stored before R96 could still carry web addresses and raw errors
        reads = {**reads, "problems": deepdive.customer_problems(reads["problems"])}
    nums = deepdive.numbers(p)
    if isinstance((reads or {}).get("business"), dict) and (head := deepdive.share_head(reads["business"], bool(nums.get("bank")))):
        reads = {**reads, "business": {**reads["business"], "share_head": head}}
    if isinstance((reads or {}).get("business"), dict) and reads["business"].get("measures"):
        reads = {**reads, "business": {**reads["business"], "measures": deepdive.against_filed(reads["business"]["measures"], nums)}}
    card_view = report_card.view(card, nums)
    listed_on = None
    if not us:
        try:
            listed_on = (stock_page_store.peek("IN", sym) or {}).get("range_since")      # the public page's own listing day (LIVE2-025)
        except Exception:
            listed_on = None
    snap = screener_summary(p, listed_on)
    if not us:      # at the last close, as on the company page (the source's own ratios are at its once-a-day price)
        # a share listed in the last weeks (its candles are too few to scan): the source's value on the shares in issue now, not the old balance sheet's
        snap = pre_issue_cap(snap, p, (datetime.now(IST).date() - timedelta(days=60)).isoformat() if base.get("trend_why") == "new" else None)
        snap = at_live_price(snap, close_price(base.get("trend")), sym, p.get("fetched_at"))
        # the public page's market value check: a failed value is blank here too, with the P/E, the deck's tile, the
        # valuation and the P/E worked out from it (R10C-001)
        snap = stock_pages.india_snap_checked(snap, p)
    # the yield as the public page works it out (ex-dated dividends of the year to the last close): the source's own
    # figure never stays, so a missing list is n/a here as there, not the source's 0.00%
    as_of = candle_day((base.get("trend") or {}).get("t")) or datetime.now(IST).date().isoformat()
    try:
        dy = (us_page_dividends(sym, snap.get("price"), as_of) if us
              else page_dividends("IN", sym, snap.get("price"), as_of, {"sym": sym, "bse": None}))
    except Exception:
        dy = {}
    snap = {**snap, "div_yield": dy.get("div_yield"), "div_apart": dividends.apart_words({**dy, "currency": "USD" if us else "INR"}) or None, "div_parted": dividends.parted_words(dy) or None}
    return {"symbol": sym, "region": "US" if us else "IN", "currency": "USD" if us else "INR", "source_url": p.get("url"),
            "reporting_currency": p.get("currency") or ("USD" if us else "INR"),
            "name": (stock_pages.proper_name(p.get("name"), sym) if us else p.get("name")) or sym, "about": (p.get("about") or "")[:1200], "numbers": nums,
            "snapshot": {**{k: snap.get(k) for k in ("market_cap_cr", "price", "pe", "pe_why", "pb", "roce", "roe", "debt_equity", "div_yield", "div_apart", "div_parted")},
                         "cap_note": stock_pages.CAP_UNAVAILABLE if snap.get("cap_problem") else None},
            "industry_measures": industry.measures(p, sym),
            "valuation": industry.valuation(p, snap, industry.classify(p, nums, sym)["group"], industry.measures(p, sym)["key"]),
            "documents": base["docs"], "doc_note": base["doc_note"], "reads": reads, "reads_stale": not deepdive.current(reads, base["docs"]),
            "reads_stale_why": ("Results were filed on " + deepdive.newer_results(reads, base["docs"]) + " after this read was made: read again for them.")
                               if deepdive.newer_results(reads, base["docs"]) else None,
            "card": card_view, "card_stale": not deepdive.current(card, base["docs"]), "trend": base["trend"], "filings": base["filings"],
            "checklist": checklist.evaluate(p, nums, base["filings"], base["trend"], card_view, None if us else sym, base.get("trades")),
            "ai": True, "report_card": True, "as_of": datetime.now(timezone.utc).isoformat(timespec="minutes"),
            "numbers_at": p.get("fetched_at"), "price_at": base.get("price_day") or close_day(base["trend"]),
            # a session still trading: its price, labelled live with the time it was read; the figures above stay on the close
            "live": deep_live_price(base),
            # the latest read couldn't be had (the source busy): these are the company's last whole read, from numbers_at
            "figures_kept": bool(p.get("kept_busy")),
            "calls": sum(d["kind"] == ("earnings_release" if us else "transcript") for d in base["docs"])}


def company_hosts(p: dict) -> tuple[str, ...]:
    """The company's own website, where exchange filings often point for the full transcript or presentation."""
    from .docs import site_domain
    d = site_domain(p.get("website"))
    return (d,) if d else ()


def deep_ai_slot(profile):
    """The deep dive's AI reads count against the same daily cap as the research pages' (none for admins and Pro);
    held while the read is written, and the usage recorded inside the block."""
    return research_routes.read_slot(profile, research_routes.ai_cap(profile))


DEEP_KINDS = {"deepdive": ("deepdives_per_month", deepdives_limit), "deck": ("decks_per_month", decks_limit)}


def deep_used(profile, kind: str) -> int:
    """Companies opened in the deep dive (kind "deepdive") or decks made ("deck") this month."""
    return db.count_usage(profile["id"], kind, month_start_iso())


def use_deep(profile, kind: str, sym: str, region: str) -> None:
    """Count a company against the plan's monthly deep dives or decks. Only the first time in a month counts: opening
    the same company again (or its deck in the other format) is free. Stops with an upgrade message at the limit."""
    if mark := check_deep(profile, kind, sym, region):
        db.add_usage(profile["id"], kind)
        db.add_usage(profile["id"], mark)


def check_deep(profile, kind: str, sym: str, region: str, mark: str | None = None) -> str | None:
    """use_deep's check alone: the usage mark to record, None when this company already counted this month. `mark`: what is counted
    when it isn't a company (a theme's deck, "deck:theme:IN:india-defence": EXPORT), from the same monthly decks."""
    if mark is None and deck_pass.active_until(profile["id"], region, sym):
        return None                        # follow211: this company was bought: its deep dive and its deck open, and count against nothing
    key, limit_of = DEEP_KINDS[kind]
    mark, since = mark or f"{kind}:{region}:{sym}", month_start_iso()
    if db.count_usage(profile["id"], mark, since):
        return None
    limit = limit_of(profile)              # a profile: a Free account in the grace keeps its old count (plans._limit)
    if limit == 0:
        # FREE-TIER: none on the plan: said as "Slide decks are on Basic: 5 a month.", never "You've made 0 decks this month"
        upgrade(not_on_plan(profile["_plan"], key, "Slide decks" if kind == "deck" else "Company analyses",
                            after="The sample deck on the Plans page shows what one holds." if kind == "deck" else ""), f"{kind}_limit")
    if limit is not None and deep_used(profile, kind) >= limit:
        # the one lock wording, with when the count starts again (DP2-022, DP1-018)
        if kind == "deepdive":
            upgrade(plan_limit_message(profile["_plan"], key, f"You've opened {limit} compan{'y' if limit == 1 else 'ies'} in full this month",
                                       "company analyses", monthly=True, after="Companies you've already opened this month still open."), "deepdive_limit")
        # a deck is a company's or a theme's: its PDF and its PowerPoint count as one, so those still download (DP1-026); a company's and
        # a theme's decks share the month's count (EXPORT)
        # price102: Free's one deck is a theme's PDF (plans.DECK_RULES), so its words name no PowerPoint
        pdf_only = "pptx" not in deck_rules(profile)["formats"]
        upgrade(plan_limit_message(profile["_plan"], key, f"You've made {limit} slide deck{'' if limit == 1 else 's'} this month", "decks", monthly=True,
                                   after="The theme deck you've already made this month still downloads." if pdf_only else
                                         "A company's or a theme's PDF and PowerPoint count as one deck, so a deck you've already made this "
                                         "month still downloads in either format."), "deck_limit")
    return mark


def deep_symbol(symbol: str, region: str) -> str:
    if region != "IN":
        from .us_ticker import canon_us        # one stored read for BRK.B and BRK-B (R13-001)
        return canon_us(re.sub(r"[^A-Z0-9.\-]", "", symbol.upper())[:12])
    s = research_routes.symbol_of(symbol)
    # a BSE code and the company's BSE symbol are the same page (and share its stored reads)
    return bse_symbol(s) if s.isdigit() and len(s) == 6 else s


@app.get("/research/deep/{symbol}")
def deep_dive(symbol: str, region: str = "IN", profile=Depends(current_profile)):
    """Growth, margins, capex and cash flow from the reported numbers, plus any stored read of the company's documents.
    India from the company pages and NSE filings; the US from the SEC's filings."""
    region = deep_region(region)
    sym = deep_symbol(symbol, region)
    base = deep_base(sym, region)          # an unknown company stops here, before it's counted
    use_deep(profile, "deepdive", sym, region)
    out = ok(deep_view(sym, base))
    try:
        first_steps.mark(profile["id"], "deepdive")
    except Exception as e:
        print("first steps:", str(e)[:120])
    invite_rewards.safe_touch(profile, "deepdive")
    return out


@app.get("/research/deep/{symbol}/dcf")
def deep_dive_dcf(symbol: str, region: str = "IN", profile=Depends(current_profile)):
    """R211: the filed figures the company page's discounted cash flow calculator starts from (dcf_inputs.py); every assumption is the reader's.
    Any signed-in plan, and not counted as a deep dive: it holds no analysis, only figures the public page shows."""
    from . import dcf_inputs
    region = deep_region(region)
    sym = deep_symbol(symbol, region)
    base = deep_base(sym, region, trades=False)
    return ok(dcf_inputs.inputs(base["p"], deep_view(sym, base)))


@app.post("/research/deep/{symbol}/read")
def deep_dive_read(symbol: str, refresh: bool = False, region: str = "IN", years: int = 2, profile=Depends(current_profile)):
    """Read the company's own documents with AI: business model, capex and growth plans. India: the latest investor
    presentation and call transcripts. US: the latest 10-K and earnings releases."""
    region = deep_region(region)
    sym = deep_symbol(symbol, region)
    key = f"US:{sym}" if region == "US" else sym
    years = deep_years(years)
    base = deep_base(sym, region, years)
    use_deep(profile, "deepdive", sym, region)
    have = deepdive.stored(key)
    if deepdive.current(have, base["docs"]) and not refresh:      # a read made before newer results were filed is read again on request (ai117, 022)
        return ok(deep_view(sym, base))
    if not base["docs"] and not base["p"].get("about"):
        err(404, "no_documents", f"No annual report or earnings release was found for this company in the last {years} years." if region == "US"
            else f"No investor presentation or call transcript was found for this company in the last {years} years.")
    p = base["p"]
    with deep_ai_slot(profile):
        try:
            if region == "US":
                reads = deepdive.read_us(sym, p.get("name") or sym, p.get("about") or "", base["docs"], sec_feed, (_gemini, _anthropic),
                                         industry.measures(p, sym), years=years)
            else:
                reads = deepdive.read(sym, p.get("name") or sym, p.get("about") or "", base["docs"], deep_docs, (_gemini, _anthropic),
                                      industry.measures(p, sym), company_hosts(p), years=years)
        except AIBusy as e:
            err(503, "ai_busy", str(e))
        except AIError as e:
            err(422, "ai_failed", str(e))
        reads["problems"] = [public_text(x) for x in deepdive.customer_problems(reads["problems"])]
        reads["years"] = years
        deepdive.store(key, reads)
        db.add_usage(profile["id"], "research_ai")
    return ok(deep_view(sym, base))


_investor_pool = ThreadPoolExecutor(max_workers=4)


@app.get("/research/investor")
def investor_home(region: str = "IN", profile=Depends(current_profile)):
    """Every watchlist company in one market (India or US): trend, sector rotation, red flags (India), checklist and
    report card on one page."""
    heavy_read_throttle(profile)
    need(profile, "investor_home", "Watchlist at a glance")
    region = "US" if region.upper() == "US" else "IN"
    us = region == "US"
    listed = filings.watchlist_symbols(profile["id"], region)
    syms = listed[:investor.MAX]
    if not syms:
        return ok({"rows": [], "as_of": None, "region": region, "total": 0})
    try:
        rot = rotation.run(markets, region, "sectors", None, "weekly", 4)
        quad = {r["symbol"]: {"symbol": r["symbol"], "name": r["name"], "quadrant": r["quadrant"]} for r in rot["rows"]}
    except Exception:
        quad = {}
    # one price source with the List tab: the same quotes call, each with the time of its last trade
    quotes = _quiet(research_hub.page_quotes, region, syms) or {}

    def one(sym):
        problem, key = None, f"US:{sym}" if us else sym
        try:
            p = deep_base_us(sym)["p"] if us else india_lines(sym, with_industry(sym, research_hub.screener.company(bse_code(sym) or sym)))
        except Exception as e:
            # our own error's sentence, never its code and wrapping ("502: {'code': …" stood on the card), and never cut inside a word
            d = getattr(e, "detail", None)
            p, problem = None, textwrap.shorten(public_text(str((d.get("message") if isinstance(d, dict) else d) or e)), 160, placeholder="…")
        fsum = None
        if not us:                        # exchange filings are Indian; US companies have no red-flag feed here
            try:
                fsum = filings.summarise(filings_feed.announcements(sym))
            except Exception:
                fsum = None
        trend = glance_trend(sym, region)
        nums = deepdive.numbers(p) if p else None
        card = report_card.view(report_card.stored(key), nums) if nums else None
        trades = None if us else _quiet(lambda: filings_feed.insider_trades(sym))
        checks = checklist.evaluate(p, nums, fsum, trend, card, None if us else sym, trades) if p else None
        sec = investor.sector_of(region, sym)
        sector = quad.get(sec) or ({"symbol": sec, "name": rotation._label(region, sec, None), "quadrant": None} if sec else None)
        out = investor.row(sym, (p or {}).get("name"), trend, sector, fsum, checks, card, deepdive.stored(key) is not None, problem,
                           quotes.get(sym))
        if p is None and not (quotes.get(sym) or {}).get("price") and _quiet(known_instrument, region, sym) is False:
            # saved before the watchlist checked symbols: said so, never counted or offered a deep dive (DD-070)
            out = {**out, "unknown": True, "problem": "not a listed company or fund StratLab knows. Remove it from your watchlist."}
        return out

    rows = list(_investor_pool.map(one, syms))
    # `total`: every watchlist company in this market; the page checks the first MAX and says "Showing 20 of N"
    return ok({"rows": rows, "region": region, "total": len(listed), "as_of": datetime.now(IST).isoformat(timespec="minutes")})


# ---------- My Holdings: the user's own stocks, from their broker's export (everyone; paid plans keep more) ----------
ISIN_KEY = "isin:nse"            # the exchange's ISINs, saved once a day: {"day", "map": {isin: [symbol, name]}}
_isin: dict = {"day": None, "map": {}, "tried": 0.0}
HOLDINGS_FACTS = 40              # stocks checked for trend and filings, largest first
SECTOR_WAIT = 12.0               # seconds a save waits for the exchange's sector names; the rest use the sector index
_holdings_pool = ThreadPoolExecutor(max_workers=6)


def isin_list() -> dict[str, list]:
    """ISIN -> [NSE symbol, company name] from the exchange's list of companies: fetched once a day, with the last
    good list kept for when the exchange turns us away."""
    day = datetime.now(IST).date().isoformat()
    if _isin["day"] == day:
        return _isin["map"]
    if not _isin["map"]:
        try:
            saved = json.loads(db.get_setting(ISIN_KEY) or "{}")
            _isin["map"] = saved.get("map") or {}
            _isin["day"] = saved.get("day") if saved.get("day") == day else None
        except (ValueError, TypeError, AttributeError):
            pass
    if _isin["day"] != day and time.time() - _isin["tried"] > 3600:
        _isin["tried"] = time.time()
        try:
            got = {c["isin"]: [c["symbol"], c["name"]] for c in filings_feed.all_equities() if c.get("isin")}
            if len(got) >= 100:
                _isin.update(day=day, map=got)
                db.set_setting(ISIN_KEY, json.dumps({"day": day, "map": got}))
        except Exception as e:                  # the saved list, or none: symbols and names still match
            print("ISIN list unavailable:", e)
    return _isin["map"]


def _isin_symbol(isin: str) -> str | None:
    """The NSE symbol of an ISIN, from the exchange's list (feat207mf)."""
    got = isin_list().get(isin or "")
    return got[0] if isinstance(got, list) and got else None


_SYM_ISIN: dict = {"src": None, "map": {}}


def _symbol_isin(symbol: str) -> str | None:
    """The ISIN of an NSE symbol, from the exchange's list, inverted once per list (feat207mf)."""
    src = isin_list()
    if _SYM_ISIN["src"] is not src:
        _SYM_ISIN.update(src=src, map={v[0]: k for k, v in src.items() if isinstance(v, list) and v})
    return _SYM_ISIN["map"].get((symbol or "").upper())


mf_routes.setup(lambda s: _quiet(_symbol_isin, s), lambda i: _quiet(_isin_symbol, i))


def _quiet(fn, *a):
    try:
        return fn(*a)
    except Exception:
        return None


def holdings_matcher() -> holdings.Matcher:
    isins = isin_list()
    listed = {v[0]: v[1] for v in isins.values() if isinstance(v, list) and len(v) == 2}
    return holdings.Matcher(lambda s: _quiet(kite.equity, s), lambda n: _quiet(kite.equity_by_name, n),
                            lambda c: (isins.get(c) or [None])[0], listed, kite.ready())


BSE_TWINS = "bse:twins"            # {NSE symbol: BSE scrip code} of the companies on both exchanges, saved once a day (DD-003)
_twins: dict = {"day": None, "map": {}}


def bse_twins() -> dict[str, str]:
    """{NSE symbol: its BSE code} for the companies listed on both exchanges: from the day's full BSE list while the
    broker is online (saved once a day), else the last saved list, so a BSE code typed for an NSE company (500325)
    finds it with the broker offline too."""
    day = datetime.now(IST).date().isoformat()
    if _twins["day"] == day and _twins["map"]:
        return _twins["map"]
    raw = None
    if kite.ready():
        try:
            nse = kite.equities()                     # reads the day's lists, the full BSE one with them
            raw = kite.instruments_cached("BSE")
        except Exception:
            raw = None
    if raw:
        got = bse_twin_codes(raw, nse)
        if got:
            _twins.update(day=day, map=got)
            try:
                db.set_setting(BSE_TWINS, json.dumps({"day": day, "map": got}))
            except Exception as e:                    # kept in memory; saved again tomorrow
                print("BSE twin codes not saved:", e)
            return got
    if not _twins["map"]:
        try:
            _twins["map"] = (json.loads(db.get_setting(BSE_TWINS) or "{}") or {}).get("map") or {}
        except (ValueError, TypeError, AttributeError):
            pass
    return _twins["map"]


def nse_twin_of(code: str) -> str | None:
    """The NSE symbol of the company whose BSE listing has this scrip code (500325 -> RELIANCE), or None: a BSE-only
    company, or a code nobody lists (DD-003)."""
    c = str(code or "").strip()
    if not (c.isdigit() and len(c) == 6):
        return None
    return next((s for s, v in bse_twins().items() if v == c), None)


def _etf_list() -> dict[str, dict]:
    """The exchange's ETF list as stored ({symbol: {name, isin, ...}}), empty when none is."""
    return (_quiet(etf_nav.load_live) or {}).get("rows") or {}


def _india_suggestions() -> list[dict]:
    # with every listed ETF the broker's list may leave out, so the alert form's search finds NIFTYBEES (DP2-021)
    rows = suggest.india_rows(kite.equities(), _isin["map"], _quiet(bse_twins)) if kite.ready() else []
    return suggest.with_etfs(rows, _etf_list()) if rows else []


def _india_listed() -> dict[str, dict]:
    """The stored list of Indian companies, named from the exchange's list where the stored one has no name, each NSE
    company with its BSE listing's code where one is known (DD-003), and the exchange's ETFs (DP2-021: the search found no
    ETF while the broker's list was offline)."""
    names = {v[0]: v[1] for v in isin_list().values() if isinstance(v, list) and len(v) == 2}
    twins = _quiet(bse_twins) or {}
    out = {s: {**v, "name": v.get("name") or names.get(s), **({"twin": twins[s]} if not v.get("bse") and s in twins else {})}
           for s, v in stock_pages.companies("IN").items()}
    for s, v in _etf_list().items():
        out.setdefault(s.upper(), {"name": (v or {}).get("name") or s, "sym": s.upper(), "bse": None})
    return out


suggester = suggest.Suggester({"IN": _india_suggestions, "US": lambda: suggest.us_rows(_sec_companies())},
                              {"IN": _india_listed, "US": lambda: stock_pages.companies("US")})


# search by name everywhere: the broker's list with the exchange's full names and ISINs (as far as they're read; the
# morning warm-up reads them), and the company boxes' own lists for the research search's US side
KiteService.names_fn = staticmethod(lambda: _isin["map"])
Research.local_search = staticmethod(lambda q, region: suggester.search_ranked(q, region, 10))
Research.nse_twin = staticmethod(lambda code: _quiet(nse_twin_of, code))     # 500325 opens RELIANCE (DD-003)
Research.renamed_in = staticmethod(lambda sym: _quiet(stock_pages.renamed_to, "IN", sym))     # an old symbol opens the company under its new one
Research.kept_facts = staticmethod(lambda r, s: _quiet(stock_page_store.peek, r, s))    # a busy fundamentals source: the stored figures (LIVE4-004)


@app.get("/suggest/companies")
def suggest_companies(q: str = Query("", max_length=40), market: str | None = Query(None, max_length=4),
                      ranked: bool = Query(False), profile=Depends(current_profile)):
    """Up to 8 listed companies for what's typed (India, the US or both): the exact symbol first, then symbols
    starting with it, then names. Each has the identifier to save (`id`: NSE symbol, BSE code or US ticker).
    `ranked`: each row also says how well it matched (`match`, name_search's group, 0 best), so the search box can put
    a company it is sure of above its other answers (DI-002); the list works without the live feed (DI-001)."""
    m = (market or "").upper()
    mk = m if m in suggest.MARKETS else None
    if ranked:
        return ok({"rows": [{**suggest.shown(r), "match": r["match"]} for r in suggester.search_ranked(q[:40], mk)]})
    return ok({"rows": suggester.search(q[:40], mk)})


def _us_find(sym: str) -> dict | None:
    """A US company's common shares by ticker: from the list of companies, else any ticker the US prices know."""
    hit = suggester.find(sym, "US")
    if hit:
        return hit
    new = _quiet(stock_pages.renamed_to, "US", sym)       # data100: a renamed ticker (PSKY) is its company's now (SKYD)
    hit = suggester.find(new, "US") if new else None
    if hit:
        return hit
    if not suggest.us_common(sym, set()):
        return None
    q = _quiet(research_hub.quotes, "US", [sym]) or {}
    return {"symbol": sym, "name": sym} if (q.get(sym) or {}).get("price") else None


def known_instrument(region: str, sym: str) -> bool | None:
    """Whether a symbol is a listed company or fund StratLab knows, for the watchlist (DD-070: "ZZZZQQ" typed and Enter
    pressed was saved, counted and offered a deep dive): India from the broker's list (any series, BSE-only by code or
    symbol, a BSE code of an NSE company), else the stored lists; the US from the list of companies, else a price for
    it. None when no list could be read to tell."""
    s = (sym or "").strip().upper()
    if region == "US":
        return True if _quiet(_us_find, s) else None if not _quiet(suggester.rows, "US") else False
    if kite.ready():
        try:
            if kite.equity(s) or nse_twin_of(s):
                return True
        except Exception:
            pass
    if suggester.find(s, "IN") or stock_pages.find("IN", s) or nse_twin_of(s):
        return True
    if not kite.ready() and ((_quiet(research_hub.quotes, "IN", [s]) or {}).get(s) or {}).get("price"):
        return True                       # the broker offline: a fund or company the stored lists don't hold, priced elsewhere
    return False if (kite.ready() or suggester.rows("IN")) else None


research_routes.known_symbol = known_instrument


def with_sectors(items: list[dict], known: dict[str, str] | None = None) -> list[dict]:
    """Each holding with its broad sector: the exchange's own, or its sector index's when the exchange is slow. A US
    stock's is its sector fund's, when it's in one."""
    known = known or {}

    def path(i):
        return [] if i["exchange"] != "NSE" else filings_feed.industry(i["symbol"])
    todo = {i["symbol"]: _holdings_pool.submit(path, i) for i in holdings.indian(items) if not known.get(i["symbol"])}
    if todo:
        wait_all(list(todo.values()), timeout=SECTOR_WAIT)
    out = []
    for i in items:
        if holdings.market_of(i) == "US":
            out.append({**i, "sector": holdings.us_sector(investor.sector_of("US", i["symbol"]))})
            continue
        f = todo.get(i["symbol"])
        got = f.result() if f is not None and f.done() and not f.exception() else None
        out.append({**i, "sector": known.get(i["symbol"]) or holdings.sector_label(investor.sector_of("IN", i["symbol"]), got)})
    return _screen_sectors(out)


connect_routes.setup(throttle)
connect_sync.setup(holdings_matcher, _us_find, with_sectors)
connect_redact.install()
connect_job = connect_jobs.Job()


def usd_inr() -> float | None:
    """Rupees a dollar: the day's stored rate, else read now; None when neither is there."""
    return usd_inr_read()[0]


def usd_inr_read() -> tuple[float | None, str | None]:
    """(rupees a dollar, when that rate was read): the stored rate with its own time of reading (an old one kept while
    a day's read failed keeps its old time), else one read now."""
    got = pricing.rates().get("USD")
    if got:
        return float(got), pricing.rate_at("USD")
    got = _quiet(fx_rate, "USD")
    return (float(got), datetime.now(timezone.utc).isoformat(timespec="minutes")) if got else (None, None)


_PRICED: dict[tuple, tuple[float, dict]] = {}       # (user, symbols) -> (when read, the prices read)
_PRICED_LOCK = threading.Lock()
PRICED_FOR = 20.0                                   # seconds one reading of a person's prices is shared by every page


def _prices_at(quotes: list[dict], india: bool = False) -> str:
    """When some prices are from: the latest trade among the quotes (the exchange's own stamp), else the moment they were read.
    `india`: Indian stocks, whose last trades after the bell (the closing session, up to 15:59) are the 15:30 close's price, so
    the stamp stops at the close (LIVE1B-008: "Prices as of 15:59 IST" for an India-only list)."""
    now = datetime.now(timezone.utc)
    kept = [str(q["at"]) for q in quotes if q.get("kept") and q.get("at")]
    # Release 242: a price kept from before (its source not answering) dates the list by the oldest of them, never by the fresh ones beside it
    t = datetime.fromisoformat(min(kept).replace("Z", "+00:00")) if kept else holdings.latest_trade(quotes, now) or now
    return (holdings.at_close(t) if india else t).isoformat(timespec="minutes")


CLOSE_LOOKBACK = 10                # days searched back for the exchange's stored closes
FILE_CLOSE_DAYS = 10               # a close from a holdings file is used for this many days after its session


def _close_at(day: str) -> str:
    return f"{day}T15:30:00+05:30"


def stored_closes(now: datetime | None = None) -> tuple[str | None, dict, dict]:
    """(the day, its closes, the session before it's closes) from the exchange's official closes as stored (the cash
    bhavcopy of each evening, official_close): the latest stored session on or before the market's latest completed one."""
    try:
        latest = date.fromisoformat(last_session.latest_day("IN", now))
    except Exception:
        return None, {}, {}
    d = latest
    for n in range(CLOSE_LOOKBACK):
        if trading_calendar.is_trading_day("IN", d):
            got = (official_close.closes(d, now) if n == 0 else None) or official_close.stored(d)
            if got:
                prev = last_session.on_or_before("IN", d - timedelta(days=1))
                return d.isoformat(), got, official_close.stored(prev) or {}
        d -= timedelta(days=1)
    return None, {}, {}


def close_quotes(items: list[dict], now: datetime | None = None) -> dict[str, dict]:
    """Quotes for Indian holdings while the broker's live prices are off (DP2-001, DG-002: every holding showed "no
    price today" and the page was at cost on a Saturday, while Friday's close was on the alert form and the ETF badge):
    the exchange's stored close of the latest session, with its change on the session before; else the close a broker's
    file carried (Zerodha Console's "Previous Closing Price"), within FILE_CLOSE_DAYS of its session, with no change.
    `from` says which ("close" or "file")."""
    day, got, prev = stored_closes(now)
    ref = day or _quiet(last_session.latest_day, "IN", now)
    out = {}
    for i in items:
        s = i["symbol"]
        c = got.get(s)
        if c:
            p = prev.get(s)
            out[s] = {"price": c, "change": round(c - p, 2) if p else None, "change_pct": round((c / p - 1) * 100, 2) if p else None,
                      "at": _close_at(day), "change_day": day, "from": "close"}
            continue
        fd = str(i.get("file_close_day") or "")[:10]
        try:
            fresh = bool(fd and ref) and (date.fromisoformat(ref) - date.fromisoformat(fd)).days <= FILE_CLOSE_DAYS
        except ValueError:
            fresh = False
        if i.get("file_close") and fresh:
            out[s] = {"price": float(i["file_close"]), "change": None, "change_pct": None, "at": _close_at(fd), "change_day": fd, "from": "file"}
    return out


def _read_prices(ind: list[dict], us: list[str]) -> dict:
    """The prices behind a holdings view, read once: the quotes, the US quotes, the dollar rate, and the time of the
    latest trade among them (the exchange's own stamp, never the moment of asking). Indian holdings the live prices
    don't cover (the broker logged out, a weekend) are at their last close (close_quotes)."""
    quotes, live = {}, bool(ind) and kite.ready()
    if live:
        try:
            # shared with every other person's page for a few seconds (LIVE-1): My space, Holdings and Money read these each minute
            quotes = quote_share.read(kite, [i["symbol"] for i in ind])
        except Exception:
            live = False
    todo = [i for i in ind if not (quotes.get(i["symbol"]) or {}).get("price")]
    closed = (_quiet(close_quotes, todo) or {}) if todo else {}
    quotes = {**quotes, **closed}
    us_quotes = {}
    for n in range(0, len(us), 24):          # the US prices are read 24 at a time
        us_quotes.update({k: v for k, v in (_quiet(research_hub.page_quotes, "US", us[n:n + 24]) or {}).items() if v})
    rate, rate_at = usd_inr_read() if us else (None, None)
    by = {k: sum(q.get("from") == k for q in closed.values()) for k in ("close", "file")}
    in_q, us_q = [q for q in quotes.values() if q], [q for q in us_quotes.values() if q]
    return {"quotes": quotes, "live": live, "us_quotes": us_quotes, "rate": rate, "rate_at": rate_at,
            "closes": {"day": max((q["change_day"] for q in closed.values()), default=None), **by} if closed else None,
            # one stamp for each market: the India close and the US close are different moments (LIVE1B-008)
            "prices_at": (_prices_at(in_q, True) if in_q else _prices_at(us_q)) if live or us_quotes or closed else None,
            "us_prices_at": _prices_at(us_q) if in_q and us_q else None}


def _etf_named(items: list[dict]) -> list[dict]:
    """The holdings, an ETF saved under its symbol named as the exchange's ETF list names it (DG-003: "NIFTYBEES" for
    Nippon India ETF Nifty 50 BeES)."""
    etfs = None
    out = []
    for i in items:
        if str(i.get("kind") or "").startswith("etf") and (i.get("name") or i["symbol"]) == i["symbol"]:
            if etfs is None:
                etfs = (_quiet(etf_nav.load_live) or {}).get("rows") or {}
            nm = (etfs.get(i["symbol"]) or {}).get("name")
            if nm and nm != i["symbol"]:
                i = {**i, "name": nm}
        out.append(i)
    return out


def _full_names(items: list[dict]) -> list[dict]:
    """A stock saved under the instrument list's name, which the exchange cuts at 21 letters ("ZEE ENTERTAINMENT ENT"), named in full as the
    exchange's list of companies has it, in the same capitals (LIVE1C-058). Only a name that is the start of the full one is replaced."""
    out = []
    for i in items:
        nm = str(i.get("name") or "")
        if nm and nm != i.get("symbol") and holdings.market_of(i) == "IN" and not str(i.get("kind") or "").startswith("etf") and len(nm) >= 18:
            try:
                full = kite.company_name(i["symbol"])
            except Exception:
                full = None
            if full:
                full = re.sub(r"\s+(limited|ltd\.?)$", "", full, flags=re.I).upper()
                if len(full) > len(nm) and full.startswith(nm.upper()):
                    i = {**i, "name": full}
        out.append(i)
    return out


def _named_now(items: list[dict]) -> list[dict]:
    """Each holding's name in the one style the rest of the app writes (LIVE10B-027: holdings imported before R60 kept the broker's capitals,
    "STATE BANK OF INDIA", beside title case after a re-import): stored names are left as they are, only the view is tidied."""
    from .results import display_name
    stock = lambda i: not str(i.get("kind") or "").startswith("etf") and not re.search(r"\b(ETF|BEES|ETN)\b", str(i.get("name") or ""))  # noqa: E731
    return [{**i, "name": display_name(holdings.market_of(i), i["name"]) or i["name"]} if i.get("name") and i.get("name") != i.get("symbol") and stock(i) else i
            for i in items]


def _screen_sectors(items: list[dict]) -> list[dict]:
    """Each Indian stock in the sector the stock screens give it (one list for every page: the screens' index classifies every listed
    company), in place of the label saved when it was imported (LIVE9B-005: 60 of 100 holdings "Not classified", others under a sector
    index's name such as "Infrastructure" or "Capital Markets" that the screens never use). A stock the index doesn't hold keeps its own."""
    ind = [i for i in items if holdings.market_of(i) == "IN" and not i.get("kind")]
    if not ind:
        return items
    try:
        from . import screens
        known = {r["symbol"]: r["sector"] for r in screens.load_index("IN").get("rows") or [] if r.get("sector")}
    except Exception:
        return items
    return [{**i, "sector": known[i["symbol"]]} if holdings.market_of(i) == "IN" and not i.get("kind") and known.get(i["symbol"]) else i
            for i in items]


def holdings_view(profile) -> dict:
    """The person's holdings at today's prices. The prices are read once and shared for a few seconds, so My space, Money,
    Holdings and the net worth add up to the same rupees when opened one after another."""
    h = holdings.load(profile["id"])
    ind = holdings.indian(h["items"])
    us = [i["symbol"] for i in h["items"] if holdings.market_of(i) == "US"]
    key = (profile["id"], tuple(i["symbol"] for i in ind), tuple(us), bool(ind) and kite.ready())
    with _PRICED_LOCK:
        hit = _PRICED.get(key)
    if hit and time.monotonic() - hit[0] < PRICED_FOR:
        got = hit[1]
    else:
        got = _read_prices(ind, us)
        with _PRICED_LOCK:
            if len(_PRICED) > 500:
                for k in [k for k, (t, _) in _PRICED.items() if time.monotonic() - t >= PRICED_FOR]:
                    _PRICED.pop(k, None)
            _PRICED[key] = (time.monotonic(), got)
    live, us_quotes = got["live"], got["us_quotes"]
    return {**holdings.view(_screen_sectors(_named_now(_full_names(_etf_named(h["items"])))), got["quotes"], us_quotes, got["rate"]), "source": h["source"], "updated_at": h["updated_at"], "sources": holdings.sources(h),
            "prices": live or (not ind and bool(us_quotes)), "prices_at": got["prices_at"], "us_prices_at": got.get("us_prices_at"), "closes": got.get("closes"),
            "us_prices": bool(us_quotes) if us else None, "usd_inr_at": got.get("rate_at") if us and got["rate"] else None,
            "limit": holdings_limit(profile["_plan"]), "facts_max": HOLDINGS_FACTS}


def zerodha_read(profile) -> dict | None:
    """What the connected Zerodha account last returned, so an empty Holdings page can say it was asked and had nothing
    (R7M-009); None when Zerodha isn't connected."""
    try:
        k = connect_kite.status(profile["id"], profile)
    except Exception:
        return None
    if not k.get("connected"):
        return None
    return {"live": bool(k.get("live")), "count": k.get("count"), "read_at": k.get("refreshed_at")}


@app.get("/holdings")
def my_holdings(profile=Depends(family.family_profile)):
    """The user's holdings at today's prices: value, gain or loss, the day's change and the mix by sector."""
    # `zerodha_open`: whether Zerodha login is open for this account, so the page doesn't offer a connection that isn't there (LIVE1B-042)
    # `brokers`: the other connected brokers' last reads; `brokers_open`: the brokers this account may connect, so the page
    # names only those
    return ok({**holdings_view(profile), "zerodha": zerodha_read(profile), "zerodha_open": bool(_quiet(connect_kite.allowed, profile)),
               "brokers": _quiet(connect_brokers.read_summary, profile["id"]) or [], "brokers_open": brokers_open(profile)})


def brokers_open(profile) -> list[str]:
    """The names of the brokers this account may log in to from Settings, Zerodha first."""
    names = ["Zerodha"] if _quiet(connect_kite.allowed, profile) else []
    return names + [b.name for b in connect_brokers.ALL.values() if _quiet(b.allowed, profile)]


@app.get("/holdings/facts")
def holdings_facts(profile=Depends(family.family_profile)):
    """For each held stock (the largest 40): its stage and Supertrend and, on plans with filings, red flags in the
    last 3 months, the latest filings and a scheduled results meeting. The same facts the other pages show."""
    items = sorted(holdings.indian(holdings.load(profile["id"])["items"]), key=lambda i: -(i["qty"] * (i.get("avg") or 1)))
    can = allows(profile["_plan"], "filings")
    today = datetime.now(IST).date()

    def one(i):
        sym = i["symbol"]
        found = _quiet(filings_feed.announcements, sym) if can else None
        return sym, holdings.facts(price_trend(sym), found, today, filings.upcoming_results)
    rows = dict(_investor_pool.map(one, items[:HOLDINGS_FACTS]))
    return ok({"rows": rows, "filings": can, "filings_plan": PLANS[FEATURE_PLAN["filings"]]["name"],
               "checked": min(len(items), HOLDINGS_FACTS), "count": len(items)})


_XRAY_CACHE: "OrderedDict[tuple, tuple[float, dict]]" = OrderedDict()
_XRAY_LOCK = threading.Lock()
_XRAY_TTL, _XRAY_MAX = 600.0, 64      # an answer is reused for 10 minutes; at most 64 are kept (the oldest goes first)


def xray_flags_themes(view: dict, audience: str) -> dict | None:
    """cdeck4a (research pick 3): the X-ray's exposure by theme, the checks of the filings that stand out on the holdings' own company
    decks (stored flag sets; COMPANY_FLAGS_AUDIENCE only) and their "what changed" cards. Read from what is stored; never raises."""
    try:
        from .company_engine import changes as company_changes, flagsets as company_flagsets
        return xray.flags_and_themes(view, public_themes.themes_of, company_flagsets.stored, company_changes.latest_card, audience,
                                     note_of=company_changes.latest_note)
    except Exception as e:
        print("xray: themes and checks not read:", type(e).__name__, str(e)[:160])
        return None


XRAY_PICKS = r"^[a-z0-9,]{0,160}$"       # the indices to hold the return against (xray.CHOICES): keys with a comma between them


@app.get("/holdings/xray")
def holdings_xray(vs: str = Query("", pattern=XRAY_PICKS), fd: float | None = Query(None, gt=0, le=xray.FD_MOST), profile=Depends(family.family_profile)):
    """The Portfolio X-ray tab: your XIRR beside the index's on the same cash flows and the concentration of what you hold
    (everyone); the stocks inside your funds added to yours (Basic and up); fund overlap and the drawdown history (Pro); cdeck4a: your
    stocks by theme and each holding's "what changed" card (everyone), the checks of the filings across them (COMPANY_FLAGS_AUDIENCE).
    Facts about your stored holdings, trades and funds; never advice. Worked out when asked and kept for 10 minutes
    (a bounded cache, keyed on the person, the plan level and what the answer was worked from)."""
    return ok(xray_made(profile, vs, fd))


def xray_made(profile, vs: str = "", fd: float | None = None) -> dict:
    """GET /holdings/xray's answer, for the page and for its report (xray_pdf)."""
    uid = profile["id"]
    level = "pro" if allows(profile["_plan"], "xray_pro") else "basic" if allows(profile["_plan"], "xray_lookthrough") else "free"
    view, items, mfd, trades, divs = holdings_view(profile), holdings.load(uid)["items"], money_mf.load(uid), tax_lots.load(uid)["trades"], money_dividends.load(uid)["rows"]
    audience = company_deck_audience(profile)        # cdeck4a: the checks of the filings across the holdings, COMPANY_FLAGS_AUDIENCE only
    key = (uid, level, audience, hashlib.sha1(json.dumps([xray.picks(vs, "IN", fd), xray.picks(vs, "US"), view.get("rows"), view.get("usd_inr"), items, mfd, trades, divs], sort_keys=True, default=str).encode()).hexdigest())
    with _XRAY_LOCK:
        hit = _XRAY_CACHE.get(key)
        if hit and time.time() - hit[0] < _XRAY_TTL:
            _XRAY_CACHE.move_to_end(key)
            return hit[1]
    lists = {"Large": set(breadth.members("nifty50")), "Mid": set(breadth.members("midcap150")), "Small": set(breadth.members("smallcap250"))}
    # feat207mf: the monthly portfolios StratLab reads (a few fund houses) look the user's funds through; other funds stay single lines
    disclosures = _quiet(mf_portfolio.disclosures, [x.get("isin") for x in mfd.get("schemes") or []], _isin_symbol) if level != "free" else None
    got = xray.build(level, view, items, mfd, trades, divs, research_hub.chart, lists, disclosures=disclosures or None, pool_map=_investor_pool.map, vs=vs, fd=fd)
    got["flags_themes"] = xray_flags_themes(view, audience)
    got = {**got, "plan": PLANS[FEATURE_PLAN["xray_lookthrough"]]["name"], "plan_pro": PLANS[FEATURE_PLAN["xray_pro"]]["name"]}
    try:
        engine_door.xray(got)                    # ov252 (one door)
    except engine_door.Refused as e:
        engine_door.tell("xray", "", "holdings", "Portfolio X-ray", e.findings, "answer")
        err(503, "xray_not_ready", "The X-ray is being checked: a figure in it did not pass our last check. We have been told.")
    with _XRAY_LOCK:
        _XRAY_CACHE[key] = (time.time(), got)
        while len(_XRAY_CACHE) > _XRAY_MAX:
            _XRAY_CACHE.popitem(last=False)
    return got


@app.get("/holdings/xray/line")
def holdings_xray_line(market: str = Query("IN", pattern="^(IN|US)$"), acct: str | None = Query(None, max_length=20), funds: bool = True, divs: bool = True,
                       start: str = Query("", pattern=r"^(\d{4}-\d{2}-\d{2})?$"), end: str = Query("", pattern=r"^(\d{4}-\d{2}-\d{2})?$"),
                       vs: str = Query("", pattern=XRAY_PICKS), fd: float | None = Query(None, gt=0, le=xray.FD_MOST), profile=Depends(family.family_profile)):
    """The X-ray's picture (Release 246, xray_line.py): your shares and funds day by day since the first buy beside the same money in the index, for every plan;
    how far they stood under their best is Pro's, as the drawdown history is. Kept ten minutes, as the X-ray is."""
    return ok(xray_line_made(profile, market, acct, funds, divs, start, end, vs, fd))


def xray_line_made(profile, market: str, acct: str | None, funds: bool, divs: bool, start: str, end: str, vs: str = "", fd: float | None = None) -> dict:
    uid = profile["id"]
    level = "pro" if allows(profile["_plan"], "xray_pro") else "basic" if allows(profile["_plan"], "xray_lookthrough") else "free"
    view, items, mfd, trades, divs_kept = holdings_view(profile), holdings.load(uid)["items"], money_mf.load(uid), tax_lots.load(uid)["trades"], money_dividends.load(uid)["rows"]
    asked = [market, acct, funds, divs, start, end, xray.picks(vs, market, fd)]
    key = (uid, level, "line", hashlib.sha1(json.dumps([asked, view.get("rows"), items, mfd, trades, divs_kept], sort_keys=True, default=str).encode()).hexdigest())
    with _XRAY_LOCK:
        hit = _XRAY_CACHE.get(key)
        if hit and time.time() - hit[0] < _XRAY_TTL:
            _XRAY_CACHE.move_to_end(key)
            return hit[1]
    got = xray_line.against(level, view, items, mfd, trades, divs_kept, research_hub.chart, market=market, acct=acct, funds=funds, divs=divs, start=start, end=end,
                            pool_map=_investor_pool.map, vs=vs, fd=fd)
    with _XRAY_LOCK:
        _XRAY_CACHE[key] = (time.time(), got)
        while len(_XRAY_CACHE) > _XRAY_MAX:
            _XRAY_CACHE.popitem(last=False)
    return got


@app.get("/holdings/xray/pdf")
def holdings_xray_pdf(market: str = Query("IN", pattern="^(IN|US)$"), acct: str | None = Query(None, max_length=20), funds: bool = True, divs: bool = True,
                      start: str = Query("", pattern=r"^(\d{4}-\d{2}-\d{2})?$"), end: str = Query("", pattern=r"^(\d{4}-\d{2}-\d{2})?$"),
                      vs: str = Query("", pattern=XRAY_PICKS), fd: float | None = Query(None, gt=0, le=xray.FD_MOST), main: str = Query("", max_length=12),
                      show: str = Query("value", pattern="^(value|gain|pct)$"), profile=Depends(family.family_profile)):
    """The X-ray as a PDF report (xray_pdf.py): the page's own two answers for the filters picked, drawn with the decks' kit; no AI. The person's own: made when
    asked, on every plan with what that plan's page shows, and neither stored nor kept (no-store)."""
    throttle(profile, "xray_pdf", 30, 3600, "That's a lot of reports in an hour. Try again a little later.")
    from . import xray_pdf
    x, line = xray_made(profile, vs, fd), xray_line_made(profile, market, acct, funds, divs, start, end, vs, fd)
    keys = [k for k, _n, _s in xray.picks(vs, market, fd)]
    picked = [f"{'US' if market == 'US' else 'India'}", f"account: {xray_pdf.ACCOUNTS.get(acct, 'one account')}" if acct is not None else "", "funds left out" if market == "IN" and not funds else "",
              "dividends left out" if market == "IN" and not divs else "", f"from {xray_pdf.day(start)}" if start else "", f"to {xray_pdf.day(end)}" if end else ""]
    try:                                                                # ov252 (one door): its pages are checked before they are a file
        body = xray_pdf.render(x, line, order=sorted(keys, key=lambda k: k != main), show=show, picked="The line and the figures below: " + ", ".join(p for p in picked if p) + ".")
    except engine_door.Refused as e:
        engine_door.tell("xray", "", "holdings", "Portfolio X-ray", e.findings, "PDF report")
        err(503, "xray_not_ready", "Your X-ray report is being checked: a figure in it did not pass our last check. We have been told.")
    return engine_door.answer(body, "application/pdf", f'stratlab-x-ray-{x["as_of"]}.pdf', {"Cache-Control": "no-store, private"})


@app.get("/holdings/history")
def holdings_history_days(profile=Depends(family.family_profile)):
    """Each held stock's daily closes of the last year and a bit, with the days its uploaded trades bought and sold it, for My Holdings' value against
    the money put in (Release 241). From the closes the server keeps; a stock not in them reads its price chart (holdings_history.CHARTS at most)."""
    return ok(holdings_history.answer(profile["id"], holdings_view(profile)["rows"], usd_inr(), tax_lots.load(profile["id"])["trades"], closes.lines,
                                      lambda region, sym: research_hub.chart(region, sym, "1y")))


@app.post("/holdings/import")
def holdings_import(req: HoldingsImportReq, profile=Depends(family.person_profile)):
    """Read a holdings export from the user's broker (or any CSV with symbol and quantity), match each line to a
    listed company and save the holdings. Lines that don't match are listed, never guessed."""
    throttle(profile, "holdings_import", 30, 3600, "That's a lot of uploads in an hour. Try again a little later.")
    raw = re.sub(r"^data:[^,]{0,200},", "", req.data.strip())
    if len(raw) > holdings_file.MAX_BYTES * 4 // 3 + 8:
        err(413, "file_too_big", f"That file is larger than {holdings_file.MAX_BYTES // (1024 * 1024)} MB. "
                                 "A holdings export is much smaller; check it's the right file.")
    try:
        data = base64.b64decode(raw, validate=True)
    except (binascii.Error, ValueError):
        err(400, "bad_upload", "The file didn't arrive whole. Pick it again.")
    try:
        parsed = holdings_file.parse(data, req.filename)
    except holdings_file.FileError as e:
        err(400, "bad_file", str(e))
    found, missed = holdings.match_all(parsed["rows"], holdings_matcher(), _quiet(last_session.latest_day, "IN"))
    missed = sorted(parsed["problems"] + missed, key=lambda m: m.get("line") or 0)
    limit = holdings_limit(profile["_plan"])
    digest = hashlib.sha256(data).hexdigest()[:24]
    out = {}

    def merged(before):                   # runs again on the newer holdings if another save lands first
        if req.mode == "add" and holdings.file_seen(profile["id"], digest):
            # LIVE1B-065: the same file again would double every quantity; nothing is added, and the page says so
            out.update(duplicate=True, n=0, saved=False, over=[])
            return None
        if req.mode == "add" and not req.overlap_ok:
            # LIVE10B-024: a newer copy of a file already read (held before its digest was remembered, or a fresh download of
            # the same account) would add every quantity again; adding to a stock already held waits for the user's word
            held = {(holdings.market_of(i), i["symbol"]): i for i in before["items"]}
            both = [i for i in found if (holdings.market_of(i), i["symbol"]) in held]
            if both:
                same = len(both) == len(found) and all(
                    held[(holdings.market_of(i), i["symbol"])]["qty"] == i["qty"]
                    and abs((held[(holdings.market_of(i), i["symbol"])].get("avg") or 0) - (i.get("avg") or 0)) < 0.01 for i in both)
                out.update(duplicate=same, overlap=[] if same else sorted({i["symbol"] for i in both}), n=0, saved=False, over=[])
                return None
        # LIVE10B-026: each holding keeps where and when it was imported, so a second broker's file doesn't re-date the first's
        src = "Zerodha Kite file" if parsed["broker"] == "Zerodha Kite" else parsed["broker"]
        rows = holdings.tag(found, src, datetime.now(timezone.utc).isoformat(timespec="seconds"))
        kept = holdings.tag(before["items"], before["source"], before["updated_at"])
        if req.mode == "add":
            rows = holdings.merge(kept + rows)
        elif rows:                        # a file replaces only the markets it covers: US holdings stay
            covered = {holdings.market_of(i) for i in rows}
            # a held stock named on a line that didn't match stays as it was (as a sync keeps it)
            names = {str(v).upper() for m in missed for v in (m.get("symbol"), m.get("isin")) if v}
            have = {(holdings.market_of(i), i["symbol"]) for i in rows}
            rows = rows + [i for i in kept if holdings.market_of(i) not in covered
                           or ((holdings.market_of(i), i["symbol"]) not in have
                               and (i["symbol"].upper() in names or str(i.get("isin") or "").upper() in names))]
        rows, out["over"] = holdings.cap(rows, before["items"], limit)   # a downgrade deletes nothing
        # MONEY-1: "N saved" is the file's stocks that were saved, in either mode (adding said the new total of every holding)
        left = set(out["over"])
        out["lines"] = [{"symbol": i["symbol"], "exchange": i.get("exchange"), "qty": i["qty"], "avg": i.get("avg")} for i in found if i["symbol"] not in left]
        out["n"] = len(out["lines"])
        out["saved"] = bool(rows) and out["n"] > 0
        if not out["saved"]:              # nothing matched (or nothing had room): the saved holdings stay as they were
            return None
        known = {i["symbol"]: i.get("sector") for i in holdings.indian(before["items"])}
        # RC2B-009: Kite's holdings export is a file; "Zerodha Kite" as a stored source means the Kite login's read, and the
        # page said "from your Zerodha login" after an upload
        return with_sectors(rows, known), src
    holdings.update(profile["id"], merged)
    if out["saved"]:
        holdings.file_remember(profile["id"], digest, req.mode == "replace")
        invite_rewards.safe_touch(profile, "holdings")
    over = out["over"]
    return ok({"broker": parsed["broker"], "imported": out["n"], "saved": out["saved"], "duplicate": bool(out.get("duplicate")),
               "overlap": out.get("overlap", []), "saved_lines": out.get("lines", [])[:500] if out["saved"] else [], "unmatched": missed[:200],
               "unmatched_count": len(missed), "over_limit": over, "limit": limit, "holdings": holdings_view(profile)})


def _same_avg(old: dict, sent) -> bool:
    """Whether an average sent back is the saved one as the page shows it (2 decimals): the saved one is kept, unrounded."""
    return old.get("avg") is not None and sent is not None and abs(round(old["avg"], 2) - sent) < 1e-9


def _typed_qty(old: dict, new: dict, out: dict) -> dict:
    """An edited holding. A quantity typed over a synced broker's one keeps the difference as the user's added part, so
    the next sync keeps the total typed (holdings.set_qty); one below the broker's part gets a note. A quantity typed
    over a statement's per-account one replaces it (the next statement sets it again). Any other edit leaves the parts
    as they are (an average alone follows the source's average on its next read)."""
    if old.get("via") in holdings.SYNCED and abs(float(new["qty"]) - float(old["qty"])) > 1e-9:
        new, note = holdings.set_qty(old, new["qty"], new.get("avg"))
        if note:
            out["notes"].append(note)
    return holdings.drop_stale_accts([new])[0]


def _check_sizes(found: list[dict], before: list[dict]) -> None:
    """Stop a position too large to be real (LIVE1B-003): each stock that is new, or whose quantity just changed, at its average
    price, or else at its latest close. A stock with neither is left alone (nothing to compare)."""
    held = {(holdings.market_of(i), i["symbol"]): float(i["qty"]) for i in before}
    for i in found:
        was = held.get((holdings.market_of(i), i["symbol"]))
        if was is not None and abs(was - float(i["qty"])) < 1e-9:
            continue
        us = holdings.market_of(i) == "US"
        px = i.get("avg") or (None if us else ((_quiet(close_quotes, [i]) or {}).get(i["symbol"]) or {}).get("price"))
        bad = holdings.size_problem(float(i["qty"]), px, "USD" if us else "INR")
        if bad:
            err(422, "bad_change", f"{i['symbol']}: {bad}", {"qty": bad})


@app.put("/holdings")
def holdings_edit(req: HoldingsReq, profile=Depends(family.person_profile)):
    """Change the holdings by hand: add a stock, change a quantity or average price, remove one. `changes` are applied
    to the holdings as saved now, so every other holding stays exactly as saved (a broker sync that landed while the
    page was open included). Symbols that match no listed company are sent back and left out."""
    throttle(profile, "holdings_edit", 120, 3600, "That's a lot of changes in an hour. Try again a little later.")
    if req.changes is None and req.items is None:
        err(400, "no_changes", "Nothing to change.")
    for c in req.changes or []:
        if c.op == "add" and c.qty is None:
            err(422, "bad_change", f"Enter the quantity of {c.symbol.strip().upper()} to add.")
        bad = holdings.whole_problem(c.qty, c.market) if c.op != "remove" and c.qty is not None else None
        if bad:                           # LIVE1B-046: Indian shares are whole units
            err(422, "bad_change", bad, {"qty": bad})
    limit = holdings_limit(profile["_plan"])
    out = {}

    def over():
        upgrade(plan_limit_message(profile["_plan"], "holdings", f"Your {PLANS[profile['_plan']]['name']} plan keeps up to {limit} stocks in My Holdings", "holdings"),
                "holdings_limit")

    def changed(before):                  # the changes, on the holdings as saved now
        rows = {(holdings.market_of(i), i["symbol"]): dict(i) for i in before["items"]}
        lines, us_lines = [], []
        for n, c in enumerate(req.changes, 1):
            k = (c.market, c.symbol.strip().upper())
            old = rows.get(k)
            if c.op == "remove":
                rows.pop(k, None)          # one already gone stays gone
            elif old and c.op == "add":
                rows[k] = holdings.merge([old, {"exchange": old.get("exchange"), "symbol": old["symbol"], "qty": c.qty,
                                                "avg": c.avg or None}])[0]
                # MONEY-4: a stock already held is added to, and the page says so (it said only "X added.")
                q = lambda v: f"{v:,.4f}".rstrip("0").rstrip(".")
                out["notes"].append(f"{old['symbol']} was already held ({q(old['qty'])}), so the {q(c.qty)} are added to it: "
                                    f"{q(rows[k]['qty'])} now" + ("." if rows[k].get("avg") else ", without an average price (one of the two has none)."))
            elif old:                      # "set": only the fields sent change
                new = {**old, **({"qty": c.qty} if c.qty is not None else {})}
                if "avg" in c.model_fields_set and not _same_avg(old, c.avg):
                    new["avg"] = c.avg or None
                rows[k] = _typed_qty(old, new, out)
            elif c.qty is None:
                err(422, "bad_change", f"Enter the quantity of {k[1]}.")
            else:
                (us_lines if c.market == "US" else lines).append({"line": n, "symbol": c.symbol, "qty": c.qty, "avg": c.avg or None, "text": c.symbol})
        if (lines or us_lines) and len(rows) + len(lines) + len(us_lines) > limit:
            over()                         # a new stock needs room under the plan's limit (one held can still change)
        return list(rows.values()), lines, us_lines

    def whole(before):                    # the older form: the whole list as the page had it
        if req.updated_at and before.get("updated_at") and req.updated_at != before["updated_at"]:
            err(409, "holdings_changed", "Your holdings changed since this page was opened (a sync or an upload). "
                                         "They're shown again as saved now; make the change again.")
        saved = {(holdings.market_of(i), i["symbol"]): i for i in before["items"]}
        # over the limit after a downgrade: a list of stocks already held, no longer than the saved one, still saves,
        # so stocks come off one at a time
        new = any((i.market, i.symbol.strip().upper()) not in saved for i in req.items)
        if len(req.items) > limit and (new or len(req.items) > len(before["items"])):
            over()
        kept, lines, us_lines = [], [], []
        for n, i in enumerate(req.items, 1):
            old = saved.get((i.market, i.symbol.strip().upper()))
            if old:                       # already matched: kept as it is, even while market data is offline
                kept.append(_typed_qty(old, {**old, "qty": i.qty, "avg": old["avg"] if _same_avg(old, i.avg) else i.avg or None}, out))
            else:
                (us_lines if i.market == "US" else lines).append({"line": n, "symbol": i.symbol, "qty": i.qty, "avg": i.avg or None, "text": i.symbol})
        return kept, lines, us_lines

    def edited(before):                   # runs again on the newer holdings if another save lands first
        out["notes"] = []
        saved = {(holdings.market_of(i), i["symbol"]) for i in before["items"]}
        kept, rows, us_rows = changed(before) if req.changes is not None else whole(before)
        found, out["missed"] = holdings.match_all(rows, holdings_matcher()) if rows else ([], [])
        if us_rows:
            us_found, us_missed = holdings.match_us(us_rows, _us_find)
            found, out["missed"] = found + us_found, out["missed"] + us_missed
        found = holdings.merge(kept + found)
        _check_sizes(found, before["items"])
        # over the limit after a downgrade: no stock is added, but the ones held can still change or come off
        if len(found) > limit and any((holdings.market_of(i), i["symbol"]) not in saved for i in found):
            over()
        if req.changes is not None and found == before["items"]:
            return None                   # nothing changed (a stock that matched nothing, or one already removed)
        if found:
            known = {i["symbol"]: i.get("sector") for i in holdings.indian(before["items"])}
            # LIVE10B-026: a stock typed in is "your own entries" of today; the ones already held keep where and when they came from
            now = datetime.now(timezone.utc).isoformat(timespec="seconds")
            found = [i if i.get("from") else {**i, "from": before["source"], "from_at": before["updated_at"]}
                     if (holdings.market_of(i), i["symbol"]) in saved and before["source"] else {**i, "from": "Manual", "from_at": now} for i in found]
            return with_sectors(found, known), before["source"] or "Manual"
        return None if out["missed"] else db.REMOVE      # every row removed
    holdings.update(profile["id"], edited)
    return ok({"unmatched": out["missed"], "notes": out["notes"], "holdings": holdings_view(profile)})


HOLDINGS_CA_NOW = 8                # held stocks without a stored history fetched while the page waits; the rest after
TAX_CA_WAIT = 25.0                 # seconds the tax report waits for the histories of the companies it counts (RC3M-006)
TAX_CA_NOW = 60                    # ...at most this many at once (the pool is shared); the rest in the background
_corp_fetching: set[str] = set()
CORP_RETRY = 600.0                 # seconds before a company whose history wasn't stored is asked for while a page waits again
_corp_asked: dict[str, float] = {}  # symbol -> when it was asked for and not stored (a feed that is down isn't waited on every visit)


def _corp_histories(uid: str, symbols: list[str], today, sync: int = HOLDINGS_CA_NOW, wait: float = 12.0) -> int:
    """Fetch the histories of held stocks that have none (`sync` of them now, for up to `wait` seconds) or an old one (in the
    background). Returns how many are still being fetched."""
    # a history kept before every bonus and split was counts as none: the tax report needs the old ones (RC3M-001)
    missing = [s for s in symbols if not corp_actions.hist_kept("IN", s)]
    sources = corp_job.sources()
    t0 = time.monotonic()
    now = [s for s in missing if t0 - _corp_asked.get(s, -CORP_RETRY) >= CORP_RETRY][:sync]
    if now:
        wait_all([_holdings_pool.submit(corp_actions.history, "IN", s, sources, today) for s in now], timeout=wait)
        if len(_corp_asked) > 5000:
            _corp_asked.clear()
        for s in now:
            if corp_actions.hist_kept("IN", s):
                _corp_asked.pop(s, None)
            else:
                _corp_asked[s] = t0
    rest = [s for s in symbols if s not in now]
    if rest and uid not in _corp_fetching:
        _corp_fetching.add(uid)

        def later():
            try:
                corp_actions.refresh_histories("IN", sources, set(rest), today)
            finally:
                _corp_fetching.discard(uid)
        threading.Thread(target=later, daemon=True, name="holdings-corp-actions").start()
    return len(missing) - len(now)


def holdings_corp_view(profile, fetch: bool = True) -> dict:
    h = holdings.load(profile["id"])
    today = datetime.now(IST).date()
    ind = holdings.indian(h["items"])           # the exchange's corporate actions are for Indian stocks
    syms = [i["symbol"] for i in ind]
    corp_actions.prefetch("IN", syms)
    checking = _corp_histories(profile["id"], syms, today) if fetch and syms else 0
    cal = corp_actions.load("IN")["rows"]
    acts = {s: corp_actions.actions_for("IN", s, None, today, fetch=False, cal=cal) for s in syms}
    return {**corp_actions.holdings_view(ind, acts, today, h["updated_at"]), "checking": checking}


@app.get("/holdings/corp-actions")
def holdings_corp_actions(profile=Depends(family.person_profile)):
    """Dividends ahead and of the last twelve months for the user's holdings, and bonuses or splits since the
    holdings were saved, offered as a one-click adjustment (never made without the user)."""
    return ok(holdings_corp_view(profile))


@app.post("/holdings/corp-actions")
def holdings_corp_action(req: CorpActionReq, profile=Depends(family.person_profile)):
    """Apply a bonus or split to one holding's quantity and average price, set it aside, or undo the last one."""
    throttle(profile, "holdings_edit", 120, 3600, "That's a lot of changes in an hour. Try again a little later.")
    sym = req.symbol.strip().upper()

    def adjusted(h):                      # runs again on the newer holdings if another save lands first
        item = next((i for i in holdings.indian(h["items"]) if i["symbol"] == sym), None)
        if not item:
            err(404, "not_held", f"{sym} isn't in your holdings.")
        today = datetime.now(IST).date()
        saved = corp_actions.saved_day(h["updated_at"], today)
        if req.action == "undo":
            if not item.get("adjusted"):
                err(409, "nothing_to_undo", f"{sym} has no adjustment to undo.")
            new = corp_actions.undo(item)
        else:
            acts = corp_actions.actions_for("IN", sym, None, today, fetch=False)
            wait = corp_actions.pending(item, acts, str(item.get("since") or saved)[:10], today)
            a = next((a for a in wait if a["id"] == req.id), None)
            if not a or (req.action == "apply" and a is not wait[0]):
                err(409, "nothing_to_apply", f"There's no bonus or split waiting to be applied to {sym}. Reload the page.")
            new = corp_actions.apply(item, a) if req.action == "apply" else corp_actions.dismiss(item, a)
        items = [{**(new if i is item else i), "since": (new if i is item else i).get("since") or saved} for i in h["items"]]
        return items, h["source"] or "Manual", True
    holdings.update(profile["id"], adjusted)
    return ok({"holdings": holdings_view(profile), "actions": holdings_corp_view(profile, fetch=False)})


@app.delete("/holdings")
def holdings_delete(profile=Depends(family.person_profile)):
    """Delete my holdings: every saved position, at once."""
    holdings.delete(profile["id"])
    return {"deleted": True}


# ---------- Money: net worth (stocks from My Holdings, everything else typed in; Free keeps 5 entries) ----------
_nw_prices: dict = {}                  # {"gold": (time read, (rupees a gram, as of))}, {"BTC": (time read, dollars)}
NW_PRICE_TTL = 60.0                    # one read of gold or a coin for everyone each minute: the pages show it as the markets trade (LIVE-1)


NW_PRICE_KEEP = 6 * 3600              # perf142: how long a price past its minute is still served while it is read again behind
_nw_reading: set = set()


def _nw_cached(key: str, read):
    """A price read once a minute for everyone. perf142 (LIVE24 B: /money/gold 3.2 s on the home page whenever its minute was over): a
    price past its minute but within NW_PRICE_KEEP is served at once and read again behind (one read a key at a time); only a price never
    read, or one older than that, is waited for."""
    hit = _nw_prices.get(key)
    age = time.time() - hit[0] if hit else None
    if hit and age < NW_PRICE_TTL:
        return hit[1]
    if hit and hit[1] is not None and age < NW_PRICE_KEEP:
        if key not in _nw_reading:
            _nw_reading.add(key)

            def run():
                try:
                    _nw_prices[key] = (time.time(), _quiet(read))
                finally:
                    _nw_reading.discard(key)
            threading.Thread(target=run, daemon=True, name="nw-price").start()
        return hit[1]
    got = _quiet(read)
    _nw_prices[key] = (time.time(), got)
    return got


GOLD_LAST = "money:gold:last"       # {"per_g", "at"}: the last gold price read, kept for while the broker is logged out


def _nw_gold():
    """Rupees a gram of 24 carat gold: the front-month gold future on the commodity exchange (quoted per 10 g), the one
    gold price every page uses (DG-060). While the broker's session is off (a weekend), the last price read, with the time
    it is of (DG-010: gold showed "–" and was left out of the total, and a gold bond fell back to its issue price, on a
    Saturday that understated net worth by about ₹8.1 lakh)."""
    def read():
        prov = markets.provider("MCX")
        inst = prov.instrument("GOLD") if prov and prov.ready() else None
        p = prov.ltp(inst) if inst else None
        if p and p > 0:
            got = (p / 10, _gold_read_at())
            _quiet(db.set_setting, GOLD_LAST, json.dumps({"per_g": got[0], "at": got[1]}))
            return got
        kept = db.json_value(_quiet(db.get_setting, GOLD_LAST), {})
        if isinstance(kept, dict) and isinstance(kept.get("per_g"), (int, float)) and kept["per_g"] > 0 and kept.get("at"):
            return float(kept["per_g"]), str(kept["at"])
        return None
    return _nw_cached("gold", read)


# India's import duty on gold, which is most of the gap between the world price at the dollar rate and the price in
# India (DG-060, DP2-040): 10% basic customs duty and 5% AIDC from 13 May 2026 (6% from July 2024 before that), with 3%
# IGST on top. Change here when it is notified again.
GOLD_DUTY_PCT = 15.0
GOLD_DUTY_NOTE = "India's import duty on gold is 15% (10% customs duty and 5% AIDC) since 13 May 2026, with 3% GST on top"


@app.get("/money/gold")
def money_gold(profile=Depends(current_profile)):
    """The gold price in India the Money pages use (Net worth's gold and gold bonds): rupees a gram and per 10 g of 24
    carat, with when it is from, and the import duty that sits between it and the world price."""
    g = _quiet(_nw_gold)
    return ok({"per_g": round(g[0], 2) if g else None, "per_10g": round(g[0] * 10, 2) if g else None, "as_of": g[1] if g else None,
               "duty_pct": GOLD_DUTY_PCT, "duty_note": GOLD_DUTY_NOTE})


def _gold_read_at(now: datetime | None = None) -> str:
    """When the gold price is from: now while the commodity exchange trades, else the time of its last close."""
    from .data.calendar import is_trading_day
    now = now or datetime.now(timezone.utc)
    ist = now.astimezone(ZoneInfo("Asia/Kolkata"))
    close = stock_pages.close_of("MCX", ist.date())
    if is_trading_day("MCX", ist.date()) and close and "09:00" <= ist.strftime("%H:%M") < close:
        return now.isoformat(timespec="minutes")
    return stock_pages.last_close("MCX", now)[1].isoformat(timespec="minutes")


def _nw_crypto(coin: str):
    def read():
        prov = markets.provider("CRYPTO")
        inst = prov.instrument(f"{coin}-USD") if prov else None
        p = prov.ltp(inst) if inst else None
        return p if p and p > 0 else None
    return _nw_cached("crypto:" + coin, read)


def _nw_stocks(profile) -> dict:
    """My Holdings in rupees: Indian and US stocks apart (a position without a price counts at cost, as on Holdings).
    `us_no_rate` when there are US stocks but no dollar rate to count them in rupees; `unpriced` the stocks without a
    price, by market ("in", "us"), `unvalued` those of them without a buy price either (nothing to count them at), and
    `priced` those with a price."""
    h = holdings_view(profile)
    worth = (lambda r: r["value"] if r["value"] is not None else r["invested"] or 0)
    rate = h.get("usd_inr")
    has_us = any(r.get("market") == "US" for r in h["rows"])
    mkt = (lambda r: "us" if r.get("market") == "US" else "in")
    return {"in": sum(worth(r) for r in h["rows"] if r.get("market") != "US"),
            "us": sum(worth(r) for r in h["rows"] if r.get("market") == "US") * rate if rate else 0,
            "as_of": h.get("prices_at") or h.get("updated_at"), "count": len(h["rows"]), "usd_inr": rate,
            "us_no_rate": has_us and not rate,
            "usd_inr_at": h.get("usd_inr_at"),
            "unpriced": {m: sum(r["value"] is None and mkt(r) == m for r in h["rows"]) for m in ("in", "us")},
            "unvalued": {m: sum(r["value"] is None and r["invested"] is None and mkt(r) == m for r in h["rows"]) for m in ("in", "us")},
            "priced": {m: sum(r["value"] is not None and mkt(r) == m for r in h["rows"]) for m in ("in", "us")}}


app.include_router(money_networth.make_router(
    current_profile, _nw_stocks, money_networth.Prices(_nw_gold, _nw_crypto, usd_inr),
    networth_items, lambda plan: allows(plan, "networth"), throttle))


def _nw_value_of(uid: str) -> dict | None:
    p = connect_sync.profile_for(uid)                    # with its plan, which My Holdings reads (a bare profile failed every time)
    return money_networth.build(money_networth.load(uid)["items"], (_quiet(_nw_stocks, p) or {"failed": True}) if p else {"failed": True},
                                money_networth.mf_value(uid), money_networth.Prices(_nw_gold, _nw_crypto, usd_inr))


networth_job = money_networth.Job(_nw_value_of)


# ---------- Tax report: capital gains from the user's own tradebooks (everyone) ----------
FMV_LOOKUPS = 20                 # 31 Jan 2018 prices looked up in one request; the rest on the next visit


def upload_bytes(data: str, what: str, limit: int = holdings_file.MAX_BYTES) -> bytes:
    """An uploaded file, from base64 or a data: URL, within the size cap."""
    raw = re.sub(r"^data:[^,]{0,200},", "", data.strip())
    if len(raw) > limit * 4 // 3 + 8:
        err(413, "file_too_big", f"That file is larger than {limit // (1024 * 1024)} MB. {what}")
    try:
        return base64.b64decode(raw, validate=True)
    except (binascii.Error, ValueError):
        err(400, "bad_upload", "The file didn't arrive whole. Pick it again.")


def tax_match(trades: list[dict]) -> tuple[list[dict], list[str]]:
    """Each trade with its listed company's symbol (`sym`) when one matches; the ones that don't keep what the file
    called them, so their gains still count, without prices or corporate actions."""
    matcher, seen, missed = holdings_matcher(), {}, []
    for t in trades:
        k = (t.get("isin") or "", t.get("symbol") or "", t.get("name") or "")
        if k not in seen:
            hit, _ = matcher.match({"isin": k[0], "symbol": k[1], "name": k[2]})
            seen[k] = hit["symbol"] if hit else None
            if not hit:
                missed.append(t.get("text") or " · ".join(x for x in k if x))
        if seen[k]:
            t["sym"] = seen[k]
    return trades, missed


def fmv_2018(symbol: str) -> float | None:
    """The highest price on 31 Jan 2018 (or the last trading day before it), in today's share units, from the stored
    price history: kept once found. None when it isn't known."""
    got = db.json_value(db.get_setting(f"{tax_lots.FMV_KEY}{symbol}"), {})
    if isinstance(got, dict) and isinstance(got.get("v"), (int, float)) and got["v"] > 0:
        return float(got["v"])
    if not kite.ready():
        return None
    try:
        inst = kite.equity(symbol)
        if not inst:
            return None
        kite._throttle()
        rows = kite.kite.historical_data(inst["token"], datetime(2018, 1, 22), datetime(2018, 1, 31, 23, 59), "day")
        rows = [r for r in rows if str(r["date"])[:10] <= tax_lots.GF_DATE]
        if not rows:
            return None
        v = float(rows[-1]["high"])
    except Exception as e:
        print("31 Jan 2018 price:", symbol, str(e)[:120])
        return None
    db.set_setting(f"{tax_lots.FMV_KEY}{symbol}", json.dumps({"v": v, "at": datetime.now(timezone.utc).isoformat(timespec="minutes")}))
    return v


def tax_inputs(profile) -> dict:
    """What the tax report is worked out from: the saved trades, each company's bonuses and splits, 31 Jan 2018
    prices, today's prices and the holdings."""
    uid = profile["id"]
    data = tax_lots.load(uid)
    # a price the user typed in wins over the one in a broker's file
    trades = [{**t, "fmv": None} if t.get("fmv") and tax_lots.lot_key(t) in data["fmv"] else t for t in data["trades"]]
    today = datetime.now(IST).date()
    syms = sorted({t["sym"] for t in trades if t.get("sym")})
    acts: dict[str, list[dict]] = {}
    # bonuses and splits only change lots from tradebooks (a tax P&L line already shows them), and the 31 Jan 2018
    # price of shares held then: a tax P&L of recent years needs no company's history
    need = sorted({t["sym"] for t in trades if t.get("sym") and (t.get("src") != "pnl" or t["d"] <= tax_lots.GF_DATE)})
    left = 0
    if need:
        corp_actions.prefetch("IN", need)
        # every company's bonuses and splits are in before the first report is drawn: with only the first eight, the lots of
        # the rest were counted in the wrong shares, and the page said nothing until its next visit (RC3M-006)
        _corp_histories(uid, need, today, sync=TAX_CA_NOW, wait=TAX_CA_WAIT)
        left = sum(1 for s in need if not corp_actions.hist_kept("IN", s))      # asked and not stored: the wait ran out or a feed said no
        cal = corp_actions.load("IN")["rows"]
        acts = {s: [a for a in corp_actions.actions_for("IN", s, None, today, fetch=False, cal=cal) if corp_actions.adjusts(a)] for s in need}
    fmv, fmv_src = {}, {}
    pre = sorted({tax_lots.lot_key(t) for t in trades if t["side"] == "B" and t["d"] <= tax_lots.GF_DATE})
    looked = 0
    # a tradebook buy counted with a tax P&L line has the line's value (tax_lots._covered)
    keys = set(pre)
    in_file = tax_lots.fmv_in_files([t for t in trades if tax_lots.lot_key(t) in keys], acts) & keys
    for k in pre:
        if k in data["fmv"]:
            fmv[k], fmv_src[k] = data["fmv"][k], "yours"
            continue
        if k in in_file:
            fmv_src[k] = "your file"
            continue
        if k not in syms or looked >= FMV_LOOKUPS:
            continue
        looked += 1
        v = fmv_2018(k)
        if v:
            after = 1.0                  # the stored prices are in today's shares: back to the shares of 2018
            for a in acts.get(k, []):
                if a["ex_date"] > tax_lots.GF_DATE:
                    after *= a["factor"]
            fmv[k], fmv_src[k] = round(v * after, 4), "looked up"
    quotes, live = {}, bool(syms) and kite.ready()
    if live:
        try:
            quotes = kite.quote(syms[:500])
        except Exception:
            live = False
    return {"data": data, "trades": trades, "acts": acts, "corp_left": left, "fmv": fmv, "fmv_src": fmv_src, "pre": pre, "quotes": quotes,
            "live": live, "items": holdings.indian(holdings.load(uid)["items"]), "today": today.isoformat(), "business": data["business"],
            "income": tax_total.load_inputs(uid),
            # tax106: the losses carried forward by the filed returns the user confirmed, by the return's year
            "filed": tax_filed.pools(uid)}


def tax_mf(profile) -> dict:
    """The user's mutual fund sales for the tax report (Basic and up), from the Money space."""
    if not allows(profile["_plan"], "mf_gains"):
        return {"rows": [], "names": {}, "years": {}, "allowed": False}
    return {**money_mf.for_tax(profile["id"]), "allowed": True}


def tax_view(profile) -> dict:
    i = tax_inputs(profile)
    mf = tax_mf(profile)
    usr = money_us_routes.for_tax(profile)
    div_in, div_out = money_routes.dividends_split(profile)
    rep = tax_lots.report(i["trades"], i["acts"], i["fmv"], i["quotes"], i["items"], i["today"], i["business"], i["income"],
                          extra=mf["rows"] + usr["rows"], dividends=div_in, more_years=set(usr["years"]), filed=i["filed"])
    rep["names"].update(mf["names"])
    rep["names"].update(usr["names"])
    tax_brokers.name_sales(rep["years"], i["trades"], i["data"]["files"], tax_lots.lot_key)
    # RC2B-005: the 31 Jan 2018 price is asked for shares only. A fund's sale carries its own grandfathered NAV (the Money
    # page for funds asks for a missing one), so it isn't listed here as "price not known" beside its grandfathered line
    rep["pre_2018"] = [k for k in rep["pre_2018"] if k in set(i["pre"])]
    for y in rep["years"]:
        y["mutual_funds"] = mf["years"].get(y["fy"])
        y["dividends_left_out"] = round(div_out.get(y["fy"], 0.0), 2)       # LIVE1B-029: dividends the total doesn't count, said beside it
        y["us"] = {**usr["years"][y["fy"]], "allowed": usr["allowed"], "plan": usr.get("plan")} if y["fy"] in usr["years"] else None
    return {**rep, "corp_left": i["corp_left"], "us_trades": usr["count"], "mf": {"allowed": mf["allowed"], "count": len(mf["rows"]),
                          "plan": PLANS[FEATURE_PLAN["mf_gains"]]["name"]}, "files": i["data"]["files"], "updated_at": i["data"]["updated_at"], "trades": len(i["trades"]),
            "last_trade": max([t["d"] for t in i["trades"] if isinstance(t.get("d"), str)] + [b["last"] for b in i["business"]], default=None),
            "business_lines": int(sum(b["trades"] for b in i["business"])),
            "prices": i["live"], "prices_at": _prices_at([q for q in i["quotes"].values() if q], True) if i["live"] else None,
            "fmv": {k: {"value": i["fmv"].get(k), "source": i["fmv_src"].get(k)} for k in i["pre"]},
            "max_trades": tax_lots.MAX_TRADES,
            "filed": tax_filed.view(profile["id"]),          # tax106: the filed returns confirmed, with their losses
            # DH-003: the year being filed as one "payable now" figure, with the interest (Pro: it needs Tax tools' payments)
            "payable": money_routes.payable_for_report(profile, i) if rep["years"] else None}


@app.get("/tax")
def tax_report(profile=Depends(family.person_profile)):
    """The tax report: realised capital gains per financial year with the estimated tax, the exemption used, the
    set-off, intraday kept apart, and open lots below cost at today's prices. An estimate, not tax advice."""
    return ok(tax_view(profile))


TAX_TOO_BIG = "Split the tradebook by year and upload each one."


@app.post("/tax/import", openapi_extra={"requestBody": {"content": {
    "application/json": {"schema": TaxImportReq.model_json_schema()},
    "application/octet-stream": {"schema": {"type": "string", "format": "binary"}}}}})
async def tax_import(request: Request, filename: str = Query("", max_length=200), mode: Literal["replace", "add"] = Query("add"),
                     profile=Depends(family.person_profile)):
    """Read a tradebook, a tax P&L file or the ZIP of them from the user's broker (or a plain CSV of trades) and save
    its trades with the ones already uploaded, duplicates dropped. Lines that can't be read are listed with the reason.

    The file comes as the request body itself (10 MB at most, 20 MB for an F&O, commodity or currency file; the file
    name and mode in the query), which the page sends, or as base64 in JSON ({filename, data, mode}), the older way."""
    body = await request.body()             # the guard has already held the body to its size
    if request.headers.get("content-type", "").split(";")[0].strip().lower() == "application/json":
        try:
            req = TaxImportReq.model_validate_json(body)
        except ValidationError as e:
            raise RequestValidationError(e.errors(include_url=False, include_context=False)) from None
        filename, mode = req.filename, req.mode
        data = upload_bytes(req.data, TAX_TOO_BIG, tax_cap(filename))
    else:
        cap = tax_cap(filename)
        if len(body) > cap:
            err(413, "file_too_big", f"That file is larger than {cap // (1024 * 1024)} MB. {TAX_TOO_BIG}")
        data = body
    return await run_in_threadpool(tax_import_file, profile, data, filename, mode)


def tax_cap(filename: str) -> int:
    """The biggest file the tax import takes: an F&O, commodity or currency file (by its name) runs larger."""
    return holdings_file.FNO_MAX_BYTES if holdings_file.business_kind(filename) and not re.search(r"(?i)\.zip$", filename or "") else holdings_file.TAX_MAX_BYTES


def tax_import_file(profile, data: bytes, filename: str, mode: str) -> dict:
    throttle(profile, "tax_import", 40, 3600, "That's a lot of uploads in an hour. Try again a little later.")
    try:
        parsed = holdings_file.parse_trades(data, filename)
    except holdings_file.FileError as e:
        err(400, "bad_file", str(e))
    trades, missed = tax_match(parsed["trades"])
    trades = tax_brokers.stamp(trades, parsed["broker"])
    try:
        div_added = money_routes.import_from_tax_file(profile, data, filename)     # a tax P&L's dividend sheet, if it has one
    except holdings_file.FileError as e:
        err(400, "bad_file", str(e))
    before = tax_lots.load(profile["id"])
    old = [] if mode == "replace" else before["trades"]
    merged, added, dup = tax_lots.merge(old, trades)
    over = max(0, len(merged) - tax_lots.MAX_TRADES)
    files = [] if mode == "replace" else before["files"]
    business, b_added, b_replaced, b_same, b_overlaps = tax_lots.merge_business([] if mode == "replace" else before["business"],
                                                                               parsed.get("business") or [])
    # the file's F&O lines as the tax report counts them (the trades its segments hold), not the rows of its sheet (LIVE1C-053)
    lines = sum(b["trades"] for b in parsed.get("business") or []) or \
        sum(f["lines"] for f in parsed.get("files", []) if f["section"] in holdings_file.SEGMENT_NAMES.values())
    if added or b_added or b_replaced:
        files = files + [{"name": (filename or "file")[:80], "broker": parsed["broker"], "kind": parsed["kind"], "trades": added,
                          "fno_lines": lines if (b_added or b_replaced) else 0, "at": datetime.now(timezone.utc).isoformat(timespec="minutes")}]
        tax_lots.save(profile["id"], merged, files, before["fmv"], business)
    elif mode == "replace":
        tax_lots.save(profile["id"], merged, files, before["fmv"], business)
    return ok({"broker": parsed["broker"], "kind": parsed["kind"], "read": len(trades), "added": added, "duplicates": dup,
               "business": {"lines": lines, "added": b_added, "replaced": b_replaced, "same": b_same, "overlap": len(b_overlaps),
                            "years": sorted({b["fy"] for b in parsed.get("business") or []})},
               "over_limit": over, "problems": parsed["problems"][:200], "problem_count": len(parsed["problems"]),
               "not_listed": missed[:50], "skipped": parsed.get("skipped", []) + b_overlaps, "check": parsed.get("check", []),
               "files": parsed.get("files", []), "dividends_added": div_added, "report": tax_view(profile)})


@app.put("/tax/fmv")
def tax_fmv(req: TaxFmvReq, profile=Depends(family.person_profile)):
    """Set (or clear) the 31 Jan 2018 price a share used to grandfather one company's lots bought before 1 Feb 2018."""
    throttle(profile, "tax_edit", 120, 3600, "That's a lot of changes in an hour. Try again a little later.")
    data = tax_lots.load(profile["id"])
    key = req.symbol.strip().upper()
    if not any(tax_lots.lot_key(t) == key and t["d"] <= tax_lots.GF_DATE for t in data["trades"]):
        err(404, "no_lots", f"Your files have no {key} shares bought before 1 Feb 2018.")
    fmv = {k: v for k, v in data["fmv"].items() if k != key}
    if req.fmv:
        fmv[key] = round(float(req.fmv), 4)
    tax_lots.save(profile["id"], data["trades"], data["files"], fmv, data["business"])
    return ok(tax_view(profile))


@app.put("/tax/inputs")
def tax_income(req: TaxInputsReq, profile=Depends(family.person_profile)):
    """Save what the total tax estimate needs for one financial year: the regime, other income (and how much of it
    is salary), deductions under the old regime, the age band and residency. Kept with the user's tax data and
    deleted with it."""
    throttle(profile, "tax_edit", 120, 3600, "That's a lot of changes in an hour. Try again a little later.")
    tax_total.save_inputs(profile["id"], req.fy, req.model_dump(exclude={"fy"}))
    return ok(tax_view(profile))


@app.delete("/tax")
def tax_delete(profile=Depends(family.person_profile)):
    """Delete my tax data: every uploaded trade and file, the income entered for the estimate, and the dividends and
    advance tax figures of the tax tools, at once."""
    tax_lots.delete(profile["id"])
    tax_total.delete_inputs(profile["id"])
    money_routes.delete_all(profile["id"])
    tax_filed.delete(profile["id"])
    return {"deleted": True}


@app.get("/tax/export")
def tax_export_file(fy: int = Query(..., ge=2000, le=2100), format: str = Query("csv", pattern="^(csv|xlsx|pdf)$"),
                    profile=Depends(family.person_profile)):
    """One financial year's report as a CSV or an Excel file (every realised line) or a PDF summary. Basic and up (FREE-TIER: the report on screen is
    for everyone; a Free account in the grace still downloads, plans.allows_for)."""
    if not allows_for(profile, "tax_export"):
        upgrade(f"The tax report's CSV and PDF downloads are on the {PLANS[FEATURE_PLAN['tax_export']]['name']} plan. The report on "
                "screen stays free.")
    throttle(profile, "tax_export", 60, 3600, "That's a lot of downloads in an hour. Try again a little later.")
    i = tax_inputs(profile)
    c, equity, units = money_routes.tax_computed(profile, i)
    y = tax_lots.years_with_total([fy], equity, c["intraday"], instrument_kinds.bucket_rows(units, c["names"]), units, c["names"],
                                  i["business"], i["income"], money_routes.dividends_for_tax(profile), limit=None, filed=i.get("filed"))[fy]
    name = f"stratlab-tax-{y['label'].replace(' ', '-')}"
    paid = None                    # tax106: the taxes paid and what is still to pay, where the plan has them (Tax tools' amounts)
    if tax_pass.allows(profile, "tax_tools") and money_advance_tax.load(profile["id"])["years"].get(fy):
        try:
            paid = money_routes._advance_year(profile, fy, i).get("standing")
        except Exception as e:
            print("tax export taxes paid:", type(e).__name__)
    refunds.downloaded(profile, refunds.TAX_FILE)
    if format == "pdf":
        below = tax_lots.below_cost(c["open"], i["quotes"], i["today"]) if fy == tax_lots.fy_of(i["today"]) else None
        return Response(tax_export.to_pdf(y, c["names"], below, paid), media_type="application/pdf",
                        headers={"Content-Disposition": f'attachment; filename="{name}.pdf"'})
    if format == "xlsx":
        return Response(tax_export.to_xlsx(y, y["rows"], c["names"], paid), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        headers={"Content-Disposition": f'attachment; filename="{name}.xlsx"'})
    return Response(tax_export.to_csv(y, y["rows"], c["names"], paid), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{name}.csv"'})


def company_deck_reads(sym: str, region: str, base: dict) -> dict:
    """cdeck2b (company plan 6.3, one click): the reads a company's deck is missing (its business read, its report card), as callables
    the company engine's reads.py runs in the background within its shared daily budget. They are stored for everyone and count as the
    deck itself, never as the reader's AI reads. Empty when nothing is missing. Never raises."""
    try:
        from .company_engine import reads as company_reads
        want = company_reads.missing(region, sym, base.get("docs"))
        if company_reads.filings_missing(region, sym):     # cdeck3b: the pledge, results XBRL and related parties, read with the click
            want.append("filings")
        # rm199: the company's own page when none is stored, and its peers' pages not stored (the peers page), by the same rules
        pages = company_reads.page_runners(region, sym)
        # depth210: its industry's own measures' sources not read for it (its updates filed with the exchange, its results presentation)
        from .company_engine import measure_reads
        pages = {**pages, **measure_reads.runners(region, sym)}
    except Exception as e:
        print("company deck reads: not checked:", type(e).__name__, str(e)[:120])
        return {}
    if not want:
        return pages
    us = region == "US"
    key = f"US:{sym}" if us else sym
    p = base.get("p") or {}

    def documents():
        if us:
            reads = deepdive.read_us(sym, p.get("name") or sym, p.get("about") or "", base["docs"], sec_feed, (_gemini, _anthropic),
                                     industry.measures(p, sym), years=2)
        else:
            reads = deepdive.read(sym, p.get("name") or sym, p.get("about") or "", base["docs"], deep_docs, (_gemini, _anthropic),
                                  industry.measures(p, sym), company_hosts(p), years=2)
        reads["problems"] = [public_text(x) for x in deepdive.customer_problems(reads["problems"])]
        reads["years"] = 2
        deepdive.store(key, reads)

    def card():
        if us:
            got = report_card.read_us(sym, p.get("name") or sym, base["docs"], sec_feed, (_gemini, _anthropic), deepdive._fye(p), 2)
        else:
            got = report_card.read(sym, p.get("name") or sym, base["docs"], deep_docs, (_gemini, _anthropic), company_hosts(p), 2)
        got["problems"] = [public_text(x) for x in deepdive.customer_problems(got["problems"])]
        report_card.store(key, got)
    def filings():
        company_reads.read_filings(region, sym)
    return {**pages, **{k: fn for k, fn in (("documents", documents), ("card", card), ("filings", filings)) if k in want}}


def company_deck_audience(profile: dict) -> str:
    """cdeck2b: who clicked, for page 13 of the company deck (what the price assumes: COMPANY_ASSUMES_AUDIENCE, default admin only)."""
    try:
        from .company_engine.docs.sections import assumes as company_assumes
        from . import plans as _plans
        return company_assumes.audience_of({"plan": _plans.plan_of(profile)}, admin.is_admin(profile))
    except Exception:
        return ""


@app.get("/research/deep/{symbol}/deck")
def deep_dive_deck(symbol: str, region: str = "IN", format: str = "pptx", profile=Depends(current_profile)):
    """The deep dive as a deck, PowerPoint or PDF (the same slides): numbers, business, plans, report card and
    checklist, with sources."""
    region = deep_region(region)
    sym = deep_symbol(symbol, region)
    base = deep_base(sym, region)
    # price102: Free's one deck a month is a theme's PDF; a company's deck is Basic's (plans.DECK_RULES), refused before anything counts
    if (why := deck_refusal(profile, "company", "pdf" if format == "pdf" else "pptx")) and not deck_pass.active_until(profile["id"], region, sym):
        upgrade(why, "deck_limit")
    marks = {k: check_deep(profile, k, sym, region) for k in ("deepdive", "deck")}   # both limits before either counts

    def count() -> None:
        # rm199: counted once a file is sent (as a theme's deck is), never for a 202 or a refusal (no figures stored, no build passing)
        for k, mark in marks.items():
            if mark:
                db.add_usage(profile["id"], k)
                db.add_usage(profile["id"], mark)
    # rm199 (the owner: "scrap the old one fully and let the new one take over everything"): the company engine's deck only (company
    # plan 6.1). "v2" (the default): the best graded version, 202 while its reads or its build run (DeepDive.tsx asks again);
    # "last_good" (the rollback): the last passing build only. Never today's deck: no figures stored (404) or no build passing (503) is
    # said plainly.
    md = company_serve.served_mode(region, sym)
    last_good = md == "last_good"
    fmt_ = "pdf" if format == "pdf" else "pptx"
    name = (base.get("p") or {}).get("name") or sym
    # cdeck2b (company plan 6.3): one click. The engine's deck never asks the reader to press another button: the reads it is missing
    # start with the click (rm199: the company's own page and its peers' pages too, when they are not stored)
    if not last_good and (runners := company_deck_reads(sym, region, base)):
        company_serve.start_reads(region, sym, runners)        # the click waits for them (202 meanwhile)
    aud = company_deck_audience(profile)
    got = company_serve.v2_file(region, sym, fmt_, name, last_good=last_good, **({"audience": aud} if company_serve.wide(aud) else {}))
    if isinstance(got, dict):
        return JSONResponse(status_code=202, content=got, headers={"Retry-After": str(got.get("retry_after") or 10)})
    if isinstance(got, bytes):
        out = engine_door.answer(got, company_serve.MIME[fmt_], f"{sym}-deep-dive.{fmt_}")
        count()
        deck_pass.downloaded(profile["id"], region, sym, fmt_)
        refunds.downloaded(profile, refunds.PLAN_FILE)
        return out
    got = got if isinstance(got, company_serve.Final) else company_serve.not_ready(name, sym)
    err(got.status, got.code, got.message)


WORKBOOK_LOCK = ("A company's Excel model is on {plan}, as its slide deck is: its statements, ratios as live formulas, the industry's "
                 "measures, valuation and sources. It counts as that company's deck of the month.")


def own_figures(dcf: str, dcffull: str) -> dict | None:
    """What a reader typed in "Value it yourself" (dcf_own.asked), refused in words when a figure is outside its box's limits; None when nothing was."""
    if not (dcf or dcffull):
        return None
    from . import dcf_own                          # with the engine's Excel sheets: read in only when a reader's figures come
    try:
        return dcf_own.asked(dcf, dcffull)
    except dcf_own.OwnError as e:
        err(400, "bad_input", str(e))


@app.get("/research/deep/{symbol}/workbook")
def deep_dive_workbook(symbol: str, region: str = "IN", dcf: str = Query("", max_length=600), dcffull: str = Query("", max_length=600), profile=Depends(current_profile)):
    """feat207xls: the company's model as an Excel workbook (company_engine/docs/workbook.py): its statements a year, the quarters, every
    ratio as a live formula over the statement cells, the industry's own measures, valuation (and, for the deck's page-13 audience, the
    deck's grid of what the price assumes), a basic and a full DCF filled in for every reader (rel217) and the source of every figure. Built from
    the version the deck serves; a company whose ten-year statements are not kept yet has them read first (R217), no other read is started. The
    plan rules are a company deck's (plans.DECK_RULES: Basic and Pro), and it
    counts as the company's deck of the month, so its PDF, PowerPoint and workbook are one deck; counted only once a file is sent.
    `dcf`, `dcffull`: what the reader typed in "Value it yourself", as that page's address holds it, typed into the DCF sheets (dcf_own.py)."""
    region = deep_region(region)
    sym = deep_symbol(symbol, region)
    own = own_figures(dcf, dcffull)
    if deck_refusal(profile, "company", "pdf") and not deck_pass.active_until(profile["id"], region, sym):
        from .plans import plan_of
        upgrade(WORKBOOK_LOCK.format(plan=bigger_plan(plan_of(profile), "decks_per_month") or "Basic"), "deck_limit")
    marks = {k: check_deep(profile, k, sym, region) for k in ("deepdive", "deck")}   # both limits before either counts
    name = ""
    try:
        from .company_engine import inputs as company_inputs
        name = str((company_inputs.page_facts(region, sym) or {}).get("name") or "")
    except Exception:
        name = ""
    usd: tuple = (None, None)
    if region == "IN":
        try:                                   # the stored rate only (never a read): the market value in dollars beside rupees
            got = pricing.rates().get("USD")
            usd = (float(got), pricing.rate_at("USD")) if got else (None, None)
        except Exception:
            usd = (None, None)
    if not _long_held(region, sym):
        # R217 (the owner, 24 Dec: "all sheets in it are empty"): a company nobody has opened holds its few public-page years only, with no
        # balance sheet or cash flow lines; its statements are read now, as a deck's click reads them. A busy source: what is stored is sent
        try:
            deep_base(sym, region)
        except HTTPException:
            pass
    md = company_serve.served_mode(region, sym)
    if own:
        from . import dcf_own
        try:
            got = dcf_own.workbook(region, sym, name, own, audience=company_deck_audience(profile), last_good=md == "last_good", usd=usd)
        except dcf_own.OwnError as e:
            err(400, "bad_input", str(e))
    else:
        got = company_serve.v2_workbook(region, sym, name, audience=company_deck_audience(profile), last_good=md == "last_good", usd=usd)
    if isinstance(got, dict):
        return JSONResponse(status_code=202, content=got, headers={"Retry-After": str(got.get("retry_after") or 10)})
    if isinstance(got, bytes):
        out = engine_door.answer(got, company_serve.XLSX_MIME, f"{sym}-model.xlsx", {"Cache-Control": "private, no-store"})
        for k, mark in marks.items():
            if mark:
                db.add_usage(profile["id"], k)
                db.add_usage(profile["id"], mark)
        deck_pass.downloaded(profile["id"], region, sym, "xlsx")
        refunds.downloaded(profile, refunds.PLAN_FILE)
        return out
    got = got if isinstance(got, company_serve.Final) else company_serve.workbook_not_ready(name, sym)
    err(got.status, got.code, got.message)


@app.get("/research/deep/{symbol}/web")
def deep_dive_web(symbol: str, region: str = "IN", open: bool = False, profile=Depends(current_profile)):
    """cdeck4b (company plan 2.1, phase 4): the company deck's facts as the company page draws them (the web page DocSpec, its scenes and
    the results-day note), only while the company is on the engine's v2 mode; otherwise {"engine_mode"} and the page shows as it does
    today. It is the deck on the page, so it follows the deck's rules: a plan that makes company decks (plans.deck_refusal), counted as
    the company's deck this month (one mark per company a month, shared with the PDF and the PowerPoint): a reader whose deck of the
    company is not counted yet, on a plan with a monthly cap, is asked first ({"ask": true}) and counted only when they open it
    (`open=1`). Built from what is stored only: no live read; the reads of its business and calls are the deck's click's, and only its
    industry measures' sources not read yet are queued behind it, once (depth210: measure_reads)."""
    region = deep_region(region)
    sym = deep_symbol(symbol, region)
    md = company_serve.served_mode(region, sym)          # rm199: "v2" or "last_good" (the rollback): the engine's page either way
    bought = deck_pass.active_until(profile["id"], region, sym) is not None          # follow211
    if deck_refusal(profile, "company", "pdf") and not bought:
        return ok({"engine_mode": "v2", "locked": True})
    mark = f"deck:{region}:{sym}"
    counted = bought or admin.is_admin(profile) or decks_limit(profile) is None or bool(db.count_usage(profile["id"], mark, month_start_iso()))
    if not counted:
        if not open:
            return ok({"engine_mode": "v2", "ask": True})
        if got := check_deep(profile, "deck", sym, region):
            db.add_usage(profile["id"], "deck")
            db.add_usage(profile["id"], got)
    got = company_serve.v2_web(region, sym, "", audience=company_deck_audience(profile), last_good=md == "last_good")
    if got.get("preparing"):
        return JSONResponse(status_code=202, content=got, headers={"Retry-After": str(got.get("retry_after") or 10)})
    return ok(got)


# ---------- feat207cmp: a comparison of two to four companies (company_engine/compare) ----------
def compare_symbols(symbols: str, region: str) -> list[str]:
    """The companies of a comparison, in the reader's order, each as its deep dive names it; 2 to 4 of them, all of `region` (one region
    a comparison: the route takes one), else a plain 400."""
    from .company_engine.compare import doc as compare_doc
    out: list[str] = []
    for raw in str(symbols or "").split(","):
        raw = raw.strip()
        if not raw:
            continue
        sym = deep_symbol(raw, region)
        if sym and sym not in out:
            out.append(sym)
    if not compare_doc.LEAST <= len(out) <= compare_doc.MOST:
        err(400, "compare_count", f"Pick {compare_doc.WORDS_N[compare_doc.LEAST].lower()} to {compare_doc.WORDS_N[compare_doc.MOST].lower()} "
                                  "different companies to compare.")
    return out


def compare_mark(region: str, syms: list[str]) -> str:
    """A comparison counts as one deck of the month (the companies in any order: one set, one mark), as a theme's deck does."""
    return f"deck:compare:{region}:{'+'.join(sorted(syms))}"


@app.get("/research/compare/deck")
def compare_deck(symbols: str, region: str = "IN", format: str = "pdf", profile=Depends(current_profile)):
    """feat207cmp: two to four companies of one region side by side, one deck (PDF or PowerPoint, as a company's deck): each company's own
    model from the company engine, its figures as its own deck prints them. A plan that makes company decks (plans.deck_refusal); counted as
    one deck of the month once the file is sent (the same set again this month, in either format, counts nothing more). 202 while a
    company's build runs; a company that cannot be compared yet is named."""
    from .company_engine import serve as company_serve
    from .company_engine.compare import serve as compare_serve
    region = deep_region(region)
    syms = compare_symbols(symbols, region)
    fmt_ = "pdf" if format == "pdf" else "pptx"
    if why := deck_refusal(profile, "company", fmt_):
        upgrade(why, "deck_limit")
    mark = check_deep(profile, "deck", syms[0], region, mark=compare_mark(region, syms))
    got = compare_serve.v2_file(region, syms, fmt_, {s: s for s in syms}, audience=company_deck_audience(profile))
    if isinstance(got, dict):
        return JSONResponse(status_code=202, content=got, headers={"Retry-After": str(got.get("retry_after") or 10)})
    if isinstance(got, bytes):
        out = engine_door.answer(got, company_serve.MIME[fmt_], f'{"-vs-".join(syms)}-comparison.{fmt_}')
        if mark:
            db.add_usage(profile["id"], "deck")
            db.add_usage(profile["id"], mark)
        refunds.downloaded(profile, refunds.PLAN_FILE)
        return out
    got = got if isinstance(got, company_serve.Final) else company_serve.Final(503, "compare_not_ready", "The comparison couldn't be made just now.")
    err(got.status, got.code, got.message)


@app.get("/research/compare/web")
def compare_web(symbols: str, region: str = "IN", open: bool = False, profile=Depends(current_profile)):
    """feat207cmp: the comparison as a web page (the deck's own sections, drawn as the company page draws its deck). It is the deck on the
    page, so it follows the deck's rules: a plan without company decks gets {"locked"}; a reader whose month has not counted this set yet,
    on a plan with a monthly cap, is asked first ({"ask"}) and counted only when they open it (`open=1`)."""
    from .company_engine.compare import serve as compare_serve
    region = deep_region(region)
    syms = compare_symbols(symbols, region)
    if deck_refusal(profile, "company", "pdf"):
        return ok({"locked": True, "symbols": syms})
    mark = compare_mark(region, syms)
    counted = admin.is_admin(profile) or decks_limit(profile) is None or bool(db.count_usage(profile["id"], mark, month_start_iso()))
    if not counted:
        if not open:
            return ok({"ask": True, "symbols": syms})
        if got := check_deep(profile, "deck", syms[0], region, mark=mark):
            db.add_usage(profile["id"], "deck")
            db.add_usage(profile["id"], got)
    got = compare_serve.v2_web(region, syms, {s: s for s in syms}, audience=company_deck_audience(profile))
    if got.get("preparing"):
        return JSONResponse(status_code=202, content=got, headers={"Retry-After": str(got.get("retry_after") or 10)})
    return ok({**got, "symbols": syms})


@app.post("/research/deep/{symbol}/card")
def deep_dive_card(symbol: str, refresh: bool = False, region: str = "IN", years: int = 2, profile=Depends(current_profile)):
    """The management report card: targets management gave (India: on earnings calls; US: in earnings releases),
    checked against the reported numbers."""
    region = deep_region(region)
    us = region == "US"
    sym = deep_symbol(symbol, region)
    key = f"US:{sym}" if us else sym
    years = deep_years(years)
    base = deep_base(sym, region, years)
    use_deep(profile, "deepdive", sym, region)
    if deepdive.current(report_card.stored(key), base["docs"]) and not refresh:
        return ok(deep_view(sym, base))
    kind = "earnings_release" if us else "transcript"
    if not any(d["kind"] == kind for d in base["docs"]):
        err(404, "no_calls", f"No earnings release was found for this company in the last {years} years." if us
            else f"No earnings-call transcript was found for this company in the last {years} years.")
    p = base["p"]
    with deep_ai_slot(profile):
        try:
            if us:
                card = report_card.read_us(sym, p.get("name") or sym, base["docs"], sec_feed, (_gemini, _anthropic), deepdive._fye(p), years)
            else:
                card = report_card.read(sym, p.get("name") or sym, base["docs"], deep_docs, (_gemini, _anthropic), company_hosts(p), years)
        except report_card.NoCalls as e:          # nothing read, nothing charged
            # in words a reader can use: why, and that nothing was used up; no web addresses or raw errors (R96)
            detail = "; ".join(public_text(x) for x in deepdive.customer_problems(e.problems)[:2])
            err(422, "no_readable_calls", ("StratLab couldn't read any of this company's earnings releases, " if us
                                           else "StratLab couldn't read any of this company's earnings-call transcripts, ")
                + "so there's no report card for it yet" + (f" ({detail})" if detail else "") + ". This didn't use any of your AI reads.")
        except AIBusy as e:
            err(503, "ai_busy", str(e))
        except AIError as e:
            err(422, "ai_failed", str(e))
        card["problems"] = [public_text(x) for x in deepdive.customer_problems(card["problems"])]
        report_card.store(key, card)
        db.add_usage(profile["id"], "research_ai")
    return ok(deep_view(sym, base))


# ---------- the public strategy library ----------
@app.post("/notebooks/{nid}/experiments/{version}/library")
def publish_to_library(nid: str, version: int, req: LibraryReq, profile=Depends(current_profile)):
    """Publish this experiment's rules with its verdict. Publishing again updates the same entry."""
    nb = get_notebook(profile, nid)
    exps = list(nb.get("experiments") or [])
    exp = next((e for e in exps if e["v"] == version), None)
    if exp is None:
        err(404, "not_found", "Test not found.")
    if (exp.get("instrument") or {}).get("market") == "CSV":
        err(400, "library_upload", "Strategies tested on uploaded data can't go in the library: nobody else has that data to re-test on.")
    if library.reserved_author(req.author) and not admin.is_admin(profile):
        err(400, "author_reserved", "That name is StratLab's own. Pick another.")
    throttle(profile, "library_publish", 20, 86400, "You've published a lot today. Try again tomorrow.")
    old = library.load(exp.get("library") or "")
    had = old["id"] if old and old.get("owner") == profile["id"] else None   # a pointer to a removed entry isn't one
    e = library.entry(nb, exp, profile["id"], req.author, req.description, entry_id=had)
    if had:
        e["copies"], e["published_at"] = old.get("copies", 0), old.get("published_at", e["published_at"])
    e = library.carry_moderation(old if had else None, e)
    library.save(e)
    cur = get_notebook(profile, nid)          # an entry made meanwhile is kept; ours is taken down again
    now = next((x for x in cur.get("experiments") or [] if x["v"] == version), None)
    if now is None:
        if not had:
            library.remove(e["id"])
        err(404, "not_found", "Test not found.")
    other = now.get("library")
    if not had and other and other != e["id"] and library.load(other):
        library.remove(e["id"])
        e = library.load(other) or e
    else:
        now["library"] = e["id"]
        save_notebook(profile, cur)
    return library.public(e, profile["id"])


@app.get("/library")
def browse_library(market: str = "", verdict: str = "", q: str = "", sort: str = "hold", official: bool = False, whose: str = "",
                   profile=Depends(current_profile)):
    """The library's entries. `whose`: "official" StratLab's own, "users" only those people published (R15, owner: "in everyone don't show
    stratlab ones"), anything else both; `official=true` is the older spelling of "official"."""
    whose = "official" if official else whose

    def mine(e):
        return whose not in ("official", "users") or bool(e.get("official")) == (whose == "official")
    shown = library.same_hold([e for e in library.all_entries() if library.visible(e, profile["id"]) and mine(e)])
    rows = library.search(shown, market.upper()[:10], verdict[:12], q[:80], sort)
    return {"entries": [library.public(e, profile["id"]) for e in rows[:200]], "total": len(rows),
            "reasons": library.REASONS, "markets": library.market_counts(shown)}


def visible_entry(eid: str, profile) -> dict:
    e = library.load(eid)
    if not e or not (library.visible(e, profile["id"]) or admin.is_admin(profile)):
        err(404, "not_found", "That strategy isn't in the library any more.")
    return e


@app.get("/library/dots")
def library_dots(profile=Depends(current_profile)):
    """StratLab's own rules as the few figures the Trade home draws (Release 241): each one's return after costs beside holding, without the
    rules, the checks and the text of the whole library. From the entries kept in memory for a minute (library.public_entries)."""
    out, never = [], {}
    for e in library.public_entries():
        st, gap = e.get("stats") or {}, library.versus_hold(e)
        if library.ran(e) is False or not isinstance(st.get("ret"), (int, float)):
            never[e.get("market") or ""] = never.get(e.get("market") or "", 0) + 1      # counted, so every page says one number of rules
            continue
        out.append({"id": e["id"], "name": e["name"], "market": e.get("market"), "ret": max(st["ret"], -100.0), "hold": st.get("buy_hold"),
                    "gap": (gap or {}).get("gap"), "mdd": st.get("mdd"), "trades": st.get("trades"), "label": (library.restated(e) or {}).get("label")})
    return {"rules": out, "tested": len(library.public_entries()), "never": never}


@app.get("/library/{eid}")
def library_entry(eid: str, profile=Depends(current_profile)):
    return library.public(visible_entry(eid, profile), profile["id"])


@app.post("/library/{eid}/report")
def report_library_entry(eid: str, req: ReportReq, profile=Depends(current_profile)):
    """Flag an entry for the site owner. Several reports hide it until it's reviewed."""
    e = visible_entry(eid, profile)
    if e.get("owner") == profile["id"]:
        err(400, "own_entry", "This is your own strategy. Take it down instead if it shouldn't be here.")
    throttle(profile, "library_report", 20, 86400, "You've sent a lot of reports today. Thanks; try again tomorrow.")
    e = library.report(e, profile["id"], req.reason)
    library.save(e)
    return {"reported": True, "hidden": bool(e.get("hidden"))}


@app.post("/library/{eid}/copy")
def copy_from_library(eid: str, profile=Depends(current_profile)):
    """Put the rules in a new notebook of your own, ready to re-test."""
    e = visible_entry(eid, profile)
    if not e.get("strategy"):
        err(404, "not_found", "That strategy isn't in the library any more.")
    inst = (e.get("instrument") or {}).get("id")
    nb = {"name": e["name"][:80], "question": e.get("question") or e.get("description") or "",
          "notes": f"Copied from the strategy library: \"{e['name']}\" by {e.get('author')}. Its verdict there: {(e.get('verdict') or {}).get('headline', '')}",
          "strategy": {**e["strategy"], "name": e["name"][:80]}, "instrument": instrument_summary(inst) if inst else None,
          "experiments": [], "summary": research.summary([])}
    if e.get("group"):
        nb["group"] = e["group"]
    out = save_notebook(profile, nb)
    if e.get("owner") != profile["id"]:
        library.add_copy(eid)
    return out


@app.delete("/library/{eid}")
def unpublish_from_library(eid: str, profile=Depends(current_profile)):
    e = library.load(eid)
    if not e:
        return {"deleted": True}
    if e.get("owner") != profile["id"] and not admin.is_admin(profile):
        err(403, "not_yours", "Only the author can take this strategy down.")
    library.remove(eid)
    return {"deleted": True}


@app.delete("/notebooks/{nid}/experiments/{version}/share")
def unshare_experiment(nid: str, version: int, profile=Depends(current_profile)):
    nb = get_notebook(profile, nid)
    exps = list(nb.get("experiments") or [])
    exp = next((e for e in exps if e["v"] == version), None)
    if exp is None:
        err(404, "not_found", "Test not found.")
    public.unpublish(exp.pop("public", None))
    nb["experiments"] = [exp if e["v"] == version else e for e in exps]
    save_notebook(profile, nb)
    return {"shared": False}


SHARED_LINK_CACHE = "public, max-age=60"      # a shared link someone turns off must stop being served within a minute
PUBLIC_LIBRARY_HEADERS = {"Cache-Control": "public, max-age=300"}


@app.get("/public/library")
def public_library(market: str = "", verdict: str = "", q: str = "", sort: str = "hold", limit: int = 100):
    """StratLab's own library strategies, readable without an account: the rules that were tested and the verdict each
    earned, as the app's own backtest gave it. Only entries StratLab published itself and that are not hidden; a user's
    published strategy is never listed here (signed-in people see those in /library)."""
    rows = library.search(library.public_entries(), market.upper()[:10], verdict[:12], q[:80], sort)
    cap = max(1, min(limit, 200))
    return JSONResponse({"entries": [library.public_view(e) for e in rows[:cap]], "total": len(rows), "reasons": library.REASONS,
                         "markets": library.market_counts(library.public_entries())},
                        headers=PUBLIC_LIBRARY_HEADERS)


@app.get("/public/library/{eid}")
def public_library_entry(eid: str):
    e = next((x for x in library.public_entries() if x.get("id") == eid), None)
    if not e:
        err(404, "not_found", "That strategy isn't in StratLab's public library.")
    return JSONResponse(library.public_view(e), headers=PUBLIC_LIBRARY_HEADERS)


@app.get("/public/v/{token}")
def public_verdict(token: str):
    snap = public.load(token)
    if not snap:
        err(404, "not_found", "This link was turned off or never existed.")
    # the link's card picture, so the page names it as its preview image too (DA-034); since auto105 every link has one (the server
    # draws it when the browser sent none)
    return {**snap, "image": True}


@app.get("/v/{token}.png")
def public_verdict_image(token: str):
    png = public.image(token)
    if not png:
        # auto105: a link whose browser sent no card of its own gets one drawn by the server from its snapshot (kept in memory)
        snap = public.load(token)
        if not snap:
            err(404, "not_found", "No image for this link.")
        png = share_card.verdict_card(token, snap)
    return Response(content=png, media_type="image/png", headers={"Cache-Control": "no-cache"})


@app.get("/v/{token}")
def public_verdict_page(token: str, request: Request):
    snap = public.load(token)
    if not snap:
        # a notice that the link isn't available, not the landing page in silence (R11C-015, R11D)
        return HTMLResponse(public.gone_html(), status_code=404, headers=public.GONE_HEADERS)
    shared = request.query_params.get("from") == "share"
    if shared:                                   # auto105: people who came from a shared link, counted (robots left out)
        growth.count_share_visit("v", request.headers.get("user-agent"))
    # not kept by the CDN: a link turned off is a 404 at once, not a cached page for another half minute (DA-035)
    return HTMLResponse(public.preview_html(token, snap, True, from_share=shared), headers={"Cache-Control": "no-cache"})


# ---------- company fact cards: an image and a public link that previews as it ----------
def company_card(market: str, symbol: str) -> dict:
    hit = company_cards.find(market, symbol)
    if not hit and stock_pages.list_degraded(company_cards._region(market)):     # seo172
        err(503, "busy", "Company pages are briefly unavailable. Try again in a minute.")
    if not hit:
        err(404, "not_found", "There's no public page for that company to share.")
    region, sym, co = hit
    try:
        f = stock_page_store.get(region, sym, co)
    except stock_pages.Busy:
        err(503, "busy", "The company's facts are being prepared. Try again in a few minutes.")
    if not f:
        err(404, "no_facts", "There aren't enough facts on this company to make a card yet.")
    return company_cards.card(f, region, sym)


@app.get("/cards/company/{market}/{symbol}")
def company_card_data(market: str, symbol: str, profile=Depends(current_profile)):
    """What a company's share card shows, for the browser to draw: facts from its public page, never AI."""
    return company_card(market, symbol)


@app.post("/cards/company/{market}/{symbol}")
def share_company_card(market: str, symbol: str, req: ShareReq, profile=Depends(current_profile)):
    """Make (or refresh) the user's public link to a company card, with the image the browser drew."""
    throttle(profile, "card_share", 30, 3600, "That's a lot of shared cards in an hour. Try again later.")
    c = company_card(market, symbol)
    token = company_cards.publish(profile["id"], c, req.image, referrals.code_for(profile["id"]))
    return {"token": token, "url": company_cards.url(token), "card": c}


@app.get("/c/{card}.png")
def company_card_image(card: str):
    png = company_cards.image(card)
    if not png:
        err(404, "not_found", "No image for this link.")
    return Response(content=png, media_type="image/png", headers={"Cache-Control": SHARED_LINK_CACHE})


@app.get("/c/{card}")
def company_card_page(card: str):
    c = company_cards.load(card)
    if not c:
        return HTMLResponse(public.gone_html(), status_code=404, headers=public.GONE_HEADERS)
    return HTMLResponse(company_cards.preview_html(card, c, company_cards.has_image(card)), headers={"Cache-Control": SHARED_LINK_CACHE})


# ---------- public company pages, for search engines ----------
def stock_page_facts(region: str, co: dict) -> dict | None:
    """One company's public page from the deep dive's cheap sources: reported numbers, the filings list and daily
    prices. Never AI. None when the sources have no page for it; a source that is down or busy raises."""
    sym = co["sym"]
    checks: dict = {}
    try:
        if region == "US":
            p = sec.with_fx(dict(sec_feed.company(sym)), usd_per)
            quote = us_price_ratios(p, sym)
            kind = stock_pages.FUND_TYPES.get(str(quote.get("type") or "").upper())
            if kind:                      # an ETN filed under its bank's name, a fund: not a company (R6V-001)
                checks["not_company"] = kind
            elif not quote.get("type"):
                # what the ticker is couldn't be read (no quote): a page for a visitor, but not listed in the sitemap until a
                # build knows it isn't a fund (R12-013: GSMT, listed from such a build, answered "GSMT is a fund" when next built)
                checks["type_unread"] = True
            items = [{"at": d["at"], "title": d["title"], "url": d.get("url")} for d in p.get("documents") or []]
            # the exchange the SEC names for this ticker ("Nasdaq"), as an Indian page names NSE (CX2: Apple's page named none)
            exchange, red = p.get("listed_on") or "Listed in the US", None
        else:
            p = with_industry(sym, research_hub.screener.company(co["bse"] or sym))
            if (p or {}).get("about"):
                # e57 (R57): the company's own profile, just read for its page, kept as its description for every theme (theme_routes.
                # keep_profile), so a theme's check never reads the same page again and its membership rests on these words, not its label
                try:
                    from .intel import theme_routes as _theme_routes
                    _theme_routes.keep_profile("IN", sym, p["about"], " > ".join(str(x) for x in p.get("industry_path") or []))
                except Exception as e:
                    print("stock pages: profile not kept for themes:", sym, type(e).__name__, str(e)[:100])
            p = india_lines(sym, p)       # its cash (a theme's enterprise value) and the fixed assets it bought
            try:
                found = filings_feed.announcements(sym)
                # with the exchange's summary and the document itself, so the page names what each filing is and links it (DK-018)
                items = [{"at": i["at"], "title": f"{i['label']}: {i['subject']}" if i.get("subject") else i["label"],
                          "text": i.get("text"), "url": i.get("url")} for i in found]
                red = filings.summarise(found)["red"]
            except Exception:
                items, red = [], None
            exchange = "BSE" if co["bse"] else "NSE"
    except sec.NoNumbers as e:
        # a company on the SEC's list whose results can't be shown (a 20-F filed without structured data, a home-country
        # filer): its price and range still can, on a page that says why there are no numbers (R10V-004: ICICI Bank, IBN)
        if region != "US":
            return None
        p = price_only_company(sym, co, str(e))
        if p is None:
            return None
        checks["no_numbers"] = p["no_numbers"]
        items, exchange, red = [], "Listed in the US", None
    except SourceError as e:
        if e.busy:
            raise
        return None                       # no company page at the source
    trend = prices = listed_on = None
    try:
        # closed sessions only, read after the close settled: the page's price is the last close, with its date, never
        # a session still trading or a cached read from before the close (R6V-002)
        bars = stock_pages.closed_bars(stock_page_bars(region, co), region)
        if bars:
            if region == "IN":
                from .intel.company import listing_day
                listed_on = listing_day(bars)             # a share listed within the year: its first day of trading
            trend, prices = scan.analyse(bars), stock_pages.price_facts(bars, who=(region, sym))
            if prices.get("cut_on"):
                listed_on = None                          # its history begins at a demerger, not at a listing
    except Exception:                     # no prices: the page goes without the price facts
        pass
    close = (prices or {}).get("price")
    us_divs: dict = {}
    if region == "US" and close and not sec.non_common(sym):
        # the ratios at the same close the page shows (the quote read above is the live price), and the dividend yield
        # from the dividends the price history lists for the year to that close: none in the year is a real 0%, a
        # history that couldn't be read is n/a (the filings' dividend line is missing for many foreign filers)
        p = us_split_adjusted(p, sym)
        p = sec.price_ratios(p, close, prices.get("high52"), prices.get("low52"))
        # the app's own dividends list first (its Corporate actions card), so both pages have one yield (R7O-004)
        us_divs = us_page_dividends(sym, close, prices.get("price_at"))
        if us_divs.get("div_yield") is None:
            p["ratios"].pop("Dividend Yield", None)
        else:
            p["ratios"]["Dividend Yield"] = us_divs["div_yield"]
    if region == "US":
        checks.update(us_cap_checks(p, sym))
        if p.get("shares") is None and not p.get("no_numbers"):
            # no market value can be worked out: the page says so (R10V-004); data100: a subsidiary filing in its parent's combined report,
            # whose common shares its parent holds, says that instead
            checks["cap_why"] = p.get("cap_why") or "shares"
        if p.get("filed_with"):
            checks["filed_with"] = p["filed_with"]      # data100: the parent whose combined report it files in ({"cik", "name"})
        if p.get("shares_apart"):
            checks["shares_apart"] = True               # data100: a share count every count of its accounts puts far apart (cap_problem)
        if p.get("shares_agree"):
            checks["shares_agree"] = True               # R213: a count of its own accounts agrees with it (stock_pages.sales_backed)
        if p.get("annual_filed"):
            checks["annual_filed"] = p["annual_filed"]      # when its newest annual report was filed (stock_pages.annual_behind)
            if p.get("annual_form"):
                checks["annual_form"] = p["annual_form"]    # R46: which report (10-K, 20-F, 40-F), for a theme's figure source record
        if "revenue_basis" in p:
            # r60b: the lines the latest year's revenue is read from (sec.revenue_parts); {} when the build read no revenue for that year
            checks["revenue_basis"] = p["revenue_basis"] if isinstance(p["revenue_basis"], dict) else {}
        if close and not sec.non_common(sym):
            # one P/E definition, the app's: the close over earnings per share for the last four reported quarters,
            # else the latest year's, said so (R7V-002, R7V-003); the earnings per share itself, for the app's page
            if p.get("eps_q"):
                checks["eps_q"] = p["eps_q"]            # the filings' quarterly EPS, for the app's results rows (DD-030)
            checks["eps_rule"] = sec.EPS_RULE           # the reading of them this page was built with (stock_pages.eps_rule_due)
            if p.get("interest_shown") is False:
                checks["no_interest"] = True            # no interest expense in the latest annual report (DD-035)
            pe, basis = sec.pe_and_basis(p, close)
            if basis:
                checks.update(pe_basis=basis["basis"], pe_end=basis["end"])
                if checks.get("foreign"):
                    # the profit that P/E is on, in dollars: a foreign filer's market value is checked against it (R8V-001)
                    checks["profit_usd"] = sec.basis_profit(p, basis["basis"])
            if pe and pe > 0:
                checks["eps"] = round(close / pe, 4)
    # (acc113, LIVE20-007) the latest demerger or spin-off the company's corporate actions record: no ratio is made across it
    try:
        from .corp_actions import actions_for
        today_ = datetime.now(timezone.utc).date().isoformat()
        acts = [a for a in actions_for(region, sym, None, fetch=False) if isinstance(a, dict)]
        cut = max((str(a.get("ex_date") or "")[:10] for a in acts
                   if a.get("kind") == "demerger" and str(a.get("ex_date") or "")[:10] <= today_), default="")
        if cut:
            checks["demerger_on"] = cut
    except Exception:
        pass
    nums = deepdive.numbers(p)
    if region == "US":
        _keep_long_us(sym, p, only_kept=True)          # R211: a deck's kept statements move with the page
    # a share listed within the year: its balance sheet predates the issue, so the source's share count stands (LIVE2-025)
    snap = {**screener_summary(p, (prices or {}).get("range_since") if region == "IN" else None), **us_divs}
    if region == "IN":
        from .intel.screener import CAP_RULE
        if cut := stock_pages.parted_in_year(region, sym, (prices or {}).get("price_at")):
            checks["cut_on"] = (prices or {}).get("cut_on")
            checks["level_on"] = cut          # ov30dec: its prices are set level over this demerger (stock_pages.level_due)
        checks["cap_rule"] = CAP_RULE         # LIVE15A-016: built under today's share-count rules (stock_pages.cap_rule_due)
        snap = pre_issue_cap(snap, p, listed_on)
        if not close:
            # no daily candles: the exchange's own close of the market's last session, dated (R7V-004), before the
            # fundamentals source's undated price
            prices = official_page_close(co) or prices
            close = (prices or {}).get("price")
        # the fundamentals source prices its ratios once a day: re-priced at the last close shown on the same page (as the
        # company page does), so the screens' market value and P/E agree with the price beside them
        snap = at_live_price(snap, close, sym, p.get("fetched_at"))
        # the dividend yield as the company page in the app works it out: the regular dividends with an ex-date in the year to
        # the close over the close, the specials apart (app/dividends.py) (R7O-004, R7V-002: TCS 3.08% here against 5.35% in the app);
        # n/a when the dividends couldn't be read, never the last reported year's (another definition)
        snap = {**snap, "div_yield": None, **page_dividends("IN", sym, close, (prices or {}).get("price_at"), co)}
        try:
            # seo208: how many dividends and other actions are stored for it (after the yield above has read its history), so the sitemap
            # lists its dividends and corporate-actions pages without reading every company's history (the screens' gathering keeps them)
            from .corp_actions import actions_for as _acts_for
            acts = [a for a in _acts_for("IN", sym, None, fetch=False) if isinstance(a, dict)]
            checks["acts"] = {"div": sum(1 for a in acts if a.get("kind") == "dividend" and a.get("amount")),
                              "other": sum(1 for a in acts if a.get("kind") not in (None, "dividend"))}
        except Exception:
            pass
        if snap.get("pe") is not None and snap.get("pe_basis") == "ttm":
            from .intel.company import base_effects, pe_one_off_note
            checks["pe_oneoff"] = pe_one_off_note(base_effects(p), p)      # other income lifting one of the four quarters behind the P/E (RC6-012)
    return stock_pages.facts(region, sym, p, nums, snap, trend, prices, items, exchange, red, checks)


def price_only_company(sym: str, co: dict, why: str) -> dict | None:
    """What a public page is built from for a US-listed company with no reported numbers to show (see sec.NoNumbers):
    its name and nothing else, with `why` for the page to say. None when the ticker isn't a company (a fund, an index,
    a note: the quote's own type says so) or has no share price."""
    if why in (sec.NO_RESULTS["fund"], sec.NO_RESULTS["stopped"]):
        return None                       # a fund has no company page; a company that left SEC reporting has no current numbers or page
    try:
        quote = research_hub.yahoo.meta(sec.price_symbol(sym))
    except Exception:
        return None
    if not quote.get("price") or stock_pages.FUND_TYPES.get(str(quote.get("type") or "").upper()) or sec.non_common(sym):
        return None
    try:
        name = sec_feed.listing(sym).get("name")
    except SourceError:
        name = None
    counted = None
    if why in sec.FIRST_YEAR:             # Release 239: its newest report's own share count, so it has a market value from its first year
        try:
            counted = sec_feed.first_shares(sym)
        except SourceError:
            pass
    return {"name": name or co.get("name") or sym, "ratios": {}, "pl": None, "balance": None, "cashflow": None, "quarters": None,
            "industry_path": [], "region": "US", "unit": "$ million", "currency": "USD", "documents": [], "foreign": not counted,
            "no_numbers": why, **(counted or {})}


def official_page_close(co: dict) -> dict | None:
    """An Indian company's official close of the market's last settled session, as page prices ({"price", "price_at",
    "price_basis", "price_official"}); None when the exchange's closing prices for that day aren't stored."""
    day = stock_pages.last_close("IN")[0].isoformat()
    try:
        c = official_close.official(co["bse"] or co["sym"], day, use_quote=False)
    except Exception:
        return None
    return {"price": c, "price_at": day, "price_basis": "close", "price_official": True} if c else None


def india_page_dividends(sym: str, co: dict, fetch: bool = True, listed: bool | None = None) -> list[dict] | None:
    """An Indian company's dividends ([{"date", "amount"}]) as its page reads them: the company's own corporate actions
    list (read again when more than a day old, with `fetch`), and without any list the price history's dividends (with
    `listed`, which follows `fetch` unless given). None when there is no list to go on (a list that was read and holds
    none is [])."""
    try:
        rows = corp_actions.actions_for("IN", sym, corp_job.sources() if fetch else None, fetch=fetch)
        known = bool(corp_actions.hist_load("IN", sym)["at"])
    except Exception:
        rows, known = [], False
    divs = stock_pages.dividend_list(rows, restate=True)
    if divs or known:
        return divs
    if not (fetch if listed is None else listed):
        return None
    try:
        # a price history names no kind; in India a payment is special only by the exchange's word, never by its size
        return stock_pages.dividend_list([{**d, "region": "IN", "symbol": sym} for d in research_hub.yahoo.events(yahoo_in_symbol(sym, co), 800)["dividends"]])
    except Exception:
        return None


def yahoo_in_symbol(sym: str, co: dict | None) -> str:
    return f"{co['bse']}.BO" if (co or {}).get("bse") else f"{sym}.NS"


def page_dividends(region: str, sym: str, close, as_of: str | None, co: dict | None = None, fetch: bool = True) -> dict:
    """A public page's dividend figures (dividends.shown: the regular dividends' yield, the specials apart) from the same dividends list the
    app's company page uses (its Corporate actions card). {} when that list has none to go on. India (`co` given): the company's own list is
    read again when it is more than a day old (R7V-002: TCS's page fell back to another yield when no list was stored), a list that was read is
    a real 0% when it holds no dividend in the year, and without any list the price history's dividends count. `fetch` False: the stored list
    only, no read of any source (a stored page's yield worked out again as it is served, R8O-001)."""
    if not close or not as_of:
        return {}
    if region == "IN" and co is not None:
        divs = india_page_dividends(sym, co, fetch)
        return (dividends.shown(divs, close, as_of) or {}) if divs is not None else {}
    try:
        divs = stock_pages.dividend_list(research_routes.stored_dividends(region, sym), restate=region == "IN")
    except Exception:
        return {}
    return (dividends.shown(divs, close, as_of) or {}) if divs else {}


def page_dividend_yield(region: str, sym: str, close, as_of: str | None, co: dict | None = None, fetch: bool = True) -> float | None:
    """The yield alone (page_dividends); None when there is no list to go on."""
    return page_dividends(region, sym, close, as_of, co, fetch).get("div_yield")


def us_page_dividends(sym: str, close, as_of: str | None) -> dict:
    """A US company's dividend figures as the public page shows them: the app's own dividends list, else the price history's
    dividends, else {} (n/a)."""
    got = page_dividends("US", sym, close, as_of)
    if not got and close and as_of:
        try:
            divs = stock_pages.dividend_list(research_hub.yahoo.events(sec.price_symbol(sym), 800)["dividends"])     # the regular payments beside
            got = dividends.shown(divs, close, as_of) or {}
        except Exception:
            got = {}
    return got


def us_page_dividend_yield(sym: str, close, as_of: str | None) -> float | None:
    """The yield alone (us_page_dividends)."""
    return us_page_dividends(sym, close, as_of).get("div_yield")


def us_cap_checks(p: dict, sym: str) -> dict:
    """What a US page's market value is checked against (stock_pages.cap_problem): the latest twelve months' (or year's)
    revenue in dollars, 0 for a company that reports none; whether its US shares are depositary shares whose ratio to
    ordinary shares couldn't be read; and whether its accounts show dividends paid (a price history with none then
    gives n/a, not 0%)."""
    out: dict = {}
    rate = sec.usd_rate(p)
    if rate and not p.get("no_numbers"):          # (no annual results to show isn't a company with no revenue)
        sales = sec._latest(p.get("pl"), "Sales")
        out["sales_usd"] = round(float(sales or 0) * rate, 2)
    if not sec.non_common(sym) and (p.get("ads_unread") or not p.get("ads_ratio") and "depositary" in str(p.get("share_note") or "")):
        out["cap_unverified"] = True        # depositary shares of an unknown ratio, or a report that couldn't be read now
    if p.get("ads_unread"):
        out["ads_unread"] = True            # Release 237: the SEC was too busy to give the report just then: built again within the hour
    if sec._latest(p.get("cashflow"), "Dividends paid"):
        out["divs_paid"] = True
    if p.get("foreign") is not None:
        out["foreign"] = bool(p["foreign"])
    if p.get("annual_unread"):
        out["annual_unread"] = p["annual_unread"]       # built again within the hour (stock_pages.fresh, R8V-003)
    if p.get("quarters_unread"):
        out["quarters_unread"] = p["quarters_unread"]   # R211: and one without a quarterly report the SEC was too busy to give
    if p.get("cover_unread"):
        out["cover_unread"] = p["cover_unread"]         # Release 246: and one on an old share count, its newest report's unread
    return out


def stock_page_bars(region: str, co: dict) -> list[dict]:
    """A company's daily candles for its public page, read after its market's latest close settled: a copy cached
    from before then (a session still trading, a last trade before the official close) is read again."""
    ids, _ = universes.resolve(markets, region, [{"symbol": co["bse"] or co["sym"]}])
    if not ids:
        return []
    prov, inst = markets.resolve(ids[0])
    if not prov or not inst:
        return []
    day, at = stock_pages.last_close(region)
    age = time.time() - (at.timestamp() + stock_pages.settle(region))     # how old a copy may be and still be after it
    try:
        bars = prov.history(inst, "1d", scan.DAYS, ttl=max(60.0, age))
        if bars and str(bars[-1].get("t") or "")[:10] < day.isoformat() and age > 60:
            # a copy read after the settle point but before the source had this close: read again, or every retry of
            # the page would find the same copy without it (R13-006: GLBE, IHG and four more on 8 Oct at 21:28 UTC)
            bars = prov.history(inst, "1d", scan.DAYS, ttl=60.0)
    except TypeError:                     # a source without its own cache control: the scan's copy
        bars = scan._bars(markets, ids[0])
    if region == "IN" and bars:
        # the day's close as the exchange states it, not the candle's last trade: the same figure as the company page
        # and the screens (R7O-004: TCS 2,077.00 here against 2,076.00 in the app)
        sym = co["sym"] if not co.get("bse") else co["bse"]
        bars = official_close.overlay_bars(list(bars), sym)
        # ...as the exchange printed them: the broker scales every candle before an extraordinary dividend's ex-date, so
        # the year's range read from its candles was 2% low (R12-001: INFY ₹1,691.40 against 1,728.00, ULTRACEMCO ₹10,118
        # to ₹12,848 against 10,325 to 13,110). Undone from the company's dividends list, with no exchange report needed
        try:
            bars = stock_pages.as_traded(bars, india_page_dividends(co["sym"], co, fetch=False, listed=True) or [],
                                         reference=lambda: research_hub.yahoo.chart(yahoo_in_symbol(co["sym"], co), "1d", 400)["candles"], symbol=co["sym"])
        except Exception as e:                       # the candles as they are rather than none
            print("as-traded candles for the public page:", sym, str(e)[:120])
        # ...and the year's extremes as the exchange's own 52-week report states them (R10V-003): a stray low in the
        # broker's candles, or a high they clipped, never reaches the page's 1-year range (the app's pages read the same way)
        bars = stock_pages.held_to_exchange(bars, sym)
    return bars


_class_pages: dict = {"names": None, "by_cik": {}}


def us_share_class_page(symbol: str) -> str | None:
    """The page of a US company's other class of common stock (GOOG → GOOGL, BRK.A → BRK-B), from the SEC's list of
    tickers: the company's ticker that has a page. None for a ticker the SEC doesn't list, a preferred share or the like."""
    s = sec.price_symbol(symbol)
    if not s or sec.non_common(s):
        return None
    names = us_names()               # the list the daily company list read; never a read of its own
    if not names:
        return None
    hit = names.get(s) or names.get(s.replace("-", "."))
    return _us_pages_by_cik(names).get(hit["cik"]) if hit else None


_kept_names: dict = {"at": 0.0, "names": {}}


def us_names() -> dict:
    """{ticker: {"cik"}} of the SEC's list: the one the daily company list read, else (the first minutes after a restart, before it is read) the
    tickers kept from its last read, looked for once in ten minutes. A renamed ticker's address must not say "no such page" for a while each release."""
    names = sec_feed.cache.get("tickers")
    if names:
        _kept_names.update(at=0.0, names={})
        return names
    if time.time() - _kept_names["at"] > 600:
        rows = ((_quiet(stock_pages._setting, stock_pages.CIKS_KEY) or {}).get("rows")) or {}
        _kept_names.update(at=time.time(), names={t: {"cik": int(c)} for t, c in rows.items()})
    return _kept_names["names"]


def _us_pages_by_cik(names: dict) -> dict:
    """{SEC number: the registrant's ticker that has a page} for one SEC list (built once per list: it is read once a day)."""
    if _class_pages["names"] is not names:
        cos = stock_pages.companies("US")
        by_cik: dict = {}
        for t, v in names.items():
            if t in cos and not sec.non_common(t):
                by_cik.setdefault(v["cik"], t)
        _class_pages.update(names=names, by_cik=by_cik)
    return _class_pages["by_cik"]


stock_pages.share_class_page = us_share_class_page


def us_page_of_cik(cik: int) -> str | None:
    """data100: the page symbol of a registrant (its SEC number) on the SEC's list now, for an old ticker of it (stock_pages.us_renamed);
    from the list the daily company list read, never a read of its own. None for a registrant off the list or with no page."""
    names = us_names()
    if not names or cik is None:
        return None
    return _us_pages_by_cik(names).get(int(cik))


stock_pages.us_page_of_cik = us_page_of_cik
def stock_page_older_facts(region: str, symbol: str, f: dict | None) -> dict | None:
    """A stored page built before the facts a page shows now, served as it is while no rebuild is allowed (a burst of
    crawlers past the build ration, a source down): an Indian page's dividend yield is worked out again from the
    company's stored dividends list (the app's), so it never shows another definition's yield (R8O-001: TCS 3.08%,
    the last reported year's, against 5.35% on the page's own definition). A US page's likewise, from the company's
    stored dividends list, and n/a when there is none: a page from before PR 172 kept the filings' dividends paid over
    the market value, another definition (R8V-011: P&G 2.93% against 2.85% by ex-date). Its P/E is labelled with the
    year it is on and is n/a past 15 months (stock_pages.pe_period), and a foreign filer's value is checked against its
    profit (stock_pages.cap_problem), as the page is drawn. Anything else waits for the rebuild."""
    if not f or (f.get("v") or 1) >= stock_pages.FACTS_VERSION:
        return f
    if region == "IN":
        try:
            got = page_dividends("IN", symbol, f.get("price"), f.get("price_at"), {"sym": symbol, "bse": None}, fetch=False)
        except Exception:
            got = {}
        # with the special dividend the yield leaves out said beside it, as a freshly built page says it (RC1-007: TCS's ₹46)
        return {**f, **got} if got else f
    if region == "US" and (f.get("v") or 1) < 4 and not sec.non_common(symbol):
        try:
            rows = corp_actions.actions_for("US", symbol, None, fetch=False)
            known = bool(corp_actions.hist_load("US", symbol)["at"])
        except Exception:
            rows, known = [], False
        divs = stock_pages.dividend_list(rows)
        return {**f, "div_yield": None, **((dividends.shown(divs, f.get("price"), f.get("price_at")) or {}) if divs or known else {})}
    return f


stock_page_store = stock_pages.Pages(stock_page_facts, settings.STOCK_PAGE_BUILDS_PER_MINUTE, older=stock_page_older_facts)
def _as_served(r: str, s: str, f: dict) -> dict:
    """A stored page's facts as served: the exchange's 52-week report taken in (R10O-007), the yield on today's rule (app/dividends.py)."""
    f = stock_pages.with_regular_yield(r, s, f)
    return stock_pages.with_week52_report(f, official_close.ranges(), s) if r == "IN" else f


stock_page_store.adjust = _as_served
research_routes.public_facts = lambda r, s: stock_page_store.peek(r, s)    # the app's US P/E on the public page's EPS (R7O-004)


def build_page(region: str, sym: str) -> dict | None:
    """r58: a company's page built (or its stored one) for a theme's data gaps (theme_routes.fix_gaps), within the pages' per-minute
    ration (stock_pages.Busy when it is taken); None when there is no public page for it."""
    hit = stock_pages.find(region, sym)
    return stock_page_store.get(region, hit[0], hit[1]) if hit else None


research_routes.build_page = build_page
# lane c-f2: a company's peers, statements and shareholding by quarter (company_tables.py), from the same stored readers
from . import company_tables  # noqa: E402
company_subpages.setup(lambda r, s, co: stock_page_store.get(r, s, co))     # seo208: a company's sub-pages read its stored page facts
company_tables.setup(screener=lambda: research_hub.screener, sec=lambda: sec_feed, facts=lambda r, s: stock_page_store.peek(r, s),
                     bse_code=lambda s: bse_code(s))
app.include_router(company_tables.router)
research_routes.filed_numbers = lambda s: sec_feed.company(s)               # a page stored before its quarterly EPS was kept (RC1 DD-030)
SEO_HEADERS = {"Cache-Control": stock_pages.FEED_CACHE}           # robots, the sitemaps and search results: kept minutes
PAGE_HEADERS = {"Cache-Control": stock_pages.CACHE_CONTROL}       # the lists of companies and the directories: kept a day by the site's cache (SEO-1)


def page_headers(region: str | None = None) -> dict:
    """A directory or list page's headers: kept by the site's cache until its market's next settle point, at most a day, as the market
    values on it move with each close (LIVE3-002); a page of both markets, until the earlier one's."""
    return {"Cache-Control": stock_pages.edge_cache([region] if region else list(stock_pages.REGIONS.values()))}


def stock_list_pass(only: tuple[str, ...] | None = None) -> list[str] | None:
    """One read of the lists of listed companies (India, NSE and BSE-only; the US), or just those regions in `only`;
    the regions whose read failed. None: another container leads, nothing was read."""
    failed = []
    if not leader.leading():      # another container leads: it reads them
        return None
    for region, fn in (("IN", india_listing), ("US", _sec_companies)):
        if only is not None and region not in only:
            continue
        try:
            with memguard.heavy("stock-list"):            # a whole market's list, read and saved: one heavy job at a time (MEM-001)
                stock_pages.save_list(region, [{"symbol": r["symbol"], "name": r.get("name")} for r in fn()])
        except Exception as e:
            print(f"stock list {region} failed:", str(e)[:160])
            failed.append(region)
            continue
        if region == "US":
            us_reporting_names()
            try:                    # data100: today's tickers kept, and the tickers renamed since the last list (stock_pages.us_renamed)
                stock_pages.keep_us_tickers(sec_feed.tickers())
            except Exception as e:
                print("stock list US: renamed tickers not kept:", str(e)[:160])
    return failed


def us_reporting_names() -> None:
    """e77: the listed US companies put under a new holding company, named as their reporting registrant (sec.SEC.successor_names, a few
    filing-search pages and at most SUCCESSION_MOST companies a day), kept for every place a name shows (stock_pages.keep_reporting_names)."""
    try:
        with memguard.heavy("stock-list"):          # a predecessor's company facts run to megabytes
            stock_pages.keep_reporting_names("US", sec_feed.successor_names(skip=stock_pages.reporting_skip("US")))
    except Exception as e:
        print("stock list US: reporting names not read:", str(e)[:160])


def stock_list_job():
    """Once a day: the lists of listed companies (India, NSE and BSE-only; the US), for the sitemaps and pages. A list
    that failed is asked again in an hour."""
    time.sleep(240)                         # after startup traffic
    todo, tries = None, 0
    while True:
        failed = stock_list_pass(todo)
        if failed is None:                  # not leading: keep what is still to read, ask again soon
            time.sleep(next_pass_in(None, 0))
            continue
        job_status.pass_ended("stock-list", f"The list of listed companies couldn't be read for {' and '.join(failed)}." if failed else None)
        todo, tries = (tuple(failed) if failed else None), (tries + 1 if failed else 0)
        time.sleep(next_pass_in(bool(failed), tries))


def _renamed_redirect(region: str | None, symbol: str, ref: str | None = None):
    """A ticker with no page that was renamed or merged (ZOMATO is ETERNAL now): a permanent redirect to the new company's page.
    None for any other symbol, which stays a 404 (SEO-1: /stocks/in/ZOMATO was a 404 Google had already found)."""
    new = stock_pages.renamed_to(region, symbol) if region and len(symbol) <= 20 else None
    if not new:
        return None
    return RedirectResponse(stock_pages.path(region, new) + (f"?ref={ref}" if ref else ""), status_code=301, headers=PAGE_HEADERS)


# ---------- the share-price chart's closes (PUB-1) ----------
# Read when a visitor's browser asks for them (the chart script waits until the chart is about to be seen, so a crawler that
# runs no script never asks), kept a short while in a small bounded cache, held to a few reads a minute over every company
# and to a few from one address, and cached by the site's edge for an hour (CHART_SERIES_CACHE): 13,000 crawled pages
# can't turn into 13,000 reads of the price sources. Nothing runs on a schedule and nothing is read at page-build time.
CHART_BUILDS_PER_MINUTE = 30           # series read from the sources a minute, across every company
CHART_BUILDS_PER_ADDRESS = 12          # ...and from one address
chart_cache = TTLCache(max_items=400, max_bytes=8 * 1024 * 1024)          # a series is ~6 KB of numbers
chart_reads = Window()
CHART_FAILED = {"failed": True}        # kept in chart_cache for a read that failed (not "no prices")
CHART_FAILED_TTL = 60
chart_locks: dict[str, threading.Lock] = {}
chart_lock_guard = threading.Lock()


def stock_page_series(region: str, co: dict) -> dict:
    """A company's daily closes for the chart: the page's own candles (stock_page_bars: the last year as the exchange printed
    it, so the chart's end is the page's price) and, before them, up to five years from the broker's or the price source's
    history, read without being kept (a long read of every company viewed would fill their caches). A long read that fails
    leaves the last year and a bit, with the longer ranges out. {} when there are no candles.
    India while the broker's feed is offline (a restart before its morning login, R17-001: HDFCBANK's chart was a 404 from a
    06:00 IST deploy until the 08:00 login): the public price history's daily closes instead, the same five years."""
    if region == "IN" and not _broker_ready():
        return stock_pages.chart_series(stock_pages.closed_bars(india_close_history(co), region))
    recent = stock_pages.closed_bars(stock_page_bars(region, co), region)
    if not recent:
        return {}
    older: list[dict] = []
    try:
        ids, _ = universes.resolve(markets, region, [{"symbol": co["bse"] or co["sym"]}])
        prov, inst = markets.resolve(ids[0]) if ids else (None, None)
        if prov and inst:
            try:
                if region == "IN":
                    long = prov.kite.history(inst["token"], "1d", stock_pages.CHART_READ_DAYS, store=False)
                else:
                    long = prov.yahoo.chart(inst["token"], "1d", stock_pages.CHART_READ_DAYS, exact=True)["candles"]
            except (AttributeError, TypeError):          # a source without those controls: its ordinary read
                long = prov.history(inst, "1d", stock_pages.CHART_READ_DAYS)
            if region == "IN":
                # the same candles as the recent year's (stock_page_bars): the broker's scaling for an extraordinary dividend undone, or
                # the line stepped by that dividend's share where the two meet, a year back (RC4-006)
                try:
                    long = stock_pages.held_to_exchange(stock_pages.as_traded(long, india_page_dividends(co["sym"], co, fetch=False, listed=True) or [], symbol=co["sym"]), co["sym"])
                except Exception as ex:
                    print("stock chart: as-traded closes not worked out:", co.get("sym"), str(ex)[:120])
            first = str(recent[0].get("t") or "")[:10]
            older = [b for b in long if str(b.get("t") or "")[:10] < first]
    except Exception as ex:
        print("stock chart: the longer history wasn't read:", region, co.get("sym"), str(ex)[:120])
    series = stock_pages.chart_series(older + recent)
    if series:
        try:         # the splits, bonus issues and demergers inside the chart's dates, from what is already stored (RC4-006)
            epoch = date(1970, 1, 1)
            first, last = (epoch + timedelta(days=series["t"][0])).isoformat(), (epoch + timedelta(days=series["t"][-1])).isoformat()
            adj = stock_pages.chart_adjustments(corp_actions.actions_for(region, co["sym"], None, fetch=False), first, last, region)
            if adj:
                series["adj"] = adj
        except Exception as ex:
            print("stock chart: adjustments not read:", region, co.get("sym"), str(ex)[:120])
    return series


def _broker_ready() -> bool:
    prov = markets.provider("IN")
    try:
        return bool(prov and prov.ready())
    except Exception:
        return False


def india_close_history(co: dict) -> list[dict]:
    """An Indian company's daily candles up to the last close from the public price history (prices as traded, no broker
    scaling to undo), the last one's close the exchange's official close when it is known. Raises when that source fails."""
    bars = research_hub.yahoo.chart(yahoo_in_symbol(co["sym"], co), "1d", stock_pages.CHART_READ_DAYS, exact=True)["candles"]
    try:
        bars = official_close.overlay_bars(list(bars), co["bse"] or co["sym"])
    except Exception as e:                           # the candles as they are rather than none
        print("official close for the chart:", co.get("sym"), str(e)[:120])
    return bars


def _chart_ttl(region: str) -> int:
    """An hour, never past the market's next settle point (the next close changes the last point)."""
    nxt = stock_pages.next_settle(region)
    return max(stock_pages.MIN_CACHE, min(3600, int((nxt - datetime.now(timezone.utc)).total_seconds()))) if nxt else 3600


@app.get("/stocks/chart.js", include_in_schema=False)
def stock_chart_js():
    """The chart's script (backend/app/stock_chart.js), addressed by its hash in the page, so it is kept long."""
    return Response(stock_pages.CHART_JS, media_type="text/javascript",
                    headers={"Cache-Control": "public, max-age=86400, s-maxage=604800"})


class GuestTryReq(BaseModel):
    idea: str = Field(max_length=20)
    instrument: str = Field(max_length=30)


@app.get("/public/try")
def guest_try_options():
    """conv101 (P1): what a visitor can try without signing in: a few of the library's rule sets and a few instruments."""
    return guest_try.options()


@app.post("/public/try")
def guest_try_run(req: GuestTryReq, request: Request):
    """conv101 (P1): one backtest and verdict for a visitor, no sign-in: nothing stored, a few a day per address (guest_try)."""
    return guest_try.run(markets, compute.run, req.idea, req.instrument, caller_address(request.scope))


def tryout_actions(symbols: list[str]) -> dict[str, list[dict]]:
    """tax122: each company's bonuses and splits as already stored (nothing fetched, nothing written), for a visitor's tradebook. A tax P&L
    line already shows its own, so only tradebook companies come here."""
    try:
        today = datetime.now(IST).date()
        cal = corp_actions.load("IN")["rows"]
        return {s: [a for a in corp_actions.actions_for("IN", s, None, today, fetch=False, cal=cal) if corp_actions.adjusts(a)] for s in symbols}
    except Exception as e:
        print("try-out corporate actions:", type(e).__name__)
        return {}


@app.get("/public/tax-calendar")
def tax_calendar_dates():
    """feat207cal: the next four advance-tax due dates and the next return due date, each with a Google Calendar link, and where the
    calendar file is. The same for everyone on a day: cached until midnight in India (at most an hour)."""
    return JSONResponse(tax_calendar.public(), headers={"Cache-Control": f"public, max-age={tax_calendar.seconds_to_midnight()}"})


@app.get("/public/tax-calendar.ics")
def tax_calendar_file():
    """feat207cal: the same dates as a calendar file (all-day events, a reminder three days before each, a link back to the calculator)."""
    return Response(tax_calendar.to_ics(tax_calendar.events()), media_type="text/calendar; charset=utf-8",
                    headers={"Cache-Control": f"public, max-age={tax_calendar.seconds_to_midnight()}",
                             "Content-Disposition": f'attachment; filename="{tax_calendar.FILENAME}"', "X-Robots-Tag": "noindex"})


@app.get("/public/tax-tryout/sample")
def tax_tryout_sample(request: Request):
    """tax122: the landing page's built-in sample (made-up round numbers, no file): the summary and the advance tax instalments."""
    tax_tryout.check(caller_address(request.scope), sample_only=True)
    return ok(tax_tryout.sample())


@app.post("/public/tax-tryout", openapi_extra={"requestBody": {"content": {"application/octet-stream": {"schema": {"type": "string", "format": "binary"}}}}})
async def tax_tryout_run(request: Request, filename: str = Query("", max_length=200), other: float = Query(0.0), tds: float = Query(0.0)):
    """tax122: a visitor's broker tax P&L or tradebook (the file as the body, 5 MB at most; the name in the query) read in memory with the
    tax report's own code, answered with the summary and the advance tax due by each date. `other` and `tds`: the salary and other income and the
    TDS typed on the page (Release 225), so the file is worked out on top of them as typed gains are. Nothing is stored; a few files an hour per address
    (tax_tryout)."""
    body = await request.body()                    # the guard has already held the body to its size
    if len(body) > tax_tryout.TRY_MAX_BYTES:
        err(413, "file_too_big", "That file is larger than 5 MB. Sign in to upload a larger one, or split the tradebook by year.")
    return ok(await run_in_threadpool(tax_tryout.run, body, filename, caller_address(request.scope), tax_match, tryout_actions, other, tds))


class TaxTypedReq(BaseModel):
    stcg: float = 0.0
    ltcg: float = 0.0
    business: float = 0.0
    tds: float = 0.0
    other: float = 0.0          # tax165: salary and other income this year (0 or more; tax_tryout.typed checks it)


@app.post("/public/tax-tryout/typed")
def tax_tryout_typed(req: TaxTypedReq, request: Request):
    """conv129: the no-file route for the advance-tax landing (an in-app browser often can't open a file picker): amounts typed in (short-term and
    long-term gains, F&O and intraday income, TDS already paid) worked out with the same code as a file. Nothing is stored; counted in the cheap
    sample bucket per address (tax_tryout.check), as no file is read."""
    tax_tryout.check(caller_address(request.scope), sample_only=True)
    return ok(tax_tryout.typed(req.stcg, req.ltcg, req.business, req.tds, other=req.other))


@app.post("/guest/save")
def guest_save(req: GuestTryReq, profile=Depends(current_profile)):
    """auto105 (loop 1): the test a visitor ran before signing up, kept in their account as a notebook with its result, once per account.
    The pick came through the sign-in in the page to come back to (/new?guest=…); nothing is saved before this signed-in call. The run is
    not counted against the plan's backtests (it is the result they already saw)."""
    if req.idea not in guest_try.IDEAS or req.instrument not in guest_try.INSTRUMENTS:
        err(400, "unknown_pick", "That test isn't one of the ideas a visitor can try.")
    uid = profile["id"]
    if not growth.claim_guest_save(uid, req.idea, req.instrument):
        err(409, "already_saved", "The test you ran before signing up is already saved in your notebooks.")
    try:
        body = guest_try.notebook_for(markets, compute.run, req.idea, req.instrument)
        body["name"] = unique_name(profile, body["name"])
        body["instrument"] = instrument_summary(req.instrument)
        nb = save_notebook(profile, body)
    except BaseException:
        growth.release_guest_save(uid)          # nothing kept: the next sign-in may try again
        raise
    growth.guest_saved(uid, nb["id"])
    return {"id": nb["id"], "name": nb["name"]}


@app.get("/public/maker")
def public_maker():
    """LIVE20B-010: who makes StratLab, for the landing page and About ({name, background, photo, contact, usage}); {"maker": null} while
    the owner hasn't typed a name in Admin (the block is hidden then)."""
    from . import site_maker
    return JSONResponse({"maker": site_maker.public()}, headers={"Cache-Control": "public, max-age=300"})


@app.get("/admin/maker")
def admin_maker(_=Depends(admin.admin_profile)):
    from . import site_maker
    return {"maker": site_maker.maker(), "contact": settings.REPLY_TO_EMAIL, "floor": site_maker.FLOOR, "backtests": site_maker.backtests_run()}


class MakerReq(BaseModel):
    name: str = Field("", max_length=200)
    background: str = Field("", max_length=1000)
    photo: str = Field("", max_length=500)


@app.put("/admin/maker")
def admin_save_maker(req: MakerReq, who=Depends(admin.admin_profile)):
    """The owner's name and background for "Who makes StratLab" (empty name: the block is hidden)."""
    from . import site_maker
    try:
        row = site_maker.save(req.name, req.background, req.photo)
    except ValueError as e:
        err(400, "bad_maker", str(e))
    log.info("admin %s: who makes StratLab updated", who.get("email"))
    return {"maker": row, "contact": settings.REPLY_TO_EMAIL, "floor": site_maker.FLOOR, "backtests": site_maker.backtests_run()}


@app.get("/admin/growth")
def admin_growth(_=Depends(admin.admin_profile)):
    """auto105: Admin → Emails and posts → Growth and sign-up emails: the switches, invites and the invite bonus, guest tests saved, visits from shared links,
    and the weekly theme articles."""
    from . import weekly_article
    return {**growth.admin_view(), "articles": weekly_article.admin_rows()}


class GrowthFlagReq(BaseModel):
    name: str = Field(max_length=20)
    on: bool


@app.put("/admin/growth/flags")
def admin_growth_flag(req: GrowthFlagReq, who=Depends(admin.admin_profile)):
    """The owner's switch for the lifecycle emails' new wording ("emails") or the weekly theme articles in search ("weekly_index")."""
    if req.name not in growth.FLAG_NAMES:
        err(400, "bad_flag", "There's no such switch.")
    out = growth.set_flag(req.name, req.on)
    from . import weekly_article
    if req.name == "weekly_index":
        weekly_article.apply_index(req.on)
    log.info("admin %s: growth flag %s = %s", who.get("email"), req.name, req.on)
    return {**growth.admin_view(), "flags": out, "articles": weekly_article.admin_rows()}


@app.get("/stocks/pv.js", include_in_schema=False)
def stock_pv_js():
    """conv101 (T1): the pageview beacon of the pages the server draws (backend/app/pv.js), addressed by its hash in the page."""
    return Response(stock_pages.PV_JS, media_type="text/javascript", headers={"Cache-Control": "public, max-age=86400, s-maxage=604800"})


@app.get("/stocks/{region}/{symbol}/prices.json", include_in_schema=False)
def stock_prices(region: str, symbol: str, request: Request):
    """A listed company's daily closes for its page's chart, {"currency", "t": [days since 1970-01-01], "c": [closes]}: every
    session of the last year and the last close of each week before it, up to five years. Public, read-only, kept by the
    site's edge; 404 for a company with no page or no prices."""
    r = stock_pages.REGIONS.get(region.lower())
    hit = stock_pages.find(r, symbol) if r and len(symbol) <= 20 else None
    missing = JSONResponse({"detail": {"code": "no_prices", "message": "No prices to chart for that company."}}, status_code=404,
                           headers={"Cache-Control": stock_pages.CHART_MISSING_CACHE})
    if not hit and stock_pages.list_degraded(r):          # seo172: never "no prices" for a company whose list couldn't be read
        return JSONResponse({"detail": {"code": "busy", "message": "Prices are busy right now. Try again in a minute."}}, status_code=503,
                            headers=stock_pages.LIST_BUSY_HEADERS)
    if not hit or hit[0] != symbol:
        return missing
    sym, co = hit
    key = f"{r}:{sym}"
    series = chart_cache.get(key)
    if series is None:
        with chart_lock_guard:
            if len(chart_locks) > 2000:
                chart_locks.clear()
            one = chart_locks.setdefault(key, threading.Lock())
        with one:                                      # two visitors on one company: the second waits for the first's read
            series = chart_cache.get(key)
            if series is None:
                if not (chart_reads.hit("all", CHART_BUILDS_PER_MINUTE) and chart_reads.hit("a:" + caller_address(request.scope), CHART_BUILDS_PER_ADDRESS)):
                    return JSONResponse({"detail": {"code": "busy", "message": "Prices are busy right now. Try again in a minute."}}, status_code=503,
                                        headers={"Retry-After": "60", "Cache-Control": "no-store"})
                try:
                    series = stock_page_series(r, co)
                except Exception as ex:
                    # a source that failed is asked again within the minute, and never kept by the edge (R17-001): the
                    # visitor's chart offers its retry rather than "no chart for this company"
                    print("stock chart: no series:", r, sym, str(ex)[:120])
                    chart_cache.set(key, CHART_FAILED, CHART_FAILED_TTL)
                    series = CHART_FAILED
                else:
                    chart_cache.set(key, series, _chart_ttl(r) if series else 120)
    if series is CHART_FAILED or series == CHART_FAILED:
        return JSONResponse({"detail": {"code": "unavailable", "message": "Prices can't be read right now. Try again in a minute."}},
                            status_code=503, headers={"Retry-After": "60", "Cache-Control": "no-store"})
    if not series:
        return missing
    return JSONResponse({"currency": "USD" if r == "US" else "INR", **series}, headers={"Cache-Control": stock_pages.CHART_SERIES_CACHE})


share.setup(company_card)          # a deep dive's share link takes its key numbers from the company's public page
embeds.setup(stock_prices)         # a price embed draws the public page chart's own closes


@app.get("/stocks", response_class=HTMLResponse)
@app.get("/stocks/", response_class=HTMLResponse, include_in_schema=False)
def stock_index(q: str = "", m: str = ""):
    """Every company page's way in: search by name or symbol (`m`: in or us), and each market's largest companies."""
    r = stock_pages.REGIONS.get((m or "").lower())
    return HTMLResponse(stock_pages.index_page(r if q else None, q), headers=SEO_HEADERS if q.strip() else page_headers())


@app.get("/stocks/{region}", response_class=HTMLResponse)
@app.get("/stocks/{region}/", response_class=HTMLResponse, include_in_schema=False)
def stock_region_index(region: str, q: str = ""):
    r = stock_pages.REGIONS.get(region.lower())
    if not r:
        # /stocks/RELIANCE: a symbol typed without its market goes to its page, India first (R35)
        for key in ("in", "us"):
            reg = stock_pages.REGIONS.get(key)
            hit = stock_pages.find(reg, region) if reg else None
            if hit:
                return RedirectResponse(stock_pages.path(reg, hit[0]), status_code=301)
        for key in ("in", "us"):                 # a renamed ticker typed without its market (SEO-1)
            moved = _renamed_redirect(stock_pages.REGIONS[key], region)
            if moved:
                return moved
        return no_company_page(None, region, tuple(stock_pages.REGIONS.values()))
    if region != region.lower():
        return RedirectResponse(f"/stocks/{region.lower()}", status_code=301)
    return HTMLResponse(stock_pages.index_page(r, q), headers=SEO_HEADERS if q.strip() else page_headers(r))


def _dir_page(request: Request, region: str, want: str, build):
    """A directory page at its one address: another spelling (capitals, "/1", a leading zero) goes there with a 301; no list
    behind it is a 404 kept out of search results. `want` is the address, or None when the list can't exist."""
    r = stock_pages.REGIONS.get(region.lower())
    if not r or not want:
        return HTMLResponse(stock_pages.dir_not_found(r), status_code=404)
    if request.url.path.rstrip("/") != want:
        return RedirectResponse(want, status_code=301)
    if stock_pages.list_partial(r):              # seo172: no list read whole to build it from: ask again, never a short list kept a day
        return HTMLResponse(stock_pages.list_busy_page(r, ""), status_code=503, headers=stock_pages.LIST_BUSY_HEADERS)
    body = build(r)
    if body is None:
        return HTMLResponse(stock_pages.dir_not_found(r), status_code=404)
    return HTMLResponse(body, headers=page_headers(r))


def _dir_number(page: str) -> int:
    return int(page) if page.isdigit() and len(page) <= 4 and int(page) >= 1 else 0


@app.get("/stocks/{region}/browse/{letter}", response_class=HTMLResponse)
@app.get("/stocks/{region}/browse/{letter}/{page}", response_class=HTMLResponse, include_in_schema=False)
def stock_browse(request: Request, region: str, letter: str, page: str = "1"):
    """SEO-1: the companies of a market whose name starts with a letter, A to Z, each linked (400 to a page)."""
    pg, L = _dir_number(page), letter.upper()
    ok = stock_pages.REGIONS.get(region.lower()) and pg and (L in stock_pages.LETTERS or L == stock_pages.OTHER)
    want = stock_pages.letter_path(region, L, pg) if ok else None
    return _dir_page(request, region, want, lambda r: stock_pages.letter_page(r, L, pg))


@app.get("/stocks/{region}/index/{slug}/list.csv", include_in_schema=False)
def stock_index_csv(region: str, slug: str):
    """Release 266: an index's members as a file (name, symbol, sector, page): what most visitors to the list came for."""
    r = stock_pages.REGIONS.get(region.lower())
    got = stock_pages.index_csv(r, slug.lower()) if r and len(slug) <= 40 and not stock_pages.list_partial(r) else None
    if not got:
        return HTMLResponse(stock_pages.dir_not_found(r), status_code=404)
    return Response(got[1], media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{got[0]}"', "X-Robots-Tag": "noindex", "Cache-Control": stock_pages.FEED_CACHE})


@app.get("/stocks/{region}/index/{slug}", response_class=HTMLResponse)
@app.get("/stocks/{region}/index/{slug}/{page}", response_class=HTMLResponse, include_in_schema=False)
def stock_index_list(request: Request, region: str, slug: str, page: str = "1"):
    """SEO-1: an index's members that have a page (NIFTY 50, S&P 500…), A to Z, from the members the app already keeps."""
    pg = _dir_number(page)
    R = stock_pages.REGIONS.get(region.lower())
    held = stock_pages.index_lists(R).get(slug.lower()) if R and pg > 1 and len(slug) <= 40 else None
    if held and pg <= stock_pages.pages_of(len(held[1])):        # Release 266: the list is on one page now; its old second page leads to it
        pg = min(pg, stock_pages.pages_of(len(held[1]), stock_pages.INDEX_PAGE))
    want = stock_pages.index_path(region, slug.lower(), pg) if R and pg and len(slug) <= 40 else None
    return _dir_page(request, region, want, lambda r: stock_pages.index_page_of_list(r, slug.lower(), pg))


def no_company_page(r: str | None, symbol: str, regions: tuple = ()) -> HTMLResponse:
    """seo172: the answer for a company address with no page found: 404, unless the list of companies of its market (or, for an address
    without one, of any market) couldn't be read whole just now, when a symbol not found may be a company whose list wasn't read: then a
    503 that asks again (Search Console dropped 127 listed pages answered 404 for an hour on 14 Dec)."""
    if any(stock_pages.list_degraded(x) for x in (regions or (r,))):
        return HTMLResponse(stock_pages.list_busy_page(r, symbol), status_code=503, headers=stock_pages.LIST_BUSY_HEADERS)
    return HTMLResponse(stock_pages.not_found(r, symbol), status_code=404)


@app.get("/stocks/{region}/{symbol}/", include_in_schema=False)
def stock_page_slash(region: str, symbol: str):
    """An address with a trailing slash: one address per company, without it (a relative redirect, so it stays on the
    site's own host)."""
    r = stock_pages.REGIONS.get(region.lower())
    hit = stock_pages.find(r, symbol) if r else None
    if not hit:
        return _renamed_redirect(r, symbol) or no_company_page(r, symbol)
    return RedirectResponse(stock_pages.path(r, hit[0]), status_code=301)


@app.get("/stocks/{region}/{symbol}", response_class=HTMLResponse)
def stock_page(request: Request, region: str, symbol: str, ref: str | None = None):
    """A listed company's public page: facts only, built from stored or cheap data, never AI. Opened from a shared
    card, `ref` is the sharer's invite code, and the page's links into the app carry it."""
    r = stock_pages.REGIONS.get(region.lower())
    hit = stock_pages.find(r, symbol) if r else None
    if not hit and r and symbol.lower() in ("browse", "index"):
        return RedirectResponse(f"/stocks/{r.lower()}", status_code=301)       # /stocks/in/browse: the lists' parent
    if not hit:
        moved = _renamed_redirect(r, symbol, ref if ref and referrals.CODE.match(ref) else None)
        return moved or no_company_page(r, symbol)
    sym, co = hit
    ref = ref if ref and referrals.CODE.match(ref) else None
    if region != region.lower() or symbol != sym:          # one address per company
        return RedirectResponse(stock_pages.path(r, sym) + (f"?ref={ref}" if ref else ""), status_code=301)
    seen = stock_pages.crawler_visit(request.headers.get("user-agent"))     # seo102: a crawler isn't kept waiting for a rebuild
    try:
        page, stored = stock_page_store.served(r, sym, co)
    except stock_pages.Busy:
        # a page a visitor can read, which loads itself again, never raw JSON (R7O-009); still 503 with Retry-After for
        # crawlers, and never cached
        return HTMLResponse(stock_pages.busy_page(r, sym, co.get("name")), status_code=503,
                            headers={"Retry-After": "600", "Cache-Control": "no-store"})
    finally:
        stock_pages._crawler_visit.reset(seen)
    if stored.get("not_company"):
        stock_pages._mark_thin(r, sym, True, True)              # and no public page links here
        return HTMLResponse(page, status_code=404)             # a fund or a note: no company page (R6V-001)
    if r == "IN":                           # the surveillance lists change daily, so they're added as the page is sent
        page = stock_pages.with_surveillance(page, surveillance.flags_for(sym))
    # kept by the site's cache no longer than the next close's settle point, and a minute while it waits for its new close,
    # so no compressed copy outlives the refresh (R13-006)
    # (`stored`: the price facts the page was rendered from, kept with it; LIVE3-002: they were read from a memory entry that could
    # have gone while the rendered copy stayed, and a page a close behind then went out with the day-long header)
    headers = {"Cache-Control": stock_pages.cache_control(r, stored or None)}
    page = ads.add_to_page(page, "company")        # ADS-1: as the page is sent, so the stored copy never holds an ad; "" while ads are off
    return HTMLResponse(stock_pages.with_ref(page, ref) if ref else page, headers=headers)


@app.get("/public/company/{region}/{symbol}")
def public_company(region: str, symbol: str):
    """A company's name and its public page, for the "Sign in to see …" screen a signed-out visitor gets on a company's
    address in the app. Only what the public page itself shows; 404 when the company has no public page."""
    r = stock_pages.REGIONS.get(region.lower())
    hit = stock_pages.find(r, symbol) if r and len(symbol) <= 20 else None
    if not hit and stock_pages.list_degraded(r):          # seo172: the list couldn't be read whole: ask again, not "no page"
        return JSONResponse({"detail": {"code": "busy", "message": "Company pages are briefly unavailable. Try again in a minute."}},
                            status_code=503, headers=stock_pages.LIST_BUSY_HEADERS)
    if not hit:
        err(404, "not_found", "No public page for that company.")
    sym, co = hit
    return {"region": r, "symbol": sym, "name": co.get("name") or sym, "page": stock_pages.path(r, sym)}


@app.get("/public/business")
def public_business():
    """Who runs the site, for the Contact, Terms and Refund pages: the seller's legal name, address and email as set in
    Admin → Money → Invoices (they already print on every invoice). Blank fields stay blank; the pages fall back to config.js."""
    s = invoices.seller()
    return {k: (s.get(k) or "").strip() for k in ("legal_name", "address", "email")}


ANDROID_PACKAGE = "studio.stratlab.app"


def android_fingerprints() -> list[str]:
    """feat112: the SHA-256 fingerprints of the Android app's signing certificates (Play App Signing's, and the upload key's if the owner
    wants it), from the env var ANDROID_SHA256_FINGERPRINTS, comma-separated: AA:BB:...:FF (32 pairs). Anything that isn't one is dropped,
    so a typo never serves a broken file. Read on each request, so a change needs no code."""
    out: list[str] = []
    for raw in (os.environ.get("ANDROID_SHA256_FINGERPRINTS") or "").split(","):
        f = raw.strip().upper().replace(" ", "")
        if re.fullmatch(r"(?:[0-9A-F]{2}:){31}[0-9A-F]{2}", f) and f not in out:
            out.append(f)
    return out


@app.get("/.well-known/assetlinks.json")
def assetlinks():
    """Digital Asset Links: proves stratlab.studio and the Android app (studio.stratlab.app) belong together, so the app opens the site
    full screen as a Trusted Web Activity. Empty list until the owner sets ANDROID_SHA256_FINGERPRINTS (docs: android/README.md)."""
    body = [{"relation": ["delegate_permission/common.handle_all_urls"],
             "target": {"namespace": "android_app", "package_name": ANDROID_PACKAGE, "sha256_cert_fingerprints": android_fingerprints()}}]
    return JSONResponse(body, headers={"Cache-Control": "public, max-age=300", "Access-Control-Allow-Origin": "*"})


@app.get("/robots.txt")
def robots_txt():
    return Response(stock_pages.robots(), media_type="text/plain", headers=SEO_HEADERS)


@app.get("/sitemap.xml")
def sitemap_index():
    # seo161: as last built (sitemap_cache): a crawler never waits on a rebuild (it timed out at 60 s on 10 Dec)
    try:
        xml = sitemap_cache.get("index", stock_pages.sitemap_index, fallback=lambda: stock_pages.sitemap_index(dated=False))
    except stock_pages.Busy:              # seo172: built in the request (the tests) while the list of companies couldn't be read whole
        xml = stock_pages.sitemap_index(dated=False)
    return Response(xml, media_type="application/xml", headers=SEO_HEADERS)


@app.get("/sitemaps/{name}.xml")
def sitemap_file(name: str):
    # seo172 (16 Dec: /sitemaps/investors.xml gave no answer in 60 s): the first ask after a restart waits a few seconds at most for the
    # file's build (it goes on behind); meanwhile a quick stand-in, or a 503 that asks again, neither kept by the site's cache
    if not stock_pages.sitemap_name_ok(name):
        err(404, "not_found", "No such sitemap.")
    served: dict = {}
    try:
        xml = sitemap_cache.get(name, lambda: stock_pages.sitemap(name), fallback=lambda: stock_pages.sitemap_stand_in(name),
                                wait=sitemap_cache.FILE_WAIT, served=served)
    except stock_pages.Busy:              # built in the request (the tests): the list of companies couldn't be read whole
        xml, served["stand_in"] = None, True
    if xml is None and served.get("stand_in"):
        return Response("The sitemap is being built. Try again in a few minutes.\n", status_code=503, media_type="text/plain",
                        headers=stock_pages.LIST_BUSY_HEADERS)
    if xml is None:
        err(404, "not_found", "No such sitemap.")
    return Response(xml, media_type="application/xml", headers={"Cache-Control": "no-store"} if served.get("stand_in") else SEO_HEADERS)


# ---------- stock screens: companies filtered by plain facts, from the stored company pages ----------
def screen_warm(region: str, sym: str, co: dict):
    """Build (or refresh) one stored company page for the screens' index, within the pages' per-minute ration. A build whose source was
    down (the stored copy served instead) is a busy answer to the indexer, so it rests after BUSY_STOP of them (deck139)."""
    began = time.time()
    stock_page_store.get(region, sym, co)
    if stock_page_store.failed_since(region, sym, began):
        raise stock_pages.Busy()


screen_indexer = screens.Indexer(lambda r, s, c: screen_warm(r, s, c), night_per_run=60)   # more pages a run in India's night and at the weekend (screens.Indexer.pace)
stock_page_store.limit = lambda: stock_page_store.per_minute * (screens.FAST_RATION if screens.fast_window() else 1)   # FAST_RATION times the pages a minute in India's night and at the weekend
stock_page_store.on_built = screens.note_page       # a page built is in the screens and the largest list at once (R8O-005)
stock_page_store.on_priced = screens.note_price     # ...and a page moved to a newer close, its price and market value (LIVE3-003)

# after each close, how many stored pages' prices are re-read per run, and the pause between reads (seconds): India's
# broker allows a few reads a second, the US prices fewer a minute, and people's own pages and backtests come first
# R13-006: a quarter of the sampled US pages were still on the day before 88 minutes after the close: 150 pages a pass,
# and a page whose new candle wasn't out yet waited a quarter of an hour for its next try, each try finding the copy of
# its candles read at the first one. Now 300 a pass, a page not yet at the close is tried again within a few minutes on
# a fresh read of its candles (stock_page_bars)
PRICE_REFRESH = {"IN": (300, 1.0), "US": (300, 1.0)}
PRICE_REFRESH_EVERY = 15 * 60
PRICE_REFRESH_BACKLOG = 60                 # seconds between passes while a pass leaves pages behind
PRICE_REFRESH_RETRY = 180                  # ...and while pages wait for a close their source hadn't yet
price_refresh_status: dict = {"last_run": None, "IN": None, "US": None}


def stock_price_refresh_once(sleep=time.sleep) -> dict:
    """One pass of the price job: every market's stored pages that are a close behind, largest first (R6V-002)."""
    def bars_of(region: str, symbol: str) -> list[dict]:
        co = stock_pages.companies(region).get(symbol)
        return stock_page_bars(region, co) if co else []
    for region, (limit, gap) in PRICE_REFRESH.items():
        # India: a page read at the close before the exchange's official close was out takes it once it is (R7O-004)
        extra = {"official": lambda s, d: official_close.official(s, d, use_quote=False),
                 "official_ready": official_close.settled, "official_range": official_close.day_range,
                 "ready": kite.ready} if region == "IN" else {}      # fix98: no Indian page tried while the broker's login has ended
        before = price_refresh_status.get(region) if isinstance(price_refresh_status.get(region), dict) else {}
        try:
            price_refresh_status[region] = stock_page_store.refresh_prices(region, bars_of, scan.analyse, limit=limit, gap=gap, sleep=sleep, **extra)
        except Exception as e:                        # a source or storage down: the next pass tries again
            price_refresh_status[region] = {"error": str(e)[:160]}
        # passes in a row in which no page's price could be read (the source down, or no read working): a single such pass is the
        # source not answering for a moment, cleared by the next pass a few minutes later; Admin calls it a Problem from the second
        # (owner, 13 Nov: "Company pages' prices" opened a check that cleared by itself)
        price_refresh_status[region]["failed_passes"] = (int(before.get("failed_passes") or 0) + 1) if price_pass_failed(price_refresh_status[region]) else 0
    price_refresh_status["last_run"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    job_status.kept("page-prices", dict(price_refresh_status))       # so Admin has it after a restart (R94-001)
    return price_refresh_status


def price_pass_failed(x: dict | None) -> bool:
    """Whether a market's pass of the price job read no page's price: it raised, or every read raised. A pass turned away by its source
    (India's broker before the morning login) or with only pages that have no newer close yet is not a failure."""
    if not isinstance(x, dict):
        return False
    if x.get("error"):
        return True
    return not x.get("source_down") and bool(x.get("errors", x.get("failed", 0))) and not x.get("refreshed")


def refresh_backlog(status: dict) -> bool:
    """Whether a pass left pages it had no room for. Pages left because their source is down (India's broker before the morning
    login) aren't: they wait for the usual pass, not one a minute (fix98)."""
    return any(isinstance(s, dict) and s.get("left") and not s.get("source_down") for s in (status.get(r) for r in PRICE_REFRESH))


def refresh_wait(status: dict) -> int:
    """Seconds to the next pass: a minute while pages wait for room, three while pages wait for a close their source
    hadn't yet (R13-006: they waited a quarter of an hour), else the usual quarter of an hour."""
    if refresh_backlog(status):
        return PRICE_REFRESH_BACKLOG
    if any(isinstance(s, dict) and s.get("retry") for s in (status.get(r) for r in PRICE_REFRESH)):
        return PRICE_REFRESH_RETRY
    return PRICE_REFRESH_EVERY


def stock_price_refresh_job():
    """Every quarter of an hour: re-read the prices of stored company pages that are a close behind; a minute apart
    while a pass leaves pages behind, so the long tail reaches the close the same evening, not a session or two later
    (R7V-005: one pass of 150 US pages every quarter of an hour couldn't cover thousands of stored pages overnight)."""
    time.sleep(420)                           # after startup traffic, the company lists and the first screens index
    while True:
        status: dict = {}
        if leader.leading():          # another container leads: it runs this pass
            status = job_status.one_pass("page-prices", stock_price_refresh_once, None, "stock price refresh") or {}
        time.sleep(refresh_wait(status))
screen_job = screens.Job(lambda uid: db.get_profile(uid), lambda p: screens_limit(p))


def screens_page(profile) -> dict:
    mine = sorted(screens.items(profile["id"]), key=lambda s: s.get("created_at") or "")
    to = alerts.newsletter_email(profile)
    return {"items": [screens.view(s) for s in mine], "limit": screens_limit(profile), "count": len(mine),
            "email": to, "email_confirmed": bool(to) and alerts.email_confirmed(profile)}


@app.get("/research/screens/meta")
def screens_meta(region: str = "IN", profile=Depends(current_profile)):
    """The filters a screen offers in a market, with each one's plain-English help, and how fresh the numbers are."""
    got = screens.meta(region)
    return ok({**got, "pending": stock_pages.day_due(got.get("region") or region, got.get("as_of"))})


@app.get("/research/screens/ready")
def screens_ready(region: str = "IN", profile=Depends(current_profile)):
    """The ready screens the page starts from, with how many companies meet each now (from the stored index)."""
    return ok(screens.ready(region))


@app.get("/research/screens/spread")
def screens_spread(region: str = "IN", periods: str = "", profile=Depends(current_profile)):
    """Release 241: where every company sits on each number filter (the bars behind the sliders), from the stored index. `periods`: price changes over
    the reader's own periods too (screens.PERIOD), from the stored daily closes."""
    try:
        return ok(screens.spread(region, [p for p in periods[:200].split(",") if p]))
    except screens.ScreenError as e:
        err(400, "bad_screen", str(e))


@app.post("/research/screens/run")
def screens_run(req: ScreenRunReq, profile=Depends(current_profile)):
    """The companies that meet the filters, from the stored index (never a data source or AI per request)."""
    try:
        got = screens.run(req.region, req.filters or {}, req.sort, req.desc, req.limit, req.offset, points=req.points, periods=req.periods)
        got["rows"] = with_nse_close(got["region"], got["rows"], "price_at", closed=stock_pages.last_close(got["region"])[0].isoformat())      # the company page's close (R6O-009)
        # the evening of a session whose closes aren't in the list yet: "Latest 8 Oct · 9 Oct due about 18:30 IST" (R8B-008)
        got["pending"] = stock_pages.day_due(got["region"], got.get("as_of_newest") or got.get("as_of"))
        return ok(got)
    except screens.ScreenError as e:
        err(400, "bad_screen", str(e))


@app.get("/research/screens/saved")
def screens_saved(profile=Depends(current_profile)):
    return ok(screens_page(profile))


def save_screen(profile, req: ScreenSaveReq, sid: str | None = None) -> dict:
    limit = screens_limit(profile)
    try:
        s = screens.save(profile["id"], req.model_dump(), limit, sid)
    except screens.ScreenError as e:
        err(400, "bad_screen", str(e))
    except screens.LimitReached as e:
        upgrade(plan_limit_message(profile["_plan"], "screens", f"Your {PLANS[profile['_plan']]['name']} plan keeps {e.limit} saved "
                                   f"screen{'s' if e.limit != 1 else ''}. Delete one to save another", "screens"), "screen_limit")
    if s is None:
        err(404, "not_found", "That screen is gone. Reload the page.")
    return {"screen": screens.view(s), **screens_page(profile)}


@app.post("/research/screens/saved")
def create_screen(req: ScreenSaveReq, profile=Depends(current_profile)):
    throttle(profile, "screen_save", 60, 3600, "That's a lot of saved screens in an hour. Try again later.")
    return ok(save_screen(profile, req))


@app.put("/research/screens/saved/{sid}")
def edit_screen(sid: str, req: ScreenSaveReq, profile=Depends(current_profile)):
    if not screens.valid_id(sid):
        err(404, "not_found", "That screen is gone. Reload the page.")
    throttle(profile, "screen_save", 60, 3600, "That's a lot of screen changes in an hour. Try again later.")
    return ok(save_screen(profile, req, sid))


@app.delete("/research/screens/saved/{sid}")
def delete_screen(sid: str, profile=Depends(current_profile)):
    if not screens.valid_id(sid) or not screens.delete(profile["id"], sid):
        err(404, "not_found", "That screen is gone. Reload the page.")
    return ok(screens_page(profile))


# ---------- formula screens (feat108): a screen written as a formula, saved, with a daily message of new matches ----------
from . import formula_screen  # noqa: E402


def formula_page(profile) -> dict:
    """The formula screens a person keeps, their plan's count and whether the daily messages and the CSV are on their plan."""
    mine = formula_screen.items(profile["id"])
    return {"items": [formula_screen.view(s) for s in mine], "limit": limit_of(profile, "formula_screens"), "count": len(mine),
            "alerts": allows(profile["_plan"], "formula_alerts"), "alerts_plan": PLANS[FEATURE_PLAN["formula_alerts"]]["name"]}


@app.get("/research/formula/meta")
def formula_meta(profile=Depends(current_profile)):
    """Every field the formula box offers, the ready-made formula screens, the person's saved ones and how fresh the numbers are."""
    snaps = {r: formula_screen.snapshot(r) for r in formula_screen.REGIONS}
    return ok({"fields": formula_screen.field_list(), "scans": screen_backtest.with_testable(formula_screen.ready_made()), **formula_page(profile),
               "prices": {r: {"as_of": v.get("as_of"), "stocks": len(v["rows"])} for r, v in snaps.items()},
               "limits": {"text": formula_screen.MAX_TEXT, "comparisons": formula_screen.MAX_COMPARISONS, "rows": formula_screen.MAX_ROWS}})


@app.post("/research/formula/run")
def formula_run(req: FormulaRunReq, profile=Depends(current_profile)):
    """The companies that meet a formula, from the stored index and the stored indicator rows (never a data source or AI per request)."""
    throttle(profile, "formula_run", 120, 60, "You're running formulas very quickly. Wait a minute, then try again.")
    try:
        got = formula_screen.run(req.region, req.formula, req.sort, req.desc)
    except formula_screen.FormulaError as e:
        err(400, "bad_formula", str(e))
    return ok(got)


@app.post("/research/formula/describe")
def formula_describe(req: FormulaDescribeReq, profile=Depends(current_profile)):
    """A screen in plain words written as a formula by the AI strategy builder's routing (an AI build, counted as one when the AI made a
    formula that reads); words that already read as a formula come back as they are, at no cost."""
    quick = formula_screen.already(req.text)
    if quick:
        return ok({**quick, "usage": None})
    with ai_slot(profile) as (used, limit):
        try:
            out = formula_screen.describe(req.text, lambda system, text: ask_json(system, text, max_tokens=800))
        except formula_screen.FormulaError as e:
            err(400, "bad_formula", str(e))
        except AIBusy as e:
            err(503, "ai_busy", str(e))
        except AIError as e:
            err(422, "ai_failed", str(e))
        cached = last_from_cache()
        charged = bool(out.get("used_ai")) and not cached and bool(out.get("formula")) and not out.get("error")
        if charged:
            db.add_usage(profile["id"], "ai")
    return ok({**out, "usage": {"ai_used": used + charged, "ai_limit": limit}})


@app.get("/research/formula/saved")
def formula_saved(profile=Depends(current_profile)):
    return ok(formula_page(profile))


def save_formula(profile, req: FormulaSaveReq, sid: str | None = None) -> dict:
    if req.notify and not allows(profile["_plan"], "formula_alerts"):
        upgrade(f"Daily messages of new matches are on the {PLANS[FEATURE_PLAN['formula_alerts']]['name']} plan. Your screen can still be "
                "saved without them.")
    limit = limit_of(profile, "formula_screens")
    try:
        s = formula_screen.save(profile["id"], req.name, req.region, req.formula, req.notify, limit, sid)
    except formula_screen.FormulaError as e:
        err(400, "bad_formula", str(e))
    except formula_screen.LimitReached as e:
        upgrade(plan_limit_message(profile["_plan"], "formula_screens", f"Your {PLANS[profile['_plan']]['name']} plan keeps {e.limit} saved "
                                   f"formula screen{'s' if e.limit != 1 else ''}. Delete one to save another", "saved formula screens"),
                "formula_limit")
    if s is None:
        err(404, "not_found", "That formula screen is gone. Reload the page.")
    return {"screen": formula_screen.view(s), **formula_page(profile)}


@app.post("/research/formula/saved")
def create_formula(req: FormulaSaveReq, profile=Depends(current_profile)):
    throttle(profile, "formula_save", 60, 3600, "That's a lot of saved formula screens in an hour. Try again later.")
    return ok(save_formula(profile, req))


@app.put("/research/formula/saved/{sid}")
def edit_formula(sid: str, req: FormulaSaveReq, profile=Depends(current_profile)):
    if not formula_screen.valid_id(sid):
        err(404, "not_found", "That formula screen is gone. Reload the page.")
    throttle(profile, "formula_save", 60, 3600, "That's a lot of formula screen changes in an hour. Try again later.")
    return ok(save_formula(profile, req, sid))


@app.delete("/research/formula/saved/{sid}")
def delete_formula(sid: str, profile=Depends(current_profile)):
    if not formula_screen.valid_id(sid) or not formula_screen.delete(profile["id"], sid):
        err(404, "not_found", "That formula screen is gone. Reload the page.")
    return ok(formula_page(profile))


# ---------- backtest a screen (feat118): a formula screen as a rebalanced equal-weight basket, after costs ----------
from . import screen_backtest  # noqa: E402


def screen_bt_limits(profile) -> dict:
    """What the person's plan includes for a screen backtest: a count a day (None: unlimited), the years back, quarterly rebalancing."""
    return {"per_day": limit_of(profile, "screen_backtests_per_day"), "years": limit_of(profile, "screen_backtest_years"),
            "quarterly": bool(limit_of(profile, "screen_backtest_quarterly"))}


def screen_bt_used(profile) -> int:
    since = datetime.now(IST).replace(hour=0, minute=0, second=0, microsecond=0).isoformat()
    return db.count_usage(profile["id"], "screen_backtest", since)


def screen_bt_candles(region: str, symbol: str, days: int) -> list[dict]:
    """A company's daily candles for a screen backtest: the breadth run's read (kept out of the price cache), and for India, when the
    broker's data login is off, the other source's (read exactly, so the chart cache is not filled with a whole market)."""
    try:
        return breadth_load(region, symbol, days)
    except Exception:
        if region != "IN":
            raise
    from .intel.company import _yahoo_in
    return research_hub.yahoo.chart(_yahoo_in(symbol), "1d", days, exact=True)["candles"]


def screen_bt_deps():
    return SimpleNamespace(
        load=screen_bt_candles,
        bench=lambda region, days: research_hub.yahoo.chart(screen_backtest.BENCH[region][0], "1d", days, exact=True)["candles"],
        facts=lambda region, symbol: old_quarters.facts(figure_scale.facts_checked((stock_pages._setting(f"stocks:page:{region}:{symbol}") or {}).get("facts"))),
        rows=lambda region: screens.load_index(region).get("rows") or [],
        today=lambda: datetime.now(IST).date())


@app.get("/research/formula/backtest/plan")
def screen_backtest_plan(profile=Depends(current_profile)):
    """The plan's limits for backtesting a screen, today's count, which fields can be tested, and the caveats the page shows."""
    lim = screen_bt_limits(profile)
    used = screen_bt_used(profile)
    today = screen_bt_deps().today()
    return ok({"limits": lim, "used": used, "left": None if lim["per_day"] is None else max(0, lim["per_day"] - used),
               "plan": PLANS[profile["_plan"]]["name"], "testable": screen_backtest.testable_ids(),
               "rank_extra": screen_backtest.RANK_EXTRA, "universe": screen_backtest.MAX_UNIVERSE, "default_cap": screen_backtest.DEFAULT_CAP,
               "max_cap": screen_backtest.MAX_CAP, "max_gap": screen_backtest.MAX_GAP, "max_shift": screen_backtest.MAX_SHIFT,
               "days": {r: {"from": screen_backtest.first_day(r, today).isoformat(), "to": today.isoformat()} for r in screen_backtest.MAX_DAYS}, "caveats": screen_backtest.CAVEATS, "lag_days": screen_backtest.LAG_DAYS,
               "benchmarks": {r: {"name": b[1], "kind": b[2]} for r, b in screen_backtest.BENCH.items()}})


@app.post("/research/formula/backtest")
def screen_backtest_start(req: ScreenBacktestReq, profile=Depends(current_profile)):
    """Start a backtest of a screen: the answer when the same one was kept, else a job the page polls. Counted on the plan's daily allowance
    when a run finishes; a run already going counts against it too, so parallel requests can't pass the limit together."""
    throttle(profile, "screen_backtest", 12, 60, "You're starting screen backtests very quickly. Wait a minute, then try again.")
    lim = screen_bt_limits(profile)
    try:
        spec = screen_backtest.clean(req.model_dump(), lim, screen_bt_deps().today())
    except screen_backtest.PlanError as e:
        upgrade(str(e))
    except screen_backtest.BacktestError as e:
        err(400, "bad_screen_backtest", str(e))
    stamp = f"{screens.version(spec['region'])}:{formula_screen.snapshot(spec['region']).get('at')}:{datetime.now(IST).date().isoformat()}"
    kept = screen_backtest.cached(screen_backtest.spec_key(spec, stamp))
    if kept is None and lim["per_day"] is not None and screen_bt_used(profile) + screen_backtest.running(profile["id"]) >= lim["per_day"]:
        upgrade(f"You've used all {lim['per_day']} screen backtest{'s' if lim['per_day'] != 1 else ''} today on the {PLANS[profile['_plan']]['name']} plan. "
                "The count starts again at midnight India time." + lift(profile["_plan"], "screen_backtests_per_day", "screen backtests"), "screen_backtest_limit")
    try:
        got = screen_backtest.start(profile["id"], spec, screen_bt_deps(), stamp, lambda: db.add_usage(profile["id"], "screen_backtest"))
    except screen_backtest.BacktestError as e:
        err(429, "busy", str(e))
    return ok(got)


@app.get("/research/formula/backtest/{job}")
def screen_backtest_job(job: str, profile=Depends(current_profile)):
    """A started backtest: its progress, and the result or the plain-words reason when it is over."""
    if not re.fullmatch(r"[0-9a-f]{16}", job):
        err(404, "not_found", "That test is gone. Start it again.")
    got = screen_backtest.status(job, profile["id"])
    if got is None:
        err(404, "not_found", "That test is gone. Start it again.")
    return ok(got)


# ---------- market breadth: how many stocks take part in the market's moves ----------
def breadth_load(region: str, symbol: str, days: int, max_wait: float | None = None) -> list[dict]:
    """A stock's daily candles for the breadth run, kept out of the price cache (a whole market would empty it). `max_wait`: a page's
    read gives up (KiteBusy) rather than queue longer than that behind the jobs' reads for the broker's request turns."""
    if region == "IN":
        inst = kite.equity(symbol)
        if not inst:
            raise LookupError("not listed")
        bars = kite.history(inst["token"], "1d", days, store=False, **({"max_wait": max_wait} if max_wait is not None else {}))
        # LIVE21B-013: as the exchange printed them (the broker scales every candle before an extraordinary dividend), so the run's
        # 52-week highs and lows, the movers' marks and the stored trend scans read the year's real range, as the company pages do
        return stock_pages.broker_as_traded(bars, inst.get("symbol") or symbol)
    # the day's closes as settled, never a copy the source's edge kept from mid-session (LIVE16A-001)
    return markets.provider(region).history({"token": symbol}, "1d", days, settled=True)


STOCK_OPTIONS = "NFO"                  # the exchange segment NSE's stock options are listed under in the broker's instrument list


def results_options(symbol: str, day: str | None) -> dict | None:
    """The first expiry of a stock's options on or after a results day, and the move its at-the-money straddle prices in."""
    if not kite.ready():
        return None
    # stock options are listed under the derivatives segment, "NFO" (the instrument list's exchange), never "NSE": asked for "NSE"
    # every stock had no expiry and the column was blank for every F&O name (LIVE4-002)
    expiries = [e for e in options_data.expiries(STOCK_OPTIONS, symbol) if not day or e >= day]
    if not expiries:
        return None
    return results_calendar.straddle_move(options_data.chain(STOCK_OPTIONS, symbol, expiries[0], around=1))


def results_options_many(symbols: list[str], day: str | None) -> dict[str, dict | None]:
    """results_options for several stocks in two quote calls (every stock's price, then every at-the-money call and put), not two
    per stock: the broker answers one quote call a second, so eight stocks read one by one took the call's whole time (LIVE4-002)."""
    out: dict[str, dict | None] = {s: None for s in symbols}
    if not kite.ready():
        return out
    picks = {}
    for s in symbols:
        expiries = [e for e in options_data.expiries(STOCK_OPTIONS, s) if not day or e >= day]
        c = options_data.contracts(STOCK_OPTIONS, s, expiries[0]) if expiries else None
        if c and c.strikes:
            picks[s] = c
    if not picks:
        return out
    spot_keys = {s: options_data.spot_key(STOCK_OPTIONS, s) for s in picks}
    spots = options_data.quotes([k for k in spot_keys.values() if k])
    legs = {}
    for s, c in picks.items():
        spot = (spots.get(spot_keys[s] or "") or {}).get("ltp")
        if spot:
            atm = c.atm(spot)
            legs[s] = (spot, atm, c.key("CE", atm), c.key("PE", atm), c.expiry)
    q = options_data.quotes([k for v in legs.values() for k in v[2:4] if k])
    for s, (spot, atm, ce, pe, expiry) in legs.items():
        out[s] = results_calendar.straddle_move({"spot": spot, "expiry": expiry, "rows": [{"strike": atm, "ce": q.get(ce or ""), "pe": q.get(pe or "")}]})
    return out


# the results page's reads wait at most 3 s for a broker turn: behind a job's queue they come back "pending" and are asked again
def results_filed(symbol: str) -> list[str]:
    """site89b: the days a US company filed its earnings releases (8-K, item 2.02) with the SEC, from its filing list (cached six hours):
    its earlier results days, for the Results page's usual move."""
    return [d["at"] for d in sec.documents(sec_feed.submissions(sec_feed.cik(symbol)), days=results_calendar.PAST_BACK_DAYS)
            if d["kind"] == "earnings_release"]


def results_times(region: str, symbol: str) -> dict[str, str]:
    """rel225: {results day: before the open, during or after the session}: a US company's earnings releases by the time the SEC took them (its
    filing list, cached six hours), an Indian one's results filings by the exchange's time, from what is kept (never a read of the exchange)."""
    from . import results_react
    if region == "US":
        return {d["at"]: c for d in reversed(sec.documents(sec_feed.submissions(sec_feed.cik(symbol)), days=results_calendar.PAST_BACK_DAYS))
                if d.get("accepted") and (c := results_react.session_on("US", d["accepted"], d["at"]))}
    from .company_engine.figures import kept
    return results_react.times_of(region, (kept.stored(kept.FILINGS_KIND, region, symbol) or {}).get("rows"))


results_calendar.setup(history=lambda r, s, d: breadth_load(r, s, d, max_wait=3.0), options=results_options, options_many=results_options_many,
                       filed=results_filed, times=results_times)
# a theme's companies outside the stored heatmap rows are read on demand, with the same short wait for a broker turn (LIVE6-005)
heatmap.setup(history=lambda r, s, d: breadth_load(r, s, d, max_wait=3.0))


def breadth_index(region: str, symbol: str, days: int) -> list[dict]:
    if region == "IN":
        hit = kite.by_symbol(symbol)
        if not hit:
            raise LookupError("index not found")
        return kite.history(hit["token"], "1d", days, store=False)
    return markets.provider(region).history({"token": symbol}, "1d", days, settled=True)      # as breadth_load (LIVE16A-001)


def breadth_alerts(region: str, groups: list[str], now):
    breadth.check_alerts(groups, now, lambda uid: db.get_profile(uid), lambda p: allows(access_plan(p), "breadth"))
    try:                # feat108: the formula screens' daily new-match messages, from the indicator rows this run just stored
        formula_screen.daily(region, now, lambda uid: db.get_profile(uid), lambda p: allows(access_plan(p), "formula_alerts"),
                             lambda p: limit_of(p, "formula_screens"))
    except Exception as e:
        print("formula screen messages failed:", region, str(e)[:160])


breadth_runner = breadth.Runner(lambda r, s, d: breadth_load(r, s, d), lambda r, s, d: breadth_index(r, s, d),
                                lambda name: filings_feed.index_members(name), lambda: filings_feed.all_equities(),
                                after=lambda r, g, now: breadth_alerts(r, g, now))
def _mood_again(region: str) -> None:
    """The Mood card read again for everyone (after a breadth run that corrected the stored closes, LIVE16A-001)."""
    from .intel import routes as intel_routes
    intel_routes.mood_hub().refresh_now(region)


breadth_job = breadth.Job(breadth_runner, lambda r: kite.ready() if r == "IN" else True,
                          check_read=lambda r, s: breadth_load(r, s, 30, **({"max_wait": 5.0} if r == "IN" else {})), after_repair=_mood_again)
breadth_live_runner = breadth_live.Live(
    lambda syms: kite.quote(syms), kite.ready,
    lambda region, now: breadth_live.rebuild_base(lambda r, s, d: breadth_load(r, s, d), region, now))
breadth_live_job = breadth_live.LiveJob(breadth_live_runner)


_breadth_views = TTLCache(max_items=60, max_bytes=16 * 1024 * 1024)
BREADTH_VIEW_FOR = 20                  # seconds one reading of a group's stored days is shared by every page (LIVE-1: pages read it each minute)


def breadth_view_shared(group: str, range_: str, full: bool, brief: bool) -> dict:
    """The stored days' view of a group (parsed from its stored history, the costly part of the answer), kept for a few seconds
    for everyone; a copy, since the route adds to it. The live points are not in it: they are read for each request."""
    key = (group, range_, full, brief)
    hit = _breadth_views.get(key)
    if hit is None:
        hit = breadth.view(group, range_, full=full, brief=brief)
        _breadth_views.set(key, hit, BREADTH_VIEW_FOR)
    return dict(hit)


@app.get("/invest/breadth")
def market_breadth(group: str = breadth.DEFAULT, range: str = "1y", brief: bool = False, profile=Depends(current_profile), live_only: bool = False):
    """A group of stocks' breadth: today's numbers on every plan; the history, charts and sector table on Basic and up.
    `live_only`: just the live card's points and the "next count due" note, for a page already open (LIVE-1: it asks each minute
    while India trades, and has the history already)."""
    if group not in breadth.GROUPS:
        err(404, "not_found", "Pick a group of stocks from the list.")
    if range not in breadth.RANGES:
        err(400, "bad_range", "Pick a time range from the list.")
    out = breadth_view_shared(group, range, allows(profile["_plan"], "breadth"), brief or live_only)
    out["plan_needed"] = PLANS[FEATURE_PLAN["breadth"]]["name"]
    live = breadth_live.settled(breadth_live.view(group, ready=kite.ready()), (out.get("today") or {}).get("day"))
    if brief and live:
        # the Invest home's card: the newest live point only (R7T-010: the card showed the 8 Oct close after the open
        # while the breadth page was live)
        live = {**live, "points": live["points"][-1:]}
    out["live"] = live
    # after the close, before the evening's count: the page and the card say the newest day and when the next is due (R8B-008)
    region = out["group"].get("region") or "IN"
    # a group with no live view (the US) says so while its session trades too, and when its count comes (R9R-007)
    out["pending"] = stock_pages.day_due(region, (out.get("today") or {}).get("day") or out.get("as_of"),
                                         due=breadth.due_label(region), during=region not in breadth_live.LIVE_REGIONS)
    if out["pending"] and breadth.update_failed(region, out["pending"]):
        out["pending"] = {**out["pending"], "failed": True}
    if live_only:
        return ok({"live": out["live"], "pending": out["pending"], "as_of": out.get("as_of")})
    return ok(out)


def breadth_alerts_view(profile) -> dict:
    return {"items": breadth.alerts_of(profile["id"]), "limit": breadth.MAX_ALERTS, "channels": stock_alerts.channels(profile)}


@app.get("/invest/breadth/alerts")
def breadth_alert_list(profile=Depends(current_profile)):
    """The user's alerts on a group's share of stocks above the 50-day average, and where they would be sent."""
    return ok(breadth_alerts_view(profile))


@app.post("/invest/breadth/alerts")
def breadth_alert_add(req: BreadthAlertReq, profile=Depends(current_profile)):
    need(profile, "breadth", "Market breadth alerts")
    throttle(profile, "breadth_alert", 30, 3600, "That's a lot of alert changes in an hour. Try again later.")
    try:
        breadth.add_alert(profile["id"], req.group, req.level)
    except breadth.AlertError as e:
        err(400, "bad_alert", str(e))
    return ok(breadth_alerts_view(profile))


@app.delete("/invest/breadth/alerts/{aid}")
def breadth_alert_delete(aid: str, profile=Depends(current_profile)):
    if not breadth.delete_alert(profile["id"], aid[:24]):
        err(404, "not_found", "That alert is gone. Reload the page.")
    return ok(breadth_alerts_view(profile))


@app.post("/admin/breadth/run")
def admin_breadth_run(region: str = "IN", full: bool = False, _=Depends(admin.leader_admin)):
    """Work out a market's breadth now, in the background (the whole two years with `full`)."""
    if region not in breadth.REGIONS:
        err(400, "bad_region", "India (IN) or the US.")
    if breadth_runner.running:
        err(409, "busy", "A breadth run is already going.")

    def work():
        breadth._set_status(region, started_at=breadth._now(), last_error=None)
        try:
            r = breadth_runner.run(region, full=full or None)
            if isinstance(r, dict) and r.get("ok") is False:
                breadth._set_status(region, last_error=str(r.get("error") or "")[:200], failed_at=breadth._now())
        except Exception as e:
            print("breadth run failed:", region, str(e)[:160])
            breadth._set_status(region, last_error=str(e)[:200], failed_at=breadth._now())
    threading.Thread(target=work, daemon=True, name="breadth-now").start()
    return {"started": True, "region": region, "status": breadth.status()}


@app.post("/admin/redflags/run")
def admin_redflags_run(region: str = "IN", _=Depends(admin.leader_admin)):
    """Read a region's red-flag filings now, in the background (India: the exchange's announcements; US: 8-K items and 13D/13G)."""
    if region not in redflags.REGIONS:
        err(400, "bad_region", "India (IN) or the US.")
    if redflags_runner.running:
        err(409, "busy", "A red-flag read is already going.")

    def work():
        try:
            redflags_runner.run(region)
        except Exception as e:
            print("red-flag read failed:", region, str(e)[:160])
            redflags._set_state(region, last_error=str(e)[:200], failed_at=redflags._now())
    threading.Thread(target=work, daemon=True, name="redflags-now").start()
    return {"started": True, "region": region, "state": redflags.state(region)}


@app.get("/admin/business-updates/coverage")
def admin_biz_coverage(_=Depends(admin.admin_profile)):
    """The business updates audit: per category and company, whether it was looked through, how many filings were read, how many months
    back the figure goes and how old the newest one is (from what is stored; nothing is read)."""
    return biz_updates.coverage()


@app.get("/admin/business-updates/index")
def admin_biz_index(_=Depends(admin.admin_profile)):
    """The NIFTY 100's business updates coverage line: how many have one read in the last 120 days, and why each other hasn't (LO1-3)."""
    return biz_updates.index_coverage()


@app.get("/admin/business-updates/reliability")
def admin_biz_reliability(_=Depends(admin.admin_profile)):
    """Which sectors and companies read into checked figures, from the filings read so far."""
    return biz_updates.reliability()


@app.get("/admin/breadth")
def admin_breadth(_=Depends(admin.admin_profile)):
    """Each market's last breadth run, and whether one is going now."""
    return {"status": breadth.status(), "job": breadth_job.status, "running": breadth_runner.running,
            "live": breadth_live.status(), "live_job": breadth_live_job.status}


@app.get("/admin/storage")
def admin_storage(_=Depends(admin.admin_profile)):
    """How full the main database is (and the second one, when it's set up), its biggest tables and settings."""
    return storage.report()


@app.post("/admin/storage/clean")
def admin_storage_clean(_=Depends(admin.leader_admin)):
    """R210: the nightly storage cleaner's run now, in the background (storage_clean)."""
    from . import storage_clean
    if not storage_clean.start():
        err(409, "busy", "A clean-up is already running.")
    return {"started": True, "message": "Cleaning up: Storage says what was removed in a minute or two."}


@app.post("/admin/storage/move")
def admin_storage_move(_=Depends(admin.admin_profile)):
    """Move the market-wide data to the second database, in the background."""
    if market_store.store() is None:
        err(400, "no_market_db", "Add a Postgres on Railway and set MARKET_DATABASE_URL on the backend first.")
    if not storage.start_move():
        err(409, "busy", "A move is already running.")
    return {"started": True}


@app.post("/admin/storage/move-users")
def admin_storage_move_users(_=Depends(admin.leader_admin)):
    """Move users' own data from Supabase to Railway's Postgres: marked wanted, then the server restarts and copies it
    before answering anything (app/maindb.py). About a minute without the site."""
    ms = market_store.store()
    if ms is None:
        err(400, "no_market_db", "Add a Postgres on Railway and set MARKET_DATABASE_URL on the backend first.")
    if maindb.forced_supabase():
        err(400, "forced_supabase", "MAIN_DATABASE=supabase is set on the backend: remove it first.")
    if db.on_railway():
        err(409, "already_moved", "Users' data is already on Railway.")
    maindb.request(ms)
    try:
        manager.persist(only_dirty=False)          # every live session's latest state goes across with the rest
    except Exception as e:
        print("move users' data: could not save live sessions first:", e)
    restart_process()
    return {"restarting": True}


@app.delete("/notebooks/{nid}/experiments/{version}")
def delete_experiment(nid: str, version: int, profile=Depends(current_profile)):
    nb = get_notebook(profile, nid)
    if not any(e["v"] == version for e in nb.get("experiments") or []):
        err(404, "not_found", "Test not found.")
    exps = nb.get("experiments") or []
    nb["next_v"] = max(nb.get("next_v") or 1, max(e["v"] for e in exps) + 1)     # the deleted number is not handed out again
    library.take_down([e for e in exps if e["v"] == version])             # its public link and library entry go with it
    nb["experiments"] = [e for e in nb.get("experiments") or [] if e["v"] != version]
    nb["summary"] = research.summary(nb["experiments"])
    save_notebook(profile, nb)
    return {"deleted": True}


# ---------- live paper trading ----------
@app.post("/live/sessions")
def start_live(req: LiveStartReq, profile=Depends(current_profile)):
    s = req.strategy
    if not s.entry:
        err(400, "no_entry_rules", "Add at least one entry rule before going live.")
    _, inst = get_instrument(req.instrument)
    check_features(profile, s, inst)
    if req.stopDefault and s.risk.sl:
        inst = {**inst, "stopDefault": True}          # kept with the session, so its page says it before and after a restart
    return ok(start_session(profile, s, inst).snapshot())


def start_session(profile, s, inst):
    """Start paper trading, using up the free plan's one-off live trial on the first start."""
    start_trial = False
    if profile["_plan"] == "free":
        t = trial_state(profile)
        if t["started"] and not t["active"]:
            upgrade(f"Your Free plan's {PLANS['free']['live_trial_days']}-market-day paper trading trial has ended. Basic runs "
                    f"{PLANS['basic']['live_limit']} strategies at a time with no end date.", "trial_ended")
        start_trial = not t["started"]
        if start_trial:
            db.update_profile(profile["id"], live_trial_started_at=db.now_iso())
    try:
        sess = manager.start(profile, profile["_plan"], s, inst)
    except Exception as e:
        if start_trial:  # the session never ran, so don't use up the free trial
            db.update_profile(profile["id"], live_trial_started_at=None)
        if isinstance(e, LimitError):
            upgrade(str(e) + lift(profile["_plan"], "live_limit", "paper sessions"), "live_limit")
        if isinstance(e, ValueError):
            err(400, "cannot_start", str(e))
        if not isinstance(e, HTTPException):     # the price feed failed while loading the warm-up candles
            report(e, where="start paper session")
            err(503, "prices_unavailable", "Couldn't load the price history this strategy needs to start. Nothing was "
                                           "started; try again in a minute.")
        raise
    invite_rewards.safe_touch(profile, "paper")
    return sess


@app.post("/live/groups")
def start_live_group(req: GroupLiveReq, profile=Depends(current_profile)):
    """Paper trade a strategy on a whole group of instruments with one pot of capital."""
    s, g = req.strategy, req.group
    if not s.entry and not s.shortEntry:
        err(400, "no_entry_rules", "Add at least one entry rule before going live.")
    if s.tf == "1d":
        err(400, "group_daily", "Paper trading a group needs intraday candles (5-minute, 15-minute or 1-hour). "
            "Daily groups can be tested in a notebook.")
    prov = markets.provider(g.market)
    if prov is None or not prov.ready():
        err(503, "data_offline", "Market data for this market is offline right now. Try again soon.")
    ids, missing = universes.resolve(markets, g.market, [m.model_dump() for m in g.members])
    insts = [markets.resolve(i)[1] for i in ids]
    insts = [i for i in insts if i]
    need(profile, "group_live", "Paper trading a group")
    if req.fast.ticks or req.fast.maxSpreadPct:
        need(profile, "fast_entries", "Faster entries and the spread limit")
    check_group_size(profile, len(insts))
    if len(insts) < 2:
        err(400, "group_empty", "Fewer than two of this group's instruments could be found.")
    for i in insts:
        check_features(profile, s, i)
    cur = insts[0].get("currency") or ("INR" if g.market == "IN" else "")
    inst = {"id": f"GROUP:{g.id}", "type": "GROUP", "symbol": f"{g.name} ({len(insts)})", "market": g.market,
            "currency": cur, "tz": insts[0].get("tz"), "maxOpen": min(g.maxOpen, len(insts)),
            "members": [i["id"] for i in insts], "names": {i["id"]: i.get("symbol") for i in insts}, "missing": missing,
            **({"stopDefault": True} if req.stopDefault and s.risk.sl else {}),
            "fast": req.fast.model_dump() if g.market == "IN" else {**req.fast.model_dump(), "ticks": False, "maxSpreadPct": 0}}
    return ok(start_session(profile, s, inst).snapshot())


@app.get("/live/overview")
def live_overview(rows: bool = False, profile=Depends(current_profile)):
    """Every running paper session together: open value, today, total P&L, worst day, worst fall. `rows`: with every session of the person's, the stopped ones
    too, as a row with its value at each day's close and what holding the share would have been worth (the page's picture, paper_view.py)."""
    snaps, live = [], []
    for s in manager.user_running(profile["id"]):
        try:
            snaps.append(s.snapshot())
            live.append((snaps[-1], list(getattr(s, "bars", None) or [])))
        except Exception as e:
            print("overview: snapshot failed:", s.id, e)
    listed = db.user_sessions(profile["id"]) if rows or not leader.leading() else []
    if not leader.leading():      # another container runs the sessions: their last saved state
        for r in listed:
            row = db.get_session_row(profile["id"], r["id"]) if r["status"] == "running" else None
            if row and row.get("status") == "running":
                try:
                    snaps.append(stored_snapshot(row))
                    live.append((snaps[-1], snaps[-1].get("bars")))
                except Exception as e:
                    print("overview: stored snapshot failed:", r["id"], e)
    today = datetime.now(IST).date().isoformat()
    out = risk.summary(snaps, today)
    if rows:
        ended = [(r["id"], r.get("stopped_at")) for r in listed if r["status"] not in ("running", "paused")]
        out["rows"] = paper_view.rows(live, ended, lambda ids: db.session_rows(profile["id"], ids), stored_snapshot, today)
    return out


@app.get("/live/sessions")
def list_live(profile=Depends(current_profile)):
    live = manager.user_running(profile["id"])
    running = {s.id for s in live}
    # a session done for the day at its daily loss cap says so on the list too, not only on its own page (R70-005)
    capped = {s.id for s in live if getattr(getattr(s, "engine", None), "halted", False) is True}
    rows = db.user_sessions(profile["id"])
    for r in rows:
        if r["status"] == "running" and r["id"] not in running and leader.leading():
            r["status"] = "paused"   # server restarted and the session could not reattach yet (another container: it runs there)
        if r["id"] in capped:
            r["cap_hit"] = True
    return rows


@app.get("/live/sessions/{sid}")
def get_live(sid: str, profile=Depends(current_profile)):
    sid = check_id(sid)
    s = manager.sessions.get(sid)
    if s and s.user_id == profile["id"]:
        snap = s.snapshot()
    else:
        row = db.get_session_row(profile["id"], sid)
        if not row:
            err(404, "not_found", "Session not found.")
        snap = stored_snapshot(row)
    snap["orders"] = orders_from(snap.get("events") or [])
    return ok(snap)


STORED_NOTICE = "Updating: these figures are from the session's last saved state."


def stored_snapshot(row: dict) -> dict:
    """A session not running here, from its saved state. A running one runs on another container (or is reattaching)."""
    kind = (row.get("instrument") or {}).get("type")
    if kind == "GROUP":
        from .group_live import stopped_snapshot as group_stopped
        snap = group_stopped(row)
    elif kind == "OPTIONS":
        snap = options_stopped(row)
    else:
        snap = live_stopped(row)
    if row.get("status") == "running":
        snap["notice"] = STORED_NOTICE
    return snap


def orders_from(events: list[dict]) -> list[dict]:
    """The session's orders, newest first, in the shape the app shows."""
    return [{"side": e["side"], "qty": e["qty"], "price": e["px"], "reason": e.get("why"), "pnl": e.get("pnl"),
             "ts": e["t"]} for e in reversed(events[-200:]) if "side" in e]     # an options skip line isn't an order


@app.post("/live/sessions/{sid}/stop")
def stop_live(sid: str, profile=Depends(current_profile)):
    sid = check_id(sid)
    s = manager.sessions.get(sid)
    if s and s.user_id == profile["id"]:
        manager.stop(sid, "Stopped by you.")
    elif db.get_session_row(profile["id"], sid):
        db.update_session(sid, status="stopped", stopped_at=db.now_iso(), stop_reason="Stopped by you.")
    else:
        err(404, "not_found", "Session not found.")
    return {"stopped": True}


@app.delete("/live/sessions/{sid}")
def delete_live(sid: str, profile=Depends(current_profile)):
    """Delete a stopped session and its orders. A running one has to be stopped first."""
    sid = check_id(sid)
    s = manager.sessions.get(sid)
    row = db.get_session_row(profile["id"], sid)
    if not row:
        err(404, "not_found", "Session not found.")
    if (s and s.user_id == profile["id"]) or row["status"] == "running":
        err(409, "still_running", "Stop this session before deleting it.")
    db.delete_session(profile["id"], sid)
    return {"deleted": True}


@app.delete("/live/sessions")
def clear_stopped_live(profile=Depends(current_profile)):
    """Delete every stopped session. Running ones are left alone."""
    return {"deleted": db.delete_stopped_sessions(profile["id"])}


# ---------- options (live paper trading only) ----------
def options_ready():
    if not options_data.ready():
        # when it comes back, in India time, as every other offline answer says (R48-004)
        err(503, "data_offline", offline_when("Option quotes come from the live feed, which is offline until the daily data login completes."))


UNDERLYINGS_KEY = "options:underlyings:last"     # app_settings: the last list of option underlyings read from the live contract list
_underlyings_kept = {"day": None}


def keep_underlyings(rows: list[dict]) -> None:
    """The day's list of option underlyings, kept once a day for the hours the live feed is offline (LIVE11B-006)."""
    today = positioning.ist_now().date().isoformat()
    if _underlyings_kept["day"] == today or not rows:
        return
    try:
        db.set_setting(UNDERLYINGS_KEY, json.dumps({"day": today, "rows": rows}))
        _underlyings_kept["day"] = today
    except Exception as e:                         # the page has its answer either way
        print("option underlyings not kept:", str(e)[:120])


def stored_underlyings() -> list[dict] | None:
    """The last kept list of option underlyings with the expiries already past taken out, each marked `stored` (the exchange's list of
    F&O underlyings changes rarely; their quotes need the live feed). None when nothing was kept."""
    today = positioning.ist_now().date().isoformat()
    try:
        kept = json.loads(db.get_setting(UNDERLYINGS_KEY) or "null") or {}
    except Exception:                              # the store down or a value of another shape: nothing kept
        kept = {}
    out = []
    for u in (kept.get("rows") if isinstance(kept, dict) else None) or []:
        if not isinstance(u, dict):
            continue
        ex = [e for e in u.get("expiries") or [] if isinstance(e, str) and e >= today]
        if not ex:
            continue
        lots = {e: n for e, n in (u.get("lots") or {}).items() if e in ex}
        out.append({**u, "expiries": ex, "lots": lots, "lot": lots.get(ex[0], u.get("lot")), "stored": True})
    return out or None


@app.get("/options/underlyings")
def options_underlyings(offline: str | None = Query(None, max_length=8), profile=Depends(current_profile)):
    """The option underlyings the live contract list has. With `offline=list` the answer is always a list, never a 503 while the live feed is
    offline: {"offline": the offline line or null, "rows": the live list, or offline the recorded and kept ones /options/recorded gives}
    (LIVE18B-008: every load of /options got a 503 here and then asked /options/recorded, a second round trip before its offline note)."""
    if offline == "list":
        if not options_data.ready():
            return {"offline": offline_when("Option quotes come from the live feed, which is offline until the daily data login completes."),
                    "rows": options_recorded(profile)}
        got = options_data.underlyings()
        keep_underlyings(got)
        return {"offline": None, "rows": got}
    options_ready()
    got = options_data.underlyings()
    keep_underlyings(got)              # for the hours the feed is offline (/options/recorded lists it then)
    return got


def recorded_options(exchange: str, underlying: str, expiry: str = "current") -> "opt_recorded.Recorded":
    """With the live feed offline, an index's last recorded chain stands in for it (DB-001: the builder showed nothing all
    weekend while Positioning showed the recorded chain); without a recording, the offline answer."""
    now = positioning.ist_now()
    rec = positioning.recorded_chain(underlying, expiry, now.date(), now) if positioning.NAMES.get(underlying) == exchange else None
    if not rec:
        options_ready()
        err(503, "data_offline", offline_when("Option quotes come from the live feed, which is offline until the daily data login completes."))
    return opt_recorded.Recorded(exchange, underlying, rec)


@app.get("/options/recorded")
def options_recorded(profile=Depends(current_profile)):
    """The indices whose chains are recorded, as /options/underlyings lists them, from each one's last recording: what the
    builder can price while the live feed is offline (DB-001)."""
    now = positioning.ist_now()
    out = []
    for name, ex in positioning.NAMES.items():
        try:
            rec = positioning.recorded_chain(name, "current", now.date(), now)
        except Exception as e:                     # the database: the builder says it's offline, as before
            print("recorded chain unavailable:", name, str(e)[:120])
            rec = None
        if rec:
            out.append(opt_recorded.Recorded(ex, name, rec).underlying())
    # every other F&O underlying from the last list the live feed gave, marked stored: browsable in the picker outside market hours,
    # priced once the feed is back (LIVE11B-006: "Other underlyings (0)" with the feed offline)
    have = {(u.get("exchange"), u.get("name")) for u in out}
    try:
        kept = stored_underlyings() or []
    except Exception as e:                         # the recorded ones still answer
        print("kept underlyings unavailable:", str(e)[:120])
        kept = []
    out += [u for u in kept if (u.get("exchange"), u.get("name")) not in have]
    return out


@app.get("/options/kept")
def options_kept(underlying: str = "NIFTY", expiry: str = "current", profile=Depends(current_profile)):
    """An index's last recorded chain, whether the live feed is up or not: what the builder's picture is first drawn on, so opening the page or trying
    another structure reads nothing outside (Release 241). An underlying StratLab doesn't record has no rows: its picture waits for a priced preview."""
    if not re.fullmatch(r"[A-Z0-9&-]{1,30}", underlying) or not re.fullmatch(r"current|next|month|\d{4}-\d{2}-\d{2}", expiry):
        err(400, "bad_request", "Pick an underlying and an expiry.")
    now, rec = positioning.ist_now(), None
    if underlying in positioning.NAMES:
        try:
            rec = positioning.recorded_chain(underlying, expiry, now.date(), now)          # held two minutes in positioning's own bounded cache
        except Exception as e:                     # the database: the picture waits for a priced preview, as an unrecorded one does
            print("recorded chain unavailable:", underlying, str(e)[:120])
    if not rec:
        return {"expiry": None, "rows": [], "spot": None, "recorded": True, "as_of": None}
    return opt_greeks.add_to_chain(opt_recorded.Recorded(positioning.NAMES[underlying], underlying, rec).chain(around=15), now)


@app.get("/options/chain")
def options_chain(exchange: str = "NFO", underlying: str = "NIFTY", expiry: str = "current", profile=Depends(current_profile)):
    if exchange not in ("NFO", "BFO", "MCX", "CDS") or not re.fullmatch(r"[A-Z0-9&-]{1,30}", underlying) or \
            not re.fullmatch(r"current|next|month|\d{4}-\d{2}-\d{2}", expiry):
        err(400, "bad_request", "Pick an exchange, an underlying and an expiry.")
    if not options_data.ready():
        # the last recorded chain, marked as recorded and when: the page says "as of last close" (DB-001)
        return opt_greeks.add_to_chain(recorded_options(exchange, underlying, expiry).chain(), positioning.ist_now())
    # each strike's IV and Greeks are model estimates, on every plan
    return opt_greeks.add_to_chain(options_data.chain(exchange, underlying, expiry), positioning.ist_now())


# ---------- derivatives positioning (Trade) ----------
def _pos_name(name: str) -> str:
    if name not in positioning.NAMES:
        err(400, "bad_request", "Pick NIFTY, BANKNIFTY, FINNIFTY, MIDCPNIFTY or SENSEX.")
    return name


@app.get("/trade/positioning")
def trade_positioning(brief: bool = False, pcr: bool = True, profile=Depends(current_profile)):
    """The newest participant-wise open interest and volume, FII/DII cash flows and each index's PCR (left out with
    pcr=false, for the page that asks for them on their own). Today's numbers are on every plan; the history and the
    IV percentile and rank are on Basic and up."""
    out = positioning.summary(options_data, allows(profile["_plan"], "positioning"), brief=brief, with_pcr=pcr)
    out["plan_needed"] = PLANS[FEATURE_PLAN["positioning"]]["name"]
    # the stocks in the F&O ban period, for Trade home's market strip (DC-001)
    out["fo_ban"] = sorted(stock_futures._banned())
    return ok(out)


@app.get("/trade/positioning/pcr")
def trade_positioning_pcr(profile=Depends(current_profile)):
    """Each index's nearest-expiry put-call ratio now: the live chain, else the newest recording."""
    return ok({"pcr": positioning.pcr_table(options_data)})


@app.get("/trade/positioning/chain")
def trade_positioning_chain(name: str = "NIFTY", expiry: str = "current", profile=Depends(current_profile)):
    """One index's option chain as facts: open interest and its change by strike, PCR, max pain, ATM IV."""
    _pos_name(name)
    if not re.fullmatch(r"current|next|\d{4}-\d{2}-\d{2}", expiry):
        err(400, "bad_request", "Pick an expiry.")
    out = positioning.chain_view(options_data, name, expiry, full=allows(profile["_plan"], "positioning"))
    out["plan_needed"] = PLANS[FEATURE_PLAN["positioning"]]["name"]
    return ok(out)


@app.get("/trade/positioning/history")
def trade_positioning_history(kind: str = "participants", name: str = "NIFTY", range: str = "6m", profile=Depends(current_profile)):
    """The stored history behind the charts: participants' positions, cash flows, or an index's PCR, max pain and IV."""
    need(profile, "positioning", "Positioning history")
    if kind not in ("participants", "cash", "chain") or range not in positioning.RANGES:
        err(400, "bad_request", "Pick what to chart and a time range.")
    return ok(positioning.history_view(kind, _pos_name(name), range))


@app.post("/admin/positioning/run")
def admin_positioning_run(backfill: bool = False, _=Depends(admin.leader_admin)):
    """Read the newest trading day's files now (or walk the archives back a step), in the background."""
    if positioning_runner.running:
        err(409, "busy", "A positioning run is already going.")
    day = positioning.expected_day(positioning.ist_now())

    def work():
        try:
            if backfill:
                positioning_runner.backfill(positioning.ist_now().date())
            elif day:
                positioning_job.status["last_result"] = positioning_runner.run_day(day)
        except Exception as e:
            print("positioning run failed:", str(e)[:160])
    threading.Thread(target=work, daemon=True, name="positioning-now").start()
    return {"started": True, "day": day.isoformat() if day else None, "state": positioning.state()}


@app.get("/admin/positioning")
def admin_positioning(_=Depends(admin.admin_profile)):
    """The positioning job's last run, the archive walk and each part's state."""
    return {"state": positioning.state(), "job": positioning_job.status, "running": positioning_runner.running}


@app.post("/options/preview")
def options_preview(req: OptionStartReq, profile=Depends(current_profile)):
    """The structure at today's at-the-money strike, priced on live bid and ask, with margin and costs. With the live feed
    offline, an index is priced on its last recorded chain instead, marked as recorded (DB-001); no margin then."""
    s = req.strategy
    data = options_data if options_data.ready() else recorded_options(s.exchange, s.underlying, s.expiry)
    c = data.contracts(s.exchange, s.underlying, s.expiry)
    if not c:
        err(404, "no_contracts", f"No {s.underlying} options are listed on {s.exchange} for that expiry.")
    spot, spot_q, spot_from = data.spot(s.exchange, s.underlying, c.expiry)
    if not spot:
        err(503, "no_spot", f"Couldn't get the {s.underlying} price just now.")
    atm = c.atm(spot)
    legs = []
    # a strike rule (delta, premium, a share of the straddle) picks on the quotes of the strikes near the money now
    rq = data.quotes(opt_strikes.keys_for(c, atm, s.legs)) if opt_strikes.uses_rules(s.legs) else {}
    rm = opt_strikes.model_for(c, atm, spot, rq, positioning.ist_now()) if opt_strikes.needs_model(s.legs) else None
    for lg in s.legs:
        why = None
        if lg.pick == "offset":
            k = c.strike_for(atm, lg.opt, lg.offset, s.offsetUnit)
        else:
            k, why = opt_strikes.pick(c, atm, lg, rq, rm)
        legs.append({"side": lg.side, "opt": lg.opt, "lots": lg.lots, "strike": k, "key": c.key(lg.opt, k) if k is not None else None,
                     "rule": opt_strikes.describe(lg, s.offsetUnit), "pick": why})
    q = data.quotes([l["key"] for l in legs if l["key"]])
    for l in legs:
        l["quote"] = q.get(l["key"]) if l["key"] else None
        # a currency option with no bid, no ask and nothing traded has no live quote: it isn't priced from a last trade
        # that can be weeks old (R13-002: USDINR's ATM straddle "priced" at ₹1.10 and ₹1.09, OI 0, volume 0)
        l["no_live"] = bool(l["key"]) and s.exchange == "CDS" and no_live_quote(l["quote"])
        l["fill"] = None if l["no_live"] else fill_price(l["quote"], l["side"], s.costs.slippageTicks, c.tick(l["key"]))
        # no bid or ask on the side it fills on: priced from the last trade, which may be hours old (R11C-007)
        l["from_last"] = l["fill"] is not None and from_last(l["quote"], l["side"])
        l["sym"] = l["key"].split(":", 1)[1] if l["key"] else None
    freeze = s.costs.freeze or freeze_limit(s.underlying)
    units = s.sizing.lots
    margin_one = margin_all = None
    sizing_note = ""
    if all(l["key"] for l in legs):
        basket = [{"key": l["key"], "side": l["side"], "qty": l["lots"] * c.lot} for l in legs]
        if s.sizing.mode == "margin":    # sized as the session sizes it (options/engine.py margin_units)
            units, margin_one, margin_all, sizing_note = opt_margin_units(data.margin, basket,
                                                                          s.sizing.capital * s.sizing.safety)
        else:
            margin_one = data.margin(basket)
            if margin_one and units:
                margin_all = data.margin([{**b, "qty": b["qty"] * units} for b in basket])
    priced = [{"side": l["side"], "opt": l["opt"], "strike": l["strike"], "fill": l["fill"], "qty": l["lots"] * units * c.lot}
              for l in legs if l["strike"] is not None and l["fill"] is not None]
    charges = (opt_charges.summary(priced, opt_charges.kind_for(s.exchange), s.costs.brokerage, freeze)
               if units and priced and len(priced) == len(legs) else None)
    no_live = sum(1 for l in legs if l.get("no_live"))
    return {"spot": spot, "atm": atm, "step": c.step(spot), "expiry": c.expiry, "lot": c.lot, "freeze": freeze,
            "tick": c.tick(next((l["key"] for l in legs if l["key"]), None)), "from_last": sum(1 for l in legs if l.get("from_last")),
            # the underlying's source: its own quote, or for a currency option with no live future the spot rate it settles at
            "spot_from": spot_from, "no_live": no_live,
            "no_live_text": NO_LIVE.format(name=s.underlying) if no_live else None,
            "impossible": impossible(priced) if priced and len(priced) == len(legs) else None,
            "units": units, "margin_one": margin_one, "margin": margin_all, "sizing_note": sizing_note or None,
            "legs": legs, "charges": charges,
            "strikes": c.strikes, "expiries": data.expiries(s.exchange, s.underlying)[:6],
            "spot_ts": (spot_q or {}).get("ts"),
            **_preview_greeks(c, spot, legs, units, (spot_q or {}).get("ts"), data),
            **_recorded_marks(data, legs)}


def _recorded_marks(data, legs: list[dict]) -> dict:
    """A preview priced on a recording says so and when; its legs' contract names are the recording's own keys, not the
    exchange's symbols, so none is sent."""
    if data is options_data:
        return {"recorded": False}
    for l in legs:
        l["sym"] = None
    return {"recorded": True, "as_of": data.as_of, "lot_known": data.lot_known}


def impossible(priced: list[dict]) -> str | None:
    """Why fills like these can't be real: a structure that makes money at every price at expiry, as quotes can't allow
    (R11C-007: an iron fly's ₹1,400 credit over a 1.0 wing, "Most it can lose ₹400"). None when the fills could be real."""
    worst = opt_charges.max_loss(priced)
    if worst is None or worst <= 0:
        return None
    return ("These prices make money at every price at expiry: the premium taken in is more than the most the legs can "
            "pay out. Real bids and asks don't allow that, so at least one price here is out of date.")


def _preview_greeks(c, spot: float, legs: list[dict], units: int, spot_ts=None, data=None) -> dict:
    """The model's view of a priced structure, for every plan: the shared inputs, each leg's IV and Greeks, and the
    net Greeks of the whole position (empty when the expiry has passed)."""
    m = opt_greeks.live_model(data or options_data, c, spot, positioning.ist_now(), spot_ts)
    if not m:
        return {"model": None, "greeks": None}
    have = [l for l in legs if l["strike"] is not None]
    pos = opt_greeks.position([{**l, "qty": l["lots"] * max(units, 1) * c.lot} for l in have], m)
    per = iter(pos["legs"])
    pos["legs"] = [next(per) if l["strike"] is not None else None for l in legs]
    return {"model": opt_greeks.public_model(m), "greeks": pos}


def _held(req: OptGreeksReq, expiry: str | None = None):
    """The contracts, spot and model for a request's underlying and expiry, or a clear error."""
    options_ready()
    c = options_data.contracts(req.exchange, req.underlying, expiry or req.expiry)
    if not c:
        err(404, "no_contracts", f"No {req.underlying} options are listed on {req.exchange} for that expiry.")
    spot, spot_q, _ = options_data.spot(req.exchange, req.underlying, c.expiry)
    if not spot:
        err(503, "no_spot", f"Couldn't get the {req.underlying} price just now.")
    m = opt_greeks.live_model(options_data, c, spot, positioning.ist_now(), (spot_q or {}).get("ts"))
    if not m:
        # on its last day the settlement price is fixed at the close (15:30 IST for NSE and BSE) while contracts still trade
        # to the derivatives close (15:40): "has passed" was wrong at 15:35
        err(409, "expired", "That expiry's settlement price is already fixed, so there's nothing left to model.")
    return c, spot, m


def _other(side: str) -> str:
    return "buy" if side == "sell" else "sell"


@app.post("/options/greeks")
def options_greeks(req: OptGreeksReq, profile=Depends(current_profile)):
    """A position's model IV and Greeks on today's quotes, leg by leg and net, with what closing every leg now would
    cost in charges (the session page). Model estimates, on every plan."""
    c, spot, m = _held(req)
    legs = [l.model_dump() for l in req.legs]
    keys = [c.key(l["opt"], l["strike"]) for l in legs]
    q = options_data.quotes([k for k in keys if k])
    for l, k in zip(legs, keys):
        l["quote"] = q.get(k) if k else None
    pos = opt_greeks.position(legs, m)
    closes = [{"side": _other(l["side"]), "qty": l["qty"], "fill": fill_price(l["quote"], _other(l["side"]), 0, tick_for(req.exchange))} for l in legs]
    kind = opt_charges.kind_for(req.exchange)
    cost = (opt_charges.orders_cost(closes, kind, req.brokerage, req.freeze or freeze_limit(req.underlying))
            if all(x["fill"] is not None for x in closes) else None)
    return {"model": opt_greeks.public_model(m), "spot": spot, **pos,
            "close_charges": {"total": round(cost["total"], 2), "orders": cost["orders"], "items": opt_charges.labelled(cost["items"], kind)} if cost else None}


@app.post("/options/roll")
def options_roll(req: OptRollReq, profile=Depends(current_profile)):
    """Close one leg and open another strike or expiry in its place, priced on today's bid and ask: the premium that
    changes hands, the charges of the two orders, and the position's net Greeks before and after (model estimates).
    Pro."""
    need(profile, "options_whatif", "The roll preview")
    if req.leg >= len(req.legs):
        err(400, "bad_request", "Pick one of the position's legs.")
    c, spot, m = _held(req)
    c2, m2 = c, m
    if req.to_expiry and req.to_expiry != c.expiry:
        c2, _, m2 = _held(req, req.to_expiry)
    if req.strike not in c2.strikes:
        err(400, "bad_strike", "That strike isn't listed for that expiry.")
    legs = [l.model_dump() for l in req.legs]
    old = legs[req.leg]
    keys = [c.key(l["opt"], l["strike"]) for l in legs]
    new_key = c2.key(old["opt"], req.strike)
    q = options_data.quotes([k for k in keys + [new_key] if k])
    for l, k in zip(legs, keys):
        l["quote"] = q.get(k) if k else None
    close_side = _other(old["side"])
    close_px = fill_price(old["quote"], close_side, 0, tick_for(req.exchange))
    open_px = fill_price(q.get(new_key), old["side"], 0, tick_for(req.exchange))
    if close_px is None or open_px is None:
        err(409, "no_quote", "One of the two contracts has no price right now, so the roll can't be priced.")
    new = {**old, "strike": req.strike, "fill": open_px, "quote": q.get(new_key)}
    before = opt_greeks.position(legs, m)
    new_g = opt_greeks.position([new], m2)
    after_legs = [(l, g) for i, (l, g) in enumerate(zip(legs, before["legs"])) if i != req.leg] + [(new, new_g["legs"][0])]
    sign = 1 if old["side"] == "sell" else -1           # a sold leg pays to close and takes in the new premium
    premium = sign * (open_px - close_px) * old["qty"]
    kind = opt_charges.kind_for(req.exchange)
    cost = opt_charges.orders_cost([{"side": close_side, "qty": old["qty"], "fill": close_px},
                                    {"side": old["side"], "qty": old["qty"], "fill": open_px}],
                                   kind, req.brokerage, req.freeze or freeze_limit(req.underlying))
    return {
        "leg": req.leg, "spot": spot,
        "close": {"opt": old["opt"], "strike": old["strike"], "expiry": c.expiry, "side": close_side, "px": close_px,
                  "sym": keys[req.leg].split(":", 1)[1] if keys[req.leg] else None},
        "open": {"opt": old["opt"], "strike": req.strike, "expiry": c2.expiry, "side": old["side"], "px": open_px,
                 "sym": new_key.split(":", 1)[1] if new_key else None, **new_g["legs"][0]},
        "premium": round(premium, 2),
        "charges": {"total": round(cost["total"], 2), "orders": cost["orders"], "items": opt_charges.labelled(cost["items"], kind)},
        "net": round(premium - cost["total"], 2),
        "before": opt_greeks.net(legs, before["legs"]), "after": opt_greeks.net(*map(list, zip(*after_legs))),
        "complete": before["complete"] and new_g["complete"],
        "model": opt_greeks.public_model(m), "model_to": opt_greeks.public_model(m2),
    }


@app.post("/options/sessions")
def start_options(req: OptionStartReq, profile=Depends(current_profile)):
    need(profile, "options", "Options paper trading")
    s = req.strategy
    if s.signal:
        need(profile, "options_signal", "Options entered on a notebook's signal")
    if opt_strikes.uses_rules(s.legs):
        need(profile, "strike_rules", "Picking strikes by delta or premium")
    if s.vix:
        need(profile, "vix_filter", "The India VIX entry filter")
    options_ready()
    if not options_data.contracts(s.exchange, s.underlying, s.expiry):
        err(404, "no_contracts", f"No {s.underlying} options are listed on {s.exchange} for that expiry.")
    inst = {"id": f"OPT:{s.exchange}:{s.underlying}", "type": "OPTIONS", "market": "IN", "currency": "INR",
            "tz": "Asia/Kolkata", "symbol": f"{s.underlying} options", "exchange": s.exchange, "underlying": s.underlying}
    return ok(start_session(profile, s, inst).snapshot())


def import_options(text: str, profile) -> dict:
    # a StratLab export loads here, never through the AI: a value that doesn't fit is clamped and said (DB-002)
    exact = opt_importer.from_export(text)
    if exact:
        return {"kind": "options", "strategy": exact[0].model_dump(), "notes": exact[1], "used_ai": False}
    with ai_slot(profile) as (used, limit):
        try:
            data = ai_writer.ask_json(opt_importer.SYSTEM, text[:30000])
            strategy, notes = opt_importer.parse_ai(data if isinstance(data, dict) else {})
        except AIError as e:
            err(503 if isinstance(e, AIBusy) else 422, "ai_busy" if isinstance(e, AIBusy) else "ai_failed",
                "The AI translator couldn't run just now, so this options strategy couldn't be imported. Try again in a minute.")
        except ValueError as e:
            err(422, "nothing_imported", str(e))
        cached = last_from_cache()              # an answer served from the cache costs nothing
        if not cached:
            db.add_usage(profile["id"], "ai")
    return {"kind": "options", "strategy": strategy.model_dump(), "notes": notes, "used_ai": True,
            "usage": {"ai_used": used + (not cached), "ai_limit": limit}}


# ---------- billing ----------
def not_viewing(profile) -> None:
    """Billing is the real account's. While the owner views the app as a plan, it is closed (the Plans page would be
    showing a plan they don't have), so a click there can never start a subscription."""
    if profile.get("_view_as"):
        err(409, "view_as_on", "You're viewing as another plan. Turn off View as to change your billing.")


def pay_client(profile, phone: str | None):
    """The payment service's client for this payer: Cashfree takes no order without a mobile number, which is passed on and not kept."""
    if not cashfree.on():
        return billing.client()
    if cashfree.mode() == "test" and indexnow.live() and not admin.is_admin(profile):          # a test card pays nothing: on the live site only the owner may try one
        err(503, "payments_off", "Payments aren't switched on yet.")
    return billing.client({"id": profile["id"], "email": profile.get("email"), "phone": cashfree.phone(phone)})


@app.post("/billing/subscribe")
def subscribe(req: SubscribeReq, profile=Depends(current_profile), x_analytics: str | None = Header(None)):
    not_viewing(profile)
    pay_pause.check()           # before the counts of tries and any other answer: it is why nothing starts
    by_order = cashfree.on()
    if profile.get("_paid_plan", profile["_plan"]) == req.plan and not (by_order and plan_pass.can_pay_again(profile)):
        err(400, "already_on_plan", f"You're already on {PLANS[req.plan]['name']}.")
    # a call can create a Razorpay subscription (an unpaid one for the same plan is used again: billing.create_subscription)
    throttle(profile, "subscribe", 5, 60, "That's a lot of checkouts in a minute. Try again in a minute.")
    throttle(profile, "subscribe_day", 20, 86400, "You've started a lot of checkouts today. Try again tomorrow.")
    try:
        # price102: the offer the page showed, when it said one (older pages send none and are charged what checkout charges)
        extra = {"expect_offer": req.offer} if "offer" in req.model_fields_set else {}
        out = (plan_pass.create_order(profile, req.plan, req.period, pay_client(profile, req.phone), **extra) if by_order
               else billing.create_subscription(profile, req.plan, req.period, req.currency, **extra))
    except plan_pass.PlanError as e:
        err(409, "plan_held", str(e))
    except offers.OfferChanged as e:
        now = e.args[0] if e.args else None
        err(409, "price_changed", "The price changed just now: " + ("the founding-member price has ended" if req.offer == "founding" and not now
                                                                    else "this plan has another price for you now")
            + ". Check the amount on the plan again, then subscribe.")
    except ValueError as e:
        err(503, "billing_offline", str(e))
    except rz_errors.BadRequestError as e:
        # wrong keys ("Authentication failed") or a plan ID the account doesn't have. Not the user's sign-in,
        # so never 401 here: that would sign them out of StratLab.
        print("razorpay subscribe refused:", e)
        why = f" Razorpay said: {str(e)[:200]}" if admin.is_admin(profile) else ""   # only the site owner sees the reason
        err(502, "billing_setup", "Payments aren't set up correctly on the server yet. Try again later." + why)
    except (rz_errors.ServerError, rz_errors.GatewayError) as e:
        print("razorpay subscribe failed:", e)
        err(502, "billing_unavailable", "The payment service didn't answer. Try again in a minute.")
    if not product_analytics.off(x_analytics):
        product_analytics.checkout(profile, "started", req.plan, req.period)     # conv101 (T3): the payment window opens next
    return out


class CheckoutEventReq(BaseModel):
    event: str = Field(max_length=20)
    plan: str = Field(max_length=10)
    period: str = Field(max_length=10)


@app.post("/billing/checkout-event")
def checkout_event(req: CheckoutEventReq, profile=Depends(current_profile), x_analytics: str | None = Header(None)):
    """conv101 (T3): the payment window was closed, or a payment in it failed (the page tells the server, which records it for analytics:
    plan and period only). Nothing changes on the account."""
    if req.event not in ("dismissed", "failed"):
        err(400, "bad_event", "Unknown checkout event.")
    throttle(profile, "checkout_event", 20, 3600, "Too many checkout events this hour.")
    sent = not product_analytics.off(x_analytics) and product_analytics.checkout(profile, req.event, req.plan, req.period)
    return {"recorded": bool(sent)}


class SignupReq(BaseModel):
    source: str | None = Field(default=None, max_length=24, alias="from")


@app.post("/analytics/signup")
def analytics_signup(req: SignupReq, profile=Depends(current_profile), x_analytics: str | None = Header(None)):
    """conv101 (T3): a new account's first sign-in in a browser: "signed up" is recorded once per account, from the server, with where the visit
    came from. `first`: this call sent it (the page then tells the Meta Pixel, if the visitor allowed it)."""
    if product_analytics.off(x_analytics):
        return {"first": False}
    return {"first": bool(product_analytics.signed_up(profile, req.source))}


class SettleReq(BaseModel):
    order_id: str = Field(..., max_length=64)


@app.post("/billing/order/settle")
def settle_order(req: SettleReq, profile=Depends(current_profile)):
    """Release 266: back from Cashfree's window, or a page opened with an order still waiting: read from Cashfree and, if paid, turned on now."""
    not_viewing(profile)
    throttle(profile, "settle_order", 30, 600, "That's a lot of checks. Try again in a few minutes.")
    try:
        return billing.settle_order(profile, req.order_id)
    except LookupError:
        err(404, "no_order", "There is no such payment on this account.")
    except (rz_errors.BadRequestError, rz_errors.ServerError, rz_errors.GatewayError) as e:
        print("order settle failed:", e)
        err(502, "payment_pending", "The payment service didn't answer just now. If you paid, it turns on within a few minutes.")


@app.post("/billing/verify")
def verify(req: VerifyReq, profile=Depends(current_profile)):
    not_viewing(profile)
    if cashfree.on():
        err(410, "moved", "Payments have moved. Open Plans again.")
    try:
        billing.verify_checkout(profile, req.razorpay_payment_id, req.razorpay_subscription_id, req.razorpay_signature)
    except SignatureVerificationError:
        err(400, "payment_not_verified", "Payment could not be verified. If money was taken, it will be refunded by Razorpay or activated shortly.")
    except (rz_errors.BadRequestError, rz_errors.ServerError, rz_errors.GatewayError) as e:
        # the signature was fine but the subscription couldn't be read back; the webhook activates it anyway
        print("razorpay verify fetch failed:", e)
        err(502, "payment_pending", "Payment received. Your plan will switch on within a few minutes; refresh this page shortly.")
    return {"activated": True}


# ---------- broker148: "Place on Zerodha", a basket the person places in Kite ----------
@app.get("/broker/zerodha")
def broker_zerodha(profile=Depends(current_profile)):
    """What the page needs to open a Kite basket: the Publisher app's public key (none: the button is hidden). The basket is posted from the
    person's own browser to Zerodha, who shows each order for them to review and place; nothing is sent to a broker from here."""
    key = (settings.KITE_PUBLISHER_KEY or "").strip()
    return {"api_key": key or None, "basket_url": "https://kite.zerodha.com/connect/basket", "max_orders": 10,
            "exchanges": ["NSE", "BSE", "NFO", "BFO"]}


# ---------- pass146: the tax pass, one payment (tax_pass) ----------
class TaxPassVerifyReq(BaseModel):
    razorpay_order_id: str = Field(..., max_length=64)
    razorpay_payment_id: str = Field(..., max_length=64)
    razorpay_signature: str = Field(..., max_length=256)


class PayerReq(BaseModel):
    phone: str | None = Field(None, max_length=24)          # passed to the payment service, never kept


def paid_payment(req: TaxPassVerifyReq) -> str:
    """The payment the page speaks of; Cashfree's window names none, so the order's own paid one is read."""
    return req.razorpay_payment_id or (cashfree.paid_id(req.razorpay_order_id) if cashfree.on() else "")


@app.post("/billing/tax-pass/order")
def tax_pass_order(req: PayerReq | None = None, profile=Depends(current_profile)):
    """A one-time Razorpay order for the tax pass, and what Checkout needs to open it."""
    not_viewing(profile)
    pay_pause.check()
    if not billing.enabled():
        err(503, "payments_off", "Payments aren't switched on yet.")
    try:
        return tax_pass.create_order(profile, pay_client(profile, req.phone if req else None), settings.RAZORPAY_KEY_ID)
    except tax_pass.PassError as e:
        err(409, "tax_pass_held", str(e))
    except (rz_errors.BadRequestError, rz_errors.ServerError, rz_errors.GatewayError) as e:
        print("tax pass order failed:", e)
        err(502, "payment_start_failed", "The payment couldn't be started. Try again in a minute.")


@app.post("/billing/tax-pass/verify")
def tax_pass_verify(req: TaxPassVerifyReq, profile=Depends(current_profile)):
    """Checkout's answer for a tax pass: checked with Razorpay, then the pass (the webhook grants it too, if this never arrives)."""
    not_viewing(profile)
    try:
        return {"tax_pass": tax_pass.verify(profile, req.razorpay_order_id, paid_payment(req), req.razorpay_signature, billing.client())}
    except SignatureVerificationError:
        err(400, "payment_not_verified", "Payment could not be verified. If money was taken, the pass turns on within a few minutes or it is refunded.")
    except tax_pass.PassError as e:
        err(409, "payment_pending", str(e))
    except (rz_errors.BadRequestError, rz_errors.ServerError, rz_errors.GatewayError) as e:
        print("tax pass verify fetch failed:", e)
        err(502, "payment_pending", "Payment received. Your tax pass will switch on within a few minutes; refresh this page shortly.")


# ---------- follow211: one company's deck, one payment (deck_pass) ----------
class DeckPassReq(BaseModel):
    region: str = Field("IN", max_length=2)
    symbol: str = Field(..., max_length=20)
    phone: str | None = Field(None, max_length=24)          # the payer's, on an order only; passed to the payment service, never kept


def deck_covered(profile, region: str, sym: str) -> bool:
    """Whether this person's plan makes this company's deck now (then nothing is sold): the plan makes company decks, and the month's decks
    and deep dives aren't used up, or already count this company."""
    if deck_refusal(profile, "company", "pdf"):
        return False
    try:
        for k in ("deepdive", "deck"):
            check_deep(profile, k, sym, region)
    except HTTPException as e:
        if e.status_code != 402:
            raise
        return False
    return True


@app.get("/billing/deck-pass/{region}/{symbol}")
def deck_pass_state(region: str, symbol: str, profile=Depends(current_profile)):
    """Whether this person holds this company's deck now: what the page asks while it waits after Checkout."""
    region = deep_region(region)
    sym = deep_symbol(symbol, region)
    return ok({"held": deck_pass.holding(profile["id"], region, sym)})


@app.post("/billing/deck-pass/verify")
def deck_pass_verify(req: TaxPassVerifyReq, profile=Depends(current_profile)):
    """Checkout's answer for a company's deck: checked with Razorpay, then granted by the webhook's own path (whichever comes first)."""
    not_viewing(profile)
    try:
        return {"held": deck_pass.verify(profile, req.razorpay_order_id, paid_payment(req), req.razorpay_signature, billing.client())}
    except SignatureVerificationError:
        err(400, "payment_not_verified", "Payment could not be verified. If money was taken, the deck opens within a few minutes or it is refunded.")
    except deck_pass.PassError as e:
        err(409, e.code, str(e))
    except (rz_errors.BadRequestError, rz_errors.ServerError, rz_errors.GatewayError) as e:
        print("deck pass verify fetch failed:", e)
        err(502, "payment_pending", "Payment received. Your deck opens within a few minutes; refresh this page shortly.")


@app.post("/billing/deck-pass/check")
def deck_pass_check(req: DeckPassReq, profile=Depends(current_profile)):
    """Look this person's own recent orders for this company up at Razorpay (the page still waiting, or opened again after a closed tab)."""
    not_viewing(profile)
    region = deep_region(req.region)
    sym = deep_symbol(req.symbol, region)
    if (have := deck_pass.holding(profile["id"], region, sym)) or not deck_pass.open_orders(profile["id"], region, sym):
        return ok({"held": have})
    throttle(profile, "deck_pass_check", 20, 600, "Asked a few times just now. Try again in a few minutes.")
    try:
        return ok({"held": deck_pass.recheck(profile, region, sym, billing.client())})
    except (rz_errors.BadRequestError, rz_errors.ServerError, rz_errors.GatewayError) as e:
        print("deck pass recheck failed:", e)
        err(502, "payment_pending", "The payment service didn't answer just now. Try again in a minute.")


@app.post("/billing/deck-pass/order")
def deck_pass_order(req: DeckPassReq, profile=Depends(current_profile)):
    """A one-time order for one company's deck, and what Checkout needs to open it: refused for a deck the plan already makes, and for one
    that can't be made (deck_pass.check draws its files first); 202 while its first build runs. The price is the server's; the request only
    names the company."""
    not_viewing(profile)
    pay_pause.check()
    if not billing.enabled():
        err(503, "payments_off", "Payments aren't switched on yet.")
    client = pay_client(profile, req.phone)        # first: a missing number is said before the deck is made
    region = deep_region(req.region)
    sym = deep_symbol(req.symbol, region)
    hit = stock_pages.find(region, sym)
    if not hit:
        err(404, "not_found", "There is no company page for that symbol.")
    name = follow_mail.name_of(region, sym, hit[1].get("name"))
    if have := deck_pass.active_until(profile["id"], region, sym):
        err(409, "deck_pass_held", f"You already have {name}'s deck until {have:%-d %b %Y}.")
    if deck_covered(profile, region, sym):
        err(409, "deck_pass_not_needed", f"Your plan already makes {name}'s deck: download it from its page.")
    throttle(profile, "deck_pass_order", 40, 3600, "That's a lot of tries in an hour. Try again later.")
    try:
        if waiting := deck_pass.check(region, sym, name):
            return JSONResponse(status_code=202, content=waiting, headers={"Retry-After": str(waiting.get("retry_after") or 10)})
        return deck_pass.create_order(profile, region, sym, name, client, settings.RAZORPAY_KEY_ID)
    except deck_pass.PassError as e:
        err(409, e.code, str(e))
    except (rz_errors.BadRequestError, rz_errors.ServerError, rz_errors.GatewayError) as e:
        print("deck pass order failed:", e)
        err(502, "payment_start_failed", "The payment couldn't be started. Try again in a minute.")


@app.get("/admin/decks")
def admin_decks(_=Depends(admin.admin_profile)):
    """admin209: Admin -> Decks and library -> Decks this month: how many theme decks, company decks and comparisons people opened or
    downloaded since the month began (India time). A person's deck counts once a month, whatever its format (check_deep's marks), so this is
    decks, not downloads. Counts only: nobody's list."""
    since = month_start_iso()

    def n(prefix: str) -> int:
        r = db.sb().table("usage_events").select("id", count="exact").like("kind", prefix + "%").gte("created_at", since).limit(1).execute()
        return r.count or 0
    return {"since": since, "theme": n("deck:theme:"), "company": n("deck:IN:") + n("deck:US:"), "compare": n("deck:compare:")}


@app.get("/admin/refund-check")
def admin_refund_check(email: str, _=Depends(admin.admin_profile)):
    """One person's payments and whether each is still refunded if they ask today (refunds.py). Read only: a refund is made in Razorpay."""
    if not 3 <= len(email.strip()) <= 200:
        err(400, "bad_email", "Type the person's email address.")
    return ok(refunds.admin_view(email))


@app.get("/admin/deck-passes")
def admin_deck_passes(_=Depends(admin.admin_profile)):
    """The company decks sold, for Admin → Money. A refund is made in Razorpay, as the tax pass's is; its webhook ends the days."""
    return ok(deck_pass.admin_view())


@app.get("/billing/invoices")
def my_invoices(profile=Depends(current_profile)):
    """Your invoices, newest first, and the billing details printed on future ones."""
    return {"invoices": [{k: i[k] for k in ("number", "date", "total", "currency", "supply")} for i in invoices.of_user(profile["id"])],
            "billing": invoices.billing_of(profile["id"]), "states": invoices.STATES}


@app.put("/billing/details")
def my_billing_details(req: BillingDetailsReq, profile=Depends(current_profile)):
    """Name, address, state and (for a business) GSTIN for your future invoices."""
    try:
        return {"billing": invoices.save_billing(profile["id"], req.model_dump())}
    except ValueError as e:
        err(400, "bad_billing", str(e))


@app.get("/billing/invoices/{year}/{n}")
def invoice_page(year: str, n: str, profile=Depends(current_profile)):
    """One invoice as a printable page: its owner or the site owner only."""
    inv = next((i for i in invoices.of_user(profile["id"]) if i["number"].endswith(f"/{year}/{n}")), None)
    if inv is None and admin.is_admin(profile):
        inv = next((i for i in invoices.of_year(year) if i["number"].endswith(f"/{year}/{n}")), None)
    if inv is None:
        err(404, "not_found", "No such invoice.")
    return Response(invoices.html(inv), media_type="text/html; charset=utf-8", headers={"Content-Security-Policy": invoices.CSP})


@app.get("/admin/invoices")
def admin_invoices(year: str = "", _=Depends(admin.admin_profile)):
    """Seller details and every invoice of a financial year (this one by default), for the accounts."""
    fy = year or invoices.fy(datetime.now(timezone.utc))
    rows = invoices.of_year(fy)
    return {"seller": invoices.seller(), "seller_status": invoices.readiness(), "states": invoices.STATES, "year": fy,
            "invoices": [{k: i[k] for k in ("number", "date", "total", "currency", "supply")} | {"email": i["buyer"].get("email"),
                         "tax": round(sum(t["amount"] for t in i["taxes"]), 2)} for i in rows]}


@app.put("/admin/invoices/seller")
def admin_invoice_seller(req: SellerReq, _=Depends(admin.admin_profile)):
    try:
        return {"seller": invoices.save_seller(req.model_dump()), "seller_status": invoices.readiness()}
    except ValueError as e:
        err(400, "bad_seller", str(e))


@app.post("/billing/cancel")
def cancel(profile=Depends(current_profile)):
    not_viewing(profile)
    try:
        billing.cancel(profile)
    except ValueError as e:
        err(400, "no_subscription", str(e))
    return {"cancel_at_period_end": True}


@app.get("/billing/webhook")
def webhook_info():
    """Opening the webhook URL in a browser: say it's up, instead of a bare 405."""
    return {"ok": True, "note": "This is the payment webhook. It only accepts POST requests signed by Razorpay, "
                                "so opening it in a browser does nothing. Use Razorpay's webhook test to check it."}


@app.post("/billing/cashfree")
async def cashfree_webhook(request: Request):
    """Release 266: Cashfree's events. Signed with the account's secret key; what was paid is then read from Cashfree, never from the event."""
    if not cashfree.on():
        err(503, "webhook_not_set", "Cashfree isn't set up on the server.")
    try:
        await run_in_threadpool(cashfree.handle_webhook, await request.body(), request.headers.get("x-webhook-signature", ""), request.headers.get("x-webhook-timestamp", ""))
    except SignatureVerificationError:
        err(400, "bad_signature", "The signature doesn't match.")
    except (rz_errors.BadRequestError, rz_errors.ServerError, rz_errors.GatewayError) as e:
        print("cashfree webhook not handled:", str(e)[:160])
        err(503, "try_again", "Not handled yet; send it again.")          # Cashfree sends it again
    except ValueError:
        err(400, "bad_payload", "The webhook body isn't valid JSON.")
    return {"ok": True}


@app.post("/billing/webhook")
async def webhook(request: Request):
    body = await request.body()
    if cashfree.on():          # payments moved: this address knows only Razorpay's signature, which the new client can't check
        err(410, "moved", "Payments go through Cashfree now.")
    if not settings.RAZORPAY_WEBHOOK_SECRET:
        print("razorpay webhook refused: RAZORPAY_WEBHOOK_SECRET isn't set on the server")
        err(503, "webhook_not_set", "Webhook secret isn't set on the server: add RAZORPAY_WEBHOOK_SECRET and redeploy.")
    try:
        # database reads and writes: off the event loop, so every other request keeps being answered meanwhile (R9R-010)
        await run_in_threadpool(billing.handle_webhook, body, request.headers.get("X-Razorpay-Signature", ""),
                                request.headers.get("X-Razorpay-Event-Id", ""))
    except SignatureVerificationError:
        print("razorpay webhook refused: signature doesn't match RAZORPAY_WEBHOOK_SECRET")
        err(400, "bad_signature", "Signature doesn't match: RAZORPAY_WEBHOOK_SECRET on the server must be exactly the "
                                  "secret typed in Razorpay's webhook settings (same mode: Test or Live).")
    except ValueError:  # malformed JSON
        err(400, "bad_payload", "The webhook body isn't valid JSON.")
    return {"ok": True}


# ---------- admin: daily Kite login ----------
# Kite sends the admin back here after logging in. It's protected by the one-time state from login_url(),
# which only an admin can start (the Admin page's "Log in to Kite" button).
@app.get("/admin/kite/callback", response_class=HTMLResponse)
def kite_callback(request_token: str = "", status: str = "", state: str = ""):
    if state.startswith(connect_kite.STATE_PREFIX):        # a user connecting their own Zerodha (the Kite app has one redirect address)
        return connect_routes._kite_done(request_token, status, state)
    if status != "success" or not request_token:
        return HTMLResponse("<p>Kite login was cancelled or failed.</p>", status_code=400)
    try:
        kite.complete_login(request_token, state)
    except PermissionError as e:
        return HTMLResponse(f"<p>{html_escape(str(e))}</p>", status_code=403)
    return HTMLResponse(f"<p>{html_escape(after_login())}</p><p><a href=\"{html_escape(settings.PUBLIC_SITE_URL)}/admin\">Back to the admin page</a></p>")


def session_counts(sessions: list) -> dict:
    """The running paper sessions Admin's live price feed light counts: the ones that need the broker's streaming feed
    (India's cash and futures; other markets are polled), and India's options sessions, which read the broker's quotes
    every few seconds instead of the feed and are running all the same (R7T-012: "Idle: no India paper sessions running"
    beside a running NIFTY options session)."""
    return {"india_sessions": sum(1 for x in sessions if not getattr(x, "polled", False)),
            "options_sessions": sum(1 for x in sessions if getattr(x, "kind", None) == "options")}


def running_now(sessions: dict, stopped: set | None = None) -> list:
    """The paper sessions running now, each once ({id: session} as the manager keeps them): one whose stored row says it
    stopped (stopped elsewhere, its row changed while it stayed in memory) isn't counted (R8O-011)."""
    by_id = {}
    for key, s in sessions.items():
        sid = getattr(s, "id", None) or key
        if sid not in (stopped or ()):
            by_id[sid] = s
    return list(by_id.values())


def rules_watch_summary() -> dict:
    """The official rate and rule sources Overview should name: each one unread three runs or more in a row, and each
    change waiting for a look (R50-008: three sources unread for 16 days and an NSE circular, none on Overview)."""
    try:
        st = rules_watch.state()
    except Exception:
        return {"failing": [], "pending": [], "noted": []}
    return {"failing": [{"name": x["name"], "fails": x["fails"], "error": x["error"]} for x in st["sources"] if x["fails"] >= 3],
            "pending": [x["name"] for x in st["sources"] if x["pending"] and x["pending"].get("use")],              # a changed rate the owner can take up with a press
            "noted": [x["name"] for x in st["sources"] if x["pending"] and not x["pending"].get("use")]}           # to be read into the code


def audit_summary() -> tuple[dict, dict]:
    """({region: companies with a number that disagrees with its source}, {region: {"oldest", "newest"}}) from the
    whole-market audit, for Overview (R50-008: 48 mismatches, 44 of them prices, shown only on Quality), with when those
    rows were checked (DJ-026: "49 in India disagree" read as today's, from checks made 2.5 weeks before)."""
    counts, checked = {}, {}
    for region in ("IN", "US"):
        try:
            rows = market_for(region).status().get("rows") or []
        except Exception:
            continue
        bad = [r for r in rows if any(i.get("level") == "mismatch" for i in r.get("issues") or [])]
        if bad:
            counts[region] = len(bad)
        at = sorted(str(r["at"]) for r in bad if r.get("at"))
        if at:
            checked[region] = {"oldest": at[0], "newest": at[-1]}
    return counts, checked


def audit_mismatches() -> dict:
    """{region: companies with a number that disagrees with its source} from the whole-market audit."""
    return audit_summary()[0]


def server_status() -> dict:
    current = dict(manager.sessions)
    try:
        stopped = db.stopped_among([getattr(s, "id", None) or k for k, s in current.items()])
    except Exception:
        stopped = None
    live = running_now(current, stopped)
    mismatches, checked = audit_summary()
    return {"kite_ready": kite.ready(), "kite_token_day": kite.token_day, "kite_invalid": kite.invalid_reason, "feed_started": hub.started,
            "feed_connected": hub.connected, "live_sessions": len(live),
            # the sessions that need the broker's live feed (India); other markets are polled and never use it
            **session_counts(live),
            # whose they are: Admin counts every user's sessions, and says so when they are more than one person's (R8O-011)
            "options_users": len({getattr(s, "user_id", None) for s in live if getattr(s, "kind", None) == "options"}),
            "subscribed_tokens": len(hub.listeners), "auto_login": auto_login.last,
            "auto_login_configured": auto_login_configured(),
            # when the next automatic login runs, so a cancelled login says when it comes back (R46-001)
            "auto_login_next": next_auto_login(),
            "billing_enabled": billing.enabled(), "payments_paused": pay_pause.paused(), "billing_hook": billing.hook_status(), "ai": ai_health(),
            "research": {"finnhub": bool(settings.FINNHUB_API_KEY)},
            "promo_until": (promo_until().isoformat() if promo_active() else None), "option_recorder": recorder.status, "recent_errors": [{**e, "error": connect_redact.redact_ids(e.get("error"))} for e in reversed(fresh_errors(list(RECENT_ERRORS))[0])], "recent_errors_aged_out": fresh_errors(list(RECENT_ERRORS))[1], "recent_errors_keep_days": ERRORS_KEEP_DAYS, "server_started_at": SERVER_STARTED_AT,
            "calendar": calendar_status(), "invoice_seller": invoices.readiness(), "build": build_info.info(),
            "rules_watch": rules_watch_summary(), "audit_mismatches": mismatches, "audit_checked": checked,
            # whether India is shut today anyway, so a weekend's logged-out broker is OK, not Check (DJ-003)
            "data_note": data_note(),
            "admin_alerts": {"email_ready": alerts.email_ready(), "via": alerts.email_service(), "to": sorted(admin.admin_emails())},
            # what the self-healing is fixing, what it gave up on (with the owner's action), and its short history (owner, 4 Nov)
            "autofix": autofix.status(),
            # whether server errors reach Sentry (SENTRY_DSN set and the SDK started), for Admin → System's "Error alerts" line
            "sentry": error_alerts.enabled(),
            # new Help & feedback reports, for "Needs your attention"
            "feedback_new": feedback.new_count(),
            # each outside source's last good answer and last failure, with a plain verdict (admin100: the archive's refusals had no row)
            "sources": source_health_rows(),
            # social103: X and LinkedIn's daily post: connected, on, LinkedIn's sign-in end, a post that failed both tries (Needs your attention)
            "social": social_rows()}


def social_rows() -> list:
    try:
        return social.summary()
    except Exception as e:                  # Overview shows the rest without it
        print("social rows:", str(e)[:120])
        return []


def source_health_rows() -> list:
    try:
        return source_health.rows()
    except Exception as e:                  # Overview shows the rest without it
        print("source health rows:", str(e)[:120])
        return []


def calendar_status() -> dict:
    """How far ahead exchange holidays are known. India in detail (the installed calendar, the exchange's own list,
    fetched daily, and anything the admin pasted), and a row for every market."""
    until = trading_calendar.known_until("IN")
    added = sorted(trading_calendar.extra_holidays("IN"))
    auto = trading_calendar.auto_status("IN")
    today = datetime.now(IST).date()
    covered = trading_calendar.covered_until("IN")
    last = covered.isoformat() if covered else None
    days_left = (covered - today).days if covered else None
    markets = trading_calendar.all_coverage(today)
    # one light for the exchange-listed markets, by the same season-aware rule as each row (data.calendar.awaiting_next_year): Admin
    # pages follow it instead of a days-left threshold of their own, which turned amber every November (owner, 4 Nov)
    listed = [r for r in markets if r["market"] in trading_calendar.LISTED]
    # "added": every saved holiday (the exchange's and the owner's); "by_hand": only the dates the owner pasted that the exchange's list lacks
    return {"known_until": until.isoformat() if until else None, "added": added, "by_hand": sorted(trading_calendar.hand_added("IN")),
            "covered_until": last, "days_left": days_left,
            "state": "warn" if any(r["state"] == "warn" for r in listed) else "ok",
            "note": trading_calendar.AWAITED if any(r.get("hint") == trading_calendar.AWAITED for r in listed) else None,
            "auto": {"at": auto.get("at"), "tried_at": auto.get("tried_at"), "error": public_text(auto.get("error")),
                     "count": len(auto.get("days") or [])},
            "markets": markets, "years": trading_calendar.years(today)}


RETRY_AFTER_FAIL = 3600           # a daily job whose read failed asks again in an hour, not tomorrow...
QUICK_RETRIES = 6                # ...up to this many times in a row (a source that stays down is asked daily again)


FOLLOWER_RETRY = 60               # a pass skipped because another container leads is asked again in a minute


def next_pass_in(failed: bool | None, tries: int) -> int:
    """Seconds until a daily job's next pass: about an hour after a failed one, a day after a good one, a minute
    after one that was skipped (None: this container wasn't leading, so nothing was done)."""
    if failed is None:
        return FOLLOWER_RETRY
    return RETRY_AFTER_FAIL if failed and tries <= QUICK_RETRIES else 24 * 3600


def holiday_pass() -> bool | None:
    """One read of the exchange's holiday lists; whether either failed (the last good lists stay either way). None:
    another container leads, nothing was read."""
    failed = False
    try:
        if not leader.leading():      # another container leads: it runs this pass
            return None
        try:                          # fill107: the owner's auto-run of "Fill the site" (off by default), on its day; no loop of its own
            from . import ai_fill
            ai_fill.auto_tick()
        except Exception as e:
            print("fill auto-run check failed:", str(e)[:160])
        for fetch, market in ((lambda: filings_feed.holidays(named=True), "IN"), (lambda: filings_feed.holidays("CD", named=True), "CDS")):
            failed |= bool(trading_calendar.refresh_from_exchange(fetch, market).get("error"))
    except Exception as e:
        print("holiday refresh failed:", e)
        failed = True
    return failed


def holiday_job():
    """Once a day: the exchange's holiday list, so next year's holidays arrive by themselves when it publishes them.
    A failed read is asked again in an hour."""
    time.sleep(90)                          # after startup traffic
    tries = 0
    while True:
        failed = holiday_pass()
        if failed is not None:         # a failed read of the list has a check of its own (calendar_status); this says the loop came round
            job_status.pass_ended("holidays")
        tries = tries + 1 if failed else 0
        time.sleep(next_pass_in(failed, tries))


@app.post("/admin/etf-gaps/refresh")
def admin_etf_gaps_refresh(_=Depends(admin.admin_profile)):
    """Read the exchange's ETF list now (the job reads it every few minutes in market hours) and say how many ETFs it gave."""
    try:
        parsed = etf_nav.refresh(filings_feed)
    except Exception as e:
        etf_job.status["last_error"] = str(e)[:200]
        err(502, "etf_list_unavailable", f"The exchange's ETF list couldn't be read: {public_text(str(e)[:160])}")
    etf_job.status.update(read=datetime.now(timezone.utc).isoformat(timespec="minutes"), last_error=None)
    return {"etfs": len(parsed["rows"]), "as_of": parsed["as_of"], "job": etf_job.status}


@app.post("/admin/dollar-rate/refresh")
def admin_dollar_rate_refresh(_=Depends(admin.admin_profile)):
    """Read the rupee-dollar rates for tax again now."""
    from . import money_fx
    if not money_fx.refresh("USD"):
        err(502, "rates_unavailable", "Neither the State Bank's nor the Reserve Bank's rates could be read just now.")
    return daily_reads.dollar_rate()


@app.post("/admin/holidays/refresh")
def admin_holidays_refresh(_=Depends(admin.admin_profile)):
    """Fetch the exchange's holiday list now instead of waiting for the daily run."""
    trading_calendar.refresh_from_exchange(lambda: filings_feed.holidays(named=True), "IN")
    trading_calendar.refresh_from_exchange(lambda: filings_feed.holidays("CD", named=True), "CDS")
    return calendar_status()


@autofix.source
def holiday_checks() -> list:
    """Self-healing: an exchange-listed market whose holidays run short (past the season-aware rule) has its list read again, twice a
    day at first, then daily; still short after that, the owner is asked to paste it."""
    short = [r for r in trading_calendar.all_coverage(datetime.now(IST).date()) if r["market"] in trading_calendar.LISTED and r["state"] == "warn"]
    problem = ("holidays known only until " + ", ".join(f"{r['known_until'] or 'none'} for {r['name']}" for r in short)) if short else None
    return [autofix.Check(id="holidays", name="Exchange holidays", problem=problem, fix=lambda: admin_holidays_refresh(None),
                          fix_text="read the exchange's holiday list again", to="/admin/data/holidays", backoff=(6 * 3600, 12 * 3600, 24 * 3600),
                          action="If the exchange has published next year's holidays (NSE's circular), paste them in Admin → Data → Jobs → "
                                 "Exchange holidays; if it hasn't yet, nothing to do: the daily read adds them when it does.")]


@app.post("/admin/holidays")
def admin_holidays(req: HolidaysReq, _=Depends(admin.admin_profile)):
    """Save the exchange's official holiday list (pasted from its circular), for days the built-in calendar lacks."""
    found = parse_holidays(req.text)
    if not found:
        err(400, "no_dates", "No dates found. Paste the exchange's list, with dates like 26-Jan-2027 or 2027-01-26.")
    trading_calendar.set_extra_holidays("IN", found)
    return calendar_status()


MONTHS = {m: i for i, m in enumerate(("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"), 1)}


def parse_holidays(text: str) -> list[str]:
    """Dates in a pasted holiday list: 2027-01-26, 26-Jan-2027, 26 January 2027 or 26/01/2027."""
    import re as _re
    out = set()
    for y, m, d in _re.findall(r"\b(20\d\d)-(\d\d)-(\d\d)\b", text):
        out.add((int(y), int(m), int(d)))
    for d, mon, y in _re.findall(r"\b(\d{1,2})[-\s/]([A-Za-z]{3,9})[-\s/,]*(20\d\d)\b", text):
        if mon[:3].lower() in MONTHS:
            out.add((int(y), MONTHS[mon[:3].lower()], int(d)))
    for d, m, y in _re.findall(r"\b(\d{1,2})/(\d{1,2})/(20\d\d)\b", text):
        out.add((int(y), int(m), int(d)))
    valid = []
    for y, m, d in out:
        try:
            valid.append(date(y, m, d).isoformat())
        except ValueError:
            continue
    return sorted(valid)


# ---------- admin page (signed in with an ADMIN_EMAILS account) ----------
OVERVIEW_FOR = 45                     # seconds Overview's counts are kept (the server's status is read each time)
_overview = {"at": None, "client": None, "stats": None, "test": None}
_overview_lock = threading.Lock()
# R75: bumped by forget_overview; a read that began before a forget keeps its counts to itself instead of storing them over the
# forget (a "Tell me when plans open" made while another Admin read was under way showed 0 for 45 seconds)
_overview_gen = 0


def revenue_since(days: int = 30) -> dict:
    """The invoices of the last `days` days (DJ-004), by currency: {"INR": 6990.0, ...}, and how many there were. Read
    from this financial year's invoices and, near its start, last year's. The days are India days, today included: `days` dates in all
    (lane upd1: the window started `days` days before today, so "the last 30 days" summed 31 dates)."""
    now = datetime.now(timezone.utc)
    start = now.astimezone(IST).date() - timedelta(days=days - 1)
    since = start.isoformat()
    years = {invoices.fy(now), invoices.fy(datetime(start.year, start.month, start.day, 12, tzinfo=IST))}
    rows = [i for y in sorted(years) for i in invoices.of_year(y) if str(i.get("date") or "") >= since]
    by: dict[str, float] = {}
    for i in rows:
        by[i.get("currency") or "INR"] = round(by.get(i.get("currency") or "INR", 0) + float(i.get("total") or 0), 2)
    return {"days": days, "count": len(rows), "by_currency": by}


def ai_spend_line() -> dict:
    """admin209: Claude's spend this month (ai_spend.view: both keys' meters together) against the budget they have, for Overview's key
    numbers; `usd` None when a meter can't be read. Never builds or asks anything: the meters are settings rows."""
    from . import ai_spend
    v = ai_spend.view()
    return {"month": v.get("month"), "usd": v.get("budget_spent_usd"), "budget_usd": v.get("budget_usd"), "tier": v.get("tier")}


def overview_stats(fresh: bool = False, include_test: bool = False) -> dict:
    """Overview's counts, kept OVERVIEW_FOR seconds: every Admin section opens with them, and each is a handful of
    database reads. `fresh` (Refresh, or a change made from Admin) reads them again; `include_test` counts the test
    accounts too (DJ-001: Admin's "Show test accounts")."""
    with _overview_lock:
        o = dict(_overview)
        gen = _overview_gen
    if (not fresh and o["stats"] is not None and o["client"] == id(db.sb()) and o["test"] == include_test
            and time.monotonic() - o["at"] < OVERVIEW_FOR):
        return o["stats"]
    def safe(fn):
        def run():
            try:
                return fn()
            except Exception as e:          # an extra figure: Overview shows the rest without it
                print("overview extra failed:", str(e)[:160])
                return None
        return run
    st = admin.stats(month_start_iso(), include_test=include_test,
                     extra={"plan_interest": plan_interest.count, "revenue_30d": safe(revenue_since),
                            "active_7d": safe(lambda: admin.active_users(7, include_test)),
                            "stray_profiles": lambda: len(admin.stray_rows()),
                            # admin209: Overview's key numbers: sign-ups by week, and Claude's spend this month against its budget
                            "signups_weeks": safe(lambda: admin.signups_by_week(8, include_test)), "ai_spend": safe(ai_spend_line)})
    # when these counts were read (admin90: they are kept OVERVIEW_FOR seconds, and Overview showed no time beside them)
    st["counted_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with _overview_lock:
        if gen == _overview_gen:            # nothing was forgotten while these were read: keep them
            _overview.update(at=time.monotonic(), client=id(db.sb()), stats=st, test=include_test)
    return st


def forget_overview() -> None:
    global _overview_gen
    with _overview_lock:
        _overview_gen += 1
        _overview.update(at=None, client=None, stats=None, test=None)


@app.get("/admin/overview")
def admin_overview(fresh: bool = False, test: bool = False, _=Depends(admin.admin_profile)):
    counts = _usage_pool.submit(overview_stats, fresh, test)  # the counts' reads while the server's status is read here
    quota = _usage_pool.submit(alerts.brevo_quota, fresh)       # Brevo's sends today against its daily limit (DJ-034)
    waiting = _usage_pool.submit(admin_waiting.counts)          # invites, students and names that wait, for Home's list
    server = server_status()
    try:
        server["admin_alerts"]["quota"] = quota.result(timeout=6)
    except Exception:                                            # slow or down: the light says only what is known
        server["admin_alerts"]["quota"] = None
    try:
        server["waiting"] = waiting.result(timeout=6)
    except Exception:
        server["waiting"] = {}
    return {"server": server, "stats": counts.result()}


@app.get("/admin/users")
def admin_users(q: str = "", plan: str = "", test: bool = False, _=Depends(admin.admin_profile)):
    """The newest 200 users, or those whose email contains `q`, on `plan` (free, basic or pro) when given; the test
    accounts only with `test` (DJ-001)."""
    if plan and plan not in PLANS:
        err(400, "bad_plan", "Pick Free, Basic or Pro.")
    return admin.users(q, month_start_iso(), plan=plan or None, include_test=test)


@app.get("/admin/accounts")
def admin_accounts(test: bool = False, _=Depends(admin.admin_profile)):
    """Accounts that signed in but have no profile (DJ-010), and plans given by hand that are ending or have just ended
    (DJ-011). Read only."""
    return admin.accounts_view(include_test=test)


@app.get("/admin/invite-rewards")
def admin_invite_rewards(_=Depends(admin.admin_profile)):
    """Invite rewards: those waiting for review (a link with more than 5 sign-ups in a day), and the newest given."""
    return {**invite_rewards.admin_view(), "job": invite_job.status}


@app.post("/admin/invite-rewards/{user_id}/{decision}")
def admin_review_invite_reward(user_id: str, decision: str, who=Depends(admin.admin_profile)):
    """Approve or reject a reward waiting for review. Approved, it's given once the friend is active."""
    if decision not in ("approve", "reject") or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", user_id):
        err(404, "not_found", "That reward isn't waiting for review.")
    status = invite_rewards.review(user_id, decision == "approve")
    if status is None:
        err(404, "not_found", "That reward isn't waiting for review.")
    log.info("admin %s: invite reward for %s, %s -> %s", who.get("email"), user_id, decision, status)
    return {"status": status, **invite_rewards.admin_view()}


@app.post("/admin/stray-profiles/remove")
def admin_remove_stray_profiles(who=Depends(admin.admin_profile)):
    """Delete the stray profile rows (admin.is_stray: a settings key's tail taken for a user id, never a sign-in account), which
    Overview already leaves out of every count. At most 1000 a press; nothing else is touched."""
    not_viewing(who)
    try:
        n = admin.remove_stray_profiles()
    except Exception as e:
        err(502, "remove_failed", f"The stray rows couldn't be removed: {str(e)[:160]}")
    forget_overview()
    log.warning("admin %s removed %d stray profile rows", who.get("email"), n)
    return {"removed": n}


@app.post("/admin/users/{user_id}/plan")
def admin_set_plan(user_id: str, req: AdminPlanReq, who=Depends(admin.admin_profile)):
    row = admin.set_plan(user_id, req.plan, req.days)
    log.info("admin %s set %s to %s (%s days)", who.get("email"), row.get("email"), req.plan, req.days)
    return {"ok": True}


@app.post("/admin/users/{user_id}/delete-data")
def admin_delete_user_data(user_id: str, who=Depends(admin.admin_profile)):
    """Erase one user's app data (drawings, Connect records, holdings, net worth, notebooks, alerts, preferences and the
    like). The sign-in account and the billing record stay."""
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", user_id):
        err(404, "no_user", "No user with that ID.")
    rows = db.sb().table("profiles").select("id,email").eq("id", user_id).execute().data
    if not rows:
        err(404, "no_user", "No user with that ID.")
    out = user_data.erase(user_id)
    log.info("admin %s erased the app data of %s: %d areas done, %d failed", who.get("email"), rows[0].get("email"),
             len(out["done"]), len(out["failed"]))
    return {"ok": not out["failed"], "email": rows[0].get("email"), **out}


ADMIN_DELETES = "admin:deleted_users"      # the audit lines of accounts the owner deleted: [{"at", "by", "uid", "email", "done", "failed"}]


@app.post("/admin/users/{user_id}/delete-account")
def admin_delete_user(user_id: str, req: DeleteMyDataReq, who=Depends(admin.admin_profile)):
    """Delete one user (owner, 7 Nov: "can you give a option to delete user"): every row of theirs in every store, then their sign-in
    account, as their own "Delete my account" does (user_data.close_account), once their email is typed in to confirm. Never the
    owner's own account or an admin's; a plan still billed is refused (cancel it first: nothing paid is cancelled here). Invoices and
    the payment records behind them stay, as tax law asks. One audit line is kept for each deletion."""
    not_viewing(who)
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", user_id):
        err(404, "no_user", "No user with that ID.")
    rows = db.sb().table("profiles").select("*").eq("id", user_id).execute().data
    if not rows:
        err(404, "no_user", "No user with that ID.")
    target = rows[0]
    email = (target.get("email") or "").strip().lower()
    if not email or req.confirm.strip().lower() != email:
        err(400, "confirm_mismatch", "Type the user's email exactly to confirm.")
    if user_id == who.get("id"):
        err(403, "own_account", "This is your own account, so it can't be deleted from here.")
    if email in admin.admin_emails() or user_id in admin._owner_map():
        err(403, "admin_account", "This is an admin's account, so it can't be deleted from here.")
    sub, status = target.get("razorpay_subscription_id"), target.get("plan_status")
    if sub and status not in billing.FINAL and not target.get("cancel_at_period_end"):
        err(409, "cancel_first", "This user's plan is still billed. Cancel the subscription first, then delete the user, so nothing paid "
                                 "is cut off or charged again.")
    throttle(who, "admin-delete-user", 20, 3600, "Too many deletions in an hour. Try again later.")
    out = user_data.close_account(user_id)
    line = {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "by": who.get("email"), "uid": user_id, "email": email,
            "closed": out["closed"], "done": len(out["done"]), "failed": [f["label"] for f in out["failed"]]}
    try:
        log_rows = db.json_value(db.get_setting(ADMIN_DELETES), [])
        db.set_setting(ADMIN_DELETES, json.dumps(([*log_rows] if isinstance(log_rows, list) else [])[-499:] + [line]))
    except Exception as e:                       # the deletion stands; the server log keeps the line
        print("admin delete user: audit line not stored:", str(e)[:120])
    log.warning("admin %s deleted user %s (%s): closed=%s, %d areas done, %d failed", who.get("email"), user_id, email, out["closed"],
                len(out["done"]), len(out["failed"]))
    return {"ok": out["closed"], "email": email, **out}


@app.get("/admin/sessions")
def admin_sessions(test: bool = False, _=Depends(admin.admin_profile)):
    """The paper sessions running now. The test accounts' are left out unless `test`, as every other count in Admin leaves them out
    (LIVE1C-011: the list showed the reviewers' sessions with 'Show test accounts' off)."""
    emails = {}
    out = []
    owners: dict[str, str | None] = {}                        # session id -> its user's id, for the test filter below
    for s in list(manager.sessions.values()):
        owners[s.id] = s.user_id
        try:
            if s.user_id not in emails:
                emails[s.user_id] = (db.find_profile(s.user_id) or {}).get("email")       # read only: never makes a profile (admin90)
        except Exception as e:   # the address is extra: the session's own figures still show (admin90)
            print("admin sessions: email not read:", s.id, e)
            emails[s.user_id] = None
        try:
            account = s.snapshot().get("account") or {}
        except Exception as e:   # one broken session mustn't hide the rest
            print("admin sessions:", s.id, e)
            account = {}
        out.append({"id": s.id, "name": s.name, "email": emails.get(s.user_id), "symbol": s.inst.get("symbol"),
                    "market": getattr(s, "market", s.inst.get("market")), "kind": getattr(s, "kind", "rules"),
                    "started_at": s.started_at, "capital": account.get("capital"),
                    "equity": account.get("equity"), "trades": account.get("trades"),
                    # the account's currency, so its money is grouped as that currency writes it (Rs47,53,636, $10,000)
                    "currency": s.inst.get("currency") or ("INR" if getattr(s, "market", s.inst.get("market")) == "IN" else "USD")})
    if not out:      # live sessions run on the leader only: a follower lists the running rows from the database
        for r in db.running_sessions():
            inst = r.get("instrument") or {}
            try:
                if r.get("user_id") not in emails:
                    emails[r.get("user_id")] = (db.find_profile(r.get("user_id")) or {}).get("email")
            except Exception as e:
                print("admin sessions:", r.get("id"), e)
            market = inst.get("market")
            owners[r["id"]] = r.get("user_id")
            out.append({"id": r["id"], "name": r.get("name"), "email": emails.get(r.get("user_id")), "symbol": inst.get("symbol"),
                        "market": market, "kind": manager.row_kind(r), "started_at": r.get("started_at"),
                        "capital": ((r.get("strategy") or {}).get("risk") or {}).get("capital"), "equity": None, "trades": None,
                        "currency": inst.get("currency") or ("INR" if market == "IN" else "USD")})
    if not test:
        tests = admin.recorded_tests()
        out = [o for o in out if owners.get(o["id"]) not in tests and not admin.is_test_email(o.get("email"))]
    return out


@app.post("/admin/sessions/{sid}/stop")
def admin_stop_session(sid: str, _=Depends(admin.admin_profile)):
    if sid in manager.sessions:
        manager.stop(sid, "Stopped by the site owner.")
    elif not db.stop_running_session(check_id(sid), "Stopped by the site owner."):   # running on the leader: its row says stop
        err(404, "not_found", "That session isn't running.")
    return {"ok": True}


@app.get("/admin/billing/activity")
def admin_billing_activity(_=Depends(admin.admin_profile)):
    """Subscriptions, refunds and failed payments straight from Razorpay, with the mode, the last webhook's time and the
    currencies with plans of their own (DJ-016, DJ-017), and the invoices' revenue by month. Read only."""
    out = billing.activity()
    # who each subscription is for (LIVE1C-007): the address of a real user, "Test account" for one of the owner's test aliases
    ids = sorted({x["user_id"] for x in out.get("subscriptions") or [] if x.get("user_id")})
    who: dict[str, str] = {}
    if ids:
        try:
            tests = admin.recorded_tests()
            for r in db.sb().table("profiles").select("id,email").in_("id", ids).limit(200).execute().data or []:
                who[r["id"]] = "Test account" if r["id"] in tests or admin.is_test_email(r.get("email")) else (r.get("email") or "")
        except Exception as e:
            print("admin subscriptions' users not read:", str(e)[:160])
    for x in out.get("subscriptions") or []:
        x["user"] = who.get(x.get("user_id") or "") or None
        x.pop("user_id", None)
    months: dict[str, dict[str, float]] = {}
    bought: dict[str, dict[str, dict]] = {}            # month -> what was bought -> {"count", "by_currency"} (Release 245: the picture of the money)
    paid: list[dict] = []                               # each invoice of the two years, for the page's own period, plan and search
    now = datetime.now(timezone.utc)
    for y in sorted({invoices.fy(now), invoices.fy(now - timedelta(days=365))}):
        for i in invoices.of_year(y):
            m = str(i.get("date") or "")[:7]
            if m:
                paid.append({"number": i.get("number"), "date": str(i["date"])[:10], "email": (i.get("buyer") or {}).get("email"), "bought": invoices.bought(i),
                             "total": float(i.get("total") or 0), "currency": i.get("currency") or "INR"})
                cur = i.get("currency") or "INR"
                months.setdefault(m, {})[cur] = round(months.get(m, {}).get(cur, 0) + float(i.get("total") or 0), 2)
                w = bought.setdefault(m, {}).setdefault(invoices.bought(i), {"count": 0, "by_currency": {}})
                w["count"] += 1
                w["by_currency"][cur] = round(w["by_currency"].get(cur, 0) + float(i.get("total") or 0), 2)
    out["revenue_by_month"] = [{"month": m, "by_currency": v, "bought": bought.get(m, {})} for m, v in sorted(months.items())][-12:]
    out["payments"] = sorted(paid, key=lambda r: (r["date"], str(r["number"])), reverse=True)[:2000]
    return out


@app.post("/admin/autofix/retry")
def admin_autofix_retry(id: str | None = None, _=Depends(admin.admin_profile)):
    """fix155: the escalated issues (all, or one by its id) tried again now, each through its own fix, in the background."""
    n = autofix.retry([id] if id else None)
    if n:
        threading.Thread(target=autofix.tick, daemon=True).start()
    return {"retried": n}


@app.post("/admin/billing/check")
def admin_billing_check(_=Depends(admin.admin_profile)):
    """Whether Razorpay accepts the keys and knows each plan, straight from Razorpay."""
    return billing.check_setup()


@app.post("/admin/fixture/prices")
def admin_fixture_prices(_=Depends(admin.admin_profile)):
    """About two years of real daily prices (indices, sectors, the ready-made groups) as one gzipped JSON file, for
    the test suite. Prices only: no user data and no credentials. Takes a minute or two (the data sources' rate limits)."""
    snap = fixtures.build(markets)
    count = sum(len(v) for v in snap["markets"].values())
    if not count:
        err(503, "data_offline", "No market data came back: " + "; ".join(snap["problems"][:3]))
    return Response(content=fixtures.pack(snap), media_type="application/gzip",
                    headers={"Content-Disposition": 'attachment; filename="real_prices.json.gz"', "X-Instruments": str(count),
                             "X-Problems": str(len(snap["problems"])), "Access-Control-Expose-Headers": "X-Instruments, X-Problems"})


@app.post("/admin/filings/check")
def admin_filings_check(symbol: str = "RELIANCE", _=Depends(admin.admin_profile)):
    """Whether the exchange's filings feed answers from this server, with the latest few filings for one stock."""
    sym = research_routes.symbol_of(symbol)
    filings_feed.cache.clear()
    try:
        items = filings_feed.announcements(sym)
    except SourceError as e:
        return {"ok": False, "symbol": sym, "error": str(e)}
    doc = None
    found = deepdive.documents(filings_feed.announcements(sym, deepdive.DOC_DAYS))
    if found:
        probs: list[str] = []
        got = deepdive.readable(deep_docs, found, 1, probs)
        if got:
            d, text = got[0]
            doc = {"ok": True, "title": d["title"], "kind": d["kind"], "chars": len(text), "start": text[:160]}
        else:
            doc = {"ok": False, "title": found[0]["title"], "kind": found[0]["kind"], "error": public_text("; ".join(probs) or "nothing readable")}
    return {"ok": True, "symbol": sym, "count": len(items), "latest": [{k: i[k] for k in ("at", "label", "subject")} for i in items[:3]],
            "alerts": filing_alerts_job.status, "document": doc, "documents_found": len(found)}


audit_runner = audit.Runner()


def live_price(sym: str):
    """The live exchange quote from the broker's feed: last price, previous close, the day's range and the time of
    the last trade, for audit.check_prices; the exchange's own last price when the feed is offline (its website turns
    cloud servers away, so that is a last resort). Works for NSE symbols and BSE-only codes alike."""
    if kite.ready():
        q = kite.quote([sym]).get(sym) or {}
        return {k: q.get(k) for k in ("price", "prev_close", "low", "high", "at")}
    return filings_feed.last_price(sym)


def audit_one(sym: str, docs: bool, exchange=None, region: str = "IN", new: bool | str = False) -> dict:
    us = region == "US"
    read = (lambda cands, probs, p: deepdive.readable(deep_docs, cands, 1, probs, company_hosts(p))) if docs and not us else None
    row = audit.audit_company(sym, lambda s: deep_base(s, region, trades=False, **({} if us else {"page_candles": False})), deep_view, None if us else exchange, read,
                              lambda s: research_hub.company(region, s), new)
    for i in row["issues"]:
        i["detail"] = public_text(i["detail"])
    return row


_market_breaker: list = [None, 0.0]


def _nse_check(sym: str) -> dict:
    """One company for the whole-market audit; the exchange-price breaker is renewed every six hours, so a refusal
    in the morning doesn't leave the rest of the day unchecked."""
    if time.time() - _market_breaker[1] > 6 * 3600:
        _market_breaker[:] = [audit.Breaker(live_price), time.time()]
    if kite.ready():
        try:           # the day's full BSE list (read once a day), so a company NSE's feed has nothing for finds its BSE listing's filings
            kite.instruments_of("BSE")
        except Exception:
            pass
    return audit_one(research_routes.symbol_of(sym), False, _market_breaker[0], "IN", market_audit.new_since(sym))


BSE_ONLY = "audit:bse-only"                # the last good list of BSE-only companies: {code: {ts, token, name}}


def bse_only(nse: list[dict]) -> list[dict]:
    """Companies listed on BSE but not on NSE: the broker's BSE equity list less every NSE symbol and company name.
    Kept as the last good list, so a broker outage never looks like thousands of delistings. The first time, none
    of them counts as a new listing."""
    try:
        saved = json.loads(db.get_setting(BSE_ONLY) or "{}")
    except (ValueError, TypeError):
        saved = {}
    if not kite.ready():
        got = saved
    else:
        listed = [{"symbol": r["symbol"], "name": r.get("name") or r["symbol"], "exchange": "NSE", "type": "EQ"} for r in nse]
        got = {str(x["exchange_token"]): {"ts": x["tradingsymbol"], "token": int(x["instrument_token"]), "name": x.get("name") or x["tradingsymbol"]}
               for x in bse_only_rows(kite.instruments_of("BSE"), listed)}   # on NSE too: already in the audit
        if len(got) < 100 and saved:                   # a broken answer: keep the last good list
            got = saved
        elif got:
            db.set_setting(BSE_ONLY, json.dumps(got))
    _bse_map.clear()
    _bse_map.update(got)
    first = not saved                         # the first list: these are the market, not new listings
    return [{"symbol": f"BSE:{c}", "name": v["name"], "listed": None, "old": first} for c, v in got.items()]


_bse_map: dict[str, dict] = {}


def india_listing() -> list[dict]:
    nse = filings_feed.all_equities()
    try:
        return nse + bse_only(nse)
    except Exception as e:                    # the NSE list alone, rather than nothing
        print("BSE-only list unavailable:", e)
        return nse


def _load_bse_map():
    if not _bse_map:
        try:
            _bse_map.update(json.loads(db.get_setting(BSE_ONLY) or "{}"))
        except (ValueError, TypeError):
            pass


def bse_name(code: str) -> str | None:
    """A BSE-only company's trading symbol by its scrip code, from the saved list."""
    _load_bse_map()
    return str((_bse_map.get(code) or {}).get("ts") or "").strip().upper() or None


research_hub.yahoo.bse_name = bse_name


def bse_code(sym: str) -> str | None:
    """The BSE scrip code when `sym` is a company listed only on BSE (its six-digit code, or its BSE symbol);
    None for an NSE company."""
    s = (sym or "").strip().upper()
    if s.isdigit() and len(s) == 6:
        return s
    if kite.ready():
        try:
            hit = kite.equity(s)
        except Exception:
            hit = None
        if hit:
            return hit.get("bse_code") if hit["exchange"] == "BSE" else None
    _load_bse_map()                           # the broker offline: the saved BSE-only list
    return next((c for c, v in _bse_map.items() if str(v.get("ts") or "").upper() == s), None)


def bse_twin(sym: str) -> str | None:
    """The BSE scrip code of an NSE company's other listing (same symbol, else the same company name); None when the
    broker is offline or the company isn't on BSE. The instrument list the pages use holds only the BSE-only companies
    (a company on both is its NSE row), so a dual listing is looked up in the day's full BSE list, when it has been read."""
    if not kite.ready():
        return None
    s = (sym or "").strip().upper()
    try:
        nse = None
        hit = kite.by_symbol(s, "BSE")
        if not hit:
            nse = kite.equity(s)
            hit = nse and kite.equity_by_name(nse.get("name") or "")
        if hit and hit.get("exchange") == "BSE" and hit.get("type") == "EQ" and hit.get("bse_code"):
            return hit["bse_code"]
        raw = kite.instruments_cached("BSE")       # never a broker request from here: the daily BSE list read has it, or nothing
        return bse_code_in(raw, s, (nse or kite.equity(s) or {}).get("name")) if raw else None
    except Exception:
        return None


def bse_symbol(code: str) -> str:
    """A BSE-only company's trading symbol, for its page address; the code itself when unknown."""
    if kite.ready():
        try:
            hit = kite.equity(code)
            if hit and hit["exchange"] == "BSE":
                return hit["symbol"]
        except Exception:
            pass
    _load_bse_map()
    return str((_bse_map.get(code) or {}).get("ts") or code)


def _market_check(sym: str) -> dict:
    if sym.startswith("BSE:"):
        code = sym.split(":", 1)[1]
        _load_bse_map()
        ts = (_bse_map.get(code) or {}).get("ts")
        price = live_price if ts and kite.ready() else None          # BSE's own quote, by the scrip code
        row = audit.audit_company(code, deep_base, deep_view, price, None, lambda s: research_hub.company("IN", s), market_audit.new_since(sym))
        for i in row["issues"]:
            i["detail"] = public_text(i["detail"])
        name = row.get("name") if row.get("name") not in (None, "", code) else None   # the check stopped before the name
        return {**row, "symbol": sym, "name": name or (_bse_map.get(code) or {}).get("name") or sym}
    return _nse_check(sym)


# daily prices and the exchange's quote come from the broker's feed: while it is offline (the day's login not done
# yet) the audit waits rather than marking every company it reaches "not checked yet"
market_audit = audit.MarketAudit(india_listing, _market_check, busy_fn=lambda: bool(audit_runner.state.get("running")),
                                 ready_fn=lambda: kite.ready())


def _sec_companies() -> list[dict]:
    """Every operating company that files with the SEC, once each: its main ticker, not its preferred shares,
    warrants, rights or units (the SEC lists those too, under the same company: ACON's warrant is ACONW, its preferred
    ACON-PA). A company whose only tickers are preferred shares and the like (AHL-PD, once its common stock left the
    exchange) is left out too: there's no common stock to check. Funds, ETFs, commodity trusts and blank-check
    companies (SPACs) are left out, as BSE's debt and ETF codes are in India: they have no business to check."""
    names = sec_feed.tickers()
    by_cik: dict[int, list[str]] = {}
    for t, v in names.items():
        if not sec.non_common(t):
            by_cik.setdefault(v["cik"], []).append(t)
    out = []
    for tickers in by_cik.values():
        if sec.not_operating(names[tickers[0]]["name"]):
            continue
        out.append(min(tickers, key=lambda t: (sec.derived_ticker(t, tickers), tickers.index(t))))
    return [{"symbol": t, "name": names[t]["name"], "listed": None} for t in out]


def first_trade_day(sym: str) -> str | None:
    """A US ticker's first day of trading, for telling a company new to the SEC's list from a new listing: the SEC's list has
    no listing dates, and a company that has traded for years turns up in it for other reasons (MS1-005)."""
    return research_hub.yahoo.meta(sec.price_symbol(sym)).get("first_trade")


market_audit_us = audit.MarketAudit(lambda: _sec_companies(), lambda s: audit_one(s, False, None, "US", market_audit_us.is_new(s)),
                                    busy_fn=lambda: bool(audit_runner.state.get("running")), key="audit:market-us",
                                    date_fn=first_trade_day)


def market_for(region: str):
    return market_audit_us if region == "US" else market_audit


@app.get("/admin/memory")
def admin_memory(detail: bool = False, _=Depends(admin.admin_profile)):
    """The server's memory: what it holds now, which heavy background job has its turn and how many wait, and the caches' size;
    with `detail`, what the heap holds by type and the largest module-level collections (MEM-002)."""
    return {**memguard.status(), **({"census": memguard.census()} if detail else {})}


@app.get("/admin/audit/market")
def admin_market_audit(region: str = "IN", _=Depends(admin.admin_profile)):
    """The whole-market audit: new listings in India, NSE and BSE-only (or new SEC filers), checked in the background
    while switched on."""
    return market_status(deep_region(region))


def bse_waiting(rows: list[dict]) -> int:
    """Companies listed only on BSE whose documents are waiting because BSE turned the request away."""
    return sum(1 for r in rows if str(r.get("symbol") or "").startswith("BSE:")
               and any(i.get("level") == "pending" and i.get("area") == "Documents" for i in r.get("issues") or []))


def market_status(region: str) -> dict:
    """The whole-market audit's state, and for India whether BSE is turning this server away and how many companies
    listed only there are waiting for their documents."""
    out = market_for(region).status()
    if region == "IN":
        bse = getattr(filings_feed, "bse", None)
        live = bse.state() if hasattr(bse, "state") else {}
        out["bse"] = {**live, "waiting": bse_waiting(out.get("rows") or [])}
    return out


@app.post("/admin/audit/market")
def admin_market_audit_set(req: MarketAuditReq, _=Depends(admin.admin_profile)):
    """Start or pause the whole-market audit, reset it and check every company again from nothing, re-read the
    exchange's list now, re-check the companies not checked yet or one company, or switch the monthly check."""
    m = market_for(req.region)
    if req.on is not None:
        m.set_enabled(req.on)
    if req.monthly is not None:
        m.set_monthly(req.monthly)
    if req.reset:                     # every result cleared; the list read again so it starts from today's market
        m.reset()
        threading.Thread(target=m.refresh_list, kwargs={"force": True}, daemon=True).start()
    elif req.full:
        m.start_full()
    if req.retry:                     # only the companies a source turned away last time (the exchange refusing filings)
        m.start_full(pending=True)
    if req.read_list and not req.reset:
        threading.Thread(target=m.refresh_list, kwargs={"force": True}, daemon=True).start()
    if req.recheck:
        try:
            m.recheck(req.recheck.strip())
        except KeyError:
            err(404, "not_listed", "That company isn't on the market's list.")
    return market_status(req.region)


@app.get("/admin/audit")
def admin_audit_status(region: str = "IN", _=Depends(admin.admin_profile)):
    """The running or last data audit, and the sets it can run on."""
    return {**audit_runner.status(), "sets": audit.sets(deep_region(region))}


@app.post("/admin/audit")
def admin_audit_start(req: AuditReq, _=Depends(admin.admin_profile)):
    """Run every company in a set through the deep dive's numbers, prices, checks and documents, comparing each
    against its source. Runs in the background (about 3 to 10 seconds a company, so a NIFTY 500 run takes about an
    hour); no AI is used."""
    try:
        syms = audit.symbols_for(req.set, req.symbols, getattr(filings_feed, "index_members", None), req.region)
    except ValueError:
        err(400, "bad_set", "Pick one of the listed sets.")
    except SourceError as e:
        err(503, "index_unavailable", f"The exchange's index list couldn't be read ({e}). Try again in a minute, "
                                      "or paste the symbols instead.")
    syms = [deep_symbol(s, req.region) for s in syms]
    label = (f"{len(syms)} chosen {'US ' if req.region == 'US' else ''}companies" if req.symbols
             else next((s["name"] for s in audit.sets(req.region) if s["id"] == req.set), req.set))
    try:
        exchange = audit.Breaker(live_price)
        return {**audit_runner.start(syms, label, lambda s: audit_one(s, req.docs, exchange, req.region), req.docs, req.region),
                "sets": audit.sets(req.region)}
    except RuntimeError as e:
        err(409, "audit_running", str(e))


@app.post("/admin/platform/check")
def admin_platform_check(_=Depends(admin.admin_profile)):
    """Every feature once on live data: prices and their freshness per market, a backtest per market, the scans,
    sector rotation, the option chain, filings, company pages, news, the database and the holiday calendar."""
    return run_platform_check(retry_after=0)


@app.get("/admin/rules")
def admin_rules(_=Depends(admin.admin_profile)):
    """Every hard-coded rate and rule with its source, when each area was last reviewed, and what the daily watch of
    the official sources last read (with any change waiting to be looked at)."""
    today = datetime.now(IST).date()
    watch = rules_watch.state()
    return {"rules": rules.registry(), "areas": rules.review_status(today), "stale_days": rules.STALE_DAYS,
            "watch": watch, "check": rules.check(today, watch=watch), "job": rules_watch_job.status}


@app.post("/admin/rules/watch/run")
def admin_rules_watch_run(_=Depends(admin.leader_admin)):
    """Read the official sources now (changes are emailed as on the daily run)."""
    rules_watch_job.run_now()
    return admin_rules()


@app.post("/admin/rules/watch/{source_id}/use")
def admin_rules_watch_use(source_id: str, p=Depends(admin.admin_profile)):
    """Take up the value waiting at an official source: the small savings rates, the EPF rate or the SEC's fee."""
    try:
        rules_watch.use(source_id[:40], by=str(p.get("id") or ""))
    except LookupError:
        err(404, "not_found", "Nothing waiting for that source that can be used from here.")
    except ValueError as e:
        err(400, "not_usable", str(e))
    return admin_rules()


@app.post("/admin/rules/watch/{source_id}/back")
def admin_rules_watch_back(source_id: str, _=Depends(admin.admin_profile)):
    """Go back to the value typed in the code."""
    from . import owner_rates
    if not owner_rates.go_back(source_id[:40]):
        err(404, "not_found", "That rate is already the one in the code.")
    return admin_rules()


@app.post("/admin/rules/watch/{source_id}/seen")
def admin_rules_watch_seen(source_id: str, _=Depends(admin.admin_profile)):
    """Mark a source's change as looked at; the same value won't alert again."""
    if not rules_watch.mark_seen(source_id[:40]):
        err(404, "not_found", "Nothing waiting for that source.")
    return admin_rules()


@app.get("/admin/platform/last")
def admin_platform_last(_=Depends(admin.admin_profile)):
    """The latest check, automatic or by hand, and the last two weeks' tallies."""
    try:
        last = json.loads(db.get_setting(PLATFORM_LAST) or "null")
        hist = json.loads(db.get_setting(PLATFORM_HISTORY) or "[]")
    except (ValueError, TypeError):
        last, hist = None, []
    return {"last": with_live_fund_costs(last), "history": hist}


def with_live_fund_costs(last: dict | None) -> dict | None:
    """The kept check with its "Fund costs (TER)" line read again from the job's last result, so the Admin System page
    and Data and jobs quote the same read (R9R-004: 2,178 schemes against 2,182, an hour apart). Nothing is started."""
    if not isinstance(last, dict) or not isinstance(last.get("checks"), list):
        return last
    try:
        fresh = money_mf_ter.check(start_read=False)
    except Exception as e:
        print("fund costs line not refreshed:", type(e).__name__)
        return last
    fresh["detail"] = public_text(fresh["detail"])
    checks = [{**fresh, "seconds": c.get("seconds")} if c.get("name") == fresh["name"] else c for c in last["checks"]]
    counts = {k: sum(1 for r in checks if r.get("state") == k) for k in ("pass", "warn", "fail")}
    return {**last, "checks": checks, "counts": counts}


PLATFORM_LAST, PLATFORM_HISTORY = "platform:last", "platform:history"
PLATFORM_AT = (16, 50)                   # IST, every day: after India's close, before the evening reports


def platform_checks() -> list:
    pc, today = platform_check, datetime.now(IST).date()
    checks = [(f"Prices: {m}", "Prices", (lambda m=m: pc.check_market(markets, m))) for m in markets.providers]
    checks += [(f"Backtest: {m}", "Backtests", (lambda m=m: pc.check_backtest(markets, m))) for m in markets.providers]
    # named as the check names its result, so a failed scan is found again for the retry
    scan_name = lambda m, sid: "Scan: " + next(p["name"] for p in universes.PRESETS[m] if p["id"] == sid)  # noqa: E731
    checks += [(scan_name("IN", "nifty50"), "Scans", lambda: pc.check_scan(markets, "IN", "nifty50")),
               (scan_name("US", "us_mega"), "Scans", lambda: pc.check_scan(markets, "US", "us_mega"))]
    checks += [("Sector rotation: IN", "Rotation", lambda: pc.check_rotation(markets, "IN")),
               ("Sector rotation: US", "Rotation", lambda: pc.check_rotation(markets, "US")),
               ("Option chain: NIFTY", "Options", lambda: pc.check_options(options_data, today)),
               ("Exchange filings", "Filings", lambda: pc.check_filings(filings_feed)),
               ("BSE filings", "Filings", lambda: pc.check_bse_filings(filings_feed.bse)),
               ("Insider trades", "Filings", lambda: pc.check_insider_trades(filings_feed)),
               ("Surveillance lists", "Filings", lambda: pc.check_surveillance(filings_feed)),
               ("Company page: RELIANCE", "Research", lambda: pc.check_company(research_hub, "IN", "RELIANCE")),
               ("Company page: AAPL", "Research", lambda: pc.check_company(research_hub, "US", "AAPL")),
               ("Company figures, India", "Research", lambda: pc.check_key_figures(research_hub.screener)),
               ("News", "Research", lambda: pc.check_news(research_hub)),
               ("Database", "Server", lambda: pc.check_database(db)),
               ("Database space", "Server", storage.check),
               ("Self-fixer", "Server", lambda: pc.check_self_fixer(autofix.ON, job_watch.loop_problem(job_watch.entry("autofix")), job_status.passes("autofix")["ok_at"])),
               ("Holiday calendar", "Server", lambda: pc.check_calendar(today)),
               ("Rates and rules last reviewed", "Rules", lambda: pc.check_rules(today, rules_watch.state())),
               ("Fund costs (TER)", "Money", lambda: pc.check_fund_costs(money_mf_ter))]
    return checks


def run_platform_check(retry_after: float = 120, auto: bool = False) -> dict:
    """Run every check; anything that failed is tried once more after `retry_after` seconds (a source that was
    briefly busy shouldn't page anyone), and only what still fails counts. The result is kept for the Admin page."""
    checks = platform_checks()
    out = platform_check.run_all(checks)
    failed = {r["name"] for r in out["checks"] if r["state"] == "fail"}
    if failed and retry_after:
        time.sleep(retry_after)
        again = {r["name"]: r for r in platform_check.run_all([c for c in checks if c[0] in failed])["checks"]}
        out["checks"] = [{**again[r["name"]], "retried": True} if r["name"] in again else r for r in out["checks"]]
        out["counts"] = {k: sum(1 for r in out["checks"] if r["state"] == k) for k in ("pass", "warn", "fail")}
    for r in out["checks"]:
        r["detail"] = connect_redact.redact_ids(public_text(r["detail"]))
    out["auto"] = auto
    out["build"] = build_info.info()["short"]           # which build ran it, so an old result isn't read as today's code's (R24-010)
    try:
        db.set_setting(PLATFORM_LAST, json.dumps(out))
        hist = json.loads(db.get_setting(PLATFORM_HISTORY) or "[]")[-13:]
        hist.append({"at": out["at"], "auto": auto, **out["counts"],
                     "failed": [r["name"] for r in out["checks"] if r["state"] == "fail"],
                     # what each failed check said, so a failure can be diagnosed days later (R29C-004)
                     "failed_detail": [{"name": r["name"], "detail": str(r.get("detail") or "")[:300]} for r in out["checks"] if r["state"] == "fail"]})
        db.set_setting(PLATFORM_HISTORY, json.dumps(hist))
    except Exception as e:
        print("couldn't keep the platform check:", e)
    return out


def tell_admins(subject: str, text: str, label: str = "Admin alert") -> int:
    return alerts.tell_admins(subject, text, label=label)


PLATFORM_RUN = "platform-check-run"
PLATFORM_BUILD_RUN = "platform-check-build"
PLATFORM_RECHECK_RUN = "platform-check-again"
PLATFORM_RECHECK = timedelta(hours=1)             # a check that failed in an automatic run alone is run again this long after it
# a new build is checked once it has been up this long (its caches warm, its jobs run once): the first hour after a restart, as every Admin
# check waits it out (ops104; it was 20 minutes, before some jobs' first runs)
PLATFORM_BUILD_AFTER = timedelta(hours=1)


def platform_build_due(now: datetime) -> str | None:
    """The running build when the kept check result is another build's and this server has been up PLATFORM_BUILD_AFTER: a deploy
    after the day's check time is checked the same day, not the next afternoon (LIVE4-023: the live build had no check of its own
    from its deploy at 03:27 IST, Admin showing the old build's). None otherwise, and when the build isn't known (a local run)."""
    build = build_info.info()["short"]
    if not build:
        return None
    try:
        started = datetime.fromisoformat(build_info.STARTED_AT)
        last = json.loads(db.get_setting(PLATFORM_LAST) or "null") or {}
    except (ValueError, TypeError):
        return None
    if now < started + PLATFORM_BUILD_AFTER or last.get("build") == build:
        return None
    return build


def platform_recheck_due(now: datetime) -> str | None:
    """The kept automatic run's time when it has failing checks the run before didn't have and PLATFORM_RECHECK has passed since: the
    check runs again once, so a failure that lasts is an issue within the hour and one that was a source's moment is not."""
    try:
        last = json.loads(db.get_setting(PLATFORM_LAST) or "null")
    except (ValueError, TypeError):
        return None
    if not platform_unconfirmed(last):
        return None
    try:
        at = datetime.fromisoformat(str(last.get("at")))
    except ValueError:
        return None
    return str(last["at"]) if now >= at + PLATFORM_RECHECK else None


def platform_pass(now: datetime) -> bool | None:
    """The day's check if it is due (PLATFORM_AT has passed) and hasn't run: a restart after that time still runs it. A new build
    is checked once too, whatever the time (platform_build_due).
    None: another container leads (asked again soon); True: it failed (asked again in an hour); False: done or not due."""
    build = platform_build_due(now)
    if build:
        if not leader.leading():
            return None
        run = run_marks.claim(PLATFORM_BUILD_RUN, build)
        if run is not None:
            try:
                daily_platform_check()
            except Exception as e:
                print("platform check of the new build failed:", e)
                db.delete_setting(PLATFORM_BUILD_RUN)
                return True
            run.done()
    again = platform_recheck_due(now)
    if again:
        if not leader.leading():
            return None
        run = run_marks.claim(PLATFORM_RECHECK_RUN, again)
        if run is not None:
            try:
                daily_platform_check()
            except Exception as e:
                print("platform check run again failed:", e)
                db.delete_setting(PLATFORM_RECHECK_RUN)
                return True
            run.done()
    at = now.replace(hour=PLATFORM_AT[0], minute=PLATFORM_AT[1], second=0, microsecond=0)
    if now < at:
        return False
    if not leader.leading():
        return None
    day = now.date().isoformat()
    run = run_marks.claim(PLATFORM_RUN, day)
    if run is None:
        return False
    try:
        daily_platform_check()
    except Exception as e:
        print("platform check job failed:", e)
        db.delete_setting(PLATFORM_RUN)
        return True
    run.done()
    return False


def platform_job():
    """Every day at PLATFORM_AT (IST): check every feature, retry failures, and tell the admins only if something
    is still broken. Nothing to do when all is well."""
    while True:
        now = datetime.now(IST)
        leader.beat()                  # it asks leading() only when the day's check is due
        failed = platform_pass(now)
        if failed is not None:
            job_status.pass_ended("platform-check", "The feature check itself couldn't run." if failed else None)
        if failed is None:
            time.sleep(FOLLOWER_RETRY)
            continue
        if failed:
            time.sleep(RETRY_AFTER_FAIL)
            continue
        at = now.replace(hour=PLATFORM_AT[0], minute=PLATFORM_AT[1], second=0, microsecond=0)
        if at <= now:
            at += timedelta(days=1)
        time.sleep(max(1, min(600, (at - now).total_seconds())))       # ten minutes at most: a new build is checked soon after its wait


def platform_before(out: dict | None) -> list[str] | None:
    """The checks that failed in the run before `out` (from the kept history), or None when there was none to compare with."""
    try:
        hist = json.loads(db.get_setting(PLATFORM_HISTORY) or "[]")
    except (ValueError, TypeError):
        return None
    at = (out or {}).get("at")
    earlier = [h for h in hist if isinstance(h, dict) and h.get("at") != at and str(h.get("at") or "") < str(at or "~")]
    return list(earlier[-1].get("failed") or []) if earlier else None


SOURCE_FAULT = re.compile(r"refused|\b(?:401|403|429|50\d)\b|timed out|time ?out|couldn't (?:be )?reach|isn't answering|not answering|blocking us|"
                          r"page instead of data|is busy|having trouble|rate limit|ConnectError|ConnectTimeout|ReadTimeout|RemoteProtocolError", re.I)


def source_fault(detail) -> bool:
    """Whether a feature check's failure is its outside source's own (a refusal, a timeout, a busy or broken reply), not StratLab's."""
    return bool(SOURCE_FAULT.search(str(detail or "")))


BROKER_DAY_ENDS = 5                        # IST: the broker's login of the day before runs out in the early morning


def before_login(out: dict | None, detail) -> bool:
    """Whether a check failed only because India's market data waits for the morning's own login (rel220: a new build checked at 7:01 IST on
    24 Dec mailed "Market data is offline"; the login came at 8:00 as every day). A login that fails has its own alert, and the day's check
    runs in the afternoon."""
    if "Market data is offline" not in str(detail or ""):
        return False
    try:
        at = datetime.fromisoformat(str((out or {}).get("at") or "")).astimezone(IST)
    except ValueError:
        return False
    return BROKER_DAY_ENDS <= at.hour and at < auto_login_time(at) + timedelta(minutes=30)


def platform_issue(out: dict | None, before: list[str] | None = None) -> "autofix.Check":
    """The feature check's failures as one self-healing issue: it has retried each failing check already, so what still fails goes to
    the owner at once, and only once while it stays the same (it mailed the same EUR/USD candle two days running, 3-4 Nov). A check that
    fails in one run only is a source not answering for a moment (owner, 13 Nov: "Feature check" mailed, then cleared by itself): the issue
    names the checks failing in two runs in a row (`before`: the run before's failed checks; the run is repeated PLATFORM_RECHECK later),
    or every failing check when a large share fail at once."""
    rows = (out or {}).get("checks") or []
    failing = [r for r in rows if r.get("state") == "fail"]
    counts = {r["name"]: 2 if r["name"] in set(before or ()) else 1 for r in failing}
    keep = set(autofix.lasting([r["name"] for r in failing], counts, len(rows)))
    # a check failing because its outside source turned the server away or didn't answer is the source's side: System lists it as Fail and
    # Overview's Data sources card says since when, but it is not the owner's to fix, so it is neither mailed nor listed as a Fix (admin100)
    bad = [r for r in failing if r["name"] in keep and not source_fault(r.get("detail")) and not before_login(out, r.get("detail"))]
    problem = (f"{len(bad)} check{'s' if len(bad) > 1 else ''} failing after a retry: "
               + "; ".join(f"{r['name']} ({str(r.get('detail') or '')[:140]})" for r in bad[:6])) if bad else None
    return autofix.Check(id="platform", name="Feature check", problem=problem, owner_only=True, to="/admin/checks/features",
                         action="Open Admin → Checks → Every feature: each failing line says what is wrong. A source's own fault "
                                "clears by itself at the next daily check; anything else needs a developer's look.")


def platform_unconfirmed(out: dict | None) -> bool:
    """Whether an automatic run has failing checks that the run before didn't have (not yet an issue: they are checked again)."""
    if not isinstance(out, dict) or not out.get("auto"):
        return False
    failing = {r.get("name") for r in out.get("checks") or [] if r.get("state") == "fail"}
    return bool(failing - set(platform_before(out) or ()))


@autofix.source
def platform_checks_failing() -> list:
    try:
        out = json.loads(db.get_setting(PLATFORM_LAST) or "null")
    except (ValueError, TypeError):
        return []
    return [platform_issue(out, platform_before(out))]


def daily_platform_check(retry_after: float = 120) -> dict:
    out = run_platform_check(retry_after=retry_after, auto=True)
    autofix.report(platform_issue(out, platform_before(out)), send=lambda subject, text: tell_admins(subject, text) > 0)
    return out


def error_counts() -> dict:
    """The server errors listed, told apart as Admin → System tells them: those since this server started and those kept
    from before it (the list survives a restart), the same split as the page's own (R9P-004)."""
    start = datetime.fromisoformat(SERVER_STARTED_AT)

    def since(at) -> bool:
        try:
            return datetime.fromisoformat(str(at).replace("Z", "+00:00")) >= start
        except ValueError:
            return False
    n = sum(1 for e in RECENT_ERRORS if since(e.get("at")))
    return {"errors_since_restart": n, "errors_before_restart": len(RECENT_ERRORS) - n}


def weekly_facts(now: datetime) -> dict:
    """What the Monday summary reports, gathered from the last seven days."""
    since = now - timedelta(days=7)

    def after(at) -> bool:
        try:
            return datetime.fromisoformat(str(at).replace("Z", "+00:00")) >= since
        except ValueError:
            return False
    try:
        hist = json.loads(db.get_setting(PLATFORM_HISTORY) or "[]")
    except (ValueError, TypeError):
        hist = []
    audits = {}
    for market, m in (("India", market_audit), ("US", market_audit_us)):
        rows = m.checked_since(since.astimezone(timezone.utc).isoformat())
        issues = []
        for r in rows:
            levels = [i.get("level") for i in r.get("issues") or []]
            if "mismatch" in levels or "error" in levels:
                issues.append({"symbol": r.get("symbol"), "mismatches": levels.count("mismatch"), "errors": levels.count("error")})
        audits[market] = {"enabled": bool(m.state.get("enabled")), "checked": len(rows), "issues": issues}
    week = [e for e in RECENT_ERRORS if after(e.get("at"))]
    start = datetime.fromisoformat(SERVER_STARTED_AT)

    def since_start(e) -> bool:
        try:
            return datetime.fromisoformat(str(e.get("at")).replace("Z", "+00:00")) >= start
        except ValueError:
            return False
    fresh = sum(1 for e in week if since_start(e))
    # the week's errors, each once, split by the last restart (R23-003: the kept ones were added on top of the week's)
    return {"stats": admin.week_stats(since), "checks": [h for h in hist if after(h.get("at"))], "audits": audits,
            "errors": len(week), **error_counts(), "errors_week_since_restart": fresh, "errors_week_before_restart": len(week) - fresh,
            "admin_url": email_kit.site("/admin")}


def weekly_summary(now: datetime | None = None) -> tuple[str, str]:
    now = now or datetime.now(IST)
    return weekly.summary(now, weekly_facts(now))


WEEKLY_RUN = "weekly-summary-run"


def send_weekly_summary(now: datetime) -> bool:
    """Send this week's summary if it's due and hasn't gone yet; the week is remembered so a restart never resends."""
    week = weekly.week_of(now)
    if not weekly.due(now) or db.get_setting(weekly.WEEK_KEY) == week:
        return False
    run = run_marks.claim(WEEKLY_RUN, week)     # a second container (or a pass while one is sending) finds it taken
    if run is None:
        return False
    try:
        reached = alerts.tell_admins(*weekly_summary(now), label="Weekly summary")
    except Exception:
        db.delete_setting(WEEKLY_RUN)    # a stale "running" marker would hold the retry for ten minutes
        raise
    if not reached:
        db.delete_setting(WEEKLY_RUN)   # nobody was told: the next pass asks again
        return False
    run.done()
    db.set_setting(weekly.WEEK_KEY, week)
    return True


def weekly_job():
    """Every Monday at 9:00 IST: the owner's summary of the week. Wakes at least hourly, so a restart catches up."""
    while True:
        if leader.leading():          # another container leads: it runs this pass
            job_status.one_pass("weekly-summary", lambda: send_weekly_summary(datetime.now(IST)), None, "weekly summary")
        now = datetime.now(IST)
        time.sleep(min(3600, max(1, (weekly.next_send(now) - now).total_seconds())))


@app.delete("/admin/audit")
def admin_audit_stop(_=Depends(admin.admin_profile)):
    """Stop a running audit after the current company; the rows so far are kept."""
    audit_runner.cancel()
    return audit_runner.status()


@app.put("/admin/view-as")
def admin_view_as(req: ViewAsReq, who=Depends(admin.admin_profile)):
    """Check a "View as" choice before the page keeps it: free, basic, pro, or off (null). Nothing is stored on the
    server: the page sends the choice with each request (the X-View-As header), and auth.current_profile honours it for
    the site owner only. Anyone else gets a 403 here, and the header does nothing for them."""
    return {"view_as": req.plan}


@app.post("/admin/promo")
def admin_start_promo(req: PromoReq, who=Depends(admin.admin_profile)):
    """Everyone gets Pro, starting now, for this many days (the launch offer). Starting again resets the end."""
    until = set_promo(req.days)
    log.info("admin %s started the free offer until %s", who.get("email"), until)
    return {"until": until.isoformat() if until else None}


@app.delete("/admin/promo")
def admin_end_promo(who=Depends(admin.admin_profile)):
    set_promo(None)
    log.info("admin %s ended the free offer", who.get("email"))
    return {"until": None}


@app.post("/admin/connect/run")
def admin_connect_run(part: str = "all", _=Depends(admin.leader_admin)):
    """Run the connect-once work now: the daily IBKR read for users who are due, and/or the quiet-inbox reminders."""
    if part not in ("all", "ibkr", "reminders"):
        err(400, "bad_part", "Pick ibkr, reminders or all.")
    if not connect_job.run_now(part):
        err(409, "busy", "The connect-once job is running already.")
    return {"started": True, "part": part}


_seeding = threading.Lock()


@app.post("/admin/library/seed")
def admin_library_seed(only: str = "", _=Depends(admin.admin_profile)):
    """Run StratLab's own strategies through the backtest and verdict and publish them to the library (again: the same
    entries are updated in place). In the background; GET /admin/library/seed says how it went."""
    if not _seeding.acquire(blocking=False):
        err(409, "busy", "The StratLab strategies are being run already.")
    slugs = [s for s in only.split(",") if s in library_seed.STRATEGIES] or None

    def work():
        try:
            _seed_result.update(started=db.now_iso(), result=None, error=None)
            _seed_result["result"] = library_seed.seed(markets, only=slugs)
        except Exception as e:
            _seed_result["error"] = str(e)[:200]
        finally:
            _seed_result["finished"] = db.now_iso()
            _seeding.release()
    threading.Thread(target=work, daemon=True, name="library-seed").start()
    return {"started": True, "strategies": slugs or list(library_seed.STRATEGIES)}


_seed_result: dict = {}


@app.get("/admin/library/seed")
def admin_library_seed_status(_=Depends(admin.admin_profile)):
    return {"running": _seeding.locked(), **_seed_result, "official": len(library_seed.seeded())}


SEED_FIRST_WAIT, SEED_RECHECK, SEED_TRIES = 1500, 1800, 48     # seconds; and how many times (a day) market data is waited for


def library_seed_once(sleep=time.sleep):
    """A while after starting: StratLab's own strategies are published once, when the library has none yet and market
    data is up. Market data comes up with the day's broker login, which a night-time deploy starts before, so a start
    that finds it down checks again every half hour for a day instead of giving up until the next deploy. A library
    that has fresh ones is not touched (a deploy costs one cheap check); one last tested over a week ago is run again, so
    its dates stay near today's (DA-038). A library that is fresh but lacks some entries (a market added since) gets only
    those, and waits for the broker's login only when one of them needs it (MO-5b). A seed is only ever run once a start;
    the admin button refreshes them any time."""
    sleep(SEED_FIRST_WAIT)
    for _ in range(SEED_TRIES):
        try:
            if not leader.leading():      # another container leads: its own start seeds
                return
            have = library_seed.seeded()
            fresh = bool(have) and not library_seed.stale(have)
            todo = library_seed.lacking(have) if fresh else {}
            if fresh and not todo:
                return
            needs_broker = not fresh or any(m in library_seed.BROKER_MARKETS for m in todo.values())
            if (kite.ready() or not needs_broker) and _seeding.acquire(blocking=False):
                try:
                    _seed_result.update(started=db.now_iso(), result=library_seed.seed(markets, ids=set(todo)) if fresh else library_seed.seed(markets), error=None)
                finally:
                    _seed_result["finished"] = db.now_iso()
                    _seeding.release()
                return
        except Exception as e:
            print("library seed:", str(e)[:160])
            return
        sleep(SEED_RECHECK)


@app.get("/admin/library")
def admin_library(_=Depends(admin.admin_profile)):
    """Library entries that were reported or hidden, most reported first."""
    emails: dict[str, str | None] = {}
    out = []
    for e in library.all_entries():
        reports = e.get("reports") or {}
        if not reports and not e.get("hidden"):
            continue
        owner = e.get("owner")
        if owner and owner not in emails:
            try:
                emails[owner] = (db.find_profile(owner) or {}).get("email")       # read only: a deleted author is shown, no row made (admin90)
            except Exception:
                emails[owner] = None
        reasons: dict[str, int] = {}
        for r in reports.values():
            reasons[r.get("reason", "other")] = reasons.get(r.get("reason", "other"), 0) + 1
        out.append({"id": e["id"], "name": e.get("name"), "author": e.get("author"), "email": emails.get(owner),
                    "description": e.get("description"), "reports": len(reports), "reasons": reasons,
                    "hidden": bool(e.get("hidden")), "hidden_by": e.get("hidden_by"), "published_at": e.get("published_at")})
    out.sort(key=lambda x: (-x["reports"], x["published_at"] or ""))
    return {"entries": out, "reasons": library.REASONS}


@app.post("/admin/library/{eid}")
def admin_moderate_library(eid: str, req: ModerateReq, _=Depends(admin.admin_profile)):
    e = library.load(eid)
    if not e:
        err(404, "not_found", "That strategy isn't in the library any more.")
    if req.action == "delete":
        library.remember(library.moderate(e, "hide"))      # published again, it stays hidden
        library.remove(eid)
    else:
        if req.action != "hide":
            library.clear_hide(e)
        library.save(library.moderate(e, req.action))
    return {"ok": True}


# the owner's test sends an hour: every lifecycle email and the plain test in one sitting (R93-006: 5 left 6 unsent)
TEST_MAILS_HOUR = 18


@app.post("/admin/alerts/test")
def admin_alert_test(profile=Depends(admin.admin_profile)):
    """One email to the admin's own address, straight away, so the email settings can be checked."""
    throttle(profile, "admin_mail_test", TEST_MAILS_HOUR, 3600, f"You've sent {TEST_MAILS_HOUR} test emails this hour. Try again later.")
    to = alerts.email_for(profile)
    if not alerts.email_ready():
        err(400, "email_not_set", "Email isn't set up on the server yet: add BREVO_API_KEY or RESEND_API_KEY in Railway.")
    try:
        from . import email_previews as previews
        _, html, text = previews.test_email()
        alerts.send_email(to, "StratLab test email", text, html=html,
                          headers=alerts.list_unsubscribe_headers(profile["id"], alerts.ALERT_EMAILS))     # a real one-click link, like the alerts (R29B-007)
    except Exception as e:
        why = str(e)[:200]
        if "unreachable" in why.lower() or "timed out" in why.lower():
            why += ". The host blocks outgoing mail ports: add BREVO_API_KEY or RESEND_API_KEY in Railway to send over HTTPS instead"
        err(502, "email_failed", f"The email couldn't be sent: {why}")
    return {"sent_to": to}


# the owner's test errors an hour: enough to check an alert arrives, not enough to flood Sentry's quota
TEST_ERRORS_HOUR = 3


@app.post("/admin/sentry/test")
def admin_sentry_test(profile=Depends(admin.admin_profile)):
    """One harmless message to Sentry ("StratLab test error from Admin, <time>"), so the owner can check error alerts arrive.
    Says whether Sentry was on: with it off nothing is sent."""
    throttle(profile, "admin_sentry_test", TEST_ERRORS_HOUR, 3600, f"You've sent {TEST_ERRORS_HOUR} test errors this hour. Try again later.")
    at = datetime.now(ZoneInfo("Asia/Kolkata")).strftime("%d %b %Y %H:%M:%S IST")
    text = f"StratLab test error from Admin, {at}"
    return {"sentry_on": error_alerts.test_message(text), "message": text}


def sign_in_link(props) -> str:
    """The emailed one-time sign-in link: the site itself with the link's hashed token in the query, which the site trades for
    a session (lib/entry.ts emailLinkIn). The sign-in service's own link answers with the session's tokens in the address
    after a #, the implicit flow the site no longer takes since sign-in moved to PKCE (SECMEM 1b); a reply without the
    hashed token (an older service) keeps that link."""
    hashed = getattr(props, "hashed_token", None)
    if not hashed:
        return props.action_link
    return f"{settings.PUBLIC_SITE_URL.rstrip('/')}/?{urllib.parse.urlencode({'token_hash': hashed, 'type': 'magiclink'})}"


@app.post("/admin/review-link")
def admin_review_link(profile=Depends(admin.admin_profile)):
    """A one-time sign-in link for the owner's own account, emailed to the owner's own address, for the automated
    reviewer that tries the live site as the owner (Google sign-in can't be driven by a script). It expires in an hour
    and works once; only an admin can ask for one, and only for themselves."""
    throttle(profile, "admin_review_link", 5, 3600, "You've asked for 5 reviewer links this hour. Try again later.")
    if not alerts.email_ready():
        err(400, "email_not_set", "Email isn't set up on the server yet: add BREVO_API_KEY or RESEND_API_KEY in Railway.")
    to = profile["email"]
    try:
        res = db.sb().auth.admin.generate_link({"type": "magiclink", "email": to,
                                                "options": {"redirect_to": settings.PUBLIC_SITE_URL.rstrip("/") + "/"}})
        link = sign_in_link(res.properties)
    except Exception as e:
        err(502, "link_failed", f"The sign-in service couldn't make a link: {public_text(str(e))[:200]}")
    text = ("A one-time sign-in link for your StratLab account, for the automated reviewer. It works once and expires "
            f"in an hour. If you didn't ask for it, ignore this email.\n\n{link}\n")
    html = (f"<p>A one-time sign-in link for your StratLab account, for the automated reviewer. It works once and expires "
            f"in an hour. If you didn't ask for it, ignore this email.</p><p><a href=\"{link}\">Sign in to StratLab</a></p>")
    try:
        alerts.send_email(to, "StratLab reviewer sign-in link", text, html=html)
    except Exception as e:
        err(502, "email_failed", f"The email couldn't be sent: {str(e)[:200]}")
    return {"sent_to": to}


# Test accounts for the automated reviewers (owner, 24 Oct: "add more accounts"): sign-in is Google-only, which a script
# can't drive, so an admin can make up to MAX_TEST_ACCOUNTS accounts on a "+" alias of their own address ("you+sl-free@…",
# delivered to their own inbox), each on a plan, and email one a one-time sign-in link. They are never paying accounts.
TEST_ACCOUNTS = admin.TEST_ACCOUNTS          # also read by admin.py, which leaves these accounts out of the counts (DJ-001)
MAX_TEST_ACCOUNTS = 8


class TestAccountReq(BaseModel):
    label: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{0,19}$")
    plan: str = "free"


def test_account_email(admin_email: str, label: str) -> str:
    local, _, domain = admin_email.partition("@")
    return f"{local.split('+', 1)[0]}+sl-{label}@{domain}"


def test_accounts() -> dict:
    return db.json_value(db.get_setting(TEST_ACCOUNTS), {}) or {}


@app.get("/admin/test-accounts")
def admin_test_accounts(profile=Depends(admin.admin_profile)):
    return {"accounts": test_accounts(), "max": MAX_TEST_ACCOUNTS}


@app.post("/admin/test-account")
def admin_test_account(req: TestAccountReq, profile=Depends(admin.admin_profile)):
    """Make (or reuse) a test account on a "+" alias of the admin's own address, give it `plan`, and email that alias
    (the admin's own inbox) a one-time sign-in link that expires in an hour."""
    if req.plan not in PLANS:
        err(400, "bad_plan", "Unknown plan.")
    throttle(profile, "admin_test_account", 20, 3600, "You've asked for 20 test-account links this hour. Try again later.")
    if not alerts.email_ready():
        err(400, "email_not_set", "Email isn't set up on the server yet: add BREVO_API_KEY or RESEND_API_KEY in Railway.")
    if "@" not in (profile.get("email") or ""):
        err(400, "no_email", "Your admin account has no email address to make an alias of.")
    email = test_account_email(profile["email"], req.label)
    known = test_accounts()
    if email not in {a.get("email") for a in known.values()} and len(known) >= MAX_TEST_ACCOUNTS:
        err(409, "too_many", f"There are already {MAX_TEST_ACCOUNTS} test accounts.")
    auth = db.sb().auth.admin
    try:
        auth.create_user({"email": email, "email_confirm": True})
    except Exception as e:                      # already made: reuse it
        if "already" not in str(e).lower() and "registered" not in str(e).lower() and "exists" not in str(e).lower():
            err(502, "user_failed", f"The sign-in service couldn't make the account: {public_text(str(e))[:200]}")
    try:
        res = auth.generate_link({"type": "magiclink", "email": email,
                                  "options": {"redirect_to": settings.PUBLIC_SITE_URL.rstrip("/") + "/"}})
        link, uid = sign_in_link(res.properties), res.user.id
    except Exception as e:
        err(502, "link_failed", f"The sign-in service couldn't make a link: {public_text(str(e))[:200]}")
    db.get_profile(uid, email)                  # the profile row, as a first sign-in makes it
    admin.set_plan(uid, req.plan, None)
    entry = {"email": email, "label": req.label, "plan": req.plan, "at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    db.update_setting(TEST_ACCOUNTS, lambda cur: json.dumps({**(db.json_value(cur, {}) or {}), uid: entry}))
    text = (f"A one-time sign-in link for the StratLab test account \"{req.label}\" ({req.plan} plan), for the automated "
            f"reviewer. It works once and expires in an hour.\n\n{link}\n")
    html = (f"<p>A one-time sign-in link for the StratLab test account \"{req.label}\" ({req.plan} plan), for the automated "
            f"reviewer. It works once and expires in an hour.</p><p><a href=\"{link}\">Sign in to StratLab</a></p>")
    try:
        alerts.send_email(email, f"StratLab test account sign-in link: {req.label}", text, html=html)
    except Exception as e:
        err(502, "email_failed", f"The email couldn't be sent: {str(e)[:200]}")
    log.info("admin %s: test account %s (%s)", profile.get("email"), req.label, req.plan)
    return {"label": req.label, "plan": req.plan, "user_id": uid}


def lifecycle_kind(kind: str) -> str:
    if kind not in lifecycle.EMAILS:
        err(404, "not_found", "There's no such email.")
    return kind


def _outreach_status() -> dict:
    try:
        return outreach.status()
    except Exception as e:
        return {"last_error": str(e)[:200]}


@app.get("/admin/lifecycle")
def admin_lifecycle(_=Depends(admin.admin_profile)):
    """The lifecycle emails, for Admin → Services, and how the hourly sweep last went."""
    return {"emails": [{"kind": k, "name": n, "transactional": t, **({"on": engine_mail.kind_on(k)} if k in engine_mail.KINDS else {})}
                       for k, (n, t) in lifecycle.EMAILS.items()],
            "job": lifecycle_job.status, "email_ready": alerts.email_ready(), "outreach": _outreach_status(), "tax_reminders": _tax_remind_counts()}


def _tax_remind_counts() -> dict:
    """remind145: visitors' advance tax reminders by state (asked and not confirmed, on, stopped)."""
    try:
        return tax_remind.counts()
    except Exception as e:
        return {"last_error": str(e)[:200]}


@app.post("/admin/lifecycle/{kind}/preview")
def admin_lifecycle_preview(kind: str, profile=Depends(admin.admin_profile)):
    """One lifecycle email with made-up details, as the user would see it. Nothing is sent."""
    return lifecycle.preview(lifecycle_kind(kind), profile)


class LifecycleSwitchReq(BaseModel):
    on: bool


@app.post("/admin/lifecycle/{kind}/switch")
def admin_lifecycle_switch(kind: str, req: LifecycleSwitchReq, profile=Depends(admin.admin_profile)):
    """mail188: turn the results-day note or the weekly X-ray email on or off for everyone (each is on unless turned off here or named in
    LIFECYCLE_OFF). Returns both switches."""
    if kind not in engine_mail.KINDS:
        err(404, "not_found", "That email has no switch.")
    out = engine_mail.set_kind_on(kind, req.on)
    log.info("admin %s: lifecycle email %s %s", profile.get("email"), kind, "on" if req.on else "off")
    return {"switches": out}


@app.post("/admin/lifecycle/{kind}/test")
def admin_lifecycle_test(kind: str, profile=Depends(admin.admin_profile)):
    """One lifecycle email with made-up details to the admin's own address, now. Not recorded as sent."""
    kind = lifecycle_kind(kind)
    throttle(profile, "admin_mail_test", TEST_MAILS_HOUR, 3600, f"You've sent {TEST_MAILS_HOUR} test emails this hour. Try again later.")
    if not alerts.email_ready():
        err(400, "email_not_set", "Email isn't set up on the server yet: add BREVO_API_KEY or RESEND_API_KEY in Railway.")
    to = alerts.email_for(profile)
    if not to:
        err(400, "no_email", "Your admin account has no email address to send to.")
    try:
        subject = lifecycle.send_test(kind, profile, to)
    except Exception as e:
        err(502, "email_failed", f"The email couldn't be sent: {str(e)[:200]}")
    return {"sent_to": to, "subject": subject}


@app.post("/admin/weekly/test")
def admin_weekly_test(profile=Depends(admin.admin_profile)):
    """This week's summary, built and sent to the admins now. Monday's automatic one still goes out."""
    throttle(profile, "admin_weekly_test", 5, 3600, "You've sent 5 summaries this hour. Try again later.")
    subject, text = weekly_summary()
    # labelled as the Monday one is, not "Admin alert" (R23-003)
    return {"subject": subject, "text": text, "reached": tell_admins(subject, text, label="Weekly summary")}


# ---------- newsletters: the Market Brief and My Stocks ----------
NEWS_FIELDS = ("id", "kind", "region", "day", "weekly", "subject", "summary", "ai_summary", "sections", "html", "at")


def news_view(issue: dict) -> dict:
    issue = news.write.regional_links(issue)          # rotation links open the brief's own market (R28-006)
    out = {k: issue.get(k) for k in NEWS_FIELDS if k != "ai_summary" or issue.get(k)}
    if out.get("ai_summary"):          # index levels as the tiles print them: two decimals (R28-009)
        out["ai_summary"] = news.write.house_numbers(news.write.close_date_words(out["ai_summary"], issue), issue.get("indices"))
    # the email as it is sent: written from the stored issue the page shows (R7T-009)
    out["html"] = (news.email_of(issue)[0] if issue.get("subject") else out["html"] or "").replace(news.write.UNSUBSCRIBE, news.write.kit.site(news.write.kit.MANAGE_NEWSLETTERS))
    # the session the numbers are the close of, holidays known: the page said "the close of 2 Oct", a holiday (DI-026)
    if (day := news.write.close_day(issue)):
        out["close_day"] = day
    # every section that lists figures as a table (O5): drawn by the Briefs page, the email and the PDF alike, from the stored issue
    from .newsletter import tables as news_tables
    out["tables"] = news_tables.of(issue)
    # Release 241: the parts the page draws as pictures, the ones its email draws, in one order and with one set of figures
    from .newsletter import pictures as news_pictures
    out["parts"] = news_pictures.of(issue, out["tables"])
    # a holiday or "no change" is a sentence the pictures say; any other list in words stays among the page's closed rows
    said = news_pictures.shown_whole(out["parts"])
    out["tables"] = [t for t in out["tables"] if t["kind"] == "table" or t["title"] not in said] + news_pictures.as_tables(out["parts"])
    # the index moves are the Indices table's: the summary over it starts after them, not with the same figures again (LIVE11B-015)
    if any(t.get("title") == "Indices" for t in out["tables"] if isinstance(t, dict)):
        out["summary"] = news.write.without_moves(out.get("summary"), issue.get("indices"))
    return out


@app.get("/news-link/{iid}/{n}", include_in_schema=False)
def news_link(iid: str, n: int):
    """A Market Brief's nth headline: forwards to the story. The plain-text part of the email prints this short address
    where the story's own is a news aggregator's long redirect (R13-003). Only a market brief's own stored headline links
    are ever forwarded to, so it is no open redirect; a reader needs no sign-in to follow a link from their email."""
    parts = news.parse_id(iid)
    issue = news.load(iid) if parts and parts[0] == "market" else None
    # the links frozen when the brief was sent, else its headlines as stored: a later headline rule that dropped a story
    # used to turn a sent email's link into a 404 (R23-004)
    urls = news.write.headline_urls(issue) if issue else []
    url = news.write.kit.safe_url(news.write.publisher_url(urls[n])) if 0 <= n < len(urls) else None
    if not url and issue:
        # the story is no longer listed: the brief itself, rather than an error page
        return RedirectResponse(news.write.kit.news_url(iid), status_code=302)
    if not url:
        return HTMLResponse(mail_pages.notice("That link isn't available", "The story may have been taken down. The brief is on the "
                                            "Briefs page in the app."), status_code=404)
    return RedirectResponse(url, status_code=302, headers={"Cache-Control": SHARED_LINK_CACHE})


@app.get("/news")
def news_list(kind: str = "market", region: str = "IN", limit: int = 20, profile=Depends(current_profile)):
    """Recent issues: a region's Market Brief, or the caller's own My Stocks. Each one's preview is whole sentences, or ends in an
    ellipsis (R82-008: the list cut summaries mid-word, "…without the Supe")."""
    if kind not in news.KINDS:
        err(400, "bad_kind", "Pick the market brief or my stocks.")
    scope = ("US" if region.upper() == "US" else "IN") if kind == "market" else profile["id"]
    recent = news.recent(kind, scope, max(1, min(60, limit)))
    return {**({"closed": _news_closed(scope, [i["day"] for i in recent])} if kind == "market" and recent else {}), "issues": [{**{k: i.get(k) for k in ("id", "kind", "region", "day", "weekly", "subject")},
                        # the title names the lead index's move and the brief's table every index's: the preview starts after them (LIVE11B-015)
                        # Release 241: the lead index's own move, which colours the brief's tile among the past ones, and the sections it has
                        "move": next((x.get("change_pct") for x in i.get("indices") or news._indices_of(i) if x.get("change_pct") is not None), None),
                        "close_day": news_write.close_day(i),
                        "preview": email_kit.short_line(news_write.past_today(news_write.without_moves(i.get("summary"), i.get("indices"), i.get("sections")), i, _news_today(i)), 200) or None}
                       for i in recent]}


def _news_closed(region: str, days: list[str]) -> list[str]:
    """The weekdays the market was shut, from the week of the oldest brief listed to the end of the newest one's: the past briefs' calendar says "market
    closed" on them and nothing it doesn't know on another day without a brief."""
    if not days:
        return []
    first, last = date.fromisoformat(min(days)), date.fromisoformat(max(days))
    first -= timedelta(days=first.weekday())
    every = (first + timedelta(days=n) for n in range((last - first).days + 7))
    return [d.isoformat() for d in every if d.weekday() < 5 and not trading_calendar.is_trading_day(region, d)]


def _news_today(issue: dict) -> str:
    """Today in the issue's market (a My Stocks issue: India's), for its summary's "today" (R90-007)."""
    tz = "America/New_York" if issue.get("region") == "US" else "Asia/Kolkata"
    return datetime.now(ZoneInfo(tz)).date().isoformat()


@app.get("/news/{iid}")
def news_issue(iid: str, profile=Depends(current_profile)):
    """One issue in full. Market issues are for everyone; a My Stocks issue only for its reader."""
    parts = news.parse_id(iid)
    issue = news.load(iid) if parts and (parts[0] == "market" or parts[1] == profile["id"]) else None
    if not issue:
        err(404, "not_found", "That issue wasn't found.")
    return news_view(issue)


@app.get("/news/{iid}/pdf")
def news_issue_pdf(iid: str, profile=Depends(current_profile)):
    """One issue as a PDF (O6): the same tables as the page and the email, made when asked and not kept. Whoever can read the issue can
    download it: a market issue is for everyone, a My Stocks issue only for its reader."""
    throttle(profile, "news_pdf", 60, 3600, "That's a lot of downloads in an hour. Try again a little later.")
    parts = news.parse_id(iid)
    issue = news.load(iid) if parts and (parts[0] == "market" or parts[1] == profile["id"]) else None
    if not issue:
        err(404, "not_found", "That issue wasn't found.")
    from .newsletter import pdf as news_pdf
    issue = news.write.regional_links(issue)
    try:
        body = engine_door.table(news_pdf.build(issue), news_pdf.printed(issue), "brief")
    except engine_door.Refused as e:
        engine_door.tell("brief", str(issue.get("region") or ""), str(iid)[:60], str(issue.get("subject") or "")[:120], e.findings, "PDF")
        err(503, "brief_not_ready", "This PDF is being checked: it did not pass our last check. We have been told. The brief itself is on the page.")
    return engine_door.answer(body, "application/pdf", news_pdf.filename(issue), {"Cache-Control": "private, no-store"})


def newsletters_view(profile: dict) -> dict:
    to = news.address(profile)
    return {**newsletter_prefs.get(profile["id"]), "email": to, "confirmed": bool(to) and news.confirmed(profile),
            "allowed": {"market_daily": allows(profile["_plan"], "newsletter"), "my_stocks": True,
                        "my_stocks_daily": allows(profile["_plan"], "newsletter")}}


@app.get("/me/newsletters")
def my_newsletters(profile=Depends(current_profile)):
    return newsletters_view(profile)


@app.put("/me/newsletters")
def set_newsletters(req: NewsletterReq, profile=Depends(current_profile)):
    """Choose daily, weekly or off for each newsletter. Weekly editions are for everyone; daily ones are Basic and up."""
    if "daily" in (req.market_in, req.market_us):
        need(profile, "newsletter", "The daily Market Brief")
    if req.my_stocks == "daily":
        need(profile, "newsletter", "The daily My Stocks email")
    newsletter_prefs.set(profile["id"], **req.model_dump(exclude_none=True))
    return newsletters_view(profile)


@app.get("/me/emails")
def my_emails(profile=Depends(current_profile)):
    """Whether tips and reminders emails are on. Receipts always go."""
    return {"tips": lifecycle.tips_on(profile["id"]), "email": lifecycle.address(profile)}


@app.put("/me/emails")
def set_my_emails(req: EmailPrefsReq, profile=Depends(current_profile)):
    return {**lifecycle.set_tips(profile["id"], req.tips), "email": lifecycle.address(profile)}


# ---------- follow211: a company followed by email (follow_mail) ----------
class FollowReq(BaseModel):
    region: str = Field("IN", max_length=2)
    symbol: str = Field(..., max_length=20)


class FollowPauseReq(BaseModel):
    paused: bool


@app.get("/me/follows")
def my_follows(profile=Depends(current_profile)):
    """The companies this person follows by email, their plan's number, and whether the emails are paused."""
    return ok(follow_mail.view(profile))


@app.post("/me/follows")
def follow_company(req: FollowReq, profile=Depends(current_profile)):
    """Follow one company, after the sheet that says what is mailed and how often. The name is the company's stored one, never the request's."""
    if not follow_mail.available():
        err(503, "follow_off", "Follow emails aren't switched on right now.")
    region = deep_region(req.region)
    sym = deep_symbol(req.symbol, region)
    hit = stock_pages.find(region, sym)
    if not hit:
        if stock_pages.list_degraded(region):
            err(503, "busy", "The list of companies is briefly unavailable. Try again in a minute.")
        err(404, "not_found", "There is no company page for that symbol.")
    try:
        return ok(follow_mail.follow(profile, region, hit[0], follow_mail.name_of(region, hit[0], hit[1].get("name"))))
    except follow_mail.FollowError as e:
        if e.limit:
            upgrade(str(e), "follow_limit")
        err(400, "follow_refused", str(e))


@app.delete("/me/follows/{region}/{symbol}")
def unfollow_company(region: str, symbol: str, profile=Depends(current_profile)):
    follow_mail.unfollow(profile["id"], region.upper()[:2], symbol.upper()[:20])
    return ok(follow_mail.view(profile))


@app.put("/me/follows")
def pause_follows(req: FollowPauseReq, profile=Depends(current_profile)):
    """Pause or restart every follow email; the list stays."""
    follow_mail.set_paused(profile["id"], req.paused)
    return ok(follow_mail.view(profile))


class FollowAdminReq(BaseModel):
    on: bool | None = None
    daily_max: int | None = Field(None, ge=0, le=follow_mail.DAILY_CEILING)


@app.get("/admin/follows")
def admin_follows(_=Depends(admin.admin_profile)):
    """The follow emails: the switch, the daily cap and the counts. Nobody's list of companies is in it."""
    return ok(follow_mail.admin_view())


@app.put("/admin/follows")
def set_admin_follows(req: FollowAdminReq, profile=Depends(admin.admin_profile)):
    got = follow_mail.set_conf(req.on, req.daily_max)
    log.info("admin %s: follow emails %s", profile.get("email"), got)
    return ok(follow_mail.admin_view())


@app.get("/me/first-steps")
def my_first_steps(profile=Depends(current_profile)):
    """The checklist on Home for a new account, each step ticked from the user's own data: the steps for what they
    came for (DI-008)."""
    return first_steps.view(profile, focus=prefs_of(profile["id"]).get("focus"))


@app.put("/me/first-steps")
def set_first_steps(req: FirstStepsReq, profile=Depends(current_profile)):
    first_steps.dismiss(profile["id"], req.dismissed)
    return first_steps.view(profile, focus=prefs_of(profile["id"]).get("focus"))


# ---------- invite links ----------
@app.get("/me/referrals")
def my_referrals(profile=Depends(current_profile)):
    """The user's personal invite link, how many friends joined through it and the free months it earned."""
    code = referrals.code_for(profile["id"])
    try:
        mine = invite_rewards.mine(profile)
    except Exception as e:         # the link still shows without the counts
        print("invite rewards:", str(e)[:160])
        mine = {"joined": len(referrals.joined(profile["id"])), "months": 0, "free_basic_until": None, "banked_days": 0}
    try:
        mine = {**mine, **growth.bonuses_of(profile["id"])}       # auto105: the invite bonus (5 more backtests each side)
    except Exception as e:
        print("invite bonus:", str(e)[:160])
    return {"code": code, "link": referrals.link(code), **mine}


@app.post("/me/referral")
def record_referral(req: ReferralReq, profile=Depends(current_profile)):
    """A new account says which invite link it arrived by (the app sends it once, right after the first sign-in).
    Counted once, for a new account only, and never for the user's own link; the free-month reward waits for the
    newcomer to become active. A few tries an hour, so nobody can run through codes looking for real ones."""
    throttle(profile, "referral", 10, 3600, "Too many invite codes tried. Try again later.")
    return {"recorded": referrals.record(profile, req.code) == "recorded"}


class PassReq(BaseModel):
    code: str = Field(..., max_length=64)


@app.post("/me/pass")
def use_pro_pass(req: PassReq, profile=Depends(current_profile)):
    """The account arrived by a private Pro link (?pass=CODE): its time starts (pro_pass). A few tries an hour, so nobody can run through
    codes looking for real ones."""
    throttle(profile, "pro_pass", 10, 3600, "Too many links tried. Try again later.")
    return pro_pass.redeem(profile, req.code)


@app.post("/admin/news/build")
def admin_news_build(kind: str = "market", region: str = "IN", weekly: bool = False, profile=Depends(admin.admin_profile)):
    """Today's issue built now, for a preview: a region's Market Brief, or the admin's own My Stocks. Not stored or
    sent, so the issue after the close is still built from the closing data."""
    if kind not in news.KINDS:
        err(400, "bad_kind", "Pick the market brief or my stocks.")
    region = "US" if region.upper() == "US" else "IN"
    day = datetime.now(ZoneInfo(news.SEND_AT[region][0])).date()
    issue = (news.build_market(region, day, weekly, store=False) if kind == "market"
             else news.build_stocks(profile["id"], day, weekly, store=False))
    if not issue:
        err(404, "empty", "Nothing to put in this issue right now: the sources are down, or nothing changed for your stocks.")
    return {**news_view(issue), "text": issue["text"]}


@app.post("/admin/kite/login-url")
def admin_kite_login_url(_=Depends(admin.admin_profile)):
    return {"url": kite.login_url()}


@app.post("/admin/kite/auto-login-now")
def admin_kite_auto_login(_=Depends(admin.leader_admin)):
    try:
        auto_login.run_once()
    except AutoLoginError as e:
        err(400, "auto_login_failed", str(e))
    except Exception as e:
        err(502, "auto_login_failed", f"Kite login failed: {e}")
    return auto_login.last
