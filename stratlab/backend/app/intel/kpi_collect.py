"""Sector figures from the companies' own filings, for the theme engine's lens pages (data lane, 13 Dec 2026).

The lens pages read each family's own measures (banks' CASA and NIM, cement's volume, capacity and EBITDA a tonne, hospitals' beds,
occupancy, ARPOB and length of stay, insurers' VNB margin and APE, telecom's ARPU and subscribers, and since lens174 every family's wider
set: hospitals' payor mix and bed pipeline, banks' PCR and loan mix, NBFCs' stage two and collection efficiency, ...) from what the app stores: business
updates (biz_updates), the exchange's results XBRL (sector_metrics: banks' GNPA and credit cost, insurers' ratios) and the quote-checked
document read (deepdive). Production stored almost none of the presentation measures: the document read is made only when a person asks
for it. This collector makes that read, for the companies the engine's themes count, one company at a time, and keeps what it finds where the
engine's readers already look (figures/readers.documents_reader merges it into the company's document read).

What is read, in order of trust:
1. Nothing that a structured filing already gives: autos' monthly units are the business updates' (biz_updates' own daily job), banks' GNPA
   and credit cost and insurers' solvency, claims and persistency are the results XBRL's (sector_metrics). Those families' measures are
   not asked for here.
2. The company's latest investor presentation (or the quarterly report it files as one): from the filings index first (doc_store: the text
   the nightly worker already keeps, no network read at all); only when the index holds none from the last FRESH_DAYS, the exchange's own
   list of the company's filings and the document itself (deepdive.documents / deepdive.readable, the deep dive's readers), never in the
   QUIET hours when the exchanges turn readers away, at most LOOKUPS_PER_DAY lists a day.
3. One AI read of that document (ai_providers.complete, a background job: bulk), asked only for the family's measures and, for a counted
   conglomerate with no stored segments, its reported segment revenue.

Every figure is kept only when all of these hold (`check_figure`), else it is held with why (never shown, never guessed):
- its quote is in the document word for word (case, spacing and the rupee glyph aside) and holds the number as written;
- its period is named: in its quote, by the column headings of its table (the figure must sit in its period's column), or it is the
  document's own quarter (the latest quarter end before it was filed, at most LAG_DAYS before);
- its unit is the measure's and is written beside it (the quote, or the table's heading within WINDOW characters);
- it is no plan, target or guidance, and within its measure's plausible range (F7: kpi_catalog's, or sector_ops.RULES' for a profile
  measure); a change on a year earlier is kept only when its own number is in the quote.
Cement's EBITDA a tonne is never taken as stated: the readers work it out from the EBITDA and the sales volume of the same period in the same
document (sector_reads._cement_matched); a stated figure is only a check: when the two disagree by more than EBITDA_T_GAP, the EBITDA is held.
A segment split is kept whole or not at all: every segment of one period and unit, each quote-checked, eliminations and unallocated lines
left out, a segment that is the sum of others (a parent) dropped, shares of the listed segments.

lens174 (16 Dec): every lens family's wider measures are asked too (ASKS: the core measures first, then the extended ones; the
sector_ops profile measures of PROFILE_ITEMS), each an Item built from its kpi_catalog entry, so it is read back under the key the lens
reads. Priority goes to the measures that drive each family: they are asked first and their passages get room in the excerpts first
(`excerpts`: at most PER_WORDS passages a measure, in the measures' order, up to EXCERPT characters). A measure that is itself a plan (beds,
capacity, rooms or bids being added: plan "pipeline") is kept only when its quote says so, as at the document's own quarter; any other
plan or target is held as before. A table row is laid under its heading row's columns (period columns and change columns such as "YoY")
one way only: with its change columns filled, or with blanks only at its end (the leading blocks filled); a row that fits more than one
way is held. A document already read is read again for the measures added since only within AGAIN_SHARE of the day's reads.

Bounded (Railway's $20 a month, the AI budget): no thread of its own. The theme re-check job's idle turn (theme_recheck.Job.tick, every
IDLE seconds while no theme waits, leader only, in the memory guard's turn) calls `tick`, which reads at most PER_TICK companies, at most
PER_DAY document reads a day (KPI_READS_PER_DAY; 0 turns it off). Only companies of themes people open on the engine are read: an engine
build (serve.dive_for / serve.shadow) notes its counted members (`note_theme`), the largest PER_THEME of each theme, the largest first. A
company's read is kept per document (KEY): read again only when a newer document is filed, or when what is wanted of it grew. One document's
text at a time (MAX_CHARS at most), dropped when its read is done.

depth210 (23 Dec: 107 of 214 captured Indian companies never on the list, and 66 of the 84 looked at were never looked up on the exchange, so
their decks' industry pages said "not stored yet"):
- a company's own deck or page asks for its read (`read_now`, from company_engine/measure_reads: within the company decks' own budget of
  companies a day, counted here as "click" and never against PER_DAY): one AI read of its latest results presentation;
- a company whose index holds no recent presentation and that was looked at while the exchange could not be asked (the QUIET hours, or the
  day's lookups spent) is looked at again when it next can (`_seen_at`), not a day later at the same quiet hour;
- the document read is the results season's presentation (`prefer`: filed within SEASON_DAYS of its quarter's end) before a later investor
  day's or conference's deck of the same quarter, which states few of the measures."""
from __future__ import annotations

import json
import os
import re
from datetime import date, datetime, timedelta, timezone
from typing import NamedTuple

IST = timezone(timedelta(hours=5, minutes=30))
VERSION = 1
READER = 2                      # depth210: how a reply is checked and asked (2: a chart's row by its own axis; the quote from the measure's name). A
                                # document an earlier reader read, most of whose measures it left, is read once more within AGAIN_SHARE
KEY = "kpiread:v1:"             # kpiread:v1:<SYMBOL>: the company's read (its document, figures, segments, held figures, tries)
WANT_KEY = "kpiread:want"       # {"<SYMBOL>": {"fam", "rev", "rank", "seg", "themes", "day"}}: the companies the opened themes count
DAY_KEY = "kpiread:day:"        # kpiread:day:<YYYY-MM-DD (IST)>: {"reads", "lookups"}
STATUS_KEY = "kpiread:status"   # the last read, for Admin
LOOKED_KEY = "kpiread:looked"   # {"<SYMBOL>": when its latest document was last looked for}: one read a turn, not one a company
PER_DAY = 20                    # document reads (AI) a day; KPI_READS_PER_DAY overrides, 0 is off
LOOKUPS_PER_DAY = 40            # exchange filing lists looked up a day (only for a company the index holds no recent document of)
CLICKS_MOST = 100               # depth210: reads the companies' own decks and pages asked for, a day (their real bound is the decks' budget of
                                # companies a day, company_engine/reads.COMPANY_READS_PER_DAY; this is the backstop)
PER_TICK = 1                    # companies read in one idle turn
SCAN = 40                       # companies of the list looked at in one idle turn
PER_THEME = 10                  # largest counted members a theme notes
MAX_WANT = 300
WANT_DAYS = 30                  # a company no opened theme has noted for this long leaves the list
DOC_DAYS = 200                  # documents filed this recently are read
YEAR_DAYS = 400                 # Release 236: where nothing was filed in DOC_DAYS, the last year's results call or presentation
FRESH_DAYS = 100                # an indexed document this recent is the latest quarter's: no exchange lookup
LAG_DAYS = 100                  # a document's own quarter ends at most this long before it was filed (sector_ops.LAG_DAYS)
CHECK_HOURS = 20                # a company's latest document looked for at most this often
LOOKUP_DAYS = 3                 # ...and the exchange's list of its filings at most this often
RETRY_HOURS = 24                # a read that failed is tried again after this long...
MAX_TRIES = 2                   # ...at most this many times a document
MAX_CHARS = 160_000             # a document's text read at most
EXCERPT = 20_000                # the excerpts the AI reads (lens174: 14,000 before the wider measures)
PER_WORDS = 4                   # passages a measure's words get in the excerpts, at most
WINDOW = 1500                   # characters before a quote where its table's period headings and unit are looked for
AFTER = 300                     # ...and after it, for the unit (a chart's title under its figures)
NAMED = 400                     # characters before a quote where a table row's column heading may name its measure
EBITDA_T_GAP = 0.10             # a worked-out EBITDA a tonne this far from the one the document states: the EBITDA is held
QUIET = ("22:00", "07:00")      # IST: no exchange or company-site read (the sources turn readers away at night): the index only
MAX_FIGURES = 60                # figures of one reply checked (and held ones kept), at most (lens174: a family asks up to 30 measures)
AGAIN_SHARE = 0.5               # lens174: reads of a document already read, for the measures added to the family since, take at most this
                                # share of a day's reads (a newer document, or a company not yet read, always has the rest)
KINDS = ("presentation",)
EARLIER_KEYS = {"banks": ("casa",)}     # depth210: the measures whose earlier quarters are looked for in the company's earlier presentations
EARLIER_QUARTERS = 7            # ...this many quarters before the latest (eight in all)
EARLIER_DAYS = 760              # ...in the exchange's list of its filings this far back
EARLIER_STEP = 6.0              # ...and points of a share an earlier quarter may stand from the kept quarter nearest to it
EARLIER_A_TURN = 4              # ...documents a click, at most
SEASON_DAYS = 62                # depth210: a presentation filed this soon after its quarter's end is the results' own (45 days for a quarter,
                                # 60 for the year), read before a later one of the same quarter (an investor day, a conference)
# hist201 (the owner: "Start bank history"): every quarter a kept figure's own quote states (a table row's other period columns, a sentence
# naming earlier periods) is kept too, each checked as a figure of its own, in the record's "series" (a measure's points by period, at
# most SERIES_MOST, oldest dropped); no further AI read: the quote the latest figure was kept on already holds them
ROWS_V = 1                      # depth210: how a document's own table rows are read (kpi_rows); a document read before is looked through once, no AI
SERIES_V = 1                    # a record read before its series were kept has them added from its document's text (no AI) when the text is at hand
SERIES_MOST = 12                # periods a measure keeps
SERIES_DAYS = 1100              # an earlier column is kept up to this long before the document was filed (twelve quarters and a lag)
_BASIS = re.compile(r"\b(standalone|consolidated)\b", re.I)
_SIGNED = re.compile(r"(?<![A-Za-z0-9])[-−]\s*\d|\(\s*\d")


class Item(NamedTuple):
    key: str                    # kpi_catalog key, metric_registry id (a sector_ops profile measure) or "ebitda_q" / "ebitda_t_stated"
    name: str                   # the measure name written, which the readers' names say (kpi_catalog.names, sector_reads._EBITDA ...)
    kind: str                   # pct | money (₹ crore) | rate (₹ a unit) | count | million | mtonnes | days | gb
    ask: str                    # what the AI is asked for
    words: str                  # where in the document to look (regex for the excerpts)
    lo: float                   # plausible range (F7), in the stored unit
    hi: float
    change: bool = False        # its change on a year earlier is asked too (a growth KPI reads it: ape_growth, subscriber_growth)
    keep: bool = True           # False: a check only (cement's stated EBITDA a tonne), never kept as a figure
    plan: str = ""              # lens174: "pipeline" a measure that is itself a plan (beds, capacity or rooms being added: its quote must say
                                # so), "stated" one stated at the document's date whatever its tense (capex per bed); "" a figure of a period
    word: str = ""              # a count's unit as kept ("8522 beds", "48 hospitals"); "" a bare number


FAMILIES: dict[str, tuple[Item, ...]] = {
    "banks": (
        Item("casa", "CASA ratio", "pct", "CASA ratio: current and savings deposits over total deposits at the period's end (not an average)",
             r"\bCASA\b", 5, 80),
        Item("nim", "Net interest margin", "pct", "net interest margin (NIM) of the period, as stated (not a core or excluding figure)",
             r"net interest margin|\bNIM\b", 1, 12),
    ),
    "cement": (
        Item("ebitda_q", "EBITDA", "money", "EBITDA of the period for the company as a whole (consolidated if stated), in rupees",
             r"\bEBITDA\b", -50_000, 200_000),
        Item("cem_volume", "Cement sales volume", "mtonnes", "cement sales volume of the same period (tonnes sold, not production), "
             "for the company as a whole", r"volume|despatch|dispatch|\bMnT\b|\bmtpa\b", 0.05, 80),
        Item("cem_capacity", "Installed cement capacity", "mtonnes", "installed cement (grinding) capacity at the period's end, in million "
             "tonnes a year; never a planned or target capacity", r"capacity|\bmtpa\b", 0.3, 600),
        Item("cem_util", "Capacity utilisation", "pct", "cement capacity utilisation of the period", r"utili[sz]ation", 20, 130),
        Item("cem_realisation", "Cement realisation per tonne", "rate", "cement realisation (revenue) per tonne of the period, in rupees",
             r"reali[sz]ation", 1500, 20_000),
        Item("ebitda_t_stated", "EBITDA per tonne (stated)", "rate", "EBITDA per tonne of the period as the document states it, in rupees",
             r"EBITDA\s*(?:₹|rs\.?)?\s*(?:/|per)\s*(?:t\b|mt\b|tonne)", 100, 6000, keep=False),
    ),
    "hospitals": (
        Item("beds_op", "Operational beds", "count", "operational (operating) beds at the period's end, for the company as a whole",
             r"\bbeds?\b", 10, 500_000, word="beds"),
        Item("occupancy", "Bed occupancy", "pct", "bed occupancy of the period, for the company as a whole", r"occupan", 10, 100),
        Item("arpob", "ARPOB", "rate", "average revenue per occupied bed (ARPOB) a day, in rupees (often a row \"ARPOB (Rs)\" or "
             "\"ARPOB (₹/day)\" of a table, or a chart's figure)", r"\bARPOBD?\b|revenue per occupied bed|revenue per bed[- ]day", 3000, 1_000_000),
        Item("alos", "Average length of stay", "days", "average length of stay (ALOS), in days", r"\bALOS\b|length of stay", 1, 15),
    ),
    "insurance": (
        Item("vnb_margin", "VNB margin", "pct", "VNB margin (new business margin) of the period", r"\bVNB\b|new business margin", 5, 50),
        Item("vnb", "Value of new business", "money", "value of new business (VNB) of the period, in rupees", r"\bVNB\b|value of new business",
             1, 1_000_000),
        Item("ape", "APE", "money", "total annualised premium equivalent (APE) of the period, in rupees, with its change on a year earlier",
             r"\bAPE\b|annuali[sz]ed premium", 1, 10_000_000, change=True),
    ),
    "telecom": (
        Item("arpu", "ARPU", "rate", "mobile ARPU (average revenue per user a month) in India, in rupees", r"\bARPU\b|revenue per user", 50, 1000),
        Item("subscribers", "Mobile subscribers", "million", "mobile customers (subscribers) in India at the period's end, with their change "
             "on a year earlier", r"customer base|subscriber|\bcustomers\b", 0.1, 2000, change=True),
        Item("churn", "Monthly churn", "pct", "monthly churn of mobile customers", r"\bchurn\b", 0, 20),
        Item("data_per_user", "Data usage per user", "gb", "mobile data usage per customer a month, in GB", r"data usage|\bGBs?\b", 0.5, 200),
    ),
}
# lens174: the wider measures of every family (the lens files' core measures first, then the extended ones): (catalogue key, what the AI is
# asked, the words that name it in a document[, plan mode][, change asked too]). Each becomes an Item from its kpi_catalog entry (its name,
# unit, plausible range), so what is kept here is read back under the very key the lens reads (sector_reads, measures.pick).
ASKS: dict[str, tuple] = {
    "airlines": (
        ("fuel_share", "fuel costs' share of operating costs, in %", "fuel"),
        ("rask", "revenue per available seat kilometre (RASK) of the period, in rupees", r"\bRASK\b|seat (?:km|kilomet)"),
        ("cask", "cost per available seat kilometre (CASK) of the period, fuel included, in rupees", r"\bCASK\b|seat (?:km|kilomet)"),
        ("cask_ex_fuel", "cost per available seat kilometre excluding fuel (CASK ex-fuel) of the period, in rupees",
         r"\bCASK\b|ex-?fuel|seat (?:km|kilomet)"),
        ("market_share", "the airline's domestic passenger market share of the period, in %", "market share"),
        ("fleet", "aircraft in the fleet at the period's end", "fleet|aircraft"),
        ("ancillary_share", "ancillary revenue's share of revenue, in %", "ancillary"),
        ("intl_capacity_share", "international flying's share of capacity (ASKs), in %", "international"),
        ("capacity_growth", "capacity (ASK) growth on the same period a year earlier, in %", r"capacity|\bASKs?\b"),
        ("grounded", "aircraft on ground (grounded) at the period's end", r"\bAOGs?\b|grounded|on ground"),
        ("net_debt", "net debt (borrowings less cash) at the period's end, in rupees, negative when the company holds net cash",
         "net (?:debt|cash|borrowings?)"),
    ),
    "auto_components": (
        ("ev_share", "electric vehicles' share of the company's units sold (or of its revenue, for a parts maker), in %", r"\bEVs?\b|electric"),
        ("comp_order_book", "the order book (orders in hand or lifetime order value) at the period's end, in rupees",
         "order book|backlog|orders? in hand|lifetime"),
        ("aftermarket_share", "replacement (aftermarket) sales' share of revenue, in %", "replacement|after-?market|channel mix"),
        ("rm_share", "raw material costs as a share of revenue for the period, in %", r"raw material|material cost|\bRM\b"),
        ("content_per_vehicle", "content (kit value) per vehicle, in rupees", r"content per vehicle|\bCPV\b|kit value"),
        ("top_client_share", "the largest client's share of revenue, in %",
         "largest (?:client|customer)|top (?:client|customer)|customer concentration"),
        ("capacity_util", "capacity utilisation of the period, in %", r"utili[sz]ation"),
    ),
    "autos": (
        ("realisation", "average realisation (revenue) per vehicle sold of the period, in rupees", r"reali[sz]ation|per vehicle|\bASP\b"),
        ("market_share", "the company's domestic market share in its main vehicle segment, as stated, in %", "market share"),
        ("uv_share", "utility vehicles' (SUVs') share of the company's passenger vehicle units, in %", r"utility vehicles?|\bSUVs?\b|\bUVs?\b"),
        ("spares_share", "spare parts' (aftermarket) share of revenue, in %", "spares?|spare parts|after-?market"),
        ("ebitda_per_vehicle", "EBITDA per vehicle sold of the period, in rupees", r"EBITDA\s*(?:per|/)\s*(?:vehicle|unit)"),
        ("dealer_inventory", "inventory held by dealers (channel inventory), in days", "dealer|channel inventory|channel stock|inventory"),
        ("rm_share", "raw material costs as a share of revenue for the period, in %", r"raw material|material cost|\bRM\b"),
        ("capacity_util", "capacity utilisation of the period, in %", r"utili[sz]ation"),
    ),
    "banks": (
        ("crar", "total capital adequacy ratio (CRAR) at the period's end, in %", r"\bCRAR\b|capital adequacy|\bCAR\b"),
        ("pcr", "provision coverage ratio (PCR) at the period's end, excluding technical write-offs where both are given (for a lender reporting stages, the stage 3 coverage), in %",
         r"provision(?:ing)? coverage|\bPCR\b|coverage"),
        ("cost_income", "cost-to-income ratio of the period, in %", "cost[- ]to[- ]income|cost ?/ ?income|cost-income"),
        ("slippage", "gross slippage ratio of the period (fresh NPAs over advances, annualised if stated so), in %", "slippage"),
        ("retail_share", "retail loans as a share of gross advances (the loan mix), in %", r"\bretail\b|loan mix|advances mix|loan book"),
        ("cd_ratio", "credit-deposit ratio (advances over deposits) at the period's end, in %",
         r"credit[- ]deposit|\bCD ratio|loan[- ]to[- ]deposit|\bLDR\b"),
        ("cost_of_deposits", "cost of deposits of the period, in %", "cost of deposits"),
        ("yield_loans", "yield on advances (loans) of the period, in %", "yield"),
        ("lcr", "liquidity coverage ratio (LCR) of the period, in %", r"liquidity coverage|\bLCR\b"),
        ("wholesale_share", "wholesale (corporate) loans as a share of gross advances, in %", "wholesale|corporate|loan mix|advances mix"),
        ("msme_share", "MSME and business-banking loans as a share of gross advances, in %",
         r"\bMSMEs?\b|\bSMEs?\b|business banking|small business"),
        ("agri_share", "agriculture loans as a share of gross advances, in %", r"\bagri\w*|\bfarm|kisan"),
        ("unsecured_share", "unsecured loans (personal loans, credit cards, microfinance) as a share of the loans, in %", "unsecured"),
        ("fee_growth", "fee (and commission) income growth on the same period a year earlier, in %", r"\bfees?\b"),
        ("branches", "the number of branches at the period's end", "branch"),
    ),
    "capital_goods": (
        ("order_cover", "the order book as a multiple of the trailing year's revenue, as stated (for example 3.2x)",
         "order (?:book|backlog)|book[- ]to[- ](?:revenue|sales)|cover"),
        ("govt_order_share", "government and public-sector customers' share of the order book, in %",
         r"government|govt|public sector|\bPSU|order book"),
        ("export_order_share", "exports' (international orders') share of the order book, in %", "exports?|international|overseas"),
        ("inflow_growth", "order inflow growth on the same period a year earlier, in %", "order (?:inflows?|intake|wins?)"),
        ("bid_pipeline", "the value of bids submitted or tenders in the pipeline, in rupees, as the document states it at its date",
         r"\bbids?\b|tender|pipeline|enquir", "pipeline"),
        ("services_share", "services (and spares) share of revenue, in %", "services?|after-?market|spares"),
    ),
    "cement": (
        ("volume_growth", "cement sales volume growth on the same period a year earlier, in %", r"volume"),
        ("cem_cost_t", "total operating cost per tonne of the period, in rupees",
         r"cost\s*(?:per|/)\s*(?:tonne|ton|t\b|mt)|\bcost\s*\((?:rs\.?|₹)\s*/\s*(?:t|mt|tonne)\)|\bcost PMT\b"),
        ("capacity_pipeline", "the capacity the company is adding (under construction or announced expansion), in million tonnes a year, as the document states it at its date",
         "expansion|pipeline|under construction|capacity addition|being added|to be added", "pipeline"),
        ("fuel_t", "power and fuel cost per tonne of the period, in rupees", "fuel"),
        ("freight_t", "freight (logistics) cost per tonne of the period, in rupees", "freight|logistic"),
        ("green_power", "green power's share of the company's power use (waste heat recovery and renewables), in %",
         "green power|green energy|renewable|WHRS"),
        ("blended_share", "blended cement's share of cement sales, in %", "blended"),
        ("trade_share", "the trade (retail) channel's share of cement sales, in %", r"\btrade\b"),
        ("premium_share", "premium products' share of trade sales (or volumes), in %", "premium"),
        ("net_debt", "net debt (borrowings less cash) at the period's end, in rupees, negative when the company holds net cash",
         "net (?:debt|cash|borrowings?)"),
    ),
    "paper": (
        ("realisation_t", "net sales realisation per tonne of paper, board or packaging sold in the period, in rupees", "reali[sz]ation|selling price"),
        ("ebitda_t", "EBITDA per tonne sold in the period, in rupees", r"EBITDA\s*(?:/|per)\s*(?:t\b|mt\b|ton)"),
        ("sales_volume", "tonnes of paper, board or packaging sold in the period, in million tonnes", "volume|despatch|dispatch|sold"),
        ("capacity_util", "capacity utilisation of the period, in %", "utili[sz]ation"),
        ("volume_growth", "sales volume growth on the same period a year earlier, in %", "volume"),
        ("gross_margin", "gross margin of the period, in %", "gross (?:profit )?margin"),
        ("production", "tonnes of paper, board or packaging made in the period, in million tonnes", "production|produced"),
        ("net_debt", "net debt (borrowings less cash) at the period's end, in rupees, negative when the company holds net cash",
         "net (?:debt|cash|borrowings?)"),
    ),
    "chemicals": (
        ("volume_growth", "volume growth on the same period a year earlier, in %", r"volume"),
        ("gross_margin", "gross margin of the period, in %", "gross (?:profit )?margin"),
        ("capacity_util", "capacity utilisation of the period, in %", "utili[sz]ation"),
        ("specialty_share", "specialty chemicals' share of revenue, in %", "speciality|specialty"),
        ("csm_share", "custom synthesis and contract manufacturing's share of revenue, in %",
         r"\bCSM\b|\bCDMO\b|\bCRAMS\b|custom synthesis|contract manufacturing"),
    ),
    "durables": (
        ("volume_growth", "volume growth on the same period a year earlier (underlying, as stated), in %", "volume"),
        ("import_content", "imported materials and parts as a share of material costs, in %", "import"),
        ("gross_margin", "gross margin of the period, in %", "gross (?:profit )?margin"),
        ("ad_share", "advertising and promotion spend as a share of sales, in %", r"advertis|\bA ?& ?P\b|ad spend|brand"),
        ("market_share", "the company's market share in its main product category, as stated, in %", "market share"),
        ("ecom_share", "e-commerce (and quick commerce) share of sales, in %", "e-?commerce|online|quick[- ]commerce"),
        ("inhouse_share", "the share of products (by value) the company makes in-house rather than buys in, in %",
         "in-?house|backward integration"),
        ("dealers", "the number of dealers and retail touchpoints at the period's end", "dealers?|touch ?points?|channel partners"),
        ("capacity_util", "capacity utilisation of the period, in %", r"utili[sz]ation"),
    ),
    "fmcg": (
        ("volume_growth", "volume growth on the same period a year earlier (underlying, as stated), in %", "volume"),
        ("gross_margin", "gross margin of the period, in %", "gross (?:profit )?margin"),
        ("ad_share", "advertising and promotion spend as a share of sales, in %", r"advertis|\bA ?& ?P\b|ad spend|brand"),
        ("rural_share", "rural sales' share of domestic sales, in %", r"\brural"),
        ("price_growth", "price-led growth (price and mix) on the same period a year earlier, in %", r"\bprice|pricing"),
        ("alt_channel_share", "modern trade and e-commerce (alternate channels') share of domestic sales, in %",
         "modern trade|alternate channels?|e-?commerce|quick commerce|channel"),
        ("intl_rev_share", "the international (overseas) business's share of revenue, in %", "international|overseas"),
        ("rural_growth", "rural sales (or volume) growth on the same period a year earlier, in %", r"\brural"),
        ("urban_growth", "urban sales (or volume) growth on the same period a year earlier, in %", r"\burban"),
        ("direct_reach", "the retail outlets the company reaches directly at the period's end, in millions (or lakh, as written)",
         "direct reach|outlets|coverage"),
        ("ecom_share", "e-commerce (and quick commerce) share of sales, in %", "e-?commerce|online|quick[- ]commerce"),
    ),
    "hospitals": (
        ("payor_insurance", "the share of hospital revenue paid by insurers and TPAs (from the payor mix), in %",
         r"payor|payer|\bTPAs?\b|insurance"),
        ("payor_cash", "the share of hospital revenue paid by patients themselves (cash or self-pay, from the payor mix), in %",
         r"payor|payer|self[- ]pay|\bcash\b"),
        ("payor_govt", "the share of hospital revenue paid under government and institutional schemes (CGHS, ECHS, PMJAY, state schemes, PSUs), in %",
         "payor|payer|schemes?|CGHS|ECHS|PM-?JAY|government|institutional"),
        ("intl_patients", "the share of hospital revenue from international (overseas) patients, in %",
         "international|overseas|medical (?:value )?travel|medical tourism"),
        ("ip_share", "inpatient (IP) revenue as a share of hospital revenue (the IP and OP split), in %", r"in-?patient|\bIP\b"),
        ("beds_pipeline", "the beds the company is adding over the next few years (its bed pipeline: under construction or announced), as the document states it at its date",
         "pipeline|to be added|being added|bed additions?|expansion|under construction", "pipeline"),
        ("arpob_growth", "ARPOB growth on the same period a year earlier, in %", r"\bARPOB\b"),
        ("mature_margin", "EBITDA margin of the mature (established) hospitals for the period, in %", r"\bmature\b|established"),
        ("new_margin", "EBITDA margin of the new (developing, ramping-up) hospitals for the period, in %, negative for a loss",
         r"\bnew (?:units?|hospitals?)|emerging|developing|ramp"),
        ("ebitda_per_bed", "EBITDA per bed, annualised, in rupees (lakh or crore, as written)",
         r"EBITDA\s*(?:per|/)\s*(?:operational |occupied )?bed"),
        ("capex_per_bed", "the capital cost of adding one bed (capex per bed) the company states for its projects, in rupees (lakh or crore, as written)",
         r"(?:capex|cost)\s*(?:per|/)\s*bed", "stated"),
        ("oncology_share", "oncology's share of hospital revenue (from the specialty mix), in %", "oncology|cancer|specialty mix|speciality mix"),
        ("cardiac_share", "cardiac sciences' share of hospital revenue (from the specialty mix), in %", r"cardi\w*|specialty mix|speciality mix"),
        ("doctors", "the number of doctors (clinicians) on the company's rolls at the period's end", "doctors|clinicians|physicians"),
        ("hospitals_n", "the number of hospitals the company operates at the period's end", "hospitals"),
        ("cities", "the number of cities the company's hospitals are in at the period's end", "cities"),
        ("ip_volume", "inpatient admissions (IP volumes or discharges) of the period", "admissions|discharges|IP volumes?|in-?patient volumes?"),
    ),
    "hotels": (
        ("room_pipeline", "rooms (keys) signed or under development, not yet open (the room pipeline), as the document states it at its date",
         "pipeline|signed|under development|to be added", "pipeline"),
        ("revpar_growth", "RevPAR growth on the same period a year earlier, in %", "RevPAR"),
        ("asset_light_share", "managed and franchised hotels' share of the company's rooms, in %",
         "managed|franchised|asset[- ]light|management contract"),
        ("fnb_share", "food and beverage (F&B) share of revenue, in %", "F ?& ?B|food (?:and|&) beverage"),
        ("hotels_n", "hotels in operation at the period's end", "hotels"),
        ("mgmt_fees", "management fees (fee income from managed hotels) of the period, in rupees", "management fees?|fee income"),
        ("net_debt", "net debt (borrowings less cash) at the period's end, in rupees, negative when the company holds net cash",
         "net (?:debt|cash|borrowings?)"),
    ),
    "insurance": (
        ("persistency_61", "61st-month persistency (by premium) of the period, in %", "persistency"),
        ("embedded_value", "embedded value (EV, or Indian embedded value) at the period's end, in rupees", r"embedded value|\bIEV\b|\bEV\b"),
        ("roev", "operating return on embedded value (RoEV) of the period, in %", r"return on (?:embedded value|EV)|\bRoEV\b"),
        ("protection_share", "protection (term) products' share of APE, in %", "protection|product mix"),
        ("ulip_share", "unit-linked (ULIP) products' share of APE, in %", r"\bULIPs?\b|unit[- ]linked|product mix"),
        ("banca_share", "bancassurance's share of new business (APE or premium), in %", "banca|channel mix|distribution mix"),
        ("agency_share", "the agency channel's share of new business (APE or premium), in %", r"\bagency\b|channel mix|distribution mix"),
        ("market_share", "the insurer's market share (of new business premium for a life insurer, of gross direct premium for a general one), in %",
         "market share"),
        ("health_share", "health insurance's share of gross written premium, in %", r"\bhealth\b|product mix|portfolio mix"),
    ),
    "it_services": (
        ("deal_wins", "total contract value (TCV) of deals won in the period, in US dollars, $ million", r"deal wins|\bTCV\b|total contract value"),
        ("cc_growth", "revenue growth in constant currency on the same period a year earlier, in %", r"constant currency|\bCC\b"),
        ("utilisation", "utilisation of the period (billed staff over staff), in %", "utili[sz]ation"),
        ("top10_share", "the ten largest clients' share of revenue, in %", "top ?(?:10|ten)|client concentration"),
        ("ebit_margin", "EBIT (operating) margin of the period, in %", r"\bEBIT\b|operating margin"),
        ("usd_growth", "revenue growth in US dollars (reported currency) on the same period a year earlier, in %",
         r"USD|US\$|\$|dollar|reported currency"),
        ("na_share", "North America's (or the Americas') share of revenue, in %", "north america|americas|geograph"),
        ("bfsi_share", "banking, financial services and insurance (BFSI)'s share of revenue, in %",
         r"\bBFSI\b|\bBFS\b|financial services|verticals?"),
        ("net_adds", "net employees added in the period (negative when headcount fell)", "net (?:additions?|hires|adds?|reduction)|headcount"),
        ("europe_share", "Europe's share of revenue (UK included), in %", r"europe|\bUK\b|geograph"),
        ("top5_share", "the five largest clients' share of revenue, in %", "top ?(?:5|five)|client concentration"),
        ("clients_100m", "the number of clients with revenue of $100 million or more a year (the $100m+ client bucket)",
         r"100\s*(?:mn|million|m)\b|client (?:metrics|buckets?)|client data"),
        ("offshore_share", "offshore's share of revenue (or of effort, as stated), in %", "offshore"),
        ("fixed_price_share", "fixed-price projects' share of revenue, in %", "fixed[- ]price"),
        ("dso", "days sales outstanding (DSO) at the period's end, in days", r"\bDSO\b|days sales outstanding"),
        ("usd_revenue", "revenue of the period in US dollars, in $ million, with the change on a year earlier",
         r"USD|US\$|\$\s?(?:mn|m\b|million)|dollar", "", True),
    ),
    "metals": (
        ("ebitda_t", "EBITDA per tonne sold of the period, in rupees", r"EBITDA\s*(?:₹|rs\.?)?\s*(?:/|per)\s*(?:t\b|mt\b|tonne)"),
        ("sales_volume", "sales volume (tonnes sold) of the period, in million tonnes", "volume|despatch|dispatch|deliveries"),
        ("capacity_util", "capacity utilisation of the period, in %", "utili[sz]ation"),
        ("realisation_t", "average realisation (revenue) per tonne sold of the period, in rupees", "reali[sz]ation|selling price"),
        ("cost_t", "cost of production per tonne of the period, in rupees", r"cost\s*(?:per|/)\s*(?:tonne|ton|t\b|mt)|cost of production"),
        ("metal_capacity", "installed production capacity at the period's end, in million tonnes a year", r"capacity|\bmtpa\b"),
        ("capacity_pipeline", "the capacity the company is adding (under construction or announced expansion), in million tonnes a year, as the document states it at its date",
         "expansion|pipeline|under construction|capacity addition|being added|to be added", "pipeline"),
        ("production", "production of the period (crude steel, metal or saleable product, the company's main one), in million tonnes",
         "production"),
        ("value_added_share", "value-added (downstream) products' share of sales, in %", r"value[- ]added|\bVAP\b"),
        ("net_debt", "net debt (borrowings less cash) at the period's end, in rupees, negative when the company holds net cash",
         "net (?:debt|cash|borrowings?)"),
        ("volume_growth", "sales volume growth on the same period a year earlier, in %", r"volume|deliveries"),
    ),
    "nbfc": (
        ("nim", "net interest margin (NIM) of the period, as stated (not a core or excluding figure), in %", r"net interest margin|\bNIM\b"),
        ("aum", "assets under management (AUM) at the period's end, in rupees, with the change on a year earlier",
         r"assets under management|\bAUM\b", "", True),
        ("cost_of_funds", "cost of funds (borrowings) of the period, in %", "cost of (?:funds|borrowings?)"),
        ("crar", "total capital adequacy ratio (CRAR) at the period's end, in %", r"\bCRAR\b|capital adequacy|\bCAR\b"),
        ("yield_loans", "yield on advances (loans) of the period, in %", "yield"),
        ("spread", "the spread (yield on loans less cost of funds) of the period, in %", r"\bspread"),
        ("stage2", "stage 2 assets as a share of the loan book (or AUM) at the period's end, in %", r"stage\s*-?\s*(?:2|II)\b"),
        ("collection_eff", "collection efficiency of the period, in %", "collection efficiency"),
        ("disb_growth", "disbursement growth on the same period a year earlier, in %", "disburse"),
        ("pcr", "provision coverage ratio (PCR) at the period's end, excluding technical write-offs where both are given (for a lender reporting stages, the stage 3 coverage), in %",
         r"provision(?:ing)? coverage|\bPCR\b|coverage"),
        ("opex_aum", "operating expenses over average AUM of the period, in %", "opex|operating (?:cost|expenses)"),
        ("cost_income", "cost-to-income ratio of the period, in %", "cost[- ]to[- ]income|cost ?/ ?income|cost-income"),
        ("disbursements", "loans disbursed in the period, in rupees, with the change on a year earlier", "disburse", "", True),
        ("customers", "customers (borrowers) at the period's end, in millions (or lakh, as written)", "customers|borrowers|customer franchise"),
        ("ltv", "the average loan-to-value (LTV) of the book, in %", r"loan[- ]to[- ]value|\bLTV\b"),
        ("branches", "the number of branches at the period's end", "branch"),
        ("lcr", "liquidity coverage ratio (LCR) of the period, in %", r"liquidity coverage|\bLCR\b"),
        ("unsecured_share", "unsecured loans (personal loans, credit cards, microfinance) as a share of the loans, in %", "unsecured"),
    ),
    "payments": (
        ("tpv_growth", "payment volume (GMV or TPV) growth on the same period a year earlier, in %", r"\bGMV\b|\bTPV\b|payment volume"),
        ("merchants", "merchants on the platform at the period's end, in millions (or lakh, as written)", "merchants?"),
        ("mtu", "monthly transacting users (MTU) of the period, in millions", r"\bMTUs?\b|monthly transacting|monthly active|\bMAUs?\b"),
        ("contribution_margin", "contribution margin (contribution profit over revenue) of the period, in %", "contribution"),
        ("loans_distributed", "the value of loans distributed (disbursed) through the platform in the period, in rupees", "loans?|disburse|credit"),
        ("devices", "payment devices (sound boxes, card machines) deployed with merchants at the period's end, in millions (or lakh, as written)",
         r"devices|soundbox|\bPOS\b|terminals"),
    ),
    "medtech": (                 # rel213: medical devices apart from hospitals
        ("gross_margin", "gross margin of the period, in %", r"gross (?:profit )?margin"),
    ),
    "pharma": (
        ("gross_margin", "gross margin of the period, in %", r"gross (?:profit )?margin"),
        ("india_growth", "India (domestic formulations) sales growth on the same period a year earlier, in %", "india|domestic"),
        ("rd_share", "research and development spend as a share of revenue, in %", r"\bR ?& ?D\b|research"),
        ("us_sales", "US (North America) sales of the period in US dollars, $ million, with the change on a year earlier",
         r"\bUS\b|North America|United States", "", True),
        ("us_growth", "US (North America) sales growth in dollars on the same period a year earlier, in %", r"\bUS\b|North America|United States"),
        ("anda_pending", "ANDAs filed and pending approval with the US FDA at the period's end", r"\bANDA"),
        ("anda_approvals", "ANDA final approvals received in the period", r"\bANDA|approvals?"),
        ("anda_filed", "ANDAs filed in the period", r"\bANDA"),
        ("row_share", "rest of world (emerging markets) share of revenue, in %", r"rest of (?:the )?world|\bRoW\b|emerging markets|geograph"),
        ("api_share", "active pharmaceutical ingredients (API) business's share of revenue, in %", r"\bAPIs?\b|active pharmaceutical"),
        ("chronic_share", "chronic therapies' share of India sales, in %", "chronic"),
        ("market_share", "the company's share of the Indian pharmaceutical market (IPM), in %", r"market share|\bIPM\b"),
        ("mr_productivity", "India sales per medical representative a month (MR productivity, PCPM), in rupees (lakh, as written)",
         r"productivity|\bPCPM\b|per (?:MR|medical rep)"),
        ("price_erosion", "US generic price erosion of the period as a percentage (only when a number is written)", "price erosion"),
    ),
    "power": (
        ("renewable_share", "renewable capacity's share of the company's operating capacity, in %", r"renewable|\bRE\b|green"),
        ("mw_pipeline", "the generation capacity the company is adding (under construction or contracted, not yet operating), in MW, as the document states it at its date",
         "under construction|pipeline|being added|under development|under implementation", "pipeline"),
        ("tariff", "average tariff (realisation) per unit (kWh) sold in the period, in rupees", "tariff|per unit|per kWh|/kWh"),
        ("availability", "plant (or transmission system) availability of the period, in %", r"availability|\bPAF\b"),
        ("regulated_equity", "regulated equity at the period's end, in rupees", "regulated equity|regulatory equity"),
        ("ppa_share", "the share of operating capacity sold under long-term power purchase agreements, in %",
         r"\bPPAs?\b|power purchase|long[- ]term|tied[- ]up"),
        ("merchant_share", "merchant (short-term and exchange) sales' share of power sold, in %", "merchant|exchange|short[- ]term"),
        ("atc_loss", "aggregate technical and commercial (AT&C) losses of the distribution business, in %", "AT ?& ?C|distribution loss|T ?& ?D"),
        ("thermal_plf", "plant load factor (PLF) of the coal (thermal) plants in the period, in %", r"\bPLF\b|plant load factor|thermal"),
        ("net_debt", "net debt (borrowings less cash) at the period's end, in rupees, negative when the company holds net cash",
         "net (?:debt|cash|borrowings?)"),
    ),
    "real_estate": (
        ("area_sold", "area sold (booked) in the period, in million square feet", r"area sold|area booked|sales volume|\bmsf\b|sq\.? ?ft"),
        ("realisation_sqft", "average realisation (selling price) per square foot of the period's sales, in rupees",
         r"reali[sz]ation|per sq|/sq|\bpsf\b|per sft"),
        ("launches", "area launched in the period, in million square feet", "launch"),
        ("presales_growth", "pre-sales (bookings) growth on the same period a year earlier, in %", "pre-?sales|bookings"),
        ("net_debt", "net debt (borrowings less cash) at the period's end, in rupees, negative when the company holds net cash",
         "net (?:debt|cash|borrowings?)"),
        ("launch_pipeline", "the area the company plans to launch (its launch pipeline), in million square feet, as the document states it at its date",
         "launch", "pipeline"),
        ("rental_income", "rental (annuity) income of the period, in rupees", "rental|annuity|lease"),
        ("office_occupancy", "occupancy of the leased (office and retail) portfolio at the period's end, in %", "occupancy|leased"),
        ("land_bank", "the development potential of the company's land bank, in million square feet", "land ?bank|development potential"),
        ("deliveries", "area delivered (handed over) in the period, in million square feet", "deliver|handover|completed"),
    ),
    "semiconductors": (
        ("top_client_share", "the largest client's share of revenue, in %",
         "largest (?:client|customer)|top (?:client|customer)|customer concentration"),
    ),
    "telecom": (
        ("tenancy", "tenancy ratio (tenants per tower) at the period's end", "tenancy"),
        ("arpu_growth", "mobile ARPU growth on the same period a year earlier, in %", r"\bARPU\b"),
        ("data_subs", "4G and 5G (smartphone data) customers in India at the period's end, in millions", "4G|5G|smartphone|data customers"),
        ("postpaid_share", "postpaid customers' share of mobile customers, in %", "post-?paid"),
        ("home_subs", "home (fixed) broadband customers at the period's end, in millions", "home|broadband|FTTH|fibre|fiber"),
        ("minutes_per_user", "minutes of usage (MoU) per customer a month", r"\bMoU\b|minutes of usage|voice minutes"),
        ("towers", "the number of towers (macro towers) at the period's end", "towers?"),
        ("sites", "mobile network sites (or base stations) at the period's end", r"sites|base stations|\bBTS\b|network"),
        ("capex_q", "capital expenditure of the period, in rupees", "capex|capital expenditure"),
        ("net_debt", "net debt (borrowings less cash) at the period's end, in rupees, negative when the company holds net cash",
         "net (?:debt|cash|borrowings?)"),
    ),
    "textiles": (
        ("volume_growth", "volume growth on the same period a year earlier, in %", r"volume"),
        ("capacity_util", "capacity utilisation of the period, in %", "utili[sz]ation"),
        ("realisation_kg", "average realisation (selling price) per kilogram of the period, in rupees", "reali[sz]ation|per kg|/kg"),
        ("value_added_share", "value-added (downstream) products' share of sales, in %", r"value[- ]added|\bVAP\b"),
        ("spindles", "installed spindles (spinning capacity) at the period's end", "spindles?"),
    ),
    # lens200: the industries that had no lens (their lens files' measures, core first, then extended)
    "oil_gas": (
        ("grm", "gross refining margin (GRM) of the period, in US dollars a barrel, as reported (not a benchmark or regional margin)",
         r"\bGRMs?\b|refining margin|\$ ?/ ?bbl|per barrel"),
        ("crude_throughput", "crude oil processed (refinery throughput) in the period, in million tonnes (MMT)", r"throughput|crude processed|\bMMT\b"),
        ("capacity_util", "refinery capacity utilisation of the period, in %", r"utili[sz]ation"),
        ("og_production", "oil and gas produced in the period, in million tonnes of oil equivalent (MMTOE)", r"production|\bMMTOE\b|oil equivalent"),
        ("crude_realisation", "the price realised a barrel of crude oil sold in the period, in US dollars a barrel",
         r"reali[sz]ation|reali[sz]ed price|\$ ?/ ?bbl|per barrel"),
        ("product_sales", "petroleum products sold (sales volume) in the period, in million tonnes", r"sales volume|products? sold|\bMMT\b"),
        ("gas_volume", "natural gas transmitted, regasified or sold in the period, in million standard cubic metres a day (MMSCMD)",
         r"\bMMSCMD\b|mmscm|gas volumes?|transmission volumes?"),
        ("net_debt", "net debt (borrowings less cash) at the period's end, in rupees, negative when the company holds net cash",
         "net (?:debt|cash|borrowings?)"),
    ),
    "ports": (
        ("cargo_volume", "cargo handled (cargo volumes) in the period, in million tonnes (MMT)", r"cargo|volumes?|\bMMT\b"),
        ("container_volume", "containers handled in the period, in TEUs (twenty-foot equivalent units)", r"container|\bTEUs?\b"),
        ("port_realisation", "port revenue (realisation) per tonne of cargo handled in the period, in rupees", r"per tonne|/ ?tonne|reali[sz]ation"),
        ("capacity_util", "capacity utilisation of the ports of the period, in %", r"utili[sz]ation"),
        ("port_capacity", "cargo handling capacity at the period's end, in million tonnes a year (MTPA); never a planned or target capacity",
         r"capacity|\bMTPA\b"),
        ("market_share", "the company's share of the country's port cargo, in %", "market share"),
        ("volume_growth", "cargo volume growth on the same period a year earlier, in %", r"growth|volume"),
        ("net_debt", "net debt (borrowings less cash) at the period's end, in rupees, negative when the company holds net cash",
         "net (?:debt|cash|borrowings?)"),
    ),
    "logistics": (
        ("shipments", "shipments, parcels or consignments carried in the period", r"shipments?|parcels?|consignments?"),
        ("freight_tonnage", "freight carried or handled in the period, in million tonnes", r"tonnage|tonnes|freight"),
        ("container_volume", "containers handled in the period, in TEUs (twenty-foot equivalent units)", r"container|\bTEUs?\b"),
        ("revenue_per_shipment", "revenue per shipment (or per parcel) of the period, in rupees", r"per (?:shipment|parcel)|yield"),
        ("realisation_teu", "revenue (realisation) per TEU of the period, in rupees", r"per TEU|reali[sz]ation"),
        ("volume_growth", "volume growth on the same period a year earlier, in %", r"volume|growth"),
        ("warehouse_space", "warehouse space the company runs at the period's end, in million square feet", r"warehous|sq\.? ?ft"),
        ("vehicle_fleet", "trucks, rakes or vessels the company runs at the period's end", r"fleet|trucks|rakes|vessels"),
    ),
    "capital_markets": (
        ("adtv", "average daily turnover (ADTV) of the period on the exchange, or of the broker's clients, in rupees",
         r"\bADTV\b|average daily|turnover"),
        ("market_share", "the company's market share (of turnover, clients or accounts) of the period, in %", "market share"),
        ("active_clients", "active clients (NSE active clients, or clients who traded) at the period's end", r"active clients|clients"),
        ("accounts", "demat (beneficial owner) or trading accounts held with the company at the period's end", r"demat|\bBO\b|accounts"),
        ("revenue_per_client", "average revenue per client of the period, in rupees", r"per client|\bARPC\b|\bARPU\b"),
        ("cost_income", "cost-to-income ratio of the period, in %", "cost[- ]to[- ]income|cost ?/ ?income|cost-income"),
        ("orders_day", "average orders a day of the period, in millions", r"orders|\bADO\b"),
        ("mtf_book", "the margin trading (client funding) book at the period's end, in rupees", r"margin trading|\bMTF\b|client funding"),
    ),
    "asset_managers": (
        ("amc_aum", "quarterly average assets under management (QAAUM) of the period, in rupees", r"\bAUM\b|\bQAAUM\b|assets under management"),
        ("equity_share", "equity funds' share of the assets under management, in %", r"equity|asset mix|AUM mix"),
        ("market_share", "the company's share of the industry's assets under management, in %", "market share"),
        ("aum_yield", "revenue (management fee) yield on average assets under management of the period, in %", r"yield"),
        ("sip_flows", "monthly SIP flows (money put in through systematic investment plans) of the latest month, in rupees",
         r"\bSIP\b|systematic"),
        ("opex_aum", "operating expenses over average assets under management of the period, in %", r"opex|operating (?:cost|expenses?)"),
        ("aum_growth", "growth in assets under management on the same period a year earlier, in %", r"\bAUM\b|growth"),
        ("unique_investors", "unique investors at the period's end", r"unique investors|investor base|investors"),
        ("cost_income", "cost-to-income ratio of the period, in %", "cost[- ]to[- ]income|cost ?/ ?income|cost-income"),
    ),
    "retail": (
        ("stores", "stores open at the period's end", r"stores"),
        ("retail_area", "retail (selling) area of the stores open at the period's end, in million square feet", r"area|sq\.? ?ft|square feet"),
        ("revenue_sqft", "revenue per square foot of selling area, a year, in rupees", r"per sq\.? ?ft|per square f|/ ?sq\.? ?ft"),
        ("sssg", "same-store (like-for-like) sales growth of the period, in %", r"same[- ]store|\bSSSG\b|like[- ]for[- ]like|\bLFL\b"),
        ("gmv", "gross merchandise value (GMV, or gross order value) of the period, in rupees", r"\bGMV\b|\bGOV\b|gross (?:merchandi|order)"),
        ("retail_take_rate", "the take rate (revenue over GMV) of the period, in %", r"take[- ]rate"),
        ("gmv_growth", "GMV growth on the same period a year earlier, in %", r"\bGMV\b|\bGOV\b|growth"),
        ("orders", "orders delivered in the period", r"orders"),
        ("aov", "average order value of the period, in rupees", r"average order value|\bAOV\b|basket"),
        ("contribution_margin", "contribution margin of the period, in %", r"contribution"),
        ("mtu", "monthly transacting users (customers who ordered in a month) of the period", r"transacting|\bMTUs?\b|monthly active"),
    ),
    "cinemas": (
        ("screens", "screens open at the period's end", r"screens"),
        ("footfalls", "footfalls (admissions, tickets sold) of the period", r"footfalls?|admits|admissions"),
        ("atp", "average ticket price (ATP) of the period, in rupees", r"\bATP\b|ticket price"),
        ("sph", "spend per head (SPH) on food and drink of the period, in rupees", r"\bSPH\b|spend per head"),
        ("cinema_occupancy", "seat occupancy of the period, in %", r"occupancy"),
        ("ad_revenue", "advertising revenue of the period, in rupees", r"advertis|ad revenue|ad income"),
        ("screen_pipeline", "screens signed or being built, not yet open (the screen pipeline), as the document states it at its date",
         r"pipeline|signed|to be added|under (?:construction|development)", "pipeline"),
        ("net_debt", "net debt (borrowings less cash) at the period's end, in rupees, negative when the company holds net cash",
         "net (?:debt|cash|borrowings?)"),
    ),
}
# the sector_ops profile measures (metric_registry ids, read back by sector_reads._profile_from_document) the collector asks too
PROFILE_ITEMS: dict[str, tuple[Item, ...]] = {
    "power": (Item("mw_installed", "Installed capacity", "mw", "installed (operational) generation capacity at the period's end, in MW",
                   r"capacity|\bMW\b|\bGW\b", 1, 500_000),
              Item("generation", "Generation", "gwh", "power generated in the period, in million units (GWh)", r"generation|generated|\bMUs?\b|\bBUs?\b",
                   1, 2_000_000),
              Item("cuf", "Plant load factor", "pct", "plant load factor (PLF) or capacity utilisation factor (CUF) of the period, in %",
                   r"\bPLF\b|\bCUF\b|plant load factor|capacity utili[sz]ation factor", 5, 100)),
    "it_services": (Item("headcount", "Headcount", "count", "total employees (headcount) at the period's end", r"headcount|employees", 50, 2_000_000,
                         word="employees"),
                    Item("attrition", "Attrition", "pct", "attrition (last twelve months, voluntary where both are given) of the period, in %",
                         r"attrition", 1, 60)),
    "capital_goods": (Item("orders_held", "Order book", "money", "the order book (orders in hand) at the period's end, in rupees",
                           r"order book|backlog|orders? in hand", 1, 1e9),
                      Item("orders_won", "Order inflow", "money", "orders won (order inflow) in the period, in rupees", r"order (?:inflows?|intake|wins?|bookings?)|new orders?|orders? (?:received|booked|won|inflows?)",
                           0.5, 1e9),
                      Item("book_to_bill", "Book-to-bill", "x", "book-to-bill (orders won over revenue) of the period, as a multiple (for example 1.3x)",
                           r"book[- ]to[- ]bill", 0.1, 10)),
    "real_estate": (Item("presales", "Pre-sales", "money", "pre-sales (sales bookings) of the period, in rupees", r"pre-?sales|bookings", 1, 1e9),
                    Item("collections", "Collections", "money", "customer collections of the period, in rupees", r"collections", 1, 1e9)),
    "hotels": (Item("rooms", "Rooms in operation", "count", "rooms (keys) in operation at the period's end", r"rooms|keys|inventory", 10, 2_000_000,
                    word="rooms"),
               Item("room_occ", "Room occupancy", "pct", "room occupancy of the period, in %", r"occupancy", 10, 100),
               Item("arr", "Average room rate", "rate", "average room rate (ARR) of the period, in rupees", r"\bARR\b|average room rate|\bADR\b",
                    500, 200_000),
               Item("revpar_in", "RevPAR", "rate", "revenue per available room (RevPAR) of the period, in rupees", r"RevPAR", 200, 200_000)),
    "payments": (Item("tpv", "Payment volume", "money", "total payment volume (GMV or TPV) of the period, in rupees",
                      r"\bGMV\b|\bTPV\b|payment volume", 1, 1e12),
                 Item("take_rate", "Take rate", "pct", "take rate (payment revenue over payment volume) of the period, in %", r"take rate", 0.01, 10),
                 Item("txn", "Transactions", "billion", "payment transactions processed in the period, in billions", r"transactions", 0.001, 2000)),
    "airlines": (Item("plf", "Passenger load factor", "pct", "passenger load factor of the period, in %", r"load factor|\bPLF\b", 30, 100),
                 Item("yield_km", "Yield", "rate", "passenger yield per revenue passenger kilometre of the period, in rupees", r"yield", 1, 30),
                 Item("ask", "Capacity (ASKs)", "billion", "available seat kilometres (ASKs) of the period, in billions", r"\bASKs?\b|available seat",
                      0.05, 2000)),
}
# a catalogue KPI's kind -> how the collector checks and keeps its unit
_KIND_OF = {"pct": "pct", "money": "money", "rate_in": "rate", "lakh": "lakh", "usd_m": "usd_m", "x": "x", "days": "days", "mtonnes": "mtonnes",
            "msqft": "msqft", "mw": "mw", "years": "years", "gb": "gb", "usd_rate": "usd_rate", "mmscmd": "mmscmd"}
SEGMENT_WORDS = r"segment|revenue from operations|segment revenue"
_NOT_SEGMENT = re.compile(r"inter-?\s?segment|eliminat|unallocat|reconcil|\btotal\b|less:|corporate|others? \(net\)|grand", re.I)
_PLAN = re.compile(r"\b(?:target|targets|guidance|guided|planned|plans? to|expected to|expects?|aims?|by FY\s?'?\d|will be|will reach|"
                   r"pipeline|under construction|upcoming|proposed)\b", re.I)
# lens174: what says a pipeline measure's figure is being added (beside _PLAN's words)
_PIPELINE = re.compile(r"\b(?:to be added|being added|addition|additions|expansion|under (?:development|implementation)|signed|"
                       r"bids?|tenders?|launch(?:es)? planned)\b", re.I)

SYSTEM = """You copy a listed company's own operating figures out of excerpts of its latest investor presentation (or results report).
Return {"figures": [{"key": "one of the keys listed", "value": "the number exactly as the excerpt writes it, digits and separators only",
  "unit": "its unit as the excerpt writes it (%, Rs crore, Mnt, MTPA, beds, days, Rs, GBs, 000's...)",
  "period": "the period it is for, as the excerpt names it (Q2 FY27, Sep-26, 9M FY26, H1 FY27, FY26)",
  "change": "its change on the same period a year earlier as the excerpt states it (e.g. 11% YoY), else null",
  "quote": "the shortest run of the excerpt's words that holds the figure, copied character for character (a table row as it stands)"}],
 "segments": [{"name": "the segment as reported", "value": "its revenue as written", "unit": "...", "period": "...", "quote": "..."}]}
Rules:
- Only the keys asked for, at most one figure each, for the company as a whole and for the latest period the excerpts report.
- Never a target, guidance, plan, an industry's or a peer's figure, and never a figure you worked out: copy what is written.
- In a table, take the figure in the latest period's column; the quote is the row as it is written.
- The quote starts at the measure's own name (the row's label, or the chart's title) and runs to the figure: never bare numbers.
- Leave a key out when you are not sure. An empty list is a good answer.
- "segments" only when asked: each reported business segment's revenue for the latest period, in one unit; no eliminations, no total.
- Reply with ONLY one JSON object."""

_wire: dict = {"ask": None, "feed": None, "docs": None}


def setup(ask=None, feed=None, docs=None) -> None:
    """Where the AI, the exchange's filings and the documents come from: main.py's (each a callable giving it), or a test's fakes."""
    _wire.update(ask=ask, feed=feed, docs=docs)


def _get(fn):
    try:
        return fn() if callable(fn) else None
    except Exception:
        return None


def per_day(env: dict | None = None) -> int:
    env = os.environ if env is None else env
    try:
        return max(0, int(str(env.get("KPI_READS_PER_DAY", PER_DAY)).strip()))
    except ValueError:
        return PER_DAY


def asked_item(key: str, ask: str, words: str, plan: str = "", change: bool = False) -> Item:
    """One of ASKS' measures as an Item: its name, unit and range are its kpi_catalog entry's (so the readers read it back by its name)."""
    from ..theme_engine.figures import kpi_catalog as K
    k = K.BY_KEY[key]
    kind = "million" if k.kind == "count" and k.unit == "million" else "count" if k.kind == "count" else _KIND_OF[k.kind]
    word = k.unit if kind == "count" and k.unit in ("beds", "rooms", "units") else ""
    return Item(key, SAYS.get(key, k.label), kind, ask, words, k.lo, k.hi, change=change, plan=plan, word=word)


# the name a measure is kept under where its catalogue label is not one its catalogue names say (the readers find it by that name)
SAYS = {"fuel_share": "Fuel cost share", "capacity_util": "Capacity utilisation", "ev_share": "EV share", "rm_share": "Raw material cost to revenue",
        "cc_growth": "Constant currency growth", "ebitda_t": "EBITDA per tonne",
        "og_production": "Oil and gas production", "realisation_teu": "Revenue per TEU"}       # lens200


_ITEMS: dict[str, tuple[Item, ...]] = {}


def items_for(family: str) -> tuple[Item, ...]:
    """The family's measures in the order they are asked (and given room in the excerpts): the first measures (FAMILIES), the profile
    measures, then ASKS' (the lens's core measures, then its extended ones); one Item a key."""
    fam = str(family or "").strip().lower()
    if fam not in _ITEMS and "+" in fam:
        # depth210: a conglomerate's own reported businesses ("oil_gas+telecom+retail"): its family's measures, then the few that only the
        # other businesses' industries have (company_engine/figures/parts: what its page lists of each)
        from ..company_engine.figures import parts
        own, *others = fam.split("+")
        out = {it.key: it for it in items_for(own)}
        for f in others:
            for it in items_for(f):
                if it.key in parts.keys_of(f):
                    out.setdefault(it.key, it)
        _ITEMS[fam] = tuple(out.values())
    if fam not in _ITEMS:
        out, seen = [], set()
        for it in list(FAMILIES.get(fam, ())) + list(PROFILE_ITEMS.get(fam, ())) + [asked_item(*a) for a in ASKS.get(fam, ())]:
            if it.key not in seen:
                seen.add(it.key)
                out.append(it)
        _ITEMS[fam] = tuple(out)
    return _ITEMS[fam]


# ---------- the text: exact quotes, periods, numbers ----------


def _norm_char(c: str) -> str:
    return {"’": "'", "‘": "'", "“": '"', "”": '"', "–": "-", "—": "-", "−": "-", "`": "₹", " ": " "}.get(c, c)


def compact(text: str) -> tuple[str, list[int]]:
    """The text lower-cased with every space left out and its quote marks, dashes and rupee glyphs made one ("`" is how some PDFs
    write "₹"), with each kept character's place in the text."""
    out, where = [], []
    for i, c in enumerate(text or ""):
        if c.isspace():
            continue
        out.append(_norm_char(c).lower())
        where.append(i)
    return "".join(out), where


def locate(quote: str, text: str, packed: tuple[str, list[int]] | None = None) -> tuple[int, int] | None:
    """Where the quote stands in the text, word for word (spacing, case, quote marks and the rupee glyph aside): (start, end) in the
    text, or None. "Rs." and "₹" are not made one: the quote is the document's own writing."""
    q, _ = compact(quote)
    if len(q) < 6:
        return None
    t, where = packed or compact(text)
    i = t.find(q)
    if i < 0:
        return None
    return where[i], where[i + len(q) - 1] + 1


_MON = {m: i for i, m in enumerate(("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"), 1)}
_MONTHS = (r"(january|february|march|april|may|june|july|august|september|october|november|december|jan|feb|mar|apr|jun|jul|aug|sept|"
           r"sep|oct|nov|dec)(?![a-z])\.?")
LABEL = re.compile(
    r"\b(?P<fy>[QH][1-4]|9M)\s?['’]?\s?FY\s?['’]?(?P<fyy>\d{2}(?:\d{2})?)\b"
    r"|\b(?P<qn>[1-4])Q\s?['’]?\s?FY\s?['’]?(?P<qny>\d{2}(?:\d{2})?)\b"
    r"|\b(?P<eword>quarter|three months|half[ -]year|six months|nine months|year) ended\s+(?:on\s+)?" + _MONTHS.replace("(", "(?P<emon>", 1)
    + r"\s+\d{1,2}(?:st|nd|rd|th)?,?\s+(?P<ey>20\d{2})\b"
    r"|\b(?P<nm>3|6|9|12)M\s+" + _MONTHS.replace("(", "(?P<nmon>", 1) + r"\s*['’-]?\s*(?P<nmy>20\d{2}|\d{2})\b"      # depth210: "3M Sep 2026"
    r"|\b" + _MONTHS.replace("(", "(?P<dmon>", 1) + r"\s+\d{1,2}(?:st|nd|rd|th)?,?\s+(?P<dy>20\d{2})\b"
    r"|\b\d{1,2}(?:st|nd|rd|th)?[\s-]+" + _MONTHS.replace("(", "(?P<dmon2>", 1) + r",?[\s-]+(?P<dy2>20\d{2})\b"
    r"|\b(?P<qd>[QH][1-4])\s?-\s?(?P<qdy>(?:20)?\d{2})\b"             # depth210: "Q2-2027", "H1-27", an Indian filer's fiscal quarter
    r"|\b(?P<dd>[0-3]\d)[./-](?P<dm>[01]\d)[./-](?P<dyy>20\d{2})\b"
    r"|\b(?P<fyonly>FY)\s?['’]?(?P<fyo>\d{2}(?:\d{2})?)\b"
    r"|\b" + _MONTHS.replace("(", "(?P<mon>", 1) + r"(?:\s?['’\-]\s?(?P<my>\d{2})|\s?(?P<my4>20\d{2})|(?P<my2>\d{2}))\b(?!\s?,?\s?\d)", re.I)


def _month_end(y: int, m: int) -> date:
    from calendar import monthrange
    return date(y, m, monthrange(y, m)[1])


def _on_day(y: int, m: int, day: int) -> date:
    """The month a date in a document belongs to, by its last day. Release 236: the first of a month is the close of the one before (an order
    book "as on 01/10/2026" is September's)."""
    if day == 1:
        y, m = (y, m - 1) if m > 1 else (y - 1, 12)
    return _month_end(y, m)


def _label_of(m: re.Match) -> tuple[date, str] | None:
    """A period heading as (its last day, its span)."""
    g = m.groupdict()
    try:
        if g.get("fy") or g.get("qd"):
            y = int((g.get("fyy") or g["qdy"])[-2:]) + 2000
            k = (g.get("fy") or g["qd"]).upper()
            if k in ("Q1", "Q2", "Q3", "Q4"):
                return _month_end(y if k == "Q4" else y - 1, {"Q1": 6, "Q2": 9, "Q3": 12, "Q4": 3}[k]), "quarter"
            if k in ("H1", "H2"):
                return _month_end(y if k == "H2" else y - 1, 9 if k == "H1" else 3), "half"
            return _month_end(y - 1, 12), "nine_months"
        if g.get("qn"):
            k, y = int(g["qn"]), int(g["qny"][-2:]) + 2000
            return _month_end(y if k == 4 else y - 1, {1: 6, 2: 9, 3: 12, 4: 3}[k]), "quarter"
        if g.get("emon"):
            word = re.split(r"[\s-]", g["eword"])[0].lower()
            span = {"quarter": "quarter", "three": "quarter", "half": "half", "six": "half", "nine": "nine_months", "year": "year"}[word]
            return _month_end(int(g["ey"]), _MON[g["emon"][:3].lower()]), span
        if g.get("nm"):
            return _month_end(int(g["nmy"][-2:]) + 2000, _MON[g["nmon"][:3].lower()]), {"3": "quarter", "6": "half", "9": "nine_months", "12": "year"}[g["nm"]]
        if g.get("dmon") or g.get("dmon2"):
            day = re.search(r"(?<!\d)\d{1,2}(?!\d)", m.group(0))
            return _on_day(int(g.get("dy") or g["dy2"]), _MON[(g.get("dmon") or g["dmon2"])[:3].lower()], int(day.group(0)) if day else 0), "point"
        if g.get("dm"):
            return _on_day(int(g["dyy"]), int(g["dm"]), int(g["dd"])), "point"
        if g.get("fyonly"):
            return _month_end(int(g["fyo"][-2:]) + 2000, 3), "year"
        if g.get("mon"):
            y = int(g.get("my") or g.get("my4") or g["my2"])
            return _month_end(y if y > 100 else 2000 + y, _MON[g["mon"][:3].lower()]), "point"
    except (ValueError, KeyError):
        return None
    return None


def labels(text: str) -> list[tuple[date, str, int, int]]:
    """The period headings in a text, in order: (last day, span, start, end)."""
    out = []
    for m in LABEL.finditer(text or ""):
        got = _label_of(m)
        if got:
            out.append((got[0], got[1], m.start(), m.end()))
    return out


def period_of(text: str) -> tuple[date, str] | None:
    """The period the AI names (its first heading), or None when it names none."""
    got = labels(str(text or ""))
    return (got[0][0], got[0][1]) if got else None


def canonical(end: date, span: str) -> str:
    """A period said one way, which measures._doc_period reads back to the same end and span ("Q2 FY27", "H1 FY27", "9M FY27", "FY26",
    "Sep 2026")."""
    fy = end.year + (1 if end.month > 3 else 0)
    if span == "quarter":
        q = {6: 1, 9: 2, 12: 3, 3: 4}.get(end.month)
        return f"Q{q} FY{fy % 100:02d}" if q else end.strftime("%b %Y")
    if span == "half":
        return f"H{1 if end.month == 9 else 2} FY{fy % 100:02d}"
    if span == "nine_months":
        return f"9M FY{fy % 100:02d}"
    if span == "year":
        return f"FY{fy % 100:02d}"
    return end.strftime("%b %Y")


def label_words(end: date, span: str) -> str:
    """The period as the registry's figures say it ("Quarter to Sep 2026"), for a profile measure (sector_kpis.kpi_value)."""
    mon = end.strftime("%b %Y")
    return {"quarter": f"Quarter to {mon}", "half": f"Six months to {mon}", "nine_months": f"Nine months to {mon}",
            "year": f"Year to {mon}"}.get(span, mon)


def _same(a: tuple[date, str], b: tuple[date, str]) -> bool:
    """Two periods are one: the same last month, and the same span unless one is a date (a month's column heading)."""
    return (a[0].year, a[0].month) == (b[0].year, b[0].month) and (a[1] == b[1] or "point" in (a[1], b[1]))


_NUMBER = re.compile(r"(?<![A-Za-z0-9.])\(?([-+]?\d[\d,]*(?:\.\d+)?)\)?(\s?%)?")
# Release 236: a call's transcript writes the currency against the number ("INR2,54,538 crores", "Rs.68,717"): the number is still a number
_MONEY_WORD = re.compile(r"(?<![A-Za-z])(?:INR|Rs\.?|USD|US\$)(?=\d)", re.I)
_THOUSANDS = re.compile(r"\b000['’]s\b|['’]000\b|\(000s?\)|\b000s\b", re.I)


# depth210: a table's row that says its unit once, in its name ("CASA ratio (%) 38.2 37.6"): its plain numbers are the shares
_PCT_ROW = re.compile(r"[^\d%]*[A-Za-z)][^\d%]*%(?=[^%]*\d)(?!.*%)", re.S)


def numbers(quote: str, pct: bool) -> list[tuple[str, float]]:
    """The numbers of one kind in a quote (percentages, or plain numbers), in order, each as written and as a value: the period headings'
    digits, a "000's" unit and a digit joined to a word ("4G", "Q2") are not numbers."""
    q = _THOUSANDS.sub(lambda m: " " * len(m.group(0)), _MONEY_WORD.sub(lambda m: " " * len(m.group(0)), quote or ""))
    if pct and _PCT_ROW.match(q):
        q, pct = _PCT_ROW.sub(lambda m: m.group(0).replace("%", " "), q, count=1), False
    spans = [(a, b) for _, _, a, b in labels(q)]
    out = []
    for m in _NUMBER.finditer(q):
        if any(a <= m.start(1) < b for a, b in spans):
            continue
        nxt = q[m.end(1):m.end(1) + 1]
        if nxt.isalpha() and not m.group(2) and not re.match(r"(?:mn|bn|cr|k\b|mt|gb|x\b)", q[m.end(1):m.end(1) + 3], re.I):
            continue                                              # "4G", "2W": part of a word
        if bool(m.group(2)) != pct:
            continue
        raw = m.group(1).replace(",", "")
        try:
            out.append((m.group(1), abs(float(raw))))
        except ValueError:
            continue
    return out


def written(value) -> tuple[str, float] | None:
    """The AI's "value" as written and as a number ("3,77,652" -> 377652.0); None when it is no number."""
    s = str(value if value is not None else "").strip().replace("−", "-")
    m = re.fullmatch(r"([(+-]?)\s*(\d[\d,]*(?:\.\d+)?)\s*\)?\s*%?", s)
    if not m:
        return None
    try:
        v = float(m.group(2).replace(",", ""))
    except ValueError:
        return None
    return m.group(2), (-v if m.group(1) in ("-", "(") else v)


def _equal(a: float, b: float, shown: str) -> bool:
    step = 0.5 * 10 ** -len(shown.partition(".")[2])
    return abs(a - b) <= step + 1e-9


def heading(before: str) -> list[tuple[date, str]]:
    """The period headings of the table a quote is in: the last run of two or more headings in the text before it, each within 40
    characters of the next (a row of column headings); [] when there is none."""
    got = labels(before)
    if len(got) < 2:
        return []
    run = [got[-1]]
    for lab in reversed(got[:-1]):
        if run[0][2] - lab[3] <= 40:
            run.insert(0, lab)
        else:
            break
    heads = [(d, s) for d, s, _, _ in run]
    return heads if len(heads) >= 2 and len(set(heads)) == len(heads) else []      # a page's title beside its heading is no column row


# a column heading that is a change, not a period ("YoY", "QoQ", "Growth", "bps"): such a column is left blank in many rows of a table
_CHANGE_COL = re.compile(r"\b(?:Y-?o-?Y|Q-?o-?Q|growth|change|chg|var(?:iance)?|bps)\b|%\s*(?:chg|change)|Δ", re.I)


def heading_cols(before: str) -> list[tuple[str, tuple | None]]:
    """lens174: the columns of the table a quote is in, in order: ("p", (last day, span)) a period's, ("c", None) a change's ("YoY")
    written in the same heading row (from the run's first heading to its line's end, at most 40 characters after its last). [] when
    there is no heading run (heading())."""
    got = labels(before)
    if len(got) < 2:
        return []
    run = [got[-1]]
    for lab in reversed(got[:-1]):
        if run[0][2] - lab[3] <= 40:
            run.insert(0, lab)
        else:
            break
    if len(run) < 2:
        return []
    a, last = run[0][2], run[-1][3]
    nl = before.find("\n", last)
    z = min(len(before) if nl < 0 else nl, last + 40)
    spans = [(x, y) for _, _, x, y in run]
    cols = [(x, ("p", (d, sp))) for d, sp, x, _ in run]
    cols += [(a + m.start(), ("c", None)) for m in _CHANGE_COL.finditer(before[a:z]) if not any(x <= a + m.start() < y for x, y in spans)]
    return [c for _, c in sorted(cols, key=lambda c: c[0])]


def aligned(n: int, cols: list, period: tuple[date, str]) -> int | None:
    """lens174 (a hospital's results table "Q2FY27 Q2FY26 YoY H1FY27 H1FY26 YoY" whose rows leave the change or the half year blank): the
    place among a row's `n` figures of `period`'s column, when the row can be laid under the headings one way only; else None (held).
    A row is laid under the headings with every change column, or under the period columns alone; a shorter row only as filling
    whole leading blocks (a block: the columns of one span and the change columns after them), the rest of the row blank. Every way
    that fits must put the period in the same place, and the period must be one of the columns filled."""
    if not cols:
        return None
    blocks, cur = [], []
    for c in cols:
        if c[0] == "p" and cur and (cur[-1][0] == "c" or cur[-1][1][1] != c[1][1]):
            blocks.append(cur)
            cur = []
        cur.append(c)
    blocks.append(cur)
    ways = []
    for j in range(len(blocks), 0, -1):
        part = [c for b in blocks[:j] for c in b]
        for lay in (part, [c for c in part if c[0] == "p"]):
            if len(lay) == n:
                ways.append(lay)
    got = set()
    for lay in ways:
        at = [i for i, c in enumerate(lay) if c[0] == "p" and _same(c[1], period)]
        if len(at) != 1:
            return None
        got.add(at[0])
    return got.pop() if len(got) == 1 else None


def axis(after: str, n: int) -> list[tuple[date, str]]:
    """depth210 (Ambuja's "Sales Volume (MnT) / 16.6 17.1 16.5 / Q2FY'26 Q1FY'27 Q2FY'27", held for "its table's headings name Q2 FY27 nowhere"):
    a chart's own axis: the lines right under its row of `n` figures, made of period headings and nothing else, as many as the figures and
    each once; [] when there is none."""
    head, _, rest = (after or "").partition("\n")
    if n < 2 or head.strip():
        return []
    out: list[tuple[date, str]] = []
    for line in rest.split("\n"):
        got = labels(line)
        left = line
        for _d, _s, a, b in reversed(got):
            left = left[:a] + left[b:]
        if not got or re.search(r"[A-Za-z0-9]", left):
            break
        out += [(d, sp) for d, sp, _, _ in got]
        if len(out) >= n:
            break
    return out if len(out) == n and len(set(out)) == n else []


def own_period(filed: date) -> date | None:
    """The document's own quarter: the latest quarter end before it was filed, at most LAG_DAYS before (sector_ops' rule)."""
    y, m = filed.year, filed.month
    while True:
        if m in (3, 6, 9, 12) and _month_end(y, m) < filed:
            end = _month_end(y, m)
            return end if (filed - end).days <= LAG_DAYS else None
        m -= 1
        if m == 0:
            y, m = y - 1, 12


def column(value: tuple[str, float], period: tuple[date, str], quote: str, before: str, pct: bool, filed: date, after: str = "") -> str | None:
    """None when the figure is its period's in its quote, else why not (see the module's rule). depth210: a chart's row is read by its own axis,
    the period headings right under it (`after`, `axis`), before any heading above it; the two saying different things hold it."""
    why = _column(value, period, quote, before, pct, filed)
    toks = numbers(quote, pct)
    heads = axis(after, len(toks)) if len(labels(_THOUSANDS.sub(" ", quote))) < 2 else []
    if not heads:
        return why
    hits = [i for i, (shown, v) in enumerate(toks) if _equal(v, abs(value[1]), shown) or _equal(abs(value[1]), v, value[0])]
    cols = [i for i, h in enumerate(heads) if _same(h, period)]
    if len(cols) != 1:
        return f"its chart's axis names {canonical(*period)} {'more than once' if cols else 'nowhere'}"
    above = heading(before)
    if len(above) == len(toks) and above != heads and why is not None and cols[0] in hits:
        return "the headings above it and the axis under it name different periods"
    return None if cols[0] in hits else f"the figure is not in {canonical(*period)}'s column"


def _column(value: tuple[str, float], period: tuple[date, str], quote: str, before: str, pct: bool, filed: date) -> str | None:
    toks = numbers(quote, pct)
    hits = [i for i, (shown, v) in enumerate(toks) if _equal(v, abs(value[1]), shown) or _equal(abs(value[1]), v, value[0])]
    if not hits:
        return "the figure is not in its quote"
    in_quote = [(d, s) for d, s, _, _ in labels(_THOUSANDS.sub(" ", quote))]
    # lens174: a quote that names its own period once ("89 ANDAs pending as on 30 September 2026") is read by it, not by the headings
    # of a table above it
    heads = in_quote if len(in_quote) >= 2 else [] if len(in_quote) == 1 else heading(before)
    if len(in_quote) == 1 and not _same(in_quote[0], period):
        return f"its quote names {canonical(*in_quote[0])}, not {canonical(*period)}"
    if len(heads) >= 2:
        cols = [i for i, h in enumerate(heads) if _same(h, period)]
        if len(cols) != 1:
            return f"its table's headings name {canonical(*period)} {'more than once' if cols else 'nowhere'}"
        if len(toks) != len(heads):
            # lens174: a row with its change columns filled, or blanks at its end, laid under the heading row's columns one way only
            at = aligned(len(toks), heading_cols(before), period) if len(in_quote) < 2 else None
            if at is None:
                return f"its table row holds {len(toks)} figures under {len(heads)} period headings: its column can't be told"
            return None if at in hits else f"the figure is not in {canonical(*period)}'s column"
        return None if cols[0] in hits else f"the figure is not in {canonical(*period)}'s column"
    if len(in_quote) == 1:
        return None if len(hits) == 1 else "its quote holds the figure more than once"
    own = own_period(filed)
    if own is None or (period[0].year, period[0].month) != (own.year, own.month):
        return f"no heading beside it names {canonical(*period)}, and it is not the document's own quarter"
    return None if len(hits) == 1 else "its quote holds the figure more than once"


# ---------- units ----------
_RUPEE = re.compile(r"₹|\brs\b\.?|\brs\.|\binr\b|`", re.I)
_SCALES = (("lakh crore", r"lakh\s*(?:crores?|crs?\b)|\blcr\b", 1e12), ("crore", r"crores?|\bcrs?\b|\bcr\.", 1e7), ("billion", r"billions?|\bbn\b", 1e9),
           ("million", r"millions?|\bmn\b|\bmio\b|\bmln\b", 1e6), ("lakh", r"lakhs?|\blacs?\b", 1e5),
           ("thousand", r"thousands?|\b000['’]?s\b|['’]000\b|\(000s?\)|\bk\b", 1e3))


def _scale(unit: str) -> tuple[str, str, float] | None:
    for name, rx, k in _SCALES:
        if re.search(rx, unit or "", re.I):
            return name, rx, k
    return None


def in_unit(kind: str, v: float, unit: str, near: str) -> tuple[float | None, str]:
    """The figure in its measure's stored unit, and why not when it can't be: the unit the AI names must be the measure's kind and be
    written beside the figure (`near`: its quote and the text about it)."""
    u = str(unit or "").strip()
    sc = _scale(u)
    if kind == "pct":
        return (v, "") if "%" in u or re.search(r"per ?cent", u, re.I) else (None, f"a share's unit is %, not {u or 'none'}")
    if kind in ("money", "rate"):
        if re.search(r"\$|\busd\b|us\$|€|£", u, re.I):
            return None, f"not in rupees: {u}"
        if kind == "money":
            if sc is None or sc[0] == "thousand":
                return None, f"an amount needs its scale (crore, million...): {u or 'none'}"
            if not re.search(sc[1], near, re.I):
                return None, f"its unit ({sc[0]}) is not written beside it"
            if not (_RUPEE.search(u) or sc[0] in ("crore", "lakh crore")) or not (_RUPEE.search(near) or re.search(r"crore", near, re.I)):
                return None, "not said to be in rupees beside it"
            return v * sc[2] / 1e7, ""
        if not _RUPEE.search(near):
            return None, "the rupee is not written beside it"
        if sc is not None:
            if sc[0] not in ("thousand", "lakh") or not re.search(sc[1], near, re.I):
                return None, f"a rate's scale ({sc[0]}) is not written beside it"
            return v * sc[2], ""
        return v, ""
    if kind in ("count", "million"):
        k = 1.0
        if sc is not None:
            if not re.search(sc[1], near, re.I):
                return None, f"its unit ({sc[0]}) is not written beside it"
            k = sc[2]
        n = v * k
        return (n / 1e6 if kind == "million" else n), ""
    if kind == "mtonnes":
        if re.search(r"million\s*(?:metric\s*)?(?:tonnes?|tons?|t)\b|\bmn\s*t\b|\bmnt\b|\bmmt\b|\bmtpa\b|\bmt\b", u, re.I):
            ok = re.search(r"million\s*(?:metric\s*)?tonnes?|\bmn\s*t|\bmnt\b|\bmmt\b|\bmtpa\b|\bmt\b|million tons", near, re.I)
            if not ok:
                return None, "million tonnes are not written beside it"
            if re.fullmatch(r"(?i)\s*mt\s*", u) and v >= 1000:
                return None, "\"MT\" with a figure this large is tonnes, not million tonnes"
            return v, ""
        if re.search(r"lakh\s*(?:tonnes?|t)\b", u, re.I) and re.search(r"lakh\s*(?:tonnes?|t)\b", near, re.I):
            return v / 10, ""
        return None, f"a volume's unit is million tonnes, not {u or 'none'}"
    if kind == "days":
        return (v, "") if re.search(r"\bdays?\b", u + " " + near, re.I) or re.search(r"\bALOS\b|length of stay", near, re.I) else \
            (None, "days are not written beside it")
    if kind == "gb":
        return (v, "") if re.search(r"\bGBs?\b", u, re.I) and re.search(r"\bGBs?\b", near, re.I) else (None, "GB is not written beside it")
    # lens174: the wider measures' units
    if kind == "lakh":                     # ₹ lakh: a bed's EBITDA or capital cost, a medical representative's sales
        if not _RUPEE.search(near) and not _RUPEE.search(u):
            return None, "the rupee is not written beside it"
        if sc is None or sc[0] not in ("lakh", "crore", "million") or not re.search(sc[1], near, re.I):
            return None, f"its scale (lakh, crore) is not written beside it: {u or 'none'}"
        return v * sc[2] / 1e5, ""
    if kind == "usd_m":                    # $ million
        if not re.search(r"\$|\busd\b|us\$", u + " " + near, re.I) or not re.search(r"\$|\busd\b|us\$|dollar", u, re.I):
            return None, f"not in US dollars: {u or 'none'}"
        if sc is None or sc[0] not in ("million", "billion", "thousand") or not re.search(sc[1], near, re.I):
            return None, f"a dollar amount needs its scale (million, billion) beside it: {u or 'none'}"
        return v * sc[2] / 1e6, ""
    if kind == "usd_rate":                 # lens200: US dollars a barrel (a refiner's margin, a producer's realisation)
        if not re.search(r"\$|\busd\b|us\$|dollar", u, re.I) or not re.search(r"\$|\busd\b|us\$|dollar", near, re.I):
            return None, f"not in US dollars: {u or 'none'}"
        if not re.search(r"\bbbls?\b|barrel", u + " " + near, re.I):
            return None, "a barrel is not written beside it"
        if sc is not None:
            return None, f"a dollar rate a barrel has no scale: {u}"
        return v, ""
    if kind == "mmscmd":                   # lens200: natural gas, million standard cubic metres a day
        rx = r"mmscmd|mmscm\s*/\s*d|million standard cubic met(?:re|er)s? (?:per|a) day"
        return (v, "") if re.search(rx, u, re.I) and re.search(rx, near, re.I) else (None, f"mmscmd is not written beside it: {u or 'none'}")
    if kind == "x":                        # a multiple ("1.2x", "3.1 times")
        return (v, "") if re.search(r"^\s*(?:x|times|×)\s*$", u, re.I) and re.search(r"\d\s*(?:x|×)(?![a-z])|\btimes\b", near, re.I) else \
            (None, f"a multiple's x is not written beside it: {u or 'none'}")
    if kind == "mw":
        m = re.search(r"\b(GW|MW)\b", u, re.I)
        if not m or not re.search(rf"\b{m.group(1)}\b|{'gigawatt' if m.group(1).upper() == 'GW' else 'megawatt'}", near, re.I):
            return None, f"MW or GW is not written beside it: {u or 'none'}"
        return (v * 1000 if m.group(1).upper() == "GW" else v), ""
    if kind == "gwh":                      # million units (GWh)
        m = re.search(r"\b(TWh|BUs?|billion units|GWh|MUs?|million units)\b", u, re.I)
        if not m or not re.search(re.escape(m.group(1)), near, re.I):
            return None, f"its unit (MU, GWh, BU) is not written beside it: {u or 'none'}"
        return (v * 1000 if re.match(r"TWh|BU|billion", m.group(1), re.I) else v), ""
    if kind == "msqft":
        if not re.search(r"sq\.?\s*f(?:ee)?t|square f(?:oo|ee)t|\bsft\b|\bmsf\b", u, re.I) or \
                not re.search(r"sq\.?\s*f(?:ee)?t|square f(?:oo|ee)t|\bsft\b|\bmsf\b", near, re.I):
            return None, f"square feet are not written beside it: {u or 'none'}"
        if re.search(r"\bmsf\b|million|\bmn\b|\bmio\b", u, re.I):
            return v, ""
        if re.search(r"lakh", u, re.I) and re.search(r"lakh", near, re.I):
            return v / 10, ""
        return None, f"an area needs its scale (million, lakh) beside it: {u or 'none'}"
    if kind == "years":
        return (v, "") if re.search(r"\byears?\b|\byrs?\b", u + " " + near, re.I) else (None, "years are not written beside it")
    if kind == "billion":                  # a count in billions (transactions, seat kilometres)
        if sc is None:
            return None, f"a count in billions needs its scale beside it: {u or 'none'}"
        if not re.search(sc[1], near, re.I):
            return None, f"its unit ({sc[0]}) is not written beside it"
        return v * sc[2] / 1e9, ""
    return None, f"unknown kind {kind}"


def value_text(kind: str, v: float, word: str = "") -> str:
    """The figure written in its stored unit, as the readers parse it (measures.parse_value / in_unit); a count with its own word."""
    x = f"{round(v, 4):.4f}".rstrip("0").rstrip(".")          # depth210: every digit (":g" wrote 1,214,118 sites as "1.21412e+06", read back as 1)
    return {"pct": f"{x}%", "money": f"₹ {x} crore", "rate": f"₹ {x}", "count": f"{x} {word}".strip(), "million": f"{x} million",
            "mtonnes": f"{x} million tonnes", "days": f"{x} days", "gb": f"{x} GB", "lakh": f"₹ {x} lakh", "usd_m": f"$ {x} million",
            "x": f"{x}x", "mw": f"{x} MW", "gwh": f"{x} GWh", "msqft": f"{x} million sq ft", "years": f"{x} years",
            "billion": f"{x} billion", "usd_rate": f"$ {x}", "mmscmd": f"{x} mmscmd"}.get(kind, x)


def change_of(change, quote: str) -> float | None:
    """A stated change on a year earlier, in %, kept only when its number is a percentage in the quote (never points or a quarter's)."""
    t = " ".join(str(change or "").replace("−", "-").split())
    m = re.search(r"([+-]?)\s*(\d+(?:\.\d+)?)\s*%", t)
    if not m or re.search(r"bps|basis points|\bpp\b|q-?o-?q|qoq|sequential", t, re.I):
        return None
    v = float(m.group(2))
    if not any(_equal(x, v, s) for s, x in numbers(quote, True)):
        return None
    neg = m.group(1) == "-" or re.search(r"\b(?:down|declin\w*|fell|lower)\b", t, re.I) or re.search(rf"-\s*{re.escape(m.group(2))}\s*%|\(\s*{re.escape(m.group(2))}\s*%?\s*\)", quote)
    return -v if neg else v


# ---------- checking one figure ----------
def titled(it: Item, quote: str, text: str, packed) -> str:
    """depth210: a chart's row of figures quoted without its title ("16.6 17.1 16.5") with the line right above it, when that line is the
    measure's own name (`it.words`) and the row stands in the document once; else "" (held, as before)."""
    if not quote or not it.words or len(numbers(quote, it.kind == "pct")) < 2:
        return ""
    at = locate(quote, text, packed)
    if at is None or locate(quote, text[at[1]:]) is not None:
        return ""
    above = next((x.strip() for x in reversed(text[max(0, at[0] - NAMED):at[0]].split("\n")) if x.strip()), "")
    return f"{above} {quote}"[:400] if len(re.findall(r"[A-Za-z]", above)) >= 3 and re.search(loose(it.words), above, re.I) else ""


# depth210 (SBI's "CASA 27 bps YoY at 50.83%" is its nine rural banks', on a page that opens "9 RRBs operating in 9 States"; its own is 38.32%)
_OTHERS_PAGE = re.compile(r"\b\d+\s+RRBs?\b|\bRRBs? (?:operating|sponsored)|\bRegional Rural Banks?\b", re.I)


def check_figure(it: Item, f: dict, text: str, packed, filed: date, oldest: int = 400) -> tuple[dict | None, str]:
    """The figure as kept ({"key", "name", "value", "v", "period", "label", "change", "quote", "stated", "basis"}), or None and why it is
    held. `oldest`: the most days before the filing its period may end (hist201: an earlier column of a kept row, SERIES_DAYS)."""
    quote = " ".join(str(f.get("quote") or "").split())[:400]
    if not quote or len(re.findall(r"[A-Za-z]", quote)) < 3:
        quote = titled(it, quote, text, packed)
    if not quote:
        return None, "no quote with words"
    w = written(f.get("value"))
    if w is None:
        return None, f"its value is no number: {str(f.get('value'))[:40]}"
    at = locate(quote, text, packed)
    if at is None:
        return None, "its quote is not in the document word for word"
    if "?" in quote or text[at[1]:at[1] + 1] == "?":
        return None, "a question asked on a call, not the company's own statement"          # Release 236: calls are read too (calls_for_want)
    if _PLAN.search(quote) and not it.plan:
        return None, "a plan, target or guidance, not a figure of a period"
    if it.plan == "pipeline" and not (_PLAN.search(quote) or _PIPELINE.search(quote)):
        return None, "its quote does not say it is being added (a pipeline), so it is no pipeline"
    named = loose(it.words) if it.words else ""
    if named and not re.search(named, quote, re.I) and not re.search(named, text[max(0, at[0] - NAMED):at[1]], re.I):
        return None, f"neither its quote nor its table's heading names it ({it.name})"
    before = text[max(0, at[0] - WINDOW):at[0]]
    if _OTHERS_PAGE.search(before[-NAMED:] + " " + quote):
        return None, "its page is of the rural banks it sponsors, not its own"
    if it.plan:
        # lens174: a pipeline (beds, capacity or rooms being added) or a figure stated at the document's date: as at its own quarter, the
        # number in its quote (once), whatever period the plan runs to
        own = own_period(filed)
        if own is None:
            return None, "the document's own quarter can't be told from its filing date"
        per = (own, "point")
        hits = {round(v, 6) for shown, v in numbers(quote, it.kind == "pct") if _equal(v, abs(w[1]), shown) or _equal(abs(w[1]), v, w[0])}
        if not hits:
            return None, "the figure is not in its quote"
    else:
        per = period_of(f.get("period"))
        if per is None:
            return None, f"no period is named: {str(f.get('period'))[:30]}"
        if per[0] > filed or (filed - per[0]).days > oldest:
            return None, f"{canonical(*per)} is not a period this document, filed {filed.isoformat()}, reports"
        said = labels(quote)
        if per[1] == "point" and len(said) == 1 and said[0][1] == "point" and (per[0].replace(day=1) - timedelta(days=1)) == said[0][0]:
            per = said[0][:2]                       # Release 236: "as on 1 October" named as October by the reader: it is September's close
        why = column(w, per, quote, before, it.kind == "pct", filed, text[at[1]:at[1] + AFTER])
        if why:
            return None, why
    near = before + " " + quote + " " + text[at[1]:at[1] + AFTER]
    v, why = in_unit(it.kind, w[1], str(f.get("unit") or ""), near)
    if v is None:
        return None, why
    if not (it.lo <= v <= it.hi):
        return None, f"F7: {v:g} is outside the range {it.lo:g} to {it.hi:g}"
    out = {"key": it.key, "name": it.name, "value": value_text(it.kind, v, it.word), "v": round(v, 4), "period": canonical(*per),
           "label": label_words(*per), "end": per[0].isoformat(), "span": per[1], "quote": quote,
           "stated": f"{w[0]} {str(f.get('unit') or '').strip()}".strip()[:60]}
    b = basis_of(text, at)
    if b:
        out["basis"] = b
    if it.change:
        ch = change_of(f.get("change"), quote)
        if ch is not None:
            out["change"] = f"{ch:+g}% YoY"
    return out, ""


def basis_of(text: str, at: tuple[int, int]) -> str:
    """hist201: "standalone" or "consolidated" as the page a quote is on says it (the nearest mention before it within WINDOW, else after it
    within AFTER), "" when the page says neither: a measure's line never joins the two."""
    before = _BASIS.findall(text[max(0, at[0] - WINDOW):at[0]])
    if before:
        return before[-1].lower()
    after = _BASIS.findall(text[at[1]:at[1] + AFTER])
    return after[0].lower() if after else ""


def stated_periods(it: Item, fig: dict, text: str, packed, filed: date) -> list[dict]:
    """hist201: the other periods a kept figure's own quote states its measure for: a table row's other period columns (the headings
    above it, laid one way only) or the other periods a sentence names, each checked as a figure of its own (check_figure, up to
    SERIES_DAYS back). Never a plan, never a row with a signed figure (its sign could not be told per column)."""
    quote = str(fig.get("quote") or "")
    if it.plan or not quote or not it.keep or _SIGNED.search(quote) or not fig.get("end"):
        return []
    at = locate(quote, text, packed)
    if at is None:
        return []
    toks = numbers(quote, it.kind == "pct")
    in_quote = [(d, s) for d, s, _, _ in labels(_THOUSANDS.sub(" ", quote))]
    before = text[max(0, at[0] - WINDOW):at[0]]
    heads = in_quote if len(in_quote) >= 2 else axis(text[at[1]:at[1] + AFTER], len(toks)) or ([] if len(in_quote) == 1 else heading(before))
    if len(heads) < 2:
        return []
    own = (date.fromisoformat(str(fig["end"])[:10]), str(fig.get("span") or "point"))
    stated = str(fig.get("stated") or "")
    unit = stated.split(" ", 1)[1] if " " in stated else ""
    out = []
    for i, h in enumerate(heads):
        if _same(h, own):
            continue
        j = i if len(toks) == len(heads) else aligned(len(toks), heading_cols(before), h) if len(in_quote) < 2 else None
        if j is None or j >= len(toks):
            continue
        got, _why = check_figure(it, {"value": toks[j][0], "unit": unit, "period": canonical(*h), "quote": quote}, text, packed, filed,
                                 oldest=SERIES_DAYS)
        if got is not None:
            out.append(got)
    return out


def check_segments(segs: list, text: str, packed, filed: date) -> tuple[list[dict], str]:
    """The segment split as kept (whole, or [] and why): each segment's revenue quote-checked in its period's column, one period, in ₹
    crore, no eliminations or totals, a parent that is the sum of others dropped, shares of the listed segments."""
    it = Item("segment", "", "money", "", "", 0.01, 10_000_000)
    got, period = [], None
    for s in segs or []:
        if not isinstance(s, dict) or not str(s.get("name") or "").strip():
            continue
        name = " ".join(str(s["name"]).split())[:80]
        if _NOT_SEGMENT.search(name):
            continue
        fig, why = check_figure(it, s, text, packed, filed)
        if fig is None:
            return [], f"{name}: {why}"
        if period is not None and fig["period"] != period:
            return [], f"{name}: of {fig['period']}, the others of {period}"
        period = fig["period"]
        got.append({"name": name, "revenue": fig["v"], "period": fig["period"], "end": fig["end"], "quote": fig["quote"]})
    if len(got) < 2:
        return [], "fewer than two segments with their revenue"
    from itertools import combinations
    parents = set()
    for i, p in enumerate(got):
        others = [j for j in range(len(got)) if j != i]
        for n in range(2, len(others) + 1):
            if any(abs(sum(got[j]["revenue"] for j in c) - p["revenue"]) <= 0.005 * p["revenue"] for c in combinations(others, n)):
                parents.add(i)
                break
    got = [g for i, g in enumerate(got) if i not in parents]
    total = sum(g["revenue"] for g in got)
    if len(got) < 2 or total <= 0:
        return [], "fewer than two segments once a parent was dropped"
    return [{**g, "share_pct": round(g["revenue"] / total * 100, 1), "share_of": "listed segments", "what": ""} for g in got], ""


# ---------- one company's read ----------
def loose(words: str) -> str:
    """Release 236: a measure's words as they stand in a document, where a line may end between two of them ("the order\\nbook position as on
    01/10/2026 is INR68,717 crores" was never found): a space of the pattern is any run of white space."""
    out, i, cls = [], 0, False
    while i < len(words):
        c = words[i]
        if c == "\\":
            out.append(words[i:i + 2])
            i += 2
            continue
        if c in "[]":
            cls = c == "["
        out.append(c if c != " " else r"\s" if cls or words[i + 1:i + 2] in ("?", "*", "+", "{") else r"\s+")
        i += 1
    return "".join(out)


def excerpts(text: str, its: tuple[Item, ...], segments: bool) -> str:
    """lens174: the passages around each measure's words, given room in the measures' order (the family's core measures first, then its
    extended ones, the segments last), at most PER_WORDS passages a measure, up to EXCERPT characters, printed in document order (a
    measure late in a long document is no longer crowded out by the passages of the early pages)."""
    words = [it.words for it in its] + ([SEGMENT_WORDS] if segments else [])
    return priority_windows(text or "", words, 500, EXCERPT)


def _covered(spans: list[tuple[int, int]]) -> list[list[int]]:
    out: list[list[int]] = []
    for a, b in sorted(spans):
        if out and a <= out[-1][1]:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return out


def priority_windows(text: str, words: list[str], width: int, limit: int) -> str:
    if not text:
        return ""
    spans: list[tuple[int, int]] = []
    for w in words:
        n = 0
        for m in re.finditer(loose(w), text, re.I):
            sp = (max(0, m.start() - width), min(len(text), m.end() + width))
            if any(a <= sp[0] and sp[1] <= b for a, b in _covered(spans)):
                continue
            if sum(b - a for a, b in _covered(spans + [sp])) > limit:
                break
            spans.append(sp)
            n += 1
            if n >= PER_WORDS:
                break
    if not spans:
        return text[:limit]
    return "\n…\n".join(text[a:b].strip() for a, b in _covered(spans))


def ask_text(name: str, symbol: str, family: str, its: tuple[Item, ...], segments: bool, doc: dict, text: str) -> str:
    keys = "\n".join(f"- {it.key}: {it.ask}" for it in its)
    seg = "\nAlso return \"segments\": the reported business segments' revenue for the latest period." if segments else \
        "\nReturn \"segments\": []."
    return (f"COMPANY: {name} ({symbol}, NSE); industry: {family}\nDOCUMENT: {doc.get('title') or 'Investor presentation'}, filed "
            f"{str(doc.get('filed_at') or '')[:10]}\nKEYS:\n{keys or '(none)'}{seg}\n\nEXCERPTS:\n{excerpts(text, its, segments)}")


def _source(doc: dict) -> dict:
    return {"title": str(doc.get("title") or "Investor presentation")[:120], "at": str(doc.get("filed_at") or "")[:10],
            "url": str(doc.get("link") or doc.get("url") or ""), "kind": str(doc.get("kind") or "presentation")}


def _rows(text: str, its, filed: date, packed) -> list[dict]:
    """The document's own table rows of the measures (kpi_rows; no AI). Never raises: a reader that fails leaves the AI's read."""
    from . import kpi_rows
    try:
        return kpi_rows.figures(text, its, filed, packed)
    except Exception as e:
        print("sector figures: rows not read:", type(e).__name__, str(e)[:100])
        return []


def read_rows(rec: dict, doc: dict, url: str, text: str, family: str, now: datetime) -> int:
    """depth210: the document's own table rows added to a company's record with no AI read (`rec` changed in place): after its AI read, for one whose
    is not made yet (the day's reads spent, no AI, a reply that failed), and once for one read before rows were (ROWS_V). A measure the
    record holds is never replaced; what the AI is still to be asked stays so ("asked" is not touched). How many were added."""
    filed = _iso_day(doc.get("filed_at"))
    its = [it for it in items_for(family) if it.keep]
    if filed is None or not its or not text:
        return 0
    packed, src, by_key = compact(text), _source({**doc, "url": url, "link": url}), {it.key: it for it in its}
    have = {str(m.get("key")) for m in rec.get("measures") or [] if isinstance(m, dict)}
    new = []
    for f in _rows(text, its, filed, packed):
        if f["key"] not in have and (fig := check_figure(by_key[f["key"]], f, text, packed, filed)[0]) is not None:
            new.append({**fig, "source": src})
    base = rec.get("series") if isinstance(rec.get("series"), dict) and rec.get("series_v") == SERIES_V else seeded_series(rec)
    if new:
        rec["measures"] = list(rec.get("measures") or []) + new
        rec["held"] = [h for h in rec.get("held") or [] if not (isinstance(h, dict) and h.get("key") in {m["key"] for m in new})]
        rec.update({"v": VERSION, "family": rec.get("family") or family, "series": merged_series(base, series_of(new, [], by_key, text, packed, filed, src)),
                    "series_v": SERIES_V})
        if not (rec.get("doc") or {}).get("url"):
            rec["doc"] = {"url": url, "title": doc.get("title"), "filed_at": str(doc.get("filed_at"))[:10], "kind": doc.get("kind") or "presentation"}
            rec["read_at"] = now.isoformat(timespec="seconds")
        rec.pop("none", None)
    rec["rows"] = {"url": url, "v": ROWS_V}
    return len(new)


def read(symbol: str, family: str, doc: dict, text: str, ask, segments: bool = False, name: str = "", only: tuple[str, ...] = ()) -> dict:
    """One document read: the AI asked once, every figure checked (check_figure); cement's worked-out EBITDA a tonne checked against a
    stated one. {"measures", "segments", "held", "asked"}."""
    from ..ai_providers import extract_json
    its = tuple(it for it in items_for(family) if not only or it.key in only)      # `only`: these measures alone (an earlier document's, `earlier`)
    filed = date.fromisoformat(str(doc.get("filed_at"))[:10])
    raw = ask(SYSTEM, ask_text(name or symbol, symbol, family, its, segments, doc, text))
    got = extract_json(raw) if isinstance(raw, str) else (raw or {})
    packed = compact(text)
    src = _source(doc)
    by_key = {it.key: it for it in its}
    measures, held, seen, extra = [], [], set(), []
    for f in (got.get("figures") or [])[:MAX_FIGURES] if isinstance(got, dict) else []:
        it = by_key.get(str((f or {}).get("key") or "")) if isinstance(f, dict) else None
        if it is None:
            continue
        if it.key in seen:              # hist201: a second figure of a kept measure, for another period it states, goes to its series
            fig, _why = check_figure(it, f, text, packed, filed, oldest=SERIES_DAYS) if not it.plan else (None, "")
            if fig is not None:
                extra.append({**fig, "source": src})
            continue
        fig, why = check_figure(it, f, text, packed, filed)
        if fig is None:
            held.append({"key": it.key, "value": str(f.get("value"))[:30], "why": why})
            continue
        seen.add(it.key)
        measures.append({**fig, "source": src})
    stated = next((m for m in measures if m["key"] == "ebitda_t_stated"), None)
    e = next((m for m in measures if m["key"] == "ebitda_q"), None)
    vol = next((m for m in measures if m["key"] == "cem_volume"), None)
    if stated and e and vol and e["end"] == vol["end"] and e["span"] == vol["span"] and vol["v"] > 0:
        worked = e["v"] * 1e7 / (vol["v"] * 1e6)
        if abs(worked - stated["v"]) > EBITDA_T_GAP * stated["v"]:
            measures = [m for m in measures if m["key"] != "ebitda_q"]
            held.append({"key": "ebitda_q", "value": e["stated"], "why": f"EBITDA over volume is ₹{worked:,.0f} a tonne, the document states "
                                                                         f"₹{stated['v']:,.0f}: not one scope"})
    measures = [m for m in measures if by_key[m["key"]].keep]
    series = series_of(measures, extra, by_key, text, packed, filed, src)
    segs, seg_why = ([], "")
    if segments:
        segs, seg_why = check_segments((got.get("segments") or []) if isinstance(got, dict) else [], text, packed, filed)
        segs = [{**s, "source": src} for s in segs]
        if seg_why:
            held.append({"key": "segments", "value": "", "why": seg_why})
    return {"measures": measures, "segments": segs, "held": held[:MAX_FIGURES], "asked": sorted(by_key) + (["segments"] if segments else []),
            "series": series}


SERIES_FIELDS = ("end", "span", "period", "label", "v", "value", "basis")


def _slim_point(m: dict) -> dict:
    out = {k: m[k] for k in SERIES_FIELDS if m.get(k) is not None}
    src = m.get("source") if isinstance(m.get("source"), dict) else {}
    out["source"] = {k: src[k] for k in ("at", "kind", "url") if src.get(k)}
    return out


def series_of(measures: list[dict], extra: list[dict], by_key: dict, text: str, packed, filed: date, src: dict) -> dict:
    """hist201: {key: [points, oldest first]} of one document: each kept figure, the other periods its quote states (stated_periods) and
    any further period of it the reply gave and the checks kept; one point a period (the kept figure's own first), of the kept figure's
    span (or a date) and basis."""
    out: dict[str, dict] = {}
    for m in measures:
        it = by_key.get(m["key"])
        if it is None or not it.keep:
            continue
        pts = out.setdefault(m["key"], {})
        own = [m] + [{**x, "source": src} for x in stated_periods(it, m, text, packed, filed)]
        for x in own + [x for x in extra if x["key"] == m["key"]]:
            if m.get("basis") and x.get("basis") and x["basis"] != m["basis"]:
                continue                                   # never a line joining standalone and consolidated
            if "point" not in (x.get("span"), m.get("span")) and x.get("span") != m.get("span"):
                continue                                   # one span a line: a quarter's occupancy never beside a half year's
            pts.setdefault((x["end"][:7], x.get("span") or "point"), _slim_point(x))
    return {k: [v[p] for p in sorted(v)][-SERIES_MOST:] for k, v in out.items() if v}


def _same_value(a: dict, b: dict) -> bool:
    try:
        va, vb = float(a["v"]), float(b["v"])
    except (KeyError, TypeError, ValueError):
        return False
    shown = min((str(a.get("value") or ""), str(b.get("value") or "")), key=lambda t: len(t.partition(".")[2]))
    return _equal(va, vb, re.sub(r"[^\d.]", "", shown) or "0")


def merged_series(old: dict | None, new: dict | None) -> dict:
    """hist201: a measure's stored points with a newer read's (both {key: [points]}): a period kept once is never replaced by a later read
    of it that states the same figure (its first filing and date stay), nor by a read of the same document; a later document that states
    another figure for it restates it: the new figure is kept with the one it replaces ("restated": {"v", "value", "at", "url"}). At most
    SERIES_MOST periods a measure, the oldest dropped."""
    out = {k: list(v) for k, v in (old or {}).items() if isinstance(v, list)}
    for key, pts in (new or {}).items():
        by = {p["end"][:7]: p for p in out.get(key, []) if isinstance(p, dict) and p.get("end")}
        for p in pts or []:
            if not isinstance(p, dict) or not p.get("end"):
                continue
            k = p["end"][:7]                    # one point a month: a quarter's figure and a column dated its end are one period
            was = by.get(k)
            if was is None:
                by[k] = p
                continue
            ws, ps = was.get("source") or {}, p.get("source") or {}
            if _same_value(was, p) or ws.get("url") == ps.get("url") or str(ps.get("at") or "") < str(ws.get("at") or ""):
                continue
            by[k] = {**p, "restated": {"v": was.get("v"), "value": was.get("value"), "at": ws.get("at"), "url": ws.get("url")}}
        out[key] = [by[k] for k in sorted(by)][-SERIES_MOST:]
    return out


def seeded_series(rec: dict) -> dict:
    """hist201: the series a record read before series were kept holds already: its earlier documents' figures (oldest first) and its
    latest document's, one point a period each, merged by merged_series' rule."""
    got: dict = {}
    docs = [h for h in reversed(rec.get("history") or []) if isinstance(h, dict)]
    docs.append({"measures": rec.get("measures") or [], "doc": rec.get("doc") or {}})
    for h in docs:
        d = h.get("doc") if isinstance(h.get("doc"), dict) else {}
        one: dict = {}
        for m in h.get("measures") or []:
            if isinstance(m, dict) and m.get("key") and m.get("end") and m.get("v") is not None:
                p = _slim_point(m)
                if not p["source"] and d.get("url"):
                    p["source"] = {"at": str(d.get("filed_at") or "")[:10], "kind": d.get("kind") or "presentation", "url": d["url"]}
                one.setdefault(m["key"], []).append(p)
        got = merged_series(got, one)
    return got


def reseries(rec: dict, text: str, family: str) -> int:
    """hist201: a record read before series were kept, its series added from its document's text with no AI read: every kept figure's own
    quote's other periods (stated_periods), merged over what its earlier documents hold. The points added (`rec` changed in place)."""
    doc = rec.get("doc") if isinstance(rec.get("doc"), dict) else {}
    try:
        filed = date.fromisoformat(str(doc.get("filed_at"))[:10])
    except ValueError:
        return 0
    by_key = {it.key: it for it in items_for(family)}
    packed = compact(text)
    src = {"title": str(doc.get("title") or "Investor presentation")[:120], "at": str(doc.get("filed_at") or "")[:10],
           "url": str(doc.get("url") or ""), "kind": str(doc.get("kind") or "presentation")}
    ms = []
    for m in rec.get("measures") or []:
        if isinstance(m, dict) and m.get("key") in by_key and m.get("quote"):
            if not m.get("basis") and locate(str(m["quote"]), text, packed) is not None:
                b = basis_of(text, locate(str(m["quote"]), text, packed))
                m = {**m, "basis": b} if b else m
            ms.append(m)
    base = rec.get("series") if isinstance(rec.get("series"), dict) else seeded_series(rec)
    before = sum(len(v) for v in base.values())
    rec["series"] = merged_series(base, series_of(ms, [], by_key, text, packed, filed, src))
    rec["series_v"] = SERIES_V
    return sum(len(v) for v in rec["series"].values()) - before


# ---------- what is kept ----------
def _db():
    from .. import db
    return db


def stored(symbol: str) -> dict | None:
    try:
        v = json.loads(_db().get_setting(KEY + symbol) or "null")
    except (ValueError, TypeError):
        return None
    return v if isinstance(v, dict) else None


def keys_of(symbols) -> list[str]:
    return [KEY + s for s in symbols]


def save(symbol: str, rec: dict) -> None:
    _db().set_setting(KEY + symbol, json.dumps(rec, ensure_ascii=False, separators=(",", ":")))


def with_collected(business: dict | None, rec: dict | None) -> dict | None:
    """The company's document read (deepdive.stored(...)["business"]) with this collector's figures beside its own measures, and the
    collected segment split where the read has none: the shape figures/readers.documents_reader hands the engine's readers."""
    if not isinstance(rec, dict) or not (rec.get("measures") or rec.get("segments")):
        return business
    out = dict(business or {})
    out["measures"] = [m for m in out.get("measures") or [] if isinstance(m, dict)] + [m for m in rec.get("measures") or [] if isinstance(m, dict)]
    if not out.get("segments") and rec.get("segments"):
        out["segments"] = rec["segments"]
    doc = (rec.get("doc") or {})
    if doc.get("url"):
        out["sources"] = list(out.get("sources") or []) + [{"title": doc.get("title"), "at": doc.get("filed_at"), "url": doc.get("url"),
                                                            "kind": doc.get("kind") or "presentation"}]
    return out


def segments(symbol: str) -> list | None:
    """The collected segment split (deepdive's segment shape: name, share_pct, share_of), or None."""
    rec = stored(symbol)
    return (rec or {}).get("segments") or None


# ---------- the companies the opened themes count ----------
def note_theme(region: str, theme: str, built) -> int:
    """An engine build of a theme someone opened (serve.dive_for / serve.shadow): its counted members whose family this collector reads,
    or a conglomerate counted by a segment that is not stored, the largest PER_THEME first, onto the list `tick` works through. Written only
    when the list changes (at most once a day a company). How many it holds of this theme."""
    if region != "IN":
        return 0
    from ..theme_engine.lens import library
    mem, figures, comps = built.membership, built.figures, built.companies
    fam_of = {}
    for x in mem.layers:
        try:
            fam_of[x.id] = library.family_for(x, mem.name)[0] or x.family
        except Exception:
            fam_of[x.id] = x.family
    rows = []
    for d in mem.decisions:
        if d.role not in ("core", "conglomerate_segment") or d.symbol not in figures:
            continue
        fam = str(fam_of.get(d.layer_id or "", "") or "")
        seg = d.role == "conglomerate_segment" and not (comps.get(d.symbol) and comps[d.symbol].segments)
        if not items_for(fam) and not seg:
            continue
        rv = figures[d.symbol].figures.get("revenue")
        rows.append((float(rv.value) if rv is not None and isinstance(rv.value, (int, float)) else 0.0, d.symbol, fam, seg))
    rows.sort(key=lambda r: (-r[0], r[1]))
    rows = rows[:PER_THEME]
    if not rows:
        return 0
    day = datetime.now(IST).date().isoformat()
    want = load_want()
    before = json.dumps(want, sort_keys=True)
    for rank, (rev, sym, fam, seg) in enumerate(rows):
        w = want.get(sym) or {}
        themes = sorted(set(w.get("themes") or []) | {theme})[:5]
        want[sym] = {"fam": fam or w.get("fam") or "", "rev": round(rev, 1), "rank": min(rank, int(w.get("rank", rank))) if w.get("day") == day
                     else rank, "seg": bool(seg or (w.get("seg") and w.get("day") == day)), "themes": themes, "day": day}
    want = trim(want, day)
    if json.dumps(want, sort_keys=True) != before:
        _db().set_setting(WANT_KEY, json.dumps(want, separators=(",", ":")))
    return len(rows)


def load_want() -> dict:
    try:
        v = json.loads(_db().get_setting(WANT_KEY) or "{}")
    except (ValueError, TypeError):
        return {}
    return {k: x for k, x in v.items() if isinstance(x, dict)} if isinstance(v, dict) else {}


def trim(want: dict, day: str) -> dict:
    """The list without companies no opened theme noted for WANT_DAYS, at most MAX_WANT, the most wanted kept."""
    cut = (date.fromisoformat(day) - timedelta(days=WANT_DAYS)).isoformat()
    keep = {k: v for k, v in want.items() if str(v.get("day") or "") >= cut}
    return dict(sorted(keep.items(), key=lambda kv: order_key(kv[0], kv[1]))[:MAX_WANT])


def order_key(sym: str, w: dict) -> tuple:
    """The largest of each theme first, then the next largest of each (so no theme waits behind another's whole list)."""
    return (int(w.get("rank") or 0), -float(w.get("rev") or 0), sym)


# ---------- the day's budget ----------
def _today(now: datetime | None = None) -> str:
    return (now or datetime.now(timezone.utc)).astimezone(IST).date().isoformat()


def used(now: datetime | None = None) -> dict:
    try:
        v = json.loads(_db().get_setting(DAY_KEY + _today(now)) or "{}")
    except (ValueError, TypeError):
        v = {}
    return {"reads": int((v or {}).get("reads") or 0), "lookups": int((v or {}).get("lookups") or 0), "again": int((v or {}).get("again") or 0),
            "click": int((v or {}).get("click") or 0)}


def take(what: str, cap: int, now: datetime | None = None) -> bool:
    """One more of today's reads (or exchange lookups), counted when it fits under `cap`."""
    u = used(now)
    if u[what] >= cap:
        return False
    u[what] += 1
    _db().set_setting(DAY_KEY + _today(now), json.dumps(u))
    return True


def quiet(now: datetime | None = None) -> bool:
    t = (now or datetime.now(timezone.utc)).astimezone(IST).strftime("%H:%M")
    a, b = QUIET
    return t >= a or t < b


# ---------- finding the latest document ----------
def _iso_day(v) -> date | None:
    try:
        return date.fromisoformat(str(v)[:10])
    except ValueError:
        return None


def prefer(docs: list[dict]) -> list[dict]:
    """depth210: presentations in the order they are worth reading: those of the latest reported quarter first (own_period of the day each was
    filed), and of one quarter's the results season's before a later one; the newest first among equals."""
    def key(d: dict) -> tuple:
        filed = _iso_day(d.get("filed_at") or d.get("at"))
        own = own_period(filed) if filed else None
        season = bool(own and (filed - own).days <= SEASON_DAYS)
        named = bool(re.search(r"presentation|press release", str(d.get("title") or ""), re.I))        # never a meeting's notice before it
        return (own or date.min, season, named, str(d.get("filed_at") or d.get("at") or "")[:10])
    return sorted(docs, key=key, reverse=True)


def indexed(symbol: str, today: date, store=None):
    """The company's presentation to read in the filings index of the last DOC_DAYS (`prefer`; {id, url, link, title, filed_at, kind}), or
    None."""
    from .. import doc_store
    st = store if store is not None else doc_store.store()
    if st is None or not (hasattr(st, "latest") or hasattr(st, "of_company")):
        return None, st
    since = (today - timedelta(days=DOC_DAYS)).isoformat()
    try:
        if hasattr(st, "of_company"):
            docs = [d for d in st.of_company("IN", symbol) or [] if d.get("kind") in KINDS and str(d.get("filed_at") or "")[:10] >= since]
            return (prefer(docs) or [None])[0], st
        return st.latest("IN", symbol, list(KINDS), since), st
    except Exception as e:
        print("sector figures: index not read:", symbol, type(e).__name__, str(e)[:100])
        return None, st


def from_exchange(symbol: str, today: date, problems: list[str]):
    """The company's newest presentation from the exchange's list of its filings, read with the deep dive's reader (which follows a cover
    letter to the document): ({url, title, filed_at, kind}, text), or (None, "")."""
    from .. import deepdive
    feed, docs_api = _get(_wire.get("feed")), _get(_wire.get("docs"))
    if feed is None or docs_api is None:
        return None, ""
    try:
        items = feed.announcements(symbol, DOC_DAYS)
    except Exception as e:
        problems.append(f"the exchange's filings were not read: {str(e)[:80]}")
        return None, ""
    def worth(items: list[dict]) -> list[dict]:
        listed = deepdive.documents(items)
        pres = [d for d in listed if d.get("kind") == "presentation"]
        return prefer(pres + results_releases(items, pres))[:2] or calls_for_want(listed)
    pres = worth(items)
    if not pres:                       # Release 236: one that speaks to investors once a year (Hindustan Aeronautics): its last year's filings
        try:
            pres = worth(feed.announcements(symbol, YEAR_DAYS))
        except Exception as e:
            problems.append(f"the exchange's filings of the year were not read: {str(e)[:80]}")
    got = deepdive.readable(docs_api, pres, 1, problems)
    if not got:
        return None, ""
    d, text = got[0]
    if d.get("kind") == "transcript":
        text = opening_remarks(text)
        if not text:
            return None, ""
    return {"url": d["url"], "link": d["url"], "title": d.get("title"), "filed_at": str(d.get("at") or "")[:10], "kind": d.get("kind") or "presentation"}, text


_QUESTIONS = re.compile(r"\bfirst\s+question\b|\bquestion\s+(?:is\s+|comes\s+)?from\s+(?:the\s+line\s+of|Mr|Ms)", re.I)


def opening_remarks(text: str) -> str:
    """Release 236: what the company itself says on a results call: its words before the first question. An analyst's figure ("your order book is
    INR48,000 crores") is never the company's; a call whose questions can't be told from its opening gives nothing."""
    m = _QUESTIONS.search(text or "")
    return text[:m.start()] if m else ""


def calls_for_want(listed: list[dict]) -> list[dict]:
    """Release 236 (the Defence theme's "median order book ₹1,724 crore" without Bharat Electronics' ₹73,882 crore and Hindustan Aeronautics' 2.54 lakh:
    neither files a presentation or a results release, so neither was ever read): a company that files none is read from its latest results calls, the
    same one read of the day's count, each figure through the same checks, out of its opening remarks alone (opening_remarks)."""
    return prefer([d for d in listed if d.get("kind") == "transcript"])[:2]


_RELEASE = re.compile(r"press release|media release", re.I)
_RESULTS = re.compile(r"\bresults?\b|financial (?:performance|highlights)|\bQ[1-4]\b|quarter|half[ -]year|\bPAT\b|net profit", re.I)


def results_releases(items: list[dict], pres: list[dict]) -> list[dict]:
    """depth210 (Nestle India: no presentation of the September quarter on the exchange, its figures in the results' press
    release): the press releases on results filed in a results season, of a quarter no presentation is filed for."""
    have = {own_period(d) for x in pres if (d := _iso_day(x.get("at"))) is not None}
    out = []
    for i in items or []:
        t, day = f"{i.get('subject') or ''} {i.get('text') or ''}", _iso_day(i.get("at"))
        own = own_period(day) if day else None
        if i.get("url") and own and own not in have and (day - own).days <= SEASON_DAYS and _RELEASE.search(t) and (
                i.get("category") == "results" or _RESULTS.search(_RELEASE.sub(" ", t))):
            out.append({"kind": "presentation", "at": i["at"], "title": i.get("subject") or "Press release", "url": i["url"]})
    return out


def _due(rec: dict | None, doc_url: str, want: set, now: float) -> bool:
    """Whether a company's document is to be read: a newer document than the one read, or more wanted of the one read; a document whose
    read failed waits RETRY_HOURS, MAX_TRIES times."""
    rec = rec or {}
    tried = rec.get("tried") or {}
    if tried.get("url") == doc_url and (int(tried.get("n") or 0) >= MAX_TRIES or now - float(tried.get("at") or 0) < RETRY_HOURS * 3600):
        return False
    if (rec.get("doc") or {}).get("url") != doc_url:
        return True
    return not want <= set(rec.get("asked") or []) or thin(rec)


def thin(rec: dict) -> bool:
    """depth210: whether an earlier reader read the document and kept under half of what it was asked."""
    return int(rec.get("reader") or 1) < READER and bool(rec.get("asked")) and len(rec.get("measures") or []) * 2 < len(rec["asked"])


# ---------- one company looked at ----------
def _seen_at(now: datetime) -> float:
    """depth210: when a company the exchange could not be asked about counts as looked at, so that it is due again as the QUIET hours end
    (with the day's lookups spent: as the next day's do), never CHECK_HOURS later at the same quiet hour."""
    local = now.astimezone(IST)
    opens = local.replace(hour=int(QUIET[1][:2]), minute=int(QUIET[1][3:]), second=0, microsecond=0)
    if opens <= local:
        opens += timedelta(days=1)
    return opens.timestamp() - CHECK_HOURS * 3600


def _look(sym: str, w: dict, now: datetime, store=None, ask=None, cap: int | None = None) -> tuple[dict | None, bool]:
    """One company of the list: its latest results presentation found (the filings index, else the exchange) and read when it is unread or more
    is wanted of it. (what was read or None, whether the exchange could be asked when it had to be). `cap`: the day's reads (PER_DAY); None
    for a click's own read, counted as "click"."""
    ts, today = now.timestamp(), now.astimezone(IST).date()
    wanted = {it.key for it in items_for(w.get("fam"))} | ({"segments"} if w.get("seg") else set())
    if not wanted:
        return None, True
    rec = stored(sym) or {}
    before = json.dumps(rec, sort_keys=True)
    doc, st = indexed(sym, today, store)
    text, problems, done, could = "", [], None, True
    fresh = doc is not None and (_iso_day(doc.get("filed_at")) or today) >= today - timedelta(days=FRESH_DAYS)
    if not fresh and _get(_wire.get("feed")) is not None and ts - float(rec.get("exchange_at") or 0) >= LOOKUP_DAYS * 86400:
        # (a click's own read asks the exchange at any hour, as the deck's other reads do; turned away at night, it is asked again)
        if (cap is None or not quiet(now)) and take("lookups", LOOKUPS_PER_DAY, now):
            got, t = from_exchange(sym, today, problems)
            if got is not None or not quiet(now):
                rec["exchange_at"] = ts
            if got is not None and (doc is None or prefer([got, doc])[0] is got):
                doc, text = got, t
        else:
            could = False
    url = str((doc or {}).get("link") or (doc or {}).get("url") or "")
    held = rec.get("doc") or {}
    if doc is None:
        rec["none"] = "no investor presentation in the filings index" + (f" ({problems[0]})" if problems else "" if could or rec.get("exchange_at") else
                                                                         "; the exchange not looked up yet")
    elif held.get("url") and held.get("url") != url and prefer([doc, held])[0] is held:
        pass                        # the read kept is of a document worth more than the index's (a newer quarter's): never read backwards
    elif _due(rec, url, wanted, ts):
        again = str(held.get("url") or "") == url        # the same document, for measures added since it was read
        asks = not (again and cap is not None and used(now)["again"] >= max(1, int(cap * AGAIN_SHARE)))
        text = text or _text_of(st, doc, sym)
        if asks and text and (ai_left() and take("click", CLICKS_MOST, now) if cap is None else take("reads", cap, now)):
            if again and cap is not None:
                take("again", cap, now)
            rec.pop("none", None)
            done = _read_one(sym, w, doc, url, text[:MAX_CHARS], ask or _get(_wire.get("ask")) or _default_ask, wanted, rec, now)
    elif rec.get("series_v") != SERIES_V and str(held.get("url") or "") == url and rec.get("measures"):
        # hist201: the document read before series were kept: its other periods added from its text (the index's, or the exchange's
        # read this turn), no AI read and none of the day's reads; a document whose text is not at hand waits for its next read
        text = text or _text_of(st, doc, sym)
        if text:
            done = {"symbol": sym, "outcome": "series", "added": reseries(rec, text[:MAX_CHARS], w.get("fam") or rec.get("family") or "")}
    if url and (done is None or done.get("outcome") in ("failed", "series")) and rec.get("rows") != {"url": url, "v": ROWS_V} and held.get("url") in (None, url):
        text = text or _text_of(st, doc, sym)
        if text and (n := read_rows(rec, doc, url, text[:MAX_CHARS], w.get("fam") or "", now)):
            done = done or {"symbol": sym, "outcome": "rows", "added": n}
    if json.dumps(rec, sort_keys=True) != before:
        save(sym, rec)
    return done, could


def _text_of(st, doc: dict, sym: str) -> str:
    try:
        return st.text(doc["id"], MAX_CHARS) if st is not None and doc.get("id") is not None else ""
    except Exception as e:
        print("sector figures: document text not read:", sym, type(e).__name__, str(e)[:100])
        return ""


# ---------- depth210: a company's own deck or page asks ----------
def wants(symbol: str, family: str = "", now: datetime | None = None) -> bool:
    """Whether a read of the company now could add to its industry page: nothing asked of a results presentation of the last FRESH_DAYS, or
    fewer measures asked than its family's now. The store only; False for a family this collector asks nothing of."""
    rec = stored(symbol) or {}
    fam = family or rec.get("family") or ""
    if family and not items_for(family):
        return False
    today = (now or datetime.now(timezone.utc)).astimezone(IST).date()
    filed = _iso_day((rec.get("doc") or {}).get("filed_at"))
    if rec.get("asked") and filed and filed >= today - timedelta(days=FRESH_DAYS):
        return not {it.key for it in items_for(fam)} <= set(rec["asked"]) or thin(rec)
    return True


def read_now(symbol: str, family: str, segments: bool = False, now: datetime | None = None, store=None, ask=None) -> dict | None:
    """One company's read for its own deck or page: at most one AI read (of the results presentation the index or the exchange holds), kept
    where every read is. The caller bounds it (company_engine/measure_reads: one company at a time, a day's budget of companies)."""
    if not items_for(family) and not segments:
        return None
    return _look(symbol, {"fam": family, "seg": segments}, now or datetime.now(timezone.utc), store, ask)[0]


# ---------- depth210: a measure's earlier quarters, from the company's earlier presentations ----------
def _missing(rec: dict, key: str, own: date) -> list[date]:
    """The quarter ends before `own` with no kept figure of the measure, newest first, EARLIER_QUARTERS back."""
    have = {str(p.get("end"))[:7] for p in ((rec.get("series") or {}).get(key) or []) if isinstance(p, dict)}
    out, y, m = [], own.year, own.month
    for _ in range(EARLIER_QUARTERS):
        m -= 3
        if m <= 0:
            y, m = y - 1, m + 12
        if f"{y}-{m:02d}" not in have:
            out.append(_month_end(y, m))
    return out


def wants_earlier(symbol: str, family: str = "") -> bool:
    """Whether a company whose latest presentation is read has quarters of its family's EARLIER_KEYS measures still to look for in its earlier ones."""
    rec = stored(symbol) or {}
    keys = EARLIER_KEYS.get((family or rec.get("family") or "").split("+")[0], ())
    filed = _iso_day((rec.get("doc") or {}).get("filed_at"))
    own = own_period(filed) if filed else None
    if not keys or own is None or (rec.get("earlier") or {}).get("own") == own.isoformat():
        return False
    if (rec.get("earlier") or {}).get("waits") and not ai_left():       # what is left needs the AI, and the month's cap is reached
        return False
    return any(_missing(rec, k, own) for k in keys)


def read_earlier(symbol: str, family: str, now: datetime | None = None, ask=None) -> dict | None:
    """SBI's and PNB's CASA history (hist201's leftover: one quarter kept, so their funding page drew no line): the earlier results presentations of
    the quarters a measure of EARLIER_KEYS has no figure for, newest first, one a quarter, at most EARLIER_A_TURN a turn. Each is read by its own
    rows first (kpi_rows, no AI: PNB's table states three quarters a document); only where those say nothing is the AI asked, for these
    measures alone, inside the app's AI cap (`ai_left`) and the clicks' own count. Every figure through the same checks, kept in the
    record's series. A document looked at is never looked at again ("earlier"); done once a quarter."""
    if not wants_earlier(symbol, family):
        return None
    now = now or datetime.now(timezone.utc)
    rec, fam = stored(symbol) or {}, family.split("+")[0]
    keys, own = EARLIER_KEYS[fam], own_period(_iso_day(rec["doc"]["filed_at"]))
    feed, docs_api = _get(_wire.get("feed")), _get(_wire.get("docs"))
    if feed is None or docs_api is None:
        return None
    from .. import deepdive
    try:
        items = feed.announcements(symbol, EARLIER_DAYS)
    except Exception as e:
        return {"symbol": symbol, "outcome": "failed", "why": f"{type(e).__name__}: {str(e)[:100]}"}
    kept = dict((rec.get("earlier") or {}).get("docs") or {})
    of: dict[date, dict] = {}
    for d in prefer([d for d in deepdive.documents(items) if d.get("kind") == "presentation"]):
        q = own_period(_iso_day(d.get("at")) or now.date())
        if q is not None and q < own:
            of.setdefault(q, d)
    its = tuple(it for it in items_for(fam) if it.key in keys)
    by_key, base = {it.key: it for it in its}, rec.get("series") if rec.get("series_v") == SERIES_V else seeded_series(rec)
    rec.update({"series": base or {}, "series_v": SERIES_V})
    looked = asked = added = 0
    held_back = waits = False
    for q in sorted(of, reverse=True):
        d = of[q]
        want = tuple(k for k in keys if q in _missing(rec, k, own))
        if not want or d["url"] in kept:
            continue
        if looked >= EARLIER_A_TURN:
            held_back = True
            break
        looked += 1
        got = deepdive.readable(docs_api, [d], 1, [])
        text = got[0][1][:MAX_CHARS] if got else ""
        doc = {"url": d["url"], "link": d["url"], "title": d.get("title"), "filed_at": str(d["at"])[:10], "kind": "presentation"}
        filed, packed, src = _iso_day(doc["filed_at"]), compact(text), _source(doc)
        found = [{**fig, "source": src} for f in _rows(text, its, filed, packed) if (fig := check_figure(by_key[f["key"]], f, text, packed, filed)[0]) is not None]
        series, by = series_of(found, [], by_key, text, packed, filed, src), "rows"
        left = tuple(k for k in want if k not in series)
        if text and left:
            if not ai_left() or not take("click", CLICKS_MOST, now):
                held_back = waits = True                  # the AI's cap or the day's count is spent: this document waits, unread
                left, by = (), "waits"
            else:
                asked += 1
                try:
                    series = {**read(symbol, fam, doc, text, ask or _get(_wire.get("ask")) or _default_ask, only=left)["series"], **series}
                    by = "ai"
                except Exception as e:
                    held_back, by = True, f"failed: {type(e).__name__}"
        before = sum(len(v) for v in rec["series"].values())
        series = {k: [p for p in v if _near(p, (rec["series"].get(k) or []))] for k, v in series.items()}
        rec["series"] = merged_series(rec["series"], series)
        added += sum(len(v) for v in rec["series"].values()) - before
        if by in ("rows", "ai"):
            kept[d["url"]] = {"at": now.isoformat(timespec="seconds"), "by": by, "q": q.isoformat()}
    rec["earlier"] = {"docs": dict(sorted(kept.items(), key=lambda kv: kv[1]["q"], reverse=True)[:EARLIER_QUARTERS + 2]), **({"waits": True} if waits else {} if held_back else {"own": own.isoformat()})}
    save(symbol, rec)
    return {"symbol": symbol, "outcome": "earlier", "looked": looked, "asked": asked, "added": added}


def _near(p: dict, kept: list[dict]) -> bool:
    """Whether an earlier quarter's share is within EARLIER_STEP points of the kept quarter nearest to it (a share a year apart never moves as far as
    another business's stands: held otherwise)."""
    day = _iso_day(p.get("end"))
    got = [(abs((d - day).days), x) for x in kept if day and (d := _iso_day(x.get("end"))) is not None and x.get("v") is not None]
    return not got or abs(float(p["v"]) - float(min(got, key=lambda g: g[0])[1]["v"])) <= EARLIER_STEP


def ai_left() -> bool:
    """Whether the app's own monthly AI cap (ai_spend: the keys' limits, the first model tier a background read may ask) leaves room to ask at all. At
    the cap the reads behind a page stop; they never move on to the free models a person's own request falls back on."""
    from .. import ai_spend
    try:
        return bool(ai_spend.claude_models("long", bulk=True))
    except Exception:
        return False


# ---------- the idle turn ----------
def due(env: dict | None = None) -> bool:
    """Whether the idle turn has anything to do: a day's budget, and companies on the list."""
    try:
        return per_day(env) > 0 and bool(load_want()) and used()["reads"] < per_day(env)
    except Exception:
        return False


def tick(now: datetime | None = None, store=None, ask=None, env: dict | None = None) -> dict | None:
    """One idle turn: the list's companies in order, the first whose latest document is unread read (at most PER_TICK); each company's
    document looked for at most every CHECK_HOURS. What was read, or None."""
    cap = per_day(env)
    if cap <= 0:
        return None
    now = now or datetime.now(timezone.utc)
    ts = now.timestamp()
    want = load_want()
    if used(now)["reads"] >= cap or not want:
        return None
    ask = ask or _get(_wire.get("ask")) or _default_ask
    try:
        seen = json.loads(_db().get_setting(LOOKED_KEY) or "{}") or {}
    except (ValueError, TypeError):
        seen = {}
    done, looked = [], 0
    for sym, w in sorted(want.items(), key=lambda kv: order_key(kv[0], kv[1])):
        if len(done) >= PER_TICK or looked >= SCAN:
            break
        if ts - float(seen.get(sym) or 0) < CHECK_HOURS * 3600:
            continue
        looked += 1
        got, asked_exchange = _look(sym, w, now, store, ask, cap)
        seen[sym] = ts if asked_exchange else _seen_at(now)
        if got:
            done.append(got)
    if looked:
        _db().set_setting(LOOKED_KEY, json.dumps({k: v for k, v in seen.items() if k in want}, separators=(",", ":")))
    if done:
        try:
            _db().set_setting(STATUS_KEY, json.dumps({"at": now.isoformat(timespec="seconds"), "last": done, "want": len(want)}))
        except Exception as e:
            print("sector figures: status not kept:", type(e).__name__, str(e)[:100])
    return {"done": done} if done else None


HISTORY_MAX = 11                # cdeck2a: earlier documents' figures and splits kept beside the latest (12 periods in all)
HISTORY_FIELDS = ("key", "name", "v", "value", "end", "label", "period", "span", "change")


def with_history(rec: dict, url: str) -> dict:
    """cdeck2a (company plan 4, page 4: a measure over 8 to 12 periods): before a newer document's read replaces `rec`'s figures, the
    figures and split of the document it held are kept in `rec["history"]` (newest first, at most HISTORY_MAX documents, one per
    document; each figure without its quote, its source's link and date kept). Changed in place; returned."""
    old = rec.get("doc") if isinstance(rec.get("doc"), dict) else {}
    if not old.get("url") or old.get("url") == url or not (rec.get("measures") or rec.get("segments")):
        return rec
    def slim(m):
        out = {k: m[k] for k in HISTORY_FIELDS if m.get(k) is not None}
        src = m.get("source") if isinstance(m.get("source"), dict) else {}
        out["source"] = {k: src[k] for k in ("at", "kind", "url") if src.get(k)}
        return out
    past = {"doc": old, "read_at": rec.get("read_at"),
            "measures": [slim(m) for m in rec.get("measures") or [] if isinstance(m, dict)],
            "segments": [{k: g[k] for k in ("name", "revenue", "share_pct", "period", "end") if g.get(k) is not None}
                         for g in rec.get("segments") or [] if isinstance(g, dict)]}
    keep = [h for h in rec.get("history") or [] if isinstance(h, dict) and (h.get("doc") or {}).get("url") not in (url, old.get("url"))]
    rec["history"] = ([past] + keep)[:HISTORY_MAX]
    return rec


def _read_one(sym: str, w: dict, doc: dict, url: str, text: str, ask, wanted: set, rec: dict, now: datetime) -> dict:
    """One company's document read into its record (`rec`, changed in place): its figures and split on success; on a failure (the AI's
    or the reply's) the try counted and the earlier figures kept."""
    ts = now.timestamp()
    try:
        got = read(sym, w.get("fam") or "", doc, text, ask, segments="segments" in wanted)
    except Exception as e:                    # an AI or a parse failure: tried again later, the earlier figures kept
        n = int((rec.get("tried") or {}).get("n") or 0) + 1 if (rec.get("tried") or {}).get("url") == url else 1
        rec["tried"] = {"url": url, "n": n, "at": ts, "why": f"{type(e).__name__}: {str(e)[:120]}"}
        return {"symbol": sym, "outcome": "failed", "why": rec["tried"]["why"]}
    base = rec.get("series") if isinstance(rec.get("series"), dict) and rec.get("series_v") == SERIES_V else seeded_series(rec)
    with_history(rec, url)
    got = {**got, "series": merged_series(base, got.get("series")), "series_v": SERIES_V}
    rec.update({"v": VERSION, "reader": READER, "family": w.get("fam") or "", "doc": {"url": url, "title": doc.get("title"), "filed_at": str(doc.get("filed_at"))[:10],
                                                                   "kind": doc.get("kind") or "presentation"},
                "read_at": now.isoformat(timespec="seconds"), **got})
    # depth210: what the read left or lost, where the document's own table rows state it (kpi_rows: by rule, the same checks)
    read_rows(rec, doc, url, text, w.get("fam") or "", now)
    rec.pop("tried", None)
    return {"symbol": sym, "outcome": "read", "kept": len(got["measures"]), "segments": len(got["segments"]), "held": len(got["held"])}


def _default_ask(system: str, text: str) -> str:
    from .. import ai_providers
    return ai_providers.complete(system, text, max_tokens=3500, kind="long", bulk=True)


# ---------- Admin ----------
def admin_row() -> dict:
    from ..admin_jobs import _row
    try:
        st = json.loads(_db().get_setting(STATUS_KEY) or "{}") or {}
    except (ValueError, TypeError):
        st = {}
    cap = per_day()
    u = used()
    want = load_want()
    log = [f"Today: {u['reads']} of {cap} document reads, {u['lookups']} of {LOOKUPS_PER_DAY} exchange lookups"
           + (f", and {u['click']} read for a company's own deck or page" if u["click"] else ""),
           f"{len(want)} companies of the themes opened on the new engine on the list"]
    log += [f"{x.get('symbol')}: {x.get('outcome')}" + (f", {x.get('kept')} figures kept, {x.get('held')} held" if x.get("outcome") == "read"
                                                        else f" ({x.get('why')})") for x in (st.get("last") or [])]
    schedule = (f"In the theme re-check's idle turn: one company at a time, at most {cap} document reads a day, the largest companies of "
                f"the themes opened on the new engine first" if cap else "Off")
    note = None if cap else "Off: KPI_READS_PER_DAY is 0."
    return _row("sector-figures", "Sector figures from filings", schedule, st.get("at"), None, log, [], note=note)


__all__ = ["FAMILIES", "Item", "admin_row", "check_figure", "check_segments", "note_theme", "read", "segments", "setup", "stored", "tick",
           "read_now", "wants", "with_collected"]
