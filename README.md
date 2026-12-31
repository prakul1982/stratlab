<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/logo-dark.png">
  <img alt="StratLab" src="docs/images/logo-light.png" width="340">
</picture>

**Test it, research it, track it.**

Honest strategy backtests and paper trading in ten markets, company research for Indian (NSE and BSE) and US companies,
and your holdings, funds, net worth and tax. Facts, never tips.

### [stratlab.studio](https://stratlab.studio)

![Python 3.11](https://img.shields.io/badge/python-3.11-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![Supabase](https://img.shields.io/badge/Supabase-3FCF8E?logo=supabase&logoColor=white)
![React](https://img.shields.io/badge/React_19-20232A?logo=react&logoColor=61DAFB)
![TypeScript](https://img.shields.io/badge/TypeScript-3178C6?logo=typescript&logoColor=white)
![Vite](https://img.shields.io/badge/Vite-646CFF?logo=vite&logoColor=white)
![License: proprietary](https://img.shields.io/badge/license-proprietary-555)

</div>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/landing-dark.png">
  <img alt="The landing page: what StratLab does, with an example idea, the rules it reads from it, and its verdict" src="docs/screenshots/landing-light.png">
</picture>

## What it is

One place to find out whether a trading idea has a real edge before any money is at risk, to understand a listed company
or a whole industry, and to keep track of what you own and what it means at tax time. It has four spaces: **My space**
(your day), **Trade** (the strategy lab), **Invest** (research) and **Money** (your own finances).

- **Facts, not advice.** Every number comes from reported results, exchange filings, a company's own documents, prices or
  your own files. StratLab never says buy, sell or hold, gives no price targets, ratings or quality scores, and never
  ranks stocks or funds.
- **Honest backtests.** Every test ends in a plain verdict backed by four checks: unseen data, nearby settings, bad-luck
  drawdown and enough trades.
- **Paper trading.** StratLab never places a real order and files no tax return.
- **A picture first, every figure under it.** Each page opens on a drawing of its answer; the tables, the workings and
  how each figure is made are one press away.

## Features

Everything StratLab does, with where each thing lives in the app, is in **[docs/FEATURES.md](docs/FEATURES.md)**. In short:

### My space

Your net worth, today's move, paper sessions, watchlist and the dates ahead, on one page you arrange yourself, with a brief
after each market's close, alerts by phone, Telegram or email, and one calendar for results, dividends, IPOs, tax and your own
dates.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/my-space-dark.png">
  <img alt="My space: the day's figures, the watchlist and what is coming up" src="docs/screenshots/my-space-light.png">
</picture>

### Trade: the strategy lab

- **Say an idea in plain words** and get rules you can change word by word; or bring one from Pine Script, Python,
  MetaTrader, AmiBroker or a config file.
- **Test it on years of prices with real costs**, in ten markets: a stock, an index, a future, a coin, a currency pair or a
  whole group with one pot of capital. Walk-forward and similar-stocks tests show if it was luck.
- **Paper trade it on live prices**, or move a paper session from your own TradingView or Chartink alerts.
- **Options:** structures of up to eight legs with charges, breakevens, Greeks and what-if, a backtest on the exchanges'
  end-of-day files, and paper sessions at the real bid and ask.
- **The F&O desk:** who holds index futures and options, stock futures and rollover, contract changes, margin funding and
  the closing auction. A trade journal, chart replay and a library of tested strategies, good and bad results alike.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/trade-home-dark.png">
  <img alt="The Trade home: the next step, the tools and the day's market strip" src="docs/screenshots/trade-home-light.png">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/verdict-dark.png">
  <img alt="A verdict: the result against buy and hold after costs, with the four honesty checks" src="docs/screenshots/verdict-light.png">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/options-builder-dark.png">
  <img alt="The options builder: the structure, its charges and breakevens, and the payoff" src="docs/screenshots/options-builder-light.png">
</picture>

### Invest: research

- **Company pages** for every listed Indian company and US company: price, ten years of numbers, owners, filings with red
  flags, a full analysis read from the company's own documents, and a valuation you work out yourself.
- **Themes:** name an industry and see every listed company in it, placed in the part of the value chain it earns from, with
  each part's revenue, margins and returns.
- **Decks and workbooks:** a company, a theme, a comparison or an industry guide as PowerPoint or PDF, and an Excel model
  with live formulas. A deck is offered only once it passes every check on its own figures.
- **The market:** mood, heatmap, breadth, sector rotation, movers, flows, results and earnings calls, corporate actions,
  IPOs, ETF gaps, lending fees and a screener, for India and the US.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/invest-home-dark.png">
  <img alt="The Invest home: every company of the index by its day's move, with the indices and the dates ahead" src="docs/screenshots/invest-home-light.png">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/company-dark.png">
  <img alt="A company page: the price and what the company does, its key figures and its chart" src="docs/screenshots/company-light.png">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/theme-dark.png">
  <img alt="A theme: its companies by the part of the value chain they earn from, sized by market value" src="docs/screenshots/theme-light.png">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/heatmap-dark.png">
  <img alt="The heatmap: every company of an index, sized by market value and coloured by its move" src="docs/screenshots/heatmap-light.png">
</picture>

### Money: what you own

- **Holdings, funds and net worth** from the files your broker and fund house already send, with an X-ray of what you really
  own across both, returns beside the index's on the same dates, and loans, deposits, gold, PF and insurance beside them.
- **Tax:** capital gains matched first in, first out, dividends with TDS, advance tax, the long-term exemption lot by lot,
  F&O and US stocks, and a year laid out like the ITR schedules for your CA. Each is an estimate that says what it assumes.
- **Test a SIP**, today's official rates after tax, and one calendar for due dates, maturities and premiums.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/money-home-dark.png">
  <img alt="The Money home: what you own, this year's tax and the dates ahead" src="docs/screenshots/money-home-light.png">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/holdings-dark.png">
  <img alt="My holdings: what they are worth against the money put in" src="docs/screenshots/holdings-light.png">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/net-worth-dark.png">
  <img alt="Net worth: what is owned, what is owed and how each value is worked out" src="docs/screenshots/net-worth-light.png">
</picture>

StratLab also plugs into Claude or ChatGPT with a key you can revoke ([docs/AI_ASSISTANT.md](docs/AI_ASSISTANT.md)), and every
page is also made for a phone.

<sub>The pictures use made-up sample data, not real market data or anyone's money;
`stratlab/frontend/scripts/docs-shots.spec.ts` takes them again.</sub>

## Plans

Limits live in [`plans.py`](stratlab/backend/app/plans.py) and are enforced on the server. The website's copy of them,
[`frontend/src/lib/plans.ts`](stratlab/frontend/src/lib/plans.ts), is checked against it by
`backend/tests/test_plan_copy.py` (prices, limits, and each paid feature named on the card of the plan that adds it),
and the landing page's e2e test checks the plans it shows against the server's.

| | Free | Basic | Pro |
|---|---|---|---|
| Price (rupee prices include 18% GST) | ₹0 | ₹699 a month (₹4,999 a year) · $8 | ₹1,999 a month (₹19,999 a year) · $20 |
| Founding-member yearly price (for plans bought by 31 Dec 2026, 11:59 pm IST, or by the first 100 paying customers if that comes sooner; kept for as long as it renews) | – | – | ₹14,999 a year |
| Student price (with a college email address, or approved by hand) | – | ₹2,499 a year | – |
| Backtests, each with a verdict | 5 a month | 100 a month | Unlimited |
| AI strategy builds | 5 a month | 100 a month | Unlimited (a daily safety cap applies) |
| Paper trading | 1 session, for 5 market days | 2 at a time | 10 at a time |
| Instruments in a group test | 5 | 25 | 50 |
| Company analyses (each company counted once a month) | 1 a month | 15 a month | Unlimited |
| Slide decks, of a company or a theme (its PDF and PowerPoint are one deck) | 1 theme deck a month (PDF, marked "Made with StratLab · stratlab.studio" with the theme's link) | 5 a month | Unlimited |
| New themes mapped (every theme already in the library opens on every plan) | 1 a month | 10 a month | Unlimited |
| Fresh AI reads a day, refreshes included (a read already written never counts; Free gets the Basic/Pro read when there is one) | 5 | 60 | Unlimited |
| AI answers in the search box a day | 10 | 40 | 40 |
| Refresh of a stored result (a theme, its figures, an AI read): each Refresh is one fresh AI read | None | ✓ | ✓ |
| Market Watch lists / symbols in a list / charts that keep drawings / indicators on a chart | 1 / 20 / 3 / 3 | 10 / 100 / Unlimited / 10 | Unlimited |
| Stock alerts on at once / saved screens (running a screen has no limit) / holdings kept | 3 / 1 / 30 | 25 / 10 / 100 | 100 / 25 / 300 |
| Saved formula screens (writing and running a formula has no limit) | 1 | 10 | Unlimited |
| Mutual fund schemes / Net worth entries / trades the journal keeps | 5 / 5 / 50 | Unlimited | Unlimited |
| All 20+ indicators in strategy rules (Free: price, SMA, EMA, RSI; price charts show every indicator on every plan) | – | ✓ | ✓ |
| Group and options paper trading, trade notifications, daily report | – | ✓ | ✓ |
| Stage 2 scan, watchlist red flags, Watchlist at a glance, with alerts | – | ✓ | ✓ |
| Daily Market Brief and My Stocks (weekly for everyone) | – | ✓ | ✓ |
| Trade journal in full (honesty checks, breakdowns, paper vs real); positioning and market breadth history | – | ✓ | ✓ |
| Mutual fund capital gains, fund costs in rupees (parts, both plans, changes), Net worth history, dividends by company with TDS, money calendar reminders | – | ✓ | ✓ |
| The tax report's CSV and PDF downloads (the report on screen is for everyone) | – | ✓ | ✓ |
| F&O change alerts, ETF gap alerts | – | ✓ | ✓ |
| Formula screens' daily new-match messages after the close, and their results as a CSV | – | ✓ | ✓ |
| IPO offer-document summaries and IPO alerts; business updates in numbers and named holders search; chart replay; market event reminders | – | ✓ | ✓ |
| Stock futures and margin-funding history with their alerts; closing auction history; the India VIX filter on options sessions | – | ✓ | ✓ |
| Fund behaviour, the SIP test's dip rules, rates after tax at your own rate, the floating-rate loan check | – | ✓ | ✓ |
| Indian F&O, options on your own signals, options what-if sliders and roll preview, strikes picked by delta or premium, faster group entries, export | – | – | ✓ |
| Forward test from TradingView or Chartink alerts; StratLab in your AI assistant | – | – | ✓ |
| Advance tax amounts and the long-term exemption lot by lot, US stocks in Indian tax, the ITR-ready export | – | – | ✓ |
| Every market, company pages and price charts, every theme already mapped and the heatmap, the options builder with Greeks, the payoff today and breakevens after charges, F&O changes, ETF vs NAV, IPO lists, pages and bids, the events calendar, today's closing auction, stock futures and margin funding, each fund's TER in rupees, a plain SIP test, rates, screens, rotation, results, corporate actions, deals, surveillance, red flags on any company, today's positioning and breadth, My Holdings, the tax report on screen and total tax estimate, the money calendar and its feed, share cards, invites | ✓ | ✓ | ✓ |

Free is a teaser: the public pages and everything already written (company reads, themes in the library) are for everyone, and the
counts above are kept small. Accounts made before the change (`FREE_TIER_CHANGE_AT` in
[`config.py`](stratlab/backend/app/config.py)) keep Free's earlier counts (10 backtests and AI builds, 2 company analyses, 1 deck, 60 AI
reads with Refresh, 40 search answers, 5 alerts, 2 screens, groups of 10, the tax report downloads) for 14 days after it, and see a
one-time notice on Account and My space saying what changes and when; no email is sent.

A new account starts with 7 days of Pro, free and with no card (once for each email address). Invite rewards give free months of
Basic, and 5 more backtests each in the month a friend runs a first one. Prices show in rupees or US dollars, and the Plans page
says which you pay in; every payment gets an invoice. Two things can be bought once, without a plan: the tax pass (₹499, every tax
tool until 31 October) and one company's deck (₹99, for 30 days).

## Architecture

- **Frontend** (`stratlab/frontend`): a Vite + React 19 + TypeScript single-page app.
- **Backend** (`stratlab/backend`): a FastAPI app with the backtest engine, the verdict checks, live paper trading,
  company research and the money tools. It keeps every key on the server; the browser talks only to it and to sign-in.
- **Database and sign-in:** Postgres, with Google sign-in through Supabase (`stratlab/supabase/schema.sql`).
- The same engine runs backtests, the verdict checks and live paper trading, so a strategy behaves the same everywhere.
- Results that are the same for everyone (a theme's read and figures, its deck, AI reads) are worked out once and kept in one shared
  store (`backend/app/computed.py`). A theme's read, its figures and its deck are keyed by the versions of the rules that made them,
  so a rules change works them out again rather than serving the old ones.

```
stratlab/
├── backend/app/      the API, the backtest engine, market data, company research and one module per feature
├── backend/tests/    pytest, against a fake world of synthetic market data
├── frontend/src/     pages, components (the shared chart system), lib (API client, formatting)
├── frontend/e2e/     Playwright browser tests and the UI layout checker
└── supabase/         schema.sql
docs/                 FEATURES.md, ADMIN.md, UI_CHECKER.md, AI_ASSISTANT.md, ROADMAP.md, audits/, ops/, images/, screenshots/
```

## Local setup

```bash
# backend
cd stratlab/backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # fill in what you need; everything but Supabase is optional
uvicorn app.main:app --reload --port 8000

# frontend (another terminal)
cd stratlab/frontend
npm install
npm run dev                   # http://localhost:5500; point public/config.js at http://localhost:8000
```

`stratlab/backend/.env.example` lists the settings the backend reads. The **[setup guide](stratlab/README.md)** has
more on running it locally.

## Tests

```bash
cd stratlab/backend && python -m pytest -q -n auto          # backend (pytest-xdist)
cd stratlab/frontend && npx tsc --noEmit && npm run build   # frontend typecheck and build
cd stratlab/frontend && npm run test:unit                   # frontend unit tests
cd stratlab/frontend && npx playwright test                 # browser tests against the fake world
cd stratlab/frontend && npm run ui-lint                     # the layout checker, after a build
```

The tests run on synthetic data only. The layout checker is described in **[docs/UI_CHECKER.md](docs/UI_CHECKER.md)**.

## Deploys

Every pull request runs the backend tests, the frontend build, the browser tests (in six parts) and the layout checker on
GitHub Actions, and merges once they all pass. The merged build then deploys by itself: the backend is built from its
`Dockerfile` (Python and PyPI packages only) on Railway, and the frontend is built by Vite and served by Vercel. After a
deploy, Admin → Checks → **Every feature** runs every feature against the live site.

## What's new

The [changelog](CHANGELOG.md) has one line per release; the [roadmap](docs/ROADMAP.md) lists what's next. More:
[what StratLab does and where to find it](docs/FEATURES.md) and [StratLab in your AI assistant](docs/AI_ASSISTANT.md).

## Security

Please report security problems privately: see [SECURITY.md](SECURITY.md).

## Disclaimer

StratLab is a research and paper trading tool. It never places a real order and gives no investment advice, and past
backtest results don't predict future returns.

## License

Proprietary. © 2026 Prakul Bansal. All rights reserved. See [LICENSE](LICENSE).
