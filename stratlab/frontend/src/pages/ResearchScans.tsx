import { useEffect, useState, type ReactNode } from "react";
import { useOrder } from "../lib/kept";
import { Link, useSearchParams } from "react-router-dom";
import { api } from "../lib/api";
import { useApp } from "../lib/app";
import { dayIn, fmtDate, marketTz } from "../lib/format";
import { eyebrowOf } from "../lib/eyebrow";
import { useRegion, type Region } from "../lib/research";
import { usSettling } from "../lib/marketHours";
import { useMinute } from "../lib/clock";
import { usePersisted } from "../lib/persist";
import { SectorRows } from "./SectorRows";
import { Behind, BehindPart, CalmHead, FilterBar, HowMade, parseCustom, Pick } from "../components/viz";
import { RegionSwitch } from "../components/Research";
import { rotationFromQuery, rotationQuery, withParams } from "../lib/investUi";
import { QUADRANTS, QuadrantTag, RotationChart, useAnimate, type Quadrant, type RotationRow } from "../components/Rotation";
import {
  Badge, Card, ChartFrame, ChipBar, DataTable, Delta, EmptyState, ErrorState, Seg, Range, Skeleton, type Column,
} from "../components/kit";

/** How long the rotation can take before the page says it is still working. */
const ROTATION_SLOW_MS = 6000;

/** A gap between two returns in percentage points, signed, two decimals: "+3.27", "−0.40", "0.00" (LIVE5-008). */
export const ptsText = (v: number): string => { const t = Math.abs(v).toFixed(2); return /[1-9]/.test(t) ? `${v > 0 ? "+" : "−"}${t}` : t; };

interface RotationSets { sets: { id: string; name: string; count: number; stored?: boolean }[]; rotation_sets?: { id: string; name: string }[] }

interface RotationOut {
  name: string; market: Region; benchmark: string; interval: "weekly" | "daily"; tail: number;
  rows: RotationRow[]; skipped: string[]; as_of: string | null; parent: { symbol: string; name: string } | null;
  /** the last answer, kept while the market's data is offline (nights and weekends) */
  kept?: boolean;
  /** an older copy served while the chart is worked out again to the latest close (LIVE12A-003): the page reads it again shortly */
  updating?: boolean;
}

/** How soon, and how many times, a chart served while it is being brought to the latest close is read again (LIVE12A-003). */
export const ROTATION_RECHECK_MS = 8000;
export const ROTATION_RECHECKS = 6;

/** The four quadrants, said once behind the table's (i) (they were four run-on sentences above the chart). */
export const QUADRANT_INFO = "Leading: stronger than the benchmark and still gaining. Improving: weaker, but picking up. Weakening: stronger, but losing pace. Lagging: weaker and still slipping. Most move clockwise through the four.";

/** What the Strength and Momentum numbers are in (DE-019: "100 = its usual level" read as a percentage). */
export const ROTATION_UNITS = "Not a percentage. 100 is the ratio's own average of the last 14 candles; each point above or below is one usual swing (a standard deviation) of that ratio. 102.79 is about 2.8 swings above its average.";

const ARROW = (deg: number | null) => deg == null ? "–" : ["→", "↗", "↑", "↖", "←", "↙", "↓", "↘"][Math.round(((deg + 360) % 360) / 45) % 8];

/** Sector rotation: two whole views under one switch (Release 241, owner): every company of each sector in rows, and the rotation map with its trails, its
 * table and its ticks. The rows open first; an address that names a set, a candle size or a trail is the map's. */
export function RotationPage() {
  const [region, setRegion] = useRegion();
  const [params, setParams] = useSearchParams();
  const [kept, setKept] = usePersisted<string | null>("stratlab.view.sectors.which", null);
  const asked = params.get("view");
  const map = asked === "map" || (asked !== "rows" && (["set", "iv", "trail", "from"].some((k) => params.has(k)) || kept === "map"));
  const show = (v: string) => {
    setKept(v);
    setParams((p) => { const n = new URLSearchParams(p); n.set("view", v); if (v === "rows") for (const k of ["set", "iv", "trail", "from"]) n.delete(k); return n; }, { replace: true, preventScrollReset: true });
  };
  // the map's own address may be plain (every setting at its default): it says which view it is, so a change of setting never leaves it
  useEffect(() => { if (map && asked !== "map") setParams((p) => { const n = new URLSearchParams(p); n.set("view", "map"); return n; }, { replace: true, preventScrollReset: true }); }, [map, asked, setParams]);
  const [day, setDay] = useState<string | null>(null);
  const top = <span data-testid="rot-top"><Seg label="View" value={map ? "map" : "rows"} onChange={show} options={[{ value: "rows", label: "Every company" }, { value: "map", label: "Rotation map" }]} /></span>;
  if (map) return <RotationMap region={region} setRegion={setRegion} top={top} />;
  return (
    <div className="k-page">
      <CalmHead eyebrow={eyebrowOf("/research/rotation")} title="Sector rotation" asOf={day} asOfPending={!day} asOfLabel="Closes up to" asOfTz={marketTz(region)}>
        {top}<RegionSwitch short region={region} setRegion={(r) => setRegion(r, (q) => { for (const k of ["u", "min", "sec", "q"]) q.delete(k); })} />
      </CalmHead>
      <SectorRows key={region} region={region} onDay={setDay} />
    </div>
  );
}

function RotationMap({ region, setRegion, top }: { region: Region; setRegion: ReturnType<typeof useRegion>[1]; top: ReactNode }) {
  const { fail, markets } = useApp();
  const now = useMinute();
  // the group (or the sector drilled into), the candle size and the trail are kept in the address (replaced, not
  // pushed), so Back from a stock returns to the same chart (review 5c)
  const [params, setParams] = useSearchParams();
  const [start] = useState(() => rotationFromQuery(params));
  const [sets, setSets] = useState<RotationSets | null>(null);
  const [setId, setSetId] = useState(start.set);
  const [backTo, setBackTo] = useState<string | null>(start.from);  // the set a sector's stocks were opened from
  const [interval, setIv] = useState<"weekly" | "daily">(start.interval);
  const [tail, setTail] = useState(start.tail);
  const [askTail, setAskTail] = useState(start.tail);
  const [picked, setPicked] = useState<Set<string> | null>(null);   // null = the default set (main sectors)
  const [focus, setFocus] = useState<string | null>(null);          // the slider settles before it asks the server
  const [quad, setQuad] = useState<Quadrant | "all">("all");          // the table's filter, with each quadrant's count (MOOD-1)
  const [sort, setSort] = useOrder<{ key: string; desc: boolean } | null>("quadrant", null, (k) => ["n", "q", "x", "y", "w1", "m1", "m3"].includes(k));
  const [out, setOut] = useState<RotationOut | null>(null);
  const [busy, setBusy] = useState(false);
  const [tries, setTries] = useState(0);
  const [failed, setFailed] = useState<string | null>(null);
  // a trail of N weeks is N + 1 points (DE-018); a copy kept before that has N
  const [step, animate] = useAnimate(out ? Math.max(1, ...out.rows.map((r) => r.points.length)) : tail);

  useEffect(() => {
    api<RotationSets>(`/research/scan/sets?region=${region}`).then(setSets).catch(fail);
  }, [region, fail]);

  useEffect(() => {
    const t = window.setTimeout(() => setAskTail(tail), 250);
    return () => window.clearTimeout(t);
  }, [tail]);

  // a read that takes a while says so (R66-002: 13 s of skeleton on the first view after the close, the day's closes being
  // read for every member before the answer is kept)
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    let live = true;
    setBusy(true); setFailed(null); setSlow(false);
    const late = window.setTimeout(() => { if (live) setSlow(true); }, ROTATION_SLOW_MS);
    api<RotationOut>(`/research/rotation?region=${region}&set=${encodeURIComponent(setId)}&interval=${interval}&tail=${askTail}`)
      .then((r) => { if (live) setOut(r); }).catch((e) => { if (live) { setOut(null); setFailed((e as Error).message); } })
      .finally(() => { window.clearTimeout(late); if (live) { setBusy(false); setSlow(false); } });
    return () => { live = false; window.clearTimeout(late); };
  }, [region, setId, interval, askTail, tries]);

  // LIVE12A-003: an older copy came while the chart is brought to the latest close: read it again quietly until the new one is in
  const [rechecks, setRechecks] = useState(0);
  useEffect(() => { setRechecks(0); }, [region, setId, interval, askTail, tries]);
  useEffect(() => {
    if (!out?.updating || rechecks >= ROTATION_RECHECKS) return;
    let live = true;
    const t = window.setTimeout(() => {
      api<RotationOut>(`/research/rotation?region=${region}&set=${encodeURIComponent(setId)}&interval=${interval}&tail=${askTail}`)
        .then((r) => { if (live) { setOut(r); setRechecks((n) => n + 1); } }).catch(() => { if (live) setRechecks(ROTATION_RECHECKS); });
    }, ROTATION_RECHECK_MS);
    return () => { live = false; window.clearTimeout(t); };
  }, [out, rechecks, region, setId, interval, askTail]);

  useEffect(() => { setPicked(null); setMost(null); setFocus(null); setQuad("all"); }, [region, setId]);
  useEffect(() => {
    const next = withParams(params, rotationQuery({ set: setId, from: backTo, interval, tail: askTail }));
    if (next !== params) setParams(next, { replace: true });
  }, [setId, backTo, interval, askTail, params, setParams]);

  // the big groups (the S&P 500, the NIFTY 500) are the trend scan's alone: the map draws up to a hundred companies, and picking one answered "That group isn't available"
  const groups = (sets?.sets ?? []).filter((s) => s.count >= 2 && !s.stored);
  const indexSets = sets?.rotation_sets ?? [{ id: "sectors", name: region === "IN" ? "NSE sector indices" : "S&P 500 sectors" }];
  const isIndex = indexSets.some((x) => x.id === setId);
  const drilled = setId.startsWith("sector:");
  const openStocks = (r: RotationRow) => { setBackTo(setId); setSetId(`sector:${r.symbol}`); };
  const all = out?.rows ?? [];
  // the chart opens on the main sectors, and when they are more than six, the five furthest from the centre: twelve trails criss-crossed into a
  // tangle nobody could follow (LIVE1A-034). The table ticks more.
  const mainRows = all.filter((r) => r.core !== false);
  const far = (r: RotationRow) => Math.hypot(r.x - 100, r.y - 100);
  const defaultIds = new Set((mainRows.length > 6 ? [...mainRows].sort((a, b) => far(b) - far(a)).slice(0, 5) : mainRows).map((r) => r.id));
  const isOn = (r: RotationRow) => (picked ? picked.has(r.id) : defaultIds.has(r.id));
  const rows = all.filter(isOn);
  // what is drawn, as one choice over the chart: the main ones, every one, none, the reader's own number of the furthest out, or the table's own ticks
  const [most, setMost] = useState<string | null>(null);
  const drawnAs = picked === null ? "main" : most ?? (picked.size === 0 ? "none" : rows.length === all.length ? "all" : "own");
  const drawThese = (x: string) => {
    const n = parseCustom(x);
    setMost(n?.kind === "number" ? x : null);
    if (n?.kind === "number") setPicked(new Set([...all].sort((a, b) => far(b) - far(a)).slice(0, n.n).map((r) => r.id)));
    else if (x !== "own") setPicked(x === "main" ? null : new Set(x === "all" ? all.map((r) => r.id) : []));
    if (x === "none") setFocus(null);
  };
  const toggle = (r: RotationRow) => {
    setMost(null);
    const next = new Set(all.filter(isOn).map((x) => x.id));
    if (next.has(r.id)) { next.delete(r.id); if (focus === r.id) setFocus(null); } else next.add(r.id);
    setPicked(next);
  };
  // the table's own counts, which add up to every one in the set (no "and 7 more": every one is a row)
  const counts = Object.fromEntries(QUADRANTS.map((q) => [q.id, all.filter((r) => r.quadrant === q.id).length])) as Record<Quadrant, number>;
  const entered = (r: RotationRow) => r.quadrant === "leading" && !!r.moved && r.moved !== "leading";
  const unit = interval === "weekly" ? "week" : "day";
  const ago = out ? `${out.tail} ${unit}${out.tail === 1 ? "" : "s"} ago` : "";
  // just after the US close the last candle is today's provisional close, as the company pages and tiles say (R89-002)
  const provisional = region === "US" && !!out?.as_of && out.as_of.slice(0, 10) === dayIn(now, marketTz("US"))
    && usSettling(markets.find((m) => m.id === "US"), new Date(now));
  const listed = all.filter((r) => quad === "all" || r.quadrant === quad);
  const qOrder = (r: RotationRow) => QUADRANTS.findIndex((x) => x.id === r.quadrant);
  const by: Record<string, (r: RotationRow) => number | string | null> = { n: (r) => r.name.toLowerCase(), q: qOrder, x: (r) => r.x, y: (r) => r.y, w1: (r) => r.ret?.w1 ?? null, m1: (r) => r.ret?.m1 ?? null, m3: (r) => r.ret?.m3 ?? null };
  const rowsShown = !sort ? listed : [...listed].sort((a, b) => {
    const f = by[sort.key], x = f(a), y = f(b);
    if (x == null || y == null) return x == null ? (y == null ? 0 : 1) : -1;          // no value goes last, either way
    return (x < y ? -1 : x > y ? 1 : 0) * (sort.desc ? -1 : 1);
  });
  const onSort = (key: string) => setSort((cur) => (cur?.key === key ? (cur.desc ? null : { key, desc: true }) : { key, desc: key !== "n" && key !== "q" }));
  // the table's "select all" (owner, 5 Nov): ticks or clears every row the quadrant filter shows, leaving the others as they are
  const shownOn = listed.filter(isOn).length;
  const tickShown = (on: boolean) => {
    setMost(null);
    const next = new Set(all.filter(isOn).map((x) => x.id));
    for (const r of listed) { if (on) next.add(r.id); else next.delete(r.id); }
    if (!on && focus && !next.has(focus)) setFocus(null);
    setPicked(next);
  };
  const quadName = quad === "all" ? "" : ` ${QUADRANTS.find((x) => x.id === quad)?.name ?? ""}`;
  // a new set (or candle size or trail) on its way: the chart and the table dim under the kit's loading bar instead of standing as they were
  const stale = busy && !!out;
  const cols: Column<RotationRow>[] = [
      { key: "n", header: isIndex ? "Index" : "Stock", rowHeader: true, wrap: true, sortable: true, cell: (r) => (isIndex
        ? <span className="rot-name"><label className="k-tap"><input type="checkbox" checked={isOn(r)} onChange={() => toggle(r)} aria-label={`Show ${r.name} on the chart`} /></label>
            <span>{isOn(r) ? <button className="link" onClick={() => setFocus(focus === r.id ? null : r.id)}>{r.name}</button> : r.name}
              {/* under the name, not beside it: a button in every row made the table wider than its card and the 3M column went off the edge */}
              {/* LIVE4-011: an index without a stocks list has nothing under its name; the note under the table says so once ("No stocks list" ×13) */}
              {(r.stocks ?? 0) > 0 && <button className="link k-sub-line" onClick={() => openStocks(r)} title={`Its ${r.stocks} main stocks against the ${r.name} index`}>Stocks →</button>}</span></span>
        : <span className="rot-name"><label className="k-tap"><input type="checkbox" checked={isOn(r)} onChange={() => toggle(r)} aria-label={`Show ${r.name} on the chart`} /></label>
            <Link className="link" to={`/research/${region}/${encodeURIComponent(r.name)}`}>{r.name}</Link></span>) },
      // LIVE4-011: where it was a trail ago is a line under where it is now (it was a column of its own repeating "→ now", and the 3M
      // column ran past the card at 1440)
      { key: "q", header: "Quadrant", sortable: true, wrap: true, cell: (r) => (
        <span className="rot-quad"><QuadrantTag q={r.quadrant} />
          {r.moved && <span className="k-sub-line" data-testid="rot-was">{r.moved === r.quadrant ? `Same as ${ago}` : <>From {QUADRANTS.find((x) => x.id === r.moved)?.name ?? r.moved}, {ago}</>}</span>}
          {entered(r) && <Badge tone="ok">Entered Leading</Badge>}</span>) },
      { key: "x", header: "Strength", numeric: true, sortable: true, info: ROTATION_UNITS, cell: (r) => r.x.toFixed(2) },
      // its heading (the way the dot moved in the last step) is the arrow beside the momentum: a column of its own made the table wider than the page
      { key: "y", header: "Momentum", numeric: true, sortable: true, cell: (r) => <>{r.y.toFixed(2)} <span className="k-muted" title="The way it moved in the last step" aria-label={r.heading == null ? "no move" : `heading ${Math.round(r.heading)} degrees`}>{ARROW(r.heading)}</span></> },
      // LIVE5-008: a return over the benchmark's is a gap in percentage points ("+3.27 pts"), not a percent of anything
      ...(["w1", "m1", "m3"] as const).map((k) => ({ key: k, header: { w1: "1W, pts", m1: "1M, pts", m3: "3M, pts" }[k], csvHeader: { w1: "1W vs the benchmark (pts)", m1: "1M vs the benchmark (pts)", m3: "3M vs the benchmark (pts)" }[k],
        cardLabel: { w1: "1 week vs the benchmark, pts", m1: "1 month vs the benchmark, pts", m3: "3 months vs the benchmark, pts" }[k],
        numeric: true, sortable: true, csv: (r: RotationRow) => r.ret?.[k] ?? null, cell: (r: RotationRow) => (r.ret?.[k] == null ? "–" : <Delta value={r.ret[k]!}>{ptsText(r.ret[k]!)}</Delta>) })),
  ];
  return (
    <div className="k-page">
      <CalmHead eyebrow={eyebrowOf("/research/rotation")} title="Sector rotation" asOf={out?.as_of} asOfPending={!out && !failed}
        asOfLabel={provisional ? "Provisional closes (prints still settling) up to" : "Closes up to"} asOfTz={marketTz(region)}>
        {top}<RegionSwitch short region={region} setRegion={(r) => { setRegion(r); setSetId("sectors"); setBackTo(null); }} />
      </CalmHead>
      <FilterBar label="What to show" end={<>
        {drilled && <button type="button" className="btn quiet sm" onClick={() => { setSetId(backTo ?? "sectors"); setBackTo(null); }}>Back to {indexSets.find((x) => x.id === (backTo ?? "sectors"))?.name ?? "sectors"}</button>}
        <button type="button" className="btn quiet sm" disabled={!out || busy || step !== null || (out?.tail ?? 1) < 2} onClick={animate}>{step !== null ? "Playing…" : "Animate"}</button></>}>
        <Pick label="What to compare" value={setId} onChange={(x) => { setSetId(x); setBackTo(null); }} options={[...indexSets.map((x) => ({ value: x.id, label: x.name, group: "Indices" })), ...groups.map((x) => ({ value: x.id, label: `${x.name} (${x.count})`, group: "Stocks" })),
          ...(drilled ? [{ value: setId, label: out?.name ?? "A sector's stocks", group: "Stocks" }] : [])]} />
        <Pick label="Candle size" value={interval} fallback="weekly" onChange={(x) => setIv(x as "weekly" | "daily")} options={[{ value: "weekly", label: "Weekly" }, { value: "daily", label: "Daily" }]} testId="rot-candle" />
        {/* every length the map can draw is on the slider, so it needs no "Custom…" */}
        <label className="rot-trail"><span className="viz-pick-k">Trail</span><Range label="Trail" min={1} max={12} value={tail} onChange={setTail} valueText={`${tail} ${unit}${tail === 1 ? "" : "s"}`} testId="rot-trail" /></label>
        {all.length > 0 && <Pick label="On the chart" value={drawnAs} fallback="main" onChange={drawThese} testId="rot-drawn" custom={{ kind: "number", unit: "furthest out", min: 1, max: all.length, step: 1 }}
          options={[{ value: "main", label: mainRows.length > 6 ? "The 5 furthest out" : isIndex ? "The main sectors" : "The main stocks" }, { value: "all", label: `All ${all.length}` }, { value: "none", label: "None" }, ...(drawnAs === "own" ? [{ value: "own", label: `${rows.length} ticked in the table` }] : [])]} />}
      </FilterBar>
      {failed && <ErrorState title="The rotation couldn't be worked out" action={{ label: "Try again", onClick: () => setTries((n) => n + 1) }}>{failed}</ErrorState>}
      {/* LIVE5-008: the chart's place is held while it is worked out (CLS 0.25: the chart and the header's date arrived and moved the page) */}
      {busy && !out && !failed && <Card><Skeleton label="Comparing each one with the market" lines={4} page />
        {slow && <p className="k-small k-muted" role="status" data-testid="rotation-slow">Still working: the first look after the close reads the day's closes for every member. It can take up to a minute, and the answer is kept for the next visit.</p>}</Card>}
      {out && (
        <ChartFrame title={`${out.name} vs ${out.benchmark}`} busy={stale ? "Comparing each one with the market" : undefined}
          // the four-box key under the title names the same four tags with their counts: the legend is only for a chart with no key (VR3-018)
          actions={rows.length > 0 ? undefined : <div className="rot-legend" role="group" aria-label="Legend">{QUADRANTS.map((q) => <span key={q.id} title={q.says}><QuadrantTag q={q.id} /></span>)}</div>}
          footer={all.length > 0 ? <p className="k-note">Each dot is where it is now; the faint line is where it came from. Hover or tap a dot, or a name in the table, to follow one. The ticks in the table choose what is drawn.</p> : undefined}>
          <div className="k-stack">
            <span className="k-small k-muted" data-testid="rot-count">{rows.length === all.length ? `All ${all.length}` : `${rows.length} of ${all.length}`} on the chart · {out.interval === "weekly" ? "weekly" : "daily"} closes{out.as_of ? ` to ${fmtDate(out.as_of)}` : ""}{step !== null ? ` · replaying ${step === 1 ? `from ${out.tail} ${unit}${out.tail === 1 ? "" : "s"} ago` : `${unit} ${step - 1} of ${out.tail}`}` : ""}{out.kept ? " · kept from the last close; it updates when the market reopens" : ""}{out.updating && !out.kept ? " · being brought to the latest close" : ""}</span>
            {rows.length === 0 ? <EmptyState title={all.length ? "Nothing is ticked" : "Not enough price history to draw this yet"}>{all.length ? "Choose what is on the chart above, or tick a few in the table below." : "It fills in as more closes are stored."}</EmptyState>
              : <RotationChart rows={rows} benchmark={out.benchmark} step={step} focus={focus} onFocus={setFocus} />}
            {picked === null && mainRows.length > 6 && rows.length > 0 && <p className="k-note" data-testid="rot-default-note">Drawn: the {rows.length} furthest from the centre of {mainRows.length} main {isIndex ? "indices" : "stocks"}. Tick more in the table below.</p>}
          </div>
        </ChartFrame>
      )}
      {/* the chart first (owner, 31 Oct: "the map should be up"), then the table of every one, a part with the same ticks (MOOD-1, the calm rule) */}
      {out && <Behind page="rotation" rows={[
        all.length > 0 && { id: "table", testId: "rot-table", name: isIndex ? "Every index" : "Every stock", count: all.length, what: "its quadrant, strength, momentum and its return against the benchmark; the ticks choose what the chart draws",
          csv: { name: "sector rotation", label: "Where each one stands", columns: cols, rows: rowsShown },
          body: () => (
            <BehindPart label="Where each one stands" stale={stale} testId="rot-body">
              <ChipBar label="Show quadrant" value={quad} onChange={(v) => setQuad(v as Quadrant | "all")}
                options={[{ value: "all", label: `All ${all.length}` }, ...QUADRANTS.map((x) => ({ value: x.id, label: `${x.name} ${counts[x.id]}` }))]} />
              <DataTable stack label="Where each one stands" rows={rowsShown} columns={cols}
                selectAll={{ on: shownOn === 0 ? false : shownOn === listed.length ? true : "mixed", set: tickShown,
                  label: `Show all ${listed.length}${quadName} on the chart` }} rowKey={(r) => r.id} rowAttrs={(r) => ({ className: focus === r.id ? "rot-row on" : "rot-row" })}
                sort={{ key: sort?.key ?? "", desc: sort?.desc ?? false, onSort }} empty="None in this quadrant." />
          <p className="k-note">1W, 1M and 3M: how much more (or less) each returned than {out.benchmark} over the last 5, 21 and 63 sessions, in percentage points (pts): a sector up 10.4% against the benchmark's 7.1% is +3.3 pts. Heading, the arrow beside Momentum, is the way its dot moved in the last {unit} (the trail's last step): → stronger, ← weaker, ↑ gaining pace, ↓ losing pace, and the diagonals both at once. {counts.leading + counts.improving + counts.weakening + counts.lagging === all.length ? `All ${all.length} are listed.` : ""}</p>
          {isIndex && (() => { const none = all.filter((r) => !(r.stocks ?? 0)).length; return none > 0
            ? <p className="k-note" data-testid="rot-no-stocks">{none === all.length ? `No list of main stocks is kept for these ${all.length} indices, so they have no Stocks → link.` : `${none} of these ${all.length} have no list of main stocks kept here, so no Stocks → link.`}</p> : null; })()}
          {out.skipped.length > 0 && <p className="k-note">Skipped (not enough history or not available): {out.skipped.join(" · ")}</p>}
            </BehindPart>) },
        { id: "made", name: "How these figures are made", what: "strength, momentum and the four quadrants", body: () => (
          <HowMade>
            <p>Where each sector (or stock) stands against the market, and which way it's moving. Right of centre = stronger than the benchmark; above centre = gaining pace.</p>
            <p>{QUADRANT_INFO}</p>
            <p>
        {drilled && out?.parent ? `Here each stock is measured against the ${out.parent.name} index itself, so Leading means it's beating its own sector. These are the sector's largest stocks, not its full official list. ` : ""}
        Strength: each one's price divided by {drilled && out?.parent ? `the ${out.parent.name} index` : region === "IN" ? "the Nifty 500" : "the S&P 500"}, against that ratio's own average of the last 14 {unit}s, counted in its usual {unit}-to-{unit} swings (standard deviations): 100 is the average, 101 one usual swing above it. So 102.79 means about 2.8 usual swings above its own average, not 2.79% stronger. Momentum: the same measure for the change in that strength. StratLab's own calculation.
            </p>
          </HowMade>) },
      ]} />}
      <p className="k-note">StratLab's own calculation. Where something sits today doesn't predict where it goes next, and nothing here is investment advice.</p>
    </div>
  );
}
