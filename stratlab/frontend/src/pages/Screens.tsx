import { paced } from "../lib/addressGuard";
import { Fragment, Suspense, lazy, useCallback, useEffect, useMemo, useRef, useState, type CSSProperties, type MutableRefObject, type ReactNode } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { useApp } from "../lib/app";
import { lastHead, lastLine } from "../lib/lastPrice";
import { asOf, latestDue, marketTz, pct, price, ratio } from "../lib/format";
import { REGION_NAME, marginText, screenCap, screenNum, useRegion, type Region } from "../lib/research";
import {
  NO_FILTERS, conditionCount, screensApi, staleNote, type Bound, type Filters, type RangeId, type SavedPage, type ReadyScreen, type SavedScreen,
  type ScreenMeta, type ScreenResult, type ScreenRow,
} from "../lib/screens";
import { RegionSwitch } from "../components/Research";
import { ReadyScreens } from "../components/invest/ReadyScreens";
import { Box } from "../components/kit/blocks";
import { screenFromQuery, screenQuery, withParams } from "../lib/investUi";
import { Star, Trash } from "../components/Icons";
import { FILTER_GROUPS, FilterGroups, PIC_DEFAULT, PictureControls, RangeFilters, ScreenPicture, limitText, picColumns, rangeName, type Draft } from "../components/ScreenPicture";
import { CalmHead, FilterBar, Pick, PickMenu, PopButton, filterChips } from "../components/viz";
import { asFormula } from "../lib/screenFormula";
import { useViewState } from "../lib/viewState";
import type { Spread } from "../lib/scatter";
import { isOwn, MOST_PERIODS, ownId, ownList, ownName, type OwnPeriod } from "../lib/screenPeriod";
import { SurvBadges } from "../components/Surveillance";
import { useMoreColumns } from "../components/MoreColumns";
import {
  Card, CardHead, CsvButton, CheckField, ConfirmDialog, DataTable, EmptyState, ErrorState, Field, Notice, PlanNote, Seg, Signed, Skeleton,
  type Column,
} from "../components/kit";
import { limitLine, planIdOf } from "../lib/lockText";
import { comparePage, MOST as MOST_COMPARED } from "../lib/compareDeck";

type Col = { id: keyof ScreenRow; label: string; short?: string; cell: (r: ScreenRow, region: Region) => ReactNode; india?: boolean; text?: boolean };

const num = screenNum;
const cap = screenCap;

/** A move tinted by its size (Release 241): the figure keeps its sign, the tint is a second way to read it. `far`: the move that is fully tinted. */
const tint = (v: number, far: number) => ({ "--tone": v < 0 ? "var(--down)" : "var(--up)", "--k": v === 0 ? "0%" : `${Math.round(8 + Math.min(1, Math.abs(v) / far) * 34)}%` }) as CSSProperties;
const heat = (v: number | null | undefined, far: number) => (v == null ? "–" : <span className="scr-heat" style={tint(v, far)}>{pct(v)}</span>);

const COLS: Col[] = [
  { id: "name", label: "Company", cell: (r) => r.name, text: true },
  { id: "market_cap", label: "Market value", cell: (r, g) => cap(r.market_cap, g) },
  // Release 241: the moves the picture and the filters use, beside the size (the sector is under the company's name)
  { id: "chg_1m", label: "1-month change", short: "1 month", cell: (r) => heat(r.chg_1m, 20) },
  { id: "chg_3m", label: "3-month change", short: "3 months", cell: (r) => heat(r.chg_3m, 40) },
  { id: "chg_1y", label: "1-year change", short: "1 year", cell: (r) => heat(r.chg_1y, 120) },
  { id: "price", label: "Last close", cell: (r, g) => (r.price == null ? "–" : price(r.price, g === "IN" ? "INR" : "USD")) },
  { id: "from_high", label: "vs 52-week high", cell: (r) => (r.from_high == null ? "–" : pct(r.from_high)) },
  { id: "sector", label: "Sector", cell: (r) => r.sector ?? "–", text: true },
  { id: "vol_x", label: "Volume against its average", short: "Volume, × average", cell: (r) => ratio(r.vol_x) },
  { id: "sales_cagr_3y", label: "Revenue growth, 3y", cell: (r) => (r.sales_cagr_3y == null ? "–" : <Signed value={r.sales_cagr_3y}>{pct(r.sales_cagr_3y)}</Signed>) },
  { id: "sales_cagr_5y", label: "Revenue growth, 5y", cell: (r) => (r.sales_cagr_5y == null ? "–" : <Signed value={r.sales_cagr_5y}>{pct(r.sales_cagr_5y)}</Signed>) },
  { id: "profit_cagr_3y", label: "Profit growth, 3y", cell: (r) => (r.profit_cagr_3y == null ? "–" : <Signed value={r.profit_cagr_3y}>{pct(r.profit_cagr_3y)}</Signed>) },
  { id: "profit_cagr_5y", label: "Profit growth, 5y", cell: (r) => (r.profit_cagr_5y == null ? "–" : <Signed value={r.profit_cagr_5y}>{pct(r.profit_cagr_5y)}</Signed>) },
  { id: "net_margin", label: "Net margin", cell: (r) => num(r.net_margin, 1, "%") },
  { id: "opm", label: "EBITDA margin", cell: (r) => marginText(r.opm) },
  { id: "debt_equity", label: "Debt to equity", cell: (r) => ratio(r.debt_equity) },
  { id: "roe", label: "ROE (last year)", cell: (r) => num(r.roe, 1, "%") },
  { id: "roce", label: "ROCE", cell: (r) => num(r.roce, 1, "%") },
  { id: "div_yield", label: "Dividend yield", cell: (r) => num(r.div_yield, 2, "%") },
  { id: "pe", label: "P/E", cell: (r) => num(r.pe, 1) },
  { id: "promoters", label: "Promoter holding", india: true, cell: (r) => (r.promoters == null ? "–" : num(r.promoters, 1, "%")) },
  { id: "stage", label: "Stage", cell: (r) => (r.stage == null ? "–" : String(r.stage)) },
  { id: "red_flags", label: "Red-flag filings (3 months)", short: "Red flags", cell: (r) => (r.red_flags == null ? "–" : String(r.red_flags)) },
];

const toDraft = (f: Filters): Draft => Object.fromEntries(Object.entries(f.ranges).map(([k, b]) =>
  [k, { min: b?.min == null ? "" : String(b.min), max: b?.max == null ? "" : String(b.max) }]));
/** The typed bounds as numbers; a box that isn't a number yet is left out (and marked). */
function fromDraft(d: Draft): { ranges: Partial<Record<RangeId, Bound>>; bad: Set<string> } {
  const ranges: Partial<Record<RangeId, Bound>> = {}, bad = new Set<string>();
  for (const [k, v] of Object.entries(d) as [RangeId, { min: string; max: string }][]) {
    const read = (s: string, side: string) => {
      const t = s.trim().replace(/,/g, "");
      if (!t) return null;
      const n = Number(t);
      if (!Number.isFinite(n)) { bad.add(`${k}.${side}`); return null; }
      return n;
    };
    const b = { min: read(v.min, "min"), max: read(v.max, "max") };
    // "at least 50, at most 10" can't be met: said under the boxes, and the screen says so instead of its last list (DE-010)
    if (b.min != null && b.max != null && b.min > b.max) bad.add(`${k}.order`);
    if (b.min != null || b.max != null) ranges[k] = b;
  }
  return { ranges, bad };
}

/** How many rows were on the page for a screen (its address), so Back loads as many again (review 5c). */
const LOADED_KEY = "stratlab.screens.loaded";
function loadedFor(key: string): number {
  try { const v = JSON.parse(sessionStorage.getItem(LOADED_KEY) || "{}"); return v.key === key && Number(v.n) > 0 ? Number(v.n) : 0; } catch { return 0; }
}
function rememberLoaded(key: string, n: number) {
  try { sessionStorage.setItem(LOADED_KEY, JSON.stringify({ key, n })); } catch { /* storage off: Back shows the first rows */ }
}

/** Companies filtered by plain facts, in a table. No ranking, scores or picks: the user's own conditions, sorted
 * by market value (the largest first) or by the column they choose. */
// feat108: the formula view, loaded only when it is opened (the Screener's own first load doesn't carry it)
const FormulaScreen = lazy(() => import("./FormulaScreen"));
const VIEWS = [{ value: "figures", label: "Filters" }, { value: "formula", label: "Formula" }, { value: "backtest", label: "Backtest" }];

/** The Screener: the fixed filters (Figures), a formula (feat108), or what the formula would have done (picture 73), picked by ?view= so a link opens any. */
export function ScreensPage() {
  const [params, setParams] = useSearchParams();
  const asked = params.get("view"), view = asked === "formula" || asked === "backtest" ? asked : "figures";
  // Backtest from the filters takes them along, written as a formula: the filters say how (toTest); with none set it opens on the starting formula
  const toTest = useRef<(() => boolean) | null>(null);
  if (view !== "figures") toTest.current = null;
  const pickView = (v: string) => { if (v === "backtest" && toTest.current?.()) return; setParams(v === "figures" ? new URLSearchParams() : new URLSearchParams({ view: v }), { replace: false }); };
  const viewSwitch = <Seg label="Screen with" value={view} onChange={pickView} options={VIEWS} />;
  return view === "figures" ? <FiguresScreen viewSwitch={viewSwitch} toTest={toTest} /> : <FormulaView viewSwitch={viewSwitch} view={view} />;
}

function FormulaView({ viewSwitch, view }: { viewSwitch: ReactNode; view: "formula" | "backtest" }) {
  const [region, setRegion] = useRegion();
  const switches = <>{viewSwitch}<RegionSwitch short region={region} setRegion={setRegion} /></>;
  return (
    <div className="k-page">
      <Suspense fallback={<><CalmHead eyebrow="Invest · Screener" title={view === "backtest" ? "What this screen would have done" : "Screen with a formula"} lede={view === "backtest" ? <>&nbsp;</> : undefined}>{switches}</CalmHead><Card><Skeleton label="Opening the formula screener" lines={4} /></Card></>}>
        <FormulaScreen region={region} onRegion={setRegion} switches={switches} view={view} />
      </Suspense>
    </div>
  );
}

const SHOW = [{ value: "picture", label: "Picture" }, { value: "list", label: "List" }];
const PIC_ALLOWED = { show: ["picture", "list"], group: ["", "more", ...FILTER_GROUPS.map((g) => g.id)] };

function FiguresScreen({ viewSwitch, toTest }: { viewSwitch: ReactNode; toTest: MutableRefObject<(() => boolean) | null> }) {
  const { fail, notify, me } = useApp();
  const nav = useNavigate();
  const [region, setRegion] = useRegion();
  const [params, setParams] = useSearchParams();
  // the conditions and the sort are kept in the address (replaced, not pushed), so Back from a company returns to this screen
  const [start] = useState(() => screenFromQuery(params, NO_FILTERS));
  const [read, setMeta] = useState<ScreenMeta | null>(null);
  const [filters, setFilters] = useState<Filters>(start.filters);
  const [draft, setDraft] = useState<Draft>(() => toDraft(start.filters));
  const [picks, setPicks] = useState<{ region: Region; symbol: string }[]>([]);    // feat207cmp: the companies ticked to compare
  const [sort, setSort] = useState(start.sort);               // the largest companies first (R5O-012)
  const [desc, setDesc] = useState(start.desc);
  const [out, setOut] = useState<ScreenResult | null>(null);
  const [rows, setRows] = useState<ScreenRow[]>([]);
  const first = useRef(0);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [metaTries, setMetaTries] = useState(0);              // one more with each "Try again": the filters' own list can fail alone (LIVE2-020)
  const [metaError, setMetaError] = useState<string | null>(null);
  const [ready, setReady] = useState<ReadyScreen[] | null>(null);      // the ready screens and their counts; without them the page still filters
  const [saved, setSaved] = useState<SavedPage | null>(null);
  const [open, setOpen] = useState<SavedScreen | null>(null);
  const [name, setName] = useState("");
  const [weekly, setWeekly] = useState(false);
  const [saving, setSaving] = useState(false);
  const [saves, setSaves] = useState(0);                        // one more with each save: the small box shuts
  const [dropping, setDropping] = useState<SavedScreen | null>(null);
  // Release 241: what places, sizes and colours the circles, kept in the address and on this device; where every company sits on each figure
  const pic = useViewState("screener", PIC_DEFAULT, PIC_ALLOWED);
  const picCols = picColumns(pic.view).join(",");
  // the reader's own periods ("Custom…"): those added, and any a limit, the sort or the picture stands on (a saved screen, a shared link)
  const own = ownList([pic.view.own, ...Object.keys(draft).filter((k) => draft[k as RangeId]!.min || draft[k as RangeId]!.max), sort, picCols].join(",")).join(",");
  const owns = useMemo(() => ownList(own), [own]);
  const meta = useMemo(() => read && { ...read, ranges: [...read.ranges, ...owns.map((id) => ({ id, label: ownName(id), unit: "%" as const, help: "The last close by the end of those days against the last close by their start, from the daily closes StratLab keeps. A stock listed later, or with no recent closes, has none." }))] }, [read, owns]);
  const [spreads, setSpreads] = useState<Partial<Record<RangeId, Spread>> | null>(null);
  /** the reader's own periods the spreads above were asked with: one added since is still on its way, not without a picture */
  const [spreadsOf, setSpreadsOf] = useState("");
  const seq = useRef(0);

  const { ranges, bad } = useMemo(() => fromDraft(draft), [draft]);
  const current: Filters = useMemo(() => ({ ...filters, ranges }), [filters, ranges]);
  const query = useMemo(() => screenQuery({ filters: current, sort, desc }, NO_FILTERS), [current, sort, desc]);
  // a slider being pulled changes the screen many times a second: the address follows at most twice a second (Safari refuses more, and the page fell over)
  const [write] = useState(() => paced());
  useEffect(() => {
    const next = withParams(params, query);
    if (next !== params) write(() => setParams(next, { replace: true })); else write.stop();
    return write.stop;
  }, [query, params, setParams, write]);
  // the rows a Back should load again: as many as were shown for this same screen (read once, on opening)
  const screenKey = `${region}?${new URLSearchParams(Object.entries(query).filter(([, v]) => v != null) as [string, string][])}`;
  const restore = useRef(loadedFor(screenKey));

  useEffect(() => {
    // another market's screen has other columns and other stocks: the old result goes, and a run still on its way for the old market is dropped
    seq.current++; setOut(null); setRows([]);
    setMeta(null); setMetaError(null);
    setSpreads(null);
    screensApi.meta(region).then(setMeta).catch((e) => { setMetaError((e as Error).message); setError((e as Error).message); });
  }, [region, metaTries]);
  useEffect(() => {
    let on = true;            // without it the boxes still filter
    screensApi.spread(region, own ? own.split(",") : []).then((x) => { if (on) { setSpreads(x.measures); setSpreadsOf(own); } }).catch(() => { if (on && own) { setSpreads((was) => was ?? {}); setSpreadsOf(own); } });
    return () => { on = false; };
  }, [region, metaTries, own]);
  useEffect(() => { let on = true; setReady(null); screensApi.ready(region).then((x) => { if (on) setReady(x.screens); }).catch(() => { if (on) setReady([]); }); return () => { on = false; }; }, [region, metaTries]);
  useEffect(() => { screensApi.saved().then(setSaved).catch(() => undefined); }, []);

  const run = useCallback((offset = 0) => {
    const n = ++seq.current;
    setLoading(true);
    screensApi.run(region, current, sort, desc, offset, picCols.split(","), own ? own.split(",") : [])
      .then((r) => {
        if (n !== seq.current) return;
        if (!offset) first.current = r.rows.length;          // the first page's size, where "Show less" goes back to
        setOut((was) => (offset && was?.points ? { ...r, points: was.points } : r)); setRows((old) => (offset ? [...old, ...r.rows] : r.rows)); setError(null);
        const shown = offset + r.rows.length;
        // back on a screen that had more rows showing: the next page is asked for until they are all there again
        if (restore.current > shown && shown < r.total && r.rows.length) { runRef.current(shown); return; }
        restore.current = 0;
        rememberLoaded(screenKey, shown);
      })
      // a screen that can't run shows why where the list was, not under the last list's rows (DE-010)
      .catch((e) => { if (n === seq.current) { restore.current = 0; setError((e as Error).message); setOut(null); setRows([]); } })
      .finally(() => { if (n === seq.current) setLoading(false); });
  }, [region, current, sort, desc, screenKey, picCols, own]);
  const runRef = useRef(run);
  runRef.current = run;
  // a short pause after each change, so typing a number runs the screen once
  useEffect(() => { const t = setTimeout(() => run(0), 350); return () => clearTimeout(t); }, [run]);

  const pickRegion = (r: Region) => { setRegion(r); setFilters(NO_FILTERS); setDraft({}); setOpen(null); };
  const toggle = <K extends "sector" | "cap" | "stage">(key: K, v: Filters[K][number]) =>
    setFilters((f) => {
      const list = f[key] as (string | number)[];
      return { ...f, [key]: list.includes(v) ? list.filter((x) => x !== v) : [...list, v] };
    });
  const setBound = (k: RangeId, side: "min" | "max", v: string) =>
    setDraft((d) => ({ ...d, [k]: { min: d[k]?.min ?? "", max: d[k]?.max ?? "", [side]: v } }));
  const addOwn = (id: OwnPeriod | null, patch: Partial<typeof pic.view> = {}) => {
    if (!id) return;
    if (!owns.includes(id) && owns.length >= MOST_PERIODS) { notify(`A screen takes up to ${MOST_PERIODS} periods of your own. Remove one first.`); return; }
    pic.set({ ...patch, own: ownList([own, id].join(",")).join(",") });
  };
  const dropOwn = (id: OwnPeriod) => {
    setDraft((d) => { const n = { ...d }; delete n[id]; return n; });
    if (sort === id) { setSort("market_cap"); setDesc(true); }
    const v = pic.view;
    pic.set({ own: owns.filter((x) => x !== id).join(","), ...(v.x === id ? { x: PIC_DEFAULT.x } : {}), ...(v.y === id ? { y: PIC_DEFAULT.y } : {}), ...(v.colour === id ? { colour: PIC_DEFAULT.colour } : {}) });
  };
  const clear = () => { setFilters(NO_FILTERS); setDraft({}); setSort("market_cap"); setDesc(true); setOpen(null); const v = pic.view; pic.set({ own: "", ...(isOwn(v.x) ? { x: PIC_DEFAULT.x } : {}), ...(isOwn(v.y) ? { y: PIC_DEFAULT.y } : {}), ...(isOwn(v.colour) ? { colour: PIC_DEFAULT.colour } : {}) }); };
  const sortBy = (id: string) => { if (sort === id) setDesc((d) => !d); else { setSort(id); setDesc(false); } };

  const load = (s: SavedScreen) => {
    if (s.region !== region) setRegion(s.region);
    setFilters({ ...NO_FILTERS, ...s.filters }); setDraft(toDraft(s.filters)); setSort(s.sort); setDesc(s.desc);
    setOpen(s); setName(s.name); setWeekly(s.notify);
  };
  const save = async (asNew: boolean) => {
    if (!name.trim()) { notify("Give the screen a name first."); return; }
    setSaving(true);
    try {
      const r = await screensApi.save({ name: name.trim(), region, filters: current, sort, desc, notify: weekly }, asNew ? undefined : open?.id);
      setSaved(r); setOpen(r.screen);
      notify(asNew ? `Saved “${r.screen.name}”.` : `Updated “${r.screen.name}”.`);
      setSaves((x) => x + 1);
    } catch (e) { fail(e); } finally { setSaving(false); }
  };
  // asked first (R62-011): one tap on the bin took a saved screen and its weekly email with it
  const remove = async (s: SavedScreen) => {
    try { setSaved(await screensApi.remove(s.id)); if (open?.id === s.id) setOpen(null); notify(`Deleted “${s.name}”.`); } catch (e) { fail(e); } finally { setDropping(null); }
  };

  // the US column is a kind of business read off the company's SEC industry (us149: Semiconductors, Software, Banks), not a market sector (R13S-015)
  const sectorName = region === "US" ? "Industry" : "Sector";
  const moved: Col[] = owns.map((id) => ({ id, label: ownName(id), cell: (r) => heat(r[id], 120) }));
  const priceHead = lastHead(out?.rows ?? []);
  const at = COLS.findIndex((c) => c.id === "price");
  const cols = [...COLS.slice(0, at), ...moved, ...COLS.slice(at)].filter((c) => !c.india || region === "IN").map((c) => (c.id === "sector" ? { ...c, label: sectorName, short: region === "US" ? "Industry" : undefined } : c.id === "price" ? { ...c, label: priceHead } : c));
  const full = !!saved && saved.count >= saved.limit;
  const help = meta?.help ?? {};
  // the first seven columns (and the one sorted by) fit a laptop; the rest are one click away
  const more = useMoreColumns("screens", Math.max(0, cols.length - owns.length - 7));
  const tableCols: Column<ScreenRow>[] = cols.map((c) => c.id === "name"
    ? { key: c.id, header: c.short ?? c.label, rowHeader: true, wrap: true, sortable: true, cell: (r: ScreenRow) => (
      <><Link className="link" to={`/research/${region}/${encodeURIComponent(r.symbol)}`}>{r.name}</Link><span className="k-sub-line k-note">{r.symbol}{r.sector && <span className="scr-sector"> · {r.sector}</span>}</span>
        {r.surveillance && r.surveillance.length > 0 && <> <SurvBadges region={region} symbol={r.symbol} codes={r.surveillance} /></>}</>) }
    : { key: c.id, header: c.short ?? c.label, numeric: !c.text, sortable: true, cell: (r: ScreenRow) => {
      if (c.id !== "price" || r.price == null) return c.cell(r, region);
      // a row whose close is of another day than the header's says its own day (R7O-004)
      const line = lastLine(r, priceHead, out?.as_of);
      return <>{c.cell(r, region)}{line && <span className="k-sub-line">{line}</span>}</>;
    } });

  // a column a condition is on is shown with the first six, so the value filtered on is in view (DE-011)
  const filtered = new Set<string>([...Object.keys(current.ranges), ...owns, ...(current.stage.length ? ["stage"] : []), ...(current.red_flags ? ["red_flags"] : []), ...(current.sector.length > 1 ? ["sector"] : [])]);
  const shownCols = more.on ? tableCols : tableCols.filter((c, i) => i < 7 + owns.length || c.key === sort || filtered.has(c.key));
  const unvalued = Object.entries(out?.no_value ?? {}).filter(([, k]) => k > 0);
  // feat207cmp: tick two to four companies to compare them page by page (the comparison deck); the ticks are this market's only
  const pickable = picks.filter((x) => x.region === region).map((x) => x.symbol);
  const pickCol: Column<ScreenRow> = { key: "cmp", header: "Compare", sortable: false, action: true, cell: (r: ScreenRow) => {
    const on = pickable.includes(r.symbol);
    return <input type="checkbox" className="scr-cmp" checked={on} disabled={!on && pickable.length >= MOST_COMPARED}
      aria-label={`Compare ${r.name}`} onChange={() => setPicks((ps) => (on ? ps.filter((x) => !(x.region === region && x.symbol === r.symbol))
        : [...ps.filter((x) => x.region === region), { region, symbol: r.symbol }]))} />;
  } };
  /* ---------- the filters, by subject ---------- */
  const yes = (yesLabel: string, noLabel: string, y: string, no: string) => [{ value: y, label: yesLabel }, { value: no, label: noLabel }];
  const insiderDays = filters.insider_days ?? meta?.insider?.default ?? 90;
  const held = meta?.periods, heldDays = held ? Math.round((Date.parse(held[1]) - Date.parse(held[0])) / 86_400_000) : 0;
  const LAST = [7, 14, 60, 120, 182, 270].filter((d) => d < heldDays);
  const choices: Record<string, ReactNode> = !meta ? {} : {
    own: <>
      <Pick label="Add a price change over the last" value="" options={[{ value: "", label: "Days" }, ...LAST.map((d) => ({ value: String(d), label: `${d} days` }))]} disabled={!held} custom={{ kind: "days", min: 1, max: heldDays }} onChange={(v) => addOwn(ownId(v))} />
      <Pick label="Or between" value="" options={[{ value: "", label: "Two dates" }]} disabled={!held} custom={held ? { kind: "dates", min: held[0], max: held[1] } : undefined} onChange={(v) => addOwn(ownId(v))} />
      {!held && <span className="k-note">Your own dates work once tonight's closes are stored.</span>}
    </>,
    sector: <PickMenu label={sectorName} noun={region === "US" ? "industries" : "sectors"} any={region === "US" ? "Every industry" : "Every sector"} help={meta.sectors.length ? help.sector : "No companies gathered yet."}
      options={meta.sectors.map((x) => ({ value: x, label: x }))} on={filters.sector} onToggle={(v) => toggle("sector", v)} onClear={() => setFilters((f) => ({ ...f, sector: [] }))} />,
    cap: <PickMenu label="Company size" noun="sizes" help={help.cap} options={meta.cap.map((c) => ({ value: c.id, label: c.label }))} on={filters.cap} onToggle={(v) => toggle("cap", v as Filters["cap"][number])}
      onClear={() => setFilters((f) => ({ ...f, cap: [] }))} />,
    stage: <PickMenu label="Stage" noun="stages" help={help.stage} options={meta.stages.map((x) => ({ value: String(x.id), label: x.label }))} on={filters.stage.map(String)}
      onToggle={(v) => toggle("stage", meta.stages.find((x) => String(x.id) === v)!.id as Filters["stage"][number])} onClear={() => setFilters((f) => ({ ...f, stage: [] }))} />,
    red_flags: meta.red_flags && <PickMenu single label="Recent red-flag filings" noun="" any="Either" help={help.red_flags} options={yes("At least one", "None", "yes", "no")} on={filters.red_flags ? [filters.red_flags] : []}
      onToggle={(v) => setFilters((f) => ({ ...f, red_flags: v as "yes" | "no" }))} onClear={() => setFilters((f) => ({ ...f, red_flags: null }))} />,
    insider_buy: meta.insider && <>
      <PickMenu single label="Promoter or insider bought" noun="" any="Either" help={help.insider_buy} options={yes("Yes", "No", "yes", "no")} on={filters.insider_buy ? [filters.insider_buy] : []}
        onToggle={(v) => setFilters((f) => ({ ...f, insider_buy: v as "yes" | "no" }))} onClear={() => setFilters((f) => ({ ...f, insider_buy: null }))} />
      <Pick label="On the open market, in the last" value={meta.insider.days.includes(insiderDays) ? String(insiderDays) : `c:${insiderDays}`} fallback={String(meta.insider.default)} options={meta.insider.days.map((d) => ({ value: String(d), label: `${d} days` }))}
        custom={{ kind: "days", min: 1, max: Math.max(...meta.insider.days) }} onChange={(v) => setFilters((f) => ({ ...f, insider_days: Number(v.replace("c:", "")) }))} />
    </>,
    surveillance: meta.surveillance && <>
      <PickMenu single label="Exchange surveillance" noun="" any="Either" help={help.surveillance} options={yes("On a list", "On none", "on", "off")} on={filters.surveillance ? [filters.surveillance] : []}
        onToggle={(v) => setFilters((f) => ({ ...f, surveillance: v as "on" | "off" }))} onClear={() => setFilters((f) => ({ ...f, surveillance: null }))} />
      {filters.surveillance && (
        <PickMenu label="Surveillance lists" noun="lists" any="Any list" help="Which lists count. None picked means any of them." options={meta.surveillance.lists.map((l) => ({ value: l.id, label: l.label }))} on={filters.surv_lists ?? []}
          onToggle={(v) => setFilters((f) => ({ ...f, surv_lists: (f.surv_lists ?? []).includes(v) ? (f.surv_lists ?? []).filter((x) => x !== v) : [...(f.surv_lists ?? []), v] }))} onClear={() => setFilters((f) => ({ ...f, surv_lists: [] }))} />
      )}
    </>,
  };
  const known = new Set(FILTER_GROUPS.flatMap((g) => g.ranges)), extra = (meta?.ranges ?? []).filter((r) => !known.has(r.id) && !isOwn(r.id)).map((r) => r.id);
  const groups = [...FILTER_GROUPS.map((g) => (g.id === "size" ? { ...g, ranges: [...g.ranges, ...owns] } : g)), ...(extra.length ? [{ id: "more" as const, title: "More", ranges: extra, choices: [] as string[] }] : [])]
    .filter((g) => g.ranges.some((id) => meta?.ranges.some((r) => r.id === id)) || g.choices.some((c) => choices[c]));
  /** What is set in one subject, in a few words, for its box. */
  const saidOf = (g: { ranges: RangeId[]; choices: string[] }): string[] => [
    ...g.choices.flatMap((c) => (c === "sector" ? (filters.sector.length > 1 ? [`${filters.sector.length} ${region === "US" ? "industries" : "sectors"}`] : filters.sector) : c === "cap" ? (filters.cap.length ? [`${filters.cap.map((x) => x[0].toUpperCase() + x.slice(1)).join(", ")} companies`] : [])
      : c === "stage" ? (filters.stage.length ? [`Stage ${filters.stage.join(", ")}`] : []) : c === "red_flags" ? (filters.red_flags ? [filters.red_flags === "yes" ? "At least one in 3 months" : "None in 3 months"] : [])
      : c === "insider_buy" ? (filters.insider_buy ? [filters.insider_buy === "yes" ? "An insider bought" : "No insider bought"] : []) : c === "surveillance" ? (filters.surveillance ? [filters.surveillance === "on" ? "On a surveillance list" : "On no surveillance list"] : []) : [])),
    ...g.ranges.filter((id) => ranges[id]).map((id) => `${rangeName(id, meta?.ranges.find((x) => x.id === id)?.label)} ${limitText(id, ranges[id], region)}`)];
  const group = groups.find((g) => g.id === pic.view.group);
  // every filter set, as a chip that takes it off
  const chips = filterChips([
    { label: sectorName, value: filters.sector, onRemove: () => setFilters((f) => ({ ...f, sector: [] })) },
    { label: "Company size", value: filters.cap, options: meta?.cap.map((c) => ({ value: c.id, label: c.label.replace(/ \(.*\)$/, "") })), onRemove: () => setFilters((f) => ({ ...f, cap: [] })) },
    { label: "Stage", value: filters.stage.map(String), options: meta?.stages.map((x) => ({ value: String(x.id), label: x.label.replace(/^Stage /, "") })), onRemove: () => setFilters((f) => ({ ...f, stage: [] })) },
    { label: "Recent red-flag filings", value: filters.red_flags ?? "", options: yes("at least one", "none", "yes", "no"), onRemove: () => setFilters((f) => ({ ...f, red_flags: null })) },
    { label: `Promoter or insider bought in ${filters.insider_days ?? meta?.insider?.default ?? 90} days`, value: filters.insider_buy ?? "", onRemove: () => setFilters((f) => ({ ...f, insider_buy: null })) },
    { label: "Exchange surveillance", value: filters.surveillance ?? "", options: yes("on a list", "on none", "on", "off"), onRemove: () => setFilters((f) => ({ ...f, surveillance: null, surv_lists: [] })) },
    ...(Object.entries(draft) as [RangeId, { min: string; max: string }][]).map(([id, v]) => ({ label: rangeName(id, meta?.ranges.find((x) => x.id === id)?.label), value: ranges[id] ? limitText(id, ranges[id], region) : (v.min + v.max).trim(),
      onRemove: () => (isOwn(id) ? dropOwn(id) : setDraft((d) => ({ ...d, [id]: { min: "", max: "" } }))) })),
    ...owns.filter((id) => !draft[id]?.min && !draft[id]?.max).map((id) => ({ label: ownName(id), value: "shown, no limit", onRemove: () => dropOwn(id) })),
  ]);
  // the backtest runs a formula: these filters are written as one, and what it has no field for is said there
  toTest.current = () => {
    const { formula, left } = asFormula(current, sectorName);
    if (!formula) { if (left.length) notify(`A backtest can't use ${left.join(" or ")} alone. Add a filter on a figure first.`); return left.length > 0; }
    nav(`/research/screens?view=backtest&region=${region}`, { state: { formula, left } });
    return true;
  };
  const list = pic.view.show === "list";
  const compare = pickable.length > 0 && (pickable.length >= 2
    ? <Link className="btn quiet sm" to={comparePage(region, pickable)} data-testid="screens-compare">Compare {pickable.length}</Link>
    : <span className="k-small k-muted" data-testid="screens-compare-more">Tick one more to compare</span>);
  return (
    <div className="k-page">
      <CalmHead eyebrow="Invest · Screener" title="Screener" lede="Set a few limits and see which companies pass"
        asOf={out?.as_of} asOfPending={!out} asOfLabel={out?.as_of_newest && out.as_of && out.as_of_newest.slice(0, 10) !== out.as_of.slice(0, 10) ? "Oldest close" : "Prices as of"} asOfTz={marketTz(region)}
        info={<>Pick the conditions; see every company that meets them. Nothing here scores companies: the list starts with the largest market value; sort by any column. {out?.index_at ? <>List gathered as of {asOf(out.index_at) ?? out.index_at}. </> : null}Facts from reported results, exchange filings and daily prices, not advice.</>}>
        {viewSwitch}<RegionSwitch short region={region} setRegion={pickRegion} />
          {/* one Save for the page, its form in a small box under it (the owner: "why do we have two buttons?") */}
          <PopButton key={`save${saves}`} filled icon={<Star size={17} />} text="Save this screen" label={open ? `Screen: ${open.name}` : "Save this screen"} testId="screens-save">
            <h3>{open ? `Screen: ${open.name}` : "Save this screen"}</h3>
            <form className="k-stack" aria-label="Save this screen" onSubmit={(e) => { e.preventDefault(); void save(!open); }}>
              <Field label="Name" maxLength={60} placeholder="Like: Low debt" value={name} onChange={(e) => setName(e.target.value)} />
              <CheckField label="Weekly email of new matches" checked={weekly} onChange={setWeekly} />
              {weekly && saved?.email && !saved.email_confirmed && <Notice>The email goes out once you've confirmed {saved.email} in <Link className="link" to="/settings#newsletters">Settings</Link>.</Notice>}
              <div className="scr-box-acts">
                {open && <button type="submit" className="btn" disabled={saving}>Update “{open.name}”</button>}
                <button type={open ? "button" : "submit"} className={`btn${open ? " quiet" : ""}`} disabled={saving || full} onClick={open ? () => void save(true) : undefined}>{open ? "Save as a new screen" : "Save screen"}</button>
              </div>
            </form>
            <p className="k-note">Keeps your conditions; the email comes on Saturday mornings.{saved && !full && <> <span data-testid="screens-left">{saved.count} of {saved.limit} saved.</span></>}</p>
            {/* the one lock wording (DP2-022, DP1-018): the plan and its count, what the next plan gives; the note adds the price */}
            {full && saved && (() => {
              const l = limitLine(planIdOf(me?.plan), "screens", `Your ${me?.plan_info.name ?? "plan"} plan keeps ${saved.limit} saved screen${saved.limit === 1 ? "" : "s"}. Delete one to save another`, "screens");
              return l.next ? <PlanNote plan={l.next}>{l.text}</PlanNote> : <Notice>{l.text}</Notice>;
            })()}
          </PopButton>
      </CalmHead>
      <p className="scr-jump"><button type="button" className="btn" disabled={!out} onClick={() => document.querySelector(".screens-main")?.scrollIntoView({ block: "start" })}>{out ? `See the ${out.total.toLocaleString("en-IN")} that match` : "Checking the companies…"}</button></p>

      {/* picture 58 (the owner's approval, 30 Dec 2026): six ready screens with their counts, then the filters by subject, a box each that says what is set in it */}
      <Box title="Start from a ready screen" note="filters, not advice; press one to load it, then change it" testId="screens-ready" tools={saved && saved.items.length > 0 && (
            <PopButton key={open?.id ?? "all"} text={open ? open.name : `My saved screens, ${saved.items.length}`} label="Your saved screens" on={!!open} testId="your-screens">
              <h3>Your screens</h3>
              {saved.items.map((s) => (
                <div key={s.id} className="scr-box-row">
                  <button className={`btn quiet sm scr-saved${open?.id === s.id ? " on" : ""}`} aria-pressed={open?.id === s.id} onClick={() => load(s)}>
                    <span>{s.name}{s.region !== region ? ` (${s.region})` : ""}{s.notify ? " · weekly" : ""}</span><span className="k-note">{s.conditions.join("; ") || "Every company"}</span></button>
                  <button className="btn quiet sm icon-only" aria-label={`Delete ${s.name}`} onClick={() => setDropping(s)}><Trash size={16} /></button>
                </div>
              ))}
            </PopButton>)}>
        <ReadyScreens list={ready} now={current} onPick={(f) => { setOpen(null); if (f) { setFilters({ ...NO_FILTERS, ...f }); setDraft(toDraft(f)); } else clear(); }} />
      </Box>
      <Card label="Filters" className="screens-filters">
        <CardHead title="Your filters" actions={<span className="k-note" data-testid="screens-on">{conditionCount(current) ? `${conditionCount(current)} on` : "none on: every company is in"}</span>} />
        {!meta && metaError ? <ErrorState title="The filters couldn't be loaded" action={{ label: "Try again", onClick: () => setMetaTries((t) => t + 1) }}>{metaError}</ErrorState>
          : !meta ? <div className="screens-filters-wait" data-open={pic.view.group ? "" : undefined}><Skeleton label="Loading the filters" lines={1} /></div>
            : <FilterBar chips={chips} onReset={clear}><FilterGroups open={group?.id ?? ""} onOpen={(id) => pic.set({ group: id })} groups={groups.map((g) => ({ id: g.id, title: g.title, said: saidOf(g) }))}>
              {(id) => {
                const g = groups.find((x) => x.id === id);
                return g && <>
                  {g.choices.some((c) => choices[c]) && <div className="scr-choices">{g.choices.map((c) => <Fragment key={c}>{choices[c]}</Fragment>)}</div>}
                  <RangeFilters key={g.id} title={g.title} ids={g.ranges} meta={meta} spreads={spreads} coming={owns.filter((x) => !ownList(spreadsOf).includes(x))} draft={draft} bounds={ranges} bad={bad} region={region} onSet={setBound} onRemove={dropOwn} />
                </>;
              }}
            </FilterGroups></FilterBar>}
      </Card>

      <Card label="Companies that match" className="screens-main">
        <CardHead title={out ? `${out.total.toLocaleString("en-IN")} of ${out.indexed.toLocaleString("en-IN")} companies match` : error ? "The companies that match" : "Checking the companies…"} info={meta && <>Each circle in the picture and each row of the list is a company that meets every filter.</>} />
        <div className="scr-tools" data-wait={!list && !meta ? "" : undefined}>
            {!list && meta && <PictureControls meta={meta} view={pic.view} set={pic.set} onOwn={addOwn} />}
            {list && <div className="viz-controls">
              <Pick label="Sort by" value={sort} onChange={(v) => { setSort(v); setDesc(false); }} options={cols.map((c) => ({ value: c.id, label: c.short ?? c.label }))} />
              <button className="btn quiet sm" onClick={() => setDesc((d) => !d)}>{desc ? "High to low ↓" : sort === "name" || sort === "sector" ? "A to Z ↑" : "Low to high ↑"}</button>{more.toggle}
              {rows.length > 0 && <CsvButton name="screen results" label="Companies that match" columns={shownCols} rows={rows} />}
            </div>}
            {compare}
            <Seg label="Show the matches as" value={pic.view.show} options={SHOW} onChange={(show) => pic.set({ show })} />
        </div>
        {!out && !error && <div className="screens-wait"><Skeleton label="Finding the companies" lines={8} /></div>}
        {error && <ErrorState title="The companies couldn't be read" action={{ label: "Try again", onClick: () => { setMetaTries((t) => t + 1); run(0); } }}>{error}</ErrorState>}
        {out && out.indexed === 0 && <EmptyState title="Still gathering company numbers">StratLab is still gathering company numbers for {REGION_NAME[region]}. Check back in a little while.</EmptyState>}
        {out && out.indexed > 0 && out.total === 0 && <EmptyState title="No company meets every condition.">Try widening one of them.</EmptyState>}
        {!list && meta && out && out.total > 0 && <ScreenPicture meta={meta} out={out} region={region} view={pic.view} />}
        {list && rows.length > 0 && (
          <div className="screens-table">
            {/* AUTO-LOAD (site87, owner: no "Show more"): the server's next page comes on its own as the reader nears the end of the block */}
            <DataTable label="Companies that match" rows={rows} rowKey={(r) => r.symbol} stack columns={[...shownCols, pickCol]} sort={{ key: sort, desc, onSort: sortBy }}
              more={out ? { total: out.rows.length ? out.total : rows.length, load: () => run(rows.length), busy: loading, noun: "companies" } : undefined} />
          </div>
        )}
        {latestDue(out?.as_of_newest ?? out?.as_of, out?.pending) && <p className="k-note" data-testid="screens-pending">{latestDue(out?.as_of_newest ?? out?.as_of, out?.pending)}</p>}
        {staleNote(out?.stale) && <p className="k-note" data-testid="screens-stale">{staleNote(out?.stale)}</p>}
        {out?.insider_note && <p className="k-note" data-testid="screens-insider-note">{out.insider_note}</p>}
        {unvalued.length > 0 && (
          <p className="k-note" data-testid="screens-no-value">Left out for want of a figure: {unvalued.map(([k, c]) => `${c.toLocaleString("en-IN")} with no ${(cols.find((x) => x.id === k)?.label ?? k).replace(/^Stage$/, "Stage worked out yet")}`).join("; ")}. A blank never counts as meeting a condition.</p>
        )}
      </Card>
      <p className="k-note inv-text">Companies appear here once StratLab has gathered their reported numbers; the list grows through the day. A blank means we haven't found that number in the company's reports. Not investment advice.</p>
      {dropping && <ConfirmDialog title={`Delete “${dropping.name}”?`} confirmLabel="Delete this screen" onConfirm={() => void remove(dropping)} onClose={() => setDropping(null)}>
        The saved filters{dropping.notify ? " and its weekly email" : ""} go. The companies and your other screens aren't touched.</ConfirmDialog>}
    </div>
  );
}
