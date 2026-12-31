import { useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../lib/api";
import { useApp } from "../lib/app";
import { SCOPE_OPTIONS } from "../lib/companyScope";
import { sizeChoices } from "../lib/calendarWeeks";
import { eyebrowOf } from "../lib/eyebrow";
import { unreadLine, unreadSymbols } from "../lib/filingsText";
import { BY, flagTotals, FLAGS_ALLOWED, FLAGS_FILTERS, FLAGS_VIEW, heatOf, ORDERS, ownKinds, RANGES, SEVERE, SHADES, shortKind, spanName, STEPS, tallyWords, typedDays, type FlagGrid } from "../lib/flagWeeks";
import { asOf, marketTz, safeHref } from "../lib/format";
import { homeRegion } from "../lib/homeMarket";
import { REGION_NAME, screenCap, useRegion, type Region } from "../lib/research";
import { readSaved, useSaved } from "../lib/saved";
import { useCompanyScope } from "../lib/useCompanyScope";
import { useViewState } from "../lib/viewState";
import { SIZE_NAME, type Facets } from "../components/CalendarFilters";
import { FilingRow, SummaryLine, type FilingItem, type FilingSummary } from "../components/Filings";
import { RegionSwitch } from "../components/Research";
import { SaveButton, SavedList } from "../components/SavedSearches";
import { AlertPop, Behind, BehindPart, CalmHead, ColumnPick, filterChips, FilterBar, FindBox, HeatWeeks, HowMade, Key, Lead, parseCustom, Pick, PickMany, PictureWait, shownColumns, ViewControls, type HeatAt } from "../components/viz";
import { Badge, Card, CheckField, DataTable, EmptyState, ErrorState, PlanNote, Seg, Skeleton, usePhone, type Column } from "../components/kit";
import { Tag } from "../components/kit/blocks";
import { Figures } from "../components/invest/Figures";
import "./filings.css";
import "../components/invest/invest.css";

/* /research/filings: the red-flag filings of every company, or of the person's own stocks, in both markets. web246 (the owner's pick 50): each kind of flag week by week, the busier the
 * deeper; every filing with its document, and an Indian watchlist's companies one by one, are rows under it. Everything chosen is in the address, so a filtered list can be shared. */

interface FilingsOverview {
  rows: { symbol: string; summary: FilingSummary; flags: FilingItem[]; stale?: boolean; stored?: boolean; as_of?: string | null }[];
  problems: string[]; days: number; alerts: boolean; send_at: string;
  /** companies still being read when the answer went: asked again once, a few seconds later (DE-032) */
  reading?: string[];
}
/** How long the watchlist's red flags wait before asking again for the companies still being read. */
export const FILINGS_REREAD_MS = 6000;
/** How many times the page looks again by itself while companies are still being read. */
const FILINGS_LOOKS = 3;
interface AllItem { id: string; symbol: string; company: string | null; at: string; category: string; label: string; severity: "red" | "amber" | "info"; subject: string; url: string | null; copies?: number; sector?: string | null; cap?: number | null }
interface FlagType { id: string; label: string; severity: "red" | "amber"; count: number }
interface AllOut {
  region: Region; scope: "all" | "mine"; items: AllItem[]; total: number; page: number; pages: number; size: number; from: string; to: string; flag: string;
  companies: number; types: FlagType[]; as_of: string | null; updated_at: string | null; covers: string; note: string; watchlist: number | null;
  /** the picture's counts, the sizes and sectors on offer, and the first day kept */ grid?: FlagGrid | null; facets?: { sizes: Facets["sizes"]; sectors: Facets["sectors"] } | null; holds_from?: string;
}

const isoDay = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
const daysBack = (n: number) => { const d = new Date(); d.setDate(d.getDate() - n); return isoDay(d); };

/** An Indian watchlist's companies one by one, read from the exchange as the page opens, and the evening message about them. */
function useOneByOne(on: boolean) {
  const { fail, notify } = useApp();
  const [data, setData] = useState<FilingsOverview | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [tries, setTries] = useState(0);
  const looks = useRef(0), quiet = useRef(false);
  useEffect(() => {
    if (!on) return;
    const own = quiet.current;                 // the page's own look again: what is shown stays until the answer is here
    quiet.current = false;
    if (!own) { setBusy(true); setError(null); }
    api<FilingsOverview>("/research/filings").then(setData).catch((e) => { if (!own) setError((e as Error).message); }).finally(() => setBusy(false));
  }, [on, tries]);
  // the page opens on the evening's read and each company's own list is read behind it: up to three more looks pick them up (DE-032)
  useEffect(() => {
    if (!data?.reading?.length || looks.current >= FILINGS_LOOKS) return;
    looks.current += 1; quiet.current = true;
    const t = window.setTimeout(() => setTries((n) => n + 1), FILINGS_REREAD_MS);
    return () => window.clearTimeout(t);
  }, [data]);
  const toggleAlerts = async () => {
    if (!data) return;
    try {
      const r = await api<{ alerts: boolean }>("/research/filings/alerts", { method: "PUT", body: { on: !data.alerts } });
      setData({ ...data, alerts: r.alerts });
      notify(r.alerts ? `You'll get a message each evening (${data.send_at} IST) when a stock you hold or watch files a red flag.` : "Filing alerts off.");
    } catch (e) { fail(e); }
  };
  return { data, busy, error, retry: () => { looks.current = 0; quiet.current = false; setTries((n) => n + 1); }, toggleAlerts };
}

/** The companies whose list didn't answer: which of them show the evening's read, and which show nothing. */
function unread(data: FilingsOverview) {
  const coming = new Set(data.reading ?? []), shown = data.rows.filter((r) => r.stored).map((r) => r.symbol), all = unreadSymbols(data.problems);
  return { shown: shown.filter((x) => !coming.has(x)), left: all.filter((x) => !shown.includes(x) && !coming.has(x)), reading: all.filter((x) => coming.has(x)).length };
}

function OneByOne({ w }: { w: ReturnType<typeof useOneByOne> }) {
  const { data, busy, error, retry } = w;
  if (error) return <ErrorState title="The filings couldn't be read" action={{ label: "Try again", onClick: retry }}>{error}</ErrorState>;
  if (!data || busy) return <><Skeleton label="Reading each company's filings" lines={4} /><p className="k-note">Every company is read at once and this takes a few seconds. One that is slow to answer is left out for now, and said so below.</p></>;
  if (!data.rows.length && !data.problems.length) return <EmptyState title="No Indian stocks held or watched yet" action={{ label: "Find a company", to: "/research?region=IN" }}>Add your holdings, or open a company and press Watch: their filings show up here.</EmptyState>;
  const { shown, left, reading } = unread(data);
  return (
    <div className="fil-cos">
      {data.rows.map((r) => (
        <section key={r.symbol} aria-label={`${r.symbol}'s filings`}>
          <div className="fil-co"><h3><Link className="link" to={`/research/IN/${encodeURIComponent(r.symbol)}#filings`}>{r.symbol}</Link></h3>
            {r.stale && <Badge tone="plain">Last read, not refreshed</Badge>}{r.stored && <Badge tone="plain">From the evening's read{r.as_of ? ` (${asOf(r.as_of)})` : ""}</Badge>}
            <Link className="btn quiet sm" to={`/research/IN/${encodeURIComponent(r.symbol)}/deep`}>Full analysis</Link></div>
          {/* a row kept from the last good read says so before its counts: "0 red flags" under a company that was not read just now was a false all-clear (LIVE1A-039) */}
          {r.stale && <span className="k-small k-muted" data-testid="filings-not-refreshed">Not checked just now: the exchange's list didn't answer. What follows is from the last read, and may be missing newer filings.</span>}
          <SummaryLine s={r.summary} to={`/research/IN/${encodeURIComponent(r.symbol)}#filings`} rowsHaveFundRaise={!!r.summary.fund_raise_last && r.flags.some((i) => i.at.slice(0, 10) === r.summary.fund_raise_last!.slice(0, 10))} />
          {r.flags.length > 0 ? <div className="inv-rows">{r.flags.map((i) => <FilingRow key={i.id} i={i} />)}</div>
            /* the summary above already says "0 red flags, 0 to look closer at": only a company whose list came back empty although it counted some says it here (VR3-003) */
            : r.summary.red + r.summary.amber > 0 && <span className="k-small k-muted">Nothing flagged in the last {data.days} days.</span>}
        </section>))}
      {data.problems.length > 0 && (
        <p className="k-note" data-testid="filings-unread">
          {reading > 0 && <>{reading === 1 ? "One company's own list is" : `${reading} companies' own lists are`} being read from the exchange now; {reading === 1 ? "its row shows" : "their rows show"} the last read until then. </>}
          {left.length > 0 && <>{unreadLine(left)} </>}
          {shown.length > 0 && <>{shown.join(", ")}: the company's own list didn't answer just now, so {shown.length === 1 ? "its row shows" : "their rows show"} the red flags from the evening's read of every company. </>}
          <button type="button" className="btn quiet sm" onClick={retry}>Try again</button></p>)}
    </div>
  );
}

export function FilingsPage() {
  const { me, fail } = useApp();
  const phone = usePhone();
  const pro = !!me?.plan_info?.features?.filings;
  // opens on the reader's own market (India for an India reader), not the market a company was last looked up in; a market picked here stays in the address (R7O-003)
  const [region, setRegion] = useRegion(homeRegion());
  // which companies: the page's own choice in the address, else the account's (lib/companyScope: every company unless it said otherwise)
  const [scope, setScope] = useCompanyScope("view");
  const { view: f, set, reset } = useViewState("filings", FLAGS_VIEW, FLAGS_ALLOWED, ["q", "frm", "to"]);
  const IN = region === "IN", mine = scope === "mine", today = isoDay(new Date());
  const kinds = ownKinds(f.flag, region), flag = kinds.join(","), period = typedDays(f.range, f.frm, f.to, today), typed = parseCustom(period);
  const frm = typed?.kind === "dates" ? typed.from : daysBack(Number(period) || 90), to = typed?.kind === "dates" ? typed.to : "";
  const pickRegion = (r: Region) => { setData(null); setAt(null); setRegion(r); set({ flag: "", q: "", range: "90", frm: "", to: "", sector: "", region: r } as Partial<typeof FLAGS_VIEW>); };

  const [data, setData] = useState<AllOut | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [tries, setTries] = useState(0);
  const [at, setAt] = useState<HeatAt | null>(null);
  const [text, setText] = useState(f.q);
  useEffect(() => { if (!f.q) setText(""); }, [f.q]);          // the filters were reset (another market): so is the box
  useEffect(() => {
    const t = setTimeout(() => { if (text.trim() !== f.q) set({ q: text.trim() }); }, 300);
    return () => clearTimeout(t);
  }, [text]);   // eslint-disable-line react-hooks/exhaustive-deps

  // AUTO-LOAD (site87, owner: "why do we have double scrolls, then next page, worst UI"): one block sized to the screen, its rows scrolling
  // inside it, the server's next 25 asked for on their own as the reader nears its end; no Next page
  const [items, setItems] = useState<AllItem[]>([]);
  const [pageAt, setPageAt] = useState(1);
  const [loadingMore, setLoadingMore] = useState(false);
  const ask = (page: number, size: number, picture = false) => {
    const qs = new URLSearchParams({ region, scope, flag, frm, to, q: f.q, sev: f.sev, band: f.band, sector: f.sector, page: String(page), size: String(size), ...(picture ? { by: f.by === "band" ? "size" : f.by, step: f.step } : {}) });
    for (const [k, v] of [...qs]) if (!v) qs.delete(k);
    return api<AllOut>(`/research/redflags?${qs}`);
  };
  const filterKey = [region, scope, flag, frm, to, f.q, f.sev, f.band, f.sector, f.by, f.step, tries].join("|");
  useEffect(() => {
    if (!pro) return;
    let live = true;
    setError(null);
    ask(1, 25, true).then((x) => { if (live) { setData(x); setItems(x.items); setPageAt(1); setAt(null); } }).catch((e) => live && setError((e as Error).message));
    return () => { live = false; };
  }, [pro, filterKey]);   // eslint-disable-line react-hooks/exhaustive-deps
  // rel104: the scroll's end can fire twice before the busy state re-renders (CI asked for page 2 twice, then had no page 3): a ref holds the
  // load in flight and the page reached, so a second call while one runs asks for nothing
  const inFlight = useRef(false), pageRef = useRef(pageAt), keyRef = useRef(filterKey);
  pageRef.current = pageAt; keyRef.current = filterKey;
  const loadMore = () => {
    if (!data || inFlight.current || pageRef.current >= data.pages) return;
    const now = filterKey, next = pageRef.current + 1;
    inFlight.current = true;
    setLoadingMore(true);
    ask(next, 25)
      .then((x) => { if (now !== keyRef.current) return; setItems((cur) => { const seen = new Set(cur.map((r) => r.id)); return [...cur, ...x.items.filter((r) => !seen.has(r.id))]; }); pageRef.current = next; setPageAt(next); })
      .catch(() => undefined).finally(() => { inFlight.current = false; setLoadingMore(false); });
  };
  /** Every filing that meets the filters, for the file. */
  const every = async () => {
    try {
      const got: AllItem[] = [];
      for (let p = 1, pages = 1; p <= pages; p++) { const x = await ask(p, 500); pages = x.pages; got.push(...x.items); }
      return got;
    } catch (e) { fail(e); throw e; }
  };

  const own = useOneByOne(pro && mine && IN), saved = useSaved("filings", pro);
  const types = data?.types ?? [], typeName = (id: string) => types.find((t) => t.id === id)?.label ?? id;
  const kindOptions = types.map((t) => ({ value: t.id, label: `${t.label} (${t.count.toLocaleString("en-IN")})` }));
  const sizes = sizeChoices(SIZE_NAME).filter((o) => o.value === f.band || !data?.facets || o.value.split(",").every((id) => !id || (data.facets!.sizes.find((x) => x.id === id)?.count ?? 0) > 0));
  const sectorName = IN ? "Sector" : "Industry division", sectors = data?.facets?.sectors ?? [];
  const sectorOptions = [{ value: "", label: "Any" }, ...sectors.map((x) => ({ value: x.name, label: `${x.name} (${x.count.toLocaleString("en-IN")})` })), ...(f.sector && !sectors.some((x) => x.name === f.sector) ? [{ value: f.sector, label: f.sector }] : [])];
  const clear = () => { setText(""); reset([...FLAGS_FILTERS]); }, off = !pro;
  const chips = pro ? filterChips([{ label: "Dates", value: period, fallback: "90", options: RANGES, onRemove: () => set({ range: "90", frm: "", to: "" }) }, { label: "Kind", value: kinds.map(typeName), onRemove: () => set({ flag: "" }) },
    { label: "How serious", value: f.sev, options: SEVERE, onRemove: () => set({ sev: "" }) }, { label: "Company size", value: f.band, options: sizes, onRemove: () => set({ band: "" }) }, { label: sectorName, value: f.sector, options: sectorOptions, onRemove: () => set({ sector: "" }) },
    { label: "Find", value: f.q, onRemove: () => { setText(""); set({ q: "" }); } }]) : [];

  // R19: the filters as the address keeps them, and a name that says what they are ("India red flags · Pledges · Last 30 days")
  const saveParams = { region, view: scope, flag, range: typed ? "custom" : period, frm: typed ? f.frm : "", to: typed ? f.to : "", q: f.q, sev: f.sev, band: f.band, sector: f.sector };
  const saveName = [`${REGION_NAME[region]} red flags`, kinds.length ? kinds.map(typeName).join(", ") : "All types", ...chips.filter((c) => c.label !== "Kind" && c.label !== "Dates").map((c) => c.value),
    typed ? `${f.frm} to ${f.to || "today"}` : RANGES.find((x) => x.value === period)?.label].filter(Boolean).join(" · ");

  const cols: Column<AllItem>[] = [
    { key: "c", header: "Company", rowHeader: true, wrap: true, csv: (r) => (r.company && r.company !== r.symbol ? `${r.symbol}, ${r.company}` : r.symbol), cell: (r) => (
      <><Link className="link" to={`/research/${region}/${encodeURIComponent(r.symbol)}#filings`}><b>{r.symbol}</b></Link>
        {r.company && r.company !== r.symbol && <span className="k-sub-line">{r.company}</span>}</>) },
    { key: "d", header: "Filed", csv: (r) => r.at.replace("T", " "), cell: (r) => <><span className="k-nowrap">{asOf(r.at.slice(0, 10)) ?? "–"}</span>{r.at.includes("T") && <span className="k-sub-line">{r.at.slice(11, 16)}</span>}</> },
    { key: "f", header: "Flag", wrap: true, lead: true, csv: (r) => r.label, cell: (r) => <Tag tint={r.severity === "red" ? "red" : "gold"}>{r.label}</Tag> },
    { key: "h", header: "How serious", csvOnly: true, cell: (r) => (r.severity === "red" ? "Red flag" : "Worth a closer look") },
    { key: "s", header: "What it says", wrap: true, csv: (r) => r.subject, cell: (r) => (
      <>{r.subject}{(r.copies ?? 1) > 1 && <span className="k-note"> · listed {r.copies} times by the exchange</span>}{r.url && <span className="k-sub-line"><a className="btn quiet sm" href={safeHref(r.url)} target="_blank" rel="noopener noreferrer">Open the filing</a></span>}</>) },
    { key: "l", header: "The filing", csvOnly: true, cell: (r) => r.url ?? "" },
    { key: "sec", header: sectorName, wrap: true, cell: (r) => r.sector ?? <span className="k-muted">–</span>, csv: (r) => r.sector ?? "" },
    { key: "cap", header: "Market value", numeric: true, cell: (r) => (r.cap != null ? screenCap(r.cap, region) : <span className="k-muted">–</span>), csv: (r) => r.cap ?? "" },
  ];
  const EXTRA = ["sec", "cap"];

  const g = data?.grid ?? null;
  const heat = useMemo(() => (g ? heatOf(g, f.shade, f.order, (r) => (g.by === "size" ? (r.id ? `${SIZE_NAME[r.id] ?? r.id} companies` : "Size not known") : g.by === "sector" && !r.id ? `${sectorName} not known` : g.by === "kind" ? shortKind(r.label) : r.label)) : null), [g, f.shade, f.order]);   // eslint-disable-line react-hooks/exhaustive-deps
  const totals = useMemo(() => (g ? flagTotals(g) : null), [g]);
  const picked = at && heat ? { row: heat.rows.find((r) => r.id === at.row), i: heat.cols.findIndex((c) => c.id === at.col) } : null;
  const cell = picked?.row && picked.i >= 0 ? { row: picked.row, col: heat!.cols[picked.i], of: g!.cols[picked.i], facts: picked.row.cells[picked.i].facts } : null;
  /** The filings of the square pressed, in the list under the picture: its kind (or sector, size, company) and its days as the page's own filters. */
  const showThem = () => {
    if (!cell) return;
    const id = cell.row.id, how = g!.by === "kind" ? { flag: id } : g!.by === "sector" ? { sector: id } : g!.by === "size" ? { band: id } : { q: id };
    if ("q" in how) setText(id);
    const patch = { ...how, range: "custom", frm: cell.of.from, to: cell.of.to, open: "filings" };
    set(patch as Partial<typeof FLAGS_VIEW>);
  };
  const none = g?.by === "kind" && !kinds.length ? types.filter((t) => t.count === 0 && (!f.sev || t.severity === f.sev)).map((t) => shortKind(t.label)) : [];
  const step = { day: "day", week: "week", month: "month" }[g?.step ?? "week"], what = IN ? "What companies told the exchange that is worth a closer read: fund raises, pledges, resignations, defaults." : "What S&P 500 companies told the SEC in a Form 8-K that is worth a closer read: bankruptcy, delisting, auditor and officer changes.";
  const counts = IN
    ? "Fund raises (QIP, preferential, rights, warrants), promoter pledges, auditor and director resignations, defaults, regulator action and rating downgrades. The last 3 months of the stocks you hold and watch, or the latest from every company."
    : "Bankruptcy, a delisting notice, a change of auditor, financial statements that can no longer be relied on, and director or officer changes. Your stocks (watchlist, holdings, notebooks and paper sessions), or the latest from every S&P 500 company.";
  const nobody = mine && data?.watchlist === 0, late = own.data && own.data.problems.length ? unread(own.data) : null;
  const byName = BY.find((b) => b.value === f.by)!.label.toLowerCase();
  return (
    <div className="k-page">
      <CalmHead eyebrow={eyebrowOf("/research/filings")} title="Filings and red flags" asOf={data?.updated_at ?? null} asOfPending={pro && !data && !error} asOfTz={marketTz(region)} info={<>{what} {counts}</>} infoLabel="What counts">
        <RegionSwitch region={region} setRegion={pickRegion} short />
        <Seg label="Which companies" value={scope} onChange={(v) => { setAt(null); setScope(v, (p) => p.delete("page")); }} options={SCOPE_OPTIONS} />
        {pro && mine && IN && <AlertPop text={own.data?.alerts ? "Messages on" : "Message me"} on={!!own.data?.alerts} label="Red flag messages" testId="filings-alert">
          <CheckField checked={!!own.data?.alerts} disabled={!own.data} onChange={own.toggleAlerts} label="Message me each evening when a stock I hold or watch files a red flag or something to look closer at" />
          <p className="k-note">Checked once a day{own.data ? ` at ${own.data.send_at} IST` : ", in the evening"}, for the Indian stocks in your holdings and your watchlist. Sent by phone notification, Telegram or email, whichever you set up in Settings.</p></AlertPop>}
        {pro && <SaveButton kind="filings" label="Save these filters" name={saveName} params={saveParams} snap={() => readSaved({ kind: "filings", params: saveParams })} />}
      </CalmHead>
      {pro && <Lead ready={!!data || !!error} testId="filings-count">{data && !nobody ? `${tallyWords(data.total, data.companies, null)}${mine ? " of yours" : ""}, ${asOf(data.from)} to ${asOf(data.to)}.` : ""}</Lead>}
      <FilterBar onReset={clear} chips={chips}>
        <Pick label="Dates" value={pro ? period : "90"} fallback="90" disabled={off} onChange={(v) => { const c = parseCustom(v); set(c?.kind === "dates" ? { range: "custom", frm: c.from, to: c.to } : { range: v, frm: "", to: "" }); }} options={RANGES}
          custom={{ kind: "dates", min: data?.holds_from, max: today }} />
        <PickMany label="Kind" all={types.length ? `All ${types.length}` : "All"} options={kindOptions} on={kinds} onChange={(v) => set({ flag: v.join(",") })} disabled={off} testId="filings-kinds" />
        <Pick label="How serious" value={pro ? f.sev : ""} fallback="" disabled={off} onChange={(v) => set({ sev: v })} options={SEVERE} />
        <Pick label="Company size" value={pro ? f.band : ""} fallback="" disabled={off} onChange={(v) => set({ band: v })} options={sizes} />
        <Pick label={sectorName} value={pro ? f.sector : ""} fallback="" disabled={off} onChange={(v) => set({ sector: v })} options={sectorOptions} />
        {pro && <FindBox key={region} label="Find a company" value={text} onChange={setText} testId="filings-find" />}
      </FilterBar>
      {!pro && me && <PlanNote>Red flags for your whole watchlist, with an evening alert, and the latest red flags across every company are on the Basic plan. Each company's own page shows its red flags on every plan.</PlanNote>}
      {!pro ? null : error ? <ErrorState title="The red flags couldn't be read" action={{ label: "Try again", onClick: () => setTries((n) => n + 1) }}>{error}</ErrorState>
        : !data ? <Card className="viz-card"><PictureWait high={phone ? 900 : 560} label="Opening the stored filings" /></Card>
        : nobody ? <Card><EmptyState title={`No ${REGION_NAME[region]} stocks yet`} action={{ label: "Find a company", to: `/research?region=${region}` }}>Open a company and press Watch, or add your holdings: their red flags show up here.</EmptyState></Card>
        : !data.total || !heat || !g ? <Card><EmptyState title="Nothing matches these filters" action={chips.length ? { label: "Clear filters", onClick: clear } : undefined}>{`${asOf(data.from)} to ${asOf(data.to)}.`}</EmptyState></Card>
        : (
          <Card className="viz-card inv-board" label={`Each ${byName}, ${step} by ${step}`} testId="filings-picture">
            <Figures label="The filings in figures" cols={4} figures={[{ label: "Filings", value: data.total.toLocaleString("en-IN"), note: `from ${data.companies.toLocaleString("en-IN")} ${data.companies === 1 ? "company" : "companies"}`, icon: "list", tint: "blue" },
              { label: "Red flags", value: totals!.red.toLocaleString("en-IN"), note: "the more serious", icon: "flag", tint: "red", tone: totals!.red ? "down" : undefined }, { label: "Worth a closer look", value: totals!.amber.toLocaleString("en-IN"), note: IN ? "resignations, ratings and more" : "officers, directors and more", icon: "warn", tint: "gold", tone: totals!.amber ? "gold" : undefined },
              { label: `Busiest ${step}`, value: (totals!.busiest?.count ?? 0).toLocaleString("en-IN"), note: totals!.busiest ? spanName(totals!.busiest) : "none", icon: "calendar", tint: "orange" }]} />
            <div className="viz-part">
              <div className="viz-headline"><h2>{`Each ${byName}, ${step} by ${step}`}</h2>
                <ViewControls label="How the filings are drawn">
                  <Pick label="Rows" value={f.by} fallback="kind" onChange={(v) => set({ by: v })} options={BY} />
                  <Pick label="Columns" value={f.step} fallback="" onChange={(v) => set({ step: v })} options={STEPS} />
                  <Pick label="Shade by" value={f.shade} fallback="filed" onChange={(v) => set({ shade: v })} options={SHADES} />
                  <Pick label="Order" value={f.order} fallback="red" onChange={(v) => set({ order: v })} options={ORDERS} />
                </ViewControls></div>
              <HeatWeeks label={`Each ${byName}, ${step} by ${step}: ${f.shade === "companies" ? "companies" : "filings"}`} all={`All of them, each ${step}`} cols={heat.cols} rows={heat.rows} at={at} onAt={setAt} />
              <div className="fil-foot"><div className="fil-key">{g.by === "kind" ? <Key items={[...(heat.rows.some((r) => r.tone === "down") ? [{ tone: "down" as const, text: "Red flag" }] : []), ...(heat.rows.some((r) => r.tone === "gold") ? [{ tone: "gold" as const, text: "Worth a closer look" }] : [])]} />
                : <Key items={[{ tone: "blue", text: f.shade === "companies" ? "Companies that filed" : "Filings, red flags and the rest" }]} />}<span className="k-note">the deeper, the busier</span></div>
              <p className="fil-say" role="status" data-testid="filings-cell">{cell ? <><b>{cell.row.name}</b>, {spanName(cell.of)}: {cell.facts}. {cell.row.id && cell.row.id !== "*" && <button type="button" className="link" onClick={showThem}>Show {cell.row.cells[picked!.i].n === 1 ? "it" : "them"} in the list</button>}</> : "Press a square for its filings."}</p></div>
              {none.length > 0 && <p className="k-note" data-testid="filings-none">None in these days: {none.join(", ")}.</p>}
            </div>
          </Card>)}
      {pro && data && <Behind page="filings" rows={[
        !nobody && { id: "filings", testId: "filings-list", open: "wide", name: mine ? "Every filing of yours" : "Every filing", count: data.total, what: "every filing, newest first, with its document",
          csv: items.length ? { name: "red-flag filings", label: "Red-flag filings", columns: shownColumns(cols, f.cols, EXTRA), rows: items, all: every } : null,
          body: () => <BehindPart label={mine ? "Every filing of yours" : "Every filing"} tools={<ColumnPick all={cols} value={f.cols} onChange={(v) => set({ cols: v })} extra={EXTRA} />}>
            <DataTable stack label="Red-flag filings, newest first" rows={items} rowKey={(r) => r.id} empty="Nothing matches these filters." columns={shownColumns(cols, f.cols, EXTRA)}
              more={{ total: data.pages > pageAt ? Math.max(data.total, items.length + 1) : items.length, load: loadMore, busy: loadingMore, noun: "filings" }} /></BehindPart> },
        mine && IN && { id: "one-by-one", icon: "people", tint: "blue", testId: "filings-one-by-one", name: "Your companies, one by one", tab: "One by one", count: own.data?.rows.length ?? null,
          what: own.error ? "couldn't be read just now" : !own.data ? "being read from the exchange" : late && late.reading ? `${late.reading} being read from the exchange` : late && late.left.length ? `${late.left.length} couldn't be read just now` : late ? "some from the evening's read" : `each one's last ${own.data.days} days, read just now`,
          body: () => <OneByOne w={own} /> },
        !!saved.items?.length && { id: "saved", testId: "filings-saved", name: "Your saved filters", tab: "Saved", count: saved.items.length, what: "open one, or read it again and see what changed", body: () => <SavedList kind="filings" id="saved-filings" title="Your saved filters" bare /> },
        { id: "made", name: "How these flags are made", what: "what counts, when it is read, and what a label means", body: () => <HowMade>
          <p className="k-note">{what} {counts}</p>
          <p className="k-note">{data.covers}. {data.as_of ? `Read through ${asOf(data.as_of, { tz: marketTz(region) })}. ` : ""}Filings are read once a day in the evening, so today's may not be in yet. They are kept from {asOf(data.holds_from)}.</p>
          <p className="k-note">Weeks are counted back from the last day, so the newest is a whole one. A filing the exchange listed more than once is counted once. A square is as deep as it is busy beside the others of its colour, or beside its own row's.</p></HowMade> },
      ]} />}
      <p className="k-note inv-text">
        {IN ? "From the companies' own filings with the exchange. Labels come from fixed keyword rules; a label is a reason to read the filing, not a verdict on the company, and nothing here is investment advice."
          : "From the Form 8-K items companies file with the SEC. The label names the item; it is a reason to read the filing, not a verdict on the company, and nothing here is investment advice."}
      </p>
    </div>
  );
}
