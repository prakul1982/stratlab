"""guide164 (the owner, 10-11 Dec: "if someone who doesn't know anything about NBFC can get a brief about what it is and side by side learn
what the industry is and how it works ... make 2 separate decks, one of the analysis and one of how the industry works ... proper graphical
representation of everything ... infographics / pictorial representation"): a theme's second deck, "How the industry works", beside the
analysis deck (deck.theme_plan). An educational guide, infographic first: what the industry is, how a company of each kind here earns (a
step flow per business family), the parts of the industry with their size, the largest companies, the ratios that matter and what they
mean, how the industry has grown, what moves it, the rules the map names, a glossary and where to read next.

Education and facts only (SEBI): never advice, a recommendation, a target, "buy / sell / hold", a judgement of a company or share, or a
forecast. Every figure is from the theme's own view (theme_routes.deck_view); the overview and the parts' descriptions are the AI map's, said
so; the step flows are StratLab's own general background of how such a business works, the same for every theme of the kind and never a
description of one company. The analysis deck's gates are reused (deck.prose_flag, the headline figures found again on the page, whole
figures, nothing cut, no median of fewer than MIN_BASE companies). Drawn by deck's renderers, so the PDF and the PowerPoint carry the same
pages; the one new picture (a numbered chain of parts, b_nodes) is drawn from the shared primitives and attached to deck.Canvas here."""
import re
from datetime import datetime, timezone

from . import deck as D
from .deck import (BLUE, BLUE_SOFT, BODY_MIN, BOT, CAT, CHIP, CW, DOWN, DOWN_SOFT, INK, INK2, MUTED, M, ON_DARK, DARK_MUTED, TOP,
                   UP, UP_SOFT, WHITE, Slide, _lh, _n, _pc, _chg, _times, wrap, fit)
from .deepdive import money

GUIDE_VERSION = 2                     # bumped when the guide's pages change, so a kept file is made again (theme_routes.guide_key)
TITLE_TAIL = "how the industry works"
EYEBROW = "Industry guide"
GUIDE_DISCLAIMER = "An educational guide to how the industry works: facts and plain words, not investment advice."
AI_LABEL = "Written by AI from general knowledge, with no figures."
STEPS_LABEL = ("How this kind of business generally works: StratLab's general background, the same for every industry of the kind; "
               "not from the figures and not a description of any one company.")
SHOWS = "What this page shows: "
Y0 = TOP + 0.42                       # where a page's picture starts, under its "What this page shows" line
PARTS_MAX = 8                         # parts drawn one by one (CAT's colours); beyond, "All other parts"
CLAIMS_EACH = 4                       # tailwinds and risks shown at most, each (as the analysis deck)
KINDS_MAX = 4                         # kinds of business given a step flow (two a page)


# ---------- the kinds of business, and how each earns: deterministic templates (never AI) ----------
# kind -> (name, the one-line "in short", [(step, its plain line)], the ratios that matter for it)
KINDS = {
    "lender": ("Non-bank lenders", "A lender earns the gap between the rate it lends at and the rate it borrows at, less the loans that are not repaid.",
               [("Raise money", "Borrows from banks and bond markets; some also take deposits."),
                ("Lend it out", "Lends to people and businesses at a higher rate than it pays."),
                ("Earn the spread", "The gap between interest earned and interest paid is its main income."),
                ("Cover bad loans", "Puts money aside for loans that may not be repaid."),
                ("Keep the profit", "What is left after costs, bad loans and tax is net profit.")],
               ("nii_assets", "gnpa", "nnpa", "roe", "pb", "net")),
    "bank": ("Banks", "A bank takes deposits, lends them out at a higher rate and earns the gap, plus fees, less the loans that are not repaid.",
             [("Take deposits", "Savings and current accounts give it low-cost money."),
              ("Lend", "Lends to households, businesses and governments."),
              ("Earn the spread", "Interest earned less interest paid is net interest income."),
              ("Add fees", "Charges for payments, cards, accounts and products it distributes."),
              ("Cover bad loans", "Puts money aside for loans that are not repaid.")],
             ("nii_assets", "gnpa", "nnpa", "roe", "pb", "net")),
    "insurer": ("Insurers", "An insurer collects premiums for covering risks, invests the money until claims fall due, and keeps what is left after claims and costs.",
                [("Collect premiums", "Customers pay to be covered against a risk."),
                 ("Invest the money", "Premiums are invested until claims fall due."),
                 ("Pay claims", "Pays out when a covered event happens."),
                 ("Cover costs", "Agents' commission and running costs come out of premiums."),
                 ("Keep the profit", "Premiums and investment income, less claims, costs and tax.")],
                ("roe", "net", "pb", "pe", "sales_1y")),
    "maker": ("Manufacturers", "A manufacturer turns raw materials into products and keeps the gap between its price and its costs.",
              [("Source inputs", "Purchases raw materials, parts and energy."),
               ("Make", "Turns them into products in its plants or through contract makers."),
               ("Reach customers", "Through dealers, distributors, retailers or direct to businesses."),
               ("Keep the margin", "Price less the cost of inputs, wages, plants and selling.")],
              ("ebitda", "roce", "net", "sales_1y", "pe", "roe")),
    "resale": ("Retailers and distributors", "A retailer or distributor gets goods from makers and earns the markup on each sale, many times a year.",
               [("Source goods", "Gets goods from makers in bulk."),
                ("Keep stock", "Keeps them in warehouses and stores."),
                ("Reach shoppers", "Through its own stores, websites or dealers."),
                ("Earn the markup", "The gap between what it paid and what it charges."),
                ("Turn stock fast", "Stock that moves quickly frees cash for more stock.")],
               ("ebitda", "net", "roce", "sales_1y", "pe", "roe")),
    "software": ("Software companies", "A software company writes a product once and charges many customers for licences or subscriptions.",
                 [("Write it once", "Engineers build the software once."),
                  ("Charge for use", "Customers pay a licence or a yearly subscription."),
                  ("Serve many users", "Each extra customer costs little to serve."),
                  ("Renew", "Subscriptions bring repeat revenue each year."),
                  ("Reinvest", "Research and sales costs come before profit.")],
                 ("ebitda", "net", "sales_1y", "roce", "pe", "roe")),
    "platform": ("Platforms and payment networks", "A platform connects two sides, such as shoppers and sellers or payers and merchants, and takes a small fee on each transaction.",
                 [("Connect sides", "Brings shoppers and sellers, or payers and merchants, together."),
                  ("Take a small fee", "Earns a fee or commission on each transaction."),
                  ("Grow volume", "More users bring more transactions through the same system."),
                  ("Run the system", "Technology, marketing and support are the main costs.")],
                 ("ebitda", "net", "sales_1y", "roce", "pe", "roe")),
    "services": ("Service providers", "A service company is paid for work its people and equipment do for clients, and keeps the fees left after wages and running costs.",
                 [("Win clients", "Clients sign up for projects, ongoing work or visits."),
                  ("Do the work", "Staff, equipment or vehicles deliver the service."),
                  ("Bill for the work", "Fees by the hour, by the project or per use."),
                  ("Keep the margin", "Fees less wages and running costs.")],
                 ("ebitda", "net", "roce", "sales_1y", "pe", "roe")),
    "contractor": ("Engineering and construction contractors", "A contractor wins orders to design and build projects, bills as the work progresses and keeps the margin over its costs.",
                   [("Win orders", "Bids for projects; won contracts make up its order book."),
                    ("Design and build", "Engineers, crews and suppliers carry out the work."),
                    ("Bill in stages", "Clients pay as each stage of the work is done."),
                    ("Keep the margin", "Contract value less materials, labour and overheads.")],
                   ("ebitda", "roce", "net", "sales_1y", "pe", "roe")),
    "utility": ("Utilities and power companies", "A utility produces or carries power, gas or water and charges a tariff for each unit supplied, often under a regulator's rules.",
                [("Produce it", "Produces power, gas or water, or gets it in bulk."),
                 ("Carry it", "Moves it over grids, pipes or networks."),
                 ("Supply customers", "Homes and businesses pay a tariff, often set by a regulator."),
                 ("Recover costs", "Tariffs cover fuel, upkeep and an allowed return."),
                 ("Invest", "Profits and borrowing pay for new plants and lines.")],
                ("ebitda", "roce", "net", "pe", "pb", "roe")),
    "network": ("Network operators", "A network operator builds costly networks once and earns from the users and businesses it signs up to them.",
                [("Build it", "Towers, fibre, spectrum or data centres cost a lot up front."),
                 ("Sign up users", "Subscribers or businesses pay monthly or by use."),
                 ("Fill capacity", "More users on the same network spread its fixed cost."),
                 ("Earn per user", "Revenue is the number of users times what each pays."),
                 ("Upgrade", "New technology needs fresh spending every few years.")],
                ("ebitda", "roce", "net", "sales_1y", "pe", "roe")),
    "property": ("Property owners and REITs", "A property owner earns rent from tenants of the buildings it owns, and much of that cash is paid out to its owners.",
                 [("Acquire property", "Offices, malls, warehouses or homes."),
                  ("Lease it", "Tenants sign leases and pay rent."),
                  ("Collect rent", "Rent less upkeep is the operating income."),
                  ("Pay out", "Much of the cash goes to unitholders or shareholders."),
                  ("Revalue", "Property values change with rents and interest rates.")],
                 ("ebitda", "net", "roe", "pb", "pe")),
    "developer": ("Property developers", "A developer acquires land, builds homes or offices and earns the margin when they are handed over.",
                  [("Acquire land", "Purchases land or partners with its owners."),
                   ("Get approvals", "Plans need local approvals before work starts."),
                   ("Book and build", "Customers book homes, often before they are finished, and pay in stages."),
                   ("Hand over", "Revenue is counted as homes are completed or handed over."),
                   ("Keep the margin", "Price less land, construction and interest.")],
                  ("ebitda", "net", "roe", "sales_1y", "pe", "pb")),
    "miner": ("Miners and commodity producers", "A commodity producer digs, drills or grows a raw material and is paid the going market price for it.",
              [("Get the rights", "Mining rights, leases or farmland."),
               ("Extract", "Digs, drills or grows the raw material."),
               ("Process", "Crushes, smelts or refines it."),
               ("Market price", "It is paid the going commodity price, which swings."),
               ("Keep the margin", "Price less the cost of getting it out of the ground.")],
              ("ebitda", "roce", "net", "sales_1y", "pe", "pb")),
    "fees": ("Asset managers, brokers and exchanges", "A financial-fees business earns a small fee on the money it manages or the trades and products that pass through it.",
             [("Attract money", "Investors place money, trades or products through it."),
              ("Charge a fee", "A small share of money managed, or a fee per trade."),
              ("Scale", "More money or volume on the same systems adds income."),
              ("Keep the margin", "Fees less staff, technology and distribution costs.")],
             ("ebitda", "net", "roe", "sales_1y", "pe", "pb")),
    "generic": ("Companies of this industry", "A company here pays for materials, people and equipment, turns them into a product or service and keeps what is left of the price.",
                [("Pay for inputs", "Materials, people and equipment."),
                 ("Make or deliver", "Turns them into a product or a service."),
                 ("Reach customers", "Through its own channels or partners."),
                 ("Get paid", "Revenue is the price times the volume."),
                 ("Keep the margin", "What is left after costs is profit.")],
                ("ebitda", "net", "roce", "sales_1y", "pe", "roe")),
}
# a revenue model's family (theme_check.MODELS) -> the guide's kind
FAMILY_KIND = {"lending": "lender", "underwriting": "insurer", "life_insurance": "insurer", "general_insurance": "insurer", "reinsurance": "insurer",
               "making": "maker", "components": "maker", "contract_making": "maker", "metal_processing": "maker", "resale": "resale",
               "software": "software", "royalties": "software", "platform": "platform", "payments": "platform", "services": "services",
               "bpo": "services", "care": "services", "consumer_services": "services", "transport": "services", "media": "services",
               "franchising": "services", "construction": "contractor", "utility": "utility", "regulated_utility": "utility",
               "generation": "utility", "power_trading": "utility", "telecom_services": "network", "capacity": "network",
               "property": "property", "development": "developer", "resources": "miner", "mining": "miner", "financial_fees": "fees",
               "holding": "generic"}
# a theme or part whose name says its kind, when no way of earning was read
NAME_KIND = ((re.compile(r"\bnbfc|non[- ]bank|housing financ|microfinanc|gold loan|lender|lending|credit", re.I), "lender"),
             (re.compile(r"\bbank", re.I), "bank"),
             (re.compile(r"insur", re.I), "insurer"),
             (re.compile(r"\breits?\b|landlord|rental propert|commercial propert", re.I), "property"),
             (re.compile(r"real estate|realty|developer|housing", re.I), "developer"),
             (re.compile(r"software|saas|cloud|cyber", re.I), "software"),
             (re.compile(r"retail|stores?\b|e-?commerce|distribut", re.I), "resale"),
             (re.compile(r"power|utilit|electric|gas distribution|water", re.I), "utility"),
             (re.compile(r"telecom|broadband|tower|data cent", re.I), "network"),
             (re.compile(r"mining|miner|metal|coal|oil|gas\b|steel|alumin|copper", re.I), "miner"),
             (re.compile(r"exchange|broker|asset manag|wealth|mutual fund", re.I), "fees"),
             (re.compile(r"construct|infrastructure|epc|engineering", re.I), "contractor"),
             (re.compile(r"hospital|clinic|diagnost|logistic|transport|airline|hotel|media|it services|outsourc", re.I), "services"),
             (re.compile(r"chemical|pharma|auto|cement|textile|food|beverage|defence|machin|semiconductor|electronic|fertili", re.I), "maker"))

# the ratios, in plain words (the "how it is worked out" line is the registry's own definition, metric_registry.METRICS)
RATIOS = {
    "nii_assets": ("NII / assets", "How much a lender earns on its money: interest earned less interest paid, as a share of all it owns.", "pct"),
    "gnpa": ("Gross NPA", "The share of loans whose borrowers have stopped paying (non-performing assets).", "pct"),
    "nnpa": ("Net NPA", "Bad loans still left after the money already set aside for them.", "pct"),
    "roe": ("ROE", "Profit for each unit of shareholders' money in the business.", "pct"),
    "pb": ("P/B", "What the market pays for each unit of book value (shareholders' money in the accounts).", "x"),
    "pe": ("P/E", "What the market pays for each unit of a year's profit.", "x"),
    "ebitda": ("EBITDA margin", "How much of each sale is left after running costs, before depreciation, interest and tax.", "pct"),
    "net": ("Net margin", "How much of each sale is left as profit after every cost and tax.", "pct"),
    "roce": ("ROCE", "Operating profit for each unit of money put in by shareholders and lenders together.", "pct"),
    "sales_1y": ("Revenue growth", "How much revenue rose or fell against the year before.", "chg"),
}
# the words the guide uses, in plain words (the glossary keeps those its pages print)
TERMS = {
    "Value chain": "The steps from raw inputs to the final customer; each part of this industry is one step.",
    "Part": "A group of companies doing the same step of the value chain (the analysis deck calls it a layer).",
    "Listed company": "A company whose shares trade on a stock exchange, so its figures are published.",
    "Revenue": "The money a company takes in from its customers in a year, before costs.",
    "Market value": "A company's share price times the number of its shares: what the market prices the whole company at.",
    "Median": "The middle value when companies are lined up from lowest to highest; half are above it, half below.",
    "Margin": "The share of each sale left after costs.",
    "Interest spread": "The gap between the rate a lender earns on loans and the rate it pays for its money.",
    "NPA": "A non-performing asset: a loan whose borrower has stopped paying interest or principal.",
    "Provision": "Money a lender sets aside in advance for loans that may not be repaid.",
    "Deposits": "Money people and businesses keep with a bank, which the bank lends out.",
    "Premium": "What a customer pays an insurer to be covered against a risk.",
    "Claim": "A customer's request to be paid by the insurer after a covered event.",
    "Tariff": "The price per unit of power, gas or water, often set or approved by a regulator.",
    "Subscription": "A regular payment, monthly or yearly, to keep using a product or service.",
    "Markup": "The amount added to what goods cost to arrive at the price charged.",
    "Order book": "Work a contractor has won but not yet done or billed.",
    "Rent": "What tenants pay to use a property they don't own.",
    "Commodity": "A raw material, such as ore, oil or grain, sold at a market price.",
    "Tailwind": "Something that can help the industry's companies, such as a policy or a change in demand.",
    "Risk": "Something that can hurt the industry's companies.",
    "Dated source": "A dated headline or filing that mentions a tailwind or risk; it is not a check of the claim.",
    "General background": "Written by AI from general knowledge, with no dated source and no figures.",
}
KIND_TERMS = {"lender": ("Interest spread", "NPA", "Provision"), "bank": ("Deposits", "Interest spread", "NPA", "Provision"),
              "insurer": ("Premium", "Claim"), "utility": ("Tariff",), "software": ("Subscription",), "network": ("Subscription",),
              "resale": ("Markup",), "contractor": ("Order book",), "property": ("Rent",), "miner": ("Commodity",)}


# ---------- reading the view ----------
def confirmed(layer: dict) -> list:
    """A part's companies as the analysis deck counts them: every one but those whose own words don't show the work."""
    return [c for c in layer.get("companies") or [] if isinstance(c, dict) and c.get("status") != "unverified"]


def parts_of(v: dict) -> list:
    """The parts the guide shows, as the analysis deck's layers: those with a confirmed company; when the map has two or more parts of its
    own, the official industries' leftover companies and the theme's "Other" group are not parts of their own."""
    shown = [x for x in v.get("layers") or [] if isinstance(x, dict) and x.get("layer") and confirmed(x)]
    own = [x for x in shown if not x.get("official") and x.get("basis") != "rest"]
    return own if len(own) >= 2 else shown


def kind_of(layer: dict, sector: str = "") -> str:
    """The guide's kind of a part: from its companies' own profile (a bank, a lender, an insurer), its way of earning (the model's family),
    the way most of its companies earn, then the words of its name and the theme's; "generic" when nothing says."""
    from .intel.theme_check import MODELS
    cos = confirmed(layer)
    prof = [c.get("profile") for c in cos if c.get("profile") in ("bank", "lender", "insurer")]
    if prof and len(prof) * 2 >= len(cos):
        top = max(("bank", "lender", "insurer"), key=prof.count)
        return top
    model = layer.get("model") if isinstance(layer.get("model"), dict) else {}
    fam = MODELS[model["id"]][0] if model.get("id") in MODELS else model.get("family") or ""
    if model.get("id") == "property_development":
        fam = "development"
    if not fam:
        fams = [MODELS[c["model"]][0] for c in cos if c.get("model") in MODELS]
        fam = max(set(fams), key=fams.count) if fams else ""
    if fam == "lending" and any(c.get("bank") for c in cos):
        return "lender"
    if fam in FAMILY_KIND and FAMILY_KIND[fam] != "generic":
        if fam == "property" and NAME_KIND[4][0].search(str(layer.get("layer") or "")):
            return "developer"          # a property family named for developers (the map's family is "property" for both)
        return FAMILY_KIND[fam]
    for text in (str(layer.get("layer") or ""), sector):
        for rx, k in NAME_KIND:
            if rx.search(text):
                return k
    return "generic"


def kinds_of(v: dict, parts: list) -> list[tuple[str, list]]:
    """[(kind, its parts)], the kind with the most companies first."""
    by: dict = {}
    for x in parts:
        by.setdefault(kind_of(x, str(v.get("sector") or "")), []).append(x)
    return sorted(by.items(), key=lambda kv: -sum(len(confirmed(x)) for x in kv[1]))


def kind_name(kind: str, region: str | None) -> str:
    name = KINDS[kind][0]
    return "Lenders" if kind == "lender" and region == "US" else name


def clean(text: str, limit: int) -> str:
    """AI words for a page: whole sentences up to `limit` characters, each sentence an advice word, a forecast or a cause would turn into
    something else left out (deck.prose_flag); never an ellipsis."""
    out = []
    for sent in D._SENT.split(re.sub(r"\s+", " ", str(text or "")).strip()):
        if sent and not D.prose_flag(sent):
            out.append(sent)
    got = D.sentences(" ".join(out), limit) if out else ""
    return "" if got.endswith("…") else got


def ratio_value(v: dict, key: str, parts: list, every: bool) -> dict | None:
    """{"n", "median"} of a ratio across these parts: the theme's own median where the parts are all of the theme's (sections), else the
    median of the parts' companies in their layers' calculations (a lender's own figures: every confirmed company with one)."""
    from .intel.theme_data import stat
    sec = v.get("sections") or {}
    if every:
        got = ((sec.get("medians") or {}).get(key) if key in ("ebitda", "net", "roce", "roe") else
               (sec.get("valuation") or {}).get(key) if key in ("pe", "pb") else
               ((sec.get("growth") or {}).get("median") or {}).get("revenue_1y") if key == "sales_1y" else None)
        if isinstance(got, dict) and got.get("n") is not None and got.get("median") is not None:
            return got
    vals, seen = [], set()
    for x in parts:
        within = set((x.get("in_stats") or {}).get(key) or [])          # the layer's calculation, by name (theme_data.layer_block)
        for c in confirmed(x):
            if c.get("symbol") in seen or (within and c.get("name") not in within and c.get("symbol") not in within):
                continue
            seen.add(c.get("symbol"))
            vals.append(c.get(key))
    return stat(vals)


def revenue_years(v: dict, parts: list) -> tuple[list, list, int]:
    """(years, revenue added together, companies): the parts' confirmed companies that report every one of the latest four years in the
    theme's own unit, added together year by year; ([], [], 0) when fewer than MIN_BASE companies do."""
    unit = v.get("unit") or ("$ million" if v.get("region") == "US" else "₹ crore")
    cos, seen = [], set()
    for x in parts:
        for c in confirmed(x):
            if c.get("symbol") not in seen and (c.get("unit") or unit) == unit and c.get("years"):
                seen.add(c.get("symbol"))
                cos.append(c)
    labels: dict = {}
    for c in cos:
        for y in c["years"]:
            if y.get("sales") is not None:
                labels[y["year"]] = labels.get(y["year"], 0) + 1
    if not labels:
        return [], [], 0
    common = max(labels.values())
    years = [y for y, k in labels.items() if k == common]
    years = sorted(years, key=lambda y: (y[-4:], y))[-4:]
    keep = [c for c in cos if all(any(y.get("year") == yr and y.get("sales") is not None for y in c["years"]) for yr in years)]
    if len(keep) < D.MIN_BASE or len(years) < 2:
        return [], [], 0
    tot = [sum(next(y["sales"] for y in c["years"] if y.get("year") == yr) for c in keep) for yr in years]
    return years, tot, len(keep)


# ---------- the one new picture: a numbered chain of parts ----------
def _b_nodes(self, b):
    """The parts in their order as numbered stops on one line (1 → 2 → 3), each with its name and a plain line under it: the value chain
    at a glance. items: [{"title", "text"}]. Drawn with the shared primitives, so both files carry it."""
    x, y, w, h = self._title_box(b)
    items = b["items"]
    n = len(items)
    if not n:
        return
    cw = w / n
    d = 0.46
    cy = y + d / 2
    if n > 1:
        self.line(x + cw / 2, cy, x + w - cw / 2, cy, D.LINE2, 2)
    for i, it in enumerate(items):
        cx = x + i * cw + cw / 2
        col = CAT[i % len(CAT)] if i < len(CAT) else D.LINE2
        self.rect(cx - d / 2, y, d, d, col, radius=d / 2)
        self.text(cx - d / 2, cy - 0.12, d, 0.26, [str(i + 1)], 13, color=WHITE, bold=True, align="center")
        iw = cw - 0.16
        ts, tl = node_title(it["title"], iw)
        title = self.label(it["title"], ts, iw, tl, bold=True)
        th = len(wrap(title, ts, iw, True)) * _lh(ts)
        self.text(x + i * cw + 0.08, y + d + 0.1, iw, th, [title], ts, color=INK, bold=True, align="center")
        if it.get("text"):
            ty = y + d + 0.14 + th
            room = y + h - ty
            ts = fit([it["text"]], iw, room, 12, BODY_MIN)
            self.text(x + i * cw + 0.08, ty, iw, room, [it["text"]], ts, color=INK2, align="center")


def _b_dots(self, b):
    """One dot a company, coloured by its part, the dots as large as the box allows, and a legend under them a part a line (name: count).
    items: [(label, count, color)]."""
    x, y, w, h = self._title_box(b)
    items = [(str(l_), int(n_), c_) for l_, n_, c_ in b["items"] if n_]
    total = sum(n_ for _, n_, _ in items)
    if not total:
        return
    lh = 0.28 if b.get("legend", True) else 0
    grid_h = h - lh * len(items) - 0.12
    best = (0.0, 1)
    for per in range(1, total + 1):
        rows = -(-total // per)
        cell = min(w / per, grid_h / rows, 0.5)
        if cell >= best[0] - 1e-9:          # the widest rows of the largest dots that fit: a strip, not a tall column
            best = (max(cell, best[0]), per)
    cell, per = best
    d = cell * 0.8
    k = 0
    for _l, n_, col in items:
        for _ in range(n_):
            r, c = divmod(k, per)
            self.rect(x + c * cell, y + r * cell, d, d, col, radius=d / 2)
            k += 1
    ly = y + (-(-total // per)) * cell + 0.1
    for i, (label, n_, col) in enumerate(items if lh else ()):
        yy = ly + i * lh
        self.rect(x, yy + 0.05, 0.16, 0.16, col, radius=0.08)
        right = f"{n_:,}"
        rw = D._width(right, BODY_MIN, True) + 0.1
        self.text(x + 0.24, yy, w - 0.3 - rw, 0.26, [self.label(label, BODY_MIN, w - 0.34 - rw, 1)], BODY_MIN, color=INK2)
        self.text(x + w - rw, yy, rw, 0.26, [right], BODY_MIN, color=INK, bold=True, align="right")


def node_title(title: str, iw: float) -> tuple[float, int]:
    """(size, lines) a part's name takes under its stop: whole on two lines at 12 pt, else at 11 pt on up to three (eight parts leave each
    an inch and a half)."""
    sizes = ((12, 2), (BODY_MIN, 2), (BODY_MIN, 3))
    for ts, tl in sizes:              # the whole name first ("(larger)" and "(smaller)" tell two parts apart), then a shorter form
        if D._holds(title, ts, iw, tl, True):
            return ts, tl
    for ts, tl in sizes:
        if not D.short_label(title, ts, iw, tl, True).endswith("…"):
            return ts, tl
    return BODY_MIN, 3


def nodes_fit(items: list, w: float, h: float) -> list:
    """The chain's items with each plain line short enough to show whole in its column at 11 pt (a sentence at a time, then none)."""
    n = max(1, len(items))
    iw = w / n - 0.16
    out = []
    for it in items:
        ts, tl = node_title(it["title"], iw)
        th = len(wrap(D.short_label(it["title"], ts, iw, tl, True), ts, iw, True)) * _lh(ts)
        room = h - 0.46 - 0.14 - th
        text = it.get("text") or ""
        while text and len(wrap(text, BODY_MIN, iw)) * _lh(BODY_MIN) > room:
            text = D._shorter(text) or ""
        out.append({**it, "text": text})
    return out


# the guide's own pictures on the shared canvas (both files and the layout check draw them); deck.py's own blocks are left as they are
for _kind, _draw in (("b_nodes", _b_nodes), ("b_dots", _b_dots)):
    if not hasattr(D.Canvas, _kind):
        setattr(D.Canvas, _kind, _draw)


# ---------- the pages ----------
def _shows(s: Slide, line: str) -> None:
    s.add("text", (M, TOP, CW, 0.32), paras=[SHOWS + line], size=12, floor=BODY_MIN, color=MUTED)


def guide_plan(v: dict, now: datetime | None = None) -> tuple[list[Slide], str]:
    """The guide's pages for a theme's view (theme_routes.deck_view): (slides, footer). See the module's docstring."""
    us = v.get("region") == "US"
    region = v.get("region")
    unit = v.get("unit") or ("$ million" if us else "₹ crore")
    tz = D.market_tz(region)
    today = (now or datetime.now(timezone.utc)).astimezone(tz).strftime("%d %b %Y")
    sector = str(v.get("sector") or "Theme")
    footer = f"{D.theme_address(region, sector)} · {sector} · Industry guide · {today}"
    amt = lambda x: "–" if x is None else money(x, unit)      # noqa: E731
    cap = lambda x: "–" if x is None else (money(x, "$ million") if us else D.cap_inr(x))      # noqa: E731
    sec = v.get("sections") or {}
    size = sec.get("size") or {}
    parts = parts_of(v)
    kinds = kinds_of(v, parts)
    main_kind = kinds[0][0] if kinds else kind_of({"layer": sector}, sector)
    counts = [(x["layer"], len(confirmed(x))) for x in parts]
    in_parts = len({c.get("symbol") for x in parts for c in confirmed(x)})
    total = max(D.member_total(v), in_parts)
    eb = lambda part: f"{sector} · {EYEBROW} · {part}"      # noqa: E731
    layer_of = {c.get("symbol"): x["layer"] for x in parts for c in confirmed(x)}
    slides: list[Slide] = []
    used_terms = ["Value chain", "Part", "Listed company", "Market value", "Median"]

    # 1. the cover
    s = Slide(f"{sector}: {TITLE_TAIL}", f"{'US' if us else 'India'} · Industry guide", dark=True)
    line = clean(v.get("summary") or "", 260) or (f"A plain-words guide to the listed companies StratLab's map places in {sector}: what they do and how they earn.")
    s.add("text", (M, 2.75, 9.6, 2.0), paras=[line, "Inside: what the industry is, how its companies make money, its parts, its largest companies, the numbers "
                                                   "that matter, how it has grown and what moves it."], size=17, floor=12, color=ON_DARK)
    # guide166 (the live NBFC guide, 11 Dec: "Companies in the theme 305 · 86 of them in the parts this guide shows" read as two counts of one
    # thing): the companies the guide's pages show first, the map's wider list beside them
    tiles = [("Companies in this guide", f"{in_parts:,}", f"Of {total:,} listed on the theme's map: those confirmed in a part" if in_parts != total
              else "Listed companies on StratLab's map")]
    if parts:
        tiles.append(("Parts of the industry", str(len(parts)), "Each a step of the value chain"))
    if size.get("total_cap") is not None:
        tiles.append(("Market value together", cap(size["total_cap"]), f"{_n(size.get('with_value') or 0, 'company', 'companies')} with figures and a market value"))
    if len(kinds) > 1:              # guide166: one way of earning says nothing a tile should ("Ways of earning 1 · Non-bank lenders")
        tiles.append(("Ways of earning", str(len(kinds)), "; ".join(kind_name(k, region) for k, _ in kinds[:3])))
    s.add("stats", (M, 4.98, CW, 1.45), dark=True, items=tiles)
    s.add("text", (M, 6.55, CW, 0.4), paras=[f"Prepared {today} with StratLab. The overview and the parts' descriptions are written by AI from general "
                                             f"knowledge; every figure is from the companies' reported numbers. {GUIDE_DISCLAIMER}"], size=10, floor=10, color=DARK_MUTED)
    slides.append(s)

    # 2. what this industry is: the AI's overview, one dot a company by part, and the parts as a numbered chain
    over = clean(v.get("summary") or "", 520)
    core = clean(f"Everything converges on {v['core']}.", 160) if v.get("core") else ""
    if over or parts:
        head = (f"{sector} has {_n(in_parts, 'listed company', 'listed companies')} in {_n(len(parts), 'part')} of its value chain"
                if parts else f"What {sector} is, in plain words")
        s = Slide("What this industry is", head, eyebrow=eb("The basics"))
        _shows(s, "what the industry does, in plain words, and its parts from first to last.")
        chain_h = 1.85 if len(parts) >= 2 else 0
        top_h = BOT - Y0 - chain_h - (0.2 if chain_h else 0)
        lw = 7.3 if parts else CW
        paras = [p for p in (over or f"{sector}: the listed companies StratLab's map places in this industry.", core) if p]
        ai_note = f"The overview: {AI_LABEL[0].lower()}{AI_LABEL[1:]} The counts are StratLab's."
        th = top_h - 0.62
        size_ = fit(paras, lw, th, 17, 12)
        used = sum(len(wrap(p, size_, lw)) * _lh(size_) for p in paras) + 0.35 * size_ / 72 * (len(paras) - 1)
        if chain_h:            # a short overview leaves the chain of parts more room (its lines in full, larger)
            chain_h = min(2.7, max(chain_h, BOT - Y0 - 0.2 - max(2.0, min(th, used + 0.12) + 0.75)))
            top_h = BOT - Y0 - chain_h - 0.2
            th = top_h - 0.62
        s.add("text", (M, Y0, lw, min(th, used + 0.12)), paras=paras, size=size_, floor=12, color=INK)
        s.add("text", (M, Y0 + min(th, used + 0.12) + 0.1, lw, 0.5), paras=[ai_note], size=BODY_MIN, floor=BODY_MIN, color=MUTED)
        if parts:
            items = [(name, k, CAT[i % len(CAT)] if i < len(CAT) else D.LINE2) for i, (name, k) in enumerate(counts[:PARTS_MAX])]
            rest = sum(k for _, k in counts[PARTS_MAX:])
            if rest:
                items.append(("All other parts", rest, D.LINE2))
            title = f"Companies in each part, one dot each ({in_parts:,} in all)"
            if chain_h:              # the chain below is the key: each part's number and colour, with its count
                s.add("dots", (M + lw + 0.4, Y0, CW - lw - 0.4, top_h), title=title + ", coloured as the parts below", items=items, legend=False)
            else:
                s.add("dots", (M + lw + 0.4, Y0, CW - lw - 0.4, top_h), title=title, items=items)
        if chain_h:
            nodes = []
            for x, (_name, k) in zip(parts[:PARTS_MAX], counts[:PARTS_MAX]):
                desc = clean(x.get("description") or "", 140)
                if desc.rstrip(".").strip().lower() == str(x["layer"]).strip().lower():
                    desc = ""            # a description that only repeats the part's name says nothing more
                nodes.append({"title": x["layer"], "text": f"{_n(k, 'company', 'companies')}. {desc}".strip()})
            s.add("nodes", (M, BOT - chain_h, CW, chain_h), title="The parts, from first to last (descriptions written by AI)",
                  items=nodes_fit(nodes, CW, chain_h - 0.36))
        slides.append(s)

    # 3. how a company here makes money: a step flow for each kind of business
    shown_kinds = kinds[:KINDS_MAX] or [(main_kind, [])]
    names = [kind_name(k, region) if k != "generic" or len(shown_kinds) == 1 else "other companies" for k, _ in shown_kinds]
    pages = [shown_kinds[i:i + 2] for i in range(0, len(shown_kinds), 2)]
    for pg, page_kinds in enumerate(pages):
        head = (f"Companies here earn in {len(shown_kinds)} ways: {', '.join(names[:-1])} and {names[-1]}" if len(shown_kinds) > 1
                else f"How {names[0].lower()} earn: {KINDS[shown_kinds[0][0]][1][0].lower()}{KINDS[shown_kinds[0][0]][1][1:].rstrip('.')}")
        title = "How a company here makes money" + (f" ({pg + 1} of {len(pages)})" if len(pages) > 1 else "")
        s = Slide(title, head, eyebrow=eb("The basics"))
        _shows(s, "the usual way a company of each kind here earns, step by step.")
        note_h = D.note_h(STEPS_LABEL)
        room = BOT - Y0 - note_h - 0.1
        if len(page_kinds) == 1:          # one kind on the page (the theme's only one, or the last of an odd number): its flow and in short
            k, its = page_kinds[0]
            s.add("steps", (M, Y0, CW, room * 0.52), title=f"{kind_name(k, region)}: how the money comes in", items=[{"title": t, "text": x} for t, x in KINDS[k][2]])
            ws = [KINDS[k][1]]
            if its:
                ws.append(f"In this industry: {', '.join(x['layer'] for x in its[:6])}.")
            s.add("cards", (M, Y0 + room * 0.52 + 0.25, CW, room * 0.48 - 0.25), cols=2, fill=True, size=14,
                  items=[{"title": "In short", "lines": ws},
                         {"title": "The numbers that go with it", "lines": [f"{', '.join(RATIOS[r][0] for r in KINDS[k][3][:4])}: what each means is on the page "
                                                                             "of numbers that matter."]}])
            used_terms += list(KIND_TERMS.get(k, ()))
        else:
            each = room / 2
            for i, (k, ls) in enumerate(page_kinds):
                y = Y0 + i * each
                title = f"{kind_name(k, region)}: {', '.join(x['layer'] for x in ls[:4])}"
                title = D.short_label(title, 12, CW, 1, True) if not D._holds(title, 12, CW, 1, True) else title
                if title.endswith("…"):
                    title = kind_name(k, region)
                s.add("steps", (M, y, CW, each - 0.15), title=title, items=[{"title": t, "text": x} for t, x in KINDS[k][2]])
                used_terms += list(KIND_TERMS.get(k, ()))
        s.add("text", (M, BOT - note_h, CW, note_h), paras=[STEPS_LABEL], size=BODY_MIN, floor=BODY_MIN, color=MUTED)
        slides.append(s)

    # 4. the parts of the industry: each part's share of the revenue, and a tile for each
    rows = {r.get("layer"): r for r in (v.get("chain") or {}).get("rows") or [] if isinstance(r, dict)}
    rev = [(x["layer"], (rows.get(x["layer"]) or {}).get("revenue") if (rows.get(x["layer"]) or {}).get("revenue") is not None else x.get("revenue")) for x in parts]
    if parts:
        s = Slide("The parts of the industry", "", eyebrow=eb("The industry"))
        _shows(s, "each part of the industry: how many listed companies it has and its share of their revenue.")
        valued = [(n_, r_) for n_, r_ in rev if r_ and r_ > 0]
        tot = sum(r_ for _, r_ in valued)
        y = Y0
        if len(valued) >= 2:
            items = [(n_, r_, amt(r_)) for n_, r_ in valued[:PARTS_MAX]]
            rest = sum(r_ for _, r_ in valued[PARTS_MAX:])
            if rest:
                items.append(("All other parts", rest, amt(rest)))
            per = -(-len(items) // (3 if len(items) > 4 else 2 if len(items) > 2 else 1))
            sh = 0.36 + 0.5 + 0.2 + per * 0.3
            s.add("split", (M, y, CW, sh), title=f"Share of the parts' revenue, latest year ({amt(tot)} added together)", items=items)
            y += sh + 0.2
            big = max(valued, key=lambda t: t[1])
            s.subtitle = f"{big[0]} has the largest share of the parts' revenue, {_pc(big[1] / tot * 100)} of {amt(tot)}"
        else:
            s.subtitle = (f"One part, {parts[0]['layer']}, with {_n(len(confirmed(parts[0])), 'listed company', 'listed companies')}" if len(parts) == 1
                          else f"{_n(len(parts), 'part')}, each with its listed companies")
        cards = []
        for i, x in enumerate(parts[:PARTS_MAX]):
            cos = sorted(confirmed(x), key=lambda c: -(c.get("cap") or 0))
            r_ = dict(rev).get(x["layer"])
            lines = [f"Revenue {amt(r_)}, {_pc(r_ / tot * 100)} of the parts' total."] if r_ and tot else []
            desc = clean(x.get("description") or "", 160)
            if desc and desc.rstrip(".").strip().lower() != str(x["layer"]).strip().lower():
                lines.append(f"What it does: {desc}")
            lines.append(f"Largest: {', '.join(D.clean_name(c.get('name') or c.get('symbol') or '') for c in cos[:3])}.")      # the first to give way
            cards.append({"title": x["layer"], "value": _n(len(confirmed(x)), "company", "companies"), "lines": lines})
        an = "What it does: written by AI from general knowledge, with no figures. Revenue: each part's companies added together, latest year."
        anh = D.note_h(an)
        many = len(cards) > 4
        if many:              # five parts or more: their companies counted on a chart here, a tile each on a page of their own
            s.add("hbars", (M, y, CW, BOT - y - anh - 0.1), title="Listed companies in each part", cats=[x["layer"] for x in parts[:PARTS_MAX]],
                  vals=[len(confirmed(x)) for x in parts[:PARTS_MAX]], fmt="num", colors=[CAT[i % len(CAT)] for i in range(min(len(parts), PARTS_MAX))])
            s.add("text", (M, BOT - anh, CW, anh), paras=["Revenue: each part's companies added together, latest year. Each part in brief is on the next page."],
                  size=BODY_MIN, floor=BODY_MIN, color=MUTED)
            slides.append(s)
            # two rows of tiles: each part's count joins its first line, so its largest names and what it does keep their room
            cards = [{"title": c["title"], "lines": [f"{c['value']}; {c['lines'][0][:1].lower()}{c['lines'][0][1:]}" if c["lines"][0].startswith("Revenue")
                                                     else f"{c['value']}.", *c["lines"][(1 if c["lines"][0].startswith("Revenue") else 0):]]} for c in cards]
            s = Slide("Each part in brief", f"{_n(len(cards), 'part')}: what each does, its companies and its largest names", eyebrow=eb("The industry"))
            _shows(s, "each part's listed companies, its revenue, its largest companies and what it does.")
            y = Y0
        box = (M, y, CW, BOT - y - anh - 0.1)
        cols = max(1, min(4, len(cards)))
        if len(cards) == 1:          # one part: its tile beside its companies, one dot each
            box = (M, y, 7.0, BOT - y - anh - 0.1)
            cos = sorted(confirmed(parts[0]), key=lambda c: -(c.get("cap") or 0))
            s.add("dots", (M + 7.4, y, CW - 7.4, BOT - y - anh - 0.1), title=f"Its {_n(len(cos), 'company', 'companies')}, one dot each",
                  items=[(D.clean_name(c.get("name") or c.get("symbol") or ""), 1, CAT[i % len(CAT)]) for i, c in enumerate(cos[:8])])
        s.add("cards", box, cols=cols, items=D.whole_lines(cards, box, cols), size=12, fill=many)
        s.add("text", (M, BOT - anh, CW, anh), paras=[an], size=BODY_MIN, floor=BODY_MIN, color=MUTED)
        slides.append(s)

    # 5. who the big players are
    big = [x for x in size.get("biggest") or [] if x.get("cap")]
    if big and size.get("total_cap"):
        totc = size["total_cap"]
        nv = size.get("with_value") or 0
        top_share = sum(x.get("share") or 0 for x in big)
        k = len(big)
        s = Slide("Who the big players are",
                  f"The {_n(k, 'largest company', 'largest companies') if k > 1 else 'largest company'} make up {_pc(top_share)} of the market value of the {_n(nv, 'company', 'companies')} with one"
                  if k > 1 else f"The largest company makes up {_pc(top_share)} of the market value of the {_n(nv, 'company', 'companies')} with one",
                  eyebrow=eb("The industry"))
        _shows(s, "the largest listed companies by market value and their share of the total.")
        items = [(D.clean_name(x.get("name") or x.get("symbol")), x["cap"], cap(x["cap"])) for x in big]
        if totc - sum(x["cap"] for x in big) > 0.5:
            items.append(("All other companies", totc - sum(x["cap"] for x in big), cap(totc - sum(x["cap"] for x in big))))
        per = -(-len(items) // (3 if len(items) > 4 else 2 if len(items) > 2 else 1))
        sh = min(BOT - Y0 - 2.0, 0.36 + 0.5 + 0.2 + per * 0.3 + 0.1)
        s.add("split", (M, Y0, CW, sh), title=f"Share of the market value of the {_n(nv, 'company', 'companies')} with one ({cap(totc)} together)", items=items)
        tiles = [(D.clean_name(x.get("name") or x.get("symbol")), cap(x["cap"]),
                  f"{layer_of.get(x.get('symbol')) + ' · ' if layer_of.get(x.get('symbol')) else ''}{_pc(x.get('share'))} of the total") for x in big[:3]]
        if k > 1:
            tiles.append((f"The {k} largest together", _pc(top_share), f"of {cap(totc)}, the market value of the {_n(nv, 'company', 'companies')} with one"))
        ty = Y0 + sh + 0.35
        s.add("stats", (M, ty, CW, min(2.3, BOT - ty)), items=tiles, big=True)
        slides.append(s)

    # 6. the numbers that matter here, and what they mean
    from .intel.metric_registry import METRICS
    reg = {x.id: x for x in METRICS}
    k_parts = kinds[0][1] if kinds else parts
    every = len(kinds) <= 1
    tiles, shown_keys = [], []
    for key in KINDS[main_kind][3]:
        st = ratio_value(v, key, k_parts or parts, every)
        label, plain, fmt = RATIOS[key]
        f = {"pct": _pc, "chg": _chg, "x": _times}[fmt]
        how = reg[key].definition.split(";")[0] if key in reg else ""
        n_ = (st or {}).get("n") or 0
        if n_ >= D.MIN_BASE:
            value, note = f(st["median"]), f"Median of {_n(n_, 'company', 'companies')}"
        elif n_:
            value, note = "–", f"Only {n_} {'has' if n_ == 1 else 'have'} it"
        else:
            continue
        shown_keys.append(key)
        tiles.append(((label, value, note), [plain, f"Worked out as: {how[:1].lower()}{how[1:]}." if how else ""]))
    if tiles:
        tiles = tiles[:6]
        who = kind_name(main_kind, region).lower()
        valued = any(t[0][1] != "–" for t in tiles)
        s = Slide("The numbers that matter here", f"The ratios used to read {who}" + (", the main kind of business here," if not every else "") +
                  (" with the middle value of each" if valued else "; fewer than three companies here have each, so no middle value is shown"),
                  eyebrow=eb("The numbers"))
        _shows(s, "the ratios used to read this kind of business: what each means, how it is worked out, and the middle value here.")
        nh = D.note_h(D.FEW_NOTE)
        cols = 3 if len(tiles) > 4 else 2
        rows_n = -(-len(tiles) // cols)
        gap = 0.25
        cw_ = (CW - gap * (cols - 1)) / cols
        ch_ = (BOT - Y0 - nh - 0.1 - gap * (rows_n - 1)) / rows_n
        tw = 1.6 if cols == 3 else 1.9
        for i, (tile, words) in enumerate(tiles):           # each ratio: its middle value as a tile, what it means beside it
            r_, c_ = divmod(i, cols)
            x0, y0 = M + c_ * (cw_ + gap), Y0 + r_ * (ch_ + gap)
            s.add("stats", (x0, y0, tw, ch_), items=[tile])
            s.add("text", (x0 + tw + 0.15, y0 + 0.08, cw_ - tw - 0.15, ch_ - 0.08), paras=[x for x in words if x], size=12, floor=BODY_MIN, color=INK2)
        s.add("text", (M, BOT - nh, CW, nh), paras=[f"Median: the middle company's figure, latest year. {D.FEW_NOTE}"], size=BODY_MIN, floor=BODY_MIN, color=MUTED)
        slides.append(s)
        used_terms.append("Margin" if any(k_ in ("ebitda", "net") for k_ in shown_keys) else "Revenue")

    # 7. how the industry has grown
    years, tot_rev, rev_n = revenue_years(v, parts)
    mg = sec.get("margins") or {}
    gm = sec.get("growth") or {}
    agg, gmed = gm.get("aggregate") or {}, gm.get("median") or {}
    mg_ok = mg.get("years") and sum(1 for i in range(len(mg["years"])) if any((mg.get(k_) or [None] * 9)[i] is not None for k_ in ("ebitda", "net"))) >= D.MIN_POINTS
    tiles = []
    for key, label in (("revenue_1y", "Revenue, latest year"), ("revenue_3y", "Revenue, 3 years a year"), ("profit_1y", "Net profit, latest year"),
                       ("profit_3y", "Net profit, 3 years a year")):
        a = agg.get(key) or {}
        if a.get("value") is not None and (a.get("n") or 0) >= D.MIN_BASE:
            tiles.append((f"{label}, together", _chg(a["value"]), f"{_n(a['n'], 'company', 'companies')} added together"))
    if len(tiles) < 4 and (gmed.get("revenue_1y") or {}).get("n", 0) >= D.MIN_BASE:
        tiles.append(("Median company's revenue growth, 1 year", _chg(gmed["revenue_1y"]["median"]), f"Of {_n(gmed['revenue_1y']['n'], 'company', 'companies')}"))
    if years or mg_ok or tiles:
        a1 = agg.get("revenue_1y") or {}
        head = (f"Revenue together grew {_chg(a1['value'])} in the latest year ({_n(a1['n'], 'company', 'companies')})"
                if a1.get("value") is not None and (a1.get("n") or 0) >= D.MIN_BASE and a1["value"] >= 0 else
                f"Revenue together changed by {_chg(a1['value'])} in the latest year ({_n(a1['n'], 'company', 'companies')})"
                if a1.get("value") is not None and (a1.get("n") or 0) >= D.MIN_BASE else "Revenue and margins over the years, from the reported figures")
        s = Slide("How the industry has grown", head, eyebrow=eb("The numbers"))
        _shows(s, "the industry's revenue and margins over the years, from the companies' reported figures.")
        th = 1.4 if tiles else 0
        ch_h = BOT - Y0 - th - (0.25 if tiles else 0)
        charts = [c for c in (bool(years), bool(mg_ok)) if c]
        cw_ = (CW - 0.4 * (len(charts) - 1)) / max(1, len(charts))
        xx = M
        if years:
            s.add("columns", (xx, Y0, cw_, ch_h), title=f"Revenue of the {rev_n} companies with every year, added together", cats=years,
                  series=[("Revenue", tot_rev, BLUE)], fmt=D.money_fmt(us), inr=not us)
            xx += cw_ + 0.4
        if mg_ok:
            series = [(lab, mg.get(k_), col) for k_, lab, col in (("ebitda", "EBITDA margin", BLUE), ("net", "Net margin", CAT[1]))
                      if mg.get(k_) and sum(1 for x in mg[k_] if x is not None) >= 2]
            s.add("lines", (xx, Y0, cw_, ch_h), title=f"Margins of the {mg.get('n') or 0} companies together, by year", cats=list(mg["years"]),
                  series=series, fmt="pct", labels=True)
            used_terms.append("Margin")
        if tiles:
            s.add("stats", (M, BOT - th, CW, th) if charts else (M, Y0, CW, min(2.2, BOT - Y0)), items=tiles[:4])
        used_terms.append("Revenue")
        slides.append(s)

    # 8. what moves this industry: tailwinds and risks, each marked by its source as the analysis deck marks it
    tw_, rk_ = [c for c in v.get("tailwinds") or [] if isinstance(c, dict)], [c for c in v.get("risks") or [] if isinstance(c, dict)]
    dated = lambda c: c.get("status") == "current" and bool(c.get("source"))      # noqa: E731

    def claim_item(kind, c):
        text = clean(c.get("text") or "", 220)
        if not text:
            return None
        src = c.get("source") if c.get("status") == "current" else None
        tags = [(kind, UP if kind == "Tailwind" else DOWN, UP_SOFT if kind == "Tailwind" else DOWN_SOFT),
                ("Dated source", INK2, CHIP) if src else ("General background (AI, no dated source)", MUTED, CHIP)]
        sub = f"{src.get('headline') or ''} · {D._day(src.get('at'))} · {src.get('outlet') or ''}".strip(" ·") if src else None
        return {"tags": tags, "text": text, "url": (src or {}).get("url") or None, "sub": sub or None}
    tws = [x for x in (claim_item("Tailwind", c) for c in sorted(tw_, key=lambda c: not dated(c))) if x][:CLAIMS_EACH]
    rks = [x for x in (claim_item("Risk", c) for c in sorted(rk_, key=lambda c: not dated(c))) if x][:CLAIMS_EACH]
    if tws or rks:
        order = [x for pair in zip(tws + [None] * len(rks), rks + [None] * len(tws)) for x in pair if x]
        moves_head = "{} and {} the AI's map names, each marked by whether a dated source mentions it"
        s = Slide("What moves this industry", moves_head.format(_n(len(tws), 'tailwind'), _n(len(rks), 'risk')), eyebrow=eb("What moves it"))
        _shows(s, "what can help or hurt this industry, each marked by whether a dated source mentions it.")
        cnote = ("Dated source: a dated headline or filing mentions it; it is not a check of the claim. General background: written by AI from general "
                 "knowledge, with no dated source.")
        cnh = D.note_h(cnote)
        box = (M, Y0, CW, BOT - Y0 - cnh - 0.1)
        cols, items = 2, order
        fsize = next((z for z in (16, 15, 14, 13, 12) if len(D.flow_layout({"box": box, "cols": cols, "items": items, "size": z, "spread": True})) == len(items)), 12)
        placed = len(D.flow_layout({"box": box, "cols": cols, "items": items, "size": fsize, "spread": True}))
        items = items[:placed]
        s.add("flow", box, cols=cols, items=items, size=fsize, fill=True, spread=True)
        s.add("text", (M, BOT - cnh, CW, cnh), paras=[cnote], size=BODY_MIN, floor=BODY_MIN, color=MUTED)
        if len(items) < len(order):
            tn, rn = sum(1 for x in items if x["tags"][0][0] == "Tailwind"), sum(1 for x in items if x["tags"][0][0] == "Risk")
            s.subtitle = moves_head.format(_n(tn, 'tailwind'), _n(rn, 'risk'))
        slides.append(s)
        used_terms += ["Tailwind", "Risk", "Dated source", "General background"]

    # 9. rules and regulators: only those the map names (a tailwind's or risk's programme or rule, a part's policy), never added here
    rules = []
    for kind, cs in (("Tailwind", tw_), ("Risk", rk_)):
        for c in cs:
            pol = clean(c.get("policy") or "", 90)
            text = clean(c.get("text") or "", 200)
            if pol and text:
                src = c.get("source") if c.get("status") == "current" else None
                rules.append({"tags": [("Rule or programme", BLUE, BLUE_SOFT), (kind, UP if kind == "Tailwind" else DOWN, UP_SOFT if kind == "Tailwind" else DOWN_SOFT),
                                       ("Dated source", INK2, CHIP) if src else ("General background (AI)", MUTED, CHIP)],
                              "text": f"{pol.rstrip('.')}: {text}", "sub": (f"{src.get('headline') or ''} · {D._day(src.get('at'))}".strip(" ·") if src else None),
                              "url": (src or {}).get("url") or None})
    for x in parts:
        pol = clean(x.get("policy") or "", 160) if isinstance(x.get("policy"), str) else ""
        if pol:
            rules.append({"tags": [("Rule or programme", BLUE, BLUE_SOFT), ("General background (AI)", MUTED, CHIP)], "text": f"{x['layer']}: {pol}", "sub": None, "url": None})
    if rules:
        s = Slide("Rules and regulators", f"{_n(len(rules), 'rule or programme', 'rules and programmes')} the AI's map names for this industry", eyebrow=eb("What moves it"))
        _shows(s, "the rules and programmes the AI's map names, each with the claim it rests on.")
        rnote = ("Named by the AI's map with the tailwind or risk it rests on; nothing here is added by StratLab. A dated source is a headline that "
                 "mentions it, not a check of the rule; read the rule itself before relying on it.")
        rnh = D.note_h(rnote)
        box = (M, Y0, CW, BOT - Y0 - rnh - 0.1)
        rsize = next((z for z in (16, 15, 14, 13, 12) if len(D.flow_layout({"box": box, "cols": 2, "items": rules, "size": z, "spread": True})) == len(rules)), 12)
        placed = len(D.flow_layout({"box": box, "cols": 2, "items": rules, "size": rsize, "spread": True}))
        s.add("flow", box, cols=2, items=rules[:placed], size=rsize, fill=True, spread=True)
        if placed < len(rules):
            s.subtitle = f"{_n(placed, 'rule or programme', 'rules and programmes')} the AI's map names for this industry"
        s.add("text", (M, BOT - rnh, CW, rnh), paras=[rnote], size=BODY_MIN, floor=BODY_MIN, color=MUTED)
        slides.append(s)

    # 10. the glossary: the words this guide's pages use
    ratio_terms = [RATIOS[k_][0] for k_ in shown_keys]
    later = ("Listed company", "Tailwind", "Risk", "Dated source", "General background")
    # the industry's own words first (its kind's terms and ratios), then the general ones, the source labels last
    used_terms = [t for t in used_terms if t not in later and t not in KIND_TERMS.get(main_kind, ())][:4] + list(KIND_TERMS.get(main_kind, ())) + ratio_terms + \
        [t for t in used_terms if t not in later][4:] + [t for t in later if t in used_terms]
    seen, gloss = set(), []
    for t in used_terms:
        if t in seen:
            continue
        seen.add(t)
        if t in TERMS:
            gloss.append({"title": t, "lines": [TERMS[t]]})
        else:
            key = next((k_ for k_, r_ in RATIOS.items() if r_[0] == t), None)
            if key:
                gloss.append({"title": t, "lines": [RATIOS[key][1]]})
    gw = (CW - 0.4) / 2
    gloss = gloss[:18]
    rows_of = lambda xs: [[g["title"], g["lines"][0]] for g in xs]      # noqa: E731
    while len(gloss) > 2 and max(D.table_height(["Word", "In plain words"], rows_of(c_), [1.6, gw - 1.6], gw)
                                 for c_ in (gloss[:-(-len(gloss) // 2)], gloss[-(-len(gloss) // 2):])) > BOT - Y0:
        gloss = gloss[:-1]           # the list two columns hold whole on the page; the general words come first
    s = Slide("Glossary", f"{_n(len(gloss), 'word')} this guide uses, in plain words", eyebrow=eb("Reference"))
    _shows(s, "the words this guide uses, in plain words.")
    half = -(-len(gloss) // 2)
    for i, chunk in enumerate((gloss[:half], gloss[half:])):          # two lists side by side: the word, then what it means
        if chunk:
            rows_ = [[g["title"], g["lines"][0]] for g in chunk]
            s.add("table", (M + i * (gw + 0.4), Y0, gw, min(BOT - Y0, D.table_height(["Word", "In plain words"], rows_, [1.6, gw - 1.6], gw))),
                  head=["Word", "In plain words"], rows=rows_, widths=[1.6, gw - 1.6], strong=[])
    slides.append(s)

    # 11. read next
    s = Slide("Read next", "StratLab's analysis deck for this theme has every company's figures", eyebrow=eb("Reference"))
    _shows(s, "where to go from here.")
    s.add("steps", (M, Y0, CW, 1.75), title="From this guide to the figures", items=[
        {"title": "This guide", "text": "What the industry is and how its companies earn."},
        {"title": "The analysis deck", "text": "Every company's figures, part by part, with how each figure is built."},
        {"title": "The theme's page", "text": "Live figures, news and each company in its own words, in StratLab."}])
    s.add("cards", (M, Y0 + 2.0, CW, BOT - Y0 - 2.0), cols=3, fill=True, size=13, items=[
        {"title": "Where the figures come from", "lines": ["Every figure is from the companies' own reported numbers, as StratLab stores them, latest year.",
                                                           "Medians need at least 3 companies."]},
        {"title": "What the AI wrote", "lines": ["The overview, each part's description and the tailwinds and risks, from general knowledge with no figures."]},
        {"title": "What this guide is not", "lines": ["Not investment advice: it explains how the industry works, never whether any company or share is worth owning."]}])
    slides.append(s)
    for x in slides:
        x.guide = True
    gate = guide_gate(slides)
    slides[0].gate = gate
    return slides, footer


# ---------- the gates: the analysis deck's own rules, on the guide's pages ----------
def _figures(slides: list) -> dict:
    """Every figure the guide's tables, tiles, charts and pictures show: the analysis deck's (deck._deck_figures), and the guide's cards'
    values, split bars' amounts and shares, and dot grids' counts and their total."""
    from .intel.theme_data import shown_numbers
    out = D._deck_figures(slides)
    texts = []
    for s in slides:
        for b in s.blocks:
            if b["kind"] == "cards":
                texts += [it.get("value") for it in b.get("items") or []]
            elif b["kind"] == "split":          # each part's amount, its share as the legend prints it and as worked out, and the title's total
                vals = [float(v_) for _, v_, _ in b.get("items") or [] if v_]
                tot = sum(vals)
                texts += [a for _, _, a in b.get("items") or []] + [b.get("title")]
                texts += [f"{v_ / tot * 100:.1f}%" for v_ in vals] + [round(v_ / tot * 100, 2) for v_ in vals] if tot else []
            elif b["kind"] in ("waffle", "dots"):          # each group's count and the title's total
                texts += [int(n_) for _, n_, _ in b.get("items") or []] + [b.get("title")]
    more = shown_numbers([t for t in texts if t is not None])
    for k_ in out:
        out[k_] |= more.get(k_, set())
    return out


def texts_of(s) -> list[tuple[str, str]]:
    """Every text a guide page prints, with where: ("headline" | "para" | "card" | "step" | "flow" | "node" | "label", text)."""
    out = [("label", s.title)] + ([("headline", s.subtitle)] if s.subtitle else [])
    for b in s.blocks:
        out += [("para", str(p)) for p in b.get("paras") or []]
        if isinstance(b.get("title"), str):
            out.append(("label", b["title"]))
        out += [("label", str(c)) for c in b.get("cats") or []]
        out += [("label", D._cell_text(c)) for r in b.get("rows") or [] if not isinstance(r, dict) for c in r]
        for it in b.get("items") or []:
            if isinstance(it, (tuple, list)):
                out += [("label", str(x)) for x in it if isinstance(x, str)]
            elif isinstance(it, dict):
                kind = {"cards": "card", "steps": "step", "flow": "flow", "nodes": "node"}.get(b["kind"], "label")
                out += [(kind, str(it[k_])) for k_ in ("title", "value", "note", "text", "sub") if it.get(k_)]
                out += [(kind, str(x)) for x in it.get("lines") or [] if x]
    return [(w, t) for w, t in out if t]


def guide_gate(slides: list) -> dict:
    """The analysis deck's gates on the guide (R27, R25, R35, R18): the text repaired (tidy_deck); a sentence, card line, step or claim an
    advice word, a forecast or an inferred cause would turn into advice dropped (prose_flag), a template one failing the gate; a headline
    part whose figures no table, tile, chart or picture on the pages shows dropped (claim_mismatches); every figure whole where it is whole
    (whole_deck); every page re-fitted so nothing is cut, what can't be fitted failing. {"passed", "of", "items", "dropped", "failed"}."""
    import logging
    from .intel.theme_data import claim_mismatches
    log = logging.getLogger("stratlab.deck")
    tidied = D.tidy_deck(slides)
    dropped, failed = [], []
    for s in slides:
        if s.subtitle and s.kind == "content":
            keep = []
            for part in D.headline_parts(s.subtitle):
                why = D.prose_flag(part)
                (dropped.append({"rule": "prose", "slide": s.title, "text": part, "why": why}) if why else keep.append(part))
            s.subtitle = "; ".join(keep) if keep and keep[0] == D.headline_parts(s.subtitle)[0] else ""
        for b in s.blocks:
            if b["kind"] == "text":
                paras = []
                for p in b.get("paras") or []:
                    sents = [x for x in D._SENT.split(str(p)) if x]
                    ok = [x for x in sents if not D.prose_flag(x)]
                    dropped += [{"rule": "prose", "slide": s.title, "text": x, "why": D.prose_flag(x)} for x in sents if x not in ok]
                    if ok:
                        paras.append(" ".join(ok))
                b["paras"] = paras
            elif b["kind"] in ("cards", "flow", "nodes"):
                items = []
                for it in b.get("items") or []:
                    if b["kind"] == "cards":
                        lines = [x for x in it.get("lines") or [] if not D.prose_flag(str(x))]
                        dropped += [{"rule": "prose", "slide": s.title, "text": x, "why": D.prose_flag(str(x))} for x in it.get("lines") or [] if x not in lines]
                        it = {**it, "lines": lines}
                        if not lines and not it.get("value"):
                            continue
                    elif b["kind"] == "nodes" and it.get("text") and D.prose_flag(it["text"]):
                        dropped.append({"rule": "prose", "slide": s.title, "text": it["text"], "why": D.prose_flag(it["text"])})
                        it = {**it, "text": ""}
                    elif b["kind"] == "flow" and D.prose_flag(it.get("text") or ""):
                        dropped.append({"rule": "prose", "slide": s.title, "text": it["text"], "why": D.prose_flag(it["text"])})
                        continue
                    items.append(it)
                b["items"] = items
        for where, t in texts_of(s):          # what is left: a label, a step or a template line the gate faults fails it
            why = D.prose_flag(t) if where in ("label", "step", "card", "headline") else None
            if why and not t.startswith(SHOWS):
                failed.append({"rule": "prose", "slide": s.title, "text": t, "why": why})
    shown = _figures(slides)
    for s in slides[1:]:
        if s.subtitle and s.kind == "content":
            keep = []
            for part in D.headline_parts(s.subtitle):
                miss = claim_mismatches(D._CHECK_SKIP.sub("", part), shown)
                (dropped.append({"rule": "reproduce", "slide": s.title, "text": part, "why": "figures no table shows: " + ", ".join(miss)}) if miss else keep.append(part))
            s.subtitle = "; ".join(keep) if keep and keep[0] == D.headline_parts(s.subtitle)[0] else ""
    D.whole_deck(slides)
    for s in slides:              # and the pictures' own words: a split bar's or dot grid's title and amounts ("$546 bn", never "$546.0 bn")
        for b in s.blocks:
            if b["kind"] in ("split", "waffle", "dots", "nodes", "steps", "cards", "stats", "flow") and isinstance(b.get("title"), str):
                b["title"] = D.whole_figures(b["title"])
            if b["kind"] in ("split", "waffle", "dots"):
                b["items"] = [tuple(D.whole_figures(x) if isinstance(x, str) else x for x in it) for it in b.get("items") or []]
    precision = D.precision_problems(slides)
    lay = D.layout_gate(slides)
    failed += lay["failed"]
    for s in slides:              # never an ellipsis left in the pages' own words
        for _w, t in texts_of(s):
            if t.endswith("…") or "…" in t:
                failed.append({"rule": "layout", "slide": s.title, "text": t, "why": "an ellipsis"})
    for d in dropped:
        log.warning("guide gate: %s: dropped on %r (%s): %s", d["rule"], d["slide"], d["why"], d["text"][:200])
    for d in failed:
        log.warning("guide gate: %s: failed on %r (%s): %s", d["rule"], d["slide"], d.get("why"), str(d["text"])[:200])
    items = [{"id": "prose", "label": "No advice words, forecasts or unsupported causes", "ok": not [d for d in failed if d["rule"] == "prose"]},
             {"id": "reproduce", "label": "Headlines reproduce from the pages' figures", "ok": True},
             {"id": "precision", "label": "Whole figures printed whole", "ok": not precision},
             {"id": "layout", "label": "No headline, label or sentence is cut short", "ok": not [d for d in failed if d["rule"] != "prose"]}]
    return {"passed": sum(1 for x in items if x["ok"]), "of": len(items), "items": items, "tidied": len(tidied),
            "dropped": [{k_: str(d.get(k_) or "")[:200] for k_ in ("rule", "slide", "text", "why")} for d in dropped][:D.GATE_KEEP],
            "dropped_n": len(dropped), "failed": [{k_: str(d.get(k_) or "")[:200] for k_ in ("rule", "slide", "text", "why")} for d in failed][:D.GATE_KEEP],
            "refit_n": len(lay["refit"]), "precision": precision[:D.GATE_KEEP]}


def build_guide_gated(v: dict, pdf: bool = False, marked: bool = False) -> tuple[bytes, dict]:
    """The guide's file (PowerPoint, or `pdf`) and its gate's result. `marked`: a Free plan's file, every page marked as the analysis
    deck's is (deck.MADE_WITH and the theme's public link)."""
    with D._one_deck():
        slides, footer = guide_plan(v)
        sector = v.get("sector") or "Theme"
        line = f"{D.MADE_WITH} · {D.theme_address(v.get('region'), sector)}" if marked else None
        return D._render(slides, footer, f"{sector}: {TITLE_TAIL}", pdf=pdf, mark_line=line), getattr(slides[0], "gate", None) or {}


def build_guide(v: dict, pdf: bool = False, marked: bool = False) -> bytes:
    """The guide as PowerPoint, or (`pdf`) the same pages as a PDF."""
    return build_guide_gated(v, pdf, marked)[0]
