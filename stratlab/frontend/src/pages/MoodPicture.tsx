import { useCallback, useEffect, useMemo, useState, type ReactNode } from "react";
import { fmtDate, pct, signCls } from "../lib/format";
import { asFar, countsFigure, dayBins, dayMoves, daysBetween, half50Figure, indexFigures, lastMonths, MOOD_INDEX, type Bin, type DayMove } from "../lib/moodDays";
import { movedBy, quoteMove, riskLevel } from "../lib/pulseMood";
import { researchApi, type IndexLevel, type PulseMood, type Region } from "../lib/research";
import type { Figure } from "../lib/viz";
import { customLabel, fits, type CustomSpec } from "../components/viz";
import { ownDates } from "../lib/periods";
import { TYPED } from "../lib/viewState";
import { Card } from "../components/kit";
import { AxisBars, DayCounts, Facts, Pick, ViewControls } from "../components/viz";
import "./mood.css";
import { Figures } from "../components/invest/Figures";
import { IconSquare } from "../components/kit/blocks";
import { worldIcon } from "../lib/moodWords";

/* Market mood's picture (Release 241): the index's days of a year counted by their move with the latest one marked, the day's figures, every sector's move, and the
 * markets, oil, gold and currencies around the world. All but the year of days is the read the page's tables are of (intel/mood.py). */

export const MOOD_VIEW = { ix: "", over: "12", sec: "d", way: "all", so: "best", wo: "all", worder: "listed" };
export type MoodChoices = typeof MOOD_VIEW;
export const MOOD_OVER = [{ value: "3", label: "3 months" }, { value: "6", label: "6 months" }, { value: "12", label: "1 year" }, { value: "36", label: "3 years" }, { value: "60", label: "5 years" }];
export const MOOD_WAYS = [{ value: "all", label: "Every one" }, { value: "up", label: "Those that rose" }, { value: "down", label: "Those that fell" }];
export const MOOD_SEC = [{ value: "d", label: "The day" }, { value: "w1", label: "1 week" }, { value: "m1", label: "1 month" }];
const SO = [{ value: "best", label: "Best first" }, { value: "last", label: "Weakest first" }, { value: "name", label: "Name" }];
export const MOOD_WORLD = [{ value: "all", label: "All of them" }, { value: "markets", label: "Share markets" }, { value: "risk", label: "Volatility, currencies and rates" }];
const WORDER = [{ value: "listed", label: "As listed" }, { value: "most", label: "Largest move" }];
const vals = (o: { value: string }[]) => o.map((x) => x.value);
export const MOOD_ALLOWED = { over: [...vals(MOOD_OVER), TYPED], sec: [...vals(MOOD_SEC), TYPED], way: [...vals(MOOD_WAYS), TYPED], so: vals(SO), wo: vals(MOOD_WORLD), worder: vals(WORDER) };

/** `own`: its move between the two days the reader typed, when they did. */
export type Sector = NonNullable<PulseMood["sectors"]>["rows"][number] & { own?: number | null };
/** "on the day", "over 1 week", "from 3 Mar to 19 Nov 2026". */
export const secWords = (sec: string): string => (ownDates(sec) ? `from ${customLabel(sec)}` : sec === "w1" ? "over 1 week" : sec === "m1" ? "over 1 month" : "on the day");
/** The days an index's chart can go back to: five years. */
export const overCustom = (): CustomSpec => { const d = new Date(), max = d.toISOString().slice(0, 10); d.setUTCFullYear(d.getUTCFullYear() - 5); return { kind: "dates", min: d.toISOString().slice(0, 10), max }; };

/** The sector indices with their move between the reader's own two days beside the fixed ones (GET /research/pulse/sectors, worked out from the daily closes); as they
 * are without such days. `why`: those days can't be had, in words. */
export function useSectorsOver(region: Region, s: PulseMood["sectors"] | undefined, sec: string): { rows: Sector[] | null; why: string | null } {
  const d = ownDates(sec), key = d ? `${region} ${d.from} ${d.to}` : "";
  const [got, setGot] = useState<{ key: string; moves: Record<string, number>; why: string | null } | null>(null);
  useEffect(() => {
    if (!d) return;
    let live = true;
    researchApi.pulseSectors(region, d.from, d.to).then((r) => { if (live) setGot({ key, moves: r.sectors, why: null }); }).catch((e) => { if (live) setGot({ key, moves: {}, why: (e as Error).message || "The moves over those days couldn't be read just now." }); });
    return () => { live = false; };
  }, [key]); // eslint-disable-line react-hooks/exhaustive-deps
  const mine = d && got?.key === key ? got : null;
  const rows = useMemo(() => (!s ? null : d ? s.rows.map((r) => ({ ...r, own: mine?.moves[r.name] ?? null })) : s.rows), [s, mine, key]); // eslint-disable-line react-hooks/exhaustive-deps
  return { rows, why: mine?.why ?? null };
}
/** A sector's move over the period picked, and whether the filter keeps it: one rule for the picture and the table. */
export const sectorMove = (r: Sector, over: string): number | null | undefined => (ownDates(over) ? r.own : over === "w1" ? r.w1 : over === "m1" ? r.m1 : r.change_pct);
export const sectorKept = (r: Sector, v: Pick2): boolean => { const x = sectorMove(r, v.sec); return v.way === "all" || (v.way === "up" || v.way === "down" ? x != null && (v.way === "up" ? x > 0 : x < 0) : fits(v.way, x)); };
type Pick2 = { sec: string; way: string };

const day = (iso: string | null | undefined) => (iso ? fmtDate(iso, { year: false }) : "");

/** An index's closes for the years asked, kept by symbol and range while the site is open (two indices each way at most are ever asked for on this page). */
const kept = new Map<string, DayMove[]>();
function useMoves(region: Region, symbol: string, years: string) {
  const key = `${region} ${symbol} ${years}`;
  const [got, setGot] = useState<{ key: string; moves: DayMove[] | "error" } | null>(() => (kept.has(key) ? { key, moves: kept.get(key)! } : null));
  useEffect(() => {
    if (kept.has(key)) { setGot({ key, moves: kept.get(key)! }); return; }
    let live = true;
    researchApi.chart(region, symbol, years).then((r) => { const m = dayMoves(r.candles ?? []); if (kept.size > 8) kept.clear(); if (m.length) kept.set(key, m); if (live) setGot({ key, moves: m }); }).catch(() => { if (live) setGot({ key, moves: "error" }); });
    return () => { live = false; };
  }, [key, region, symbol, years]);
  return got?.key === key ? got.moves : null;
}

export function MoodPicture({ mood, sectors, indices, region, view, set, off, picks, csv }: { /** the page's filters, each beside the part it acts on */ picks: Record<"ix" | "over" | "sec" | "way" | "wo", ReactNode>; /** the sectors' figures as a file */ csv?: ReactNode; mood: PulseMood | null; /** its sector indices, with the reader's own days when typed */ sectors: Sector[] | null; indices: IndexLevel[] | null; region: Region; view: MoodChoices; set: (v: Partial<MoodChoices>) => void; /** the figures couldn't be read */ off?: boolean }) {
  const list = MOOD_INDEX[region], ix = list.find((i) => i.symbol === view.ix) ?? list[0], own = ownDates(view.over), months = own ? Math.ceil((Date.now() - Date.parse(own.from)) / 2_629_800_000) + 1 : Number(view.over);
  const got = useMoves(region, ix.symbol, months > 36 ? "5y" : months > 12 ? "3y" : "1y");
  const moves = useMemo(() => (Array.isArray(got) ? (own ? daysBetween(got, own.from, own.to) : lastMonths(got, months)) : null), [got, view.over]); // eslint-disable-line react-hooks/exhaustive-deps
  const bins = useMemo(() => (moves ? dayBins(moves) : null), [moves]), far = useMemo(() => (moves ? asFar(moves) : null), [moves]);
  const last = moves?.length ? moves[moves.length - 1] : null, mark = useMemo(() => (last ? { v: last.v, words: day(last.day) } : null), [last]);
  const over = own ? `from ${customLabel(view.over)}` : `of the past ${MOOD_OVER.find((o) => o.value === view.over)!.label.toLowerCase().replace(/^1 /, "")}`;
  const tip = useCallback((b: Bin) => {
    const s = (v: number) => pct(v, b.hi - b.lo < 0.25 ? 2 : 1), shown = [...b.days].reverse().slice(0, 6);
    return <Facts name={`${b.open && b.lo < 0 ? `${s(b.hi)} or lower` : b.open ? `${s(b.lo)} or higher` : `${s(b.lo)} to ${s(b.hi)}`}: ${b.days.length} ${b.days.length === 1 ? "day" : "days"}`} rows={[...shown.map((m): [string, string] => [fmtDate(m.day), pct(m.v, 2)]), ...(b.days.length > shown.length ? [["Earlier days", String(b.days.length - shown.length)] as [string, string]] : [])]} />;
  }, []);

  const counts = mood && countsFigure(mood.breadth, mood.today), half = mood && half50Figure(mood.breadth, mood.session);
  const figures: Figure[] = [
    ...indexFigures(indices, region),
    ...(counts ? [counts] : []),
    ...(half ? [half] : []),
    ...(mood?.compare ? [{ label: `${mood.compare.index}'s usual day`, value: `${mood.compare.avg_abs.toFixed(2)}%`, note: `up or down, over ${mood.compare.days} sessions` }] : []),
  ];

  const s = sectors, secs = useMemo(() => {
    const rows = (s ?? []).filter((r) => sectorKept(r, view)), at = (r: Sector) => sectorMove(r, view.sec) ?? null;
    return [...rows].sort((x, y) => (view.so === "name" ? x.label.localeCompare(y.label) : ((at(y) ?? -1e9) - (at(x) ?? -1e9)) * (view.so === "last" ? -1 : 1)));
  }, [s, view]);
  const secName = (l: string) => l.replace(/^Nifty /i, "");
  const world = useMemo(() => {
    const rows = [...(view.wo !== "risk" ? (mood?.global?.rows ?? []).map((r) => ({ r, risk: false })) : []), ...(view.wo !== "markets" ? (mood?.risk?.rows ?? []).map((r) => ({ r, risk: true })) : [])];
    return view.worder === "most" ? rows.sort((x, y) => Math.abs(y.r.change_pct ?? 0) - Math.abs(x.r.change_pct ?? 0)) : rows;
  }, [mood, view.wo, view.worder]);
  const level = (x: (typeof world)[number]) => (x.risk ? riskLevel(x.r) : x.r.price == null ? "" : x.r.price.toLocaleString("en-US", { maximumFractionDigits: 0 }));
  const wait = !mood && !off;
  return (
    <Card label="The day in a picture" testId="mood-picture" className="viz-card inv-board mood-pic">
      <div className="viz-part">
        <div className="viz-headline"><h2>Every {ix.name} day {over}, by its move</h2><span className="k-note" data-testid="mood-far">{far ? `${far.n} of ${far.of} days were ${far.up ? "as good or better" : "as bad or worse"}` : ""}</span><ViewControls label="Which days">{picks.ix}{picks.over}</ViewControls></div>
        {got === "error" || (moves && moves.length < (own ? 1 : 20)) ? <p className="k-note mood-days">{own && got !== "error" ? `The ${ix.name} has no trading day between those two days: give two days further apart.` : `The ${ix.name}'s past days couldn't be read just now.`}</p>
          : <DayCounts testId="mood-days" className="mood-days" bins={bins} last={mark} tip={tip} fmt={(v) => pct(v, Number.isInteger(v) ? 0 : 1)} label={`The ${ix.name}'s days ${over} counted by their move${far && last ? `. The latest, ${day(last.day)}, moved ${pct(last.v, 2)}: ${far.n} of ${far.of} days went as far or further the same way` : ""}`} />}
        <Figures figures={figures} label="The day's figures" wait={wait || !indices ? 6 : 0} />
      </div>
      {(wait || s || world.length > 0) && <div className="viz-sides even">
        {(wait || s) && <div className="viz-part">
          <div className="viz-headline"><h2>Sectors {secWords(view.sec)}</h2>{csv && <span className="mood-csv">{csv}</span>}</div>
          <ViewControls>{picks.sec}{picks.way}<Pick label="Order" value={view.so} fallback="best" options={SO} onChange={(so) => set({ so })} testId="mood-so" /></ViewControls>
          {wait ? <span className="viz-wait mood-wait" role="img" aria-label="Loading: the sectors" /> : secs.length ? <AxisBars testId="mood-sectors" label={`Sector indices ${secWords(view.sec)}`} rows={secs.map((r) => { const v = sectorMove(r, view.sec); return { id: r.name, name: secName(r.label), value: v ?? null, text: pct(v ?? null, 2) }; })}
            tip={(id) => { const r = s!.find((x) => x.name === id)!; return <><Facts name={r.label} rows={[[day(mood!.session) || "The day", pct(r.change_pct, 2)], ["1 week", pct(r.w1 ?? null, 2)], ["1 month", pct(r.m1 ?? null, 2)], ...(ownDates(view.sec) ? [[customLabel(view.sec), pct(r.own ?? null, 2)] as [string, string]] : [])]} />{r.movers.length > 0 && <span className="k-note">Moved by {movedBy(r.movers, (v) => pct(v, 2))}</span>}</>; }} /> : <p className="k-note">{view.way === "up" || view.way === "down" ? `No sector index ${view.way === "up" ? "rose" : "fell"} ${secWords(view.sec)}.` : "No sector index matches these filters."}</p>}
        </div>}
        {(wait || world.length > 0) && <div className="viz-part">
          <div className="viz-headline"><h2>Around the world</h2></div>
          <ViewControls>{picks.wo}<Pick label="Order" value={view.worder} fallback="listed" options={WORDER} onChange={(worder) => set({ worder })} testId="mood-worder" /></ViewControls>
          {wait ? <span className="viz-wait mood-wait" role="img" aria-label="Loading: markets around the world" /> : <ul className="mood-world" data-testid="mood-world" aria-label="Markets, currencies, oil, gold and rates: the latest day of each">
            {world.map((x) => { const mv = quoteMove(x.r), [icon, tint] = worldIcon(x.r, x.risk); return (
              <li key={x.r.symbol} title={[x.risk ? null : x.r.tag, day(x.r.day)].filter(Boolean).join(", ") || undefined}><IconSquare icon={icon} tint={tint} size={34} /><span><small>{x.r.label === "USD/INR" ? "Dollar, in rupees" : x.r.label}</small><span className="mood-lv"><b>{level(x) || "–"}</b><strong className={signCls(mv.value, mv.text)}>{mv.text}</strong></span></span></li>); })}
            <li className="mood-each">The latest day of each</li></ul>}
        </div>}
      </div>}
    </Card>
  );
}
