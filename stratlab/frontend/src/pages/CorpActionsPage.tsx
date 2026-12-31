import { lastSaid } from "../lib/lastPrice";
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
import { AlertPop, Behind, BehindPart, CalmHead, ColumnPick, filterChips, FilterBar, FindBox, HowMade, Pick, PictureWait, shownColumns } from "../components/viz";
import { CompanyRecordTable, recordColumns, useCompanyRecord } from "../components/CompanyRecord";
import { CORP_FILTERS, CORP_VIEW, actionsHeadline, type ActionMark } from "../lib/actionsLine";
import { sizeChoices } from "../lib/calendarWeeks";
import { usePersisted } from "../lib/persist";
import { csvName } from "../lib/csv";
import { downloadCsv } from "../lib/csvDownload";
import { openIds } from "../lib/behind";
import { parseCustom } from "../components/viz/chips";
import { TYPED, useViewState } from "../lib/viewState";
import { Card, CheckField, DataTable, EmptyState, ErrorState, Seg, type Column } from "../components/kit";
import { tableCsv } from "../components/kit/DataTable";
import { Download } from "../components/IconsLite";
import "../components/invest/invest.css";

/** A row of the calendar with what the app keeps about its company (the same facts the results calendar's table has). */
export interface ActionRow extends CorpAction {
  cap?: number | null; band?: string | null; sector?: string | null; last?: number | null; last_at?: string | null; last_live?: boolean; fo?: boolean; indices?: string[]; yield_pct?: number | null;
}
interface CalendarView {
  region: Region; scope: "mine" | "all"; kind: string; today: string; updated_at: string | null; ahead: ActionRow[]; recent: ActionRow[];
  more: number; mine_count: number; alerts: boolean; kinds: ActionKind[]; ahead_known: boolean; ahead_note?: string | null; note: string;
  recent_days?: number; universe?: { companies: number | null; updated_at: string | null } | null;
  total: number; matching: number; unknown_size: number; filters: CalFilters; facets: Facets;
  /** site89b (server paging): each list's whole count (its rows come a page at a time), and every ex-date of the rows that match */
  ahead_total?: number; recent_total?: number; days?: string[]; /** the first and the last day the calendar has, for two days typed */ holds?: { from: string; to: string } | null;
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
  const { view: f, set, reset } = useViewState("corp", CORP_VIEW, { sort: Object.keys(SORT_NAME), fo: ["", "1"], least: [...LEAST.map((o) => o.value), TYPED], kind: ["", ...Object.keys(KIND_NAME)], rk: ["", ...Object.keys(KIND_NAME)] }, ["on", "co", "yr", "rk"]);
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
    set({ sector: "", index: "", fo: "", on: "", co: "", yr: "", rk: "", region: r } as Partial<typeof CORP_VIEW>);
  };

  // Day: today, tomorrow, one ex-date, or two days typed; the yield: a step's least, or a typed range
  const two = parseCustom(f.on), pays = parseCustom(f.least), days2 = two?.kind === "dates" ? two : null;
  const listQs = () => {
    const qs = new URLSearchParams({ region, scope, kind, q: scope === "all" ? q : "", size: f.size, sector: f.sector, index: f.index,
      fo: f.fo && region === "IN" ? "true" : "", on: days2 ? "" : f.on, from: days2?.from ?? "", to: days2?.to ?? "", sort: f.sort,
      yield_min: pays?.kind === "range" ? String(pays.from ?? "") : f.least, yield_max: pays?.kind === "range" ? String(pays.to ?? "") : "" });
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
  const lookBack = days2 ? "Gone by" : (data?.recent_days ?? 14) >= 28 ? "Last four weeks" : "Last two weeks";
  const n = CORP_FILTERS.filter((k) => f[k]).length + (q && scope === "all" ? 1 : 0);      // how many filters are set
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
      <><span className="res-sym">
          <Link className="link" to={`/research/${r.region}/${encodeURIComponent(r.symbol)}`}><b>{r.symbol}</b></Link>
          {showMine && r.mine && <span className="k-note k-muted">Yours</span>}
          {r.fo && <span className="k-note k-muted">F&amp;O</span>}
        </span>
        {r.name && <span className="k-sub-line k-muted">{r.name}</span>}</>) },
    { key: "ex", header: "Ex-date", cell: (r) => <><span className="nowrap">{exDay(r.ex_date)}</span>{r.ex_date === data?.today && <span className="k-sub-line">today</span>}</>, sortValue: (r) => Date.parse(r.ex_date) },
    { key: "act", header: "Action", wrap: true, cell: (r) => <ActionCell a={r} cur={cur} /> },
    { key: "fig", header: "Amount or ratio", numeric: true, cell: (r) => <ActionFigure a={r} cur={cur} /> },
    { key: "rec", header: "Record date", cell: (r) => recordCell(r), sortValue: (r) => (r.record_date ? Date.parse(r.record_date) : null) },     // "Same day" sorts as its day (site88)
    { key: "px", header: "Price now", numeric: true, cell: (r) => {
      const x = quotes[r.symbol];
      if (x?.price != null) return <span title={x.at ? `Read ${fmtTime(x.at, { tz: marketTz(region), zone: true })}` : undefined}>{price(x.price, cur)}</span>;
      return r.last == null ? <span className="k-muted">–</span> : <span className="k-muted" title={lastSaid(r, exDay)}>{price(r.last, cur)}</span>;
    } },
    { key: "yld", header: "Yield of this payment", numeric: true, info: "A dividend's amount over the price now (the last close when no live price is in): what this one payment is, as a share of the price. It is not the year's dividend yield. Only dividends have one.", cell: (r) => share(r) ?? <span className="k-muted">–</span> },
    { key: "cap", header: "Market value", numeric: true, cell: (r) => (r.cap == null ? <span className="k-muted">–</span> : <span title={r.band ? `${SIZE_NAME[r.band]} company` : undefined}>{screenCap(r.cap, r.region)}</span>) },
    ...(region === "US" ? [{ key: "pay", header: "Paid on", cell: (r: ActionRow) => (r.pay_date ? exDay(r.pay_date) : <span className="k-muted">Not given</span>), sortValue: (r: ActionRow) => (r.pay_date ? Date.parse(r.pay_date) : null) }] : []),
    { key: "filed", header: "As filed", wrap: true, cell: (r) => r.purpose || <span className="k-muted">–</span> },
    { key: "sec", header: region === "IN" ? "Sector" : "Industry division", wrap: true, cell: (r) => r.sector ?? <span className="k-muted">–</span> },
    { key: "idx", header: "Indices", wrap: true, cell: (r) => r.indices?.join(", ") || <span className="k-muted">–</span> },
  ];
  const columns = shownColumns(allColumns, f.cols, EXTRA);
  // each list's file, and the two in one (people file their tax from it): every page of the list read first, each action with its ex-date and symbol, its amount as a plain number
  const whole = async (part: Part): Promise<ActionRow[]> => {
    const got = [...(data?.[part] ?? [])];
    while (got.length < totalOf(part)) {
      const qs = listQs(); qs.set("part", part); qs.set("offset", String(got.length));
      const more = (await api<CalendarView>(`/research/corp-actions?${qs}`))[part].filter((r) => !got.some((c) => c.id === r.id));
      if (!more.length) break;
      got.push(...more);
    }
    return got;
  };
  const every = (part: Part) => () => whole(part).catch((e) => { fail(e); throw e; });
  const fileColumns: Column<ActionRow>[] = [{ key: "ex", header: "Ex-date", csv: (r) => r.ex_date.slice(0, 10), cell: () => null }, { key: "sym", header: "Symbol", csv: (r) => r.symbol, cell: () => null }, { key: "nm", header: "Company", csv: (r) => r.name ?? "", cell: () => null },
    { key: "said", header: "Action", csv: (r) => r.text, cell: () => null }, { key: "amt", header: "Amount a share", csv: (r) => r.amount ?? "", cell: () => null }, { key: "ccy", header: "Currency", csv: (r) => r.currency, cell: () => null },
    { key: "rd", header: "Record date", csv: (r) => r.record_date ?? "", cell: () => null }, ...allColumns.filter((c) => !["ex", "co", "act", "rec"].includes(c.key))];
  const [saving, setSaving] = useState(false);
  const saveAll = async () => {
    if (!data || saving) return;
    setSaving(true);
    try {
      const t = tableCsv<ActionRow>(fileColumns, [...(await whole("recent")).reverse(), ...(await whole("ahead"))]);
      downloadCsv(csvName("corporate actions all", istToday()), t.head, t.rows);
    } catch (e) { fail(e); } finally { setSaving(false); }
  };
  // one table a list, a row an action; its next page is asked for as the reader nears its end
  const table = (part: Part, name: string) => {
    const rows = data![part];
    return (
      <BehindPart label={name} testId={`actions-${part}`} tools={<>
        {part === openPart && <button type="button" className="btn quiet sm" onClick={saveAll} disabled={saving} data-testid="actions-all-csv"><Download size={16} />{saving ? "Reading every action…" : "Both lists in one file (CSV)"}</button>}
        <ColumnPick all={allColumns} value={f.cols} extra={EXTRA} onChange={(v) => set({ cols: v })} /></>}>
        <DataTable label={`Corporate actions, ${name.toLowerCase()}`} rows={rows} rowKey={(r) => r.id} columns={columns} stack empty={part === "ahead" ? "Nothing announced with an ex-date ahead." : "Nothing went ex in these days."}
          more={paged[part] ? { total: totalOf(part), loaded: rows.length, load: () => loadPart(part), busy: busy === part, noun: "actions" } : undefined} />
        {part === "ahead" && rows.length > 0 && data!.ahead_note && <p className="k-note" data-testid="ahead-covers">{data!.ahead_note}</p>}
        <p className="k-note" data-testid={`actions-prices${part === openPart ? "" : `-${part}`}`}>{pricesLine}</p>
      </BehindPart>
    );
  };
  const pricesLine = `${pricesNote({ live: isLive, asOf: quoteAt ? fmtTime(quoteAt, { tz, zone: true }) : null, rows: symbols.length, cap: LIVE_ROWS, closeDay,
    older: olderRows.length, olderDay: olderRows.map((r) => r.last_at!.slice(0, 10)).sort()[0] ?? null, reading: quotesReading }, exDay)} The yield is one payment over the price now, not the year's.`;
  // what is coming up is always open: the one file of both lists is offered there, once
  const [keptOpen] = usePersisted<string>("stratlab.open.corp", ""), open = openIds(params.get("open"), keptOpen);
  const openPart: Part = "ahead";
  const record = useCompanyRecord(region, f.co, f.yr, f.rk, open.has("record") || open.has("all"));

  // the filters' own choices are kept while the next answer is on its way, so the row never empties
  const kept = useRef<{ region: Region; facets: Facets } | null>(null);
  if (data?.facets) kept.current = { region: data.region, facets: data.facets };
  const facets = kept.current?.region === region ? kept.current.facets : null;
  // a size with no company is offered only once the table is narrowed (LIVE12A-008); a single size says how many it has
  const has = (id: string) => n > 0 || !facets || (facets.sizes.find((x) => x.id === id)?.count ?? 0) > 0;
  const sizes = sizeChoices(SIZE_NAME).filter((o) => o.value === f.size || o.value.split(",").every((id) => !id || has(id)))
    .map((o) => (o.value && !o.value.includes(",") && facets ? { ...o, label: `${o.label} (${facets.sizes.find((x) => x.id === o.value)?.count ?? 0})` } : o));
  const plural = (k: number) => `${k.toLocaleString("en-IN")} ${k === 1 ? "action" : "actions"}`;
  const shown = data ? data.matching ?? data.ahead.length + data.recent.length : 0, listed = data?.total ?? shown;
  const countLine = !data ? "" : n || shown !== listed ? `${shown.toLocaleString("en-IN")} of ${plural(listed)} shown.` : "";
  const marks: ActionMark[] = data ? data.marks ?? [...data.recent].reverse().concat(data.ahead) : [];
  const off = (k: (typeof CORP_FILTERS)[number]) => () => set({ [k]: "" }), sectorName = region === "IN" ? "Sector" : "Industry division";
  const clear = () => { setQ(""); reset([...CORP_FILTERS]); };
  const kinds = [{ value: "", label: "Every kind" }, ...(Object.keys(KIND_NAME) as ActionKind[]).map((k) => ({ value: k, label: KIND_NAME[k] }))];
  const daysList = [{ value: "", label: "Every day" }, { value: "today", label: "Today" }, { value: "tomorrow", label: "Tomorrow" }, ...dayNames.map((d) => ({ value: d, label: exDay(d) }))];
  const sectors = [{ value: "", label: "All" }, ...(facets?.sectors ?? []).map((x) => ({ value: x.name, label: `${x.name} (${x.count})` })), ...(f.sector && !facets?.sectors.some((x) => x.name === f.sector) ? [{ value: f.sector, label: f.sector }] : [])];
  const indices = [{ value: "", label: "Any" }, ...indexChoices(facets?.indices ?? [], f.index).map((i) => ({ value: i.id, label: `${i.name} (${i.count})` }))];
  const fos = [{ value: "", label: "All stocks" }, { value: "1", label: `F&O stocks only${facets?.fo != null ? ` (${facets.fo})` : ""}` }];
  const chips = filterChips([scope === "all" && { label: "Find", value: q, onRemove: () => setQ("") }, { label: "Kind", value: f.kind, options: kinds, onRemove: off("kind") }, { label: "Day", value: f.on, options: daysList, onRemove: off("on") },
    { label: "Company size", value: f.size, options: sizes, onRemove: off("size") }, { label: sectorName, value: f.sector, options: sectors, onRemove: off("sector") }, { label: "Index", value: f.index, options: indices, onRemove: off("index") },
    region === "IN" && { label: "F&O", value: f.fo, options: fos, onRemove: off("fo") }, { label: "This payment's yield", value: f.least, options: LEAST, unit: "%", onRemove: off("least") }]);
  const fileRow = (part: Part, label: string) => ({ name: part === "ahead" ? "corporate actions ahead" : "corporate actions gone by", label, columns: fileColumns, rows: data?.[part] ?? [], all: every(part) });
  const aheadN = totalOf("ahead"), goneN = totalOf("recent"), alertsOn = data?.alerts ?? true;
  return (
    <div className="k-page">
      <CalmHead eyebrow={eyebrowOf("/research/corporate-actions")} title={!data && !error ? "Dividends, bonuses and splits" : data ? actionsHeadline(aheadN, goneN, !!days2) : "Dividends, bonuses and splits"} label="Dividends, bonuses and splits"
        asOf={data?.updated_at} asOfPending={!data && !error} asOfLabel="Updated" asOfTz={marketTz(region)}
        info={region === "US" ? <>Own the share before its ex-date to get the dividend or split. Dividends and splits of the S&amp;P 500 and the US companies you follow, by ex-date. Dividends ahead are the ones companies have declared, from the US market calendar, for the next four weeks, with the record and pay dates the company gave.
          Past ex-dates, and splits, are read once a day from each company's price history: the S&P 500 and StratLab's own groups{data?.universe?.companies ? ` (${data.universe.companies.toLocaleString("en-IN")} companies read)` : ""}, plus any US stock you follow. A split ahead isn't listed until its ex-date. Amounts are per share.</>
          : "Own the share before its ex-date to get the dividend, bonus or split. Dividends, bonus issues, splits, buybacks, rights issues and demergers by ex-date, as companies announced them to the exchange."}
        infoLabel={region === "US" ? "About the US list" : "About this list"}>
        <RegionSwitch region={region} setRegion={setRegion} short />
        <Seg label="Which companies" value={scope} onChange={setScope} options={SCOPE_OPTIONS} />
        <AlertPop text={alertsOn ? "Alerts on" : "Set an alert"} on={alertsOn} label="Corporate action alerts" testId="corp-alert">
          <CheckField checked={alertsOn} onChange={toggleAlerts} label="Message me when my stocks announce a corporate action, and the evening before an ex-date" />
          <p className="k-note">Sent by phone notification or Telegram, whichever you set up in Settings. Your stocks are your watchlist, holdings, notebooks and paper sessions. The My Stocks newsletter lists the week's ex-dates too.</p>
        </AlertPop>
      </CalmHead>
      <FilterBar onReset={clear} chips={chips} moreSet={[f.index, f.fo, f.least].filter(Boolean).length} more={[
        { name: "The company", children: <>
          <Pick label="Index" value={f.index} fallback="" onChange={(v) => set({ index: v })} options={indices} />
          {region === "IN" && <Pick label="F&O" value={f.fo} fallback="" onChange={(v) => set({ fo: v })} options={fos} />}</> },
        { name: "The payment", children: <Pick label="This payment's yield" value={f.least} fallback="" onChange={(v) => set({ least: v })} options={LEAST} custom={{ kind: "range", unit: "%", min: 0, max: 100 }} /> },
      ]}>
        {scope === "all" && <FindBox key={region} label="Find a company" value={q} onChange={setQ} testId="corp-find" />}
        <Pick label="Kind" value={kind} fallback="" onChange={(v) => set({ kind: v })} options={kinds} />
        <Pick label="Day" value={f.on} fallback="" onChange={(v) => set({ on: v })} options={daysList} custom={{ kind: "dates", min: data?.holds?.from, max: data?.holds?.to }} />
        <Pick label="Company size" value={f.size} fallback="" onChange={(v) => set({ size: v })} options={sizes} />
        <Pick label={sectorName} value={f.sector} fallback="" onChange={(v) => set({ sector: v })} options={sectors} />
      </FilterBar>
      {error && <ErrorState title="The calendar couldn't be opened" action={{ label: "Try again", onClick: () => setTries((x) => x + 1) }}>{error}</ErrorState>}
      {!data && !error && <Card className="viz-card"><PictureWait high={480} label="Opening the corporate actions calendar" /></Card>}
      {data && empty && (
        <Card>
          <EmptyState title={n ? "No action matches these filters" : scope === "mine" ? (data.mine_count ? "None of your stocks has an ex-date in this window" : "No stocks to show ex-dates for yet") : "Nothing announced for this window"}
            action={n ? { label: "Clear filters", onClick: clear } : scope === "mine" ? { label: "See all companies", onClick: () => setScope("all") } : undefined}>
            {n ? `${data.total.toLocaleString("en-IN")} ${data.total === 1 ? "action is" : "actions are"} listed in this window; none meets every filter.`
              : scope === "mine"
              ? (data.mine_count ? `None of your ${REGION_NAME[region]} stocks has an ex-date in this window.` : `You have no ${REGION_NAME[region]} stocks yet: they come from your watchlist, holdings, notebooks and paper sessions.`)
              : (data.ahead_note ?? "Nothing announced for this window yet.")}
          </EmptyState>
        </Card>
      )}
      {data && !empty && (
          <ActionsPicture marks={marks} today={data.today} region={region} cur={cur} aheadTotal={aheadN} onMore={() => loadPart("ahead")}
            count={countLine && <span data-testid="actions-count">{countLine}</span>}
            note={data.ahead.length === 0 && <span data-testid="ahead-note">{n ? "Nothing ahead meets the filters." : data.ahead_note ?? "Nothing announced with an ex-date ahead."}</span>}
            ahead={data.ahead.map((r) => ({ ...r, pct: share(r), now: quotes[r.symbol]?.price != null ? price(quotes[r.symbol]!.price!, cur) : r.last != null ? price(r.last, cur) : null }))}
            controls={<Pick label="Order by" value={f.sort} fallback="date" onChange={(v) => set({ sort: v })} options={Object.entries(SORT_NAME).map(([value, label]) => ({ value, label }))} />} />
      )}
      {data && <Behind page="corp" rows={[
        { id: "ahead", testId: "behind-ahead", name: "Coming up", count: aheadN, what: "amount or ratio, record date, price now, yield, market value", csv: fileRow("ahead", "Coming up"), body: () => table("ahead", "Coming up") },
        { id: "gone", icon: "calendar", tint: "purple", testId: "behind-gone", name: lookBack, count: goneN, what: "the same columns, for what has gone ex", csv: fileRow("recent", lookBack), body: () => table("recent", lookBack) },
        { id: "record", icon: "building", tint: "orange", tab: "One company's record", testId: "behind-record", name: "One company's whole record", count: record.data ? record.rows.length : null, what: region === "IN" ? "every dividend, bonus and split the exchange lists, for your tax filing" : "every dividend and split of the past three years, for your tax filing",
          csv: { name: `${record.symbol.toLowerCase()} corporate actions`, label: `Every action of ${record.symbol}`, columns: recordColumns(cur, record.symbol), rows: record.shown }, body: () => <CompanyRecordTable record={record} region={region} year={f.yr} kind={f.rk} set={(p) => set(p)} /> },
        { id: "made", name: "How these figures are made", what: "ex-date, record date and yield, in plain words", body: () => <HowMade>
          <p className="k-note">The ex-date is the first day the shares trade without the entitlement; the record date (on each row when it's another day) is when the company reads its list of holders. {data.note}{data.updated_at ? ` Updated ${ago(data.updated_at)}.` : ""}</p>
          <p className="k-note">The yield is one payment over the price now (the last close when no live price is in), not the year's; only dividends have one.</p>
          {data.ahead.length > 0 && data.ahead_note && <p className="k-note">{data.ahead_note}</p>}
          <p className="k-note">{region === "IN" ? "Company size is by rank in market value among the listed companies the app keeps, as for the screener: large is the 100 largest, mid the 101st to 250th, small the 251st to 500th, micro the rest. F&O stocks are the ones the exchange trades futures and options in, from its lot-size file." : "Company size is by market value: large $10 billion and up, mid $2 to 10 billion, small $300 million to 2 billion, micro under $300 million."}
            {(data.unknown_size ?? 0) > 0 && <span data-testid="cal-unsized"> {data.unknown_size} {data.unknown_size === 1 ? "company has" : "companies have"} no market value kept yet, so a size can't place {data.unknown_size === 1 ? "it" : "them"}.</span>}</p></HowMade> },
      ]} />}
    </div>
  );
}
