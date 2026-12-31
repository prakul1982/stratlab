import { useCallback, useEffect, useMemo, useState } from "react";
import { bigMoney, fmtDate, pct, price } from "../lib/format";
import { groupFor } from "../lib/breadthPick";
import { dayLine, groupOnOneLine, type Tile } from "../lib/heatmap";
import { fullOf, overWords, PERIOD_ALLOWED, PERIOD_OPTIONS, periodCustom, periodNames, placeOf } from "../lib/periods";
import { useTilesOver } from "../lib/ownPeriod";
import type { Region } from "../lib/research";
import { orderSectors, sectorRows, type SectorOrder, type SectorRow } from "../lib/sectorRows";
import { tileSector } from "../lib/tiles";
import { TYPED, useViewState } from "../lib/viewState";
import { evenScale, swarmSpots } from "../lib/vizMarks";
import { Card, DataTable, ErrorState, Signed, type Column } from "../components/kit";
import { Behind, BehindPart, Facts, filterChips, FilterBar, FindBox, fits, holdsOf, HowMade, Lead, parseCustom, Pick, PickMany, Plot, useCompaniesRow, ViewControls, type Drawn, type Mark } from "../components/viz";
import "./sectors.css";
import { Figures, type InvestFigure } from "../components/invest/Figures";
import { DEMERGER_LINE } from "../components/DemergerNote";

/* Sector rotation's rows (Release 241): each sector a row with every company in it as a circle at its own move, the middle company marked, and the
 * sector's middle move over six periods beside it. The rotation map is the page's other view. Figures: the closes the Heatmap reads. */

const GROUPS = [{ value: "sector", label: "Sector" }, { value: "industry", label: "Industry" }];
const LEAST = [{ value: "10", label: "10 companies" }, { value: "5", label: "5 companies" }, { value: "3", label: "3 companies" }, { value: "1", label: "1 company" }];
const ORDERS = [{ value: "mid", label: "Highest first" }, { value: "last", label: "Lowest first" }, { value: "rose", label: "Share that rose" }, { value: "n", label: "Most companies" }, { value: "cap", label: "Market value" }, { value: "name", label: "Name" }];
const SIZES = [{ value: "cap", label: "Market value" }, { value: "tv", label: "Value traded" }, { value: "same", label: "All the same" }];
const SHOWS = [{ value: "move", label: "The move itself" }, { value: "vs", label: "Against the index" }];
const MINS: Record<Region, { value: string; label: string }[]> = {
  IN: [{ value: "", label: "Any size" }, { value: "1000", label: "₹1,000 cr and up" }, { value: "5000", label: "₹5,000 cr and up" }, { value: "20000", label: "₹20,000 cr and up" }, { value: "100000", label: "₹1 lakh cr and up" }],
  US: [{ value: "", label: "Any size" }, { value: "2000", label: "$2B and up" }, { value: "10000", label: "$10B and up" }, { value: "50000", label: "$50B and up" }, { value: "200000", label: "$200B and up" }],
};
const VIEW = { u: "", p: "1m", g: "sector", least: "10", min: "", sec: "", q: "", o: "mid", r: "cap", s: "move", cols: "" };
const FILTERS = ["u", "p", "g", "least", "min", "sec", "q"] as const;
const vals = (o: { value: string }[]) => o.map((x) => x.value);
const ALLOWED = { p: PERIOD_ALLOWED, g: vals(GROUPS), least: [...vals(LEAST), TYPED], o: vals(ORDERS), r: vals(SIZES), s: vals(SHOWS) };
/** A period over a narrow cell. */
const SHORT = (name: string, i: number) => (i === 4 ? "This year" : i > 5 ? "Your dates" : name);
const CAP_IN: Record<Region, string> = { IN: "₹ cr", US: "$ million" };
/** The strength of a cell's colour: how large the move is for its period, in five steps. */
const heat = (v: number, full: number) => Math.min(5, Math.max(1, Math.ceil(Math.abs(v) / (full * 1.2) * 5)));

export function SectorRows({ region, onDay }: { region: Region; onDay: (d: string | null) => void }) {
  const { view: v, set, reset } = useViewState(`sectors.${region}`, VIEW, ALLOWED);
  const [tries, setTries] = useState(0);
  const { heat: got, why } = useTilesOver(region, v.u, v.p, tries), heatmap = got === "error" ? null : got;
  const p = placeOf(v.p, "1m"), spans = periodNames(v.p), fulls = spans.map((_, i) => fullOf(i > 5 ? v.p : PERIOD_ALLOWED[i])), ccy = region === "IN" ? "INR" : "USD", unit = region === "IN" ? 1e7 : 1e6;
  useEffect(() => onDay(heatmap?.live?.day ?? heatmap?.as_of ?? null), [heatmap, onDay]);
  const min = MINS[region].some((m) => m.value === v.min) || parseCustom(v.min)?.kind === "range" ? v.min : "";
  const nameOf = useCallback((t: Tile) => (v.g === "industry" ? t.ind ?? "Other" : tileSector(t)), [v.g]);
  const names = useMemo(() => [...new Set((heatmap?.tiles ?? []).map(nameOf))].sort(), [heatmap, nameOf]);
  const picked = useMemo(() => v.sec.split("|").filter((s) => names.includes(s)), [v.sec, names]);
  const kept = useMemo(() => {
    const q = v.q.trim().toLowerCase();
    return (heatmap?.tiles ?? []).filter((t) => fits(min, t.cap) && (!picked.length || picked.includes(nameOf(t))) && (!q || t.s.toLowerCase().startsWith(q) || t.n.toLowerCase().includes(q)));
  }, [heatmap, min, picked, nameOf, v.q]);
  const index = heatmap?.index.r ?? null, against = v.s === "vs" && index != null;
  // a sector picked by name, or a company looked for, is a row however few it has
  const typedLeast = parseCustom(v.least), least = picked.length || v.q ? 1 : typedLeast?.kind === "number" ? typedLeast.n : Number(v.least) || 10;
  const { rows: found, small } = useMemo(() => sectorRows(kept, { by: v.g as "sector" | "industry", p, least, index: against ? index : null }), [kept, v.g, p, least, against, index]);
  const rows = useMemo(() => orderSectors(found, v.o as SectorOrder, p), [found, v.o, p]);
  const off = against ? index![p] ?? 0 : 0;
  const scale = useMemo(() => evenScale(rows.flatMap((r) => r.tiles.map((t) => (t.r[p] == null ? null : t.r[p]! - off))), 0.03), [rows, p, off]);
  const over = overWords(v.p, "1m"), past = p === 4 ? "over the year to date" : p > 5 ? over : over.replace(/^over (1 )?/, "over the past "), word = v.g === "industry" ? "industry" : "sector", words = v.g === "industry" ? "industries" : "sectors";
  const best = useMemo(() => orderSectors(found, "mid", p).filter((r) => r.mid[p] != null), [found, p]);
  const lead = useMemo(() => {
    if (best.length < 2) return null;
    const a = best[0], z = best[best.length - 1], say = (x: number) => (against ? `${pct(x, 1).replace("%", " points")} against the ${heatmap!.index.name}` : pct(x, 1));
    return `${a.name} led ${past}: its middle company ${against ? `was ${say(a.mid[p]!)}` : `${a.mid[p]! < 0 ? "fell" : "rose"} ${Math.abs(a.mid[p]!).toFixed(1)}%`}. ${z.name} was last, at ${pct(z.mid[p]!, 1).replace("%", against ? " points" : "%")}.`;
  }, [best, past, p, against, heatmap]);
  // the four figures over the picture: who led and who was last over the period, the best over a year (or the past month when the period is the year), and how many rose
  const figures = useMemo((): InvestFigure[] => {
    if (best.length < 2) return [];
    const a = best[0], z = best[best.length - 1], long = p === 5 ? 2 : 5, far = orderSectors(found, "mid", long).filter((r) => r.mid[long] != null)[0], up = best.filter((r) => r.mid[p]! > 0).length;
    const say = (x: number) => (against ? pct(x, 1).replace("%", " pts") : pct(x, 1)), tone = (x: number) => (x > 0 ? "up" : x < 0 ? "down" : undefined) as "up" | "down" | undefined, one = (r: SectorRow) => `${r.name}, its middle company`;
    const named = p > 5 ? "your dates" : spans[p].toLowerCase();
    return [{ label: `Led over ${named}`, value: say(a.mid[p]!), tone: tone(a.mid[p]!), note: one(a), icon: "upload", tint: "green" }, { label: `Last over ${named}`, value: say(z.mid[p]!), tone: tone(z.mid[p]!), note: one(z), icon: "download", tint: "red" },
      ...(far ? [{ label: `Best over ${spans[long].toLowerCase()}`, value: say(far.mid[long]!), tone: tone(far.mid[long]!), note: one(far), icon: "upload", tint: "green" } as InvestFigure] : []),
      { label: `${v.g === "industry" ? "Industries" : "Sectors"} that ${against ? `beat the ${heatmap?.index.name}` : "rose"}`, value: `${up} of ${best.length}`, note: over, icon: "layers", tint: "blue" }];
  }, [best, found, p, against, heatmap, spans.join(), v.g, over]); // eslint-disable-line react-hooks/exhaustive-deps
  const biggest = Math.max(1, ...rows.flatMap((r) => r.tiles.map((t) => (v.r === "tv" ? t.tv : t.cap) ?? 0)));
  const line = heatmap ? dayLine(heatmap, false, "map", (d) => fmtDate(d), region === "IN" ? "IST" : "ET") : null;
  const pts = (x: number | null, i: number) => (x == null ? "–" : against ? pct(x, 1).replace("%", " pts") : pct(x, i ? 1 : 2));

  const cols: Column<SectorRow>[] = [
    { key: "n", header: word === "sector" ? "Sector" : "Industry", rowHeader: true, wrap: true, cell: (r) => r.name, sortValue: (r) => r.name },
    { key: "c", header: "Companies", numeric: true, narrow: false, cell: (r) => r.tiles.length, csv: (r) => r.tiles.length },
    { key: "u", header: `Rose ${over}`, numeric: true, cell: (r) => `${r.rose} of ${r.with}`, sortValue: (r) => r.rose / (r.with || 1), csv: (r) => r.rose },
    ...spans.map((k, i): Column<SectorRow> => ({ key: `m${i}`, header: k, numeric: true, cell: (r) => <Signed value={r.mid[i]} fmt={(x) => pts(x, 1)} />, sortValue: (r) => r.mid[i], csv: (r) => (r.mid[i] == null ? null : Math.round(r.mid[i]! * 100) / 100), csvHeader: `Middle company, ${k} (${against ? "pts against the index" : "%"})` })),
    { key: "b", header: "Rose most", cell: (r) => (r.first?.r[p] == null ? "–" : <>{r.first.s} <span className="move-under"><Signed value={r.first.r[p]} fmt={(x) => pct(x, 1)} /></span></>), sortValue: (r) => r.first?.r[p] ?? null, csv: (r) => r.first?.s ?? null },
    { key: "w", header: "Fell most", cell: (r) => (r.last?.r[p] == null ? "–" : <>{r.last.s} <span className="move-under"><Signed value={r.last.r[p]} fmt={(x) => pct(x, 1)} /></span></>), sortValue: (r) => r.last?.r[p] ?? null, csv: (r) => r.last?.s ?? null },
    { key: "m", header: "Market value", numeric: true, cell: (r) => (r.cap > 0 ? bigMoney(r.cap * unit, ccy) : "–"), sortValue: (r) => r.cap || null, csv: (r) => (r.cap > 0 ? Math.round(r.cap) : null), csvHeader: `Market value (${heatmap?.cap_unit ?? ""})` },
  ];
  const about = `Each figure is the ${word}'s middle company: half of its companies did better, half worse. One very large or very small company doesn't move it.`;
  const every = `Every ${word}: its middle company over ${spans.length > 6 ? "seven" : "six"} periods`;
  const companies = useCompaniesRow({ testId: "sr-companies", title: picked.length === 1 ? `${picked[0]}: every company` : "Every company", name: `companies by ${word}`, tiles: heatmap && kept.length ? kept : null, market: region, unit: heatmap?.cap_unit ?? "", index, first: `d${p}`, names: spans, cols: v.cols, onCols: (c) => set({ cols: c }) });
  const holds = useMemo(() => ({ cap: holdsOf((heatmap?.tiles ?? []).map((t) => t.cap)) }), [heatmap]);
  const drop = (k: (typeof FILTERS)[number]) => () => set({ [k]: VIEW[k] });
  const rowsAre = GROUPS.map((g) => ({ ...g, label: g.value === "sector" ? "Sectors" : "Industries" }));
  const chips = filterChips([
    { label: "Period", value: v.p, fallback: "1m", options: PERIOD_OPTIONS, onRemove: drop("p") }, { label: "Companies", value: groupFor(region, v.u) && heatmap ? heatmap.universe ?? "" : "", fallback: region === "IN" ? "nifty500" : "sp500", options: heatmap?.universes.map((u) => ({ value: u.id, label: u.name })), onRemove: drop("u") },
    { label: "Rows are", value: v.g, fallback: "sector", options: rowsAre, onRemove: () => set({ g: "sector", sec: "" }) }, { label: v.g === "industry" ? "Industries" : "Sectors", value: picked, onRemove: drop("sec") },
    { label: "A row has at least", value: v.least, fallback: "10", options: LEAST, unit: "companies", onRemove: drop("least") }, { label: "Market value", value: min, options: MINS[region], unit: CAP_IN[region], onRemove: drop("min") }, { label: "Company", value: v.q, onRemove: drop("q") }]);
  const n = rows.reduce((x, r) => x + r.tiles.length, 0), all = heatmap?.tiles.length ?? 0;
  return (
    <>
      <Lead testId="sr-lead" ready={got != null}>{lead}</Lead>
      <FilterBar onReset={() => reset([...FILTERS])} chips={chips} moreSet={(v.least !== "10" ? 1 : 0) + (min ? 1 : 0)} more={[
        { name: "Size", children: <Pick label="Market value" value={min} fallback="" options={MINS[region]} custom={{ kind: "range", unit: CAP_IN[region], ...holds.cap }} onChange={(m) => set({ min: m })} testId="sr-min" /> },
        { name: "Small rows", children: <Pick label="A row has at least" value={v.least} fallback="10" options={LEAST} custom={{ kind: "number", unit: "companies", min: 1, max: Math.max(1, all), step: 1 }} onChange={(x) => set({ least: x })} testId="sr-least" /> }]}>
        <FindBox value={v.q} onChange={(q) => set({ q })} testId="sr-find" />
        <Pick label="Period" value={v.p} fallback="1m" options={PERIOD_OPTIONS} custom={periodCustom(heatmap?.held)} onChange={(x) => set({ p: x })} testId="sr-period" />
        <Pick label="Companies" value={heatmap?.universe ?? v.u} fallback={region === "IN" ? "nifty500" : "sp500"} disabled={!heatmap} options={heatmap?.universes.length ? heatmap.universes.map((u) => ({ value: u.id, label: u.name })) : [{ value: v.u, label: region === "IN" ? "NIFTY 500" : "S&P 500" }]} onChange={(u) => set({ u })} testId="sr-universe" />
        <Pick label="Rows are" value={v.g} fallback="sector" options={rowsAre} onChange={(g) => set({ g, sec: "" })} testId="sr-group" />
        <PickMany label={v.g === "industry" ? "Industries" : "Sectors"} options={names.map((s) => ({ value: s, label: s }))} on={picked} disabled={!names.length} onChange={(s) => set({ sec: s.join("|") })} testId="sr-sectors" />
      </FilterBar>
      {why && <p className="k-note" role="status">{why}</p>}
      {got === "error" ? <ErrorState title="The sectors couldn't be read just now" action={{ label: "Try again", onClick: () => setTries((n) => n + 1) }}> The rotation map is read apart from these.</ErrorState> : (
        <>
        <Figures figures={figures} wait={heatmap ? 0 : 4} label="The period in figures" />
        <Card label={`Every company by ${word}`} testId="sr-card" className="viz-card inv-board">
          <div className="viz-part">
            <div className="viz-headline"><h2>Every company {p === 4 ? "over the year to date" : over}{against ? `, against the ${heatmap?.index.name}` : ""}{heatmap && <span className="viz-count-of" data-testid="sr-count">{n < all ? `${n.toLocaleString("en-IN")} of ${all.toLocaleString("en-IN")}` : n.toLocaleString("en-IN")} companies in {rows.length} {rows.length === 1 ? word : words}</span>}{!heatmap && <span className="viz-count-of sr-hold" aria-hidden="true">500 companies in 11 {words}</span>}</h2>
              <ViewControls><Pick label="Order" value={v.o} fallback="mid" options={ORDERS} onChange={(o) => set({ o })} testId="sr-order" /><Pick label="Size by" value={v.r} fallback="cap" options={SIZES} onChange={(r) => set({ r })} testId="sr-size" />
                <Pick label="Show" value={against ? "vs" : "move"} fallback="move" options={heatmap && !index ? SHOWS.slice(0, 1) : SHOWS} onChange={(s) => set({ s })} testId="sr-show" /></ViewControls></div>
            <p className="k-note sr-how">The upright line in each row is the {word}'s middle company; beside the circles, that company over each period{line ? <>. {line.lead}{line.day}{line.tail}</> : ""}.</p>
            <div className="sr-rows" data-n={spans.length} >
              <div className="sr-row sr-head" aria-hidden="true"><span>{word === "sector" ? "Sector" : "Industry"}</span><span className="sr-ends"><i>{pct(-scale.end, 0)}{scale.under ? " or more" : ""}</i><i>0%</i><i>{pct(scale.end, 0)}{scale.over ? " or more" : ""}</i></span>
                <span className="sr-cells">{spans.map((k, i) => <span key={k} data-on={i === p ? "" : undefined}>{SHORT(k, i)}</span>)}</span></div>
              {!heatmap && <span className="viz-wait sr-wait" role="img" aria-label="Loading: every company by sector" />}
              {heatmap && !rows.length && <p className="k-note sr-none">No {word} matches these filters.</p>}
              <ul aria-label={`The ${words}, one row each`}>{rows.map((r) => <Row key={r.name} r={r} p={p} off={off} end={scale.end} size={v.r} biggest={biggest} region={region} ccy={ccy} unit={unit} say={pts} spans={spans} fulls={fulls} only={picked.length === 1} onPick={() => set({ sec: picked.length === 1 ? "" : r.name })} />)}</ul>
            </div>
            <p className="k-note sr-key"><span className="viz-key up">A company that {against ? "beat the index" : "rose"}</span><span className="viz-key down">One that {against ? "did worse" : "fell"}</span><span className="viz-key sr-mark">The middle company</span></p>
            {small.length > 0 && <p className="k-note">{small.length === 1 ? `One more ${word} has` : `${small.length} more ${words} have`} fewer than {least} companies: More filters draws {small.length === 1 ? "it" : "them"}, and How these figures are made names {small.length === 1 ? "it" : "each"}.</p>}
            {heatmap && heatmap.members > heatmap.tiles.length && <p className="k-note">These are the {heatmap.tiles.length} largest of {heatmap.members.toLocaleString("en-IN")} companies.</p>}
          </div>
        </Card></>)}
      {heatmap && <Behind page="sectors" rows={[
        rows.length > 0 && { id: "sectors", open: "wide", testId: "sr-table", name: `Every ${word}`, count: rows.length, what: "its middle company over each period, how many rose, and the ones that moved most",
          csv: { name: `${words} ${region}`, label: every, columns: cols, rows }, body: () => <BehindPart label={every} info={about}><DataTable stack compact label={every} columns={cols} rows={rows} rowKey={(r) => r.name} /></BehindPart> },
        companies,
        { id: "made", name: "How these figures are made", what: "the closes read, the middle company, and the rotation map", body: () => (
          <HowMade>
            <p>{about}</p>
            <p>The moves are from each company's daily closes. A company with no close by the start of a period has no move over it.</p>
            <p>{DEMERGER_LINE}</p>
            {small.length > 0 && <p data-testid="sr-small">With fewer than {least} companies, so without a row: {small.map((s) => `${s.name} (${s.n})`).join(", ")}.</p>}
            <p>The rotation map, the page's other view, shows where each sector stands against the market and which way it is going.</p>
          </HowMade>) },
      ]} />}
      <p className="k-note">Facts about what happened, not a forecast.</p>
    </>
  );
}

function Row({ r, p, off, end, size, biggest, region, ccy, unit, say, spans, fulls, only, onPick }: { r: SectorRow; p: number; off: number; end: number; size: string; biggest: number; region: Region; ccy: string; unit: number;
  say: (x: number | null, i: number) => string; /** every period's name, and the move drawn at full strength over it */ spans: string[]; fulls: number[]; only: boolean; onPick: () => void }) {
  const at = r.tiles.filter((t) => t.r[p] != null), mid = r.mid[p];
  const draw = useCallback((w: number, h: number): Drawn => {
    const pad = 8, X = (v: number) => pad + (Math.max(-end, Math.min(end, v)) + end) / (2 * end) * (w - 2 * pad);
    const sized = (t: Tile) => (size === "same" ? 1 : Math.max(1e-6, (size === "tv" ? t.tv : t.cap) ?? 0));
    // one scale of size for the whole picture: the largest circle is the group's largest company
    const top = Math.max(...at.map(sized), 0), big = size === "same" ? 4.4 : Math.max(3, Math.sqrt(top / biggest) * h * 0.4);
    const spots = swarmSpots(at.map((t) => ({ x: X(t.r[p]! - off), size: sized(t) })), w, h, { big, small: 2.6, pad: 0.8 });
    const marks = spots.map((s): Mark => { const t = at[s.i], c = t.r[p]! - off; return { id: t.s, x: s.x, y: s.y, r: s.r, tone: c > 0 ? "up" : c < 0 ? "down" : "flat", o: 0.68, href: `/research/${region}/${encodeURIComponent(t.s)}` }; });
    return { marks, under: <line className="viz-grid zero" x1={X(0)} x2={X(0)} y1="0" y2={h} />, over: mid != null && <rect className="sr-mid" x={X(mid) - 1.3} y={2} width="2.6" height={h - 4} rx="1.3" pointerEvents="none" /> };
  }, [at, p, off, end, size, biggest, region, mid]); // eslint-disable-line react-hooks/exhaustive-deps
  const tip = useCallback((id: string) => {
    const t = r.tiles.find((x) => x.s === id);
    return t ? <Facts name={<>{t.s} <span className="k-muted">{t.n}</span></>} rows={[["Price", price(t.px, ccy)], ...spans.map((k, i): [string, string] => [k, pct(t.r[i], i ? 1 : 2)]), ["Volume against its average", t.vx == null ? "–" : `${t.vx.toFixed(1)}×`], ["Market value", t.cap == null ? "–" : bigMoney(t.cap * unit, ccy)]]} /> : null;
  }, [r, ccy, unit, spans.join()]); // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <li className="sr-row" data-testid="sr-row">
      <span className="sr-name"><button type="button" onClick={onPick} title={only ? "Show every row again" : `Only ${r.name}`} aria-label={r.name}>{groupOnOneLine(r.name)}</button><small>{r.tiles.length} {r.tiles.length === 1 ? "company" : "companies"}{r.with ? `, ${r.rose} rose` : ""}</small></span>
      <Plot className="sr-swarm" draw={draw} tip={tip} reach={5} label={`${r.name}: ${r.tiles.length} companies, ${r.rose} rose. The middle one ${say(mid, 1)}.`} />
      <span className="sr-cells">{r.mid.map((m, i) => <span key={i} className={m == null || !m ? "sr-cell" : `sr-cell ${m > 0 ? "up" : "down"} s${heat(m, fulls[i])}`} data-on={i === p ? "" : undefined}><small>{SHORT(spans[i], i)}</small>{say(m, 1)}</span>)}</span>
    </li>
  );
}
