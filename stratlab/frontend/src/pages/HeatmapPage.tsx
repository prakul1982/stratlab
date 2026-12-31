import { sectorName } from "../lib/sectorName";
import { useEffect, useMemo, useRef, useState } from "react";
import { useOrder } from "../lib/kept";
import { Link, useSearchParams } from "react-router-dom";
import { api, ApiError } from "../lib/api";
import { endLabel, bigMoney, fmtDate, pct, price } from "../lib/format";
import { eyebrowOf } from "../lib/eyebrow";
import { useApp } from "../lib/app";
import { groupFor } from "../lib/breadthPick";
import { marketState } from "../lib/marketHours";
import { researchApi, useRegion, type Region } from "../lib/research";
import { moved, MOVES } from "../lib/movers";
import { PERIODS, closesNote, colorValue, dayLine, isPeriod, matches, moveWords, sectorEnds, sizeValue, type ColorBy, type GroupBy, type HeatView, type Over, type Period, type Placed, type SizeBy, type Tile } from "../lib/heatmap";
import { fullOf, OWN, overWords, PERIOD_ALLOWED, PERIOD_OPTIONS, periodCustom, periodName, periodNames, placeOf, useOwnMoves } from "../lib/ownPeriod";
import { TYPED, useViewState } from "../lib/viewState";
import { Treemap, TreemapLegend } from "../components/chart/Treemap";
import { Card, DataTable, EmptyState, ErrorState, Seg, Signed, Working, usePhone, type Column } from "../components/kit";
import { Behind, BehindPart, CalmHead, filterChips, FilterBar, FindBox, holdsOf, HowMade, Lead, parseCustom, Pick, PickMany, ViewControls } from "../components/viz";
import { Figures } from "../components/invest/Figures";
import { ReportScope } from "../components/kit/ReportFigure";
import { DEMERGER_LINE } from "../components/DemergerNote";

/* /invest/heatmap (L4): a market as one picture. Every company of a group is a tile, sized by its market value (or equally, or by the
 * value traded) and coloured by its change over a period (or that change against the index, or its volume against its average),
 * grouped by sector or industry. With ?theme=<a theme>, the tiles are that theme's companies, grouped by the layers of its chain.
 * The figures are the daily closes the app already stores (one read; the settings below change the picture without another).
 * Release 241 (owner, 26 Dec): one row of filters for the picture and the list, any dates and any market value under "Custom…", and the
 * list of every company with all its periods closed under the map.
 * Facts only: a tile says what the price did, never what to do about it. */

const COLORS: { value: ColorBy; label: string }[] = [{ value: "change", label: "Change" }, { value: "vs", label: "Vs index" }, { value: "volume", label: "Volume" }];
const SIZES: { value: SizeBy; label: string }[] = [{ value: "cap", label: "Market value" }, { value: "equal", label: "Equal" }, { value: "traded", label: "Value traded" }];
// the smallest market value offered, in the market's own unit (₹ crore, $ million)
const MIN_CAPS: Record<Region, { value: string; label: string }[]> = {
  IN: [{ value: "", label: "Any size" }, { value: "1000", label: "₹1,000 cr and up" }, { value: "5000", label: "₹5,000 cr and up" }, { value: "20000", label: "₹20,000 cr and up" }, { value: "100000", label: "₹1 lakh cr and up" }],
  US: [{ value: "", label: "Any size" }, { value: "2000", label: "$2B and up" }, { value: "10000", label: "$10B and up" }, { value: "50000", label: "$50B and up" }, { value: "200000", label: "$200B and up" }],
};
const UNIT: Record<Region, number> = { IN: 1e7, US: 1e6 };
const CCY: Record<Region, string> = { IN: "INR", US: "USD" };
/** The unit a market value is typed in under "Custom…", and the largest one the server reads. */
const CAP_IN: Record<Region, string> = { IN: "₹ cr", US: "$ million" };
const MAX_CAP = 1e9;
const GROUPS: { value: GroupBy; label: string }[] = [{ value: "sector", label: "Sector" }, { value: "industry", label: "Industry" }, { value: "none", label: "None" }];
const THEME_GROUPS: { value: GroupBy; label: string }[] = [{ value: "layer", label: "Layer" }, { value: "sector", label: "Sector" }, { value: "none", label: "None" }];
const FILTERS = ["u", "p", "min", "sec", "mv", "q"] as const;
const DEFAULTS = { u: "", p: "1d", min: "", sec: "", mv: "", q: "", c: "change", s: "cap", g: "", cols: "" };
const values = (o: { value: string }[]) => o.map((x) => x.value);
const ALLOWED = { p: PERIOD_ALLOWED, mv: [...values(MOVES), TYPED], c: values(COLORS), s: values(SIZES), g: ["", ...values(GROUPS), "layer"] };
/** Rows of the list drawn at a time, a computer's and a phone's; the next come as it is scrolled. */
const STEPS = [120, 40];

/** A colour figure as text: "+1.2%", "+1.2 pts" against the index, "1.8×" of the average volume. */
export function figureText(v: number | null, by: ColorBy): string {
  if (v == null) return "–";
  if (by === "volume") return `${v.toFixed(1)}×`;
  return by === "vs" ? pct(v, 1).replace("%", " pts") : pct(v, 1);
}

const toneOf = (v: number) => (v > 0 ? ("up" as const) : v < 0 ? ("down" as const) : undefined);
/** The room a map has over the whole screen, under its title line and over its legend. */
const fullHeight = () => Math.max(320, window.innerHeight - 190);
type ThemeCos = { name: string; layers: Map<string, string>; symbols: string[] };

export function HeatmapPage() {
  const [region, setRegion] = useRegion();
  const [params, setParams] = useSearchParams();
  const theme = (params.get("theme") ?? "").trim();
  const { view: v, set, reset } = useViewState(theme ? "heatmap.theme" : `heatmap.${region}`, DEFAULTS, ALLOWED);
  const universe = theme ? "" : groupFor(region, v.u), typed = parseCustom(v.min);
  const minCap = MIN_CAPS[region].some((o) => o.value === v.min) || typed?.kind === "range" ? v.min : "";
  const [from, to] = typed?.kind === "range" ? [typed.from, typed.to] : [minCap ? Number(minCap) : null, null];
  // a period only the pages of many companies offer reads as a day; the reader's own two days stand in the seventh place of each row
  const per = isPeriod(v.p) || placeOf(v.p) === OWN ? v.p : "1d", pi = placeOf(per), names = periodNames(per), mine = useOwnMoves(region, per);
  const over = useMemo<Over>(() => (pi === OWN ? { place: OWN, full: fullOf(per) } : (per as Period)), [pi, per]);
  const color = v.c as ColorBy, size = v.s as SizeBy, groups = theme ? THEME_GROUPS : GROUPS;
  const group = groups.some((g) => g.value === v.g) ? (v.g as GroupBy) : groups[0].value;
  const phone = usePhone(), STEP = STEPS[phone ? 1 : 0];

  const [view, setView] = useState<HeatView | null>(null);
  const [cos, setCos] = useState<ThemeCos | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [again, setAgain] = useState(0);
  const [sort, setSort] = useOrder<{ key: string; desc: boolean }>("companies", { key: "cap", desc: true });
  const seq = useRef(0);
  // the map over the whole screen: Esc or Close goes back
  const [full, setFull] = useState(false), [tall, setTall] = useState(0);
  useEffect(() => {
    if (!full) return;
    const size = () => setTall(fullHeight()), esc = (e: KeyboardEvent) => { if (e.key === "Escape") setFull(false); };
    size(); window.addEventListener("resize", size); document.addEventListener("keydown", esc); document.body.style.overflow = "hidden";
    return () => { window.removeEventListener("resize", size); document.removeEventListener("keydown", esc); document.body.style.overflow = ""; };
  }, [full]);
  // a link from before the list was a part under the map (?view=table) opens it
  useEffect(() => {
    if (params.get("view") === "table") setParams((q) => { const n = new URLSearchParams(q); n.delete("view"); n.set("open", "companies"); return n; }, { replace: true, preventScrollReset: true });
  }, []); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    const mine = ++seq.current;
    setBusy(true); setError(null);
    setView((w) => (w && w.market === region ? w : null));      // another market's tiles are not shown in this one's units
    const load = async (): Promise<[HeatView, ThemeCos | null]> => {
      const q = new URLSearchParams({ market: region });
      if (from != null) q.set("min_cap", String(Math.min(from, MAX_CAP)));
      if (to != null) q.set("max_cap", String(Math.min(to, MAX_CAP)));
      if (!theme) {
        if (universe) q.set("universe", universe);
        return [await api<HeatView>(`/invest/heatmap?${q}`), null];
      }
      // a theme: its companies from the theme's own map (each in the first layer that names it), then their tiles
      const m = await researchApi.sector(region, theme);
      const layers = new Map<string, string>();
      for (const x of m.value_chain ?? []) for (const c of x.companies ?? []) if (!layers.has(c.ticker)) layers.set(c.ticker, x.layer || "Other");
      for (const x of m.sub_themes ?? []) for (const c of x.companies ?? []) if (!layers.has(c.ticker)) layers.set(c.ticker, "Named in a sub-theme only");
      const symbols = [...layers.keys()].slice(0, 300);
      const t: ThemeCos = { name: m.sector || theme, layers, symbols };
      if (!symbols.length) return [{ market: region, universe: null, universe_name: null, universes: [], periods: [...PERIODS], as_of: null, cap_unit: "", index: { name: "", r: null }, pending: false, min_cap: null, tiles: [], members: 0, with_prices: 0, matching: 0, shown: 0 }, t];
      q.set("symbols", symbols.join(","));
      return [await api<HeatView>(`/invest/heatmap?${q}`), t];
    };
    load().then(([w, t]) => { if (mine === seq.current) { setView(w); setCos(t); } })
      .catch((e) => {
        if (mine !== seq.current) return;
        // a group from an old link that this market doesn't have: the market's own first group
        if (e instanceof ApiError && e.status === 404 && universe) { set({ u: "" }); return; }
        setError(e instanceof ApiError ? e.message : "The heatmap couldn't be read."); setView(null);
      })
      .finally(() => { if (mine === seq.current) setBusy(false); });
  }, [region, universe, from, to, theme, again]); // eslint-disable-line react-hooks/exhaustive-deps

  // every company of the group, with its theme's layer and the move over the reader's own days when there are any
  const every: Tile[] = useMemo(() => (view?.tiles ?? []).map((t) => ({ ...t, ...(cos ? { layer: cos.layers.get(t.s) ?? "Other" } : {}), ...(pi === OWN ? { r: [...t.r, mine.moves?.stocks[t.s] ?? null] } : {}) })), [view, cos, pi, mine.moves]);
  const index = useMemo(() => (pi === OWN && view?.index.r ? [...view.index.r, mine.moves?.index[view.universe ?? ""] ?? null] : view?.index.r ?? null), [view, pi, mine.moves]);
  const sectors = useMemo(() => [...new Set(every.map((t) => sectorName(t.sec)))].sort(), [every]);
  const picked = useMemo(() => v.sec.split("|").filter((s) => sectors.includes(s)), [v.sec, sectors]);
  const holds = useMemo(() => holdsOf(every.map((t) => t.r[pi])), [every, pi]);
  // what the filters leave: the map draws it, the facts count it and the list holds it
  const tiles = useMemo(() => every.filter((t) => (!picked.length || picked.includes(sectorName(t.sec))) && moved(v.mv, t.r[pi])), [every, picked, v.mv, pi]);
  // known before the map is drawn, so its line never comes late and moves the map
  const leftOut = useMemo(() => tiles.filter((t) => sizeValue(t, size) == null).length, [tiles, size]);
  const onMap = Math.max(0, tiles.length - leftOut);
  const noIndex = color === "vs" && index?.[pi] == null;
  const counts = useMemo(() => {
    let up = 0, down = 0, flat = 0;
    for (const t of tiles) { const x = t.r[pi]; if (x == null) continue; if (x > 0) up++; else if (x < 0) down++; else flat++; }
    return { up, down, flat };
  }, [tiles, pi]);
  const ccy = CCY[region], unit = UNIT[region];
  const capText = (x: number | null) => (x == null ? "–" : bigMoney(x * unit, ccy));
  const href = (t: Tile) => `/research/${region}/${encodeURIComponent(t.s)}`;
  const name = cos ? cos.name : view?.universe_name ?? "", said = periodName(per), overSaid = overWords(per);
  const colorTitle = color === "change" ? `Change ${overSaid}` : color === "vs" ? `Change less the index's, ${overSaid}` : "Volume against its 20-day average";
  const asOf = view?.as_of ? fmtDate(view.as_of) : null;
  const { markets, marketsRead } = useApp();
  const open = (() => { const m = markets.find((x) => x.id === region); return m ? marketState(m).open : false; })();      // LIVE9A-010
  // LIVE13A-012/-029: the live round's prices in the session and the day's last trades after the bell, said as such
  const line = view ? dayLine(view, open, "map", (d) => fmtDate(d), region === "IN" ? "IST" : "ET") : null;
  const priceLabel = line?.price ?? "Last close";
  const tip = (p: Placed) => {
    const t = p.tile, vs = colorValue(t, "vs", over, index);
    return (
      <>
        <div className="hm-tip-name">{t.n}</div>
        <div className="hm-tip-sub">{t.s}{t.layer ? ` · ${t.layer}` : t.sec ? ` · ${t.sec}` : ""}</div>
        <dl>
          <dt>{priceLabel}</dt><dd>{t.px == null ? "–" : price(t.px, ccy)}</dd>
          <dt>{said}</dt><dd><Signed value={t.r[pi]} fmt={(x) => pct(x, 2)} /></dd>
          {vs != null && <><dt>Less the index</dt><dd><Signed value={vs}>{figureText(vs, "vs")}</Signed></dd></>}
          <dt>Market value</dt><dd>{capText(t.cap)}</dd>
          <dt>Value traded</dt><dd>{t.tv == null ? "–" : bigMoney(t.tv, ccy)}</dd>
          <dt>Volume vs average</dt><dd>{figureText(t.vx, "volume")}</dd>
        </dl>
        {/* the tooltip follows the pointer, so nothing in it can be pressed: the same figures carry the report flag in the list (owner, 12 Nov) */}
        <div className="hm-tip-sub hm-tip-report">A figure looks wrong? Report it from the list under the map.</div>
      </>
    );
  };
  type Col = Column<Tile> & { get: (t: Tile) => number | string | null };
  const change = (i: number): Col => ({ key: `d${i}`, header: names[i], numeric: true, sortable: true, brief: i === pi, phone: i === pi ? undefined : false, get: (t) => t.r[i] ?? null, cell: (t) => <Signed value={t.r[i] ?? null} fmt={(x) => pct(x, 2)} />,
    csv: (t) => t.r[i] ?? null, csvHeader: `${names[i]} (%)` });
  const cols: Col[] = [
    { key: "n", header: "Company", rowHeader: true, wrap: true, sortable: true, get: (t) => t.s, csv: (t) => t.n, cell: (t) => <Link className="link" to={href(t)}><b>{t.s}</b><span className="k-sub-line k-muted">{t.n}</span></Link> },
    { key: "sym", header: "Symbol", csvOnly: true, get: (t) => t.s, cell: (t) => t.s, csv: (t) => t.s },
    ...(cos ? [{ key: "lay", header: "Layer", wrap: true, narrow: false, sortable: true, get: (t: Tile) => t.layer ?? null, csv: (t: Tile) => t.layer ?? null, cell: (t: Tile) => t.layer ?? "–" } as Col] : []),
    { key: "g", header: "Sector", wrap: true, narrow: false, sortable: true, get: (t) => sectorName(t.sec), csv: (t) => sectorName(t.sec), cell: (t) => sectorName(t.sec) },
    { key: "ind", header: "Industry", wrap: true, phone: false, sortable: true, get: (t) => t.ind, csv: (t) => t.ind, cell: (t) => t.ind ?? "–" },
    { key: "px", header: priceLabel, line: true, numeric: true, sortable: true, get: (t) => t.px, csv: (t) => t.px, csvHeader: `${priceLabel} (${ccy})`, cell: (t) => (t.px == null ? "–" : price(t.px, ccy)) },
    change(pi),
    { key: "vs", header: "Less the index", numeric: true, sortable: true, get: (t) => colorValue(t, "vs", over, index), csv: (t) => colorValue(t, "vs", over, index), csvHeader: `Less the index, ${said} (points)`,
      cell: (t) => { const x = colorValue(t, "vs", over, index); return <Signed value={x}>{figureText(x, "vs")}</Signed>; } },
    { key: "cap", header: "Market value", line: true, numeric: true, sortable: true, get: (t) => t.cap, csv: (t) => t.cap, csvHeader: `Market value (${view?.cap_unit ?? ""})`, cell: (t) => capText(t.cap) },
    { key: "tv", header: "Value traded", numeric: true, sortable: true, get: (t) => t.tv, csv: (t) => t.tv, csvHeader: `Value traded (${ccy})`, cell: (t) => (t.tv == null ? "–" : bigMoney(t.tv, ccy)) },
    { key: "vol", header: "Volume vs average", numeric: true, sortable: true, get: (t) => t.vx, csv: (t) => t.vx, csvHeader: "Volume vs 20-day average (×)", cell: (t) => figureText(t.vx, "volume") },
    ...names.map((_, i) => i).filter((i) => i !== pi).map(change),
  ];
  // the columns drawn: the usual ones fit a laptop's width, the rest are picked under Columns; the file always has every one
  const choice = cols.filter((c) => c.key !== "n" && !c.csvOnly), usualCols = [cos ? "lay" : "g", "px", "d0", "vs", "d1", "d2", "d5", "vol", "cap", `d${pi}`];
  const onCols = choice.filter((c) => (v.cols ? v.cols.split(".") : usualCols).includes(c.key) || c.key === `d${pi}`).map((c) => c.key), drawnCols = cols.filter((c) => c.key === "n" || onCols.includes(c.key));
  const by = cols.find((c) => c.key === sort.key) ?? cols.find((c) => c.key === "cap")!;
  const rows = tiles.filter((t) => matches(t, v.q)).sort((a, b) => {
    const x = by.get(a), y = by.get(b);
    if (x == null || y == null) return x == null ? (y == null ? a.s.localeCompare(b.s) : 1) : -1;
    return (sort.desc ? -1 : 1) * (typeof x === "string" ? x.localeCompare(String(y)) : x - (y as number)) || a.s.localeCompare(b.s);
  });
  const [drawn, setDrawn] = useState(STEP);
  useEffect(() => setDrawn(STEP), [STEP, view, v.q, v.sec, v.mv, per, sort]);
  const best = useMemo(() => sectorEnds(every, pi), [every, pi]);
  const lead = best && `${best.up.name} did best ${overSaid}, ${moveWords(best.up.r)}, and ${best.down.name} did worst, ${moveWords(best.down.r)}.`;
  const share = counts.up + counts.down + counts.flat;
  const figures = [!cos && index?.[pi] != null && { label: view!.index.name, value: pct(index[pi]!, 2), tone: toneOf(index[pi]!), note: overSaid },
    { label: "Rose", value: counts.up.toLocaleString("en-IN"), tone: "up" as const, note: `of ${share.toLocaleString("en-IN")}` }, { label: "Fell", value: counts.down.toLocaleString("en-IN"), tone: "down" as const, note: `${counts.flat.toLocaleString("en-IN")} unchanged` },
    best && { label: endLabel("Best", "sector", best.up.r, "of a sector", "move"), value: pct(best.up.r, 1), tone: toneOf(+best.up.r.toFixed(1)), icon: "upload" as const, note: best.up.name }, best && { label: endLabel("Worst", "sector", best.down.r, "of a sector", "move"), value: pct(best.down.r, 1), tone: toneOf(+best.down.r.toFixed(1)), icon: "download" as const, note: best.down.name }].filter((x) => !!x);
  const drop = (k: (typeof FILTERS)[number]) => () => set({ [k]: DEFAULTS[k] });
  const usual = region === "IN" ? "nifty500" : "sp500";
  const chips = filterChips([
    !theme && { label: "Stocks", value: universe && view?.universe ? view.universe : "", fallback: usual, options: view?.universes.map((u) => ({ value: u.id, label: u.name })), onRemove: drop("u") },
    { label: "Period", value: per, fallback: "1d", options: PERIOD_OPTIONS, onRemove: drop("p") },
    { label: "Market value", value: minCap, options: MIN_CAPS[region], unit: CAP_IN[region], onRemove: drop("min") },
    { label: "Sectors", value: picked, onRemove: drop("sec") }, { label: "Move", value: v.mv, options: MOVES, unit: "%", onRemove: drop("mv") },
    { label: "Company", value: v.q, onRemove: drop("q") },
  ]);
  const narrowed = picked.length > 0 || !!v.mv, where = cos ? "in the theme" : "in this group", note = view && closesNote(view, where);
  const cut = !!view && !cos && view.matching > view.shown;
  return (
    <div className="k-page hm-page">
      <CalmHead eyebrow={eyebrowOf("/invest/heatmap")} title={cos ? `Heatmap: ${cos.name}` : "Heatmap"}>
        <Seg label="Market" value={region} onChange={(x) => { if (x !== region) setRegion(x as Region, (q) => { for (const k of ["u", "min", "sec"]) q.delete(k); }); }} options={[{ value: "IN", label: "India" }, { value: "US", label: "US" }]} />
      </CalmHead>
      <Lead testId="hm-lead" ready={!!error || (!!view && !mine.wait)}>{mine.wait ? null : lead}</Lead>
      {theme && <p className="k-note">Showing the companies of the theme <Link className="link" to={`/research/themes?q=${encodeURIComponent(theme)}&region=${region}`}>{cos?.name ?? theme}</Link>. <Link className="link" to={`/invest/heatmap?region=${region}`}>See the whole market</Link>.</p>}
      <div data-testid="hm-controls">
        <FilterBar onReset={() => reset([...FILTERS])} chips={chips}>
          <FindBox value={v.q} onChange={(q) => set({ q })} testId="hm-find" />
          {/* LIVE10A-012: the Stocks box holds its place while the first read is out, so nothing under it moves when it comes */}
          {!theme && (!view || view.universes.length > 0) && <Pick label="Stocks" value={view?.universe ?? ""} fallback={view ? usual : undefined} disabled={!view} onChange={(u) => set({ u })}
            options={view ? view.universes.map((u) => ({ value: u.id, label: u.name })) : [{ value: "", label: region === "IN" ? "NIFTY 500" : "S&P 500" }]} testId="hm-stocks" />}
          <Pick label="Period" value={per} fallback="1d" onChange={(p) => set({ p })} options={PERIOD_OPTIONS} custom={periodCustom(view?.held)} testId="hm-period" />
          <Pick label="Market value" value={minCap} fallback="" onChange={(min) => set({ min })} options={MIN_CAPS[region]} custom={{ kind: "range", unit: CAP_IN[region], min: 0 }} testId="hm-min" />
          <PickMany label="Sectors" options={sectors.map((s) => ({ value: s, label: s }))} on={picked} disabled={!sectors.length} onChange={(s) => set({ sec: s.join("|") })} testId="hm-sectors" />
          <Pick label="Move" value={v.mv} fallback="" disabled={!view} onChange={(mv) => set({ mv })} options={MOVES} custom={{ kind: "range", unit: "%", ...holds }} testId="hm-move" />
        </FilterBar>
        {mine.why && <p className="k-note" role="status" data-testid="hm-days-off">{mine.why}</p>}
      </div>
      {error ? <ErrorState title="The heatmap couldn't be read" action={{ label: "Try again", onClick: () => setAgain((x) => x + 1) }}>{error}</ErrorState>
        : !view || mine.wait || !marketsRead ? <Card><Working label={theme && !view ? "Reading the theme's companies" : "Reading the market's closes"} /></Card>
        : view.pending ? (
          <Card><EmptyState title="The heatmap fills in after the next market close">Each company's changes are worked out once a day from its daily closes, after the market shuts. They appear here on their own once that has run.</EmptyState></Card>
        ) : !tiles.length ? (
          <Card><EmptyState title={theme && !narrowed && !minCap ? "None of this theme's companies has stored closes yet" : "No company matches these settings"}>
            {theme && !narrowed && !minCap ? "A company appears here once the daily closes include it." : "Take one of the filters above away, or pick a wider range."}</EmptyState></Card>
        ) : (
          <>
            <Card label="The heatmap" testId="heatmap" className={full ? "hm-full" : undefined}>
              <div className="viz-headline"><h2>{name}: {pi === OWN ? said : said.toLowerCase()}</h2>
                <ViewControls><Pick label="Colour by" value={color} fallback="change" options={COLORS} onChange={(c) => set({ c })} testId="hm-color" />
                  <Pick label="Size by" value={size} fallback="cap" options={SIZES} onChange={(s) => set({ s })} testId="hm-size" />
                  <Pick label="Group by" value={group} fallback={groups[0].value} options={groups} onChange={(g) => set({ g: g === groups[0].value ? "" : g })} testId="hm-group" />
                  <button type="button" className="btn quiet sm" aria-pressed={full} data-testid="hm-full" onClick={() => setFull(!full)}>{full ? "Close" : "Full screen"}</button></ViewControls></div>
              <p className="hm-facts" data-testid="hm-facts">
                {pi === OWN && mine.moves ? <span data-testid="hm-day">Closes of <b>{fmtDate(mine.moves.from)}</b> and <b>{fmtDate(mine.moves.to)}</b></span> : line && <span data-testid="hm-day">{line.lead}<b>{line.day}</b>{line.tail}</span>}
                {/* LIVE12A-010: with companies left out of the map (no value on record), the count says how many are on it ("500 companies" sat
                    over "5 companies … are left out of the map") */}
                <span data-testid="hm-count">{leftOut > 0
                  ? <><b>{onMap.toLocaleString("en-IN")}</b> of {tiles.length.toLocaleString("en-IN")} companies on the map</>
                  : <><b>{tiles.length.toLocaleString("en-IN")}</b>{narrowed ? ` of ${every.length.toLocaleString("en-IN")}` : ""} {tiles.length === 1 && !narrowed ? "company" : "companies"}</>}</span>
              </p>
              {busy && <Working small label="Reading the new settings" />}
              {noIndex && <p className="k-note">The index has no figure for this period yet, so there is nothing to set the changes against. Pick Change, or another period.</p>}
              <Treemap tiles={tiles} size={size} color={color} period={over} group={group} index={index} query={v.q} href={href}
                figure={(x) => figureText(x, color)} tip={tip} tall={full ? tall : 0} alone={picked.length === 1 ? picked[0] : undefined}
                onGroup={group === "sector" ? (g) => set({ sec: picked.length === 1 && picked[0] === g ? "" : g }) : undefined}
                label={`${name}: ${tiles.length} companies as tiles, sized by ${SIZES.find((s) => s.value === size)!.label.toLowerCase()} and coloured by ${colorTitle.toLowerCase()}. The list under the map has every company.`} />
              <div className="hm-under"><TreemapLegend color={color} period={over} title={colorTitle} />{group === "sector" && <span className="k-note">{picked.length === 1 ? "Press the sector again to see them all" : "Press a sector's name to see it alone"}</span>}</div>
              {cut && <p className="k-note">The {view.shown.toLocaleString("en-IN")} largest of {view.matching.toLocaleString("en-IN")} companies are shown. Pick a market value to narrow the group.</p>}
              {leftOut > 0 && <p className="k-note">{leftOut} {leftOut === 1 ? "company has" : "companies have"} no {size === "cap" ? "market value" : "traded value"} on record and {leftOut === 1 ? "is" : "are"} left out of the map. The list under it has {leftOut === 1 ? "it" : "them"}.</p>}
              {note && <p className="k-note" data-testid="hm-closes-note">{note}</p>}
            </Card>
            <Figures label="The map in figures" cols={5} figures={figures} />
            <Behind page="heatmap" rows={[
              { id: "companies", testId: "hm-list", name: "Every company on the map", count: rows.length, what: "its price, its move over every period, against the index, its market value and its volume",
                csv: { name: `heatmap ${name} ${said}`, label: `${name}: every company`, columns: cols, rows },
                body: () => (
                  <BehindPart label="Every company on the map" tools={phone ? undefined : <PickMany whole label="Columns" options={choice.map((c) => ({ value: c.key, label: String(c.header) }))} on={onCols} onChange={(k) => set({ cols: k.join(".") })} testId="hm-cols" />}>
                    {phone && <div className="viz-filters"><Pick label="Sort by" value={`${by.key}:${sort.desc ? "d" : "a"}`} onChange={(x) => { const [key, d] = x.split(":"); setSort({ key, desc: d === "d" }); }} testId="hm-sort"
                      options={cols.filter((c) => c.sortable).flatMap((c) => [true, false].map((d) => ({ value: `${c.key}:${d ? "d" : "a"}`, label: `${String(c.header)}, ${c.numeric ? (d ? "high to low" : "low to high") : d ? "Z to A" : "A to Z"}` })))} /></div>}
                    <ReportScope section={`Heatmap: ${name}`} source={view.live && line ? `Daily closing prices brought to the ${line.source}` : `Daily closing prices${asOf ? `, the latest ${asOf}` : ""}`}>
                      <DataTable label={`${name}: every company`} columns={phone ? cols : drawnCols} rows={rows.slice(0, drawn)} rowKey={(t) => t.s} stack compact tap
                        sort={{ key: by.key, desc: sort.desc, onSort: (k) => setSort((s) => ({ key: k, desc: s.key === k ? !s.desc : !!cols.find((c) => c.key === k)?.numeric })) }}
                        more={rows.length > STEP ? { total: rows.length, load: () => setDrawn((n) => n + STEP), noun: "companies" } : undefined}
                        empty="No company matches what you typed." />
                    </ReportScope>
                  </BehindPart>) },
              { id: "made", name: "How these figures are made", what: "the sizes, the colours and the closes read", body: () => (
                <HowMade>
                  <p>Each tile is one company. Its area is its share of the {size === "cap" ? "market value" : size === "traded" ? "value traded" : "number"} of the companies shown, and its colour is what the price did. A group's own figure is the average of its tiles, each weighted by its size.</p>
                  <p>Change is what the price did over the period. Vs index is that change less the index's over the same period, in percentage points. Volume is the last day's volume as a multiple of its average over the 20 sessions before.</p>
                  <p>Market value is share price times shares. Equal draws every company the same. Value traded is the last day's volume times its closing price.</p>
                  <p>Changes are from daily closing prices{asOf ? `, the latest ${asOf}` : ""}{view.live ? `, each brought to the ${line?.source} from the same starting close` : ""}.</p>
                  <p>{DEMERGER_LINE}</p>
                  <p><a className="link" href="/status">When each dataset was last updated</a></p>
                </HowMade>) },
            ]} />
          </>
        )}
      <p className="k-note">Facts, not advice.</p>
    </div>
  );
}
