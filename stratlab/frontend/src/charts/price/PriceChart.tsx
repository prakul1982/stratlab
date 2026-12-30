/* The price chart every page with OHLC prices uses: company pages, backtests and paper trading. Chart types,
 * timeframes and ranges, volume, indicators (the engine's own maths), drawings saved per symbol, compare, log and %
 * scales, fullscreen and a PNG download. Loaded as its own chunk (see lazy.tsx). Facts only: no signals. */
import { download } from "../../lib/share";
import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { CHART_TYPES, PriceChartEngine, type ChartMarker, type ChartType, type Hover, type PriceLevel, type Theme } from "./engine";
import { TOOL, TOOL_HINT, type Drawing, type DrawingKind } from "./drawings";
import { DrawRail, DrawSheet, HistoryButtons, SelectionBar, ShortcutsButton } from "./DrawToolbar";
import { choose, fetchRemote, pushRemote, readLocal, writeLocal, type Layout } from "./drawSync";
import type { ScaleMode } from "./scales";
import { STAGE_MEANING } from "../../lib/stageNote";
import { clampParam, newStudy, STAGE_NAMES, STUDIES, STUDY, studyLabel, type StudyConfig, type StudyType } from "./studies";
import { aggregate, dropSpikes, indexAtOrBefore, merge, parseTime, toBars, type Bar, type RawCandle } from "./transforms";
import { applyTick, closesIn, countdown, marketPill, stepTf, TF_KEYS, WORKSPACE_TFS, type Tick, type VolState } from "./ticks";
import { useApp } from "../../lib/app";
import { watchSize } from "../../lib/resize";
import { api } from "../../lib/api";
import { chartsSaid, indicatorsSaid, nextPlanWith } from "../../lib/watch";
import { ChipBar } from "../../components/kit/ChipBar";
import { Pick } from "../../components/viz/FilterBar";
import { ConfirmDialog } from "../../components/kit/ConfirmDialog";
import { CHART_TF_UNITS, chartTfCheck } from "../../lib/intervals";
import { arrowOf, currencySymbol, signCls } from "../../lib/format";
import { keepInView } from "../../lib/keepInView";
import "./priceChart.css";

export type Tf = "1m" | "3m" | "5m" | "10m" | "15m" | "30m" | "1h" | "2h" | "4h" | "1d" | "1w" | "1mo";
export type BaseTf = Exclude<Tf, "1w" | "1mo">;
export type RangeKey = "1D" | "5D" | "1M" | "6M" | "YTD" | "1Y" | "5Y" | "All";
/** `live` and `delayed`: how current the newest candle is (the broker's and the crypto exchange's are live, the rest delayed). */
export interface Loaded { candles: RawCandle[]; more?: boolean; live?: boolean; delayed?: boolean }
/** A source of live prices for the chart (the workspace's): called with the chart's handler, it returns how to stop. `streaming`
 *  says whether ticks arrive one by one or the chart is moved by a read every few seconds. */
export interface LiveFeed { subscribe: (on: (t: Tick) => void, state: (streaming: boolean) => void) => () => void; market: string }
export type Loader = (tf: BaseTf, opts: { range?: string; before?: string }) => Promise<Loaded>;

/** The ranges in words, where they are a named box and not a row of short keys. */
const RANGE_WORDS: Record<RangeKey, string> = { "1D": "1 day", "5D": "5 days", "1M": "1 month", "6M": "6 months", YTD: "This year", "1Y": "Past year", "5Y": "5 years", All: "All of it" };

export interface PriceChartProps {
  /** What the chart shows, in the legend and the PNG's title. */
  symbol: string;
  /** Where drawings are saved, e.g. "IN:RELIANCE" (letters, digits and : . - _ ^ & =). */
  storageKey: string;
  currency?: string | null;
  /** Reads candles for a timeframe: the first window covering `range`, or the page older than `before`. */
  load?: Loader;
  /** Or a fixed or live list of candles (paper trading), redrawn in place as it grows. */
  bars?: RawCandle[];
  /** The timeframe of `bars`, or the first one `load` shows. */
  tf?: Tf;
  timeframes?: Tf[];
  range?: RangeKey | null;
  markers?: { t: string; side: "buy" | "sell" }[];
  levels?: PriceLevel[];
  /** Indicators that come with the page (a strategy's own), shown on top of the person's saved ones. */
  pageStudies?: StudyConfig[];
  /** Candles of another symbol, to compare on a % scale. */
  compareLoad?: (symbol: string) => Promise<RawCandle[]>;
  compareHint?: string;
  /** Compare with this symbol as soon as the candles are in (the Compare page's % chart of its two companies, DD-060). */
  compareWith?: string;
  height?: number;
  /** The chart is the page (/chart, picture 105): the timeframes lead its bar, the chart type, how many indicators are on and the range are named boxes, and "Save picture" is in words. */
  page?: boolean;
  note?: ReactNode;
  /** How far back the first read of daily candles goes when no range is picked ("1y", "3y", "5y", "max"). */
  history?: string;
  /** Only closes are known (an uploaded file): drawn as a line, area or baseline. */
  closesOnly?: boolean;
  /** Live prices for the newest candle (the chart workspace): the forming candle moves tick by tick. */
  feed?: LiveFeed;
  /** Whether the market is open now, from its hours: a chart whose candles are live says "Market closed" when it isn't. */
  marketOpen?: boolean | null;
  /** The market's id ("IN", "US"): the session's close and its zone name for the "last close" time once it is shut (LIVE3-011). */
  market?: string;
  /** Keep this symbol's timeframe and range with its drawings and indicators, and open on them next time (the workspace). */
  rememberView?: boolean;
  /** While set, a click on the candles picks that price (chart replay's stop and target) instead of drawing. */
  onPickPrice?: ((price: number) => void) | null;
  /** Chart replay: the candles shown are a replay's, so a drawing appears only once the replay reaches the candle it was drawn on. */
  replay?: boolean;
  /** A hidden replay: no dates on the time axis or under the crosshair. */
  hideDates?: boolean;
  /** Fixed decimals for prices (spot forex quotes to 5); by the price's size when left out. */
  decimals?: number;
  /** No volume panel or Vol switch: the instrument has no exchange volume (spot forex). */
  noVolume?: boolean;
  /** The range buttons only move the window and keep the candle size (a backtest's chart keeps the candles its rules ran
   *  on, so its indicators stay the strategy's own instead of being worked out again on weekly or monthly candles). */
  rangesKeepTf?: boolean;
  /** With no range picked, the first view starts on this day ("YYYY-MM-DD"): a backtest's chart opens on its whole
   *  test window, not its last few months (R6O-010). */
  openFrom?: string | null;
}

const TF_LABEL: Record<Tf, string> = { "1m": "1m", "3m": "3m", "5m": "5m", "10m": "10m", "15m": "15m", "30m": "30m", "1h": "1h", "2h": "2h", "4h": "4h", "1d": "1D", "1w": "1W", "1mo": "1M" };
/** The timeframe chips read like the Trade pages' candle sizes: "5 min", "1 hour", "1 day". */
const TF_CHIP: Record<Tf, string> = { "1m": "1 min", "3m": "3 min", "5m": "5 min", "10m": "10 min", "15m": "15 min", "30m": "30 min", "1h": "1 hour", "2h": "2 hours", "4h": "4 hours", "1d": "1 day", "1w": "1 week", "1mo": "1 month" };
const TF_LONG: Record<Tf, string> = { "1m": "1-minute", "3m": "3-minute", "5m": "5-minute", "10m": "10-minute", "15m": "15-minute", "30m": "30-minute", "1h": "1-hour", "2h": "2-hour", "4h": "4-hour", "1d": "Daily", "1w": "Weekly", "1mo": "Monthly" };
/** What a chart offers when its page doesn't say: the sizes company pages have always had. */
const DEFAULT_TFS: Tf[] = ["5m", "15m", "1h", "1d", "1w", "1mo"];
const ALL_TFS: Tf[] = [...WORKSPACE_TFS];
const RANGES: { key: RangeKey; tf: Tf; fetch: string }[] = [
  { key: "1D", tf: "5m", fetch: "1d" }, { key: "5D", tf: "15m", fetch: "5d" }, { key: "1M", tf: "1h", fetch: "1m" },
  { key: "6M", tf: "1d", fetch: "6m" }, { key: "YTD", tf: "1d", fetch: "ytd" }, { key: "1Y", tf: "1d", fetch: "1y" },
  { key: "5Y", tf: "1w", fetch: "5y" }, { key: "All", tf: "1mo", fetch: "max" },
];
const LS = { type: "stratlab.pc.type", volume: "stratlab.pc.volume", magnet: "stratlab.pc.magnet", risk: "stratlab.pc.risk" };

function lsGet<T>(k: string, fallback: T): T {
  try { const v = localStorage.getItem(k); return v == null ? fallback : (JSON.parse(v) as T); } catch { return fallback; }
}
function lsSet(k: string, v: unknown): void {
  try { localStorage.setItem(k, JSON.stringify(v)); } catch { /* private mode: not remembered */ }
}

function readTheme(el: HTMLElement): Theme {
  const cs = getComputedStyle(el);
  const v = (k: string, d: string) => cs.getPropertyValue(k).trim() || d;
  const sans = v("--sans", "system-ui, sans-serif");
  return {
    bg: v("--card", "#FFFDF8"), text: v("--ink", "#1D1B17"), muted: v("--muted", "#5C574D"), grid: v("--rule", "#EAE3D3"),
    border: v("--line", "#E2DAC8"), ink: v("--ink", "#1D1B17"), accent: v("--blue", "#1F4FB5"),
    up: v("--pc-up", "#0F7452"), down: v("--pc-down", "#B23B3B"), orange: v("--orange", "#B4500F"), onUp: v("--pc-on-up", "#fff"), onDown: v("--pc-on-down", "#fff"),
    slots: [v("--pc-s0", "#138A62"), v("--pc-s1", "#A8327A"), v("--pc-s2", "#6F695C")],
    font: `11.5px ${sans}`,
  };
}

const formatters = new Map<string, Intl.NumberFormat>();
function numberFormat(locale: string, d: number): Intl.NumberFormat {
  const k = `${locale}|${d}`;
  let f = formatters.get(k);
  if (!f) { f = new Intl.NumberFormat(locale, { minimumFractionDigits: d, maximumFractionDigits: d }); formatters.set(k, f); }
  return f;
}

function validStudies(v: unknown): StudyConfig[] {
  if (!Array.isArray(v)) return [];
  return v.filter((s): s is StudyConfig => !!s && typeof s === "object" && (s as StudyConfig).type in STUDY && Array.isArray((s as StudyConfig).params))
    .map((s) => ({ ...s, params: STUDY[s.type].params.map((p, i) => clampParam(p, Number(s.params[i]))), slot: Number.isInteger(s.slot) ? s.slot : 0 }))
    .slice(0, 12);
}

const isoOf = (t: number) => new Date(t).toISOString();

/** Whether a media query matches now, and when it changes (a phone turned sideways, a window resized). */
function useMedia(q: string): boolean {
  const [on, setOn] = useState(() => { try { return window.matchMedia(q).matches; } catch { return false; } });
  useEffect(() => {
    let m: MediaQueryList;
    try { m = window.matchMedia(q); } catch { return; }
    const f = () => setOn(m.matches);
    f();
    m.addEventListener?.("change", f);
    return () => m.removeEventListener?.("change", f);
  }, [q]);
  return on;
}

const editable = (t: EventTarget | null) => { const el = t as HTMLElement | null; return !!el && (/^(INPUT|TEXTAREA|SELECT)$/.test(el.tagName) || el.isContentEditable); };

/* small line icons, drawn like the app's own */
const I = (d: ReactNode) => <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{d}</svg>;
const ICON: Record<string, ReactNode> = {
  zoomIn: I(<><circle cx="11" cy="11" r="6.5" /><path d="m20 20-4-4M8 11h6M11 8v6" /></>),
  zoomOut: I(<><circle cx="11" cy="11" r="6.5" /><path d="m20 20-4-4M8 11h6" /></>),
  reset: I(<><path d="M4 12a8 8 0 1 0 2.4-5.7" /><path d="M4 4v4h4" /></>),
  camera: I(<><path d="M4 8h3l2-3h6l2 3h3v11H4z" /><circle cx="12" cy="13" r="3.5" /></>),
  full: I(<><path d="M4 9V4h5M15 4h5v5M20 15v5h-5M9 20H4v-5" /></>),
  exit: I(<><path d="M9 4v5H4M20 9h-5V4M15 20v-5h5M4 15h5v5" /></>),
  trash: I(<><path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13" /></>),
  gear: I(<><circle cx="12" cy="12" r="3" /><path d="M12 3v3M12 18v3M3 12h3M18 12h3M5.6 5.6l2.1 2.1M16.3 16.3l2.1 2.1M5.6 18.4l2.1-2.1M16.3 7.7l2.1-2.1" /></>),
};

const RANGE_KEYS: RangeKey[] = ["1D", "5D", "1M", "6M", "YTD", "1Y", "5Y", "All"];

/** The height an indicator in its own pane adds to the chart (DD-040). */
export const PANE_ADD = 110;

/** How long the chart waits before reading candles again after a busy answer. */
const BUSY_RETRY_MS = 2500;

export default function PriceChart(props: PriceChartProps) {
  const { symbol, storageKey, currency, load, markers, levels, pageStudies, compareLoad, height = 420 } = props;
  const offered = (props.timeframes ?? (load ? DEFAULT_TFS : [props.tf ?? "1d"])).filter((t) => ALL_TFS.includes(t));
  const rootRef = useRef<HTMLDivElement>(null);
  const stageRef = useRef<HTMLDivElement>(null);
  const canvasRef = useRef<HTMLDivElement>(null);
  const engineRef = useRef<PriceChartEngine | null>(null);
  const baseRef = useRef<Bar[]>([]);               // candles as loaded (before weekly/monthly grouping)
  const moreRef = useRef(false);
  const loadingMore = useRef(false);
  const reqRef = useRef(0);
  const maybeMoreRef = useRef<() => void>(() => {});

  // this symbol's saved layout (this browser's copy, read now so the first candles already use it)
  const saved0 = useRef<Layout | null | undefined>(undefined);
  if (saved0.current === undefined) saved0.current = readLocal(storageKey)?.layout ?? null;
  const lay0 = saved0.current;
  // every chart opens on the page's own timeframe and range (a year of daily candles), never the one picked on an earlier
  // visit: RELIANCE opened at 1 hour, TCS at daily and AAPL at monthly (DD-041)
  // (the chart workspace, `rememberView`, is a tool the person comes back to: it saves its timeframe and range with the drawings, and
  // its page passes them back in as `tf` and `range`)
  const own = !!props.rememberView && !!load;
  const [tf, setTf] = useState<Tf>(props.tf && offered.includes(props.tf) ? props.tf : offered.includes("1d") ? "1d" : offered[0]);
  const [range, setRange] = useState<RangeKey | null>(() => (load ? (props.range === undefined ? "1Y" : props.range) : null));
  const [type, setType] = useState<ChartType>(() => { const t = lay0?.type ?? lsGet<string>(LS.type, "candles"); return CHART_TYPES.some((c) => c.type === t) ? t as ChartType : "candles"; });
  const [attempt, setAttempt] = useState(0);          // "Try again" after a failed read reads the same candles again
  const [volume, setVolume] = useState(() => (lay0?.volume ?? lsGet<unknown>(LS.volume, true)) !== false);
  // the indicators are this symbol's own (its saved layout), never the last ones added on another symbol (DD-041)
  const [mine, setMine] = useState<StudyConfig[]>(() => validStudies(lay0?.studies ?? []));
  const [pageList, setPageList] = useState<StudyConfig[]>(pageStudies ?? []);
  const [mode, setMode] = useState<ScaleMode>("normal");
  const [auto, setAuto] = useState(true);
  const [tool, setTool] = useState<DrawingKind | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [askClear, setAskClear] = useState(false);
  const [list, setList] = useState<Drawing[]>([]);
  const [ui, setUi] = useState({ magnet: false, hideAll: false, canUndo: false, canRedo: false, step: 0 });
  const [sheet, setSheet] = useState(false);
  const [focusText, setFocusText] = useState(0);
  const phone = useMedia("(max-width: 640px)");
  // a chart in a narrow box (Market Watch's panel) keeps its toolbar to what fits: the timeframe in one box, not twelve chips
  const [narrow, setNarrow] = useState(false);
  useEffect(() => {
    const el = rootRef.current;
    if (!el) return;
    setNarrow(el.clientWidth > 0 && el.clientWidth < 560);
    return watchSize(el, () => setNarrow(el.clientWidth > 0 && el.clientWidth < 560));
  }, []);
  const tight = phone || narrow;
  const [full, setFull] = useState(false);
  const [menu, setMenu] = useState<"studies" | "compare" | null>(null);
  const [edit, setEdit] = useState<string | null>(null);
  const editBtn = useRef<HTMLElement | null>(null);      // the legend's ⚙ that opened the settings box: Esc or Done hands focus back to it (A11Y-007)
  const editBox = useRef<HTMLDivElement>(null);
  const [hover, setHover] = useState<Hover | null>(null);
  const [status, setStatus] = useState<"loading" | "ready" | "empty" | "error">("loading");
  const [error, setError] = useState("");
const [saveNote, setSaveNote] = useState("");
  const { me } = useApp();
  const [flags, setFlags] = useState<{ live?: boolean; delayed?: boolean }>({});
  const [streaming, setStreaming] = useState(false);
  const [now, setNow] = useState(() => Date.now());
  const [kept, setKept] = useState<{ charts: number; saved: boolean } | null>(null);       // charts that keep drawings, against the plan (MW-1)
  const volRef = useRef<VolState>({ cum: null });
  const setMore = (v: boolean) => { if (rootRef.current) rootRef.current.dataset.more = String(v); };
  const [fetchingMore, setFetchingMore] = useState(false);
  const [table, setTable] = useState(false);
  const [cmp, setCmp] = useState<{ symbol: string; bars: Bar[] } | null>(null);
  const [cmpText, setCmpText] = useState("");
  const [cmpBusy, setCmpBusy] = useState(false);
  const [cmpErr, setCmpErr] = useState("");          // said in the Compare box itself, which stays open to fix it (DD-042)
  const [, setTick] = useState(0);

  const studies = useMemo(() => [...pageList, ...mine.map((s) => ({ ...s, slot: s.slot + pageList.length }))], [pageList, mine]);
  const intraday = tf !== "1d" && tf !== "1w" && tf !== "1mo";
  const locale = currency === "INR" ? "en-IN" : "en-US";

  const syncData = useCallback(() => {
    const e = engineRef.current, el = rootRef.current;
    if (!e || !el) return;
    const s = e.state();
    Object.assign(el.dataset, { bars: String(s.bars), from: String(s.from), to: String(s.to), spacing: s.spacing.toFixed(3), mode: s.mode,
      auto: String(s.auto), drawings: String(s.drawings), tool: s.tool ?? "", selected: s.selected ?? "", magnet: String(s.magnet), hidden: String(s.hidden), step: String(s.step) });
  }, []);

  // ---------- the engine ----------
  useEffect(() => {
    const host = canvasRef.current!;
    const e = new PriceChartEngine(host, readTheme(rootRef.current!), (v, d) => numberFormat(locale, d).format(v));
    engineRef.current = e;
    let raf = 0;
    e.listen("crosshair", (h) => { cancelAnimationFrame(raf); raf = requestAnimationFrame(() => setHover(h)); });
    e.listen("select", (id) => {
      setSelected(id); syncData();
      const d = id ? e.drawings.find((q) => q.id === id) : null;
      if (d?.kind === "text" && d.text === "Note") setFocusText((x) => x + 1);          // a note just placed: type over its text
    });
    e.listen("tool", (t) => { setTool(t); syncData(); });
    e.listen("drawings", (d) => { setList(d); editedRef.current = true; scheduleRef.current(); syncData(); });
    e.listen("ui", () => { setUi({ magnet: e.magnet, hideAll: e.hideAll, canUndo: e.canUndo, canRedo: e.canRedo, step: e.step }); syncData(); });
    e.setMagnet(lsGet<unknown>(LS.magnet, false) === true);
    e.defaultRisk = Number(lsGet<number>(LS.risk, 0)) || 0;
    e.listen("view", () => { syncData(); setAuto(e.auto); maybeMoreRef.current(); });
    const retheme = () => e.setTheme(readTheme(rootRef.current!));
    const mo = new MutationObserver(retheme);
    mo.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme", "class"] });
    const mq = window.matchMedia?.("(prefers-color-scheme: dark)");
    mq?.addEventListener?.("change", retheme);
    return () => { cancelAnimationFrame(raf); mo.disconnect(); mq?.removeEventListener?.("change", retheme); e.destroy(); engineRef.current = null; };
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  // the legend's box, so the last price's line goes round it (R29B-017); measured after every draw, it wraps as the width changes
  useEffect(() => {
    const e = engineRef.current, lg = canvasRef.current?.parentElement?.querySelector<HTMLElement>(".pc-legend");
    if (e) e.setLegendBox(lg && lg.offsetWidth ? { w: lg.offsetWidth, h: lg.offsetHeight } : null);
  });

  const lineish = type === "line" || type === "area" || type === "baseline";
  const shownType: ChartType = props.closesOnly && !lineish ? "line" : type;
  useEffect(() => { engineRef.current?.setType(shownType); rootRef.current!.dataset.type = shownType; }, [shownType]);
  useEffect(() => { engineRef.current?.setCurrency(currencySymbol(currency)); }, [currency]);
  useEffect(() => { engineRef.current?.setClipFuture(!!props.replay); }, [props.replay]);
  useEffect(() => { engineRef.current?.setHideDates(!!props.hideDates); }, [props.hideDates]);
  useEffect(() => { lsSet(LS.type, type); }, [type]);
  const showVolume = volume && !props.noVolume;
  useEffect(() => { engineRef.current?.setVolume(showVolume); }, [showVolume]);
  useEffect(() => { lsSet(LS.volume, volume); }, [volume]);
  useEffect(() => { engineRef.current?.setDecimals(props.decimals ?? null); setTick((x) => x + 1); }, [props.decimals]);
  useEffect(() => { engineRef.current?.setStudies(studies); rootRef.current!.dataset.studies = String(studies.length); setTick((x) => x + 1); }, [studies]);
  useEffect(() => {
    const list = (markers ?? []).map((m) => ({ t: parseTime(m.t)?.[0] ?? NaN, side: m.side })).filter((m) => Number.isFinite(m.t)) as ChartMarker[];
    engineRef.current?.setMarkers(list);
    rootRef.current!.dataset.markers = String(list.length);
  }, [markers]);
  useEffect(() => { engineRef.current?.setLevels(levels ?? []); }, [levels]);
  const pickRef = useRef(props.onPickPrice);
  pickRef.current = props.onPickPrice;
  const picking = !!props.onPickPrice;
  useEffect(() => {
    const e = engineRef.current;
    if (!e) return;
    e.picker = picking ? (p) => pickRef.current?.(p) : null;
    rootRef.current!.dataset.picking = String(picking);
  }, [picking]);
  useEffect(() => { engineRef.current?.setScaleMode(mode); syncData(); }, [mode, syncData]);
  useEffect(() => { engineRef.current?.setIntraday(intraday); rootRef.current!.dataset.tf = tf; }, [intraday, tf]);
  useEffect(() => {
    engineRef.current?.setCompare(cmp ? { label: cmp.symbol, bars: cmp.bars } : null);
    if (cmp) setMode("percent");
  }, [cmp]);

  // ---------- drawings and layout, per symbol: this browser at once, the account a moment later ----------
  const editedRef = useRef(false);               // drawn on since this symbol loaded: the account's copy must not replace it
  const touched = useRef(false);                 // the person changed the layout (as opposed to it being loaded)
  const layoutRef = useRef<Layout | null>(saved0.current);
  const stateRef = useRef({ tf, range, type, volume, mine, hideAll: false, load: !!load });
  stateRef.current = { tf, range, type, volume, mine, hideAll: ui.hideAll, load: !!load };
  const scheduleRef = useRef<() => void>(() => {});
  const timer = useRef(0);
  const pending = useRef<null | (() => void)>(null);
  const currentLayout = (): Layout | null => {
    const st = stateRef.current;
    if (!touched.current) return layoutRef.current;
    const l: Layout = { type: st.type, volume: st.volume, hide_drawings: st.hideAll, studies: st.mine.map((x) => ({ id: x.id, type: x.type, params: x.params, slot: x.slot })),
      ...(own ? { tf: st.tf, ...(st.range ? { range: st.range } : {}) } : {}) };
    layoutRef.current = l;
    return l;
  };
  scheduleRef.current = () => {
    const e = engineRef.current;
    if (!e) return;
    const key = storageKey, drawings = e.drawings, layout = currentLayout(), at = Date.now();
    writeLocal(key, { drawings, layout, at, dirty: true });
    window.clearTimeout(timer.current);
    const send = async () => {
      pending.current = null;
      const r = await pushRemote(key, drawings, layout);
      if (r.ok) { const cur = readLocal(key); if (cur && cur.at === at) writeLocal(key, { ...cur, dirty: false, synced: true }); setSaveNote(""); }
      else if (r.refused) setSaveNote((n) => n || r.refused!);          // the server's message, shown once until a save goes through
    };
    pending.current = () => { window.clearTimeout(timer.current); void send(); };
    timer.current = window.setTimeout(send, 700);
  };
  useEffect(() => { if (touched.current) scheduleRef.current(); }, [type, volume, mine, ui.hideAll, tf, range]);
  useEffect(() => {
    const online = () => { const l = readLocal(storageKey); if (l?.dirty) scheduleRef.current(); };
    window.addEventListener("online", online);
    return () => window.removeEventListener("online", online);
  }, [storageKey]);

  // a layout's chart type, volume, indicators and hidden drawings; a symbol with none has no indicators of its own (the
  // last symbol's stay with it, DD-041). Its timeframe and range, kept by older layouts, are not used (DD-041)
  const viewRef = useRef({ own, offered });
  viewRef.current = { own, offered };
  const applyLayout = useCallback((l: Layout | null) => {
    setMine(validStudies(l?.studies ?? []));
    const v = viewRef.current;
    if (v.own && l?.tf && v.offered.includes(l.tf as Tf)) { setTf(l.tf as Tf); setRange(RANGE_KEYS.includes(l.range as RangeKey) ? (l.range as RangeKey) : null); }
    if (!l) { engineRef.current?.setHideAll(false); return; }
    if (l.type && CHART_TYPES.some((c) => c.type === l.type)) setType(l.type as ChartType);
    if (l.volume !== undefined) setVolume(l.volume);
    engineRef.current?.setHideAll(!!l.hide_drawings);
  }, []);

  useEffect(() => {
    const e = engineRef.current;
    if (!e) return;
    let live = true;
    editedRef.current = false; touched.current = false;
    const local = readLocal(storageKey);
    layoutRef.current = local?.layout ?? null;
    e.setDrawings(local?.drawings ?? []); setList(e.drawings);
    applyLayout(local?.layout ?? null);
    fetchRemote(storageKey).then((r) => {
      if (!live || editedRef.current) return;
      const c = choose(local, r);
      if (c.use !== local) {
        layoutRef.current = c.use.layout;
        e.setDrawings(c.use.drawings); setList(e.drawings);
        applyLayout(c.use.layout);
        writeLocal(storageKey, { drawings: c.use.drawings, layout: c.use.layout, at: r?.at || Date.now(), dirty: false, synced: !!r });
      }
      if (c.send) scheduleRef.current();
      syncData();
    });
    syncData();
    return () => { live = false; pending.current?.(); };
  }, [storageKey, syncData, applyLayout]);
  useEffect(() => () => window.clearTimeout(timer.current), []);

  // ---------- candles ----------
  // monthly candles leave out a lone bad print from the source (DD-043); weekly and shorter candles are shown as read
  const shownFrom = useCallback((base: Bar[], t: Tf) => (t === "1w" ? aggregate(base, "week") : t === "1mo" ? dropSpikes(aggregate(base, "month")) : base), []);

  /** One page of older candles put in front of the loaded ones: whether there were any. */
  const olderPage = useCallback((req: number): Promise<boolean> => {
    const e = engineRef.current;
    const base: BaseTf = tf === "1w" || tf === "1mo" ? "1d" : tf;
    if (!e || !load || !baseRef.current.length) return Promise.resolve(false);
    return load(base, { before: isoOf(baseRef.current[0].t) }).then((r) => {
      if (req !== reqRef.current) return false;
      const older = toBars(r.candles ?? []).filter((b) => b.t < baseRef.current[0].t);
      moreRef.current = !!r.more && older.length > 0; setMore(moreRef.current);
      if (!older.length) return false;
      baseRef.current = [...older, ...baseRef.current];
      e.replaceOlder(shownFrom(baseRef.current, tf));
      syncData();
      return true;
    });
  }, [load, tf, shownFrom, syncData]);
  const openFromRef = useRef(props.openFrom);
  openFromRef.current = props.openFrom;
  /** The first view from `openFrom`, when no range is picked: from the first candle on or after that day. */
  const applyOpenFrom = useCallback(() => {
    const e = engineRef.current, bars = e?.bars, day = openFromRef.current;
    if (!e || !bars?.length || !day) return;
    const wall = Date.parse(`${day.slice(0, 10)}T00:00:00Z`);
    const first = Number.isFinite(wall) ? bars.find((b) => b.w >= wall) : undefined;
    if (first) e.showFrom(first.t);
  }, []);
  const applyRange = useCallback((r: RangeKey | null) => {
    const e = engineRef.current, bars = e?.bars;
    if (!e || !bars?.length || !r) return;
    const last = bars[bars.length - 1];
    const d = new Date(last.w);
    let from: number;
    if (r === "1D" || r === "5D") {
      const days = [...new Set(bars.map((b) => b.day))];
      const keep = days.slice(-(r === "1D" ? 1 : 5))[0];
      from = bars.find((b) => b.day === keep)!.t;
    } else if (r === "All") from = bars[0].t;
    else if (r === "YTD") from = last.t - (last.w - Date.UTC(d.getUTCFullYear(), 0, 1));
    else {
      const months = { "1M": 1, "6M": 6, "1Y": 12, "5Y": 60 }[r];
      from = last.t - (last.w - Date.UTC(d.getUTCFullYear(), d.getUTCMonth() - months, d.getUTCDate()));
    }
    e.showFrom(from);
  }, []);

  /** Show again the moment a timeframe change started from: older candles are read until it is covered (a few pages at most),
   * then the same number of candles are put around it (MWR1-004). */
  const restoreView = useCallback(async (kv: { center: number; count: number }, req: number) => {
    const e = engineRef.current;
    if (!e) return;
    loadingMore.current = true;
    try {
      for (let pages = 0; pages < 8 && req === reqRef.current && moreRef.current && baseRef.current.length && baseRef.current[0].t > kv.center; pages++) {
        if (!(await olderPage(req))) break;
      }
    } catch { moreRef.current = false; setMore(false); }
    loadingMore.current = false;
    if (req === reqRef.current) e.showAround(kv.center, kv.count);
  }, [olderPage]);

  useEffect(() => {
    if (!load) return;
    const e = engineRef.current!;
    const req = ++reqRef.current;
    const base: BaseTf = tf === "1w" || tf === "1mo" ? "1d" : tf;
    const fetchRange = range ? RANGES.find((x) => x.key === range)!.fetch : tf === "1w" ? "5y" : tf === "1mo" ? "max" : props.history ?? "1y";
    setStatus("loading"); setError("");
    // a busy market-data source (502/503/504) is read once more after a pause before the error shows (R73-003)
    const once = () => load(base, { range: fetchRange });
    const busy = (err: unknown) => [502, 503, 504].includes((err as { status?: number })?.status ?? 0);
    once()
      .catch((err) => (busy(err) && req === reqRef.current ? new Promise((ok) => setTimeout(ok, BUSY_RETRY_MS)).then(once) : Promise.reject(err)))
      .then((r) => {
        if (req !== reqRef.current) return;
        const bars = toBars(r.candles ?? []);
        baseRef.current = bars;
        moreRef.current = !!r.more; setMore(!!r.more);
        rootRef.current!.dataset.loaded = tf;
        setFlags({ live: r.live, delayed: r.delayed });
        volRef.current = { cum: null };
        e.setData(shownFrom(bars, tf));
        setStatus(bars.length ? "ready" : "empty");
        setTick((x) => x + 1);
        const kv = keepView.current;
        keepView.current = null;
        if (range) applyRange(range);
        else if (kv && bars.length) void restoreView(kv, req);
        else applyOpenFrom();
        syncData();
      })
      .catch((err) => { if (req === reqRef.current) { setStatus("error"); setError((err as Error).message || "Couldn't load prices."); } });
  }, [load, tf, range, shownFrom, applyRange, applyOpenFrom, restoreView, syncData, attempt]);

  // older candles when the chart is scrolled back to its first ones
  const maybeMore = useCallback(() => {
    const e = engineRef.current;
    if (!e || !load || !moreRef.current || loadingMore.current || !baseRef.current.length) return;
    if (e.visibleRange()[0] > 30) return;
    loadingMore.current = true; setFetchingMore(true);
    olderPage(reqRef.current)
      .catch((err) => {
        // "a lot of chart reads in a minute" is a pause, not the end of the history: ask again in a few seconds (MWR1-013: a fast
        // scroll back left the chart with no older candles for good)
        if ((err as { status?: number })?.status === 429) { window.setTimeout(() => maybeMoreRef.current?.(), 4000); return; }
        moreRef.current = false; setMore(false);
      })
      .finally(() => { loadingMore.current = false; setFetchingMore(false); });
  }, [load, olderPage]);
  maybeMoreRef.current = maybeMore;

  // fixed or live candles (paper trading): patched in place as they grow
  useEffect(() => {
    if (load || !props.bars) return;
    const e = engineRef.current!;
    const next = toBars(props.bars);
    const was = baseRef.current;
    const m = merge(was, next);
    if (m.kind === "same" && was.length) return;
    baseRef.current = m.bars;
    if (m.kind === "reset" || !was.length) { e.setData(m.bars, was.length > 0); if (!was.length) applyOpenFrom(); }
    else for (const b of m.bars.slice(Math.max(0, was.length - 1))) e.update(b);
    setStatus(m.bars.length ? "ready" : "empty");
    setTick((x) => x + 1);        // the legend reads the new last candle now, not at the next pointer move
    syncData();
  }, [load, props.bars, syncData, applyOpenFrom]);

  // live prices (the chart workspace): each tick moves the forming candle of this timeframe, and the legend, at once
  const feed = props.feed;
  useEffect(() => {
    if (!feed || !load || status !== "ready") return;
    const base: BaseTf = tf === "1w" || tf === "1mo" ? "1d" : tf;
    const on = (t: Tick) => {
      const e = engineRef.current, bars = baseRef.current;
      if (!e || !bars.length) return;
      const got = applyTick(bars[bars.length - 1], t, base, volRef.current, feed.market);
      if (!got) return;
      // a new array each time: the engine holds the series it was given and appends to it itself
      baseRef.current = got.isNew ? [...bars, got.bar] : [...bars.slice(0, -1), got.bar];
      const shown = shownFrom(baseRef.current, tf);
      e.update(shown[shown.length - 1]);
      setTick((x) => x + 1);
    };
    const off = feed.subscribe(on, setStreaming);
    return () => { off(); setStreaming(false); };
  }, [feed, load, status, tf, shownFrom]);
  // the countdown to the forming candle's close, once a second while the page shows
  const countsDown = intraday && !!flags.live && status === "ready";
  useEffect(() => {
    if (!countsDown) return;
    const id = window.setInterval(() => { if (document.visibilityState !== "hidden") setNow(Date.now()); }, 1000);
    return () => window.clearInterval(id);
  }, [countsDown]);
  // how many charts keep drawings, against the plan: said before the last one is used (MW-1)
  useEffect(() => {
    if (!me || me.plan_info.chart_saves == null || !load) { setKept(null); return; }
    const [region, ...rest] = storageKey.split(":");
    let live = true;
    api<{ charts: number; saved: boolean }>(`/me/drawings/summary?region=${encodeURIComponent(region)}&symbol=${encodeURIComponent(rest.join(":"))}`)
      .then((r) => { if (live) setKept({ charts: r.charts, saved: r.saved }); }).catch(() => undefined);
    return () => { live = false; };
  }, [me, storageKey, load, list.length > 0]);          // eslint-disable-line react-hooks/exhaustive-deps

  // ---------- actions ----------
  // a timeframe change keeps what the person was looking at: the same moment in the middle and as many candles in view (MWR1-004);
  // a chart showing the newest candle just shows the newest of the new size
  const keepView = useRef<{ center: number; count: number } | null>(null);
  const pickTf = (t: Tf) => {
    if (own) touched.current = true;
    const v = t !== tf ? engineRef.current?.viewSpan() : null;
    keepView.current = v && !v.live ? { center: v.center, count: v.count } : null;
    setRange(null); setTf(t); setMenu(null);
  };
  const pickRange = (r: RangeKey) => {
    if (own) touched.current = true;
    const want = props.rangesKeepTf ? tf : RANGES.find((x) => x.key === r)!.tf;
    const t = offered.includes(want) ? want : offered.includes("1d") ? "1d" : offered[0];
    setTf(t); setRange(r);
    if (t === tf && r === range) applyRange(r);
  };
  const addStudy = (t: StudyType) => { touched.current = true; setMine((s) => [...s, newStudy(t, s)]); setMenu(null); };
  const removeStudy = (id: string) => {
    touched.current = true;
    setMine((s) => s.filter((x) => x.id !== id));
    setPageList((s) => s.filter((x) => x.id !== id));
    if (edit === id) setEdit(null);
  };
  const setParam = (id: string, i: number, v: number) => {
    touched.current = true;
    const fix = (s: StudyConfig) => (s.id !== id ? s : { ...s, params: s.params.map((p, k) => (k === i ? clampParam(STUDY[s.type].params[k], v) : p)) });
    setMine((s) => s.map(fix)); setPageList((s) => s.map(fix));
  };
  const pickTool = (t: DrawingKind | null) => { engineRef.current?.setTool(t === tool ? null : t); setMenu(null); setSheet(false); };
  const drawProps = {
    tool, onTool: pickTool,
    magnet: ui.magnet, onMagnet: () => { const e = engineRef.current; if (e) { e.setMagnet(!e.magnet); lsSet(LS.magnet, e.magnet); } },
    hideAll: ui.hideAll, onHide: () => { touched.current = true; const e = engineRef.current; e?.setHideAll(!e.hideAll); },
    canUndo: ui.canUndo, canRedo: ui.canRedo, onUndo: () => engineRef.current?.undo(), onRedo: () => engineRef.current?.redo(),
    drawings: list, selected, onSelect: (id: string | null) => engineRef.current?.selectDrawing(id),
    onUpdate: (id: string, patch: Partial<Drawing>) => {
      if (patch.risk !== undefined) lsSet(LS.risk, patch.risk);
      if (engineRef.current) engineRef.current.defaultRisk = patch.risk ?? engineRef.current.defaultRisk;
      engineRef.current?.updateDrawing(id, patch);
    },
    onDelete: (id: string) => engineRef.current?.deleteDrawing(id), onClearAll: () => setAskClear(true),
  };
  const chosen = selected ? list.find((d) => d.id === selected) : undefined;
  const shot = () => {
    const e = engineRef.current;
    if (!e) return;
    const canvas = e.snapshot(`${symbol} · ${TF_LONG[tf]}${cmp ? ` vs ${cmp.symbol}` : ""}`);
    canvas.toBlob((b) => {
      if (!b) return;
      download(b, `${symbol.replace(/[^A-Za-z0-9_-]+/g, "-")}-${TF_LABEL[tf]}.png`);
    }, "image/png");
  };
  const toggleFull = () => {
    const next = !full;
    setFull(next);
    const el = rootRef.current!;
    if (next) el.requestFullscreen?.().catch(() => { /* the CSS version is enough */ });
    else if (document.fullscreenElement) document.exitFullscreen?.().catch(() => {});
  };
  useEffect(() => {
    const off = () => { if (!document.fullscreenElement) setFull(false); };
    document.addEventListener("fullscreenchange", off);
    return () => document.removeEventListener("fullscreenchange", off);
  }, []);
  useEffect(() => {
    rootRef.current!.dataset.full = String(full);
    if (!full) return;
    const prev = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const esc = (e: KeyboardEvent) => { if (e.key === "Escape" && !engineRef.current?.tool) setFull(false); };
    window.addEventListener("keydown", esc);
    return () => { document.body.style.overflow = prev; window.removeEventListener("keydown", esc); };
  }, [full]);
  // an unknown symbol ("ZZZZ") is said under the box, in words, and the box stays open to fix it; before, nothing was
  // said where the person was looking (DD-042)
  const doCompare = async (sym: string) => {
    if (!compareLoad) return;
    const want = sym.trim().toUpperCase();
    if (!want) { setCmpErr("Type a symbol to compare with."); return; }
    if (want === symbol.toUpperCase()) { setCmpErr(`That's ${symbol} itself. Type another symbol.`); return; }
    setCmpBusy(true); setCmpErr("");
    try {
      const bars = toBars(await compareLoad(want));
      if (!bars.length) throw new Error("none");
      setCmp({ symbol: want, bars });
      setMenu(null); setCmpText("");
    } catch (err) {
      const status = (err as { status?: number })?.status;
      setCmpErr(status && status >= 500 ? "Prices couldn't be read just now. Try again in a moment." : `No prices found for ${want}. Check the symbol${props.compareHint ? ` (${props.compareHint.replace(/^e\.g\. /, "like ")})` : ""}.`);
    } finally { setCmpBusy(false); }
  };

  // the Compare page's second company, drawn once the first one's candles are in (DD-060)
  const autoCmp = useRef("");
  useEffect(() => {
    const w = props.compareWith?.trim().toUpperCase();
    if (!w || status !== "ready" || autoCmp.current === w) return;
    autoCmp.current = w;
    void doCompare(w);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [props.compareWith, status]);

  // close a menu on a click outside it or Esc
  useEffect(() => {
    if (!menu && !edit) return;
    const close = (e: Event) => { if (!(e.target as HTMLElement).closest?.(".pc-wrap, .pc-pop")) { setMenu(null); setEdit(null); } };
    // (A11Y-007) with focus inside a menu, Esc closes it and focus goes back to its button, not to the top of the page
    const esc = (e: KeyboardEvent) => {
      if (e.key !== "Escape") return;
      const a = document.activeElement as HTMLElement | null;
      const back = a?.closest(".pc-wrap")?.querySelector<HTMLElement>(":scope > button") ?? (a?.closest(".pc-pop[role=dialog]") ? editBtn.current : null);
      setMenu(null); setEdit(null);
      back?.focus();
    };
    document.addEventListener("pointerdown", close);
    document.addEventListener("keydown", esc);
    return () => { document.removeEventListener("pointerdown", close); document.removeEventListener("keydown", esc); };
  }, [menu, edit]);

  // the settings box opens beside the legend, far from the keyboard's place in the page: focus goes into it (A11Y-007)
  useEffect(() => { if (edit) editBox.current?.querySelector<HTMLElement>("input, button")?.focus(); }, [edit]);

  // ---------- the legend ----------
  const e = engineRef.current;
  const h = e ? e.legendHover() : hover;   // read from the live bars, not the throttled pointer snapshot
  const fmt = (v: number | null | undefined) => (v == null || !Number.isFinite(v) ? "–" : (e ? e.priceText(v) : String(v)));
  const chg = h && h.prev ? h.bar.c - h.prev.c : null;
  const chgPct = h && h.prev && h.prev.c ? ((h.bar.c / h.prev.c) - 1) * 100 : null;
  const sw = (color: string, dash = false) => <span className={`sw${dash ? " dash" : ""}`} style={dash ? { color } : { background: color }} aria-hidden="true" />;
  const th = e ? readThemeCached(rootRef.current) : null;
  const slotColor = (slot: number) => (th ? th.slots[slot % th.slots.length] : "currentColor");
  // the compared symbol's % is from the left edge of the window shown, and the legend says so ("+1.1% since 29 Oct 2025"): next
  // to the company's own day change and the table's 1Y it was the third unlabelled percentage on the page (LIVE1A-049)
  const cmpFrom = (() => {
    if (!e || !cmp || !h) return null;
    const [a] = e.visibleRange();
    return e.bars[a]?.t ?? null;
  })();
  const cmpPct = (() => {
    if (!e || !cmp || !h || cmpFrom == null) return null;
    const first = indexAtOrBefore(cmp.bars, cmpFrom);
    const now = indexAtOrBefore(cmp.bars, h.bar.t);
    return first >= 0 && now >= 0 ? (cmp.bars[now].c / cmp.bars[first].c - 1) * 100 : null;
  })();

  const lastBars = table && e ? e.bars.slice(-60).reverse() : [];
  const first = e?.bars[0], last = e?.bars[e.bars.length - 1];
  const summary = first && last
    ? `${symbol}, ${TF_LONG[tf].toLowerCase()} candles from ${new Date(first.t).toLocaleDateString("en-GB")} to ${new Date(last.t).toLocaleDateString("en-GB")}. Last close ${fmt(last.c)}.`
    : `${symbol} price chart.`;
  const tfSelect = offered.length > 1, ranges = RANGES.filter((r) => offered.includes(r.tf) || offered.includes("1d"));
  // each indicator in a pane of its own (RSI, MACD) adds its height to the chart, so the candles keep theirs: with BB, RSI
  // and MACD on, the price pane was about 170px of a fixed 418 (DD-040)
  const ownPanes = studies.filter((s) => STUDY[s.type]?.pane === "own").length;
  // the plan's limits on indicators and on charts that keep drawings, said before they are met (MW-1)
  const planName = me?.plan_info.name ?? "Free";
  const nextWith = (key: "chart_indicators" | "chart_saves") => (me ? nextPlanWith(me.plan, key) : null);
  const studyLimit = me ? indicatorsSaid({ indicators: me.plan_info.chart_indicators ?? null, next: { indicators: nextWith("chart_indicators") } }, mine.length, planName) : null;
  const keptSaid = kept && me && (list.length > 0 || mine.length > 0) ? chartsSaid(me.plan_info.chart_saves ?? null, kept.charts, kept.saved, nextWith("chart_saves"), planName) : null;
  const formingIn = flags.live ? closesIn(e?.bars[e.bars.length - 1], tf, now, props.feed?.market) : null;
  const lastBar = e?.bars[e.bars.length - 1];
  const pill = marketPill(props.marketOpen, flags, streaming, formingIn != null, lastBar, tf, props.market ?? props.feed?.market);
  const stageH = height + ownPanes * PANE_ADD;

  // VR6-018: the view buttons (zoom, reset, picture, full screen) sat alone on a second line at the right of the toolbar on a laptop;
  // they now join the scale buttons under the chart (one row of controls there, with room). VR7-010: on a phone too (reset and full screen after the
  // scale buttons): in the bar they were alone on a third line at the right of a 360px screen
  const viewButtons = (
    <span className="pc-end">
      <button type="button" className="pc-btn icon pc-hide-phone" aria-label="Zoom out" title="Zoom out" onClick={() => engineRef.current?.zoomBy(0.8)}>{ICON.zoomOut}</button>
      <button type="button" className="pc-btn icon pc-hide-phone" aria-label="Zoom in" title="Zoom in" onClick={() => engineRef.current?.zoomBy(1.25)}>{ICON.zoomIn}</button>
      <button type="button" className="pc-btn icon" aria-label="Reset the view" title="Reset the view (double-click the chart)" onClick={() => { engineRef.current?.resetView(); if (range) applyRange(range); }}>{ICON.reset}</button>
      {props.page ? <button type="button" className="pc-btn pc-hide-phone" title="Download as PNG" onClick={shot}>{ICON.camera}Save picture</button>
        : <button type="button" className="pc-btn icon pc-hide-phone" aria-label="Download as PNG" title="Download as PNG" onClick={shot}>{ICON.camera}</button>}
      <button type="button" className="pc-btn icon" aria-label={full ? "Exit full screen" : "Full screen"} title={full ? "Exit full screen" : "Full screen"} aria-pressed={full} onClick={toggleFull}>{full ? ICON.exit : ICON.full}</button>
    </span>
  );
  const endTools = <span className="pc-endtools"><HistoryButtons canUndo={ui.canUndo} canRedo={ui.canRedo} onUndo={drawProps.onUndo} onRedo={drawProps.onRedo} /><ShortcutsButton /></span>;
  const types = CHART_TYPES.filter((c) => !props.closesOnly || ["line", "area", "baseline"].includes(c.type));
  const chartType = (
    <select className="pc-sel" aria-label="Chart type" value={shownType} onChange={(ev) => { touched.current = true; setType(ev.target.value as ChartType); }}>
      {types.map((c) => <option key={c.type} value={c.type}>{c.name}</option>)}
    </select>
  );
  const timeframes = <>
    {/* on a phone the timeframe is one box beside the chart type, so the chart isn't four rows of buttons down (R1-080) */}
    {tfSelect && tight && (
      <select className="pc-sel" aria-label="Timeframe" value={offered.includes(tf) ? tf : ""} onChange={(ev) => pickTf(ev.target.value as Tf)}>
        {!offered.includes(tf) && <option value="">{TF_CHIP[tf] ?? tf}</option>}
        {offered.map((t) => <option key={t} value={t}>{TF_CHIP[t]}</option>)}
      </select>
    )}
    {tfSelect && !tight && (
      <div className="pc-tf">
        <ChipBar label="Timeframe" value={tf} onChange={(v) => pickTf(v as Tf)} options={offered.map((t) => ({ value: t, label: offered.length > 6 ? TF_LABEL[t] : TF_CHIP[t] }))}
          custom={offered.length > 6 ? undefined : { storageKey: "stratlab.chips.pricechart", units: CHART_TF_UNITS, defaultUnit: "min", validate: chartTfCheck(offered) }} />
      </div>
    )}
  </>;
  return (
    <div ref={rootRef} className={`pc${props.page ? " pc-page" : ""}${full ? " pc-full" : ""}${narrow ? " pc-narrow" : ""}`} data-testid="price-chart" data-height={stageH} data-at={h && status !== "loading" ? h.bar.t : undefined} data-hovering={hover && status !== "loading" ? "1" : undefined} style={{ ["--pc-h" as string]: `${stageH}px` }}>
      <div className="pc-bar" role="toolbar" aria-label="Chart tools">
        {props.page && timeframes}
        {props.page ? <Pick label="Candles" value={shownType} fallback="candles" onChange={(v) => { touched.current = true; setType(v as ChartType); }} options={types.map((c) => ({ value: c.type, label: c.name }))} /> : chartType}
        {!props.page && timeframes}
        <div className="pc-wrap">
          <button type="button" className="pc-btn" aria-haspopup="menu" aria-expanded={menu === "studies"} onClick={() => setMenu(menu === "studies" ? null : "studies")}>Indicators{props.page && studies.length > 0 && <b>{studies.length} on</b>}</button>
          {menu === "studies" && (
            <div className="pc-pop" role="menu" aria-label="Add an indicator" ref={keepInView}>
              {studyLimit && <p className="pc-pop-note" role="status">{studyLimit} <Link to="/plans">See plans</Link></p>}
              {STUDIES.map((d) => <button key={d.type} type="button" role="menuitem" className="item" title={d.detail} disabled={!!studyLimit} onClick={() => addStudy(d.type)}>{d.name}<small>{d.about}</small></button>)}
            </div>
          )}
        </div>
        {props.page && load && (
          <Pick label="Range" value={range ?? ""} fallback="1Y" onChange={(v) => v && pickRange(v as RangeKey)} options={[...(range ? [] : [{ value: "", label: "As you moved it" }]), ...ranges.map((r) => ({ value: r.key, label: RANGE_WORDS[r.key] }))]} />
        )}
        {phone && <button type="button" className="pc-btn" aria-haspopup="dialog" aria-expanded={sheet} aria-pressed={!!tool || sheet} onClick={() => setSheet(!sheet)}>Draw</button>}
        {/* undo, redo and the shortcuts wrap as one group: the (i) was left alone on a row in a narrow panel (MWR1-011). On a phone
            they move into the Draw sheet (they act on drawings), so the bar is two rows, not three, at 360-390px (LO1-1) */}
        {!phone && !props.page && endTools}
        {askClear && (
          <ConfirmDialog title="Remove every drawing on this chart?" confirmLabel="Remove drawings" onClose={() => setAskClear(false)}
            onConfirm={() => { engineRef.current?.clearDrawings(); setAskClear(false); }}>The lines and shapes you drew here are removed. You can undo this with Ctrl/Cmd+Z. The chart itself is not changed.</ConfirmDialog>
        )}
        {compareLoad && (
          <div className="pc-wrap">
            {cmp ? <button type="button" className="pc-btn" aria-pressed="true" onClick={() => { setCmp(null); setMode("normal"); }} title="Stop comparing">vs {cmp.symbol} ✕</button>
              : <button type="button" className="pc-btn" aria-haspopup="dialog" aria-expanded={menu === "compare"} onClick={() => setMenu(menu === "compare" ? null : "compare")}>Compare</button>}
            {menu === "compare" && (
              <form className="pc-pop right" onSubmit={(ev) => { ev.preventDefault(); doCompare(cmpText); }} aria-label="Compare with another symbol">
                <label>Symbol<input autoFocus value={cmpText} onChange={(ev) => { setCmpText(ev.target.value); setCmpErr(""); }} placeholder={props.compareHint ?? "e.g. TCS"} maxLength={20}
                  aria-label="Symbol to compare" aria-invalid={!!cmpErr} aria-describedby={cmpErr ? "pc-cmp-err" : undefined} /></label>
                {/* a solid button that is always pressable, so it never reads as a greyed-out option (DD-042) */}
                <button type="submit" className="pc-btn primary" disabled={cmpBusy}>{cmpBusy ? "Loading…" : "Compare"}</button>
                <small className="pc-pop-note">Both are drawn on a % scale from the first candle on screen.</small>
                {cmpErr && <span id="pc-cmp-err" className="pc-pop-err" role="alert">{cmpErr}</span>}
              </form>
            )}
          </div>
        )}
      </div>

      <div className="pc-main" onKeyDown={(ev) => {
        if (editable(ev.target)) return;
        if ((ev.target as HTMLElement).tagName === "BUTTON" && !ev.ctrlKey && !ev.metaKey && !/^[A-Za-z]$/.test(ev.key) && ev.key !== "Delete") return;
        // the number keys pick a timeframe and [ and ] step through them (the workspace's chart, which has them all)
        if (load && !ev.ctrlKey && !ev.metaKey && !ev.altKey) {
          const hot = TF_KEYS[ev.key] as Tf | undefined;
          if (hot && offered.includes(hot)) { ev.preventDefault(); pickTf(hot); return; }
          if (ev.key === "[" || ev.key === "]") { ev.preventDefault(); pickTf(stepTf(offered, tf, ev.key === "]" ? 1 : -1)); return; }
        }
        if (engineRef.current?.key(ev.nativeEvent)) { ev.preventDefault(); syncData(); }
      }}>
      {!phone && <DrawRail {...drawProps} />}
      <div ref={stageRef} className="pc-stage" tabIndex={0} role="group" aria-label={`${symbol} price chart. Arrow keys move it, plus and minus zoom, letters pick drawing tools, Delete removes the selected drawing.`}>
        <div ref={canvasRef} className="pc-canvas" role="img" aria-label={summary} />
        <div className="pc-legend" role="group" aria-label="Legend">
          <div aria-hidden="true">
            <span className="title">{symbol}</span><span className="k">{TF_LONG[tf]}</span>
            {/* the old view's candle under the new view's label for the ~2 s a range loads read as a wrong change (R86-006) */}
            {h && status !== "loading" && <>
              {shownType !== "line" && shownType !== "area" && shownType !== "baseline" && <>
                <span className="pc-hide-phone"><span className="k">O</span>{fmt(h.bar.o)}</span><span className="pc-hide-phone"><span className="k">H</span>{fmt(h.bar.h)}</span><span className="pc-hide-phone"><span className="k">L</span>{fmt(h.bar.l)}</span>
              </>}
              <span><span className="k">C</span>{fmt(h.bar.c)}</span>
              {chg != null && <span className={`${signCls(chg, signedPct(chgPct))} pc-chg`}><span className="k" title="Close compared with the previous candle's close">{TF_LABEL[tf]} change:</span> {arrowOf(chg, signedPct(chgPct))} {e ? e.priceText(Math.abs(chg), h!.bar.c) : ""} ({signedPct(chgPct)})</span>}
            </>}
          </div>
          {(pill || formingIn != null) && (
            <div className="pc-live">
              {pill && <span className={`pc-pill ${pill.cls}`} title={pill.title}>{pill.cls === "live" && <i aria-hidden="true" />}{pill.text}</span>}
              {formingIn != null && <span title={`Time left in this ${TF_CHIP[tf]} candle`}><span className="k">Closes in</span>{countdown(formingIn)}</span>}
            </div>
          )}
          {h && showVolume && h.bar.v > 0 && <div className="pc-hide-phone"><span><span className="k">Vol</span>{compact(h.bar.v)}</span></div>}
          {cmp && <div>{sw(th?.ink ?? "currentColor")}<span>{cmp.symbol}</span><span className={signCls(cmpPct, signedPct(cmpPct))}>{signedPct(cmpPct)}</span>{cmpFrom != null && <span className="k" data-testid="pc-cmp-since">since {new Date(cmpFrom).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" })}</span>}</div>}
          {e?.studies.map((s) => {
            const i = h?.index ?? -1;
            const own = STUDY[s.config.type].params.length > 0;
            return (
              <div key={s.config.id} className="study" data-study={s.config.type}>
                {sw(typeof s.lines[0].color === "number" ? slotColor(s.lines[0].color) : s.lines[0].color === "up" ? th?.up ?? "" : s.lines[0].color === "down" ? th?.down ?? "" : th?.muted ?? "",
                  !!s.lines[0].dash || (typeof s.lines[0].color === "number" && s.lines[0].color >= 3))}
                <span>{s.label}</span>
                {s.lines.map((l) => <span key={l.name} className="num">{s.lines.length > 1 && <span className="k">{l.name}</span>}{i >= 0 ? fmt(l.values[i]) : "–"}</span>)}
                {s.stage && i >= 0 && Number.isFinite(s.stage[i]) && <span title={STAGE_MEANING[s.stage[i]]}>{STAGE_NAMES[s.stage[i]]}</span>}
                {s.hist && i >= 0 && <span><span className="k">Gap</span>{fmt(s.hist[i])}</span>}
                {own && <button type="button" aria-label={`Settings for ${s.label}`} title="Settings" onClick={(ev) => { editBtn.current = ev.currentTarget; setEdit(edit === s.config.id ? null : s.config.id); }}>⚙</button>}
                <button type="button" aria-label={`Remove ${s.label}`} title="Remove" onClick={() => removeStudy(s.config.id)}>✕</button>
              </div>
            );
          })}
        </div>
        {edit && (() => {
          const s = studies.find((x) => x.id === edit);
          if (!s) return null;
          return (
            <div className="pc-pop" style={{ top: 40, left: 8 }} role="dialog" aria-label={`${studyLabel(s)} settings`} ref={editBox}>
              <b style={{ padding: "4px 6px" }}>{STUDY[s.type].name}</b>
              {STUDY[s.type].params.map((p, i) => (
                <label key={p.label}>{p.label}
                  <input type="number" inputMode="decimal" min={p.min} max={p.max} step={p.step} defaultValue={s.params[i]}
                    onChange={(ev) => { const v = Number(ev.target.value); if (Number.isFinite(v) && ev.target.value !== "") setParam(s.id, i, v); }} />
                </label>
              ))}
              {!STUDY[s.type].params.length && <span className="pc-note" style={{ padding: "4px 6px" }}>No settings.</span>}
              <button type="button" className="pc-btn" onClick={() => { setEdit(null); editBtn.current?.focus(); }}>Done</button>
            </div>
          );
        })()}
        {status === "loading" && <div className="pc-status">Loading prices…</div>}
        {status === "empty" && <div className="pc-status">No candles for this timeframe yet.</div>}
        {status === "error" && <div className="pc-status"><div>Couldn't load prices: {error}<br /><button type="button" className="pc-btn pc-retry" onClick={() => setAttempt((n) => n + 1)}>Try again</button></div></div>}
        {fetchingMore && <div className="pc-loading-more">Loading older candles…</div>}
        {chosen && !ui.hideAll && (
          <SelectionBar d={chosen} symbol={currencySymbol(currency) || ""} focusText={focusText} onUpdate={(patch) => drawProps.onUpdate(chosen.id, patch)}
            onDelete={() => drawProps.onDelete(chosen.id)} onDuplicate={() => engineRef.current?.duplicate(chosen.id)} />
        )}
      </div>
      </div>
      {phone && sheet && <DrawSheet {...drawProps} onClose={() => setSheet(false)} />}

      <div className="pc-foot">
        {load && props.page ? null : load ? (
          <div className="pc-seg" role="radiogroup" aria-label="Range">
            {ranges.map((r) => (
              <button key={r.key} type="button" className="pc-btn" role="radio" aria-checked={range === r.key} onClick={() => pickRange(r.key)}>{r.key}</button>
            ))}
          </div>
        ) : <span className="pc-note">{TF_LONG[tf]} candles</span>}
        <div className="pc-foot-r">
          {props.page && !phone ? <span className="pc-left">{endTools}{viewButtons}</span> : viewButtons}
          <div className="pc-seg" role="group" aria-label="Scale">
            {!props.noVolume && <button type="button" className="pc-btn" aria-pressed={volume} onClick={() => { touched.current = true; setVolume(!volume); }} title="Volume bars">Vol</button>}
            <button type="button" className="pc-btn" aria-pressed={mode === "percent"} onClick={() => setMode(mode === "percent" ? "normal" : "percent")} title="Percent scale, from the first candle on screen">%</button>
            <button type="button" className="pc-btn" aria-pressed={mode === "log"} onClick={() => setMode(mode === "log" ? "normal" : "log")} title="Log scale">Log</button>
            <button type="button" className="pc-btn" aria-pressed={auto} onClick={() => { engineRef.current?.setAuto(!auto); setAuto(!auto); }} title="Fit prices to the candles on screen">Auto</button>
            <button type="button" className="pc-btn" aria-pressed={table} onClick={() => { setTable(!table); setTick((x) => x + 1); }} title="The candles as a table">Table</button>
          </div>
        </div>
      </div>
      {saveNote && <p className="pc-note" role="alert">{saveNote}</p>}
      {keptSaid && !saveNote && <p className="pc-note" role="status">{keptSaid} <Link to="/plans">See plans</Link></p>}
      {error && status === "ready" && <p className="pc-note" role="status">{error}</p>}
      {props.note && <p className="pc-note">{props.note}</p>}
      {tool && <p className="pc-note" role="status">{TOOL[tool].name}: {phone ? TOOL_HINT[tool].replace(/Click/g, "Tap").replace("Press and drag", "Drag").replace(" Esc cancels.", "") : TOOL_HINT[tool]}{ui.step > 0 ? ` (${ui.step} placed)` : ""}</p>}
      {table && (
        <div className="pc-table">
          <table>
            <caption className="sr-only">{symbol} {TF_LONG[tf].toLowerCase()} candles, newest first</caption>
            <thead><tr><th scope="col">{intraday ? "Time" : "Date"}</th><th scope="col">Open</th><th scope="col">High</th><th scope="col">Low</th><th scope="col">Close</th><th scope="col">Volume</th></tr></thead>
            <tbody>{lastBars.map((b) => (
              <tr key={b.t}><td>{wallText(b.w, intraday)}</td><td>{fmt(b.o)}</td><td>{fmt(b.h)}</td><td>{fmt(b.l)}</td><td>{fmt(b.c)}</td><td>{b.v ? compact(b.v) : "–"}</td></tr>
            ))}</tbody>
          </table>
        </div>
      )}
    </div>
  );
}

let themeCache: { el: HTMLElement | null; at: number; th: Theme } | null = null;
/** The theme for legend swatches, read at most every half second. */
function readThemeCached(el: HTMLElement | null): Theme | null {
  if (!el) return null;
  const now = performance.now();
  if (!themeCache || themeCache.el !== el || now - themeCache.at > 500) themeCache = { el, at: now, th: readTheme(el) };
  return themeCache.th;
}

/** +1.23%, −0.40%, or 0.00% when it rounds to nothing. */
function signedPct(v: number | null): string {
  if (v == null || !Number.isFinite(v)) return "–";
  const t = Math.abs(v).toFixed(2);
  return t === "0.00" ? "0.00%" : `${v > 0 ? "+" : "−"}${t}%`;
}

function compact(v: number): string {
  const a = Math.abs(v);
  if (a >= 1e9) return `${(v / 1e9).toFixed(2)}B`;
  if (a >= 1e6) return `${(v / 1e6).toFixed(2)}M`;
  if (a >= 1e3) return `${(v / 1e3).toFixed(1)}K`;
  return String(Math.round(v));
}

function wallText(w: number, intraday: boolean): string {
  const d = new Date(w);
  const date = `${d.getUTCDate()} ${["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"][d.getUTCMonth()]} ${d.getUTCFullYear()}`;
  return intraday ? `${date} ${String(d.getUTCHours()).padStart(2, "0")}:${String(d.getUTCMinutes()).padStart(2, "0")}` : date;
}


