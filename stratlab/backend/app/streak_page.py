"""/streak-alternative (Release 235; the owner, 25 Dec 2026, on the draft put to them: "Do both"): the page for people who tested strategies on Zerodha's
Streak, which closed on 10 December 2026. It says what StratLab does and doesn't do of what Streak did, how to rebuild a rule, and names other tools for the
parts StratLab leaves out. The limits come from plans.py and from the code that sets them (how far back each candle size goes, the shares a scan reads, the
averages an alert watches), so the page can't promise what the product no longer gives (Release 236: a trader who had used Streak found four lines that said
more than it does).

The facts about Streak and the other tools were read on 25 Dec 2026: Streak's closing (its own notice, on Zerodha's forum and Tradetron's page), AlgoTest and
Tradetron (their own pages say they run strategies through Zerodha). Change site_pages.DRAWN's date when the words change."""
import html as _html

from fastapi import APIRouter

from . import formula_screen, plans, scan, stock_alerts, stock_pages, universes
from .config import settings
from .data import KITE_MAX_DAYS
from .titles import page_title

router = APIRouter()
PATH = "/streak-alternative"
TITLE = "Streak closed: where to test your strategy now"
DESC = ("Zerodha's Streak closed on 10 December 2026. Rebuild your rules in plain words, test them on past prices after costs, and see what StratLab "
        "does and doesn't do.")

STYLE = ("<style>.sa-t{width:100%;margin:0;border-collapse:collapse}.sa-t th,.sa-t td{white-space:normal;text-align:left;vertical-align:top;padding:12px 10px 12px 0;"
         "border-top:1px solid var(--line);font-size:15px;line-height:1.5}.sa-t thead th{border-top:0;padding-top:0;font-size:13px;font-weight:500;color:var(--muted)}"
         ".sa-t tbody th{font-weight:500;width:30%}.sa-t td:nth-child(2){width:70px}.sa-t tbody tr:last-child>*{border-bottom:0}"
         ".sa-yes b{color:var(--sa-yes)}.sa-no b{color:var(--sa-no)}.sa-partly b{color:var(--sa-partly)}"
         ":root{--sa-yes:#1c6b45;--sa-no:#a3391f;--sa-partly:#7a5a00}@media(prefers-color-scheme:dark){:root{--sa-yes:#7fcfa4;--sa-no:#f09a83;--sa-partly:#e0bd62}}"
         ".sa-s{margin:0;padding-left:20px}.sa-s li{margin:0 0 10px}.sa-q details{border-top:1px solid var(--line)}.sa-q details:first-of-type{border-top:0}"
         ".sa-q summary{padding:13px 0;font-weight:500;cursor:pointer}.sa-q details p{margin:0 0 14px;max-width:68ch}"
         "@media(max-width:640px){.sa-t thead{display:none}.sa-t tr{display:grid;grid-template-columns:1fr auto;border-top:1px solid var(--line);padding:12px 0}"
         ".sa-t th,.sa-t td{border:0;padding:0;width:auto!important}.sa-t td:last-child{grid-column:1/-1;margin-top:4px}}</style>")


def _span(days: int) -> str:
    """3650 -> "10 years", 365 -> "1 year", 120 -> "120 days"."""
    n, unit = (days // 365, "year") if days >= 365 else (days, "day")
    return f"{n} {unit}{'' if n == 1 else 's'}"


def _listed(xs) -> str:
    xs = [str(x) for x in xs]
    return xs[0] if len(xs) == 1 else f"{', '.join(xs[:-1])} or {xs[-1]}"


def _own_rules_groups() -> str:
    """Where a person's own chart rules run: their watchlist, or a ready-made group a scan reads whole (main.run_scan keeps the bigger ones for the
    ready-made scans)."""
    big = max((g for g in universes.presets("IN") if g["count"] <= scan.MAX), key=lambda g: g["count"])
    return f"your watchlist, up to {scan.MAX} shares, or a ready-made group as big as the {big['name'].removesuffix(' stocks')}"


def _screen_indicators() -> list[str]:
    """The chart indicators a saved screen's formula can use, in its own words (formula_screen's field list)."""
    return [formula_screen.FUNCS["rsi"][0], "moving averages", formula_screen.INDICATORS["supertrend"][0]]


def rows() -> list[tuple[str, str, str]]:
    """(what Streak was used for, whether StratLab does it, how)."""
    free = plans.PLANS["free"]
    return [
        ("Test buy and sell rules on a share", "Yes", "Type the idea in plain words, or build it from indicators. After brokerage, taxes and slippage. Indian "
         f"prices go back {_span(KITE_MAX_DAYS['1d'])} on daily candles, {_span(KITE_MAX_DAYS['1h'])} on 1-hour, {_span(KITE_MAX_DAYS['15m'])} on 15-minute and "
         f"{_span(KITE_MAX_DAYS['5m'])} on 5-minute. Free: {free['backtests_per_month']} tests a month."),
        ("See if the result was luck", "Yes", "Every test ends in a verdict. It checks years the rule hasn't seen, a bad run of luck and "
         "enough trades. On a single share it also tries nearby settings."),
        ("Trade the rules on paper", "Yes", f"Live prices, fake money. Free: one session for {free['live_trial_days']} trading days. "
         "Paper options are same-day only: every trade opens and closes on one market day."),
        ("Scan for shares", "Partly", "Screen Indian and US shares by reported figures and daily indicators. "
         f"Your own chart rules need {plans.PLANS[plans.FEATURE_PLAN['scans']]['name']}, and run on {_own_rules_groups()}. Scans read daily candles, not 5-minute ones."),
        ("Get an alert", "Partly", f"When a share crosses a price, its {_listed(stock_alerts.MA_PERIODS)}-day average or an RSI ({stock_alerts.RSI_PERIOD}) level. "
         f"Or when the buy or sell rules of your own notebook are met at a day's close, on daily candles; it doesn't watch them during the day. On {plans.PLANS[plans.FEATURE_PLAN['formula_alerts']]['name']}, a saved screen can also message you after the "
         f"close when a new company matches; it can use {_listed(_screen_indicators())}. Free: {free['stock_alerts']} at a time."),
        ("Place the order", "No", "StratLab never places a real order. You place it yourself with your broker."),
        ("Work inside Kite", "No", "StratLab is its own website and isn't part of Zerodha."),
    ]


FAQ = [
    ("Can I bring my Streak strategies over?", "Not with one click, here or on any tool we know of. If you have a screenshot or notes, type the rules in plain words and "
     "StratLab sets up the test. It also reads TradingView Pine Script and Python. It lists anything it couldn't carry over."),
    ("I didn't save my rules. What now?", "Your Zerodha tradebook still shows when you bought and sold. Write the rule as you remember it, test it over the same dates, and "
     "compare the first few trades."),
    ("Why don't my results match Streak's?", "Check the candle size, whether a trade fills at the close or the next open, and whether the rule says “is above” or “crosses "
     "above”. Costs differ too: StratLab takes brokerage, taxes and slippage off every trade."),
    ("Can I test options?", "Yes, on Pro, at each day's closing prices. It doesn't test options during the day. Paper trading options is same-day only."),
    ("Is StratLab part of Zerodha or Streak?", "No, it's a separate product. Your Zerodha account isn't affected by Streak closing."),
]


def page_html() -> str:
    e, site = _html.escape, settings.PUBLIC_SITE_URL
    ld = stock_pages._ld({"@context": "https://schema.org", "@type": "FAQPage",
                          "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in FAQ]})
    head = stock_pages._head(page_title(TITLE), DESC, site + PATH, extra=ld + STYLE, og_type="article")
    table = "".join(f'<tr><th scope="row">{e(a)}</th><td class="sa-{b.lower()}"><b>{b}</b></td><td>{e(c)}</td></tr>' for a, b, c in rows())
    faq = "".join(f"<details><summary>{e(q)}</summary><p>{e(a)}</p></details>" for q, a in FAQ)
    other = lambda url, name: f'<a class="link" href="{url}" rel="nofollow noopener">{name}</a>'      # noqa: E731
    body = ('<h1>Streak closed. Test your strategy here.</h1>'
            "<p class=\"muted\">Streak, the strategy tool inside Zerodha's Kite, shut on 10 December 2026, and its saved strategies went with it. StratLab does the testing "
            "part: write your rule in plain words and see what it would have done on past prices, after costs.</p>"
            f'<div class="ctas"><a class="btn" href="{e(site)}/?from=streak#try">Try a test, no sign-up</a><a class="btn ghost" href="{e(site)}/pricing">See the plans</a></div>'
            "<section class=\"card\"><h2>What moves over, and what doesn't</h2><table class=\"sa-t\"><thead><tr><th>What you used Streak for</th><th>Here</th><th>How it works</th></tr>"
            f"</thead><tbody>{table}</tbody></table></section>"
            '<section class="card"><h2>Rebuild a strategy in three steps</h2><ol class="sa-s">'
            "<li><b>Write the rule.</b> For example: “Buy TCS when the 20-day average crosses above the 50-day. Sell when it crosses back, or at a 5% loss.”</li>"
            "<li><b>Check it.</b> StratLab shows the rule it understood. Tap any word to change it, then run the test.</li>"
            "<li><b>Read the verdict.</b> Good or bad, it says so, and shows every trade.</li></ol></section>"
            f'<section class="card"><h2>If you need something else</h2><p>To have orders placed for you, {other("https://algotest.in/", "AlgoTest")} and '
            f'{other("https://tradetron.tech/", "Tradetron")} say they connect to Zerodha. For scans of the whole market, look at {other("https://chartink.com/", "Chartink")}. '
            "We earn nothing from these links and haven't tested the tools ourselves.</p></section>"
            f'<section class="card sa-q"><h2>Questions</h2>{faq}</section>'
            "<p class=\"note\">StratLab gives facts for research, not investment advice. Past results don't predict future returns. Streak, Zerodha and Kite are their owners' "
            "names; StratLab isn't part of or approved by them.</p>")
    return stock_pages._page(head, None, body, src="streak")


@router.get(PATH)
def streak_page():
    from fastapi.responses import HTMLResponse
    return HTMLResponse(page_html(), headers={"Cache-Control": "public, max-age=300, s-maxage=21600, stale-while-revalidate=86400"})
