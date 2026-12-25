import { useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../lib/api";
import { useApp } from "../lib/app";
import { SCOPE_OPTIONS } from "../lib/companyScope";
import { useCompanyScope } from "../lib/useCompanyScope";
import { ago, arrowOf, dayIn, fmtTime, marketTz, pct, price, safeHref } from "../lib/format";
import { eyebrowOf } from "../lib/eyebrow";
import { LIVE_ROWS, useRowQuotes } from "../lib/rowQuotes";
import { READ_UNTIL_MS, pricesNote, quoteDelayed, readRows, sessionDayOf, shownOrder } from "../lib/rowReads";
import { REGION_NAME, screenCap, useRegion, type Region } from "../lib/research";
import { RegionSwitch } from "../components/Research";
import { CalendarFilters, NO_CAL, SIZE_NAME, calCount, keepFilters, keptFilters, type CalFilters, type Facets } from "../components/CalendarFilters";
import { Info } from "../components/ui";
import { Earlier } from "../components/Earlier";
import { Card, CardHead, CheckField, DataTable, EmptyState, ErrorState, Field, PageHeader, Seg, Select, Signed, Skeleton, StockPicker, Working, type Column } from "../components/kit";
import { ReportScope } from "../components/kit/ReportFigure";
import { capAt, laterDays, movesEmpty, purposeShown, quarterLabel, reportedQuarter, whenShort } from "../lib/resultsRows";
import { usualTitle } from "../lib/usualMove";
import { resultDay } from "../lib/resultDay";

/** Today in the market's calendar (ISO), the day the "Today" chip stands for. */
const todayIn = (region: Region): string | null => dayIn(new Date(), marketTz(region));

/** The market value at the price shown beside it (capAt), with what it stands on in its title (LIVE9A-014). */
function capCell(r: ResultRow, live: number | null | undefined, fmt: (v: number) => string) {
  const cap = capAt(r.cap, r.last, live);
  if (cap == null) return <span className="k-muted">–</span>;
  const basis = live != null && r.last ? "At the price beside it" : r.last_at ? `At the close of ${resultDay(r.last_at)}` : null;
  return <span title={[r.band ? `${SIZE_NAME[r.band]} company` : null, basis].filter(Boolean).join(" · ") || undefined}>{fmt(cap)}</span>;
}

/* /research/results: the dates companies have called their board meetings to consider results (or, in the US, set for
 * their quarterly results), week by week, for your stocks or every company, narrowed by company size, sector, index, F&O and the
 * meeting's purpose, one table a day with the figures a person looks at on a results day (market value, the price now, the
 * latest quarter against a year before, what the price did over earlier results days, the move the options price in), and the
 * figures once they are filed. */

/** `currency`: a foreign filer's figure, in the currency it reports in with its dollar figure beside it (LIVE16A-005) */
interface ResultNumber { label: string; value: string; currency?: string }
/** site89b: `dates` are every earlier results day the figure stands on (newest first), `basis` how each day's move is measured */
export interface Moves { avg: number; n: number; last: number[]; dates: string[]; basis?: string }
/** `unreported` (LIVE15A-010): the latest quarter kept is older than the one this day reports and the one before it, so no growth is shown */
interface Quarter { sales: number | null; profit: number | null; of: string | null; unreported?: boolean }
export interface ResultRow {
  region: Region; symbol: string; name: string | null; date: string; when: string | null; purpose: string; url: string | null;
  mine?: boolean; out?: { at: string; title: string; url: string | null; numbers: ResultNumber[] } | null;
  cap?: number | null; band?: string | null; sector?: string | null; last?: number | null; last_at?: string | null; fo?: boolean; indices?: string[];
  q?: Quarter | null; moves?: Moves | null; mv_days?: number;
}
/** One day of a week: how many companies it has and how many of them came in this answer (DE-026). */
export interface ResultDay { date: string; count: number; shown: number }
type LaterRow = Pick<ResultRow, "symbol" | "name" | "date" | "when" | "purpose" | "url" | "mine">;
interface Filters extends CalFilters { purpose: string }
interface ResultsView {
  region: Region; scope: "mine" | "all"; today: string; updated_at: string | null; more: number; mine_count: number; alerts: boolean; note: string;
  day_rows?: number; weeks: { label: string; from: string; to: string; rows: ResultRow[]; days?: ResultDay[] }[];
  /** dates already announced past next week, nearest first (invest236): `total` may be more than the rows sent */
  later?: { total: number; rows: LaterRow[] };
  total: number; matching: number; unknown_size: number; filters: Filters; facets: Facets;
}
interface Since { date: string; pct: number }
interface MovesAnswer { moves: Moves | null; since: Since | null }
interface Implied { pct: number; strike: number; expiry: string; straddle: number }

const KEEP = "stratlab.results.filters.v1";
const MORE_ROWS = 50;                // rows a day reads on its own each time the reader nears its end
export const NO_FILTERS: Filters = { ...NO_CAL, sort: "cap", purpose: "" };
const SORT_NAME: Record<string, string> = {
  cap: "Market value, largest first", name: "Company name", move: "Usual move on a results day", sales: "Revenue growth, a year on", profit: "Profit growth, a year on",
};

/** "Sat 31 Oct · 66 companies": a day's heading says how many it has, so a long day can't end without saying so (DE-026). */
export function dayHeading(iso: string, count: number, today: string) {
  return `${resultDay(iso)}${iso === today ? " · today" : ""} · ${count.toLocaleString("en-IN")} compan${count === 1 ? "y" : "ies"}`;
}

/** "Thu 15 Oct", from an ISO date, without the browser's time zone moving it a day. */
export { resultDay };

export const filterCount = (f: Filters) => calCount(f, "cap") + (f.purpose ? 1 : 0);

/** A change as ▲4.0% or ▼5.0%, in the kit's colours: the arrow and the sign both say the direction. */
function Move({ v, bare = false }: { v: number; /** without the % (a row of them under a heading that says percent) */ bare?: boolean }) {
  const t = `${Math.abs(v).toFixed(1)}${bare ? "" : "%"}`;
  return <Signed value={v}>{`${arrowOf(v, t)}${t}`}</Signed>;
}

function Growth({ v, of }: { v: number | null | undefined; of?: string | null }) {
  return v == null ? <span className="k-muted">–</span> : <span title={of ? `${of}` : undefined}><Signed value={v}>{pct(v)}</Signed></span>;
}

export function ResultsPage() {
  const [region, setRegion] = useRegion();
  const [scope, setScope] = useCompanyScope();
  const { fail, notify } = useApp();
    const [q, setQ] = useState("");
  const [data, setData] = useState<ResultsView | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [tries, setTries] = useState(0);
  const [filters, setFilters] = useState<Filters>(() => keptFilters(KEEP, NO_FILTERS));
  // AUTO-LOAD (site87, owner: no "Show 50 more"): a day of "All companies" with more rows than the first answer holds reads its next 50 on
  // its own as the reader nears the end of that day's block (DE-026; never a 200-company day in one go: owner, 5 Nov, the page was slow)
  const [dayMore, setDayMore] = useState<Record<string, ResultRow[]>>({});
  const [dayBusy, setDayBusy] = useState("");
  const [dayEnd, setDayEnd] = useState<Record<string, boolean>>({});        // a day whose last read brought nothing new: never asked again
  // another market or another set of companies is a different list: the find-a-company text and the old list don't carry over
  const [shownFor, setShownFor] = useState(`${region}|${scope}`);
  if (shownFor !== `${region}|${scope}`) { setShownFor(`${region}|${scope}`); setQ(""); setData(null); setDayMore({}); setDayEnd({}); }
  // a sector or an index of one market is not the other's
  const [filtersFor, setFiltersFor] = useState(region);
  if (filtersFor !== region) { setFiltersFor(region); setFilters((f) => ({ ...f, sector: "", index: "", fo: false })); }
  useEffect(() => { keepFilters(KEEP, filters); }, [filters]);
  const set = (p: Partial<Filters>) => { setDayMore({}); setFilters((f) => ({ ...f, ...p })); };
  const sortName = filters.sort || "cap";

  useEffect(() => {
    let live = true;
    setError(null);
    const t = setTimeout(() => {
      setDayMore({}); setDayEnd({});
      api<ResultsView>(`/research/results?${ask()}`).then((x) => live && setData(x)).catch((e) => live && setError((e as Error).message));
    }, q ? 300 : 0);
    return () => { live = false; clearTimeout(t); };
  }, [region, scope, q, tries, filters]);   // eslint-disable-line react-hooks/exhaustive-deps
  /** The calendar's address: the filters, and one day's next rows when `day` is given. */
  function ask(day = "", dayRows = 0) {
    const qs = new URLSearchParams({ region, scope, q: scope === "all" ? q : "", day: scope === "all" ? day : "", size: filters.size.join(","),
      sector: filters.sector, index: filters.index, fo: filters.fo ? "true" : "", purpose: filters.purpose, on: filters.on, sort: sortName,
      day_rows: scope === "all" && day && dayRows ? String(dayRows) : "" });
    for (const [k, v] of [...qs]) if (v === "") qs.delete(k);
    return qs.toString();
  }
  const loadDay = (d: string, have: number) => {
    if (dayBusy) return;
    setDayBusy(d);
    api<ResultsView>(`/research/results?${ask(d, have + MORE_ROWS)}`)
      .then((x) => { const got = x.weeks.flatMap((w) => w.rows).filter((r) => r.date === d); if (got.length <= have) setDayEnd((e) => ({ ...e, [d]: true })); setDayMore((cur) => ({ ...cur, [d]: got })); })
      .catch(() => undefined).finally(() => setDayBusy(""));
  };

  // ---- what is read for the rows on the page, in the order a person sees them (LIVE4-001: the first 48 in the list's order were read, which
  // were often the folded days gone by, so today's rows and every row "Show 50 more" added sat on "Reading" for good) ----
  const shown = useMemo(() => (data ? shownOrder(data.weeks, data.today) : []), [data]);
  const symbols = useMemo(() => [...new Set(shown.map((r) => r.symbol))], [shown]);
  const quoted = useMemo(() => symbols.slice(0, LIVE_ROWS), [symbols]);
  const { quotes, quoteAt, live: isLive, reading: quotesReading, open: marketOn } = useRowQuotes(region, quoted);
  const [moves, setMoves] = useState<Record<string, MovesAnswer | null>>({});
  const [implied, setImplied] = useState<Record<string, Implied | null>>({});
  // false once the server says option prices can't be read now (the broker not connected): the column is hidden and one line says why
  const [optionsOn, setOptionsOn] = useState(true);
  const asked = useRef({ moves: new Set<string>(), implied: new Set<string>() });
  const gen = useRef(0);
  // another market starts from nothing; a longer list of the same market keeps what was read and reads only the rows that are new
  useEffect(() => {
    gen.current += 1;
    asked.current = { moves: new Set(), implied: new Set() };
    setMoves({}); setImplied({}); setOptionsOn(true);
    return () => { gen.current += 1; };
  }, [region]);

  // the two extra columns are read at the same time, a few calls at once; a company the server could not get to in time (its price source
  // busy, or the call's few seconds spent) comes back "pending" and is asked again until READ_DEADLINE_MS, when what is left shows a dash
  // (owner, 5 Nov: never a cell stuck on its loading bar); what is still pending then goes on being asked for until READ_UNTIL_MS, and
  // fills its dash when it comes (LIVE5-010: HAL's usual move stayed a dash though the server had it seconds later)
  useEffect(() => {
    if (!symbols.length) return;
    const ticket = gen.current;
    const alive = () => ticket === gen.current;
    const newMoves = symbols.filter((s) => !asked.current.moves.has(s));
    newMoves.forEach((s) => asked.current.moves.add(s));
    const merge = <T,>(set: (f: (cur: Record<string, T | null>) => Record<string, T | null>) => void) =>
      (got: Record<string, T | null>) => set((cur) => ({ ...cur, ...got }));
    // earlier moves: twelve companies a call (the server reads six price histories a call and answers the rest at once from what it keeps)
    if (newMoves.length) {
      void readRows<MovesAnswer>(newMoves, async (part) => {
        const r = await api<{ moves?: Record<string, MovesAnswer | null>; pending?: string[] }>(`/research/results/moves?region=${region}&symbols=${part.map(encodeURIComponent).join(",")}`);
        return { got: r.moves ?? {}, pending: r.pending ?? [] };
      }, merge(setMoves), { size: 12, parallel: 3, alive, untilMs: READ_UNTIL_MS });
    }
    // the move the options price in: the stocks with futures and options, eight a call, each day's stocks to that day's expiry
    if (region === "IN") {
      const byDay = new Map<string, string[]>();
      for (const r of shown) {
        if (!r.fo || asked.current.implied.has(r.symbol)) continue;
        asked.current.implied.add(r.symbol);
        byDay.set(r.date, [...(byDay.get(r.date) ?? []), r.symbol]);
      }
      for (const [day, list] of byDay) {
        void readRows<Implied>(list, async (part) => {
          const r = await api<{ implied?: Record<string, Implied | null>; pending?: string[]; available?: boolean }>(`/research/results/implied?symbols=${part.map(encodeURIComponent).join(",")}&day=${day}`);
          if (r.available === false && alive()) setOptionsOn(false);
          return { got: r.implied ?? {}, pending: r.pending ?? [] };
        }, merge(setImplied), { size: 8, parallel: 1, alive, untilMs: READ_UNTIL_MS });
      }
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [symbols.join(","), region]);

  const toggleAlerts = async () => {
    if (!data) return;
    try {
      const r = await api<{ alerts: boolean }>("/research/results/alerts", { method: "PUT", body: { on: !data.alerts } });
      setData({ ...data, alerts: r.alerts });
      notify(r.alerts ? "You'll get a message on the morning of each results day for your stocks, and when the results are filed." : "Results messages off.");
    } catch (e) { fail(e); }
  };
  const empty = data && data.weeks.every((w) => w.rows.length === 0);
  const n = filterCount(filters);
  const cur = region === "IN" ? "INR" : "USD";
  const anyFo = region === "IN" && !!data?.weeks.some((w) => w.rows.some((r) => r.fo));
  const showImplied = anyFo && optionsOn;

  // the line under the tables: the session the prices read are of, and the rows still on an older stored close (LIVE5-001: the
  // first row's stored close named the day, "Thu 5 Nov", under rows showing Fri 6 Nov's)
  const tz = marketTz(region);
  const closeDay = sessionDayOf(Object.values(quotes).map((x) => x?.at), tz) ?? shown.find((r) => r.last_at)?.last_at?.slice(0, 10) ?? null;
  const olderRows = closeDay ? [...new Map(shown.filter((r) => quotes[r.symbol]?.price == null && r.last != null && r.last_at && r.last_at.slice(0, 10) < closeDay)
    .map((r) => [r.symbol, r])).values()] : [];
  const pricesLine = pricesNote({ live: isLive, asOf: quoteAt ? fmtTime(quoteAt, { tz, zone: true }) : null, rows: symbols.length, cap: LIVE_ROWS, closeDay,
    older: olderRows.length, olderDay: olderRows.map((r) => r.last_at!.slice(0, 10)).sort()[0] ?? null, reading: quotesReading,
    open: marketOn, behind: !!quoteDelayed(quoteAt, marketOn, String) }, resultDay);

  const mvEmpty = movesEmpty(shown, moves);
  const columns: Column<ResultRow>[] = [
    // two lines a row (owner, 5 Nov: "still shit ui", rows stacked company, name, purpose and filing link four lines high): the symbol and
    // its tags with the name beside it, then the meeting and a small link to the filing; a long line ends in "…" with the whole of it on hover
    { key: "co", header: "Company", rowHeader: true, cell: (r) => {
      const purpose = purposeShown(r.region, r.purpose);
      const numbers = r.out?.numbers.length ? ` · ${r.out.numbers.map((x) => `${x.label} ${x.value}`).join(" · ")} (as stated${r.out.numbers.some((x) => x.currency) ? "; dollars at today's rate" : ""})` : "";
      const plain = !r.out && !r.when && /^financial results$/i.test(r.purpose.trim());
      return (
        <span className="res-co">
          <span className="res-sym">
            <Link className="link" to={`/research/${r.region}/${encodeURIComponent(r.symbol)}`}><b>{r.symbol}</b></Link>
            {scope === "all" && r.mine && <span className="k-note k-muted">Yours</span>}
            {r.fo && <span className="k-note k-muted">F&amp;O</span>}
            {/* when it reports, in its own place: the line under it ends in "…" when long, and the timing was cut there (LIVE9A-014) */}
            {r.when && <span className="k-note k-muted" data-testid="res-when">{whenShort(r.when)}</span>}
          </span>
          {/* LIVE5-002: the name starts the second line (beside the symbol and its tags it was cut to 1-3 letters at 1280); a plain results
              meeting leaves the line to it, any other meeting follows it */}
          <span className="k-note k-muted res-sub" title={[r.name, r.when ? whenShort(r.when) : null, r.out ? `${r.purpose} · Filed ${resultDay(r.out.at)}: ${r.out.title}${numbers}` : r.purpose].filter(Boolean).join(" · ")}>
            {r.name && <span className="res-name">{r.name}</span>}
            <span className={`res-purpose${plain ? " res-plain" : ""}`}>
              {purpose}
              {r.out && <> · {r.out.url
                ? <a className="link res-filed" href={safeHref(r.out.url)} target="_blank" rel="noopener noreferrer">Filed {resultDay(r.out.at)} ↗</a>
                : `Filed ${resultDay(r.out.at)}`}{numbers}</>}
            </span>
          </span>
        </span>);
    } },
    // LIVE4-010: short headers that stay on one line at 1440 (the (i) says the rest); on a phone each company is two short lines (the table's
    // `compact`): the symbol with the price and the day's move at its right, then the usual move and what the options imply; market value,
    // revenue and profit stay on the desktop table and the company page (a fifth figure ran the line onto a third)
    { key: "cap", header: "Market value", numeric: true, phone: false, narrow: false, cell: (r) => capCell(r, quotes[r.symbol]?.price, (v) => screenCap(v, r.region)) },
    { key: "px", header: "Price", numeric: true, brief: true, csvHeader: "Price now", cell: (r) => {
      const x = quotes[r.symbol];
      // LIVE9A-028: an Indian share is priced to the paisa ("₹0.7800" had four places under ₹1)
      if (x?.price != null) {
        // LIVE14A-001: a price the source stopped updating while the market trades carries its time on the row ("as of 10:52 ET")
        const late = quoteDelayed(x.at, marketOn, (t) => fmtTime(t, { tz: marketTz(region), zone: true }));
        return <span className={late ? "res-px" : undefined} title={x.at ? `Read ${fmtTime(x.at, { tz: marketTz(region), zone: true })}` : undefined}>{price(x.price, cur, region === "IN" ? 2 : undefined)}
          {late && <span className="k-note k-muted res-px-at" data-testid="res-px-at">{late}</span>}</span>;
      }
      return r.last == null ? <span className="k-muted">–</span> : <span className="k-muted" title={r.last_at ? `Last close, ${resultDay(r.last_at)}` : "Last close"}>{price(r.last, cur, region === "IN" ? 2 : undefined)}</span>;
    } },
    { key: "day", header: "Day", numeric: true, brief: true, cell: (r) => {
      const x = quotes[r.symbol];
      return x?.change_pct == null ? <span className="k-muted">–</span> : <Signed value={x.change_pct}>{pct(x.change_pct, 2)}</Signed>;
    } },
    // LIVE5-002: revenue and profit growth share one column, a line each (two columns of one figure each pushed "Options imply" off a 1280 screen);
    // the CSV keeps them apart
    { key: "q", header: "Quarter", cardLabel: "Latest quarter", phone: false, tight: false, csv: null, info: "Year on year (YoY): the latest reported quarter's revenue and net profit against the same quarter a year before, from the company's results as the app keeps them. Hover a figure for the quarters compared. A quarter that came after a loss has no profit growth figure.", cell: (r) => (
      // LIVE20A-006: a company that filed today with only an older quarter kept: not "Not reported" beside its filed figures (Frontline)
      r.q?.unreported && r.out ? <span className="k-muted" data-testid="res-q-unread" title={`Filed ${resultDay(r.out.at)}; its figures are beside its name. The growth against a year before is worked out once the quarter's accounts are read${r.q.of ? ` (the latest kept is ${r.q.of.replace(/ vs .*/, "")})` : ""}.`}>Not read yet</span> :
      r.q?.unreported ? <span className="k-muted" data-testid="res-q-unreported" title={r.q.of ? `The latest quarter kept is ${r.q.of.replace(/ vs .*/, "")}` : undefined}>Not reported</span> :
      <span className="res-q"><span><span className="k-muted">Rev </span><Growth v={r.q?.sales} of={r.q?.of} /></span><span><span className="k-muted">Profit </span><Growth v={r.q?.profit} of={r.q?.of} /></span>
        {/* LIVE14A-009: the quarter before the one this day reports says so (PANW's figures to Jul 2026 on its 18 Nov row) */}
        {(() => { const l = r.q ? quarterLabel(r.q.of, r.date, { reported: reportedQuarter(r.purpose), filedAt: r.out?.at }) : null; const p = l?.prior ? l.text.replace(/^previous quarter, to /, "") : null; return p && <span className="k-note k-muted" data-testid="res-q-prior">previous quarter, to {p}</span>; })()}
        {/* LIVE19A-011: a row of the quarter this day reports says which quarter too (BJ's figures stood unlabelled) */}
        {(() => { const l = r.q && (r.q.sales != null || r.q.profit != null) ? quarterLabel(r.q.of, r.date, { reported: reportedQuarter(r.purpose), filedAt: r.out?.at }) : null; return l && !l.prior && <span className="k-note k-muted" data-testid="res-q-of">{l.text}</span>; })()}</span>) },
    { key: "rev", header: "Revenue", csvHeader: "Revenue YoY", csvOnly: true, cell: (r) => <Growth v={r.q?.sales} of={r.q?.of} />, csv: (r) => r.q?.sales ?? null },
    { key: "pat", header: "Profit", csvHeader: "Profit YoY", csvOnly: true, cell: (r) => <Growth v={r.q?.profit} of={r.q?.of} />, csv: (r) => r.q?.profit ?? null },
    // LIVE10A-020: no row with a past results-day move once every row's read is back (US: "–" on every row): no column for it
    ...(mvEmpty ? [] : [{ key: "mv", header: "Usual move", cardLabel: "Usual move", csvHeader: "Past results-day moves", wrap: true, info: "Past results-day moves: the change in the close from the session before a results day to the session after it, for this company's earlier results days the app has kept (up to six, at least two; the results this row is for are left out, and two dates of one results count once), from its daily prices. The figure is their average size, with how many results days it stands on; the arrows under it are the latest four, newest first, in percent.", cell: (r) => {
      const a = moves[r.symbol], m = a?.moves ?? r.moves;
      const since = a?.since;
      if (!m && !since) return a === undefined ? <Working inline label="Reading earlier results days" /> : <span className="k-muted">–</span>;
      return (
        <span className="res-mv">
          <span className="res-mv-top">
            {/* site89b: the figure says what it stands on: how many earlier results days, and (on hover) which ones and how each is measured */}
            {m ? <b title={usualTitle(m)}>±{m.avg.toFixed(1)}%</b> : <span className="k-muted">–</span>}
            {m && <span className="k-note k-muted" data-testid="res-mv-n">{m.n} results day{m.n === 1 ? "" : "s"}</span>}
            {since && <span className="k-note k-muted" title={`Since the results of ${resultDay(since.date)}, close to latest close`}>since {resultDay(since.date)} <Move v={since.pct} /></span>}
          </span>
          {/* LIVE9A-028: a space between the latest moves, so two flat ones never read as "0.00.0" */}
          {m && <span className="k-note res-moves k-tight-hide" title="The latest four, newest first, in %">{m.last.map((v, i) => <span key={i}>{i > 0 ? " " : ""}<Move v={v} bare /></span>)}</span>}
        </span>);
    } } as Column<ResultRow>]),
    ...(showImplied ? [{ key: "im", header: "Implied", cardLabel: "Implied", csvHeader: "Options imply", numeric: true, info: "For stocks with futures and options: the price of the at-the-money call and put together, as a share of the stock's price, for the first expiry on or after the results day. Read from the broker's option prices while it is connected.", cell: (r: ResultRow) => {
      // R15 #11 (owner, 7 Nov: "there is still no implied vols"): implied moves exist only for F&O stocks, so a row that has none says why
      if (!r.fo) return <span className="k-muted" title="Implied moves are read from futures and options; this stock has none">Not F&O</span>;
      const i = implied[r.symbol];
      if (i === undefined) return <Working inline label="Reading the option prices" />;
      return i ? <span title={`At the ${i.strike.toLocaleString("en-IN")} strike, to the ${resultDay(i.expiry)} expiry`}>±{i.pct.toFixed(1)}%</span> : <span className="k-muted" title="No option prices for it now">–</span>;
    } } as Column<ResultRow>] : []),
  ];

  // "Usual move" is the page's (movesEmpty over every row shown, LIVE14A-009); "Implied" stays a day's own, only on a day with an F&O stock
  // (R15 #11). It is the last column, so a day without it keeps the first five columns' fixed widths and the tables still line up
  const pageColumns = columns;

  return (
    <div className="k-page">
      <PageHeader eyebrow={eyebrowOf("/research/results")} title="Results this week and next"
        lede={region === "IN" ? "Board meetings companies have called to consider their financial results, from their filings with the exchange."
          : "The dates US companies have set for their quarterly results, and the earnings release once it's filed."}
        asOf={data?.updated_at} asOfPending={!data && !error} asOfLabel="Updated" asOfTz={marketTz(region)} />
      <div className="k-toolbar">
        <RegionSwitch region={region} setRegion={setRegion} />
        <Seg label="Which companies" value={scope} onChange={setScope} options={SCOPE_OPTIONS} />
      </div>
      {(scope === "all" || data) && (
        <CalendarFilters region={region} facets={data?.facets ?? null} filters={filters} set={set} firstSort="cap" sorts={mvEmpty && filters.sort !== "move" ? Object.fromEntries(Object.entries(SORT_NAME).filter(([k]) => k !== "move")) : SORT_NAME} active={n}
          total={data?.total ?? null} matching={data?.matching ?? null} unknownSize={data?.unknown_size ?? 0} onClear={() => set(NO_FILTERS)} testId="results-count"
          days={[{ value: "", label: "Every day" }, { value: "today", label: "Today" }, { value: "tomorrow", label: "Tomorrow" },
            // today is the "Today" chip above, not again by its date (LIVE8A-025: "Today" and "Sat 14 Nov" both)
            // one chip per later day with companies on it: no day gone by, no "Tomorrow" again by its date, no empty holiday (LIVE9A-014)
            ...laterDays((data?.weeks ?? []).flatMap((w) => w.days ?? []), todayIn(region), region).map((d) => ({ value: d, label: resultDay(d) }))]}
          search={<>
            {scope === "all" && (
              <Field key={region} label="Find a company">
                {(id) => <StockPicker id={id} market={region} onText={setQ} onPick={(s) => setQ(s)} placeholder={region === "IN" ? "Like TCS or Infosys" : "Like AAPL or Apple"} />}
              </Field>
            )}
            {data && (
              <CheckField checked={data.alerts} onChange={toggleAlerts}
                label={<>Message me on the morning of a results day for my stocks, and when the results are filed
                  <Info>Sent by phone notification or Telegram, whichever you set up in Settings. If you get the My Stocks newsletter, it lists the week's results dates too.</Info></>} />
            )}
          </>}>
          <Field label="Meeting">
            {(id) => <Select id={id} value={filters.purpose || "any"} onChange={(v) => set({ purpose: v === "any" ? "" : v })}
              options={[{ value: "any", label: "All meetings" }, { value: "results", label: "Results only" }, { value: "more", label: "With other business" }]} />}
          </Field>
        </CalendarFilters>
      )}
      {error && <ErrorState title="The results calendar couldn't be opened" action={{ label: "Try again", onClick: () => setTries((x) => x + 1) }}>{error}</ErrorState>}
      {!data && !error && <Card><Skeleton label="Opening the results calendar" lines={4} /></Card>}
      {data && empty && (
        <Card>
          <EmptyState title={n ? "No company matches these filters" : scope === "mine" ? (data.mine_count ? "None of your stocks has a results date in these two weeks" : "No stocks to show results dates for yet") : "No results dates found"}
            action={n ? { label: "Clear filters", onClick: () => set(NO_FILTERS) } : scope === "mine" ? { label: "See all companies", onClick: () => setScope("all") } : undefined}>
            {n ? `${data.total.toLocaleString("en-IN")} ${data.total === 1 ? "company has" : "companies have"} a results date in these two weeks; none meets every filter.`
              : scope === "mine"
              ? (data.mine_count ? `${data.later?.rows.length ? "Later dates already announced are listed below." : "None has announced a later date either."}` : `You have no ${REGION_NAME[region]} stocks yet: they come from your watchlist, notebooks and paper sessions.`)
              : q ? "No company by that name has a results date in these two weeks." : "No results dates announced for these two weeks yet."}
          </EmptyState>
        </Card>
      )}
      {/* one table a day, each week under its heading, the weeks one above the other (a table of this width has no room beside another card, which
          is also what left a short week as a tall empty card beside a full one: ui-lint R1, 29 Oct); the days gone by this week fold away */}
      {data && !empty && data.weeks.map((w) => {
        const days = [...new Set(w.rows.map((r) => r.date))];
        const ahead = days.filter((d) => d >= data.today), past = days.filter((d) => d < data.today);
        const about = (d: string) => w.days?.find((x) => x.date === d);
        const day = (d: string) => {
          const on = dayMore[d] ?? w.rows.filter((r) => r.date === d);
          const info = about(d) ?? { date: d, count: on.length, shown: on.length };
          const total = dayEnd[d] ? on.length : Math.max(info.count, on.length);
          return (
            <div key={d} className="inv-day res-days" data-testid="results-day">
              <span className="k-eyebrow">{dayHeading(d, info.count, data.today)}</span>
              <ReportScope section={`Results on ${resultDay(d)}`} source="Results filed with the exchange and the day's prices">
              {/* LIVE19A-011: one column set for every day's table, fixed widths (styles-invest .res-days), so the stacked tables line up: each
                  day's own set and widths put Market value at x 780, 870 and 755 on three days. "Usual move" is the page's (movesEmpty over every
                  row shown, LIVE14A-009's rule for a column of one value); "Implied" only on a day with an F&O stock (R15 #11), the last column */}
              <DataTable csv={`results ${d}`} label={`Results on ${resultDay(d)}`} rows={on} rowKey={(r) => `${r.symbol}-${r.date}`}
                columns={pageColumns.filter((c) => c.key !== "im" || on.some((r) => r.fo))} stack compact
                more={total > on.length || dayMore[d] ? { total, load: () => loadDay(d, on.length), busy: dayBusy === d, noun: `on ${resultDay(d)}` } : undefined} />
              </ReportScope>
            </div>
          );
        };
        return (
          <Card key={w.label}>
            <CardHead title={w.label} actions={<span className="k-note">{resultDay(w.from)} to {resultDay(w.to)}</span>} />
            {days.length === 0 ? <span className="k-small k-muted">{n ? "No company that meets the filters this week." : "Nothing announced for this week yet."}</span>
              : ahead.length ? ahead.map(day) : <span className="k-small k-muted">Nothing left this week.</span>}
            <Earlier label="Earlier this week" count={w.rows.filter((r) => r.date < data.today).length} className="in-card">
              {past.map(day)}
            </Earlier>
          </Card>
        );
      })}
      {data?.later && data.later.rows.length > 0 && (
        <Card>
          <CardHead title="Announced for later" actions={<span className="k-note">after {resultDay(data.weeks[data.weeks.length - 1]?.to ?? data.today)}</span>} />
          <DataTable label="Results dates announced for later" csv="results-later" rows={data.later.rows} rowKey={(r) => `${r.symbol}-${r.date}`} columns={[
            { key: "d", header: "Date", cell: (r) => resultDay(r.date), csv: (r) => r.date },
            { key: "co", header: "Company", rowHeader: true, cell: (r) => <Link className="link" to={`/research/${region}/${encodeURIComponent(r.symbol)}`}>{r.name ?? r.symbol}</Link>, csv: (r) => r.name ?? r.symbol },
            { key: "for", header: "For", cell: (r) => r.purpose, csv: (r) => r.purpose },
          ] as Column<LaterRow>[]} />
          {data.later.total > data.later.rows.length && <p className="k-note">The nearest {data.later.rows.length} of {data.later.total.toLocaleString("en-IN")}. Find a company by name to see its date.</p>}
        </Card>
      )}
      {data && !empty && (
        <p className="k-note" data-testid="results-prices">
          {pricesLine}
          {" "}Past results-day moves are from the app's own daily prices{showImplied ? `; "Options imply" is the at-the-money straddle over the price` : ""}.
          {anyFo && !optionsOn ? " Option prices can't be read right now, so the move they imply is not shown." : ""} Facts, not a forecast.
        </p>
      )}
      {data && data.more > 0 && <p className="k-note">Each day shows its first {data.day_rows ?? 25} companies, yours first; {data.more.toLocaleString("en-IN")} more load on their own as you scroll each day's list, or find a company by name.</p>}
      {data && <p className="k-note inv-text">{data.note}{data.updated_at ? ` Updated ${ago(data.updated_at)}.` : ""}</p>}
    </div>
  );
}
