"""The app on the fake world, for the browser tests in stratlab/frontend/e2e: every source faked, with one price table
for every source (tests/fake_prices.py) and a fundamentals page for each Indian company in it (tests/fake_fundamentals.py),
ORIONPOLY among them, a made-up commodity maker with loss years (it stands in for one, as only listed symbols open) so the charts' handling of losses
can be checked.

    python -m tests.visual_server            # serves on 127.0.0.1:8765
"""
import atexit
import base64
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest
import uvicorn

sys.path.insert(0, ".")
_web = os.environ.get("E2E_WEB_PORT", "5599")
os.environ.setdefault("AUTOFIX", "0")      # no self-healing sweep re-running jobs under the browser tests
os.environ.setdefault("THEME_AUTO_POST", "0")     # no hidden blog post drafted beside the browser tests' theme reads
os.environ.setdefault("THEME_DESCRIBE_MORE", "0")  # no background description read beside the browser tests' theme views
os.environ["SOCIAL_OFFLINE"] = "1"                 # social103: the fake world never calls X or LinkedIn (app/social.py refuses)
os.environ.setdefault("FRONTEND_ORIGIN", f"http://127.0.0.1:{_web},http://localhost:{_web}")   # the browser tests' page
from tests import e2e_clock  # noqa: E402
# the world's fixed moment (tests/e2e_clock.py), set before the app reads any time. Only when run as the server: a test
# module importing this one (test_demo_world, test_mood1) runs under the suite's own pin (conftest), and a travel started
# here at collection sat on time_machine's one stack for every later test in that worker, where the next test to stop
# "its" travel popped this one instead (R2: the clock leak behind test_fix1b::test_live1b_008; conftest no_clock_left_moved)
AT = e2e_clock.start() if __name__ == "__main__" else e2e_clock.moment()
from app import main  # noqa: E402
from tests import world  # noqa: E402

PORT = int(os.environ.get("E2E_API_PORT", "8765"))     # another port lets two test runs share a machine
# the shut-market world's port (closed_world below): beside this one, clear of the other lanes' 8811-8816
CLOSED_PORT = int(os.environ.get("E2E_API_PORT_CLOSED", str(PORT + 100)))
LOSS = "ORIONPOLY"      # the made-up company with loss years (tests/fake_fundamentals.py)


def build():
    mp = pytest.MonkeyPatch()
    w = world.build(mp)
    # the world is a server that has been up a while (its jobs' records are the build's own), past the first hour after a restart that
    # Admin's checks wait out (ops104)
    from app import job_status
    mp.setattr(job_status, "STARTED", time.time() - 2 * job_status.RESTART_GRACE)
    from app import guard
    for limit in ("PER_MINUTE_USER", "PER_MINUTE_ANON", "PER_MINUTE_ADDRESS"):   # the sweep opens hundreds of pages a minute as one user
        mp.setattr(guard, limit, 100_000)
    # every Indian company in the price table has its own fundamentals page (tests/fake_fundamentals.py), priced at the
    # same last close as the broker's quotes: ORIONPOLY (made up) stands in for a company with loss years
    from tests import fake_fundamentals
    fake_fundamentals.install(mp, main.research_hub.screener)
    from datetime import datetime, timezone
    from app import db
    # brand-new accounts, for the first-steps checklist on Home (u-load-201 and 204: the new-user walkthrough's own)
    # (u-load-58 and 59: e2e/gate.spec.ts, the first-run guide one piece at a time)
    for uid in ("u-free", "u-basic", "u-load-201", "u-load-204", "u-load-58", "u-load-59"):
        db.update_profile(uid, created_at=datetime.now(timezone.utc).isoformat())
    # the owner's holdings, imported from a Zerodha Console file, for the My Holdings page
    sample = Path(__file__).parent / "fixtures" / "holdings" / "zerodha_console_holdings.xlsx"
    w["client"].post("/holdings/import", headers=world.headers("admin-token"),
                     json={"filename": sample.name, "data": base64.b64encode(sample.read_bytes()).decode()})
    # ...and their trades from two brokers, for the tax report
    for name in ("zerodha_console_tradebook.csv", "zerodha_tax_pnl.xlsx"):
        trades = Path(__file__).parent / "fixtures" / "tradebooks" / name
        w["client"].post("/tax/import", headers=world.headers("admin-token"),
                         json={"filename": name, "data": base64.b64encode(trades.read_bytes()).decode()})
    invite_rewards()
    # a made-up GST-registered seller, so the Plans page speaks of GST as it does once the owner has filled the real details in
    # (R7M-001: with none, it says nothing of GST; e2e/review-r7m.spec.ts shows that state by answering /pricing without it)
    from app import invoices
    # (only the GSTIN: a name and address would also print on the Contact page, which e2e/review-r5.spec.ts checks stays bare)
    invoices.save_seller({"gstin": "27AAAAA0000A1Z5", "prefix": "SL"})
    # follow211: the Follow button is offered as on the site; no email service is set up here, so nothing can be sent
    from app import follow_mail
    mp.setattr(follow_mail, "available", lambda: bool(follow_mail.conf()["on"]))
    main.corp_job.refresh("IN")             # the corporate-actions calendar, as the morning job would have built it
    from app import surveillance
    surveillance.refresh(main.filings_feed)  # the exchange's surveillance lists, as the morning run would have read them
    from app import fo_changes
    fo_changes.refresh(main.filings_feed)    # the F&O contract file and circulars, likewise
    from tests import fake_ipo
    from app import ipo
    fake_ipo.seed()                          # the IPO lists, as the job would have kept them
    mp.setattr(ipo.job, "read", lambda market, now, perf=False: {"rows": 0, "problems": []})    # the browser tests never read the exchanges' pages
    mp.setattr(ipo, "live_refresh", lambda row, now: False)
    # nor read offer documents or write their summaries in the background: a summary written by the job mid-test (with no
    # AI keys, so with nothing that could be checked) raced the page's "isn't written yet" (PR 300's CI run)
    mp.setattr(ipo.job, "read_docs", lambda now, limit=0: 0)
    from tests import fake_market_events
    fake_market_events.seed()                # the market events calendar's sources, as the morning read would have kept them
    # ...and its twice-a-day read (and Admin's Run now) answered by the same made-up sources, never the real sites
    from app import market_events
    mp.setattr(market_events, "refresh", lambda web=None, today=None, now=None, only=None: (
        fake_market_events.seed(today), {"problems": [], "read": [n for n, _ in market_events.READERS]})[1])
    screen_index()
    # the demo world holds a score of companies, not the fifty and five hundred of the real indices: the Market pulse's "what moved
    # the index" table is shown on what is there (the real thresholds are pinned in tests/test_mood1.py)
    from app.intel import mood
    mp.setattr(mood, "MIN_COVER", 0.2)
    mp.setattr(mood, "US_MIN_COVER", 0.0)
    mp.setattr(mood, "ADD_UP", 1e9)           # ...and the points of a score of companies can't add up to an index's own move
    sizes = breadth(mp)
    results_calendar(mp)
    positioning_history()
    stock_desks_history(mp)
    # the public NAV files, from the test fixtures, for the mutual funds page
    from app import money_mf_nav
    navs = Path(__file__).parent / "fixtures" / "mf"
    # feat207mf: with the fund pages' real funds (trimmed real copies of December 2026's files) added to the made-up ones
    from tests import fake_book241, fake_mf207
    mp.setattr(money_mf_nav, "fetch_text", lambda url: fake_mf207.with_old_nav((navs / "NAVAll.txt").read_text()) if url == money_mf_nav.DAILY_URL
               else (navs / "nav_2018-01-31.txt").read_text())
    mp.setattr(money_mf_nav, "MIN_SCHEMES", 1)
    # feat207mf: AMFI's fund performance table and scheme list, and three fund houses' monthly portfolios, from the same copies
    from app import mf_portfolio, mf_routes, mf_schemes
    mp.setattr(mf_schemes, "post_json", fake_mf207.post)
    mp.setattr(mf_schemes, "fetch_text", lambda url: fake_mf207.master())
    mp.setattr(mf_portfolio, "fetch", fake_book241.fetch)       # rel241: PPFAS's files whole (made-up lines under the real ones)
    for mod, k, v in ((mf_schemes, "MIN_ROWS", 1), (mf_schemes, "PAUSE", 0), (mf_schemes, "BACKGROUND", False), (mf_portfolio, "PAUSE", 0),
                      (mf_portfolio, "BACKGROUND", False)):
        mp.setattr(mod, k, v)
    mp.setattr(mf_routes, "_isin_of", {"fn": fake_mf207.ISINS.get, "symbol_of": fake_mf207.SYMBOLS.get})
    # the public TER disclosure (made-up schemes), the same table for every month, for the fund costs
    from app import money_mf_ter
    mp.setattr(money_mf_ter, "fetch_month", lambda m, y: (navs / "ter_disclosure.html").read_text())
    for k, v in (("MIN_ROWS", 1), ("PAUSE", 0), ("BACKGROUND", False), ("BACKFILL", 3)):
        mp.setattr(money_mf_ter, k, v)
    # a made-up NAV history for the flexi cap fund, for the fund behaviour card's redemption after a fall
    from app import money_mf_behaviour
    mp.setattr(money_mf_behaviour, "fetch_json", fake_book241.nav_history)      # rel241: and the Flexi Cap fund's own, for its return line
    mp.setattr(money_mf_behaviour, "BACKGROUND", False)
    mp.setattr(money_mf_behaviour, "PAUSE", 0)
    # the Reserve Bank's Current Rates panel, from a trimmed real copy, for Money → Rates
    from app import rbi_rates
    rbi_page = (Path(__file__).parent / "fixtures" / "rates" / "rbi_home_rates.html").read_text()
    mp.setattr(rbi_rates, "fetch_text", lambda url=rbi_rates.URL: rbi_page)
    etf_gaps(mp)
    closing_auction(mp)
    vix_history(mp)
    holders_and_updates(mp)
    from tests import fake_f5
    fake_f5.seed()                           # the earnings-call calendar and the business groups (f5)
    supply_links_world()                    # the customer and supplier map (b2)
    deep_reads()
    live_breadth(mp, sizes)
    library_seeds()
    all_company_filings(mp)
    # made-up rupees-a-dollar histories (SBI TT buying and RBI reference), for US stocks tax and the ITR export
    from tests import fx_rates
    fx_rates.seed()
    blog_posts()
    brief_pictures()
    theme_pages(mp)
    company_tables_world(mp)
    # the AI builder's answers Instinct saw for two sentences, for the parser's browser test (57.1); any other finds no AI
    from app import ai_writer
    from tests import fake_ai_writer
    mp.setattr(ai_writer, "complete", fake_ai_writer.complete)
    # feat207ask: "Ask this analysis" on, answered by a stand-in that quotes the page's own lines (no model is asked, nothing is paid)
    from app import ask_deck
    from tests import fake_ask_deck
    mp.setattr(ask_deck, "ASK", fake_ask_deck.answer)
    ask_deck.save_settings(on=True)
    # keep that index: the background job would rebuild it from stored pages a few minutes in, mid-run
    mp.setattr(main.screen_indexer, "loop", lambda: None)
    connect_once(mp)
    doc_search_world()
    from tests import fake_screen_bt
    fake = fake_screen_bt.deps()           # feat118: made-up prices for backtesting a screen in the browser
    mp.setattr(main, "screen_bt_deps", lambda: fake)
    deck_pass_desk(mp)
    return w


def deck_pass_desk(mp):
    """follow211: a stand-in for Razorpay for e2e/follow211-deck.spec.ts. The site's own verify and check routes ask it; two addresses of this
    server only stand for what happens elsewhere: "order" is the real check (the engine draws the company's four files) and the real order,
    since payments stay off here, "pay" the customer paying (with `?webhook=1`, Razorpay's webhook too). Nothing reaches Razorpay."""
    from types import SimpleNamespace
    from fastapi import Depends
    from app import billing, deck_pass
    orders: dict[str, dict] = {}
    pays: dict[str, dict] = {}

    def create(body):
        o = {"id": f"order_e2e{len(orders) + 1}", **body}
        orders[o["id"]] = o
        return o

    def signed(d):
        if d["razorpay_signature"] != "e2e":
            raise main.SignatureVerificationError("bad")
    rz = SimpleNamespace(order=SimpleNamespace(create=create, fetch=lambda i: orders[i], payments=lambda i: {"items": [p for p in pays.values() if p["order_id"] == i]}),
                         payment=SimpleNamespace(fetch=lambda i: pays[i]), utility=SimpleNamespace(verify_payment_signature=signed))
    mp.setattr(billing, "client", lambda: rz)

    @main.app.post("/__e2e/deck-pass/order")
    def order(req: main.DeckPassReq, profile=Depends(main.current_profile)):
        if waiting := deck_pass.check(req.region, req.symbol, req.symbol):
            return main.JSONResponse(status_code=202, content=waiting)
        return deck_pass.create_order(profile, req.region, req.symbol, main.follow_mail.name_of(req.region, req.symbol), rz, "rzp_e2e")

    @main.app.post("/__e2e/deck-pass/pay/{order_id}")
    def pay(order_id: str, webhook: bool = False):
        p = {"id": f"pay_{order_id}", "order_id": order_id, "amount": orders[order_id]["amount"], "currency": "INR", "status": "captured", "created_at": int(time.time())}
        pays[p["id"]] = p
        if webhook:
            deck_pass.from_webhook({"event": "order.paid", "payload": {"payment": {"entity": p}}}, rz)
        return {"razorpay_order_id": order_id, "razorpay_payment_id": p["id"], "razorpay_signature": "e2e"}


def connect_once(mp):
    """Connected accounts: the statement inbox configured (a made-up domain and secrets), Zerodha and Interactive Brokers
    answered by fakes, so the cards can be used end to end."""
    import httpx
    from cryptography.fernet import Fernet
    from app.config import settings
    from app.connect import ibkr, kite_user, sync
    mp.setattr(settings, "CONNECT_SECRET_KEY", Fernet.generate_key().decode())
    mp.setattr(settings, "INBOUND_DOMAIN", "in.example.test")
    mp.setattr(settings, "INBOUND_WEBHOOK_SECRET", "e2e-secret-value-123456")
    mp.setattr(settings, "KITE_API_KEY", "e2e-key")
    mp.setattr(settings, "KITE_API_SECRET", "e2e-secret")
    mp.setattr(settings, "KITE_MULTIUSER_APPROVED", False)
    mp.setattr(settings, "ADMIN_EMAILS", "owner@example.com,load293@example.com,load296@example.com,load258@example.com,load261@example.com")   # the connect tests' owner accounts

    class FakeKite:
        def __init__(self, key):
            pass

        def login_url(self):
            return "https://kite.example/connect/login?v=3&api_key=e2e-key"

        def generate_session(self, request_token, api_secret):
            return {"access_token": "e2e-access-token", "user_id": "AB1234"}

        def set_access_token(self, t):
            pass

        def holdings(self):
            return [{"tradingsymbol": "INFY", "exchange": "NSE", "isin": "INE009A01021", "quantity": 12, "t1_quantity": 0, "average_price": 1400.0}]

        def positions(self):
            return {"net": []}

        def invalidate_access_token(self, t):
            pass
    mp.setattr(kite_user, "factory", FakeKite)
    flex = """<FlexQueryResponse><FlexStatements><FlexStatement><OpenPositions>
<OpenPosition assetCategory="STK" symbol="AAPL" description="APPLE INC" currency="USD" position="10" costBasisPrice="150.5"/>
</OpenPositions><Trades>
<Trade assetCategory="STK" symbol="AAPL" currency="USD" buySell="BUY" quantity="10" tradePrice="150" tradeDate="20260105" dateTime="20260105;103000" ibCommission="-1" tradeID="E1"/>
<Trade assetCategory="STK" symbol="AAPL" currency="USD" buySell="SELL" quantity="-4" tradePrice="180" tradeDate="20260210" dateTime="20260210;143000" ibCommission="-1" tradeID="E2"/>
</Trades></FlexStatement></FlexStatements></FlexQueryResponse>"""

    def handler(req):
        if req.url.path.endswith("SendRequest"):
            if req.url.params.get("t") == "bad-token-0000000000":
                return httpx.Response(200, text="<FlexStatementResponse><Status>Fail</Status><ErrorCode>1015</ErrorCode></FlexStatementResponse>")
            return httpx.Response(200, text="<FlexStatementResponse><Status>Success</Status><ReferenceCode>R1</ReferenceCode></FlexStatementResponse>")
        return httpx.Response(200, text=flex)
    mp.setattr(ibkr, "transport", httpx.MockTransport(handler))
    mp.setattr(sync.deps, "us_find", lambda sym: {"symbol": sym, "name": sym})
    broker_fakes(mp)


def broker_fakes(mp):
    """Upstox and Dhan set up with made-up keys and answered by a fake broker, admin-only as the flags default
    (so the cards can be connected end to end and screenshot): each login comes back with a made-up token and one holding."""
    import base64
    import json as _json
    import time as _time
    from datetime import datetime, timedelta, timezone
    import httpx
    from app.config import settings
    from app.connect import brokers
    for k, v in {"UPSTOX_API_KEY": "e2e-up-key", "UPSTOX_API_SECRET": "e2e-up-secret",
                 "DHAN_APP_ID": "e2e-dhan-app", "DHAN_APP_SECRET": "e2e-dhan-secret", "DHAN_CLIENT_ID": "1000000001",
                 "UPSTOX_FOR_ALL": False, "DHAN_FOR_ALL": False}.items():
        mp.setattr(settings, k, v)
    enc = lambda d: base64.urlsafe_b64encode(_json.dumps(d).encode()).rstrip(b"=").decode()
    jwt = lambda who: f"{enc({'alg': 'HS256'})}.{enc({'username': who, 'exp': int(_time.time()) + 3 * 86400})}.c2ln"

    def handler(req):
        u = str(req.url.copy_with(query=None))
        if u == brokers.UPSTOX_TOKEN:
            return httpx.Response(200, json={"user_id": "UP1234", "access_token": jwt("UP1234")})
        if u == brokers.UPSTOX_HOLDINGS:
            return httpx.Response(200, json={"status": "success", "data": [{"isin": "INE467B01029", "trading_symbol": "TCS", "company_name": "TCS",
                                                                             "quantity": 3, "t1_quantity": 0, "collateral_quantity": 0, "average_price": 3500.0}]})
        if u == brokers.DHAN_CONSENT:
            return httpx.Response(200, json={"consentAppId": "e2e-consent", "consentAppStatus": "GENERATED", "status": "success"})
        if u == brokers.DHAN_CONSUME:
            ends = (datetime.now(timezone.utc) + timedelta(hours=20)).astimezone(brokers.IST).replace(tzinfo=None, microsecond=0).isoformat()
            return httpx.Response(200, json={"dhanClientId": "1000000001", "accessToken": jwt("1000000001"), "expiryTime": ends})
        if u == brokers.DHAN_HOLDINGS:
            return httpx.Response(200, json=[{"exchange": "ALL", "tradingSymbol": "HDFCBANK", "isin": "INE040A01034", "totalQty": 5, "avgCostPrice": 1600.0}])
        return httpx.Response(404)
    mp.setattr(brokers, "transport", httpx.MockTransport(handler))


def all_company_filings(mp):
    """The evening reads as they would have left things: the red-flag filings of every company (a made-up exchange list for
    India, made-up 8-K items and 13D/13G filings for the S&P 500, read from the fake SEC) and the whole US universe's
    dividends and splits (from the fake price history). The jobs stay off, so the stored rows stay as they are."""
    from app import corp_actions
    main.redflags_runner.pause = 0
    main.redflags_runner.sleep = lambda s: None
    for region in ("IN", "US"):
        main.redflags_runner.run(region)
    mp.setattr(corp_actions, "UNIVERSE_PACE", 0)
    main.corp_job.start_universe({}, wait=True)
    mp.setattr(main.redflags_job, "start", lambda: None)
    mp.setattr(main.corp_job, "start", lambda: None)
    # with the job off, India's calendar is read again once its date turns over, as the morning run would: a run that
    # starts before midnight in India would otherwise keep yesterday's "going ex today" bonus all night
    day, stored = [corp_actions.local_today("IN")], corp_actions.load

    def load(region: str) -> dict:
        if region == "IN" and corp_actions.local_today("IN") != day[0]:
            day[0] = corp_actions.local_today("IN")
            corp_actions.refresh("IN", main.corp_job.sources(), today=day[0])
        return stored(region)
    mp.setattr(corp_actions, "load", load)


def holders_and_updates(mp):
    """Named holders from the real (trimmed) shareholding samples, with Safari's list also shown on RELIANCE's page;
    business updates: a made-up year for RELIANCE, and Maruti's and TVS Motor's real September filings read as the job
    would have (the model's replies in fake_biz)."""
    from app import biz_updates as B
    from app.docs import Docs
    from tests import fake_biz, fake_shp
    fake_shp.seed(also={"RELIANCE": "SAFARI"})
    fake_biz.seed(("RELIANCE",))
    mp.setattr(B, "complete", fake_biz.ai)
    docs = Docs(transport=fake_biz.docs_transport(), check_host=lambda h: True, ocr=lambda d: "")
    for sym in ("MARUTI", "TVSMOTOR"):
        item = next(u for u in B.updates(fake_biz.announcements(sym)) if u["url"].endswith(fake_biz.FILES[sym]))
        B.save(sym, item["id"], B.read_one(sym, item, docs, None, []))
    mp.setattr(main.biz_job, "start", lambda: None)
    mp.setattr(main.holders_job, "start", lambda: None)
    # more sectors: a made-up year for two metals makers (no cement list: DF-013); the browser tests' Basic users' holdings and
    # watchlist for My stocks
    fake_biz.seed(("JSWSTEEL", "NMDC"))
    import json
    from app import db, holdings
    # (feat110: u-load-246 and 276 are Free accounts with the same holdings, for the X-ray tab's lock)
    for uid in ("u-load-289", "u-load-292", "u-load-246", "u-load-276"):
        holdings.save(uid, [{"symbol": "MARUTI", "qty": 10, "avg": 11000.0}, {"symbol": "TCS", "qty": 5, "avg": 3500.0}], "manual")
        db.set_setting(f"watchlist:{uid}", json.dumps({"items": [{"symbol": "TVSMOTOR", "region": "IN"}, {"symbol": "JSWSTEEL", "region": "IN"},
                                                                  {"symbol": "MARUTI", "region": "IN"}, {"symbol": "AAPL", "region": "US"}]}))


def supply_links_world():
    """The customer and supplier map (lane b2): RELIANCE's own filings name five customers (two linked, one in Admin's review queue,
    two unlisted buyers kept as filed), TCS's annual report names RELIANCE as a customer, and a US pair (made-up quotes in the
    filings' own wording) for the US card."""
    from app import db
    t = db.sb().table("supply_links")

    def put(region, by, name, direction, cp, sym, state, basis, quote, day, amount=None, share=None, cands=None):
        t.insert({"region": region, "stated_by": by, "stated_name": name, "direction": direction, "counterparty": cp, "cp_norm": cp.lower(),
                  "cp_region": region, "cp_symbol": sym, "state": state, "candidates": cands, "basis": basis, "share_pct": share, "amount": amount,
                  "quote": quote, "doc_url": f"https://nsearchives.nseindia.com/corporate/{by}-{day}.pdf" if region == "IN" else
                  f"https://www.sec.gov/Archives/edgar/data/1/0001/{by.lower()}-10k.htm", "doc_title": "Receipt of order" if region == "IN" else "Annual report (10-K)",
                  "said_on": day, "method": "rule"}).execute()
    R = "Reliance Industries Limited"
    put("IN", "RELIANCE", R, "customer", "Tata Steel Limited", "TATASTEEL", "auto", "order_win",
        "Reliance Industries Limited has received an order worth Rs 820 crore from Tata Steel Limited for supply of industrial gases.", "2026-11-04", "Rs 820 crore")
    put("IN", "RELIANCE", R, "customer", "Indian Railways", None, "text", "order_win",
        "Reliance Industries Limited has received a Letter of Award from Indian Railways for supply of high speed diesel.", "2026-10-28")
    put("IN", "RELIANCE", R, "customer", "Tata", None, "review", "order_win",
        "Reliance Industries Limited has received a work order from Tata for polymer supplies worth Rs 64 crore.", "2026-10-15", "Rs 64 crore",
        cands=[{"symbol": "TATASTEEL", "name": "Tata Steel"}, {"symbol": "TATAPOWER", "name": "Tata Power Company"}, {"symbol": "TCS", "name": "Tata Consultancy Services"}])
    put("IN", "RELIANCE", R, "customer", "Ministry of Defence (MoD)", None, "text", "order_win",
        "Reliance Industries Limited has signed a contract with the Ministry of Defence (MoD) for supply of aviation fuel.", "2026-09-30")
    put("IN", "RELIANCE", R, "customer", "Saregama India Limited", "SAREGAMA", "auto", "order_win",
        "Reliance Industries Limited has received an order from Saregama India Limited for digital distribution services.", "2026-09-12")
    put("IN", "TCS", "Tata Consultancy Services Limited", "customer", "Reliance Industries Limited", "RELIANCE", "auto", "order_win",
        "Tata Consultancy Services Limited has received an order from Reliance Industries Limited for a cloud migration programme.", "2026-08-20")
    put("US", "AAPL", "Apple Inc.", "supplier", "Taiwan Semiconductor Manufacturing Company Limited", "TSM", "auto", "supplier_named",
        "We rely on Taiwan Semiconductor Manufacturing Company Limited to manufacture our processors.", "2026-10-31")


def deep_reads():
    """RELIANCE's deep dive with its document read and management report card already made (the model's replies, made up), so the
    page's Business model, measures, plans and report-card tables are drawn full: a mix of targets met, missed, not due and
    ones the numbers can't settle (a segment, no year named, a plan), in the shapes the model returns them (UI-CO item 7)."""
    from app import deepdive, report_card as rc
    calls = {f"S{i}": {"title": "Earnings call transcript", "at": at, "url": f"https://nsearchives.nseindia.com/call{i}.pdf", "kind": "transcript"}
             for i, at in enumerate(("2024-05-30T18:10", "2025-02-17T18:10", "2025-08-12T18:10", "2025-11-14T18:10", "2026-05-20T18:10"), 1)}

    def g(src, metric, low, high, period, what, quote, unit="%", **more):
        return {"metric": metric, "low": low, "high": high, "unit": unit, "period": period, "what": what, "quote": quote, "source": src, **more}
    items = [
        g("S1", "revenue_growth", 10, 20, "FY25", "Double-digit revenue growth", "we continue to grow by double digit, and expect 10% to 20% growth"),
        g("S1", "margin", 17, None, "FY25", "EBITDA margin of about 17%", "we expect EBITDA margin of about 17% for the year"),
        g("S2", "margin", 5, None, "FY26", "Gross margins", "normally we give an outlook of around 5% margins", scope="company"),
        g("S3", "revenue_growth", 8, 10, "FY26", "Revenue growth of 8 to 10%", "we expect revenue growth of 8% to 10% in FY26"),
        g("S3", "profit_growth", 0.1, None, "FY27", "Profit growth of 10%", "we will target 10% profit growth next year"),
        g("S4", "revenue_growth", 0.2, None, "FY27", "CAGR of 20%", "our CAGR has been 20% for last 20 years"),
        g("S4", "margin", 1.5, None, None, "PAT margin of 1.5%", "1.5% is a safer PAT margin which can be considered for the long run"),
        g("S4", "revenue_growth", 0.3, 0.5, None, "30-50% growth in the retail business", "we expect 30% to 50% growth on a year-on-year basis in our retail business", segment="retail"),
        g("S4", "other", 15, None, "FY26", "ROE target", "we have always envisioned reaching a 15% ROE", metric_note="x"),
        g("S5", "margin", 17, 18, "FY27", "EBITDA margin of 17-18%", "we plan on improving our margin to 17% or 18% in FY27"),
        g("S5", "other", None, None, "FY27", "Start the new energy plant", "we will start the first phase of the new energy plant"),
        g("S5", "other", 3, 4, None, "Digital business growth", "growth in digital would be at least 3x or 4x of our overall growth", unit=""),
        g("S5", "profit_growth", 12, None, "FY27", "Profit growth of 12%", "are we expecting 12% growth in profit next year?"),
    ]
    for it in items:
        it.pop("metric_note", None)
    out = rc.clean({"guidance": items}, calls)
    rc.store("RELIANCE", {"guidance": out, "problems": [], "years": 2,
                          "read": [{"kind": c["kind"], "at": c["at"], "title": c["title"]} for c in calls.values()]})
    src = {"title": "Investor presentation", "at": "2026-08-30T18:10", "url": "https://nsearchives.nseindia.com/p.pdf", "kind": "presentation"}
    deepdive.store("RELIANCE", {
        "problems": [], "read": [{"kind": "presentation", "at": "2026-08-30T18:10", "title": "Investor Presentation"},
                                 {"kind": "transcript", "at": "2026-09-03T18:10", "title": "Earnings call"},
                                 {"kind": "transcript", "at": "2026-05-20T18:10", "title": "Earnings call"},
                                 {"kind": "presentation", "at": "2026-05-12T18:10", "title": "Investor Presentation"},
                                 {"kind": "transcript", "at": "2026-02-09T18:10", "title": "Earnings call"},
                                 {"kind": "presentation", "at": "2026-02-02T18:10", "title": "Investor Presentation"},
                                 {"kind": "transcript", "at": "2025-11-14T18:10", "title": "Earnings call"},
                                 {"kind": "presentation", "at": "2025-11-08T18:10", "title": "Investor Presentation"}],
        "business": {"summary": "Reliance runs three large businesses: turning oil into fuels and chemicals, a national retail chain, and a mobile and broadband network, with a growing new-energy arm.",
                     "customers": "Households, small shops and large companies across India, and refiners and traders abroad.",
                     "drivers": ["Refining margins and the volume of crude processed", "Store openings and sales per store in retail", "Subscribers and revenue per user in the network"],
                     "strengths": ["Three businesses that earn in different cycles", "The largest retail network in the country"],
                     "risks": ["Fuel margins swing with global prices", "Heavy spending on new energy before it earns"],
                     "segments": [{"name": "Oil to chemicals", "share_pct": 52, "what": "Refining and petrochemicals"}, {"name": "Retail", "share_pct": 26, "what": "Stores, groceries and online"},
                                  {"name": "Digital services", "share_pct": 17, "what": "Mobile and broadband"}, {"name": "New energy", "share_pct": None, "what": "Solar, batteries and hydrogen"}],
                     "measures": [{"name": "Average revenue per user", "value": "₹206", "period": "Q1 FY27", "change": "+8% on a year ago", "quote": "ARPU was Rs 206 for the quarter", "source": src},
                                  {"name": "Stores open", "value": "19,800", "period": "Q1 FY27", "change": None, "quote": "we operate 19,800 stores", "source": src}],
                     "industry": "Conglomerate", "sources": [src]},
        "plans": {"capex": [{"what": "New energy gigafactories", "amount": "₹75,000 crore", "size": None, "timeline": "by FY28", "status": "under way",
                             "quote": "we will invest Rs 75,000 crore across the gigafactories by FY28", "source": src}],
                  "outlook": [{"statement": "Retail store additions to continue at the same pace", "quote": "we will keep adding stores at the same pace", "source": src}], "sources": [src]}})


def live_breadth(mp, sizes):
    """The market is open for the whole run, with today's points stored for two groups (a third has none, so the page shows
    what it says when live prices aren't there). The job stays off, so the stored points stay as they are."""
    import json
    from datetime import datetime
    from zoneinfo import ZoneInfo
    from app import breadth_live as BL, db
    mp.setattr(BL, "is_open", lambda region, now: region == "IN")
    mp.setattr(BL, "STALE_AFTER", 10**9)
    mp.setattr(main.breadth_live_job, "start", lambda: None)
    from tests import fake_prices as P
    # The points run up to the market's last trade (now while it is open, else the latest close), never past it: a card never
    # claims "live as of" a time still to come. The card is asked at that same moment, so the run's day is the points' day
    # whatever the clock says. A quarter hour at a time from the open, the last six; before 09:45 the day has too few, so
    # the card shows the session before.
    now = P.session_clock(None, "IN").astimezone(ZoneInfo("Asia/Kolkata"))
    if now.strftime("%H:%M") < "09:45":
        now = P.last_close("IN").astimezone(ZoneInfo("Asia/Kolkata"))
    day = now.date().isoformat()
    marks = [f"{9 + (15 + 15 * k) // 60:02d}:{(15 + 15 * k) % 60:02d}" for k in range(26)]
    times = [t for t in marks if t <= now.strftime("%H:%M")][-6:]
    asked_at = now.astimezone(ZoneInfo("UTC"))
    ask = BL.view
    mp.setattr(BL, "view", lambda group, now=None, ready=True: ask(group, now or asked_at, ready))
    # each group's index at each time, from the demo world's price table (NIFTY 500 below NIFTY 50, moving with it)
    level = {g: [P.price(name, now.replace(hour=int(t[:2]), minute=int(t[3:]), second=0, microsecond=0)) for t in times]
             for g, name in (("nifty500", "NIFTY 500"), ("nifty50", "NIFTY 50"))}
    for g in ("nifty500", "nifty50"):
        n = sizes[g]            # the live counts are out of the same stocks the last close counts: never more rose and fell than there are
        pts = []
        for i, t in enumerate(times):
            adv, dec = round(n * (0.55 + 0.04 * i)), round(n * (0.38 - 0.04 * i))
            pts.append([t, adv, dec, n - adv - dec, round(n * (0.52 + 0.01 * i)), n, round(n * (0.47 + 0.0125 * i)), n, round(n * (0.40 + 0.005 * i)), n,
                        level[g][i]])
        db.set_setting(BL.LIVE_KEY + g, json.dumps({"day": day, "fields": list(BL.FIELDS), "points": pts}))


def theme_pages(mp):
    """The stored public pages of the companies in the demo theme (tests/fake_theme.py), built from the fake sources as a page view would
    build them, so the theme page's deep dive (e2e/themes.spec.ts) has the stored figures it reads."""
    from app import stock_pages
    mp.setattr(main.stock_page_store, "per_minute", 10**6)       # a page is built at most a few a minute; the demo's seven are built at once
    from app.intel import routes as research_routes
    from tests import fake_theme
    index_rows = research_routes.index_rows                     # the theme's base reads the companies' basic industry (THEMES)
    mp.setattr(research_routes, "index_rows", lambda region: fake_theme.with_industries(index_rows(region)) if region == "IN" else index_rows(region))
    for sym in ("COALINDIA", "VEDL", "TATASTEEL", "JSWSTEEL", "SAIL", "NTPC", "ONGC"):
        hit = stock_pages.find("IN", sym)
        if hit:
            main.stock_page_store.get("IN", hit[0], hit[1])
    if hit := stock_pages.find("US", "AAPL"):                    # the US demo theme's one company
        main.stock_page_store.get("US", hit[0], hit[1])


def doc_search_world():
    """The filings search's index (doc_store.py) over made-up documents, on the in-memory store (tests/fake_doc_store.py): transcripts
    and presentations of a few Indian companies over two years (one read from a scan, one with markup in its text), and US annual
    reports and earnings releases, for e2e/doc-search.spec.ts. Every passage is invented for the tests."""
    from datetime import date, timedelta
    from app import doc_store
    from tests.fake_doc_store import MemoryDocStore
    s = MemoryDocStore()
    today = date.fromisoformat(str(AT)[:10]) if AT else date.today()
    nse = "https://nsearchives.nseindia.com/corporate/"
    filler = " ".join(f"Management walked through the {w} segment's volumes, costs and the plan for the next quarters." for w in
                      ("first", "second", "third", "fourth", "fifth", "sixth"))
    docs = [
        ("IN", "RELIANCE", "Reliance Industries Ltd", "Energy", "transcript", 20, "Transcript of the earnings call for Q2 FY27",
         [(3, "Our order book in the new energy business stands at Rs 18,400 crore, and capacity utilisation at the refinery was 94 percent. " + filler),
          (7, "On capex, we expect to spend about Rs 1.3 lakh crore this year across the businesses. " + filler)]),
        ("IN", "RELIANCE", "Reliance Industries Ltd", "Energy", "presentation", 22, "Investor presentation Q2 FY27",
         [(12, "Capacity utilisation across the petrochemical plants averaged 88 percent in the quarter. " + filler)]),
        ("IN", "RELIANCE", "Reliance Industries Ltd", "Energy", "transcript", 480, "Transcript of the earnings call for Q2 FY26",
         [(4, "The order book for the solar giga factory stood at Rs 9,000 crore a year ago. " + filler)]),
        ("IN", "TCS", "Tata Consultancy Services Ltd", "Information Technology", "transcript", 15, "Transcript of the earnings call for Q2 FY27",
         [(5, "Our order book, the total contract value, was $10 billion this quarter, and attrition fell to 13 percent. " + filler)]),
        ("IN", "INFY", "Infosys Ltd", "Information Technology", "presentation", 30, "Investor presentation Q2 FY27",
         [(9, "<script>alert('x')</script> Large deal wins took the order book to $3.1 billion; utilisation was 85 percent. " + filler)]),
        ("IN", "HDFCBANK", "HDFC Bank Ltd", "Financial Services", "transcript", 40, "Transcript of the earnings call for Q2 FY27",
         [(None, "Read from a scan: the loan book grew 9 percent and the order of priorities stays deposits first, then loans. " + filler)]),
        ("US", "AAPL", "Apple Inc.", "Technology", "annual_report", 35, "Annual report (10-K)",
         [(None, "We depend on component suppliers in Asia; supply constraints and tariffs could raise costs and affect our order book of devices. " + filler)]),
        ("US", "NVDA", "NVIDIA Corp", "Technology", "earnings_release", 25, "Earnings release (8-K)",
         [(None, "Data center revenue was a record, driven by demand for accelerated computing; our order book of systems keeps growing. " + filler)]),
    ]
    for n, (region, sym, name, sector, kind, ago, title, chunks) in enumerate(docs):
        sec = region == "US"
        url = (f"https://www.sec.gov/Archives/edgar/data/{1000 + n}/000100026{n}/doc{n}.htm" if sec else f"{nse}{sym}_{n}.pdf")
        s.save({"url": url, "link": url, "host": "www.sec.gov" if sec else "nsearchives.nseindia.com", "region": region, "symbol": sym,
                "company": name, "sector": sector, "kind": kind, "title": title, "filed_at": (today - timedelta(days=ago)).isoformat(),
                "pages": None if sec or chunks[0][0] is None else 20, "ocr": sym == "HDFCBANK"}, chunks)
    doc_store.use(s)


def library_seeds():
    """StratLab's own strategies in the library, run on small stand-ins for the standard groups (the fake market's prices)."""
    from app import library_seed, universes
    keep, days = universes.PRESETS, dict(library_seed.DAYS)
    try:
        universes.PRESETS = {m: [{**p, "symbols": p["symbols"][:5]} for p in ps] for m, ps in keep.items()}
        library_seed.DAYS.update({"1d": 600, "15m": 30})
        library_seed.seed(main.markets, gap=0)
    finally:
        universes.PRESETS = keep
        library_seed.DAYS.update(days)


def blog_posts():
    """The public blog (e2e/blog.spec.ts): the last three trading days' Market Briefs of each market saved as posts, from the fake
    world's own closes, and the research posts written from what it holds (the library's samples, the IPO tracker, the index history)."""
    from datetime import date, timedelta
    from app import blog, blog_research
    from app.data.calendar import is_trading_day
    from app.newsletter import job
    for region in ("IN", "US"):
        day, got, start = date.today(), 0, date.today()
        while got < 3:
            if is_trading_day(region, day):
                issue = job.build_market(region, day, False, store=False)
                # a day the fake world has no close for yet (today, before its market shuts: from midnight UTC until India's
                # close) makes a brief with no index figures; the briefs are the last three days that closed (e2e/fix2.spec.ts
                # failed in those hours on a brief with no Indices table)
                if issue and not issue.get("indices") and (start - day).days < 10:
                    day -= timedelta(days=1)
                    continue
                if issue:
                    blog.save_brief(issue)
                    if got == 0:
                        job.save(issue)              # the newest one is also an issue the Briefs page lists and can make a PDF of (e2e/fix2.spec.ts)
                got += 1
            day -= timedelta(days=1)
    print("blog:", blog_research.generate(builders=blog_research.source_posts()))
    # blog2: the theme posts committed with the code (app/blog_themes), stored and published as a release stores them (e2e/blog.spec.ts)
    from pathlib import Path
    kept, blog_research.SEED_DIR = blog_research.SEED_DIR, Path(blog_research.__file__).with_name("blog_themes")
    try:
        print("blog theme posts:", blog_research.seed_theme_posts())
    finally:
        blog_research.SEED_DIR = kept


def brief_pictures():
    """Release 241 (e2e/brief241.spec.ts): the newest India brief has the market's figures a brief keeps for its pictures (made up: the fake world has a score
    of companies, not five hundred), with twenty-odd industries so the picture shows both ends; and the owner has a My stocks brief."""
    import json
    from datetime import date
    from app import db, email_previews
    from app.newsletter import job
    issue = job.last_issue("market", "IN")
    if issue:
        made = email_previews._sample_pictures("IN", date.fromisoformat(issue["day"]), False, {"st_s2": [], "stage2": []})
        made["market"]["industries"] = [[f"Industry {i + 1}", round(1.4 - 0.13 * i, 2), 9 + i % 20] for i in range(22)]
        issue["pics"] = {**made, **{k: v for k, v in (issue.get("pics") or {}).items() if k != "market"}}
        db.set_setting(job._key(*job.parse_id(issue["id"])), json.dumps(issue))
    real, email_previews._issue = email_previews._issue, lambda facts: job.save({**real(facts), "id": f"my_stocks.u-admin.{facts['day']}", "sample": False}) and real(facts)
    try:
        email_previews._my_stocks()
    finally:
        email_previews._issue = real


def invite_rewards():
    """The owner invited friends: one became active (a free month each), and a link with too many sign-ups in a day
    left two rewards waiting for review in Admin (one for the desktop run to reject, one for the phone run to
    approve). This year so far: two friends' use earned the owner a month each (3 and 4), a third became active after
    that and waits to subscribe (5), and a fourth subscribed (6): "Use: 2 of 2 · Subscribed: 1 of 2 · Extra: 0 weeks".
    Dated from today, so the rolling year always holds them."""
    import json
    from datetime import datetime, timedelta, timezone
    from app import db, plans
    now = datetime.now(timezone.utc)
    at, on = (now - timedelta(days=3)).isoformat(timespec="seconds"), (now - timedelta(days=1)).isoformat(timespec="seconds")
    joined = [{"id": f"u-load-{i}", "at": at} for i in range(1, 7)]
    db.set_setting("ref:joined:u-admin", json.dumps(joined))
    given = {"by": "u-admin", "at": at, "status": "given", "signups_that_day": 3,
             "referrer_months": 1, "newcomer_months": 1, "given_at": on, "kind": "use", "referrer_at": on}
    db.set_setting("reward:u-load-3", json.dumps(given))
    db.set_setting("reward:u-load-4", json.dumps(given))
    db.set_setting("reward:u-load-5", json.dumps({**given, "referrer_months": 0, "kind": None, "referrer_at": None,
                                                  "referrer_pending": True}))
    db.set_setting("reward:u-load-6", json.dumps({**given, "status": "waiting", "newcomer_months": 0, "given_at": None,
                                                  "kind": "payment", "paid_at": on, "payment_id": "pay_fixture6"}))
    for i in (1, 2):
        db.set_setting(f"reward:u-load-{i}", json.dumps({**given, "status": "review", "signups_that_day": 6, "kind": None,
                                                        "referrer_months": 0, "newcomer_months": 0, "given_at": None,
                                                        "referrer_at": None}))
    plans.add_free_basic(db.get_profile("u-load-3"), 30)


def breadth(mp):
    """Market breadth for both markets, as the evening runs would have stored it: the NSE indices' lists are the fake
    market's sector stocks, read without the sources' pacing (that only slows the start)."""
    from app import sector_members
    from app.intel.net import RateLimit
    stocks = sorted({s for syms in sector_members.IN.values() for s in syms})
    mp.setattr(main.filings_feed, "index_members", lambda name: stocks[:50] if name == "NIFTY 50" else stocks)
    with pytest.MonkeyPatch.context() as quick:
        quick.setattr(main.kite, "_throttle", lambda: None)
        quick.setattr(main.markets.provider("US").yahoo, "limit", RateLimit(10**7, 10**6))
        quick.setattr(main.breadth_runner, "gap", 0)
        for region in ("IN", "US"):
            main.breadth_runner.run(region)
    mp.setattr(main.breadth_job, "start", lambda: None)      # the stored counts stay as they are for the whole run
    return {"nifty500": len(stocks), "nifty50": min(50, len(stocks))}     # how many stocks each group counts, for the live points


def closing_auction(mp):
    """Today's closing auction, as read just after it ended, and 8 stored days for the history."""
    from datetime import date, timezone
    from app import closing_auction as CA
    from tests import fake_cas
    fake_cas.WIDE = True
    # read just after the latest auction that has ended (today's once it is 15:35, else the trading day before's), so a page
    # opened through the day's continuous trading shows that earlier auction, labelled with its day, never a "final" price
    # from an auction that has not happened yet
    CA.refresh(main.filings_feed, now=fake_cas.last_auction_close().astimezone(timezone.utc))
    fake_cas.seed(date.today())
    mp.setattr(main.closing_auction_job, "start", lambda: None)


def etf_gaps(mp):
    """ETF prices against their NAV: the exchange's ETF list as the job would have read it (from the fake exchange),
    the made-up ETFs' NAVs added to the NAV file, and 30 trading days of stored closes."""
    from datetime import date
    from app import etf_nav
    from tests import fake_etf
    from tests.fake_prices import last_close
    data = fake_etf.navs(last_close("IN").date())          # the NAV of the latest trading day, as the list's date says
    mp.setattr(etf_nav, "navs", lambda: data)
    etf_nav.refresh(main.filings_feed)
    fake_etf.seed_history(date.today())
    fake_etf.seed_long(date.today())               # three years more behind the 30 days, for the range chips (O1)
    mp.setattr(main.etf_job, "start", lambda: None)          # the stored list stays as it is for the whole run


def vix_history(mp):
    """India VIX's last year of daily closes, as the job would have stored them (made up, from the fake exchange)."""
    from datetime import date, timedelta
    from app import vix
    vix.fetch(date.today() - timedelta(days=400), date.today(), main.filings_feed, sleep=lambda s: None, pace=0)
    mp.setattr(main.vix_job, "start", lambda: None)
    mp.setattr(main.mood_job.job, "start", lambda: None)      # no mood read on a clock under the browser tests (LIVE8A-006)


def positioning_history():
    """Derivatives positioning as the evening job would have left it: the exchange's files for about three months (read
    from the fake exchange), and thirty days of recorded NIFTY and BANKNIFTY chains summarised by day."""
    from datetime import date
    from app import db, positioning
    from tests import fake_positioning as fp
    today = date.today()
    days = fp.weekdays_before(today, 30)
    from tests import fake_prices as P            # each day's spot: the index's level then, in the demo world's price table
    fp.record_days(db.add_option_snapshot, "NIFTY", days, spot_of=lambda at: P.price("NIFTY 50", at))
    fp.record_days(db.add_option_snapshot, "BANKNIFTY", days, gap=100, spot_of=lambda at: P.price("NIFTY BANK", at))
    day = positioning.expected_day(positioning.ist_now())
    if day:
        main.positioning_runner.run_day(day)
    main.positioning_runner.backfill(today, step=120, days=100)


def stock_desks_history(mp):
    """The stock desks (futures, lending, margin funding) as the evening job and its archive walk would have left them:
    about two months of the fake exchange's files. The job itself stays off, so the stored days stay as they are."""
    from app import exchange_days, stock_desks
    for d in stock_desks.DESKS:
        stock_desks.runner.catch_up(d)
        stock_desks.runner.backfill(d, exchange_days.ist_now().date(), step=30)
    mp.setattr(stock_desks.job, "start", lambda: None)


def still_jobs():
    """Release 242: Admin says a job whose thread ended has stopped. The jobs this world holds still on purpose (their start does nothing,
    so the stored figures stay as they are) have no thread, and are noted as not started here rather than as stopped."""
    import threading
    from app import job_watch
    noted = job_watch.started

    def started(name, fn, error=None):
        x = job_watch.entry(name)
        if error or not x or not x.thread or any(t.name == x.thread for t in threading.enumerate()):
            noted(name, fn, error)
    job_watch.started = started


def screen_index():
    """The stock screens' index, as the background job would gather it from stored company pages (written straight to
    the index, so the public company pages still build from the fake sources): each company's price, market value and
    ratios are the ones its company page shows (the price table's last close, and its fundamentals page at that price),
    its 52-week range from the same daily prices."""
    import json
    import random
    from datetime import date, timedelta
    from app import db, screens, stock_pages
    from app.intel.company import at_live_price
    from app.intel.screener import summary
    from tests import fake_prices as P
    rng = random.Random(5)
    today = date.today().isoformat()
    names = {"IN": ["RELIANCE", "TCS", "INFY", "HDFCBANK", "ICICIBANK", "ONGC", "ITC", "HINDUNILVR", "TATASTEEL", "JSWSTEEL",
                    "WIPRO", "HCLTECH", "NTPC", "COALINDIA", "SBIN", "AXISBANK", "NESTLEIND", "DABUR", "VEDL", "SAIL"],
             "US": ["AAPL", "MSFT", "XOM", "JPM", "KO", "NUE"]}
    for region, syms in names.items():
        rows = []
        for i, sym in enumerate(syms):
            market = "IN" if region == "IN" else "US"
            # the price and the 52-week range are the company page's own, read from the same sources the page reads (the broker's
            # quote and its last 252 daily candles for India), so "vs 52-week high" is that page's price over that page's high
            co = main.research_hub.company(region, sym)
            # ...at the last settled close, as the server's index is made of the stored pages (ov r43: the live price of an open session stood in
            # it as "today's close", so in this world alone the peers' table and the theme's day disagreed with the stored pages')
            day_, quote = stock_pages.last_close(market)[0], co["quote"]
            price = quote["prev_close"] if P.session_clock(None, market).date() > day_ and quote.get("prev_close") else quote["price"]
            f = {"region": region, "symbol": sym, "name": P.name_of(sym) or sym, "industry": [P.sector_of(sym) or "Diversified"],
                 "price": price, "high52": co["range52"]["high"], "low52": co["range52"]["low"], "price_at": day_.isoformat(), "price_basis": "close",
                 "stage": 1 + i % 4, "red_flags": (i % 5 == 0) * 2 if region == "IN" else None, "filings": [],
                 "built_at": f"{today}T12:00:00+00:00"}
            page = main.research_hub.screener.company(sym) if region == "IN" else None
            if page:                 # the company page's own numbers, at the same price
                s = at_live_price(summary(page), price)
                from app import deepdive
                g = deepdive.numbers(page).get("growth") or {}
                f.update(market_cap=s["market_cap_cr"], pe=s["pe"], roe=s["roe"], roce=s["roce"], div_yield=s["div_yield"],
                         net_margin=s["net_margin"], opm=s["opm"], debt_equity=s["debt_equity"],
                         bank=bool(deepdive.numbers(page).get("bank")), growth={"sales_cagr_3y": g.get("sales_cagr_3y")})
            else:                    # US: the market value from the price table ($ million); the ratios made up
                f.update(market_cap=round(P.market_cap(sym, price) / 1e6) if P.market_cap(sym, price) else None,
                         pe=None if i % 7 == 3 else round(rng.uniform(6, 60), 1), roe=round(rng.uniform(-5, 35), 1),
                         roce=round(rng.uniform(0, 40), 1), div_yield=round(rng.uniform(0, 4), 2), net_margin=round(rng.uniform(-5, 30), 1),
                         opm=round(rng.uniform(5, 40), 1), debt_equity=round(rng.uniform(0, 2), 2), bank=False,
                         growth={"sales_cagr_3y": round(rng.uniform(-10, 30), 1)})
            if region == "IN" and page:
                f["q"] = stock_pages.quarter_yoy(s)         # the latest quarter against a year before, for the results calendar
            r = screens.row(region, sym, f)
            if region == "IN":          # a promoter or insider bought on the open market: 10 days ago for every fourth
                r["insider_buy_at"] = (date.today() - timedelta(days=10 if i % 4 == 1 else 200)).isoformat() if i % 2 else None
            rows.append(r)
        rows.sort(key=lambda r: r["name"].lower())
        index = {"region": region, "at": f"{today}T06:00:00+00:00", "rows": rows}
        if region == "IN":          # the stored purchase dates reach back 120 days: the 30 and 90 day windows are covered, 180 and 365 not (RC3M-009)
            index["insider_from"] = (date.today() - timedelta(days=120)).isoformat()
        db.set_setting(screens.INDEX_KEY + region, json.dumps(index))
        # ...and its copy in memory goes, as build_index's store does: a page read before this (fix9b's holdings sectors, read by the
        # owner's holdings import above; the company read's one_cap in the loop) kept the empty index for ten minutes, and the heatmap,
        # the peers and the screens drew no market value (ci60)
        with screens._mem_lock:
            screens._mem.pop(region, None)
        # Release 241: the price changes the Screener filters and draws by, as the daily breadth run stores them (the last close, a day, a week, a month,
        # three months, the year so far, a year, the last day's volume and its 20-day average); one company has no year yet
        from app import heatmap
        have = heatmap.load(region)["stocks"]
        mv = random.Random(241)
        # ...and the daily closes behind them, for a price change over any days a reader types
        from app import closes
        walk, keep = random.Random(2410), closes.Keeper(day_.isoformat())
        for i, r in enumerate(rows):
            level, bars = float(r["price"] or 100), []
            for n in range(closes.KEEP_DAYS if i != 3 else 120):          # one was listed four months ago
                day = day_ - timedelta(days=n)
                if day.weekday() < 5:
                    bars.append({"t": day.isoformat(), "c": round(level, 2)})
                    level /= 1 + walk.gauss(0.0004, 0.017)
            keep.add(r["symbol"], bars)
        held = closes.save(region, keep, day_.isoformat())
        heatmap.save(region, day_.isoformat(), {**{r["symbol"]: [r["price"], round(mv.uniform(-3, 3), 2), round(mv.uniform(-6, 6), 2), round(mv.uniform(-12, 14), 2), round(mv.uniform(-20, 28), 2),
                                                                         round(mv.uniform(-30, 40), 2), None if i == 3 else round(mv.uniform(-35, 70), 2), round(mv.uniform(2e5, 9e6)), 2e6]
                                                         for i, r in enumerate(rows)}, **have}, held=held)


def company_tables_world(mp):
    """Lane c-f2 (e2e/company-tables.spec.ts): the peers read the screens' index plus three more Indian companies the demo world has pages
    for (UltraTech, Ambuja and the made-up Orion Polymers), built the same way, so a Commodities company has six peers and a Free account
    sees three of them and the lock. The screens and every other page keep the index as it is."""
    from app import company_tables, screens
    from app.intel.company import at_live_price
    from app.intel.screener import summary
    from app import deepdive
    from tests import fake_prices as P
    extra = []
    for sym in ("ULTRACEMCO", "AMBUJACEM", "ORIONPOLY"):
        page = main.research_hub.screener.company(sym)
        price = P.last(sym)
        s = at_live_price(summary(page), price)
        g = deepdive.numbers(page).get("growth") or {}
        f = {"region": "IN", "symbol": sym, "name": P.name_of(sym), "industry": [P.sector_of(sym)], "price": price,
             "market_cap": s["market_cap_cr"], "pe": s["pe"], "roe": s["roe"], "roce": s["roce"], "net_margin": s["net_margin"], "opm": s["opm"],
             "debt_equity": s["debt_equity"], "bank": False, "growth": {"sales_cagr_3y": g.get("sales_cagr_3y")}}
        r = screens.row("IN", sym, f)
        if r:
            extra.append(r)

    def index(region):
        ix = screens.load_index(region)
        return {**ix, "rows": (ix.get("rows") or []) + extra} if region == "IN" else ix
    mp.setitem(company_tables._wire, "index", index)


def results_calendar(mp):
    """The results calendar with a day's table to read: the twenty companies of the screens' index spread over this week and next
    (four today), each with earlier results days and a made-up price history that jumps on them, and made-up option prices for
    the F&O stocks, so the table's price, move and implied-move columns have something to show."""
    import random
    import zlib
    from datetime import date, datetime, timedelta
    from app import results as R
    from tests import fake_prices as P
    today = R.local_today("IN")
    first = R.week_of(today)[0]
    last = first + timedelta(days=13)
    # today's four: one of the owner's own stocks (RELIANCE) and three he doesn't hold, so Invest home's "Results today" stays one line long
    syms = ["RELIANCE", "ICICIBANK", "ONGC", "ITC", "TCS", "INFY", "HDFCBANK", "HINDUNILVR", "TATASTEEL", "JSWSTEEL",
            "WIPRO", "HCLTECH", "NTPC", "COALINDIA", "SBIN", "AXISBANK", "NESTLEIND", "DABUR", "VEDL", "SAIL"]
    offsets = [0, 0, 0, 0, 1, 1, 1, 2, 3, 4, 5, 6, 7, 8, 8, 9, 10, 11, 12, 12]
    meetings = []
    # counted from the session the calendar opens on: today on a trading day; on a weekend or a holiday the next one (Monday's),
    # so that day has today's four and not eight (on a Saturday the offsets 0, 1 and 2 all moved to Monday)
    session = P.on_trading_day(today, "IN")
    for k, (sym, off) in enumerate(zip(syms, offsets)):
        d = min(P.on_trading_day(session + timedelta(days=off), "IN"), last)
        days = [(d, "Financial Results/Dividend" if zlib.crc32(sym.encode()) % 4 == 0 else "Financial Results")]
        days += [(P.on_trading_day(today - timedelta(days=75 * n + 10 + k % 5), "IN", back=True), "Financial Results") for n in (1, 2, 3)]      # earlier quarters
        meetings += [{"bm_symbol": sym, "sm_name": P.name_of(sym) or sym, "bm_date": x.strftime("%d-%b-%Y"), "bm_purpose": p,
                      "bm_desc": f"To consider: {p.lower()}", "attachment": "https://nsearchives.nseindia.com/bm.pdf"} for x, p in days]
    original = main.filings_feed.board_meetings

    def board_meetings(frm, to):
        # the exchange's list as the world has it, and these twenty companies' meetings (this fortnight's and three earlier quarters')
        extra = [m for m in meetings if frm.date() <= datetime.strptime(m["bm_date"], "%d-%b-%Y").date() <= to.date()]
        return [m for m in original(frm, to) if m["bm_symbol"] not in syms] + extra

    mp.setattr(main.filings_feed, "board_meetings", board_meetings)
    main.results_job.refresh("IN")
    R.backfill("IN", main.results_job.sources(), today)               # the weekly read of the earlier results days
    main.results_job.refresh("US")

    def history(region, symbol, days):
        rng = random.Random(zlib.crc32(symbol.encode()))
        past = R.load_past(region)["rows"].get(symbol, [])
        px, out = 100.0, []
        for i in range(days, -1, -1):
            d = today - timedelta(days=i)
            if d.weekday() > 4:
                continue
            px *= 1 + rng.uniform(-0.01, 0.01)
            if d.isoformat() in {(date.fromisoformat(x) + timedelta(days=1)).isoformat() for x in past}:
                px *= 1 + rng.choice([-1, 1]) * rng.uniform(0.02, 0.06)           # a move the day after a results day
            out.append({"t": f"{d.isoformat()}T00:00:00+05:30", "c": round(px, 2)})
        return out

    def options(symbol, day):
        k = zlib.crc32(symbol.encode())
        expiry = (date.fromisoformat(day) if day else today) + timedelta(days=21 + k % 7)
        return {"pct": round(1.5 + (k % 40) / 10, 1), "strike": 100 * (1 + k % 30), "expiry": expiry.isoformat(), "straddle": round(50 + k % 90, 2)}

    R.setup(history=history, options=options)
    # the corporate actions calendar: the world's own rows and a dozen more, so a day's table has several rows and each kind of action
    from app import corp_actions as C
    original_actions = main.filings_feed.corporate_actions
    each = [("ICICIBANK", "Interim Dividend - Rs 11 Per Share", 0), ("ONGC", "Interim Dividend - Rs 5 Per Share", 0), ("SBIN", "Dividend - Rs 15.9 Per Share", 1),
            ("HINDUNILVR", "Final Dividend - Rs 24 Per Share", 1), ("COALINDIA", "Interim Dividend - Rs 15.5 Per Share", 1), ("WIPRO", "Bonus 1:1", 2),
            ("NTPC", "Interim Dividend - Rs 3.35 Per Share", 2), ("VEDL", "Face Value Split (Sub-Division) - From Rs 10/- Per Share To Re 1/- Per Share", 3),
            ("SAIL", "Rights 1:5 @ Premium Rs 100/-", 4), ("JSWSTEEL", "Dividend - Rs 3.5 Per Share", 4), ("DABUR", "Interim Dividend - Rs 5 Per Share", -2),
            ("HCLTECH", "Special Dividend - Rs 18 Per Share", 6)]

    def actions(frm, to):
        day = lambda d: P.on_trading_day(today + timedelta(days=d), "IN", back=d <= 0).strftime("%d-%b-%Y")        # noqa: E731
        more = [{"symbol": s, "series": "EQ", "comp": P.name_of(s) or s, "subject": sub, "exDate": day(d), "recDate": day(d), "faceVal": "1",
                 "bcStartDate": "-", "bcEndDate": "-", "isin": "-"} for s, sub, d in each]
        return list(original_actions(frm, to)) + more

    mp.setattr(main.filings_feed, "corporate_actions", actions)
    main.corp_job.refresh("IN")


_closed: dict = {"proc": None}
_closed_lock = threading.Lock()


def closed_world() -> int:
    """The port of the world at the shut-market moment (e2e_clock.CLOSED), started the first time a test asks for it:
    a second server built at that moment, so its calendars, briefs and snapshots are a Sunday's from the start, not a
    Wednesday's looked at later. Only the runs whose tests need it pay for the second build."""
    if AT is not None and AT == e2e_clock.moment("closed"):
        return PORT                                         # this server is the closed world
    with _closed_lock:
        p = _closed["proc"]
        if p is None or p.poll() is not None:
            env = {**os.environ, "E2E_NOW": "closed", "E2E_API_PORT": str(CLOSED_PORT), "E2E_PARENT": str(os.getpid())}
            _closed["proc"] = subprocess.Popen([sys.executable, "-m", "tests.visual_server"], cwd=Path(__file__).parent.parent, env=env)
            atexit.register(_closed["proc"].terminate)
    return CLOSED_PORT


def e2e_routes():
    """Two routes only the browser tests have: the world's time now (the browser's clock is set to it, so a page and
    the API agree to the second) and the shut-market world's address (started on first use)."""
    from datetime import datetime, timezone
    from fastapi import APIRouter
    r = APIRouter()

    @r.get("/e2e/now")
    def e2e_now():
        return {"now": datetime.now(timezone.utc).isoformat(), "fixed": AT is not None}

    @r.post("/e2e/closed")
    def e2e_closed():
        return {"api": f"http://127.0.0.1:{closed_world()}"}

    main.app.include_router(r)


def follow_parent():
    """The closed world goes when the server that started it does (however that one was stopped)."""
    parent = int(os.environ.get("E2E_PARENT") or 0)
    if not parent:
        return

    def watch():
        while os.getppid() == parent:
            time.sleep(2)
        os._exit(0)
    threading.Thread(target=watch, daemon=True).start()


if __name__ == "__main__":
    follow_parent()
    build()
    e2e_routes()
    still_jobs()
    # idle connections kept well past uvicorn's 5 s: a test's request client reusing one just as the server closed it got
    # "read ECONNRESET" mid-test (the price chart's drawings check, PR 292)
    uvicorn.run(main.app, host="127.0.0.1", port=PORT, log_level="warning", timeout_keep_alive=120)
