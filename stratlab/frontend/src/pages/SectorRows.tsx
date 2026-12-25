import { useCallback, useEffect, useMemo } from "react";
import { bigMoney, fmtDate, pct, price } from "../lib/format";
import { dayLine, FULL, PERIOD_LABEL, PERIODS, type Period, type Tile } from "../lib/heatmap";
import type { Region } from "../lib/research";
import { orderSectors, sectorRows, type SectorOrder, type SectorRow } from "../lib/sectorRows";
import { tileSector, useTiles } from "../lib/tiles";
import { useViewState } from "../lib/viewState";
import { evenScale, swarmSpots } from "../lib/vizMarks";
import { Card, CardHead, DataTable, ErrorState, FoldCard, Signed, usePhone, type Column } from "../components/kit";
import { CompaniesTable, Facts, FilterBar, FindBox, Lead, Pick, PickMany, Plot, ViewControls, type Drawn, type Mark } from "../components/viz";
import "./sectors.css";

/* Sector rotation's rows (Release 241): each sector a row with every company in it as a circle at its own move, the middle company marked, and the
 * sector's middle move over six periods beside it. The rotation map is the page's other view. Figures: the closes the Heatmap reads. */

const PERIOD_OPTIONS = PERIODS.map((k) => ({ value: k, label: PERIOD_LABEL[k] }));
const GROUPS = [{ value: "sector", label: "Sector" }, { value: "industry", label: "Industry" }];
const LEAST = [{ value: "10", label: "10 or more" }, { value: "5", label: "5 or more" }, { value: "3", label: "3 or more" }, { value: "1", label: "Any number" }];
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
const ALLOWED = { p: PERIODS, g: vals(GROUPS), least: vals(LEAST), o: vals(ORDERS), r: vals(SIZES), s: vals(SHOWS) };
/** A period over a narrow cell. */
const SHORT = (k: Period) => (k === "ytd" ? "This year" : PERIOD_LABEL[k]);
/** The strength of a cell's colour: how large the move is for its period, in five steps. */
const heat = (v: number, i: number) => Math.min(5, Math.max(1, Math.ceil(Math.abs(v) / (FULL[PERIODS[i]] * 1.2) * 5)));

export function SectorRows({ region, onDay }: { region: Region; onDay: (d: string | null) => void }) {
  const { view: v, set, reset } = useViewState(`sectors.${region}`, VIEW, ALLOWED);
  const phone = usePhone(), got = useTiles(region, v.u), heatmap = got === "error" ? null : got;
  const p = PERIODS.indexOf(v.p as Period), ccy = region === "IN" ? "INR" : "USD", unit = region === "IN" ? 1e7 : 1e6;
  useEffect(() => onDay(heatmap?.live?.day ?? heatmap?.as_of ?? null), [heatmap, onDay]);
  const min = MINS[region].some((m) => m.value === v.min) ? Number(v.min) || 0 : 0;
  const nameOf = useCallback((t: Tile) => (v.g === "industry" ? t.ind ?? "Other" : tileSector(t)), [v.g]);
  const names = useMemo(() => [...new Set((heatmap?.tiles ?? []).map(nameOf))].sort(), [heatmap, nameOf]);
  const picked = useMemo(() => v.sec.split("|").filter((s) => names.includes(s)), [v.sec, names]);
  const kept = useMemo(() => {
    const q = v.q.trim().toLowerCase();
    return (heatmap?.tiles ?? []).filter((t) => (!min || (t.cap ?? 0) >= min) && (!picked.length || picked.includes(nameOf(t))) && (!q || t.s.toLowerCase().startsWith(q) || t.n.toLowerCase().includes(q)));
  }, [heatmap, min, picked, nameOf, v.q]);
  const index = heatmap?.index.r ?? null, against = v.s === "vs" && index != null;
  // a sector picked by name, or a company looked for, is a row however few it has
  const least = picked.length || v.q ? 1 : Number(v.least);
  const { rows: found, small } = useMemo(() => sectorRows(kept, { by: v.g as "sector" | "industry", p, least, index: against ? index : null }), [kept, v.g, p, least, against, index]);
  const rows = useMemo(() => orderSectors(found, v.o as SectorOrder, p), [found, v.o, p]);
  const off = against ? index![p] ?? 0 : 0;
  const scale = useMemo(() => evenScale(rows.flatMap((r) => r.tiles.map((t) => (t.r[p] == null ? null : t.r[p]! - off))), 0.03), [rows, p, off]);
  const over = PERIOD_LABEL[PERIODS[p]].toLowerCase(), word = v.g === "industry" ? "industry" : "sector", words = v.g === "industry" ? "industries" : "sectors";
  const best = useMemo(() => orderSectors(found, "mid", p).filter((r) => r.mid[p] != null), [found, p]);
  const lead = useMemo(() => {
    if (best.length < 2) return null;
    const a = best[0], z = best[best.length - 1], say = (x: number) => (against ? `${pct(x, 1).replace("%", " points")} against the ${heatmap!.index.name}` : pct(x, 1));
    return `${a.name} led over ${over === "year to date" ? "the year to date" : `the past ${over.replace(/^1 /, "")}`}: its middle company ${against ? `was ${say(a.mid[p]!)}` : `${a.mid[p]! < 0 ? "fell" : "rose"} ${Math.abs(a.mid[p]!).toFixed(1)}%`}. ${z.name} was last, at ${pct(z.mid[p]!, 1).replace("%", against ? " points" : "%")}.`;
  }, [best, over, p, against, heatmap]);
  const biggest = Math.max(1, ...rows.flatMap((r) => r.tiles.map((t) => (v.r === "tv" ? t.tv : t.cap) ?? 0)));
  const line = heatmap ? dayLine(heatmap, false, "map", (d) => fmtDate(d), region === "IN" ? "IST" : "ET") : null;
  const changed = FILTERS.filter((k) => (k === "sec" ? picked.length > 0 : v[k] !== VIEW[k])).length;
  const pts = (x: number | null, i: number) => (x == null ? "–" : against ? pct(x, 1).replace("%", " pts") : pct(x, i ? 1 : 2));

  const cols: Column<SectorRow>[] = [
    { key: "n", header: word === "sector" ? "Sector" : "Industry", rowHeader: true, wrap: true, cell: (r) => r.name, sortValue: (r) => r.name },
    { key: "c", header: "Companies", numeric: true, cell: (r) => r.tiles.length, csv: (r) => r.tiles.length },
    { key: "u", header: `Rose over ${over}`, numeric: true, cell: (r) => `${r.rose} of ${r.with}`, sortValue: (r) => r.rose / (r.with || 1), csv: (r) => r.rose },
    ...PERIODS.map((k, i): Column<SectorRow> => ({ key: k, header: PERIOD_LABEL[k], numeric: true, cell: (r) => <Signed value={r.mid[i]} fmt={(x) => pts(x, 1)} />, sortValue: (r) => r.mid[i], csv: (r) => (r.mid[i] == null ? null : Math.round(r.mid[i]! * 100) / 100), csvHeader: `Middle company, ${PERIOD_LABEL[k]} (${against ? "pts against the index" : "%"})` })),
    { key: "b", header: "Rose most", cell: (r) => (r.first?.r[p] == null ? "–" : <>{r.first.s} <Signed value={r.first.r[p]} fmt={(x) => pct(x, 1)} /></>), sortValue: (r) => r.first?.r[p] ?? null, csv: (r) => r.first?.s ?? null },
    { key: "w", header: "Fell most", cell: (r) => (r.last?.r[p] == null ? "–" : <>{r.last.s} <Signed value={r.last.r[p]} fmt={(x) => pct(x, 1)} /></>), sortValue: (r) => r.last?.r[p] ?? null, csv: (r) => r.last?.s ?? null },
    { key: "m", header: "Market value", numeric: true, cell: (r) => bigMoney(r.cap * unit, ccy), sortValue: (r) => r.cap, csv: (r) => Math.round(r.cap), csvHeader: `Market value (${heatmap?.cap_unit ?? ""})` },
  ];
  const about = `Each figure is the ${word}'s middle company: half of its companies did better, half worse. One very large or very small company doesn't move it.`;
  const table = <>{phone && <p className="k-note">{about}</p>}<DataTable csv={`${words} ${region}`} stack compact label={`Every ${word}: its middle company over six periods`} columns={cols} rows={rows} rowKey={(r) => r.name} /></>;
  const companies = heatmap && <CompaniesTable title={picked.length === 1 ? `${picked[0]}: every company` : "Every company"} name={`companies by ${word}`} tiles={kept} market={region} unit={heatmap.cap_unit} index={index} first={`d${p}`} cols={v.cols} onCols={(c) => set({ cols: c })} />;
  return (
    <>
      <Lead testId="sr-lead">{lead}</Lead>
      <FilterBar changed={changed} onReset={() => reset([...FILTERS])} count={heatmap ? <span data-testid="sr-count"><b>{rows.reduce((n, r) => n + r.tiles.length, 0).toLocaleString("en-IN")}</b> of {heatmap.tiles.length.toLocaleString("en-IN")} companies in {rows.length} {rows.length === 1 ? word : words}</span> : <span>Reading the market's closes</span>}>
        <Pick label="Period" value={v.p} fallback="1m" options={PERIOD_OPTIONS} onChange={(x) => set({ p: x })} testId="sr-period" />
        <Pick label="Companies" value={heatmap?.universe ?? v.u} fallback={region === "IN" ? "nifty500" : "sp500"} disabled={!heatmap} options={heatmap?.universes.length ? heatmap.universes.map((u) => ({ value: u.id, label: u.name })) : [{ value: v.u, label: region === "IN" ? "NIFTY 500" : "S&P 500" }]} onChange={(u) => set({ u })} testId="sr-universe" />
        <Pick label="Rows are" value={v.g} fallback="sector" options={GROUPS.map((g) => ({ ...g, label: g.value === "sector" ? "Sectors" : "Industries" }))} onChange={(g) => set({ g, sec: "" })} testId="sr-group" />
        <PickMany label={v.g === "industry" ? "Industries" : "Sectors"} options={names.map((s) => ({ value: s, label: s }))} on={picked} disabled={!names.length} onChange={(s) => set({ sec: s.join("|") })} testId="sr-sectors" />
        <Pick label="With" value={v.least} fallback="10" options={LEAST.map((l) => ({ ...l, label: `${l.label}${l.value === "1" ? " of companies" : " companies"}` }))} onChange={(least) => set({ least })} testId="sr-least" />
        <Pick label="Smallest market value" value={min ? v.min : ""} fallback="" options={MINS[region]} onChange={(m) => set({ min: m })} testId="sr-min" />
        <FindBox value={v.q} onChange={(q) => set({ q })} testId="sr-find" />
      </FilterBar>
      {got === "error" ? <ErrorState title="The sectors couldn't be read just now">Try again in a moment. The rotation map is read apart from these.</ErrorState> : (
        <Card label={`Every company by ${word}`} testId="sr-card" className="viz-card">
          <div className="viz-part">
            <div className="viz-headline"><h2>Every company over {over === "year to date" ? "the year to date" : over}{against ? `, against the ${heatmap?.index.name}` : ""}</h2>
              <ViewControls><Pick label="Order" value={v.o} fallback="mid" options={ORDERS} onChange={(o) => set({ o })} testId="sr-order" /><Pick label="Size by" value={v.r} fallback="cap" options={SIZES} onChange={(r) => set({ r })} testId="sr-size" />
                <Pick label="Show" value={against ? "vs" : "move"} fallback="move" options={heatmap && !index ? SHOWS.slice(0, 1) : SHOWS} onChange={(s) => set({ s })} testId="sr-show" /></ViewControls></div>
            <p className="k-note sr-how">Each circle is a company, the upright line the {word}'s middle one. Beside it, the middle company over each period{line ? <>. {line.lead}{line.day}{line.tail}</> : ""}.</p>
            <div className="sr-rows" role="group" aria-label={`The ${words}, one row each`}>
              <div className="sr-row sr-head" aria-hidden="true"><span>{word === "sector" ? "Sector" : "Industry"}</span><span className="sr-ends"><i>{pct(-scale.end, 0)}{scale.under ? " or more" : ""}</i><i>0%</i><i>{pct(scale.end, 0)}{scale.over ? " or more" : ""}</i></span>
                <span className="sr-cells">{PERIODS.map((k, i) => <span key={k} data-on={i === p ? "" : undefined}>{SHORT(k)}</span>)}</span></div>
              {!heatmap && <span className="viz-wait sr-wait" role="img" aria-label="Loading: every company by sector" />}
              {heatmap && !rows.length && <p className="k-note sr-none">No {word} matches these filters.</p>}
              {rows.map((r) => <Row key={r.name} r={r} p={p} off={off} end={scale.end} size={v.r} biggest={biggest} region={region} ccy={ccy} unit={unit} say={pts} only={picked.length === 1} onPick={() => set({ sec: picked.length === 1 ? "" : r.name })} />)}
            </div>
            {small.length > 0 && <p className="k-note" data-testid="sr-small">With fewer than {least} companies, so without a row: {small.map((s) => `${s.name} (${s.n})`).join(", ")}.</p>}
            {heatmap && heatmap.members > heatmap.tiles.length && <p className="k-note">These are the {heatmap.tiles.length} largest of {heatmap.members.toLocaleString("en-IN")} companies.</p>}
          </div>
        </Card>)}
      {heatmap && rows.length > 0 && (phone
        ? <FoldCard title={`Every ${word} over six periods`} meta={`${rows.length} ${rows.length === 1 ? word : words}`} testId="sr-table">{table}</FoldCard>
        : <Card testId="sr-table"><CardHead title={`Every ${word} over six periods`} info={about} infoLabel="About the middle company" />{table}</Card>)}
      {/* folded on a phone, as the long tables of these pages are: the picture above says every figure in it */}
      {heatmap && kept.length > 0 && (phone ? <FoldCard title="Every company" meta={`${kept.length} companies`} testId="sr-companies">{companies}</FoldCard> : <Card testId="sr-companies">{companies}</Card>)}
    </>
  );
}

function Row({ r, p, off, end, size, biggest, region, ccy, unit, say, only, onPick }: { r: SectorRow; p: number; off: number; end: number; size: string; biggest: number; region: Region; ccy: string; unit: number;
  say: (x: number | null, i: number) => string; only: boolean; onPick: () => void }) {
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
    return t ? <Facts name={<>{t.s} <span className="k-muted">{t.n}</span></>} rows={[["Price", price(t.px, ccy)], ...PERIODS.map((k, i): [string, string] => [PERIOD_LABEL[k], pct(t.r[i], i ? 1 : 2)]), ["Volume against its average", t.vx == null ? "–" : `${t.vx.toFixed(1)}×`], ["Market value", t.cap == null ? "–" : bigMoney(t.cap * unit, ccy)]]} /> : null;
  }, [r, ccy, unit]);
  return (
    <div className="sr-row" data-testid="sr-row">
      <span className="sr-name"><button type="button" onClick={onPick} title={only ? "Show every row again" : `Only ${r.name}`}>{r.name}</button><small>{r.tiles.length} {r.tiles.length === 1 ? "company" : "companies"}, {r.rose} rose</small></span>
      <Plot className="sr-swarm" draw={draw} tip={tip} reach={5} label={`${r.name}: ${r.tiles.length} companies, ${r.rose} rose. The middle one ${say(mid, 1)}.`} />
      <span className="sr-cells">{r.mid.map((m, i) => <span key={i} className={m == null || !m ? "sr-cell" : `sr-cell ${m > 0 ? "up" : "down"} s${heat(m, i)}`} data-on={i === p ? "" : undefined}><small>{SHORT(PERIODS[i])}</small>{say(m, 1)}</span>)}</span>
    </div>
  );
}
