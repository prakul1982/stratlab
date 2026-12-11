"""guide164 (the owner, 10-11 Dec: "if someone who doesn't know anything about NBFC can get a brief about what it is and side by side learn
what the industry is and how it works ... make 2 separate decks, one of the analysis and one of how the industry works ... proper graphical
representation of everything ... infographics / pictorial representation"): a theme's second deck, "How the industry works", beside the
analysis deck (deck.theme_plan).

guide168 (the owner's verdict on the live Airlines and travel guide, 11 Dec: "you need to work on them so much": generic step flows
"Clients sign up for projects", nothing on how the industry works, size halves as two parts, part cards with no description, two years of
revenue): the guide is built around the theme's industry primer (guide_primer.py: written by AI once a map from general knowledge, with no
figures, checked and kept for everyone). Its pages: the cover; what the industry is, its parts as a numbered chain with what each does; how
the money flows between the industry's actors (a diagram, deck.b_moneymap) and where a typical company's money goes; how each part earns
(a lane of steps a part, the primer's own, the kind of business's general steps only where the primer has none); the parts and their size
(revenue split, companies, each part's median net margin); each part in brief (what it does, its revenue, companies and largest names, every
part); the largest companies; the industry's own measures (load factor, occupancy...: definitions, with StratLab's figure where the
companies state one); the ratios that matter; how the industry has grown (every year StratLab stores, the margins, each part's growth);
what moves it (the primer's drivers and the map's tailwinds and risks, each marked by its source); rules and regulators; questions to ask
when reading a company here; the glossary; and where to read next. Every page has a picture and says what it shows; a page with AI words
says "written by AI from general knowledge".

Education and facts only (SEBI): never advice, a recommendation, a target, "buy / sell / hold", a judgement of a company or share, or a
forecast. Every figure is from the theme's own view (theme_routes.deck_view); the analysis deck's gates are reused (deck.prose_flag, the
headline figures found again on the page, whole figures, nothing cut, no median of fewer than MIN_BASE companies). Drawn by deck's
renderers, so the PDF and the PowerPoint carry the same pages."""
import re
from datetime import datetime, timezone

from . import deck as D
from . import guide_primer as GP
from .deck import (BLUE, BLUE_SOFT, BODY_MIN, BOT, CAT, CHIP, CW, DOWN, DOWN_SOFT, INK, INK2, MUTED, M, ON_DARK, DARK_MUTED, TOP,
                   UP, UP_SOFT, WHITE, Slide, _lh, _n, _pc, _chg, _times, wrap, fit)
from .deepdive import money

GUIDE_VERSION = 8                     # guide183 (changed on purpose, rel158, 11 Dec: guide 8): the 11 Dec guide review's fixes: the money-flow picture draws every flow, payers to the left, the guide's own margins chart, a page of tiles says so, plural theme names, the numbers page says whose middle values it shows; deck180 (changed on purpose, 11 Dec: guide 7): a source headline its outlet cut ends on its last whole word, the cut and its fragment left off ("export cost pre…"); deck177 (changed on purpose, 11 Dec: guide 6): a part's name whole under its stop (more lines), no ellipsis printed, a lone half of a split by its plain name; bumped when the guide's pages change, so a kept file is made again (theme_routes.guide_file's key)
TITLE_TAIL = "how the industry works"
EYEBROW = "Industry guide"
GUIDE_DISCLAIMER = "An educational guide to how the industry works: facts and plain words, not investment advice."
AI_LABEL = "Written by AI from general knowledge, with no figures."
STEPS_LABEL = ("Steps of a kind of business: StratLab's general background, the same for every industry of the kind; not from the figures and "
               "not a description of any one company.")
SHOWS = "What this page shows: "
Y0 = TOP + 0.42                       # where a page's picture starts, under its "What this page shows" line
PARTS_MAX = 8                         # parts drawn one by one (CAT's colours); beyond, "All other parts"
CLAIMS_EACH = 4                       # tailwinds and risks shown at most, each (as the analysis deck)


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
    # guide172 (the live Airlines guide: "Hotels and resorts" under "Service providers", "Clients sign up for projects ... Fees by the hour"):
    # the kinds of business people pay for a stay, a trip or a seat, and those running airports, ports or toll roads, each its own steps
    "hospitality": ("Hotels and resorts", "A hotel company earns from rooms, food and events at hotels it owns, leases or manages, and keeps what is left after staff, upkeep and rent.",
                    [("Own or manage", "Builds, leases or runs hotels, some for other owners for a fee."),
                     ("Fill rooms", "Guests book directly, through travel websites or through agents."),
                     ("Add food and events", "Restaurants, banquets and weddings add revenue beyond rooms."),
                     ("Keep the margin", "Revenue less staff, energy, upkeep and rent.")],
                    ("ebitda", "net", "roce", "sales_1y", "pe", "roe")),
    "transport": ("Transport operators", "A transport company is paid for carrying people or goods, and keeps what is left after fuel, crews, vehicles and charges.",
                  [("Run a fleet", "Aircraft, ships, trucks or trains, owned or leased."),
                   ("Fill capacity", "Seats, cabins or cargo space are offered on each trip."),
                   ("Charge per trip", "Fares or freight rates for each passenger or load."),
                   ("Keep the margin", "Revenue less fuel, crews, leases and charges.")],
                  ("ebitda", "net", "roce", "sales_1y", "pe", "roe")),
    "infra": ("Infrastructure operators", "An infrastructure operator builds or runs assets such as airports, ports or toll roads, and charges their users fees set by contract or a regulator.",
              [("Win the rights", "Concessions or licences to build and run the asset."),
               ("Build and run it", "Pays for construction, upkeep and staff."),
               ("Charge users", "Fees for each use, often set or approved by a regulator."),
               ("Add other income", "Shops, parking and property on the site add revenue.")],
              ("ebitda", "roce", "net", "sales_1y", "pe", "pb")),
    "consumer": ("Consumer services", "A consumer services company is paid by people for stays, trips, meals or courses, and keeps what is left after staff, places and running costs.",
                 [("Draw customers", "People book through its own outlets, websites or agents."),
                  ("Deliver the service", "Staff and places provide the stay, trip, meal or course."),
                  ("Get paid per use", "Customers pay for each stay, trip, meal or course."),
                  ("Keep the margin", "Revenue less staff, rent and running costs.")],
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
               "bpo": "services", "care": "services", "consumer_services": "consumer", "transport": "transport", "media": "services",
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
             (re.compile(r"hotel|resort|hospitality|lodging", re.I), "hospitality"),
             (re.compile(r"airport|seaport|\bports?\b|toll road|terminal", re.I), "infra"),
             (re.compile(r"airline|aviation|air charter|shipping|logistic|freight|transport|railway|trucking|bus operat", re.I), "transport"),
             (re.compile(r"\btravel|\btour|holiday|restaurant|quick service|education|coaching", re.I), "consumer"),
             (re.compile(r"hospital|clinic|diagnost|media|it services|outsourc", re.I), "services"),
             (re.compile(r"chemical|pharma|auto|cement|textile|food|beverage|defence|machin|semiconductor|electronic|fertili", re.I), "maker"))

# guide172: a broad kind -> the closer kinds a part's own name may say it is (kind_of)
REFINED = {"services": ("hospitality", "infra", "transport", "consumer", "resale"), "consumer": ("hospitality", "transport", "resale"),
           "transport": ("infra", "hospitality")}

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
    "Cost line": "One of the main kinds of spending a company has, such as materials, wages, fuel or rent.",
}
KIND_TERMS = {"lender": ("Interest spread", "NPA", "Provision"), "bank": ("Deposits", "Interest spread", "NPA", "Provision"),
              "insurer": ("Premium", "Claim"), "utility": ("Tariff",), "software": ("Subscription",), "network": ("Subscription",),
              "resale": ("Markup",), "contractor": ("Order book",), "property": ("Rent",), "miner": ("Commodity",)}


# ---------- reading the view ----------
def confirmed(layer: dict) -> list:
    """A part's companies as the analysis deck counts them: every one but those whose own words don't show the work."""
    return [c for c in layer.get("companies") or [] if isinstance(c, dict) and c.get("status") != "unverified"]


_HALF = re.compile(r"\s*\((?:larger|smaller)\)\s*$", re.I)


def merge_halves(layers: list, v: dict | None = None) -> list:
    """guide168 (the live Airlines and travel guide: "Hotels and resorts (larger)" and "(smaller)" shown as two parts): the halves of a
    layer the analysis deck splits by market value are one part in the guide: their companies together, their revenue added, the layer's
    own name. Each part carries "_rev", its revenue (the chain's row, else the layer's own figure), and "_halves", the names it joins."""
    rows = {r.get("layer"): r for r in ((v or {}).get("chain") or {}).get("rows") or [] if isinstance(r, dict)}

    def rev(x):
        r_ = (rows.get(x["layer"]) or {}).get("revenue")
        return r_ if r_ is not None else x.get("revenue")
    out, at = [], {}
    for x in layers:
        half = bool(x.get("scale")) or bool(_HALF.search(str(x["layer"])))
        name = _HALF.sub("", str(x["layer"])).strip() if half else str(x["layer"])
        key = name.lower()
        if key in at and (half or out[at[key]]["_halves"]):
            p = out[at[key]]
            seen = {c.get("symbol") for c in p["companies"]}
            p["companies"] = p["companies"] + [c for c in x.get("companies") or [] if c.get("symbol") not in seen]
            r0, r1 = p.get("_rev"), rev(x)
            p["_rev"] = None if r0 is None and r1 is None else (r0 or 0) + (r1 or 0)
            stats = dict(p.get("in_stats") or {})
            for k_, names in (x.get("in_stats") or {}).items():
                stats[k_] = list(stats.get(k_) or []) + [n_ for n_ in names or [] if n_ not in (stats.get(k_) or [])]
            p["in_stats"] = stats
            p["description"] = p.get("description") or x.get("description")
            p["policy"] = p.get("policy") or x.get("policy")
            p["_halves"].append(x["layer"])
            continue
        at[key] = len(out)
        out.append({**x, "layer": name, "companies": list(x.get("companies") or []), "_rev": rev(x), "_halves": [x["layer"]] if half else []})
    return out


def parts_of(v: dict) -> list:
    """The parts the guide shows, as the analysis deck's layers: those with a confirmed company; when the map has two or more parts of its
    own, the official industries' leftover companies and the theme's "Other" group are not parts of their own; a layer split by market value
    is one part (merge_halves)."""
    shown = [x for x in v.get("layers") or [] if isinstance(x, dict) and x.get("layer") and confirmed(x)]
    own = [x for x in shown if not x.get("official") and x.get("basis") != "rest"]
    base = own if len({_HALF.sub("", str(x["layer"])).lower() for x in own}) >= 2 else shown
    return fold_parts(merge_halves(base, v))


OTHER_PARTS = "Other parts"


def fold_parts(parts: list) -> list:
    """guide183 (the live IT services guide: "92 listed companies in 9 parts" on p2 over a chain of 8, and "8 parts" on p8 and p9, "Makers
    of their own products" left off): one list of parts for every page. Beyond PARTS_MAX, the PARTS_MAX - 1 largest parts (by revenue, then
    companies) stand in their order and the rest are one part, "Other parts", last: their companies together, their revenue added, what
    they are named in its description, the largest of them's way of earning."""
    if len(parts) <= PARTS_MAX:
        return parts
    size = lambda x: (x.get("_rev") or 0, len(confirmed(x)))      # noqa: E731
    keep = {id(x) for x in sorted(parts, key=size, reverse=True)[:PARTS_MAX - 1]}
    stay, rest = [x for x in parts if id(x) in keep], [x for x in parts if id(x) not in keep]
    cos, seen, stats = [], set(), {}
    for x in rest:
        for c in x.get("companies") or []:
            if isinstance(c, dict) and c.get("symbol") not in seen:
                seen.add(c.get("symbol"))
                cos.append(c)
        for k_, names in (x.get("in_stats") or {}).items():
            stats[k_] = list(stats.get(k_) or []) + [n_ for n_ in names or [] if n_ not in (stats.get(k_) or [])]
    revs = [x.get("_rev") for x in rest if x.get("_rev")]
    big = max(rest, key=size)
    names = [x["layer"] for x in rest]
    said = ", ".join(names[:-1]) + f" and {names[-1]}" if len(names) > 1 else names[0]
    return stay + [{"layer": OTHER_PARTS, "companies": cos, "_rev": sum(revs) if revs else None, "_halves": [], "_folded": names,
                    "in_stats": stats, "model": big.get("model"), "description": f"The smaller parts of the value chain, together: {said}.",
                    "adjacent": all(x.get("adjacent") for x in rest)}]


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
        k = FAMILY_KIND[fam]
        if k in REFINED:                # guide172: a broad way of earning ("fees for moving goods or people", "paid by consumers") said
            for rx, k_ in NAME_KIND:    # more closely by the part's own name: hotels, airports, airlines, retail
                if k_ in REFINED.get(k, ()) and rx.search(str(layer.get("layer") or "")):
                    return k_
        return k
    for text in (str(layer.get("layer") or ""), sector):
        for rx, k in NAME_KIND:
            if rx.search(text):
                return k
    return "generic"


def core_parts(parts: list) -> list:
    """The parts whose companies are in the theme's own figures (the analysis deck's): every part but the adjacent ones (another kind of
    business than the theme's, in no theme median), or every part when all are adjacent."""
    return [x for x in parts if not x.get("adjacent")] or parts


def kinds_of(v: dict, parts: list) -> list[tuple[str, list]]:
    """[(kind, its parts)], the main kind of business first. guide183 (the live Power guide: "manufacturers, the main kind of business here",
    its 63 adjacent equipment and cable makers outnumbering the utilities that hold most of the revenue): the kind with the most revenue in
    the theme's own parts (core_parts) first, then the most companies there, then the most companies."""
    by: dict = {}
    for x in parts:
        by.setdefault(kind_of(x, str(v.get("sector") or "")), []).append(x)
    core = {id(x) for x in core_parts(parts)}
    mine = lambda xs: [x for x in xs if id(x) in core]      # noqa: E731
    return sorted(by.items(), key=lambda kv: (-sum(x.get("_rev") or 0 for x in mine(kv[1])), -sum(len(confirmed(x)) for x in mine(kv[1])),
                                              -sum(len(confirmed(x)) for x in kv[1])))


MAIN_SHARE = 2 / 3                    # guide183: a kind of business with this share of the theme's own revenue reads with the theme's figures


def main_business(v: dict, parts: list, kinds: list) -> tuple[str, list, bool]:
    """(the main kind of business, the parts its ratios are read on, whether those are the theme's own figures). guide183 (the live Power
    guide's 12.9% EBITDA margin and 27.8x P/E against its analysis deck's 29.9% and 15.7x; Telecom's "Median of 4 companies"): the main kind
    by revenue (kinds_of); when it is every one of the theme's own parts, or holds MAIN_SHARE of their revenue, the ratios are the theme's own
    medians, the analysis deck's figures for the same companies; else its own parts' companies', each by its layer's own rule."""
    if not kinds:
        return "generic", parts, True
    kind, xs = kinds[0]
    core = core_parts(parts)
    mine = [x for x in core if any(x is y for y in xs)] or xs
    if len(kinds) == 1 or len(mine) == len(core):
        return kind, core, True
    tot = sum(x.get("_rev") or 0 for x in core)
    share = sum(x.get("_rev") or 0 for x in mine) / tot if tot else 0
    return (kind, core, True) if share >= MAIN_SHARE else (kind, mine, False)


def kind_name(kind: str, region: str | None) -> str:
    name = KINDS[kind][0]
    return "Lenders" if kind == "lender" and region == "US" else name


_ONE_THING = re.compile(r"(?:ss|us|is|ics|as|news)$", re.I)


def plural_name(name: str) -> bool:
    """guide183 (the live guides' p2: "Private banks has 20 listed companies", "Hospitals has 78", "Textiles has 96"): whether a theme's name
    is a plural ("Private banks", "Utilities (Indian power, ...)", "NBFCs"), read from its last word before any bracket; a name ending in a
    word like "travel", "Electronics" or "Gas" is one thing."""
    head = re.sub(r"\s*\([^)]*\)\s*$", "", str(name or "")).strip()
    last = re.sub(r"[^A-Za-z]", "", head.split()[-1]) if head.split() else ""
    return len(last) > 2 and last[-1] in "sS" and not _ONE_THING.search(last)


def has_(name: str) -> str:
    return "have" if plural_name(name) else "has"


def is_(name: str) -> str:
    return "are" if plural_name(name) else "is"


def its_(name: str) -> str:
    return "their" if plural_name(name) else "its"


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
        # guide183: a measure with no list of its own, of the layer's pool as its medians are (layer_block): its companies in its
        # calculations, a company's whole-group figures left out where the layer has companies of its own
        pool = [c for c in confirmed(x) if (c.get("calc") or {}).get("in", True)]
        pool = [c for c in pool if not c.get("company_wide")] or pool
        for c in (confirmed(x) if within else pool):
            if c.get("symbol") in seen or (within and c.get("name") not in within and c.get("symbol") not in within):
                continue
            seen.add(c.get("symbol"))
            if key == "pe" and not c.get(key):
                continue
            vals.append(c.get(key))
    return stat(vals)


YEARS_MAX = 6                         # guide168: every year StratLab stores, up to this many (five where it has them)


def _unit_cos(v: dict, parts: list) -> list:
    unit = v.get("unit") or ("$ million" if v.get("region") == "US" else "₹ crore")
    cos, seen = [], set()
    for x in parts:
        for c in confirmed(x):
            if c.get("symbol") not in seen and (c.get("unit") or unit) == unit and c.get("years"):
                seen.add(c.get("symbol"))
                cos.append(c)
    return cos


def _sales(c: dict, yr: str):
    return next((y.get("sales") for y in c.get("years") or [] if y.get("year") == yr), None)


def revenue_years(v: dict, parts: list) -> tuple[list, list, int]:
    """(years, revenue added together, companies): the parts' confirmed companies that report every year of the longest run of recent years
    (at most YEARS_MAX) that at least MIN_BASE companies and half of those reporting the latest year all report, in the theme's own unit,
    added together year by year; ([], [], 0) when no run of two years has that many. guide168 (the live Airlines guide: a revenue chart of
    two years): the longest run, never only the years every company reports."""
    cos = _unit_cos(v, parts)
    labels = sorted({y["year"] for c in cos for y in c["years"] if y.get("sales") is not None}, key=lambda y: (y[-4:], y))
    if len(labels) < 2:
        return [], [], 0
    latest = sum(1 for c in cos if _sales(c, labels[-1]) is not None)
    floor = max(D.MIN_BASE, -(-latest // 2))
    best = ([], [])
    for start in range(max(0, len(labels) - YEARS_MAX), len(labels) - 1):
        span = labels[start:]
        keep = [c for c in cos if all(_sales(c, yr) is not None for yr in span)]
        if len(keep) >= floor and len(span) > len(best[0]):
            best = (span, keep)
    years, keep = best
    if len(years) < 2:
        return [], [], 0
    return years, [sum(_sales(c, yr) for c in keep) for yr in years], len(keep)


def part_growth(v: dict, parts: list, years: list) -> list[tuple[str, float, int]]:
    """[(part, revenue growth a year over the run of years, companies)] for each part with at least MIN_BASE companies reporting the first
    and the last year of `years`, their revenue added together (a compound rate between the two years)."""
    if len(years) < 2:
        return []
    out = []
    for x in parts:
        keep = [c for c in _unit_cos(v, [x]) if _sales(c, years[0]) and _sales(c, years[-1]) is not None]
        if len(keep) < D.MIN_BASE:
            continue
        a, b = sum(_sales(c, years[0]) for c in keep), sum(_sales(c, years[-1]) for c in keep)
        if a > 0 and b > 0:
            out.append((x["layer"], round(((b / a) ** (1 / (len(years) - 1)) - 1) * 100, 1), len(keep)))
    return out


def part_desc(x: dict, primer: dict, kind: str) -> tuple[str, str]:
    """(what a part does, where the words are from: "primer" | "map" | "kind"): the primer's line, else the map's description (when it says
    more than the part's name), else the kind of business's own line (StratLab's general background)."""
    p = (primer.get("parts") or {}).get(GP.norm(x["layer"])) or {}
    if p.get("what"):
        return p["what"], "primer"
    desc = clean(x.get("description") or "", 150)
    if desc and GP.norm(desc) not in (GP.norm(x["layer"]), *(GP.norm(h_) for h_ in x.get("_halves") or [])):
        return desc, "map"          # a description that only repeats the part's name (or a half's) says nothing more
    return KINDS[kind][1], "kind"


def fit_icons(items: list, box: tuple, cols: int, title: str | None = None, sizes=(13, 12, BODY_MIN), keep_min: int = 1) -> tuple[list, float]:
    """An icon grid's items and the size at which all of them show whole in the box: the largest size that holds them; else each item's
    last line ("sub", then "text") a whole part shorter at a time, the longest first; else the last items left off (at least keep_min)."""
    items = [dict(it) for it in items]
    b = {"box": box, "cols": cols, "items": items, **({"title": title} if title else {})}
    for s_ in sizes:
        if D.icons_layout(b, s_)[1]:
            return items, s_
    s_ = sizes[-1]
    for _ in range(80):
        if D.icons_layout(b, s_)[1]:
            return items, s_
        cands = [(len(it.get(k) or ""), i, k) for i, it in enumerate(items) for k in ("sub", "text") if it.get(k)]
        cut = False
        for _n_, i, k in sorted(cands, reverse=True):
            got = D._shorter(items[i][k])
            if got:
                items[i][k] = got
                cut = True
                break
        if not cut:
            break
    while len(items) > keep_min and not D.icons_layout(b, s_)[1]:
        items.pop()
        b["items"] = items
    return items, s_


def fit_lanes(lanes: list, box: tuple, sizes=(12, BODY_MIN)) -> tuple[list, float] | None:
    """The size at which these lanes show whole in the box (each step's line a whole part shorter where needed), or None."""
    lanes = [{**ln, "steps": [dict(s_) for s_ in ln.get("steps") or []]} for ln in lanes]
    b = {"box": box, "items": lanes}
    for s_ in sizes:
        if D.lanes_layout(b, s_)[1]:
            return lanes, s_
    for _ in range(60):
        cands = [(len(st.get("text") or ""), i, j) for i, ln in enumerate(lanes) for j, st in enumerate(ln["steps"]) if st.get("text")]
        done = False
        for _n_, i, j in sorted(cands, reverse=True):
            got = D._shorter(lanes[i]["steps"][j]["text"])
            if got:
                lanes[i]["steps"][j]["text"] = got
                done = True
                break
        if not done:
            break
        if D.lanes_layout(b, sizes[-1])[1]:
            return lanes, sizes[-1]
    return None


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
            ts = fit([it["text"]], iw, room, 14, BODY_MIN)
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
        lab = self.label(label, BODY_MIN, w - 0.34 - rw, 1)
        self.text(x + 0.24, yy, w - 0.3 - rw, max(0.26, len(wrap(lab, BODY_MIN, w - 0.34 - rw)) * _lh(BODY_MIN)), [lab], BODY_MIN, color=INK2)
        self.text(x + w - rw, yy, rw, 0.26, [right], BODY_MIN, color=INK, bold=True, align="right")


def node_title(title: str, iw: float) -> tuple[float, int]:
    """(size, lines) a part's name takes under its stop: whole on two lines at 12 pt, else at 11 pt on up to three (eight parts leave each
    an inch and a half)."""
    # deck177 (the live Defence guide: "Precision aerospace components…" under its stop, an empty half-page below): a fourth and fifth line
    # before a shorter form, and the name whole on as many lines as it takes before any of it is cut
    sizes = ((12, 2), (BODY_MIN, 2), (BODY_MIN, 3), (BODY_MIN, 4), (BODY_MIN, 5))
    for ts, tl in sizes:              # the whole name first ("(larger)" and "(smaller)" tell two parts apart), then a shorter form
        if D._holds(title, ts, iw, tl, True):
            return ts, tl
    for ts, tl in sizes:
        if not D.short_label(title, ts, iw, tl, True).endswith("…"):
            return ts, tl
    return BODY_MIN, max(1, len(wrap(D.whole_label(title, BODY_MIN, iw, 5, True), BODY_MIN, iw, True)))


def nodes_fit(items: list, w: float, h: float) -> list:
    """The chain's items with each plain line short enough to show whole in its column at 11 pt (a sentence at a time, then none)."""
    n = max(1, len(items))
    iw = w / n - 0.16
    out = []
    for it in items:
        ts, tl = node_title(it["title"], iw)
        th = len(wrap(D.whole_label(it["title"], ts, iw, tl, True), ts, iw, True)) * _lh(ts)
        room = h - 0.46 - 0.14 - th
        text = it.get("text") or ""
        while text and len(wrap(text, BODY_MIN, iw)) * _lh(BODY_MIN) > room:
            text = D._shorter(text) or ""
        out.append({**it, "text": text})
    return out


# ---------- guide183: how the money flows, every flow drawn ----------
# (the live Pharma, Automotive and FMCG guides, 11 Dec: deck.b_moneymap draws only the arrows that touch the centre box, so Patients, Vehicle
# buyers and Consumers stood with no arrow and their payments went to a footnote): the actors in columns, each payer to the left of whom it
# pays (Patients, then Chemists, then Distributors, then the companies in the middle, then their suppliers), one level arrow a payment on a
# row of its own in each gap it crosses, every one of the primer's flows drawn and nothing drawn over anything else (flowmap_problems).
FM_NAME, FM_HUB = 12, 14            # an actor's name, the centre's name
FM_GAP = 1.1                        # the least room between two columns: an arrow and the words of what it pays for
FM_NODE_MIN = 1.15                  # the narrowest an actor's box may be
FM_LABEL_LINES = 3                  # what a payment is for, at most this many lines beside its arrow


def _low(t: str) -> str:
    """A name in the middle of a sentence: its first letter small, an acronym ("IT services firms", "FMCG companies") kept as it is."""
    t = str(t or "")
    first = t.split(" ")[0] if t else ""
    return t if (len(first) > 1 and first[1:2].isupper()) or first.isupper() else t[:1].lower() + t[1:]


def flow_groups(flows: list) -> list[dict]:
    """The flows as arrows: flows between the same two actors the same way are one arrow, what each pays for said in turn ("Interest on
    loans; fees and card charges"). [{"a", "b", "text", "n"}], a paying b."""
    out, at = [], {}
    for f in flows or []:
        a, b = f.get("a"), f.get("b")
        if a is None or b is None or a == b:
            continue
        if (a, b) in at:
            g = out[at[(a, b)]]
            g["text"], g["n"] = f"{g['text']}; {_low(f['text'])}", g["n"] + 1
        else:
            at[(a, b)] = len(out)
            out.append({"a": a, "b": b, "text": str(f.get("text") or ""), "n": 1})
    return out


def flow_ranks(n: int, groups: list) -> dict[int, int]:
    """Each actor's column, the centre (0) at 0: who pays the centre on its left (-1), whom it pays on its right (+1), an actor paid and
    paying in turn on the side with fewer; then each other actor beside those it deals with (Patients left of the Chemists they pay), each
    payer further out than whom it pays on the left and each payee further out than who pays it on the right."""
    rank = {0: 0}
    both = []
    for i in range(1, n):
        pin = sum(1 for g in groups if g["a"] == i and g["b"] == 0)
        pout = sum(1 for g in groups if g["a"] == 0 and g["b"] == i)
        if pin or pout:
            if pin == pout:
                both.append(i)
            else:
                rank[i] = -1 if pin > pout else 1
    for i in both:
        left, right = sum(1 for r in rank.values() if r < 0), sum(1 for r in rank.values() if r > 0)
        rank[i] = -1 if left <= right else 1
    for _ in range(n):
        new = {}
        for i in range(1, n):
            if i in rank:
                continue
            props = [rank[g["b"]] - 1 for g in groups if g["a"] == i and g["b"] in rank] + \
                    [rank[g["a"]] + 1 for g in groups if g["b"] == i and g["a"] in rank]
            if props:
                new[i] = min(props, key=lambda r: (abs(r), r))
        if not new:
            break
        rank.update(new)
    for i in range(1, n):
        rank.setdefault(i, 0)
    pairs = {(g["a"], g["b"]) for g in groups}
    for _ in range(2 * n):                       # payers further out on the left, payees further out on the right
        moved = False
        for g in groups:
            a, b = g["a"], g["b"]
            if 0 in (a, b):
                continue
            ra, rb = rank[a], rank[b]
            two_way = (b, a) in pairs
            if ra < 0 and rb <= 0 and (ra == rb if two_way else ra >= rb):
                rank[a], moved = rb - 1, True
            elif rb > 0 and ra >= 0 and (ra == rb if two_way else rb <= ra):
                rank[b], moved = ra + 1, True
        if not moved:
            break
    cols = sorted(set(rank.values()))           # no empty column between two drawn ones
    lefts, rights = [r for r in cols if r < 0], [r for r in cols if r > 0]
    at = {r: -(len(lefts) - k) for k, r in enumerate(lefts)} | {r: k + 1 for k, r in enumerate(rights)} | {0: 0}
    return {i: at[r] for i, r in rank.items()}


_WRAPS: dict = {}


def _wrap(text, size, width, bold=False) -> list:
    key = (text, size, round(width, 3), bold)
    if key not in _WRAPS:
        if len(_WRAPS) > 4000:
            _WRAPS.clear()
        _WRAPS[key] = wrap(text, size, width, bold)
    return _WRAPS[key]


def _rects_meet(a, b, pad=0.0) -> bool:
    return a[0] < b[0] + b[2] + pad and b[0] < a[0] + a[2] + pad and a[1] < b[1] + b[3] + pad and b[1] < a[1] + a[3] + pad


def _seg_meets(p, q, r) -> bool:
    """Whether the segment p-q passes through the rectangle r (x, y, w, h) (Liang-Barsky clipping)."""
    x0, y0 = p
    dx, dy = q[0] - p[0], q[1] - p[1]
    t0, t1 = 0.0, 1.0
    for pp, qq in ((-dx, x0 - r[0]), (dx, r[0] + r[2] - x0), (-dy, y0 - r[1]), (dy, r[1] + r[3] - y0)):
        if abs(pp) < 1e-12:
            if qq < 0:
                return False
            continue
        t = qq / pp
        if pp < 0:
            t0 = max(t0, t)
        else:
            t1 = min(t1, t)
        if t0 > t1:
            return False
    return True


def flowmap_frame(b: dict) -> dict | None:
    """What the money-flow picture's rows are laid out in, whatever the rows: each actor's column (flow_ranks), the columns' places and
    widths, each actor's name and role as they wrap, and the arrows ({"lft", "rgt", "flows": [one group, or a pair of opposite ones],
    "gaps": the gaps between columns it crosses, "between": the columns it passes, "lines": each flow's words as they wrap}); None when the
    columns or a name can't be drawn whole in the box."""
    x, y, w, h = D._map_box(b)
    items = b.get("items") or []
    n = len(items)
    groups = flow_groups(b.get("flows"))
    if n < 2 or not groups:
        return None
    also = [str(t) for t in b.get("also") or []]
    also_h = (sum(len(_wrap(t, BODY_MIN, w)) for t in also) * _lh(BODY_MIN) + 0.12) if also else 0.0
    rank = flow_ranks(n, groups)
    cols = sorted(set(rank.values()))
    C = len(cols)
    if C < 2:
        return None
    hw = min(2.3, max(1.5, w * 0.19))
    nw = min(2.1, (w - hw - (C - 1) * FM_GAP) / (C - 1))
    if nw < FM_NODE_MIN:
        return None
    gap = (w - hw - (C - 1) * nw) / (C - 1)
    colx, xx = {}, x
    for r in cols:
        colx[r] = xx
        xx += (hw if r == 0 else nw) + gap
    wd = {0: hw} | {i: min(nw, hw) if rank[i] == 0 else nw for i in range(1, n)}      # an actor in the middle column no wider than the centre
    name_h, role_of = {}, {}
    for i in range(1, n):
        lines = _wrap(items[i]["title"], FM_NAME, wd[i] - 0.2, True)
        if len(lines) > 3 or any(D._width(t, FM_NAME, True) > wd[i] - 0.2 + 0.01 for t in items[i]["title"].split()):
            return None
        name_h[i] = max(0.5, len(lines) * _lh(FM_NAME) + 0.22)
        role = str(items[i].get("text") or "") if b.get("roles", True) else ""
        while role and len(_wrap(role, BODY_MIN, wd[i])) > 3:
            role = D._shorter(role) or ""
        role_of[i] = role
    hub_lines = _wrap(items[0]["title"], FM_HUB, hw - 0.24, True)
    if len(hub_lines) > 3:
        return None
    name_h[0], role_of[0] = len(hub_lines) * _lh(FM_HUB) + 0.4, ""
    rh = {i: (len(_wrap(role_of[i], BODY_MIN, wd[i])) * _lh(BODY_MIN) if role_of[i] else 0.0) for i in range(n)}
    lw = gap - 0.16
    arrows, done = [], set()
    for g in groups:
        a, c = g["a"], g["b"]
        if (a, c) in done:
            continue
        done |= {(a, c), (c, a)}
        if rank[a] == rank[c]:
            return None
        back = next((g2 for g2 in groups if g2["a"] == c and g2["b"] == a), None)
        lft, rgt = (a, c) if rank[a] < rank[c] else (c, a)
        fl = [g] + ([back] if back else [])
        lines = [_wrap(f["text"], BODY_MIN, lw) for f in fl]
        if any(len(ls) > FM_LABEL_LINES for ls in lines) or any(D._width(t, BODY_MIN) > lw + 0.01 for f in fl for t in f["text"].split()):
            return None
        arrows.append({"lft": lft, "rgt": rgt, "flows": fl, "lines": lines,
                       "gaps": [r for r in cols if rank[lft] <= r < rank[rgt]], "between": [r for r in cols if rank[lft] < r < rank[rgt]]})
    return {"area": (x, y, w, h - also_h), "items": items, "n": n, "rank": rank, "cols": cols, "colx": colx, "wd": wd, "gap": gap,
            "name_h": name_h, "role_of": role_of, "rh": rh, "arrows": arrows, "also": also, "also_box": (x, y + h - also_h + 0.12, w, also_h - 0.12)}


def _fm_spans(fr: dict, rows: list) -> dict:
    """{actor: (first row, last row)} of the arrows given rows so far (rows[k] None: not yet)."""
    sp: dict = {}
    for a, r in zip(fr["arrows"], rows):
        if r is None:
            continue
        for i in (a["lft"], a["rgt"]):
            lo, hi = sp.get(i, (r, r))
            sp[i] = (min(lo, r), max(hi, r))
    return sp


def _fm_clear(fr: dict, rows: list) -> bool:
    """Whether these rows (some None) keep the picture clear: one arrow a row in each gap between two columns, the actors of a column apart,
    and no arrow through an actor of a column it passes."""
    used: dict = {}
    for a, r in zip(fr["arrows"], rows):
        if r is None:
            continue
        for gp in a["gaps"]:
            if (gp, r) in used:
                return False
            used[(gp, r)] = True
    sp = _fm_spans(fr, rows)
    rank = fr["rank"]
    by: dict = {}
    for i, s_ in sp.items():
        by.setdefault(rank[i], []).append(s_)
    for spans in by.values():
        spans.sort()
        if any(spans[k][1] >= spans[k + 1][0] for k in range(len(spans) - 1)):
            return False
    for a, r in zip(fr["arrows"], rows):
        if r is not None and any(lo <= r <= hi for c in a["between"] for lo, hi in by.get(c, ())):
            return False
    return True


def flowmap_bands(fr: dict, rows: list) -> list | None:
    """Each row's room above and under its arrows: the words over the first arrow of a row, under a pair's second, half of each actor's box
    that starts or ends on the row, and an actor's role under its box. [(above, below)]."""
    R = max(rows) + 1
    above, below = [0.3] * R, [0.3] * R
    lab = _lh(BODY_MIN)
    for a, r in zip(fr["arrows"], rows):
        pair = len(a["flows"]) > 1
        above[r] = max(above[r], len(a["lines"][0]) * lab + 0.05 + (0.12 if pair else 0))
        if pair:
            below[r] = max(below[r], len(a["lines"][1]) * lab + 0.06 + 0.12)
    for i, (lo, hi) in _fm_spans(fr, rows).items():
        if i == 0:
            continue
        above[lo] = max(above[lo], fr["name_h"][i] / 2)
        below[hi] = max(below[hi], fr["name_h"][i] / 2 + (0.06 + fr["rh"][i] if fr["role_of"][i] else 0))
    return list(zip(above, below))


FM_BAND_GAP = 0.14


def flowmap_rows(fr: dict) -> list | None:
    """The row each arrow is drawn on: the picture clear (_fm_clear), its rows fitting the box's height (flowmap_bands), the fewest rows,
    then the shortest boxes, then the actors kept in the primer's order; None when no rows do."""
    import itertools
    A = len(fr["arrows"])
    x, y, w, H = fr["area"]
    lb = max([sum(1 for a in fr["arrows"] if gp in a["gaps"]) for gp in fr["cols"]] +
             [sum(1 for i in range(fr["n"]) if fr["rank"][i] == c) for c in fr["cols"]] + [1])
    budget = [40000]
    lab = _lh(BODY_MIN)
    need = [(len(a["lines"][0]) * lab + 0.05 + (0.12 if len(a["flows"]) > 1 else 0),
             len(a["lines"][1]) * lab + 0.18 if len(a["flows"]) > 1 else 0.0) for a in fr["arrows"]]

    def low_tall(rows, R):                          # the least height these rows can take: their words alone, every row at least its floor
        up, down = [0.3] * R, [0.3] * R
        for (u, d), r in zip(need, rows):
            if r is not None:
                up[r], down[r] = max(up[r], u), max(down[r], d)
        return sum(up) + sum(down) + FM_BAND_GAP * (R - 1)
    for R in range(lb, A + 1):
        if low_tall([None] * A, R) > H + 1e-6:
            break
        best = [None]

        def cost(rows):
            sp = _fm_spans(fr, rows)
            bands = flowmap_bands(fr, rows)
            tall = sum(a_ + b_ for a_, b_ in bands) + FM_BAND_GAP * (len(bands) - 1)
            if tall > H + 1e-6:
                return None
            order = sum(1 for c in fr["cols"] for i, j in itertools.combinations(sorted(k for k in sp if fr["rank"][k] == c), 2) if sp[i][0] > sp[j][0])
            return (sum(hi - lo for lo, hi in sp.values()), order, tall)

        def dfs(k, rows):
            if budget[0] <= 0 or (best[0] and best[0][0][:2] == (0, 0)):
                return
            budget[0] -= 1
            if best[0] and sum(hi - lo for lo, hi in _fm_spans(fr, rows).values()) > best[0][0][0]:
                return                              # taller boxes than the best already found, whatever the rest
            if low_tall(rows, R) > H + 1e-6:
                return
            if k == A:
                c_ = cost(rows)
                if c_ is not None and (best[0] is None or c_ < best[0][0]):
                    best[0] = (c_, list(rows))
                return
            for r in range(R):
                rows[k] = r
                if _fm_clear(fr, rows):
                    dfs(k + 1, rows)
                rows[k] = None
        dfs(0, [None] * A)
        if best[0]:
            return best[0][1]
    return None


def flowmap_geometry(b: dict, rows: list | None = None) -> dict | None:
    """Where every part of the money-flow picture goes, every arrow level on its row (flowmap_rows when `rows` is None): {"boxes": {i: (x,
    y, w, h)}, "roles": {i: (text, box)}, "hub_role", "arrows": [{"from", "to", "label", "box", "on_line", "of"}], "also", "also_box",
    "rows", "area"}; None when it can't be drawn whole."""
    fr = flowmap_frame(b)
    if fr is None:
        return None
    if rows is None or len(rows) != len(fr["arrows"]) or not all(isinstance(r, int) and r >= 0 for r in rows) or not _fm_clear(fr, rows):
        rows = flowmap_rows(fr)
        if rows is None:
            return None
    x, y, w, H = fr["area"]
    bands = flowmap_bands(fr, rows)
    R = len(bands)
    tall = sum(a_ + b_ for a_, b_ in bands) + FM_BAND_GAP * (R - 1)
    if tall > H + 1e-6:
        return None
    spare = H - tall
    step = min(0.6, spare / (R + 1))                # the rows spread a little over the box, the rest kept above and under
    top = y + (spare - step * (R - 1)) / 2
    ys, yy = [], top
    for a_, b_ in bands:
        ys.append(yy + a_)
        yy += a_ + b_ + FM_BAND_GAP + step
    sp = _fm_spans(fr, rows)
    items, colx, wd, rank = fr["items"], fr["colx"], fr["wd"], fr["rank"]
    boxes = {}
    for i, (lo, hi) in sp.items():
        if i == 0:
            continue
        hh = fr["name_h"][i]
        boxes[i] = (colx[rank[i]] + ((wd[0] - wd[i]) / 2 if rank[i] == 0 else 0), ys[lo] - hh / 2, wd[i], ys[hi] - ys[lo] + hh)
    lo, hi = sp.get(0, (0, R - 1))
    mids = [boxes[i] for i in boxes if rank[i] == 0]
    h_top = max([y] + [m[1] + m[3] + (0.06 + fr["rh"][i] if fr["role_of"][i] else 0) + 0.2 for i, m in ((i, boxes[i]) for i in boxes if rank[i] == 0)
                       if m[1] < ys[lo]])
    h_bot = min([y + H] + [m[1] - 0.2 for m in mids if m[1] > ys[hi]])
    if h_bot - h_top < fr["name_h"][0] or h_top > ys[lo] - 0.15 or h_bot < ys[hi] + 0.15:
        return None
    boxes[0] = (colx[0], h_top, wd[0], h_bot - h_top)
    roles = {i: (fr["role_of"][i], (boxes[i][0], boxes[i][1] + boxes[i][3] + 0.06, wd[i], fr["rh"][i])) for i in boxes if i and fr["role_of"][i]}
    out_arrows = []
    lab = _lh(BODY_MIN)
    for a, r in zip(fr["arrows"], rows):
        L, Rb = boxes[a["lft"]], boxes[a["rgt"]]
        x1, x2 = L[0] + L[2] + 0.05, Rb[0] - 0.05
        pair = len(a["flows"]) > 1
        first = a["gaps"][0] if a["flows"][0]["a"] == a["lft"] else a["gaps"][-1]        # the words in the gap nearest the payer
        gx0 = colx[first] + (wd[0] if first == 0 else fr["wd"].get(next((i for i in range(1, fr["n"]) if rank[i] == first), 0), wd[0]))
        gx1 = gx0 + fr["gap"]
        cx = (gx0 + gx1) / 2
        for k, (f, lines) in enumerate(zip(a["flows"], a["lines"])):
            ya = ys[r] + ((-0.12 if k == 0 else 0.12) if pair else 0.0)
            p, q = (x1, ya), (x2, ya)
            tw = max(D._width(t, BODY_MIN) for t in lines) + 0.08
            th = len(lines) * lab
            box = (cx - tw / 2, ya - 0.05 - th if k == 0 else ya + 0.06, tw, th)
            out_arrows.append({"from": p if f["a"] == a["lft"] else q, "to": q if f["a"] == a["lft"] else p, "label": f["text"], "box": box,
                               "on_line": False, "of": (f["a"], f["b"])})
    return {"boxes": boxes, "roles": roles, "arrows": out_arrows, "also": fr["also"], "also_box": fr["also_box"], "rows": rows,
            "area": (x, y, w, H), "hub_role": str(items[0].get("text") or "")}


def flowmap_problems(lay: dict) -> list[str]:
    """What is drawn over something else on the money-flow picture: two arrows' words over each other, words over a box, a role or another
    arrow, an arrow through a box it doesn't join, two arrows along one line, a box outside the picture. [] when nothing is."""
    out = []
    x, y, w, H = lay["area"]
    boxes, arrows = lay["boxes"], lay["arrows"]
    solid = [(i, bx) for i, bx in boxes.items()] + [(i, rb) for i, (_t, rb) in lay["roles"].items()]
    for i, bx in boxes.items():
        if bx[1] < y - 0.01 or bx[1] + bx[3] > y + H + 0.01 or bx[0] < x - 0.01 or bx[0] + bx[2] > x + w + 0.01:
            out.append(f"box {i} outside the picture")
    for k, (i, a) in enumerate(solid):
        for j, b_ in solid[k + 1:]:
            if i != j and _rects_meet(a, b_, -0.02):
                out.append(f"boxes {i} and {j} meet")
    for k, a in enumerate(arrows):
        seg = (a["from"], a["to"])
        for i, bx in solid:
            inner = (bx[0] + 0.02, bx[1] + 0.02, bx[2] - 0.04, bx[3] - 0.04)
            if i not in a["of"] and _seg_meets(*seg, inner):
                out.append(f"arrow {a['label']!r} through box {i}")
            if _rects_meet(a["box"], bx, -0.01):
                out.append(f"words {a['label']!r} over box {i}")
        for b_ in arrows[k + 1:]:
            if _rects_meet(a["box"], b_["box"], 0.02):
                out.append(f"words {a['label']!r} and {b_['label']!r} meet")
            seg2 = (b_["from"], b_["to"])
            pad = (b_["box"][0] - 0.02, b_["box"][1] - 0.02, b_["box"][2] + 0.04, b_["box"][3] + 0.04)
            if _seg_meets(*seg, pad):
                out.append(f"arrow {a['label']!r} through the words {b_['label']!r}")
            pad = (a["box"][0] - 0.02, a["box"][1] - 0.02, a["box"][2] + 0.04, a["box"][3] + 0.04)
            if _seg_meets(*seg2, pad):
                out.append(f"arrow {b_['label']!r} through the words {a['label']!r}")
            (p1, p2), (p3, p4) = seg, seg2
            flat = abs(p1[1] - p2[1]) < 1e-6 and abs(p3[1] - p4[1]) < 1e-6
            if flat and abs(p1[1] - p3[1]) < 0.18 and min(max(p1[0], p2[0]), max(p3[0], p4[0])) - max(min(p1[0], p2[0]), min(p3[0], p4[0])) > 0.05 \
                    and set(a["of"]) != set(b_["of"]):
                out.append(f"arrows {a['label']!r} and {b_['label']!r} along one line")
            for e1 in (a["to"], a["from"]):
                for e2 in (b_["to"], b_["from"]):
                    if abs(e1[0] - e2[0]) < 0.06 and abs(e1[1] - e2[1]) < 0.14 and set(a["of"]) != set(b_["of"]):
                        out.append(f"arrows {a['label']!r} and {b_['label']!r} meet at one point")
    return out


def flowmap_search(b: dict) -> list | None:
    """The rows of a money-flow picture with nothing drawn over anything else (flowmap_geometry, then flowmap_problems); None when there
    are none."""
    lay = flowmap_geometry(b)
    return lay["rows"] if lay is not None and not flowmap_problems(lay) else None


def _b_flowmap(self, b):
    """guide183: how the money flows (flowmap_geometry): the actors in columns, payers to the left of whom they pay, an arrow a payment with
    what it is for beside it, every flow drawn. The layout check (Probe) lists anything drawn over anything else."""
    if b.get("title") or b.get("how"):
        self._title_box(b)
    lay = flowmap_geometry(b, b.get("arrow_rows"))
    if lay is None:
        if hasattr(self, "note"):
            self.note("overlap", "the money-flow picture can't be drawn whole", "")
        return
    if hasattr(self, "note"):
        for p in flowmap_problems(lay)[:3]:
            self.note("overlap", f"the money-flow picture: {p}", "")
    items = b["items"]
    for a in lay["arrows"]:
        D._arrow(self, *a["from"], *a["to"], INK2)
    for a in lay["arrows"]:
        bx = a["box"]
        if a["on_line"]:                            # words on a slanted arrow: on a patch of the page's colour, so the line doesn't run through them
            self.rect(bx[0] - 0.03, bx[1] - 0.02, bx[2] + 0.06, bx[3] + 0.04, D.PAPER, radius=0.04)
        self.text(bx[0], bx[1], bx[2], bx[3], [a["label"]], BODY_MIN, color=INK2, align="center")
    hx, hy, hw, hh = lay["boxes"][0]
    self.rect(hx, hy, hw, hh, BLUE, radius=0.1)
    name, role = items[0]["title"], lay["hub_role"]
    nh = len(wrap(name, FM_HUB, hw - 0.24, True)) * _lh(FM_HUB)
    while role and len(wrap(role, BODY_MIN, hw - 0.3)) * _lh(BODY_MIN) > max(0.0, hh - nh - 0.45):
        role = D._shorter(role) or ""
    rh = len(wrap(role, BODY_MIN, hw - 0.3)) * _lh(BODY_MIN) if role else 0
    ty = hy + hh / 2 - (nh + (rh + 0.1 if role else 0)) / 2
    self.text(hx + 0.12, ty, hw - 0.24, nh, [name], FM_HUB, color=WHITE, bold=True, align="center")
    if role:
        self.text(hx + 0.15, ty + nh + 0.1, hw - 0.3, rh, [role], BODY_MIN, color=BLUE_SOFT, align="center")
    for k, i in enumerate(sorted(i for i in lay["boxes"] if i)):
        nx, ny, nw, nh_ = lay["boxes"][i]
        th = len(wrap(items[i]["title"], FM_NAME, nw - 0.2, True)) * _lh(FM_NAME)
        self.rect(nx, ny, nw, nh_, CAT[(k + 1) % len(CAT)], radius=0.08)
        self.text(nx + 0.1, ny + (nh_ - th) / 2, nw - 0.2, th, [items[i]["title"]], FM_NAME, color=WHITE, bold=True, align="center")
    for i, (role, (rx, ry, rw, rh_)) in lay["roles"].items():
        self.text(rx, ry, rw, rh_, [role], BODY_MIN, color=MUTED, align="center")
    if lay["also"]:
        ax, ay, aw, ah = lay["also_box"]
        self.text(ax, ay, aw, ah, lay["also"], BODY_MIN, color=INK2, gap=0)


# ---------- guide183: a line chart whose value labels never run into its axis ----------
# (the live Telecom guide's margins chart, 11 Dec: the net-margin labels "−14.5%", "−14.1%" and "−12.2%" printed over the years, the chart's
# axis drawn at zero): the years in a row of their own under the plot, each value's label above its point (the lower series' below), the
# plot's top and foot kept clear for them, the axis ticks at the left.
def trend_layout(b: dict) -> dict | None:
    """Where the line chart's parts go: {"plot", "ticks": [(value, label, y)], "cats": [(label, x)], "cat_y", "points": [[(x, y) | None]],
    "labels": [(text, box, color)], "legend": [(name, color, x)], "Y"}; None with no series of two points or more."""
    x, y, w, h = D._map_box(b)
    series = [s_ for s_ in b.get("series") or [] if sum(1 for v_ in s_[1] if v_ is not None) >= 2]
    cats = [str(c) for c in b.get("cats") or []]
    if not series or len(cats) < 2:
        return None
    f = D._fmt(b.get("fmt", "pct"))[0]
    vals = [v_ for s_ in series for v_ in s_[1] if v_ is not None]
    lo, hi = min(vals), max(vals)
    pad = (hi - lo) * 0.08 or abs(hi) * 0.1 or 1.0
    ts = D.nice_ticks(lo - pad, hi + pad, 4)
    tf = D.tick_fmt(b.get("fmt", "pct"), ts)
    tick_w = max(D._width(tf(t), BODY_MIN) for t in ts) + 0.12
    leg_h, cat_h, lab = 0.34, 0.3, _lh(BODY_MIN)
    px, py, pw, ph = x + tick_w, y + leg_h, w - tick_w - 0.05, h - leg_h - cat_h
    if pw < 1.5 or ph < 1.0:
        return None
    m = lab + 0.12                                  # the plot's top and foot kept for the labels above and below its points
    t0, t1 = ts[0], ts[-1]
    Y = lambda v: py + m + (t1 - v) / ((t1 - t0) or 1) * (ph - 2 * m)      # noqa: E731
    n = len(cats)
    X = lambda i: px + (i + 0.5) * pw / n      # noqa: E731
    shown = D.axis_labels(cats, pw, BODY_MIN)
    points = [[(X(i), Y(v_)) if v_ is not None else None for i, v_ in enumerate(s_[1])] for s_ in series]
    labels = []
    for i in range(n):
        here = sorted([(s_[1][i], k) for k, s_ in enumerate(series) if i < len(s_[1]) and s_[1][i] is not None], reverse=True)
        for rank_, (v_, k) in enumerate(here):
            text = f(v_)
            tw = D._width(text, BODY_MIN) + 0.06
            below = rank_ == len(here) - 1 and len(here) > 1
            ly = Y(v_) + 0.07 if below else Y(v_) - 0.07 - lab
            labels.append((text, (X(i) - tw / 2, ly, tw, lab), series[k][2]))
    legend, lx = [], px
    for name, _vals, col, *_ in series:
        legend.append((name, col, lx))
        lx += 0.24 + D._width(name, BODY_MIN) + 0.3
    return {"plot": (px, py, pw, ph), "ticks": [(t, tf(t), Y(t)) for t in ts], "cats": [(c, X(i)) for i, c in enumerate(shown)],
            "cat_y": py + ph + 0.05, "points": points, "labels": labels, "legend": legend, "series": series, "box": (x, y, w, h)}


def trend_problems(lay: dict) -> list[str]:
    """Two value labels over each other, a label out of its plot (onto the years or the legend), the legend past the chart's width."""
    out = []
    px, py, pw, ph = lay["plot"]
    boxes = [bx for _t, bx, _c in lay["labels"]]
    for k, a in enumerate(boxes):
        if a[1] < py - 0.01 or a[1] + a[3] > py + ph + 0.01 or a[0] < px - 0.3 or a[0] + a[2] > px + pw + 0.3:
            out.append(f"a value label out of the plot: {lay['labels'][k][0]}")
        for b_ in boxes[k + 1:]:
            if _rects_meet(a, b_, 0.0):
                out.append("two value labels meet")
    x, y, w, h = lay["box"]
    if lay["legend"] and lay["legend"][-1][2] + 0.24 + D._width(lay["legend"][-1][0], BODY_MIN) > x + w + 0.01:
        out.append("the legend runs past the chart")
    return out


def _b_trend(self, b):
    """guide183: a line chart drawn from the shared primitives (trend_layout), the years under the plot and every value's label clear of
    them and of each other. The layout check (Probe) lists any label over another."""
    if b.get("title") or b.get("how"):
        self._title_box(b)
    lay = trend_layout(b)
    if lay is None:
        return
    if hasattr(self, "note"):
        for p in trend_problems(lay)[:2]:
            self.note("overlap", f"{b.get('title') or 'a line chart'}: {p}", "")
    px, py, pw, ph = lay["plot"]
    for name, col, lx in lay["legend"]:
        self.rect(lx, py - 0.3, 0.16, 0.16, col, radius=0.02)
        self.text(lx + 0.22, py - 0.34, D._width(name, BODY_MIN) + 0.1, 0.24, [name], BODY_MIN, color=INK2)
    for t, s_, ty in lay["ticks"]:
        self.line(px, ty, px + pw, ty, D.LINE2 if abs(t) < 1e-9 else D.LINE, 1.0 if abs(t) < 1e-9 else 0.5)
        self.text(px - (D._width(s_, BODY_MIN) + 0.12), ty - _lh(BODY_MIN) / 2, D._width(s_, BODY_MIN) + 0.06, _lh(BODY_MIN), [s_], BODY_MIN,
                  color=MUTED, align="right")
    for c, cx in lay["cats"]:
        if c:
            cw = D._width(c, BODY_MIN) + 0.08
            self.text(cx - cw / 2, lay["cat_y"], cw, 0.24, [c], BODY_MIN, color=INK2, align="center")
    for (name, _vals, col, *_), pts in zip(lay["series"], lay["points"]):
        prev = None
        for pt in pts:
            if pt and prev:
                self.line(prev[0], prev[1], pt[0], pt[1], col, 2.25)
            prev = pt or prev
        for pt in pts:
            if pt:
                self.rect(pt[0] - 0.045, pt[1] - 0.045, 0.09, 0.09, col, radius=0.045)
    for text, (lx, ly, lw, lh), col in lay["labels"]:
        self.text(lx, ly, lw, lh, [text], BODY_MIN, color=INK2, align="center")


# the guide's own pictures on the shared canvas (both files and the layout check draw them); deck.py's own blocks are left as they are
for _kind, _draw in (("b_nodes", _b_nodes), ("b_dots", _b_dots), ("b_flowmap", _b_flowmap), ("b_trend", _b_trend)):
    if not hasattr(D.Canvas, _kind):
        setattr(D.Canvas, _kind, _draw)


# ---------- the industry's own measures: StratLab's stored figures for them ----------
RATE_IDS = {"yield_km", "yield_mile", "arpob", "cem_realisation", "cem_ebitda_t", "arr", "adr", "revpar_in", "revpar_us", "book_to_bill", "take_rate"}


def kpi_figure(v: dict, fid: str, parts: list) -> str:
    """What StratLab stores for one of the industry's measures (a metric_registry id), in words: the median of the companies that state
    it where three or more do and it is a share or a rate (never a size: companies differ in size), else up to three companies' own
    figures, else "" when none is stored. Figures only from the companies' own documents and filings (sector_ops, sector_metrics)."""
    from .intel import metric_registry as registry
    from .intel import sector_ops
    from .intel.theme_data import stat
    if not fid or fid not in registry.BY_ID:
        return ""
    reg = registry.BY_ID[fid]
    unit = v.get("unit") or ("$ million" if v.get("region") == "US" else "₹ crore")
    syms = {c.get("symbol"): D.clean_name(c.get("name") or c.get("symbol") or "") for x in parts for c in confirmed(x)}
    got: dict = {}
    for pid, prof in (((v.get("sections") or {}).get("ops") or {}).get("profiles") or {}).items():
        if pid not in sector_ops.BY_PROFILE:
            continue
        for sym, f in sector_ops.merged_figs(pid, prof, v.get("region") or "IN", v.get("business")).items():
            if sym in syms and isinstance(f.get(fid), dict) and isinstance(f[fid].get("v"), (int, float)):
                got[sym] = f[fid]["v"]
    for x in parts:
        for c in confirmed(x):
            if c.get("symbol") not in got and isinstance(c.get(fid), (int, float)):
                got[c["symbol"]] = c[fid]
    if not got:
        return ""
    fmt = {"pct": lambda z: D.whole_figures(_pc(z)), "chg": lambda z: D.whole_figures(_chg(z)), "x": lambda z: D.whole_figures(_times(z)),
           "amt": lambda z: money(z, unit), "days": lambda z: f"{z:,.0f} days"}.get(reg.unit, lambda z: D.whole_figures(f"{z:,.1f}"))
    unit_word = re.search(r"\(([^()]*)\)\s*$", reg.label)          # "Yield (₹ per RPK)": the figure's unit, said with it
    per = f" ({unit_word.group(1)})" if unit_word and reg.unit not in ("pct", "chg", "x", "amt", "days") else ""
    st = stat(list(got.values()))
    if (st or {}).get("n", 0) >= D.MIN_BASE and (reg.unit in ("pct", "chg", "x") or fid in RATE_IDS):
        return f"StratLab: median {fmt(st['median'])}{per} of the {st['n']} companies that state it, latest stated."
    top = sorted(got.items(), key=lambda kv: list(syms).index(kv[0]) if kv[0] in syms else 99)[:3]
    return "StratLab: " + "; ".join(f"{syms.get(s_, s_)} {fmt(val)}" for s_, val in top) + f"{per}, as each states it, latest."


def stored_kpis(v: dict) -> list[dict]:
    """With no primer: the sector operating measures some company of the theme states (metric_registry's names and definitions)."""
    from .intel import metric_registry as registry
    seen, out = set(), []
    for prof in (((v.get("sections") or {}).get("ops") or {}).get("profiles") or {}).values():
        for f in (prof.get("figs") or {}).values():
            for k_ in f:
                if k_ in registry.BY_ID and k_ not in seen:
                    seen.add(k_)
                    reg = registry.BY_ID[k_]
                    out.append({"name": reg.label, "means": reg.definition.split(";")[0].rstrip(".") + ".", "how": "", "part": "", "figure": k_})
    return out[:8]


# general questions for reading a company of any industry (StratLab's own, when the primer has none): education, never a judgement
QUESTIONS = ["How does the company earn its revenue, and who pays it?",
             "Which of its costs are largest, and how much of them can it pass on in its prices?",
             "Which part of the value chain is it in, and whom does it depend on before and after it?",
             "How have its revenue and margins moved over the years StratLab shows?",
             "How much does it borrow, and what does it spend on new capacity?",
             "Which regulators and rules apply to its business?"]


# ---------- the pages ----------
def _shows(s: Slide, line: str) -> None:
    s.add("text", (M, TOP, CW, 0.32), paras=[SHOWS + line], size=12, floor=BODY_MIN, color=MUTED)


def _note(s: Slide, text: str) -> float:
    """A muted note at the foot of the page; the height it takes."""
    nh = D.note_h(text)
    s.add("text", (M, BOT - nh, CW, nh), paras=[text], size=BODY_MIN, floor=BODY_MIN, color=MUTED)
    return nh


def lanes_note(srcs: set) -> str:
    """The note under "How each part earns", by where its lanes' words are from: "primer" (a part's own steps, AI), "short" (a part's own
    "In short" line, AI: guide172) and "template" (a kind of business's steps, StratLab's general background)."""
    ai = srcs & {"primer", "short"}
    if not ai:
        return STEPS_LABEL
    said = ("Steps of a part named in its lane" if "primer" in srcs else "") + (" and " if srcs >= {"primer", "short"} else "") + \
           ("a part's \"In short\" line, where no steps of its own are given" if "short" in srcs else "")
    said = said[:1].upper() + said[1:]
    if "template" in srcs:
        return (f"{said}: written by AI from general knowledge. Steps of a kind of business (its lane named by the kind): StratLab's general "
                "background, the same for every industry of the kind. No figures, and not a description of any one company.")
    if srcs == {"primer"}:
        return ("Steps for each part: written by AI from general knowledge, with no figures; how such a business generally works, not a "
                "description of any one company.")
    return f"{said}: written by AI from general knowledge, with no figures; how such a business generally works, not a description of any one company."


def guide_plan(v: dict, now: datetime | None = None) -> tuple[list[Slide], str]:
    """The guide's pages for a theme's view (theme_routes.deck_view, with the industry primer as v["primer"] when it is kept): (slides,
    footer). See the module's docstring."""
    v = D.lone_halves(v)          # deck177: a half of a split whose other half isn't shown, by its plain name
    us = v.get("region") == "US"
    region = v.get("region")
    unit = v.get("unit") or ("$ million" if us else "₹ crore")
    tz = D.market_tz(region)
    today = (now or datetime.now(timezone.utc)).astimezone(tz).strftime("%d %b %Y")
    sector = str(v.get("sector") or "Theme")
    # foot173 (the live NBFC guide, 11 Dec: every footer ended "Industry guide · 11…"): the analysis deck's footer forms, so it prints whole
    footer = D.footer_forms(D.theme_address(region, sector), sector, today, label="Industry guide")
    amt = lambda x: "–" if x is None else money(x, unit)      # noqa: E731
    cap = lambda x: "–" if x is None else (money(x, "$ million") if us else D.cap_inr(x))      # noqa: E731
    primer = v.get("primer") if isinstance(v.get("primer"), dict) else {}
    sec = v.get("sections") or {}
    size = sec.get("size") or {}
    parts = parts_of(v)
    kinds = kinds_of(v, parts)
    main_kind = kinds[0][0] if kinds else kind_of({"layer": sector}, sector)
    main_kind, k_parts, every = main_business(v, parts, kinds) if kinds else (main_kind, parts, True)
    kind_by = {x["layer"]: k for k, xs in kinds for x in xs}
    color_of = {x["layer"]: (CAT[i % len(CAT)] if i < len(CAT) else D.LINE2) for i, x in enumerate(parts)}
    counts = [(x["layer"], len(confirmed(x))) for x in parts]
    in_parts = len({c.get("symbol") for x in parts for c in confirmed(x)})
    total = max(D.member_total(v), in_parts)
    eb = lambda part: f"{sector} · {EYEBROW} · {part}"      # noqa: E731
    layer_of = {c.get("symbol"): x["layer"] for x in parts for c in confirmed(x)}
    rev = [(x["layer"], x.get("_rev")) for x in parts]
    valued = [(n_, r_) for n_, r_ in rev if r_ and r_ > 0]
    tot = sum(r_ for _, r_ in valued)
    slides: list[Slide] = []
    used_terms = ["Value chain", "Part", "Listed company", "Market value", "Median"]
    ai_bits: list[str] = []

    # 1. the cover
    s = Slide(f"{sector}: {TITLE_TAIL}", f"{'US' if us else 'India'} · Industry guide", dark=True)
    line = clean(v.get("summary") or "", 260) or (f"A plain-words guide to the listed companies StratLab's map places in {sector}: what they do and how they earn.")
    s.add("text", (M, 2.75, 9.6, 2.0), paras=[line, "Inside: how the money flows, how each part earns, the parts and their size, the largest companies, the "
                                                   "industry's own measures, how it has grown, what moves it and the rules that apply."], size=17, floor=12, color=ON_DARK)
    tiles = [("Companies in this guide", f"{in_parts:,}", f"Of {total:,} listed on the theme's map: those confirmed in a part" if in_parts != total
              else "Listed companies on StratLab's map")]
    if parts:
        tiles.append(("Parts of the industry", str(len(parts)), "Each a step of the value chain"))
    if size.get("total_cap") is not None:
        tiles.append(("Market value together", cap(size["total_cap"]), f"{_n(size.get('with_value') or 0, 'company', 'companies')} with figures and a market value"))
    if len(valued) >= 2:              # guide168: the largest part's share of the parts' revenue, a tile beside the counts
        big_p = max(valued, key=lambda t: t[1])
        tiles.append(("Largest part's share", _pc(big_p[1] / tot * 100), f"{big_p[0]}, of the parts' revenue"))
    elif len(kinds) > 1:
        tiles.append(("Ways of earning", str(len(kinds)), "; ".join(kind_name(k, region) for k, _ in kinds[:3])))
    s.add("stats", (M, 4.98, CW, 1.45), dark=True, items=tiles)
    s.add("text", (M, 6.55, CW, 0.4), paras=[f"Prepared {today} with StratLab. The overview, the industry primer and the parts' descriptions are written by AI "
                                             f"from general knowledge; every figure is from the companies' reported numbers. {GUIDE_DISCLAIMER}"], size=10, floor=10, color=DARK_MUTED)
    slides.append(s)

    # 2. what this industry is: the AI's overview and the parts as a numbered chain, each with what it does
    over = clean(v.get("summary") or "", 520)
    core = clean(f"Everything converges on {v['core']}.", 160) if v.get("core") else ""
    if over or parts:
        head = (f"{sector} {has_(sector)} {_n(in_parts, 'listed company', 'listed companies')} in {_n(len(parts), 'part')} of {its_(sector)} value chain"
                if parts else f"What {sector} {is_(sector)}, in plain words")
        s = Slide("What this industry is", head, eyebrow=eb("The basics"))
        _shows(s, "what the industry does, in plain words, and its parts from first to last with what each does.")
        paras = [p for p in (over or f"{sector}: the listed companies StratLab's map places in this industry.", core) if p]
        srcs = {part_desc(x, primer, kind_by.get(x["layer"], main_kind))[1] for x in parts[:PARTS_MAX]}
        ai_note = ("The overview and what each part does: written by AI from general knowledge, with no figures" +
                   ("; where the AI gave none, StratLab's general background of the kind of business" if "kind" in srcs else "") + ". The counts are StratLab's.")
        anh = D.note_h(ai_note)
        chain_min = 2.3 if parts else 0
        th = BOT - Y0 - anh - 0.1 - (chain_min + 0.25 if parts else 0)
        size_ = fit(paras, CW, min(th, 1.6), 17, 12)
        used = sum(len(wrap(p, size_, CW)) * _lh(size_) for p in paras) + 0.35 * size_ / 72 * (len(paras) - 1)
        used = min(used + 0.08, th)
        s.add("text", (M, Y0, CW, used), paras=paras, size=size_, floor=12, color=INK)
        if parts:
            cy = Y0 + used + 0.25
            ch = BOT - anh - 0.15 - cy
            nodes = []
            for x, (_name, k) in zip(parts[:PARTS_MAX], counts[:PARTS_MAX]):
                desc = part_desc(x, primer, kind_by.get(x["layer"], main_kind))[0]
                nodes.append({"title": x["layer"], "text": f"{_n(k, 'company', 'companies')}. {desc}".strip()})
            s.add("nodes", (M, cy, CW, ch), title="The parts, from first to last", items=nodes_fit(nodes, CW, ch - 0.36))
        _note(s, ai_note)
        slides.append(s)

    # 3. how the money flows: the primer's actors and who pays whom, the costs of a typical company beside it
    mf = primer.get("money_flow") or {}
    if mf.get("actors") and len(mf["actors"]) >= 4:
        items = [{"title": a["name"], "text": a.get("role") or ""} for a in mf["actors"]]
        flows = [{"a": f["from"], "b": f["to"], "text": f["for"]} for f in mf["flows"]]
        note = ("Arrows show money moving from the one who pays to the one paid, and what it pays for. Written by AI from general knowledge, with no "
                "figures: how such an industry generally works, not a description of any one company.")
        nh = D.note_h(note)
        room = BOT - Y0 - nh - 0.1
        costs = primer.get("costs") or []
        how = "Read it left to right: each arrow runs from the one who pays to the one paid, with what the money is for."
        # guide183: every flow drawn (flowmap_search): beside the costs, then without the actors' roles, then across the page; only a picture
        # no order of which is clear says its last flows in a line under it, the fewest that way
        diagram = None
        configs = [(dw, wc, roles) for dw, wc in (((CW - 3.75, True), (CW, False)) if costs else ((CW, False),)) for roles in (True, False)]
        for dw, with_costs, roles in configs:
            b = {"box": (M, Y0, dw, room), "how": how, "items": items, "flows": flows, "roles": roles}
            rows = flowmap_search(b)
            if rows:
                diagram = ({**b, "arrow_rows": rows}, with_costs)
                break
        if not diagram:
            drawn = list(flows)
            later = sorted(range(len(flows)), key=lambda k: (0 in (flows[k]["a"], flows[k]["b"]), -k))
            for k in later:
                if sum(1 for f in drawn if 0 in (f["a"], f["b"])) <= 3 and 0 in (flows[k]["a"], flows[k]["b"]):
                    break
                drawn = [f for f in drawn if f is not flows[k]]
                also = [f"Also, from {items[f['a']]['title']} to {items[f['b']]['title']}: {_low(f['text'])}." for f in flows if f not in drawn]
                b = {"box": (M, Y0, CW, room), "how": how, "items": items, "flows": drawn, "roles": False, "also": also}
                rows = flowmap_search(b)
                if rows:
                    diagram = ({**b, "arrow_rows": rows}, False)
                    break
        if diagram:
            b, with_costs = diagram
            s = Slide("How the money flows", f"Who pays whom in this industry, and for what, with {_low(items[0]['title'])} in the middle",
                      eyebrow=eb("The basics"))
            _shows(s, "the industry's main actors and the money between them: who pays whom, and for what.")
            s.add("flowmap", b["box"], how=b["how"], items=b["items"], flows=b["flows"], roles=b["roles"], arrow_rows=b["arrow_rows"],
                  also=b.get("also") or [])
            if with_costs:
                box = (M + CW - 3.5, Y0, 3.5, room)
                title = "Where a typical company's money goes, largest first"
                cost_items, cs = fit_icons([{"title": c["title"], "text": c["text"]} for c in costs], box, 1, title, sizes=(12, BODY_MIN), keep_min=2)
                s.add("icons", box, title=title, items=cost_items, cols=1, size=cs)
                used_terms.append("Cost line")
            _note(s, note)
            slides.append(s)
            ai_bits.append("money flows")

    # 4. how each part earns: a lane a part, the primer's own steps where it gave them, else the kind of business's general steps
    lanes, template_kinds = [], []
    pp = primer.get("parts") or {}
    rest: dict = {}
    for x in parts[:PARTS_MAX]:
        steps = (pp.get(GP.norm(x["layer"])) or {}).get("steps") or []
        desc, dsrc = part_desc(x, primer, kind_by.get(x["layer"], main_kind))
        if steps:
            lanes.append({"title": x["layer"], "sub": _n(len(confirmed(x)), "company", "companies"), "color": color_of[x["layer"]],
                          "steps": [dict(st) for st in steps], "_src": "primer"})
        elif pp and dsrc in ("primer", "map"):
            # guide172: a part the primer gave no steps for (asked twice: guide_primer.ask_missing) while it covered others: what the part
            # does, in one lane, "In short", never a kind of business's general steps made to stand for it
            lanes.append({"title": x["layer"], "sub": _n(len(confirmed(x)), "company", "companies"), "color": color_of[x["layer"]],
                          "steps": [{"title": "In short", "text": desc}], "_src": "short"})
        else:
            rest.setdefault(kind_by.get(x["layer"], main_kind), []).append(x)
    first_at = {x["layer"]: i for i, x in enumerate(parts)}
    for k, xs in sorted(rest.items(), key=lambda kv: -sum(len(confirmed(x)) for x in kv[1])):
        names = [x["layer"] for x in xs]
        sub = ""
        for j in range(len(names), 0, -1):          # the parts of this kind, as many as the lane's box holds in three lines
            cand = ", ".join(names[:j]) + (f" and {_n(len(names) - j, 'more')}" if j < len(names) else "")
            if len(wrap(cand, BODY_MIN, 2.06)) <= 3:
                sub = cand
                break
        lanes.append({"title": kind_name(k, region) if k != "generic" or len(rest) == 1 else "Other companies", "sub": sub,
                      "color": color_of[xs[0]["layer"]], "steps": [{"title": t, "text": x_} for t, x_ in KINDS[k][2]], "_src": "template",
                      "_at": first_at[xs[0]["layer"]], "_kind": k})
        template_kinds.append(k)
        used_terms += list(KIND_TERMS.get(k, ()))
    for ln in lanes:              # the lanes in the parts' order (a kind's lane where its first part is)
        if ln["_src"] in ("primer", "short"):
            ln["_at"] = next(i for i, x in enumerate(parts) if x["layer"] == ln["title"])
    lanes.sort(key=lambda ln: ln.get("_at", 0))
    if not lanes:
        lanes.append({"title": kind_name(main_kind, region), "sub": "", "color": CAT[0], "steps": [{"title": t, "text": x_} for t, x_ in KINDS[main_kind][2]],
                      "_src": "template"})
        template_kinds.append(main_kind)
    srcs = {ln["_src"] for ln in lanes}
    lnote = lanes_note(srcs)
    lnh = D.note_h(lnote)
    lbox = (M, Y0, CW, BOT - Y0 - lnh - 0.1)
    pages_, i = [], 0
    while i < len(lanes):              # as many lanes a page as show whole (at most four), the pages balanced
        best = None
        for k in range(min(4, len(lanes) - i), 0, -1):
            got = fit_lanes(lanes[i:i + k], lbox)
            if got:
                best = (k, got)
                break
        if not best:
            best = (1, (lanes[i:i + 1], BODY_MIN))
        pages_.append(best[1])
        i += best[0]
    if len(pages_) > 1:
        per = -(-len(lanes) // len(pages_))
        again = [fit_lanes(lanes[j:j + per], lbox) for j in range(0, len(lanes), per)]
        if all(again) and len(again) == len(pages_):
            pages_ = again
    for pg, (page_lanes, ls) in enumerate(pages_):
        title = "How each part earns" + (f" ({pg + 1} of {len(pages_)})" if len(pages_) > 1 else "")
        if len(lanes) == 1 and lanes[0]["_src"] == "template":
            k = template_kinds[0]
            head = f"How {kind_name(k, region).lower()} earn: {KINDS[k][1][0].lower()}{KINDS[k][1][1:].rstrip('.')}"
        else:
            head = f"How the money comes in, step by step, for each part of {sector}"
        s = Slide(title, head, eyebrow=eb("The basics"))
        _shows(s, "how a company of each part earns, step by step, from left to right.")
        s.add("lanes", lbox, items=[{k_: v_ for k_, v_ in ln.items() if not k_.startswith("_")} for ln in page_lanes], size=ls)
        lay, _ok = D.lanes_layout({"box": lbox, "items": page_lanes}, ls)
        below = lay[-1]["y"] + lay[-1]["h"] + 0.3 if lay else Y0
        if len(page_lanes) <= 2 and lbox[1] + lbox[3] - below >= 1.5:
            # room under one or two lanes: each one in short, and the numbers that go with a kind of business
            cards = []
            for ln in page_lanes:
                if ln.get("_kind"):
                    k = ln["_kind"]
                    cards.append({"title": f"{ln['title']}, in short", "lines": [KINDS[k][1], f"The numbers that go with it: "
                                  f"{', '.join(RATIOS[r][0] for r in KINDS[k][3][:4])}, on the page of numbers that matter."]})
                elif ln["_src"] == "primer":          # (an "In short" lane says what its part does already)
                    what = (pp.get(GP.norm(ln["title"])) or {}).get("what")
                    if what:
                        cards.append({"title": f"{ln['title']}, in short", "lines": [what]})
            if cards:
                cbox = (M, below, CW, lbox[1] + lbox[3] - below)
                s.add("cards", cbox, cols=len(cards), items=D.whole_lines(cards, cbox, len(cards)), size=14)
        _note(s, lnote)
        slides.append(s)
    if srcs & {"primer", "short"}:
        ai_bits.append("each part's steps")

    # 5. the parts and their size: each part's share of the revenue, its companies and its median net margin
    if parts:
        s = Slide("The parts and their size", "", eyebrow=eb("The industry"))
        _shows(s, "each part's share of the parts' revenue, how many listed companies it has, and the middle net margin of its companies.")
        y = Y0
        an = "Revenue: each part's companies added together, latest year. Median: the middle company's figure, shown for a part with at least 3 companies with it."
        anh = D.note_h(an)
        if len(valued) >= 2:
            items = [(n_, r_, amt(r_)) for n_, r_ in valued[:PARTS_MAX]]
            rest_r = sum(r_ for _, r_ in valued[PARTS_MAX:])
            if rest_r:
                items.append(("All other parts", rest_r, amt(rest_r)))
            per = -(-len(items) // (3 if len(items) > 4 else 2 if len(items) > 2 else 1))
            sh = 0.36 + 0.5 + 0.2 + per * 0.3
            s.add("split", (M, y, CW, sh), title=f"Share of the parts' revenue, latest year ({amt(tot)} added together)", items=items)
            y += sh + 0.25
            big_p = max(valued, key=lambda t: t[1])
            s.subtitle = f"{big_p[0]} has the largest share of the parts' revenue, {_pc(big_p[1] / tot * 100)} of {amt(tot)}"
        else:
            s.subtitle = (f"One part, {parts[0]['layer']}, with {_n(len(confirmed(parts[0])), 'listed company', 'listed companies')}" if len(parts) == 1
                          else f"{_n(len(parts), 'part')}, each with its listed companies")
        hb = BOT - y - anh - 0.1
        nets = []
        for x in parts[:PARTS_MAX]:
            st = ratio_value(v, "net", [x], False)
            if (st or {}).get("n", 0) >= D.MIN_BASE:
                nets.append((x["layer"], st["median"]))
        if len(parts) == 1:
            cos = sorted(confirmed(parts[0]), key=lambda c: -(c.get("cap") or 0))
            s.add("dots", (M, y, CW, hb), title=f"Its {_n(len(cos), 'company', 'companies')}, one dot each",
                  items=[(D.clean_name(c.get("name") or c.get("symbol") or ""), 1, CAT[i % len(CAT)]) for i, c in enumerate(cos[:8])])
        else:
            cw_ = (CW - 0.4) / 2 if len(nets) >= 2 else CW
            sp = parts[:PARTS_MAX]
            s.add("hbars", (M, y, cw_, hb), title="Listed companies in each part", cats=[x["layer"] for x in sp],
                  vals=[len(confirmed(x)) for x in sp], fmt="num", colors=[color_of[x["layer"]] for x in sp])
            if len(nets) >= 2:
                s.add("hbars", (M + cw_ + 0.4, y, cw_, hb), title="Median net margin of each part's companies, latest year", cats=[n_ for n_, _ in nets],
                      vals=[m_ for _, m_ in nets], fmt="pct", colors=[color_of[n_] for n_, _ in nets])
                used_terms.append("Margin")
        s.add("text", (M, BOT - anh, CW, anh), paras=[an], size=BODY_MIN, floor=BODY_MIN, color=MUTED)
        slides.append(s)

        # 6. each part in brief: what it does, its revenue, its companies and its largest names, every part; guide172 (the live Airlines
        # guide: "Largest:" missing on three of five cards, the NBFC guide's on all seven, and IndiGo not among the airlines'): every card
        # names its largest companies, the part's own placed companies by market value (a company whose market value StratLab doesn't show
        # placed by its revenue), on as many pages as show every card whole
        cards, srcs, by_rev = [], set(), False
        for x in parts[:PARTS_MAX]:
            r_ = x.get("_rev")
            desc, src = part_desc(x, primer, kind_by.get(x["layer"], main_kind))
            srcs.add(src)
            size_line = _n(len(confirmed(x)), "company", "companies") + (f"; revenue {amt(r_)}, {_pc(r_ / tot * 100)} of the parts' total" if r_ and tot else "") + "."
            big3, placed = largest(x, 3)
            by_rev = by_rev or placed
            cards.append({"title": x["layer"], "lines": [desc, size_line], "_names": [brief_name(c) for c in big3]})
        an = ("What each part does: " + ("written by AI from general knowledge, with no figures" if srcs & {"primer", "map"} else "") +
              ("; " if srcs & {"primer", "map"} and "kind" in srcs else "") + ("StratLab's general background of the kind of business" if "kind" in srcs else "") +
              ". Revenue: each part's companies added together, latest year. Largest: by market value" +
              ("; a company with no market value shown, by its revenue" if by_rev else "") + ".")
        anh = D.note_h(an)
        box = (M, Y0, CW, BOT - Y0 - anh - 0.1)
        pages_ = brief_pages(cards, box)
        for pg, (cols, fitted) in enumerate(pages_):
            s = Slide("Each part in brief" + (f" ({pg + 1} of {len(pages_)})" if len(pages_) > 1 else ""),
                      f"{_n(len(cards), 'part')}: what each does, its companies and its largest names" if len(cards) > 1
                      else "One part: what it does, its companies and its largest names", eyebrow=eb("The industry"))
            _shows(s, "each part's listed companies, its revenue, its largest companies and what it does.")
            s.add("cards", box, cols=cols, items=fitted, size=14, fill=True)
            s.add("text", (M, BOT - anh, CW, anh), paras=[an], size=BODY_MIN, floor=BODY_MIN, color=MUTED)
            slides.append(s)

    # 7. who the big players are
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

    # 8. the industry's own measures: what each means and how it is worked out, with StratLab's figure where it stores one
    kp = primer.get("kpis") or []
    from_primer = bool(kp)
    kp = kp or stored_kpis(v)
    if kp:
        items = []
        for i, k in enumerate(kp):
            fig = kpi_figure(v, k.get("figure") or "", [x for x in parts if x["layer"] == k.get("part")] or parts)
            sub = " ".join(t for t in (fig, f"Worked out as: {k['how'][:1].lower()}{k['how'][1:]}" if k.get("how") else "",
                                       f"Applies to: {k['part']}." if k.get("part") else "") if t)
            items.append({"badge": str(i + 1), "title": k["name"], "text": k["means"], "sub": sub})
        knote = (("The measures: written by AI from general knowledge, with no figures. " if from_primer else
                  "The measures: StratLab's definitions of the operating figures companies here state. ") +
                 "A figure is StratLab's only where the companies' own documents or filings state it; a median needs at least 3 companies.")
        knh = D.note_h(knote)
        box = (M, Y0, CW, BOT - Y0 - knh - 0.1)
        cols = 2 if len(items) > 3 else max(1, len(items))
        items, ks = fit_icons(items, box, cols, keep_min=min(4, len(items)))
        with_fig = sum(1 for it in items if str(it.get("sub") or "").startswith("StratLab:"))
        s = Slide("The industry's own measures",
                  f"The measures people use to read {sector}, in plain words" + (", with StratLab's figures where the companies state them" if with_fig else ""),
                  eyebrow=eb("The numbers"))
        _shows(s, "the measures specific to this industry: what each means, how it is worked out and which part it applies to.")
        s.add("icons", box, items=items, cols=cols, size=ks)
        _note(s, knote)
        slides.append(s)
        used_terms += [it["title"] for it in items]
        if from_primer:
            ai_bits.append("the measures")

    # 9. the ratios that matter here, and what they mean
    from .intel.metric_registry import METRICS
    reg = {x.id: x for x in METRICS}
    tiles, shown_keys = [], []
    for key in KINDS[main_kind][3]:
        st = ratio_value(v, key, k_parts or parts, every)
        label, plain_, fmt = RATIOS[key]
        f = {"pct": _pc, "chg": _chg, "x": _times}[fmt]
        how = reg[key].definition.split(";")[0] if key in reg else ""
        n_ = (st or {}).get("n") or 0
        if n_ >= D.MIN_BASE:
            value, note_ = f(st["median"]), f"Median of {_n(n_, 'company', 'companies')}"
        elif n_:
            value, note_ = "–", f"Only {n_} {'has' if n_ == 1 else 'have'} it"
        else:
            continue
        shown_keys.append(key)
        tiles.append(((label, value, note_), [plain_, f"Worked out as: {how[:1].lower()}{how[1:]}." if how else ""]))
    if tiles:
        tiles = tiles[:6]
        who = kind_name(main_kind, region).lower()
        valued_t = any(t[0][1] != "–" for t in tiles)
        mixed = len(kinds) > 1
        of_ = (" with the middle value of the theme's companies, as in the analysis deck" if every else
               f" with the middle value of the companies of {k_parts[0]['layer']}" if len(k_parts) == 1 else
               " with the middle value of its parts' companies")
        head = (f"The ratios used to read {who}" + (", the main kind of business here by revenue," if mixed else ",") + of_ if valued_t else
                f"The ratios used to read {who}" + (", the main kind of business here by revenue" if mixed else "") +
                "; fewer than three companies here have each, so no middle value is shown")
        s = Slide("The numbers that matter here", head, eyebrow=eb("The numbers"))
        _shows(s, "the ratios used to read this kind of business: what each means, how it is worked out, and "
                  + ("the analysis deck's middle value." if every else "its parts' middle value."))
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

    # 10. how the industry has grown: every year StratLab stores, the margins, and each part's growth beside the others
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
    pg_ = part_growth(v, parts[:PARTS_MAX], years) if years else []
    if years or mg_ok or tiles:
        a1 = agg.get("revenue_1y") or {}
        head = (f"Revenue together grew {_chg(a1['value'])} in the latest year ({_n(a1['n'], 'company', 'companies')})"
                if a1.get("value") is not None and (a1.get("n") or 0) >= D.MIN_BASE and a1["value"] >= 0 else
                f"Revenue together changed by {_chg(a1['value'])} in the latest year ({_n(a1['n'], 'company', 'companies')})"
                if a1.get("value") is not None and (a1.get("n") or 0) >= D.MIN_BASE else "Revenue and margins over the years, from the reported figures")
        s = Slide("How the industry has grown", head, eyebrow=eb("The numbers"))
        charts = [c for c in (bool(years), bool(mg_ok)) if c]
        # guide183 (the live IT services guide, p13: "the industry's revenue and margins over every year" over four tiles and an empty page):
        # the line says what the page holds, and a page of tiles alone has them at its top, with why there is no chart
        _shows(s, ("the industry's " + " and ".join(x for x, ok in (("revenue", years), ("margins", mg_ok)) if ok) + " over every year StratLab stores"
                   + (", and how fast each part's revenue grew." if len(pg_) >= 2 else "."))
               if charts else "how much the industry's revenue and net profit changed, its companies' figures added together.")
        if not charts:
            th_ = min(2.1, BOT - Y0)
            s.add("stats", (M, Y0, CW, th_), items=tiles[:4], big=True)
            _note(s, f"No chart of every year here: StratLab stores too few years of figures for at least {D.MIN_BASE} of these companies to "
                     "draw one. The changes are of the companies with both years' figures, added together.")
            used_terms.append("Revenue")
            slides.append(s)
        else:
            lower = len(pg_) >= 2 or bool(tiles)
            lh_ = 1.75 if lower else 0
            ch_h = BOT - Y0 - lh_ - (0.3 if lower else 0)
            cw_ = (CW - 0.4 * (len(charts) - 1)) / max(1, len(charts))
            xx = M
            if years:
                s.add("columns", (xx, Y0, cw_, ch_h), title=f"Revenue of the {rev_n} companies with every year shown, added together", cats=years,
                      series=[("Revenue", tot_rev, BLUE)], fmt=D.money_fmt(us), inr=not us)
                xx += cw_ + 0.4
            if mg_ok:
                series = [(lab, mg.get(k_), col) for k_, lab, col in (("ebitda", "EBITDA margin", BLUE), ("net", "Net margin", CAT[1]))
                          if mg.get(k_) and sum(1 for x in mg[k_] if x is not None) >= 2]
                # guide183 (the live Telecom guide, p13: "−14.5%" over "Mar 2022"): the guide's own line chart, the years under the plot
                s.add("trend", (xx, Y0, cw_, ch_h), title=f"Margins of the {mg.get('n') or 0} companies together, by year", cats=list(mg["years"]),
                      series=series, fmt="pct")
                used_terms.append("Margin")
            ly = BOT - lh_
            if len(pg_) >= 2:
                gw = CW - 4.6 if tiles else CW
                s.add("hbars", (M, ly, gw, lh_), title=f"Revenue growth a year, {years[0]} to {years[-1]}, each part's companies added together",
                      cats=[n_ for n_, _, _ in pg_], vals=[g_ for _, g_, _ in pg_], fmt="chg", colors=[color_of[n_] for n_, _, _ in pg_])
                if tiles:
                    s.add("stats", (M + CW - 4.3, ly, 4.3, lh_), items=tiles[:2])
            elif tiles:
                s.add("stats", (M, ly, CW, lh_), items=tiles[:4])
            used_terms.append("Revenue")
            slides.append(s)

    # 11. what moves this industry: the primer's drivers, and the tailwinds and risks the map names, each marked by its source
    tw_, rk_ = [c for c in v.get("tailwinds") or [] if isinstance(c, dict)], [c for c in v.get("risks") or [] if isinstance(c, dict)]
    dated = lambda c: c.get("status") == "current" and bool(c.get("source"))      # noqa: E731

    def claim_item(kind, c):
        text = clean(c.get("text") or "", 600)          # guide183: a long claim whole, never left out for its length
        if not text:
            return None
        src = c.get("source") if c.get("status") == "current" else None
        tags = [(kind, UP if kind == "Tailwind" else DOWN, UP_SOFT if kind == "Tailwind" else DOWN_SOFT),
                ("Dated source", INK2, CHIP) if src else ("General background (AI, no dated source)", MUTED, CHIP)]
        sub = f"{D.whole_headline(src.get('headline'))} · {D._day(src.get('at'))} · {src.get('outlet') or ''}".strip(" ·") if src else None
        return {"tags": tags, "text": text, "url": (src or {}).get("url") or None, "sub": sub or None}
    tw_s, rk_s = claims_shown(tw_, rk_)
    tws = [x for x in (claim_item("Tailwind", c) for c in tw_s) if x]
    rks = [x for x in (claim_item("Risk", c) for c in rk_s) if x]
    drivers = primer.get("drivers") or []
    order = [x for pair in zip(tws + [None] * len(rks), rks + [None] * len(tws)) for x in pair if x]
    moves_head = "{} and {} the AI's map names, each marked by whether a dated source mentions it"
    dnote = "What moves it: written by AI from general knowledge, with no figures."
    cnote_ = ("Dated source: a dated headline or filing mentions it; it is not a check of the claim. General background: written by AI from general "
              "knowledge, with no dated source.")

    def add_drivers(s, y, room, compact):
        """The primer's drivers as an icon grid from `y`: four across and only as tall as they need (`compact`, claims below), else two
        across over the whole room. The height used."""
        dcols = 4 if compact and len(drivers) >= 4 else 2
        ditems = [{"badge": (d.get("kind") or "·")[:1].upper(), "title": d["title"], "text": d["text"], "sub": d.get("kind", "").capitalize() or None}
                  for d in drivers]
        title = "What moves the industry, in general"
        dh = room * (0.42 if compact else 1.0)
        ditems, dsz = fit_icons(ditems, (M, y, CW, dh), dcols, title, sizes=(13, 12, BODY_MIN) if not compact else (12, BODY_MIN),
                                keep_min=min(4, len(ditems)))
        cells, _ok = D.icons_layout({"box": (M, y, CW, dh), "cols": dcols, "items": ditems, "title": title}, dsz)
        used_h = (max(cy + ch for cx, cy, cw, ch in cells) - y) if cells and compact else dh
        s.add("icons", (M, y, CW, used_h + (0.02 if compact else 0)), title=title, items=ditems, cols=dcols, size=dsz)
        return used_h

    sizes_ = (16, 15, 14, 13, 12, BODY_MIN)

    def claims_fit(box, items=None):
        items = order if items is None else items
        fsize = next((z for z in sizes_ if len(D.flow_layout({"box": box, "cols": 2, "items": items, "size": z, "spread": True})) == len(items)), BODY_MIN)
        return fsize, len(D.flow_layout({"box": box, "cols": 2, "items": items, "size": fsize, "spread": True}))

    def add_claims(s, box, items=None):
        items = order if items is None else items
        fsize, _placed = claims_fit(box, items)
        if items:
            s.add("flow", box, cols=2, items=items, size=fsize, fill=True, spread=True)
    both = bool(drivers and order)
    if both:              # the drivers and the claims on one page when every claim still shows under the drivers, else a page each
        cnote = f"{dnote} {cnote_}"
        cnh = D.note_h(cnote)
        probe_s = Slide("x")
        dh = add_drivers(probe_s, Y0, BOT - Y0 - cnh - 0.1, True)
        both = claims_fit((M, Y0 + dh + 0.3, CW, BOT - Y0 - dh - 0.3 - cnh - 0.1))[1] == len(order)
    if drivers:
        cnote = f"{dnote} {cnote_}" if both else dnote
        cnh = D.note_h(cnote)
        s = Slide("What moves this industry", moves_head.format(_n(len(tws), 'tailwind'), _n(len(rks), 'risk')) if both
                  else "What moves the industry: demand, prices, costs, rules and the cycle, in plain words", eyebrow=eb("What moves it"))
        _shows(s, "what moves the industry in general" + (", and what can help or hurt it now, each marked by whether a dated source mentions it." if both else "."))
        dh = add_drivers(s, Y0, BOT - Y0 - cnh - 0.1, both)
        if both:
            add_claims(s, (M, Y0 + dh + 0.3, CW, BOT - Y0 - dh - 0.3 - cnh - 0.1))
            used_terms += ["Tailwind", "Risk", "Dated source", "General background"]
        s.add("text", (M, BOT - cnh, CW, cnh), paras=[cnote], size=BODY_MIN, floor=BODY_MIN, color=MUTED)
        slides.append(s)
        ai_bits.append("what moves it")
    if order and not both:
        cnh = D.note_h(cnote_)
        cbox = (M, Y0, CW, BOT - Y0 - cnh - 0.1)
        cpages, rest_ = [], list(order)          # guide183: every claim shown, on a second page when one doesn't hold them
        while rest_:
            k = len(rest_)
            while k > 1 and claims_fit(cbox, rest_[:k])[1] < k:
                k -= 1
            cpages.append(rest_[:k])
            rest_ = rest_[k:]
        for pg, chunk in enumerate(cpages):
            s = Slide(("Tailwinds and risks now" if drivers else "What moves this industry") + (f" ({pg + 1} of {len(cpages)})" if len(cpages) > 1 else ""),
                      moves_head.format(_n(len(tws), 'tailwind'), _n(len(rks), 'risk')), eyebrow=eb("What moves it"))
            _shows(s, "what can help or hurt this industry, each marked by whether a dated source mentions it.")
            add_claims(s, cbox, chunk)
            s.add("text", (M, BOT - cnh, CW, cnh), paras=[cnote_], size=BODY_MIN, floor=BODY_MIN, color=MUTED)
            slides.append(s)
        used_terms += ["Tailwind", "Risk", "Dated source", "General background"]

    # 12. rules and regulators: the primer's (general background) and those the map names with the claim they rest on
    rules = []
    day = (now or datetime.now(timezone.utc)).astimezone(tz).date()
    # guide183 (the live Automotive guide, p16: the FAME scheme, ended March 2024): a primer's rule whose words say it has ended is left out
    p_rules = [r_ for r_ in primer.get("rules") or [] if not GP.rule_ended(f"{r_['title']}. {r_['text']}", day)]
    for r_ in p_rules:
        rules.append({"tags": [("Regulator or rule", BLUE, BLUE_SOFT), ("General background (AI)", MUTED, CHIP)], "text": f"{r_['title']}: {r_['text']}",
                      "sub": None, "url": None})
    for kind, cs in (("Tailwind", tw_), ("Risk", rk_)):
        for c in cs:
            pol = clean(c.get("policy") or "", 90)
            text = clean(c.get("text") or "", 200)
            if pol and text:
                src = c.get("source") if c.get("status") == "current" else None
                rules.append({"tags": [("Rule or programme", BLUE, BLUE_SOFT), (kind, UP if kind == "Tailwind" else DOWN, UP_SOFT if kind == "Tailwind" else DOWN_SOFT),
                                       ("Dated source", INK2, CHIP) if src else ("General background (AI)", MUTED, CHIP)],
                              "text": f"{pol.rstrip('.')}: {text}", "sub": (f"{D.whole_headline(src.get('headline'))} · {D._day(src.get('at'))}".strip(" ·") if src else None),
                              "url": (src or {}).get("url") or None})
    for x in parts:
        pol = clean(x.get("policy") or "", 160) if isinstance(x.get("policy"), str) else ""
        if pol:
            rules.append({"tags": [("Rule or programme", BLUE, BLUE_SOFT), ("General background (AI)", MUTED, CHIP)], "text": f"{x['layer']}: {pol}", "sub": None, "url": None})
    if rules:
        n_pr = len(p_rules)
        s = Slide("Rules and regulators", (f"The regulators and rules that matter for this industry in {'the US' if us else 'India'}" if n_pr else
                                           f"{_n(len(rules), 'rule or programme', 'rules and programmes')} the AI's map names for this industry"), eyebrow=eb("What moves it"))
        _shows(s, "the regulators and rules that apply to this industry, and the rules and programmes the AI's map names with the claim each rests on.")
        asked = primer.get("as_of")
        when = ""
        if asked:
            try:
                when = f", asked for those in force on {datetime.fromisoformat(str(asked)).strftime('%d %b %Y')}"
            except ValueError:
                when = ""
        rnote = ((f"Regulators and rules: general background written by AI from general knowledge{when}, with no figures. " if n_pr else "") +
                 "A rule or programme the AI's map names comes with the tailwind or risk it rests on; nothing here is added by StratLab. A dated source "
                 "is a headline that mentions it, not a check of the rule; read the rule itself before relying on it.")
        rnh = D.note_h(rnote)
        box = (M, Y0, CW, BOT - Y0 - rnh - 0.1)
        rsize = next((z for z in (16, 15, 14, 13, 12) if len(D.flow_layout({"box": box, "cols": 2, "items": rules, "size": z, "spread": True})) == len(rules)), 12)
        placed = len(D.flow_layout({"box": box, "cols": 2, "items": rules, "size": rsize, "spread": True}))
        s.add("flow", box, cols=2, items=rules[:placed], size=rsize, fill=True, spread=True)
        if placed < len(rules) and not n_pr:
            s.subtitle = f"{_n(placed, 'rule or programme', 'rules and programmes')} the AI's map names for this industry"
        s.add("text", (M, BOT - rnh, CW, rnh), paras=[rnote], size=BODY_MIN, floor=BODY_MIN, color=MUTED)
        slides.append(s)
        if n_pr:
            ai_bits.append("the regulators")

    # 13. questions to ask when reading a company here
    qs = primer.get("questions") or []
    q_ai = bool(qs)
    qs = qs or QUESTIONS
    qnote = ("The questions: written by AI from general knowledge. " if q_ai else "The questions: StratLab's general ones, the same for every industry. ") + \
        "They help explain a company; none of them says whether its shares are worth owning."
    qnh = D.note_h(qnote)
    box = (M, Y0, CW, BOT - Y0 - qnh - 0.1)
    qitems, qs_ = fit_icons([{"badge": str(i + 1), "title": "", "text": q} for i, q in enumerate(qs)], box, 2, sizes=(16, 15, 14, 13, 12), keep_min=4)
    s = Slide("Questions to ask when reading a company here", f"{_n(len(qitems), 'question')} that help explain how a company of {sector} earns and what it depends on",
              eyebrow=eb("Reading a company"))
    _shows(s, "questions a reader can ask of a company of this industry, to understand it.")
    s.add("icons", box, items=qitems, cols=2, size=qs_)
    _note(s, qnote)
    slides.append(s)

    # 14. the glossary: the industry's own words first, then the words this guide's pages use
    ratio_terms = [RATIOS[k_][0] for k_ in shown_keys]
    later = ("Listed company", "Tailwind", "Risk", "Dated source", "General background")
    own_words = [(g["term"], g["means"]) for g in primer.get("glossary") or []]
    kpi_words = [(k["name"], k["means"]) for k in (primer.get("kpis") or [])]
    used_terms = [t for t in used_terms if t not in later and t not in KIND_TERMS.get(main_kind, ())][:4] + list(KIND_TERMS.get(main_kind, ())) + ratio_terms + \
        [t for t in used_terms if t not in later][4:] + [t for t in later if t in used_terms]
    seen, gloss = set(), []
    for t, means in own_words + kpi_words:
        if t.lower() not in seen:
            seen.add(t.lower())
            gloss.append({"title": t, "lines": [means]})
    gloss = gloss[:8]
    for t in used_terms:
        if t.lower() in seen:
            continue
        seen.add(t.lower())
        if t in TERMS:
            gloss.append({"title": t, "lines": [TERMS[t]]})
        else:
            key = next((k_ for k_, r_ in RATIOS.items() if r_[0] == t), None)
            if key:
                gloss.append({"title": t, "lines": [RATIOS[key][1]]})
    gw = (CW - 0.4) / 2
    gloss = gloss[:20]
    gnote = "The industry's own words: written by AI from general knowledge. The other words: StratLab's plain meanings." if own_words or kpi_words else ""
    gnh = D.note_h(gnote) if gnote else 0
    groom = BOT - Y0 - (gnh + 0.1 if gnote else 0)
    rows_of = lambda xs: [[g["title"], g["lines"][0]] for g in xs]      # noqa: E731
    while len(gloss) > 2 and max(D.table_height(["Word", "In plain words"], rows_of(c_), [1.6, gw - 1.6], gw)
                                 for c_ in (gloss[:-(-len(gloss) // 2)], gloss[-(-len(gloss) // 2):])) > groom:
        gloss = gloss[:-1]           # the list two columns hold whole on the page; the industry's own words come first
    s = Slide("Glossary", f"{_n(len(gloss), 'word')} this guide uses, in plain words", eyebrow=eb("Reference"))
    _shows(s, "the industry's own words and the words this guide uses, in plain words.")
    half = -(-len(gloss) // 2)
    for i, chunk in enumerate((gloss[:half], gloss[half:])):          # two lists side by side: the word, then what it means
        if chunk:
            rows_ = [[g["title"], g["lines"][0]] for g in chunk]
            s.add("table", (M + i * (gw + 0.4), Y0, gw, min(groom, D.table_height(["Word", "In plain words"], rows_, [1.6, gw - 1.6], gw))),
                  head=["Word", "In plain words"], rows=rows_, widths=[1.6, gw - 1.6], strong=[])
    if gnote:
        _note(s, gnote)
    slides.append(s)

    # 15. read next
    s = Slide("Read next", "StratLab's analysis deck for this theme has every company's figures", eyebrow=eb("Reference"))
    _shows(s, "where to go from here.")
    s.add("steps", (M, Y0, CW, 1.75), title="From this guide to the figures", items=[
        {"title": "This guide", "text": "What the industry is and how its companies earn."},
        {"title": "The analysis deck", "text": "Every company's figures, part by part, with how each figure is built."},
        {"title": "The theme's page", "text": "Live figures, news and each company in its own words, in StratLab."}])
    wrote = ("The overview, each part's description, the tailwinds and risks" + (", and the industry primer: " + ", ".join(dict.fromkeys(ai_bits)) if ai_bits else "")
             + ", from general knowledge with no figures.")
    s.add("cards", (M, Y0 + 2.0, CW, BOT - Y0 - 2.0), cols=3, fill=True, size=13, items=[
        {"title": "Where the figures come from", "lines": ["Every figure is from the companies' own reported numbers, as StratLab stores them, latest year.",
                                                           "Medians need at least 3 companies."]},
        {"title": "What the AI wrote", "lines": [wrote]},
        {"title": "What this guide is not", "lines": ["Not investment advice: it explains how the industry works, never whether any company or share is worth owning."]}])
    slides.append(s)
    for x in slides:
        x.guide = True
    gate = guide_gate(slides)
    slides[0].gate = gate
    return slides, footer


def claims_shown(tw: list, rk: list) -> tuple[list, list]:
    """guide183 (the live Hospitals, Chemicals, FMCG and Private banks guides: "2 tailwinds and 2 risks" beside their analysis decks' 3 and
    4): the tailwinds and risks the guide shows, the same ones as the analysis deck's page (deck.py's "Tailwinds and risks"): those with a
    dated source first, each kept in the map's order; every one when neither list is longer than CLAIMS_EACH, else as many risks as
    tailwinds, CLAIMS_EACH at most (all of the one list the map has, when it has no other)."""
    dated = lambda c: c.get("status") == "current" and bool(c.get("source"))      # noqa: E731
    tw, rk = sorted(tw, key=lambda c: not dated(c)), sorted(rk, key=lambda c: not dated(c))
    if len(tw) <= CLAIMS_EACH and len(rk) <= CLAIMS_EACH:
        return tw, rk
    k = min(CLAIMS_EACH, min(len(tw), len(rk)) or CLAIMS_EACH)
    return tw[:k], rk[:k]


def largest(x: dict, k: int = 3) -> tuple[list, bool]:
    """guide172: (a part's `k` largest companies, whether one is placed by its revenue): every company the map places in the part, its words
    checked or not (the cards say nothing of that), by market value; a company whose market value StratLab doesn't show (left out of the
    totals, as InterGlobe Aviation's on the live Airlines guide) placed by its revenue, ahead of the first company with a market value whose
    revenue is smaller; one with neither last."""
    seen, cos = set(), []
    for c in x.get("companies") or []:
        if isinstance(c, dict) and (c.get("name") or c.get("symbol")) and c.get("symbol") not in seen:
            seen.add(c.get("symbol"))
            cos.append(c)
    num = lambda z: z if isinstance(z, (int, float)) and z > 0 else None      # noqa: E731
    ranked = sorted((c for c in cos if num(c.get("cap"))), key=lambda c: -c["cap"])
    placed = False
    for c in sorted((c for c in cos if not num(c.get("cap")) and num(c.get("revenue"))), key=lambda c: -c["revenue"]):
        at = next((i for i, o in enumerate(ranked) if (num(o.get("revenue")) or 0) < c["revenue"] and not o.get("_by_rev")), len(ranked))
        ranked.insert(at, {**c, "_by_rev": True})
    ranked += [c for c in cos if not num(c.get("cap")) and not num(c.get("revenue"))]
    top = ranked[:k]
    placed = any(c.get("_by_rev") for c in top)
    return top, placed


def brief_name(c: dict) -> str:
    """A company's name on a part's card: its legal ending left off ("InterGlobe Aviation", "TAAL Tech"), the name as filed otherwise."""
    name = D.clean_name(c.get("name") or c.get("symbol") or "")
    t = name
    while D._LEGAL_TAIL.search(t) and len(t.split()) > 1:
        t = D._LEGAL_TAIL.sub("", t)
    t = t.strip(" ,;:-–&")
    return t if re.search(r"[^\W\d_]{2}", t) else name


def brief_card(c: dict, cw: float, room: float) -> dict | None:
    """One part's card that shows whole at 11 pt in a card `cw` wide and `room` tall: its three largest names, then two, with what the part
    does whole, then a whole part shorter at a time; None when no form with two names (or all it has) shows whole."""
    desc, size_line, names = c["lines"][0], c["lines"][1], [x_ for x_ in c["_names"] if x_]
    descs, d = [desc], desc
    while (d := D._shorter(d)):
        descs.append(d)
    ks = sorted({min(3, len(names)), min(2, len(names))}, reverse=True)
    for d in descs:
        for k in ks:
            it = {"title": c["title"], "lines": [d, size_line] + ([f"Largest: {', '.join(names[:k])}."] if k else [])}
            if D.card_height(it, cw, False, BODY_MIN) <= room:
                return it
    return None


def brief_cols(n: int) -> int:
    return 1 if n == 1 else 2 if n in (2, 4) else 3 if n in (3, 5, 6) else 4


def brief_pages(cards: list, box: tuple, most: int = 3) -> list[tuple[int, list]]:
    """[(columns, cards)] a page: the fewest pages (at most `most`) on which every card shows whole with what its part does and its largest
    names (brief_card); else `most` pages, a card that still can't show whole keeping its size and largest names and leaving off what the
    part does (never its names: the layout gate would drop the last line)."""
    x, y, w, h = box
    n = len(cards)

    def page(chunk, strict):
        cols = brief_cols(len(chunk))
        rows = -(-len(chunk) // cols)
        cw, room = (w - 0.25 * (cols - 1)) / cols, (h - 0.25 * (rows - 1)) / rows
        out = []
        for c in chunk:
            it = brief_card(c, cw, room)
            if it is None:
                if strict:
                    return None
                names = [x_ for x_ in c["_names"] if x_]
                it = {"title": c["title"], "lines": [c["lines"][1]] + ([f"Largest: {', '.join(names[:2])}."] if names else [])}
            out.append(it)
        return cols, out

    def chunks(k):
        per, extra = divmod(n, k)
        out, i = [], 0
        for j in range(k):
            m_ = per + (1 if j < extra else 0)
            out.append(cards[i:i + m_])
            i += m_
        return [c_ for c_ in out if c_]

    for k in range(1, min(most, n) + 1):
        got = [page(ch, True) for ch in chunks(k)]
        if all(got):
            return got
    return [page(ch, False) for ch in chunks(min(most, n))]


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
                kind = {"cards": "card", "steps": "step", "flow": "flow", "nodes": "node", "icons": "card", "lanes": "step",
                        "moneymap": "step", "flowmap": "step"}.get(b["kind"], "label")
                out += [(kind, str(it[k_])) for k_ in ("title", "value", "note", "text", "sub") if it.get(k_)]
                out += [(kind, str(x)) for x in it.get("lines") or [] if x]
                out += [(kind, str(st[k_])) for st in it.get("steps") or [] for k_ in ("title", "text") if st.get(k_)]
        out += [("step", str(f.get("text"))) for f in b.get("flows") or [] if f.get("text")]
        out += [("step", str(t)) for t in b.get("also") or [] if t]          # guide183: a flow said under the money-flow picture
        if isinstance(b.get("how"), str):
            out.append(("label", b["how"]))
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
        seen: list = []
        body = D._render(slides, footer, f"{sector}: {TITLE_TAIL}", pdf=pdf, mark_line=line, seen=seen)
        return body, D.printed_ellipsis(getattr(slides[0], "gate", None) or {}, seen)       # deck177: and none printed in the file


def build_guide(v: dict, pdf: bool = False, marked: bool = False) -> bytes:
    """The guide as PowerPoint, or (`pdf`) the same pages as a PDF."""
    return build_guide_gated(v, pdf, marked)[0]
