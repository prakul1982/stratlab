import { waitingLine } from "../lib/bizUpdates";
import { useEffect, useMemo, useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { api, ApiError } from "../lib/api";
import { eyebrowOf } from "../lib/eyebrow";
import { safeHref } from "../lib/format";
import { bizChange, filedOn, periodName, type Exchange } from "../components/BizUpdates";
import { bizValueOne, foldEmptyMonths, monthsBefore } from "../lib/biz";
import { TYPED, useViewState } from "../lib/viewState";
import { grewOf, KIND_OF, monthsOf, orderRows, periodsOf, rowAt, SPANS, UPDATE_ORDERS, UPDATES_VIEW } from "../lib/updatesView";
import { Behind, CalmHead, FilterBar, FindBox, Key, filterChips, parseCustom, Pick, PictureWait, UpdatesPicture, ViewControls } from "../components/viz";
import { Card, DataTable, EmptyState, ErrorState, PageHeader, PlanNote, Seg, Spark, usePhone, type Column } from "../components/kit";
import { LockedPreview } from "../components/LockedPreview";
import { useApp } from "../lib/app";
import "../components/invest/invest.css";

/* Business updates: the latest monthly or quarterly headline figure each company filed (NSE and BSE filings), with the change
 * on the previous period and on the year. The picture leads (Release 241): a small chart a company, a bar a month it filed, for
 * one kind of update or for your own stocks. Under it, closed until opened: every company's latest figure, the same companies
 * month by month, your holdings and watchlist, and how the figures are made. Each company's total is its own, defined its own
 * way. Every figure links to the filing it was read from. */

interface SectorRow {
  symbol: string; name: string; metric: string | null; unit: string | null; span: "month" | "quarter" | null; period: string | null; value: number | null;
  change_prev: number | null; change_year: number | null; step: "month" | "quarter" | null; filed: string | null; url: string | null;
  page: number | null; exchange: Exchange | null; reads: number; read_ok: number;
  /** the headline figure by period, oldest first (up to 24 months) */ points?: { period: string; value: number }[];
  /** "read", "none_filed" (its filings were looked through: no update among them), "reading" or "unchecked" */ status?: string;
}
interface Total { period: string; unit: string; value: number; companies: number; of: number; names: string[]; year_ago: number | null; change_year: number | null }
interface CompareCell { value: number; year_change: number | null; year_ago: number | null; url: string; page: number | null; exchange: Exchange | null; filed: string }
interface CompareColumn { symbol: string; name: string; metric: string | null; unit: string | null; step: "month" | "quarter" | null; points: Record<string, CompareCell> }
interface Compare { periods: string[]; companies: CompareColumn[]; without: string[]; note: string }
interface Sector { sector: string; label: string; rows: SectorRow[]; sectors: { id: string; label: string }[]; note: string; compare: Compare; total?: Total | null; months?: number }
interface MineRow extends SectorRow { kind: "holding" | "watchlist" }
interface Mine { rows: MineRow[]; without: { symbol: string; name: string; kind: "holding" | "watchlist"; status?: string }[]; note: string }

const kindName = (k: "holding" | "watchlist") => (k === "holding" ? "Holding" : "Watchlist");
/** A latest figure this many months behind today is an old one, said beside it: a monthly update is filed within weeks, a quarterly one
 *  within about three months of its quarter. */
const OLD_MONTHLY = 3, OLD_QUARTERLY = 6;

/** How many months old a latest figure is, when that is older than such an update should be; 0 otherwise. */
const oldBy = (r: { period: string | null; span: string | null }) => { const n = r.period ? monthsBefore(r.period) : 0; return n > (r.span === "quarter" ? OLD_QUARTERLY : OLD_MONTHLY) ? n : 0; };

/** The company, its figure and the period it is for, the changes, and the filing it came from: the same columns in My stocks and in a sector. */
function figureColumns(months: number, extra?: Column<SectorRow>, picked = false): Column<SectorRow>[] {
  const cols: Column<SectorRow>[] = [
    { key: "c", header: "Company", rowHeader: true, wrap: true, sortable: true, sortValue: (r) => r.name, cell: (r) => <><Link className="link" to={`/research/IN/${encodeURIComponent(r.symbol)}#business-updates`}><b>{r.name}</b></Link><span className="k-sub-line">{r.metric}</span></> },
    // one unit per kind down the column (rupees in crore), and a figure well behind the others says how old it is (LIVE9B-007: Q4 FY25 and
    // Dec 2024 figures listed as "latest" beside Oct 2026 ones, with nothing to say so)
    { key: "v", header: picked ? "Figure" : "Latest figure", numeric: true, sortable: true, sortValue: (r) => r.value, cell: (r) => {
      const old = picked ? 0 : oldBy(r), stale = old > 0;
      return <span className={stale ? "biz-old" : undefined} data-old={stale ? "" : undefined}>{bizValueOne(r.value, r.unit)}<span className="k-sub-line">{r.period ? periodName(r.period, r.span ?? "month") : ""}{stale ? ` · ${old} months old` : ""}</span></span>;
    } },
    { key: "p", header: "On the previous", numeric: true, sortable: true, sortValue: (r) => r.change_prev, cell: (r) => bizChange(r.change_prev, r.unit) },
    { key: "y", header: "On the year", numeric: true, sortable: true, sortValue: (r) => r.change_year, cell: (r) => bizChange(r.change_year, r.unit) },
    { key: "h", header: "History", cardLabel: "History", cell: (r) => {
      const pts = (r.points ?? []).slice(-months);
      return pts.length < 2 ? <span className="k-muted">Too few months</span>
        : <span className="biz-spark"><Spark values={pts.map((x) => x.value)} tone="neutral" height={28} label={`${r.name}, ${r.metric ?? "figure"}, ${pts.length} ${r.span === "quarter" ? "quarters" : "months"} to ${periodName(pts[pts.length - 1].period, r.span ?? "month")}`} /></span>;
    } },
    { key: "f", header: "Filing", sortable: true, sortValue: (r) => r.filed, cell: (r) => (r.url ? <a className="link" href={safeHref(r.url)} target="_blank" rel="noopener noreferrer">{filedOn(r.filed)}{r.exchange ? ` · ${r.exchange}` : ""}{r.page ? `, p. ${r.page}` : ""} ↗</a> : "–") },
  ];
  if (extra) cols.splice(1, 0, extra);
  return cols;
}

/** The last day of a month ("2026-11"). */
const lastOf = (p: string) => { const [y, m] = p.split("-").map(Number); return new Date(Date.UTC(y, m, 0)).toISOString().slice(0, 10); };
const GREW = [{ value: "", label: "Any" }, { value: "up", label: "Grew" }, { value: "down", label: "Fell" }];
const ABOUT = "Monthly and quarterly figures companies file with the exchanges (NSE and BSE): automakers' sales, banks' and lenders' deposits and advances, port and airport traffic, power capacity, metals and mining output, and retailers' quarterly updates. Read into numbers, each linked to its filing. Facts, not advice.";

export function BizUpdatesPage() {
  const { view: f, set, reset } = useViewState("updates", UPDATES_VIEW, { span: [...SPANS.map((o) => o.value), TYPED], year: ["", "up", "down"], whose: ["", "mine"], order: UPDATE_ORDERS.map((o) => o.value) }, ["q"]);
  const phone = usePhone();
  const [d, setD] = useState<Sector | null>(null);
  const [mine, setMine] = useState<Mine | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [locked, setLocked] = useState(false);
  const [tries, setTries] = useState(0);
  const months = monthsOf(f.span), sector = f.sector, own = f.whose === "mine";
  // the plan says it's locked: nothing is asked of the server that it would refuse (DP1-019: 402s in the console)
  const { me } = useApp();
  const off = me?.plan_info.features?.biz_updates === false;

  useEffect(() => {
    if (off || !me) return;       // not before the plan is known (LIVE1A-043)
    let live = true;
    api<Mine>("/invest/business-updates/mine").then((x) => live && setMine(x)).catch(() => live && setMine(null));
    return () => { live = false; };
  }, [tries, off, !!me]);
  useEffect(() => {
    if (off) { setLocked(true); return; }
    if (!me) return;
    let live = true;
    setD(null); setError(null); setLocked(false);
    api<Sector>(`/invest/business-updates?sector=${encodeURIComponent(sector)}`)
      .then((x) => live && setD(x))
      .catch((e) => { if (!live) return; if ((e as ApiError).status === 402) setLocked(true); else setError((e as Error).message); });
    return () => { live = false; };
  }, [sector, tries, off, !!me]);

  // every company of the list (or of yours) that has a figure, at the month chosen, narrowed by the filters: the picture and the table alike
  const all: SectorRow[] = useMemo(() => ((own ? mine?.rows : d?.rows) ?? []).filter((r) => r.value != null), [own, mine, d]);
  const periods = useMemo(() => periodsOf(all), [all]);
  const month = periods.includes(f.month) || parseCustom(f.month)?.kind === "dates" ? f.month : "";
  const dated = useMemo(() => all.flatMap((r) => rowAt(r, month, d?.compare.companies.find((c) => c.symbol === r.symbol)?.points) ?? []), [all, month, d]);
  const shown = useMemo(() => {
    const t = f.q.trim().toLowerCase();
    return orderRows(dated.filter((r) => (!t || r.name.toLowerCase().includes(t) || r.symbol.toLowerCase().includes(t)) && (!f.year || (r.change_year != null && (f.year === "up" ? r.change_year > 0 : r.change_year < 0)))), f.order);
  }, [dated, f.q, f.year, f.order]);
  const waiting = (d?.rows ?? []).filter((r) => r.value == null && r.status !== "none_filed");
  const none = (d?.rows ?? []).filter((r) => r.value == null && r.status === "none_filed");
  const choices = (d?.sectors ?? []).map((s) => ({ value: s.id, label: s.label.split(":")[0] }));      // "Retail", with what they file in the line over the picture
  if (!choices.some((c) => c.value === sector)) choices.push({ value: sector, label: d?.label.split(":")[0] ?? "Reading…" });

  const page = (title: string, rest: ReactNode, actions?: ReactNode) => (
    <div className="k-page biz-page">
      <CalmHead eyebrow={eyebrowOf("/invest/business-updates")} title={title} label="Business updates" info={ABOUT} infoLabel="What these figures are">{actions}</CalmHead>
      {rest}
    </div>
  );
  if (locked) return (
    <div className="k-page biz-page">
      <PageHeader eyebrow={eyebrowOf("/invest/business-updates")} title="Business updates" lede={ABOUT} />
      <PlanNote>The sector view of business updates is on the Basic plan. Each company page lists its own update filings for everyone.</PlanNote>
      <LockedPreview title="Business updates" actions={false} points={[
        "Each sector's monthly and quarterly figures side by side: automakers' sales, banks' deposits and advances, port and airport traffic, power capacity and generation, metals and mining, and retail.",
        "Every company's change on the month and on the year, each figure linked to the filing it was read from.",
        "My stocks: your holdings and watchlist first, with the latest update each has filed.",
        "A message when a new update is read for a stock you hold or watch.",
      ]} />
    </div>
  );
  if (error) return page("Business updates", <ErrorState title="The business updates couldn't be read" action={{ label: "Try again", onClick: () => setTries((n) => n + 1) }}>{error}</ErrorState>);

  const span = all[0]?.span ?? "month", quarterly = span === "quarter", unit = quarterly ? "quarter" : "month";
  const kind = own ? "of your stocks" : KIND_OF[sector] ?? "companies", { grew, of } = grewOf(shown);
  const onDates = new Set(shown.map((r) => r.period)), one = onDates.size === 1 ? shown[0].period : null;
  const monthly = [{ value: "", label: "Latest" }, ...periods.map((p) => ({ value: p, label: periodName(p, span) }))];
  const headline = !d ? "Business updates" : of ? `${grew} of ${of} ${kind} grew on the year` : `${shown.length} ${kind} with a figure on file`;
  const total = !own && !changed0(f) && d?.total && (!month || month === d.total.period) ? d.total : null;
  const mixed = new Set((mine?.rows ?? []).map((r) => r.kind)).size > 1;
  const from: Column<SectorRow> | undefined = mixed ? { key: "k", header: "From", cell: (r) => kindName((r as MineRow).kind) } : undefined;
  const sectorCols: Column<SectorRow>[] = [...figureColumns(months, own ? from : undefined, !!month), ...(own ? [] : [{ key: "r", header: "Filings read", numeric: true, info: "How many of this company's update filings were read into figures that could be checked against the document.", cell: (r: SectorRow) => `${r.read_ok} of ${r.reads}` }])];
  const listName = own ? "My stocks' business updates" : d?.label ?? "Business updates";

  return page(headline, (
    <>
      <FilterBar onReset={reset} chips={filterChips([{ label: "Find a company", value: f.q, onRemove: () => set({ q: "" }) },
        !own && { label: "Kind", value: sector, fallback: "autos", options: choices, onRemove: () => set({ sector: "autos", month: "" }) },
        { label: quarterly ? "Quarter" : "Month", value: month, options: monthly, onRemove: () => set({ month: "" }) },
        { label: "Charts", value: f.span, fallback: "24", options: SPANS, unit: "months", onRemove: () => set({ span: "24" }) }, { label: "On the year", value: f.year, options: GREW, onRemove: () => set({ year: "" }) }])}>
        <FindBox label="Find a company" value={f.q} onChange={(q) => set({ q })} />
        {!own && <Pick label="Kind" value={sector} fallback="autos" onChange={(v) => set({ sector: v, month: "", q: "" })} options={choices} testId="biz-kind" />}
        <Pick label={quarterly ? "Quarter" : "Month"} value={month} fallback="" onChange={(v) => set({ month: v })} testId="biz-month" options={monthly} custom={periods.length ? { kind: "dates", min: `${periods[periods.length - 1]}-01`, max: lastOf(periods[0]) } : undefined} />
        <Pick label="On the year" value={f.year} fallback="" onChange={(v) => set({ year: v })} options={GREW} />
      </FilterBar>
      {!d || (own && !mine) ? <Card className="viz-card"><PictureWait high={phone ? 900 : 640} label="Reading the business updates" /></Card> : (
        <>
          <Card className="viz-card inv-board" label={listName} testId="biz-picture">
            <div className="viz-part">
              <header className="viz-headline">
                <h2>{listName.split(":")[0]}{one ? `, ${periodName(one, span)}` : ""}</h2>
                {shown.length > 0 && <span className="k-note">{one ? "" : `each one's latest ${unit}${month ? " in those days" : ""}, `}against the same {unit} a year earlier</span>}
                <ViewControls label="How the companies are drawn"><Pick label="Order" value={f.order} fallback="year" onChange={(v) => set({ order: v })} options={UPDATE_ORDERS} />
                  <Pick label="Charts" value={f.span} fallback="24" onChange={(v) => set({ span: v })} options={SPANS} custom={{ kind: "number", unit: "months", min: 2, max: d?.months ?? 24, step: 1 }} /></ViewControls>
              </header>
              {listName.includes(":") && <p className="k-note">{listName.split(":").slice(1).join(":").trim().replace(/^./, (c) => c.toUpperCase())}.</p>}
            {shown.length ? <UpdatesPicture rows={shown} months={months} old={(r) => (month ? null : oldBy(r) ? `${oldBy(r)} months old` : null)}
              together={total ? <><h3>Together</h3><strong>{bizValueOne(total.value, total.unit)}</strong><p>{total.change_year == null ? "" : `${bizChange(total.change_year, total.unit)} on the year. `}The {total.companies} that count in {total.unit} for {periodName(total.period, span)}.</p></> : undefined} />
              : own && !mine?.rows.length ? (
                <EmptyState title="None of your stocks has a figure read yet">{mine?.without.length ? `${waitingLine(mine.without.length)} ` : ""}Add Indian stocks to <Link className="link" to="/holdings">My Holdings</Link> or your <Link className="link" to="/research/watchlist">watchlist</Link>, and their updates show here.</EmptyState>
              ) : <EmptyState title={all.length ? "No company matches these filters" : "Nothing read into numbers yet"}>{all.length ? "Remove a filter above to see the others." : "No update in this list has been read into numbers yet. They are read each evening after they're filed."}</EmptyState>}
              {shown.length > 0 && <Key items={[{ tone: "up", shape: "bar", text: `The ${unit} shown, up on the year` }, { tone: "down", shape: "bar", text: "Down on the year" }, { tone: "ink", shape: "bar", text: `The same ${unit} a year earlier` }]}>A gap: no figure on file</Key>}
            </div>
          </Card>
          <Behind page="updates" rows={[
            shown.length > 0 && { id: "latest", name: month ? one ? `Every figure for ${periodName(one, span)}` : "Every figure in those months" : "Every company's latest figure", count: shown.length, what: `the change on the previous ${unit} and on the year, its filing`,
              csv: { name: `business updates ${listName}`, label: listName, columns: sectorCols, rows: shown }, body: () => (
                <>
                  {/* stack: on a phone each company is a card with every figure labelled, not a table cut to its first column (DF-014) */}
                  <DataTable stack label={listName} rows={shown} rowKey={(r) => r.symbol} rowAttrs={(r) => ({ "data-company": r.symbol })} columns={sectorCols}
                    foot={total ? { c: `Total of ${total.companies} companies`, v: <>{bizValueOne(total.value, total.unit)}<span className="k-sub-line">{periodName(total.period, span)}</span></>, p: "", y: bizChange(total.change_year, total.unit), h: "", f: "", r: "" } : undefined} />
                  {total && <p className="k-note" data-testid="biz-total">Total: the {total.companies} {total.companies === 1 ? "company" : "companies"} here with a figure in {total.unit} for {periodName(total.period, span)} added together{total.of > total.companies ? ` (${total.of - total.companies} others use another unit or period)` : ""}; each is the company's own total, so their definitions differ.{total.change_year == null ? " No change on the year: not every one of them has its year-ago figure." : ""}</p>}
                </>) },
            { id: "months", icon: "calendar", tint: "blue", testId: "biz-compare", name: "Month by month", count: d.compare.companies.length ? d.compare.periods.length : 0, what: `${d.label}, every company side by side, each figure linked to its filing`,
              csv: { name: `business updates ${d.label} month by month`, label: `${d.label}, month by month`, columns: monthColumns(d.compare), rows: d.compare.companies.length ? d.compare.periods : [] }, body: () => <Compare c={d.compare} label={d.label} /> },
            mine && !own && { id: "mine", icon: "people", tint: "green", testId: "biz-mine", name: "My stocks", count: mine.rows.length, what: "your holdings first, then your watchlist, whatever kind of update they file",
              csv: { name: "business updates my stocks", label: "My stocks' latest business updates", columns: figureColumns(months, from), rows: mine.rows }, body: () => <MyStocks mine={mine} months={months} from={from} /> },
            { id: "how", name: "How these figures are made", what: "what is read, what is left out, and who has filed nothing", body: () => (
              <>
                <p className="k-note">{ABOUT}</p>
                <p className="k-note">Each filing is read once: the figures are copied from the company's own document and kept only when the line they come from is found in it. Each company's page shows the line, the page and its 24-month chart.</p>
                <p className="k-note">{d.note}</p>
                {none.length > 0 && <p className="k-note" data-testid="biz-none">No business update among their exchange filings: {none.map((r) => r.name).join(", ")}.</p>}
                {waiting.length > 0 && <p className="k-note">Not read yet: {waiting.map((r) => r.name).join(", ")}.</p>}
              </>) },
          ]} />
        </>
      )}
    </>
  ), <Seg label="Whose updates" value={f.whose} onChange={(v) => set({ whose: v, month: "", q: "" })} options={[{ value: "", label: "By kind" }, { value: "mine", label: "My stocks" }]} />);
}

/** Your holdings and watchlist: every one with an update read, whatever its kind; the ones with none are named under it. */
function MyStocks({ mine, months, from }: { mine: Mine; months: number; from?: Column<SectorRow> }) {
  const none = mine.without.filter((x) => x.status === "none_filed"), waiting = mine.without.filter((x) => x.status !== "none_filed");
  if (!mine.rows.length) return (
    <p className="k-small k-muted">{mine.without.length ? `${waitingLine(mine.without.length)} ` : "None of your stocks has a business update read yet. "}
      Add Indian stocks to <Link className="link" to="/holdings">My Holdings</Link> or your <Link className="link" to="/research/watchlist">watchlist</Link>, and their updates show here.</p>
  );
  return (
    <>
      <DataTable stack label="My stocks' latest business updates" rows={mine.rows} rowKey={(r) => r.symbol} rowAttrs={(r) => ({ "data-company": r.symbol })} columns={figureColumns(months, from)} />
      {/* holdings and watchlist mixed: a From column; all of one kind, said once here instead of a tag on every row (LIVE9B-007) */}
      {!from && <p className="k-note" data-testid="biz-mine-kind">All from your {mine.rows[0].kind === "holding" ? "holdings" : "watchlist"}.</p>}
      {none.length > 0 && <p className="k-note" data-testid="biz-mine-none">No business update among their exchange filings: {none.map((x) => x.name).join(", ")}.</p>}
      {waiting.length > 0 && <p className="k-note">Not read yet: {waiting.map((x) => x.name).join(", ")}.</p>}
      <p className="k-note">{mine.note}</p>
    </>
  );
}

/** Something that narrows the companies is set, so what they come to together is not the total the server added up. */
const changed0 = (f: { q: string; year: string }) => !!f.q.trim() || !!f.year;

/** The sector's companies side by side, month by month (newest first): each cell its figure and the change on the same month a year earlier. */
function monthColumns(c: Compare): Column<string>[] {
  return [
    { key: "m", header: "Month", rowHeader: true, cell: (p) => {
      if (!p.startsWith("gap:")) return periodName(p, "month");
      const [, newest, oldest, n] = p.split(":");
      return <>{periodName(oldest, "month")} to {periodName(newest, "month")}<span className="k-sub-line">{n} months with no figures filed</span></>;
    } },
    ...c.companies.map((co): Column<string> => ({
      key: co.symbol, numeric: true, header: <>{co.name}{" "}<span className="k-sub-line">{co.metric}{co.unit ? ` · ${co.unit}` : ""}</span></>, csvHeader: `${co.name}: ${co.metric ?? "figure"}${co.unit ? ` (${co.unit})` : ""}`, csv: (p) => co.points[p]?.value,
      cell: (p) => {
        const x = co.points[p];
        if (!x) return <span className="k-muted">–</span>;
        return <>
          <a className="link" href={safeHref(x.url)} target="_blank" rel="noopener noreferrer" title={`Filed ${filedOn(x.filed)} on ${x.exchange ?? "the exchange"}${x.page ? `, page ${x.page}` : ""}`}>{bizValueOne(x.value, co.unit)}</a>
          <span className="k-sub-line">{x.year_change == null ? "no year-ago figure" : `${bizChange(x.year_change, co.unit)} on the year`}</span>
        </>;
      } })),
  ];
}
function Compare({ c, label }: { c: Compare; label: string }) {
  // a run of months nobody filed anything for is one row ("Oct 2025 to Aug 2026, 11 months with no figures"), not a screen of dashes
  const rows = foldEmptyMonths(c.periods, (p) => c.companies.some((co) => !!co.points[p]));
  if (!c.companies.length) return <EmptyState title="No month to compare yet">Once companies in this list have updates read into numbers, they appear here side by side, month by month.</EmptyState>;
  return (
    <>
      <p className="k-note">Each company's own headline figure for each month, in its own unit, with the change on the same month a year earlier. Quarterly filers have a figure in the last month of each quarter.</p>
      {/* a month-by-company grid stays a grid; on a phone it says it scrolls sideways (DF-014) */}
      {c.companies.length > 1 && <p className="k-small k-muted k-swipe-hint">Swipe the table sideways for all {c.companies.length} companies.</p>}
      <DataTable label={`${label}, month by month`} rows={rows} rowKey={(p) => p} columns={monthColumns(c)} />
      {c.without.length > 0 && <p className="k-note">No figures yet: {c.without.join(", ")}.</p>}
      <p className="k-note">{c.note}</p>
    </>
  );
}
