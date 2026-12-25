import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { SCOPE_OPTIONS } from "../lib/companyScope";
import { useCompanyScope } from "../lib/useCompanyScope";
import { api } from "../lib/api";
import { useApp } from "../lib/app";
import { ago, fmtTime, istToday, marketTz, pctPlain, price } from "../lib/format";
import { eyebrowOf } from "../lib/eyebrow";
import { LIVE_ROWS, useRowQuotes } from "../lib/rowQuotes";
import { pricesNote, sessionDayOf } from "../lib/rowReads";
import { REGION_NAME, saveRegion, savedRegion, screenCap, type Region } from "../lib/research";
import { RegionSwitch } from "../components/Research";
import { ActionCell, ActionFigure, KIND_NAME, exDay, recordCell, type ActionKind, type CorpAction } from "../components/CorpActions";
import { SIZE_NAME, indexChoices, type CalFilters, type Facets } from "../components/CalendarFilters";
import { ActionsPicture } from "../components/viz/ActionsPicture";
import { ColumnPick, FilterBar, Pick, PictureWait, shownColumns } from "../components/viz";
import { CORP_VIEW, type ActionMark } from "../lib/actionsLine";
import { sizeChoices } from "../lib/calendarWeeks";
import { csvName } from "../lib/csv";
import { downloadCsv } from "../lib/csvDownload";
import { useViewState } from "../lib/viewState";
import { Info } from "../components/ui";
import { Earlier } from "../components/Earlier";
import { Card, CardHead, CheckField, DataTable, EmptyState, ErrorState, Field, PageHeader, Seg, StockPicker, type Column } from "../components/kit";
import { tableCsv } from "../components/kit/DataTable";
import { Download } from "../components/IconsLite";

/** A row of the calendar with what the app keeps about its company (the same facts the results calendar's table has). */
export interface ActionRow extends CorpAction {
  cap?: number | null; band?: string | null; sector?: string | null; last?: number | null; last_at?: string | null; fo?: boolean; indices?: string[]; yield_pct?: number | null;
}
interface CalendarView {
  region: Region; scope: "mine" | "all"; kind: string; today: string; updated_at: string | null; ahead: ActionRow[]; recent: ActionRow[];
  more: number; mine_count: number; alerts: boolean; kinds: ActionKind[]; ahead_known: boolean; ahead_note?: string | null; note: string;
  recent_days?: number; universe?: { companies: number | null; updated_at: string | null } | null;
  total: number; matching: number; unknown_size: number; filters: CalFilters; facets: Facets;
  /** site89b (server paging): each list's whole count (its rows come a page at a time), and every ex-date of the rows that match */
  ahead_total?: number; recent_total?: number; days?: string[];
  /** Release 241: every action the filters leave, in a few words, for the page's timeline */ marks?: ActionMark[];
}
type Part = "ahead" | "recent";

/** The least a payment is of the price, for the filter: the same yield the table shows, at the last close. */
const LEAST = [{ value: "", label: "Any" }, ...["0.5", "1", "2", "3", "5"].map((v) => ({ value: v, label: `${v}% or more` }))];
/** Columns the table can add (Columns in its head): what the exchange's notice says, and the company's sector and indices. */
const EXTRA = ["filed", "sec", "idx"];
const SORT_NAME: Record<string, string> = { date: "Ex-date, soonest first", cap: "Market value, largest first", yield: "Yield of the payment, highest first", name: "Company name" };

export function CorpActionsPage() {
  const [params] = useSearchParams();
  const fromUrl = params.get("region")?.toUpperCase();
  const [region, setRegionState] = useState<Region>(fromUrl === "US" || fromUrl === "IN" ? fromUrl : savedRegion());
  const [scope, setScope] = useCompanyScope();
  const { view: f, set, reset, changed } = useViewState("corp", CORP_VIEW, { sort: Object.keys(SORT_NAME), fo: ["", "1"], least: LEAST.map((o) => o.value), kind: ["", ...Object.keys(KIND_NAME)] }, ["on"]);
  const kind = f.kind;
  const { fail, notify } = useApp();
  const [q, setQ] = useState("");
  const [data, setData] = useState<CalendarView | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [tries, setTries] = useState(0);
  // another market or another set of companies is a different list: the find-a-company text and the old list don't carry over
  const [shownFor, setShownFor] = useState(`${region}|${scope}`);
  if (shownFor !== `${region}|${scope}`) { setShownFor(`${region}|${scope}`); setQ(""); setData(null); }
  const setRegion = (r: Region) => {
    setRegionState(r); saveRegion(r);
    // a sector or an index of one market is not the other's; one write of the address, the market with it
    set({ sector: "", index: "", fo: "", on: "", region: r } as Partial<typeof CORP_VIEW>);
  };

  const listQs = () => {
    const qs = new URLSearchParams({ region, scope, kind, q: scope === "all" ? q : "", size: f.size, sector: f.sector, index: f.index,
      fo: f.fo && region === "IN" ? "true" : "", on: f.on, sort: f.sort, yield_min: f.least });
    for (const [k, v] of [...qs]) if (v === "") qs.delete(k);
    return qs;
  };
  // site89b (server paging): the first page of each list comes with the answer; the next page of a list is asked for as the reader nears
  // its end (the DataTable's AUTO-LOAD), and a page for a list that has since changed (another filter, market or search) is dropped
  const gen = useRef(0);
  const [busy, setBusy] = useState<Part | null>(null);
  // the lists the first answer didn't hold whole: each keeps its "Loaded N of M" line once every row is in
  const [paged, setPaged] = useState<Record<Part, boolean>>({ ahead: false, recent: false });
  useEffect(() => {
    let live = true;
    const ticket = ++gen.current;
    setError(null); setBusy(null);
    const t = setTimeout(() => {
      api<CalendarView>(`/research/corp-actions?${listQs()}`).then((x) => {
        if (!live || ticket !== gen.current) return;
        setData(x);
        setPaged({ ahead: (x.ahead_total ?? 0) > x.ahead.length, recent: (x.recent_total ?? 0) > x.recent.length });
      }).catch((e) => live && setError((e as Error).message));
    }, q ? 300 : 0);
    return () => { live = false; clearTimeout(t); };
  }, [region, scope, kind, q, tries, f.size, f.sector, f.index, f.fo, f.on, f.sort, f.least]);   // eslint-disable-line react-hooks/exhaustive-deps
  const asking = useRef<string | null>(null);     // the page being read: the end of the rows can be reached twice before the page redraws
  const loadPart = (part: Part) => {
    if (!data || busy) return;
    const ticket = gen.current, at = `${ticket}:${part}:${data[part].length}`;
    if (asking.current === at) return;
    asking.current = at;
    const qs = listQs(); qs.set("part", part); qs.set("offset", String(data[part].length));
    setBusy(part);
    api<CalendarView>(`/research/corp-actions?${qs}`)
      .then((x) => { if (ticket === gen.current) setData((cur) => (cur ? { ...cur, [part]: [...cur[part], ...x[part].filter((r) => !cur[part].some((c) => c.id === r.id))] } : cur)); })
      .catch(() => { asking.current = null; })          // a page that couldn't be read is asked again at the next nearing of the end
      .finally(() => { if (ticket === gen.current) setBusy(null); });
  };
  const totalOf = (part: Part) => (part === "ahead" ? data?.ahead_total : data?.recent_total) ?? data?.[part].length ?? 0;

  // the prices of the rows in view (the first LIVE_ROWS), read each minute while the market trades
  const inView = useMemo(() => [...(data?.ahead ?? []), ...(data?.recent ?? [])].slice(0, LIVE_ROWS), [data]);
  const symbols = useMemo(() => [...new Set(inView.map((r) => r.symbol))], [inView]);
  const { quotes, quoteAt, live: isLive, reading: quotesReading } = useRowQuotes(region, symbols);
  // the session the prices read are of, and the rows still on an older stored close (LIVE5-001)
  const tz = marketTz(region);
  const closeDay = sessionDayOf(Object.values(quotes).map((x) => x?.at), tz) ?? inView.find((r) => r.last_at)?.last_at?.slice(0, 10) ?? null;
  const olderRows = closeDay ? [...new Map(inView.filter((r) => quotes[r.symbol]?.price == null && r.last != null && r.last_at && r.last_at.slice(0, 10) < closeDay)
    .map((r) => [r.symbol, r])).values()] : [];

  const toggleAlerts = async () => {
    if (!data) return;
    try {
      const r = await api<{ alerts: boolean }>("/research/corp-actions/alerts", { method: "PUT", body: { on: !data.alerts } });
      setData({ ...data, alerts: r.alerts });
      notify(r.alerts ? "You'll get a message when one of your stocks announces a corporate action, and the evening before its ex-date." : "Corporate action messages off.");
    } catch (e) { fail(e); }
  };
  const empty = data && !data.ahead.length && !data.recent.length;
  const lookBack = (data?.recent_days ?? 14) >= 28 ? "Last four weeks" : "Last two weeks";
  const n = changed - (f.sort !== "date" ? 1 : 0) - (f.cols ? 1 : 0);      // how many filters are set
  const cur = region === "IN" ? "INR" : "USD";
  const showMine = scope === "all";
  const dayNames = data?.days ?? [...new Set([...(data?.ahead ?? []), ...(data?.recent ?? [])].map((r) => r.ex_date))].sort();

  /** One payment as a share of the price now, in words, or null when it has none. */
  const share = (r: ActionRow): string | null => {
    const x = quotes[r.symbol]?.price ?? r.last;
    const y = r.kind === "dividend" && r.amount && x ? (r.amount / x) * 100 : null;
    // a payment under 0.005% of the price is "<0.01%", not a yield of "0.00%" (LIVE10B-045: MRF's ₹3 on ₹1,28,750)
    return y == null ? null : y > 0 && y < 0.005 ? "<0.01%" : pctPlain(y, 2);
  };
  const allColumns: Column<ActionRow>[] = [
    { key: "co", header: "Company", rowHeader: true, wrap: true, cell: (r) => (
      <span className="k-stack">
        <span className="res-sym">
          <Link className="link" to={`/research/${r.region}/${encodeURIComponent(r.symbol)}`}><b>{r.symbol}</b></Link>
          {showMine && r.mine && <span className="k-note k-muted">Yours</span>}
          {r.fo && <span className="k-note k-muted">F&amp;O</span>}
        </span>
        {r.name && <span className="k-note k-muted">{r.name}</span>}
      </span>) },
    { key: "act", header: "Action", wrap: true, cell: (r) => <ActionCell a={r} cur={cur} /> },
    { key: "fig", header: "Amount or ratio", numeric: true, cell: (r) => <ActionFigure a={r} cur={cur} /> },
    { key: "rec", header: "Record date", cell: (r) => recordCell(r), sortValue: (r) => (r.record_date ? Date.parse(r.record_date) : null) },     // "Same day" sorts as its day (site88)
    { key: "px", header: "Price now", numeric: true, cell: (r) => {
      const x = quotes[r.symbol];
      if (x?.price != null) return <span title={x.at ? `Read ${fmtTime(x.at, { tz: marketTz(region), zone: true })}` : undefined}>{price(x.price, cur)}</span>;
      return r.last == null ? <span className="k-muted">–</span> : <span className="k-muted" title={r.last_at ? `Last close, ${exDay(r.last_at)}` : "Last close"}>{price(r.last, cur)}</span>;
    } },
    { key: "yld", header: "Yield of this payment", numeric: true, info: "A dividend's amount over the price now (the last close when no live price is in): what this one payment is, as a share of the price. It is not the year's dividend yield. Only dividends have one.", cell: (r) => share(r) ?? <span className="k-muted">–</span> },
    { key: "cap", header: "Market value", numeric: true, cell: (r) => (r.cap == null ? <span className="k-muted">–</span> : <span title={r.band ? `${SIZE_NAME[r.band]} company` : undefined}>{screenCap(r.cap, r.region)}</span>) },
    ...(region === "US" ? [{ key: "pay", header: "Paid on", cell: (r: ActionRow) => (r.pay_date ? exDay(r.pay_date) : <span className="k-muted">Not given</span>), sortValue: (r: ActionRow) => (r.pay_date ? Date.parse(r.pay_date) : null) }] : []),
    { key: "filed", header: "As filed", wrap: true, cell: (r) => r.purpose || <span className="k-muted">–</span> },
    { key: "sec", header: region === "IN" ? "Sector" : "Industry division", wrap: true, cell: (r) => r.sector ?? <span className="k-muted">–</span> },
    { key: "idx", header: "Indices", wrap: true, cell: (r) => r.indices?.join(", ") || <span className="k-muted">–</span> },
  ];
  const columns = shownColumns(allColumns, f.cols, EXTRA);
  // one file of the whole list (Release 241: people file their tax from it): every page of both lists read first, each action with its ex-date
  const [saving, setSaving] = useState(false);
  const saveAll = async () => {
    if (!data || saving) return;
    setSaving(true);
    try {
      const got: Record<Part, ActionRow[]> = { ahead: [...data.ahead], recent: [...data.recent] };
      for (const part of ["recent", "ahead"] as const) while (got[part].length < totalOf(part)) {
        const qs = listQs(); qs.set("part", part); qs.set("offset", String(got[part].length));
        const more = (await api<CalendarView>(`/research/corp-actions?${qs}`))[part].filter((r) => !got[part].some((c) => c.id === r.id));
        if (!more.length) break;
        got[part].push(...more);
      }
      const t = tableCsv<ActionRow>([{ key: "ex", header: "Ex-date", csv: (r) => r.ex_date.slice(0, 10), cell: () => null }, { key: "sym", header: "Symbol", csv: (r) => r.symbol, cell: () => null }, { key: "nm", header: "Company", csv: (r) => r.name ?? "", cell: () => null },
        { key: "rd", header: "Record date", csv: (r) => r.record_date ?? "", cell: () => null }, ...allColumns.filter((c) => !["co", "rec"].includes(c.key))], [...got.recent.reverse(), ...got.ahead]);
      downloadCsv(csvName("corporate actions all", istToday()), t.head, t.rows);
    } catch (e) { fail(e); } finally { setSaving(false); }
  };

  // the last day's table of a list carries the list's AUTO-LOAD: its next page is asked for as the reader nears the end of it
  const day = (rows: ActionRow[], d: string, part: Part, last: boolean) => {
    const on = rows.filter((r) => r.ex_date === d);
    const total = totalOf(part);
    return (
      <div key={d} className="inv-day" data-testid="actions-day">
        <span className="k-eyebrow">Ex-date {exDay(d)}{d === data?.today ? " · today" : ""} · {on.length} {on.length === 1 ? "action" : "actions"}{last && rows.length < total ? " so far" : ""}</span>
        <DataTable csv={`corporate actions ${d}`} label={`Corporate actions going ex on ${exDay(d)}`} rows={on} rowKey={(r) => r.id} columns={columns} stack
          more={last && paged[part] ? { total, loaded: rows.length, load: () => loadPart(part), busy: busy === part, noun: "actions" } : undefined} />
      </div>
    );
  };
  const groups = (rows: ActionRow[], part: Part) => <div className="k-stack">{[...new Set(rows.map((r) => r.ex_date))].map((d, i, days) => day(rows, d, part, i === days.length - 1))}</div>;

  // the filters' own choices are kept while the next answer is on its way, so the row never empties
  const kept = useRef<{ region: Region; facets: Facets } | null>(null);
  if (data?.facets) kept.current = { region: data.region, facets: data.facets };
  const facets = kept.current?.region === region ? kept.current.facets : null;
  // a size with no company is offered only once the table is narrowed (LIVE12A-008); a single size says how many it has
  const has = (id: string) => n > 0 || !facets || (facets.sizes.find((x) => x.id === id)?.count ?? 0) > 0;
  const sizes = sizeChoices(SIZE_NAME).filter((o) => o.value === f.size || o.value.split(",").every((id) => !id || has(id)))
    .map((o) => (o.value && !o.value.includes(",") && facets ? { ...o, label: `${o.label} (${facets.sizes.find((x) => x.id === o.value)?.count ?? 0})` } : o));
  const plural = (k: number) => `${k.toLocaleString("en-IN")} ${k === 1 ? "action" : "actions"}`;
  const shown = data ? data.matching ?? data.ahead.length + data.recent.length : 0, whole = data?.total ?? shown;
  const countLine = !data ? "Counting…" : n || shown !== whole ? `${plural(whole)} · ${shown.toLocaleString("en-IN")} shown` : plural(whole);
  const marks: ActionMark[] = data ? data.marks ?? [...data.recent].reverse().concat(data.ahead) : [];
  return (
    <div className="k-page">
      <div className="viz-title">
      <PageHeader eyebrow={eyebrowOf("/research/corporate-actions")} title="Dividends, bonuses and splits" asOf={data?.updated_at} asOfPending={!data && !error} asOfLabel="Updated" asOfTz={marketTz(region)}
        lede={region === "IN"
          ? "Dividends, bonus issues, splits, buybacks, rights issues and demergers by ex-date, as companies announced them to the exchange."
          : "Dividends and splits of the S&P 500 and the US companies you follow, by ex-date: dividends companies have declared for the next four weeks, and those that have gone ex."}
        info={region === "US" ? <>Dividends ahead are the ones companies have declared, from the US market calendar, for the next four weeks, with the record and pay dates the company gave.
          Past ex-dates, and splits, are read once a day from each company's price history: the S&P 500 and StratLab's own groups{data?.universe?.companies ? ` (${data.universe.companies.toLocaleString("en-IN")} companies read)` : ""}, plus any US stock you follow. A split ahead isn't listed until its ex-date. Amounts are per share.</> : undefined}
        infoLabel="About the US list" />
      <div className="k-toolbar">
        <RegionSwitch region={region} setRegion={setRegion} />
        <Seg label="Which companies" value={scope} onChange={setScope} options={SCOPE_OPTIONS} />
      </div>
      </div>
      <FilterBar changed={n + (f.sort !== "date" ? 1 : 0) + (f.cols ? 1 : 0)} onReset={reset} count={<span data-testid="actions-count">{countLine}</span>}>
        {scope === "all" && (
          <Field key={region} label="Find a company">
            {(id) => <StockPicker id={id} market={region} onText={setQ} onPick={(s) => setQ(s)} placeholder={region === "IN" ? "Like TCS or Infosys" : "Like AAPL or Apple"} />}
          </Field>
        )}
        <Pick label="Kind of action" value={kind} fallback="" onChange={(v) => set({ kind: v })} options={[{ value: "", label: "Every kind" }, ...(Object.keys(KIND_NAME) as ActionKind[]).map((k) => ({ value: k, label: KIND_NAME[k] }))]} />
        <Pick label="Day" value={f.on} fallback="" onChange={(v) => set({ on: v })} options={[{ value: "", label: "Every day" }, { value: "today", label: "Today" }, { value: "tomorrow", label: "Tomorrow" }, ...dayNames.map((d) => ({ value: d, label: exDay(d) }))]} />
        <Pick label="Company size" value={f.size} fallback="" onChange={(v) => set({ size: v })} options={sizes} />
        <Pick label={region === "IN" ? "Sector" : "Industry division"} value={f.sector} fallback="" onChange={(v) => set({ sector: v })}
          options={[{ value: "", label: "All" }, ...(facets?.sectors ?? []).map((x) => ({ value: x.name, label: `${x.name} (${x.count})` })), ...(f.sector && !facets?.sectors.some((x) => x.name === f.sector) ? [{ value: f.sector, label: f.sector }] : [])]} />
        <Pick label="Index" value={f.index} fallback="" onChange={(v) => set({ index: v })} options={[{ value: "", label: "Any" }, ...indexChoices(facets?.indices ?? [], f.index).map((i) => ({ value: i.id, label: `${i.name} (${i.count})` }))]} />
        {region === "IN" && <Pick label="F&O" value={f.fo} fallback="" onChange={(v) => set({ fo: v })} options={[{ value: "", label: "All stocks" }, { value: "1", label: `F&O stocks only${facets?.fo != null ? ` (${facets.fo})` : ""}` }]} />}
        <Pick label="This payment's yield" value={f.least} fallback="" onChange={(v) => set({ least: v })} options={LEAST} />
        <Info label="About these filters">{region === "IN" ? "Company size is by rank in market value among the listed companies the app keeps, as for the screener: large is the 100 largest, mid the 101st to 250th, small the 251st to 500th, micro the rest. F&O stocks are the ones the exchange trades futures and options in, from its lot-size file." : "Company size is by market value: large $10 billion and up, mid $2 to 10 billion, small $300 million to 2 billion, micro under $300 million."} The yield is one payment over the last close; only dividends have one.</Info>
      </FilterBar>
      <div className="act-alert">
          {/* the alerts line's place is held until the calendar arrives: it no longer drops the filters card's foot by a line (LIVE9B-013: 0.50) */}
          {!data && !error && <span className="k-meta-wait" aria-hidden="true"><CheckField checked={false} onChange={() => undefined} label="Message me when my stocks announce a corporate action, and the evening before an ex-date" /></span>}
          {data && (
            <CheckField checked={data.alerts} onChange={toggleAlerts}
              label={<>Message me when my stocks announce a corporate action, and the evening before an ex-date
                <Info>Sent by phone notification or Telegram, whichever you set up in Settings. Your stocks are your watchlist, holdings, notebooks and paper sessions. The My Stocks newsletter lists the week's ex-dates too.</Info></>} />
          )}
          {(data?.unknown_size ?? 0) > 0 && <span className="k-note k-muted" data-testid="cal-unsized">{data!.unknown_size} {data!.unknown_size === 1 ? "company has" : "companies have"} no market value kept yet, so a size can't place {data!.unknown_size === 1 ? "it" : "them"}.</span>}
      </div>
      {error && <ErrorState title="The calendar couldn't be opened" action={{ label: "Try again", onClick: () => setTries((x) => x + 1) }}>{error}</ErrorState>}
      {!data && !error && <Card className="viz-card"><PictureWait high={560} label="Opening the corporate actions calendar" /></Card>}
      {data && empty && (
        <Card>
          <EmptyState title={n ? "No action matches these filters" : scope === "mine" ? (data.mine_count ? "None of your stocks has an ex-date in this window" : "No stocks to show ex-dates for yet") : "Nothing announced for this window"}
            action={n ? { label: "Clear filters", onClick: reset } : scope === "mine" ? { label: "See all companies", onClick: () => setScope("all") } : undefined}>
            {n ? `${data.total.toLocaleString("en-IN")} ${data.total === 1 ? "action is" : "actions are"} listed in this window; none meets every filter.`
              : scope === "mine"
              ? (data.mine_count ? `None of your ${REGION_NAME[region]} stocks has an ex-date in this window.` : `You have no ${REGION_NAME[region]} stocks yet: they come from your watchlist, holdings, notebooks and paper sessions.`)
              : q ? "No company by that name has an action in this window." : (data.ahead_note ?? "Nothing announced for this window yet.")}
          </EmptyState>
        </Card>
      )}
      {data && !empty && (
        <>
          <Card className="viz-card" label="Ex-dates, gone by and ahead">
            <ActionsPicture marks={marks} today={data.today} region={region} cur={cur} lookBack={lookBack} aheadTotal={totalOf("ahead")} onMore={() => loadPart("ahead")}
              ahead={data.ahead.map((r) => ({ ...r, pct: share(r), now: quotes[r.symbol]?.price != null ? price(quotes[r.symbol]!.price!, cur) : r.last != null ? price(r.last, cur) : null }))}
              controls={<Pick label="Sort by" value={f.sort} fallback="date" onChange={(v) => set({ sort: v })} options={Object.entries(SORT_NAME).map(([value, label]) => ({ value, label }))} />} />
          </Card>
          <div className="k-toolbar act-tools">
            <ColumnPick all={allColumns} value={f.cols} extra={EXTRA} onChange={(v) => set({ cols: v })} />
            <button type="button" className="btn quiet sm" onClick={saveAll} disabled={saving} data-testid="actions-all-csv"><Download size={16} />{saving ? "Reading every action…" : "Download every action (CSV)"}</button>
          </div>
          {/* always there, and when it has nothing it says why (RC1-006: the US list was empty with no word) */}
          <Card>
            <CardHead title="Coming up" />
            {data.ahead.length === 0 ? <span className="k-small k-muted" data-testid="ahead-note">{n ? "Nothing ahead meets the filters." : data.ahead_note ?? "Nothing announced with an ex-date ahead."}</span> : groups(data.ahead, "ahead")}
            {data.ahead.length > 0 && data.ahead_note && <p className="k-note" data-testid="ahead-covers">{data.ahead_note}</p>}
          </Card>
          {/* ex-dates gone by fold under one line, open only when there is nothing ahead to show */}
          {data.recent.length > 0 && (
            <Card label={lookBack}>
              <Earlier label={lookBack} count={totalOf("recent")} open={!data.ahead_known && !data.ahead.length}>
                {groups(data.recent, "recent")}
              </Earlier>
            </Card>
          )}
          <p className="k-note" data-testid="actions-prices">
            {pricesNote({ live: isLive, asOf: quoteAt ? fmtTime(quoteAt, { tz, zone: true }) : null, rows: symbols.length, cap: LIVE_ROWS, closeDay,
              older: olderRows.length, olderDay: olderRows.map((r) => r.last_at!.slice(0, 10)).sort()[0] ?? null, reading: quotesReading }, exDay)} The yield is one payment over the price now, not the year's.
          </p>
        </>
      )}
      {data && <p className="k-note inv-text">The ex-date is the first day the shares trade without the entitlement; the record date (on each row when it's another day) is when the company reads its list of holders. {data.note}{data.updated_at ? ` Updated ${ago(data.updated_at)}.` : ""}</p>}
    </div>
  );
}
