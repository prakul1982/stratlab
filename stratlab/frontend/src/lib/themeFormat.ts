import { CRORE, bigMoney, pctPlain } from "./format";
import type { Region } from "./research";
import type { Dive, DiveRow, Layer, Stat } from "./theme";

/** An amount in the dive's unit ("₹ crore" or "$ million") as the app writes money: ₹1.51 lakh cr, $2.4B. The one rule for big money
 * (bigMoney), as the company page, its public page, the screens and Compare write a market value (LIVE3-018: "₹11.4 lakh cr" here
 * beside "₹11.38 lakh cr" there). */
export function amount(v: number | null | undefined, region: Region): string {
  if (v == null || !Number.isFinite(v)) return "–";
  return bigMoney(region === "IN" ? v * CRORE : v * 1e6, region === "IN" ? "INR" : "USD");
}
/** A margin or rate in percent, one decimal, the real minus. */
export const pc = (v: number | null | undefined, dp = 1) => pctPlain(v, dp).replace("-", "−");
/** An EBITDA margin as precise as it is filed (LIVE7A-009, deck._pcw): whole points print as 12%, never 12.0%; a median's half stays (16.5%). */
export const pcw = (v: number | null | undefined, whole: boolean) => (whole ? pc(v).replace(/\.0%$/, "%") : pc(v));
/** A multiple: 12.4x. */
export const times = (v: number | null | undefined, dp = 1) => (v == null || !Number.isFinite(v) ? "–" : `${v.toFixed(dp)}x`);
/** A change in percentage points: +2.0 pts, −0.5 pts. */
export const points = (v: number | null | undefined) => (v == null || !Number.isFinite(v) ? "–" : `${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v).toFixed(1)} pts`);
/** "48.0% to 50.0%" for a range; one value when they are the same. */
export const span = (s: Stat | null | undefined, f: (v: number) => string = (v) => pc(v)) => (!s ? "–" : s.min === s.max ? f(s.min) : `${f(s.min)} to ${f(s.max)}`);

/** A median is shown only on MIN_BASE companies or more (the deck's rule, R20: "median of 2" is two values, shown as they are on their rows). */
export const MIN_BASE = 3;
/** Why a listed company is left out of its layer's calculations, in words (the deck's notes; theme_data.CALC_WHY). */
export const CALC_WORDS: Record<string, string> = {
  "other business": "it earns another way than most of this layer's companies",
  "way of earning not shown": "its evidence doesn't show clearly how it earns",
  "not confirmed": "its own words don't show this work",
  "no revenue figure": "no revenue figure is stored for it",
};
/** A company row's place in its layer's calculations, as the server kept it (theme_data.calc_record); a row kept without one is in. */
export const calcOf = (row: DiveRow): { in: boolean; why: string; kind?: string; detail?: string } =>
  (row.calc && typeof row.calc.in === "boolean" ? row.calc : { in: true, why: "" });
/** ex49 (R49): why a left-out company is out, precisely, as the server keeps it (theme_data.out_reason: "different revenue model, the way of
 *  earning of …, not the layer's"; "insufficient evidence, no description of its own is stored"); a record kept before it, in CALC_WORDS. */
export const calcWords = (c: { why: string; kind?: string; detail?: string }): string =>
  c.kind && c.detail ? `${c.kind}: ${c.detail}` : CALC_WORDS[c.why] ?? c.why;

/** A median cell as the deck writes it (deck._medn): "–" when no company has the figure; "–" with "(2 of 6)" when fewer than MIN_BASE
 *  do; the median, with "(5 of 6)" when it is of fewer companies than the `of` in the layer's calculations. */
export function medCell(s: Stat | null | undefined, of: number, f: (v: number) => string = (v) => pc(v)): { text: string; base: string } {
  if (!s || !s.n) return { text: "–", base: "" };
  const base = of && s.n < of ? `${s.n} of ${of}` : "";
  if (s.n < MIN_BASE) return { text: "–", base: base || `${s.n}` };
  return { text: f(s.median), base };
}

/** The table of one layer: its companies, each left-out one marked with why (LIVE6-001), then the layer's median of the companies in its
 *  calculations and the range, as the last two rows; a range only where a median is shown. */
export interface LayerLine { kind: "company" | "median" | "range"; key: string; row?: DiveRow; label?: string; stats?: Layer["stats"]; of?: number }
export function layerLines(l: Layer): LayerLine[] {
  // LIVE7A-011: the largest company first, as the deck's layer tables are (a company with no market value last, in the order given)
  const byCap = [...l.companies].sort((a, b) => (b.cap ?? -Infinity) - (a.cap ?? -Infinity) || 0);
  const out: LayerLine[] = byCap.map((row) => ({ kind: "company", key: row.symbol, row }));
  if (l.companies.length > 0) {
    const n = l.n ?? l.companies.filter((c) => calcOf(c).in).length;
    out.push({ kind: "median", key: "~median", stats: l.stats, of: n,
      label: `Median of the ${n} in the layer's calculations${l.stats_over === "all" ? " (company-wide figures)" : ""}` });
    const shown = (["ebitda", "net", "roce"] as const).some((k) => (l.stats[k]?.n ?? 0) >= MIN_BASE);
    if (shown) out.push({ kind: "range", key: "~range", stats: l.stats, label: "Range", of: n });
  }
  return out;
}

/* LIVE6-007: a line is shown as a company's own words only when it says what the company does (theme_base.own_words, the same rule for the
 * page, the CSV and the deck): never a filing's title ("From its own filings: Annual report (20-F)"), its name alone, or an encyclopedia
 * lead that says where it is but not what it does. */
export const NO_WORDS = "No description in its own words yet";
/** LIVE10A-004: a company checked against its own description whose passage is not one this page quotes (a history, a ranking, a cut
 *  sentence): said as that, never "No description in its own words yet" beside its "Description-verified". */
export const NOT_QUOTED = "Checked against its own description; no line of it is quoted here";
export const noWords = (checked: boolean) => (checked ? NOT_QUOTED : NO_WORDS);
/** r66e (LIVE12A-002): a theme shown from its read under an earlier version of the checks, and its figures from the last stored read while
 *  the new one is worked out, say so once (the page asks again on its own). */
export function olderNote(o: { at: string | null; rechecking: boolean } | null | undefined, fmtDay: (iso: string) => string): string | null {
  if (!o) return null;
  return `This is the theme as it was checked${o.at ? ` on ${fmtDay(o.at.slice(0, 10))}` : ""}, under an earlier version of StratLab's checks.`
    + (o.rechecking ? " It is being checked again now and fills in here when that is done." : "");
}
/** r69e (LIVE13A-003: "Last updated 7 Nov, 16:33 ET" beside "This is the theme as it was checked on 18 Nov 2026"): one date logic for a
 *  theme's head: the map's own date and the day it was checked, each said as what it is, when they are different days; else the one stamp. */
export function mapStamp(generatedAt: number | null | undefined, checked: string | null | undefined, written: string, fmtDay: (iso: string) => string,
                         tz?: string): string | null {
  if (!generatedAt) return null;
  // e79 (LIVE15A-021: Textiles "Map made 15 Nov" here, "16 Nov" on the public page and the deck): each day in the market's own time, as theirs
  const dayIn = (ms: number) => (tz ? new Intl.DateTimeFormat("en-CA", { timeZone: tz, year: "numeric", month: "2-digit", day: "2-digit" }).format(ms)
    : new Date(ms).toISOString().slice(0, 10));
  const made = dayIn(generatedAt * 1000);
  const day = checked ? (tz && checked.length > 10 && !Number.isNaN(Date.parse(checked)) ? dayIn(Date.parse(checked)) : checked.slice(0, 10)) : null;
  if (!day || day === made) return `Last updated ${written}`;
  return `Map made ${fmtDay(made)} · checked ${fmtDay(day)}`;
}
/** r66e (LIVE12A-001: "Checked against its own description; no line of it is quoted here" on 30 rows of one table, "No description in its own
 *  words yet" on 20 more): the companies with no line quoted are counted in one line above the table, their cells left empty. */
export function unquotedLine(checked: number, none: number): string | null {
  const n = checked + none;
  if (n === 0) return null;
  const parts = [checked > 0 ? `${checked} checked against their own description, none of whose sentences is one this page quotes (a history, a ranking, an encyclopedia's opening)` : "",
    none > 0 ? `${none} with no description in their own words yet` : ""].filter(Boolean);
  return `No line of their own words is quoted for ${n} ${n === 1 ? "company" : "companies"} here: ${parts.join("; ")}.`;
}
/** e77 (LIVE14A-004: "584 companies: 588 from the official industry list, 2 added" and "195 companies: 199 from the official industry list,
 *  0 added"): the members card's count line, its sources adding up to the companies as the deck's say them (deck universe line): one company
 *  listed under two symbols is counted once (its other listing left out, `same_company`), and so said; any rest said apart. */
export function countsLine(total: number, p: { base?: number; named?: number; added?: number; confirmed?: number; same_company?: unknown[] } | null | undefined): string {
  const n = (v: number) => v.toLocaleString("en-IN");
  const named = p?.named ?? 0, base = Math.max(0, (p?.base ?? 0) - named), added = p?.added ?? 0;
  const twice = (p?.same_company ?? []).filter((x) => x && typeof x === "object").length;
  const rest = total - base - named - added + twice;
  const parts = [`${n(base)} from the official industry list`, ...(named > 0 ? [`${n(named)} named in the theme's list`] : []),
    `${n(added)} added${added > 0 ? ` (${p?.confirmed ?? 0} checked in their own words)` : ""}`,
    ...(rest > 0 ? [`${n(rest)} more, neither on the official list nor added by the AI`] : []),
    ...(twice > 0 ? [`less ${n(twice)} listed twice under another symbol, counted once`] : [])];
  return `${n(total)} compan${total === 1 ? "y" : "ies"}: ${parts.join(", ")}.`;
}
/** speed260: whether a dive asked for again is the one on the page: the same but for the marks that it was being looked at. */
export const sameDive = (was: Dive | null, now: Dive): boolean => {
  if (!was?.checking || was.updating || now.updating) return false;
  const bare = (d: Dive) => JSON.stringify({ ...d, checking: undefined });
  return bare(was) === bare(now);
};
export const DIVE_UPDATING = "These figures are from the theme's last stored read; the new read is being worked out and takes their place here when it is done.";
const WORK = /\b(?:provid\w*|produc(?:es|ers?|ing|ts?|tion)|manufactur\w*|makes?|making|makers?|sells?|selling|suppl(?:y|ies|ying|iers?)|designs?|designing|develop(?:s|ing|ers?)|operat(?:es|ing|ors?)|offers?|offering|distribut\w*|retail\w*|services?|servic(?:es|ing)|foundr(?:y|ies)|licens\w*|leases?|leasing|lend(?:s|ing|ers?)|insur\w*|earns?|revenues?|customers?|clients?|subscri\w*|platforms?|stores?|brands?|engag(?:ed|es)|build(?:s|ing|ers?)|construct\w*|mines?|mining|miners?|refin\w*|generat(?:es|ing|ors?)|transmi\w*|explor(?:es|ing|ation)|invest(?:s|ing|ments?)|manag(?:es|ing)|deliver\w*|software|hardware|solutions?|products?|systems?|equipment|devices?|vehicles?|drugs?|medicines?|banking|bank|loans?|chemicals?|steel|cement|power|electricity|specializ\w*|specialis\w*|focus(?:es|ed) on|helps?|enables?|protect\w*|secur(?:es|ing))\b/i;
const FILING_TITLE = /^(?:annual|quarterly|current|interim|half[- ]yearly)\s+report\b|^(?:form\s+)?(?:10-[kq]|20-f|40-f|8-k|6-k|def\s*14a)\b|^(?:press release|investor presentation|board meeting|outcome of board meeting|shareholding pattern|financial results)\b/i;
const LEGAL_WORDS = /\b(?:inc|incorporated|corp|corporation|co|company|ltd|limited|plc|llc|lp|nv|sa|ag|the|holdings?|group)\b\.?/gi;
const wordsOf = (x: string) => x.toLowerCase().replace(LEGAL_WORDS, " ").match(/[a-z0-9]+/g) ?? [];
/* LIVE7A-004: an encyclopedia's opening line ("is an American ...", "commonly known as"), a line that only adds to an earlier one ("We also
 * offer ...") or only says where the company is ("It is headquartered in ...") is not its own words (theme_base._ENCYCLOPEDIA, _ADDS, _WHERE). */
const ENCYCLOPEDIA = /^[^.]{0,160}?\b(?:is|was)\s+(?:an?|the)\s+(?:[\w&'-]+,?\s+){0,3}?(?:American|British|English|Scottish|Japanese|Taiwanese|(?:South\s+)?Korean|Chinese|Indian|Israeli|Dutch|German|French|Swiss|Canadian|Irish|Swedish|Finnish|Norwegian|Danish|Italian|Spanish|Belgian|Australian|Singaporean|Brazilian|Mexican|Argentine|Bermudian|Luxembourgish|Greek|Cypriot|multinational|publicly[\s-]traded)\b|^[^.]{0,80}?,\s+(?:commonly|also|formerly|better)\s+known\s+as\b/i;
const ABBR_DOT = /\b(inc|corp|co|ltd|plc|l\.p|n\.v|s\.a|bhd|pty|ltda|st)\./gi;
const ADDS = /^(?:in\s+addition\b|additionally\b|also\b|(?:we|it|they|the\s+company)\s+also\b)/i;
const WHERE = /^(?:it|we|the\s+company)\s+(?:is|are)\s+(?:headquartered|based|located|domiciled|incorporated)\b/i;
export function ownWords(text: string | null | undefined, name = ""): string {
  const t = (text ?? "").split(/\s+/).filter(Boolean).join(" ").replace(/^[\s“”"']+|[\s“”"']+$/g, "");
  if (!t || t.startsWith("From its own filings:") || FILING_TITLE.test(t) || ENCYCLOPEDIA.test(t.replace(ABBR_DOT, "$1")) || ADDS.test(t) || WHERE.test(t)) return "";
  if (name) { const have = new Set(wordsOf(name)); if (!wordsOf(t).some((w) => !have.has(w))) return ""; }
  return WORK.test(t) ? t : "";
}

/** The heading of the search box's list of themes StratLab has already mapped (LIVE6-012). It is one shared library, kept once for
 *  everyone, not this person's reading history: it never says "Already read" or "read <date>" (an account that never opened a theme was
 *  shown "Already read: Cybersecurity · US, read 11 Nov"); the date is when the stored map was last updated. */
export const LIBRARY_HEAD = "Ready to open:";
/** A theme's short name for its chip (owner, 18 Nov: "Utilities (Indian power, gas and water-linked infrastructure)" → "Utilities"):
 *  the words before a bracket or a dash that explain it; the full name stays in the chip's title. */
export function shortTheme(name: string): string {
  const s = name.replace(/\s*\([^)]*\)\s*$/, "").split(/\s+[–—-]\s+|:\s+/)[0].trim();
  return s || name;
}
export function libraryLabel(i: { name: string; region: string }, withMarket = true): string {
  const where = ({ IN: "India", US: "US" } as Record<string, string>)[i.region] ?? i.region;
  // site89 (owner, 23 Nov: "remove it all together"): no "updated" date in the chip's spoken name either, as none is shown on it (site88);
  // the theme's own page keeps its dates. LIVE11A-013: under a market's tab the market isn't said again on every chip
  return withMarket ? `${i.name} · ${where}` : i.name;
}

/** A layer's operating figures by its own companies, never by its place in the list (LIVE7A-005: the map's layers and the page's are not the
 *  same list, so the two-wheeler makers' table sat under the next layer). Rows in the layer's company order; undefined before they're read. */
export function bizFor<R extends { symbol: string }>(biz: { layers: { layer: string; rows: R[] }[] } | null | undefined, layer: { companies: { symbol: string }[] }): R[] | undefined {
  if (!biz) return undefined;
  const by = new Map<string, R>();
  for (const g of biz.layers) for (const r of g.rows) if (!by.has(r.symbol)) by.set(r.symbol, r);
  return layer.companies.map((c) => by.get(c.symbol)).filter((r): r is R => !!r);
}

/* LIVE7A-011: the SEC's industry title worded for a reader, as the company pages word it (stock_pages.plain_industry): "Radio & Tv Broadcasting &
 * Communications Equipment" as "Radio and TV broadcasting and communications equipment", without a "Services-" prefix or the catch-all "Nec".
 * A name that isn't in title case (an Indian industry's) is left as it is. */
const SIC_ACRONYMS: Record<string, string> = { tv: "TV", us: "US", hmos: "HMOs", reits: "REITs", reit: "REIT", ii: "II", iii: "III", ev: "EV" };
export function plainIndustry(text: string | null | undefined): string {
  const t = (text ?? "").trim();
  const title = t.replace(/\b([a-z])([a-z]*)/gi, (_, a: string, b: string) => a.toUpperCase() + b.toLowerCase());
  if (!t || t !== title) return t;
  const core = t.replace(/^(?:services|retail|wholesale)\s*-\s*/i, "").replace(/[,\s]*\(?\b(?:nec|not elsewhere classified)\b\)?\s*$/i, "").replace(/^[\s,-]+|[\s,-]+$/g, "") || t;
  const out = core.replace(/ & /g, " and ").split(" ").map((w) => SIC_ACRONYMS[w.toLowerCase().replace(/[(),]/g, "")] ?? w.toLowerCase()).join(" ");
  return out.slice(0, 1).toUpperCase() + out.slice(1);
}

const FUND_WORDS: Record<string, string> = { ISHARES: "iShares", INVESCO: "Invesco", VANECK: "VanEck", NIPPON: "Nippon", INDIA: "India" };
/** LIVE9A-026: a fund's name as people write it, not the exchange's capitals ("ISHARES SEMICONDUCTOR ETF" → "iShares Semiconductor ETF"):
 * a word of four letters or more in capitals in title case, short ones (ETF, SS, S&P) and those with digits kept; a name with lower case kept. */
export function fundName(name: string | null | undefined): string {
  const n = String(name ?? "");
  if (/[a-z]/.test(n)) return n;
  return n.split(/(\s+)/).map((w) => FUND_WORDS[w] ?? (/^[A-Z]{4,}$/.test(w) && w !== "SPDR" && w !== "BEES" ? w[0] + w.slice(1).toLowerCase() : w)).join("");
}

const FILER_KEEP = /^(?:LLC|LP|LLP|PLC|NV|SA|AG|USA|US|II|III|IV|VI|VII|VIII|IX|XI|XII)$/;
/** rel221: a person's or a firm's name as an SEC filing's index gives it, in one style: the filers type some in capitals ("BURKE STEPHEN B" beside
 * "Petno Douglas B"). A name with lower case in it is kept as it is. */
export function filerName(name: string | null | undefined): string {
  const n = String(name ?? "").trim();
  if (!n || /[a-z]/.test(n)) return n;
  return n.replace(/[A-Z][A-Z']*/g, (w) => (FILER_KEEP.test(w) ? w : /^MC[A-Z]{3,}$/.test(w) ? `Mc${w[2]}${w.slice(3).toLowerCase()}`
    : /^[OD]'[A-Z]{2,}$/.test(w) ? `${w.slice(0, 3)}${w.slice(3).toLowerCase()}` : w[0] + w.slice(1).toLowerCase()));
}

const MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
/** LIVE9A-026: a filing quarter as "Sep 2026", never "2026-09-30"; anything else as it is. */
export function quarterText(q: string | null | undefined): string {
  const m = /^(\d{4})-(\d{2})-\d{2}$/.exec(String(q ?? ""));
  return m ? `${MON[Number(m[2]) - 1]} ${m[1]}` : String(q ?? "–");
}

/** LIVE11A-011: a fund that tracks the whole market (a NIFTY 50, SENSEX or S&P 500 fund) is no fund of a theme: Cement offered NIFTYBEES.
 * The funds the theme's map names, without those, and how many were left out. */
const BROAD_FUND = /\b(?:nifty\s*(?:50|100|200|500|next\s*50|total\s*market)|sensex|s&p\s*500|s&p\s*bse\s*500|total\s*(?:stock\s*)?market|nasdaq[-\s]?100|russell\s*(?:1000|2000|3000)|dow\s*jones\s*industrial)(?!\s*(?:equal|value|momentum|quality|low\s*vol))\b/i;
export function themeFunds<T extends { ticker: string; name: string }>(etfs: T[]): { funds: T[]; broad: number } {
  const funds = etfs.filter((e) => !BROAD_FUND.test(`${e.name} ${e.ticker}`));
  return { funds, broad: etfs.length - funds.length };
}

/** LIVE11A-008: a company's EBITDA or net margin as the deck prints it: "n.m." when the server marks it beyond ±100% of revenue (Atomera
 * "−32423.1%" on the app beside "n.m." in the deck), else `shown`. */
export const marginCell = (row: { nm?: string[] } | null | undefined, k: "ebitda" | "net", shown: string): string => (row?.nm?.includes(k) ? "n.m." : shown);

const layerNames = (names: string[]): string => `the ${names.length === 1 ? "layer" : "layers"} ${names.length === 1 ? names[0] : `${names.slice(0, -1).join(", ")} and ${names[names.length - 1]}`}`;
/** e79 (LIVE15A-009: Fertilizers "No listed company is shown for ... Property developers: none of the companies the map named has a
 *  description that shows it does this work" beside the members table listing three there): a layer the map places companies in but none
 *  of them among those with figures is said as that, with how many it lists; only a layer nobody is placed in as having none. */
export function emptyLayerLines(layers: { layer: string; companies: unknown[]; placed?: number }[]): string[] {
  const empty = layers.filter((l) => l.companies.length === 0);
  const held = empty.filter((l) => (l.placed ?? 0) > 0), none = empty.filter((l) => !((l.placed ?? 0) > 0));
  const out = held.map((l) => `${l.layer}: ${l.placed} compan${l.placed === 1 ? "y" : "ies"} listed in it, none among the companies whose figures are worked out, so no figure of it is shown.`);
  if (none.length) out.push(`No listed company is shown for ${layerNames(none.map((l) => l.layer))}: none of the companies the map named has a description that shows it does this work.`);
  return out;
}
