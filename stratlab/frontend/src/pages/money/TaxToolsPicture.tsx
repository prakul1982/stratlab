import type { ReactNode } from "react";
import { Badge, Card, EmptyState } from "../../components/kit";
import { Columns, FigureStrip, FillColumns, Key, Lanes, MoveBars, Pick, ShareBars, SplitBars, ViewControls, type Lane, type StripFigure } from "../../components/viz";
import { dateOnly, inr, inrCompact } from "../../lib/format";
import { drawn } from "../../lib/taxPicture";
import { ADVANCE_SHOW, cutOf, DIVIDEND_SORTS, DRAWS, dueColumns, exemptionBar, inDays, lotScale, type AdvanceLook, type DividendLook, type DueRow, type LotsLook, type Payer } from "../../lib/taxTools";

/* Tax tools' pictures (Release 246, page 61): what was due by each date beside what was paid, the year's dividends by company and by year, and the open lots with the
 * day each turns long-term. Every figure is in the parts under them too. */

export type SideLine = { label: string; value: ReactNode; tone?: "up" | "down" };
/** The big figure beside a picture and the lines that make it. */
function Beside({ title, value, note, lines, label }: { title: ReactNode; value: ReactNode; note?: ReactNode; lines: SideLine[]; label: string }) {
  return (
    <div className="viz-part hold-side tools-side">
      <div><p className="k-small k-muted">{title}</p><p className="viz-big">{value}</p>{note && <p className="k-note">{note}</p>}</div>
      <table className="viz-returns" aria-label={label}><tbody>{lines.map((l) => <tr key={l.label}><th scope="row">{l.label}</th><td className={l.tone ? `k-${l.tone}` : undefined}>{l.value}</td></tr>)}</tbody></table>
    </div>);
}

export type Exemption = { limit: number; used: number; left: number; realised_lt_net: number };
/** `now`: the year's exemption so far, only while the year shown is this one; undefined while it is read. */
export function AdvancePicture({ label, rows, part, view: f, set, side, now, exemption }: { label: string; rows: DueRow[]; /** what was paid is known (the Pro amounts); else each date's share alone */ part: boolean;
  view: AdvanceLook; set: (p: Partial<AdvanceLook>) => void; side: Parameters<typeof Beside>[0]; now: boolean; exemption: Exemption | null | undefined }) {
  const cols = dueColumns(rows, f.show);
  return (
    <Card className="viz-card" label={`Advance tax, ${label}, in a picture`} testId="tools-picture">
      <div className="viz-sides">
        <div className="viz-part">
          <div className="viz-headline"><h2>{part ? "Due by each date, and what was paid" : "Your tax's share by each date"}</h2>
            <ViewControls><Pick label="Show" testId="tools-show" value={f.show} fallback="total" options={ADVANCE_SHOW} onChange={(show) => set({ show })} /></ViewControls></div>
          {cols.some((c) => c.whole > 0 || c.part > 0) ? <>
            <FillColumns label={`Advance tax by date, ${label}`} testId="tools-dates" columns={cols.map((c) => ({ ...c, wholeText: inr(c.whole), part: part ? c.part : null, partText: inr(c.part), say: part ? c.say : c.say.replace(/, [^,]* paid.*$/, "") }))} />
            <Key items={[{ tone: "flat", text: f.show === "each" ? "Due on the date" : "Due by then", shape: "bar" }, ...(part ? [{ tone: "blue" as const, text: f.show === "each" ? "Paid since the date before" : "Paid by then", shape: "bar" as const }] : [])]} />
          </> : <EmptyState title="Nothing due on any date">The tax for {label} is {inr(0)} on what is entered so far, so there is no instalment to draw.</EmptyState>}
        </div>
        <Beside {...side} />
      </div>
      {now && exemption !== null && (
        <div className="viz-part" aria-busy={exemption === undefined || undefined}>
          {exemption
            ? <><SplitBars label="Long-term exemption for the year" testId="tools-exemption" rows={[exemptionBar(exemption, "Long-term exemption for the year")]} />
              <p className="k-note">Long-term gains above it are taxed at 12.5%. Yours this year are {inr(exemption.realised_lt_net)}.</p></>
            : <><SplitBars label="Reading the exemption" rows={[{ id: "wait", name: "Long-term exemption for the year", end: "…", parts: [{ id: "w", name: "Adding up your sales", value: 1, tone: "flat" }] }]} /><p className="k-note">{"\u00a0"}</p></>}
        </div>)}
    </Card>
  );
}

export function DividendPicture({ label, badge, figures, rows, all, locked, years, fy, view: f, set, clear }: { label: string; badge?: string; figures: StripFigure[]; /** the companies the filters leave, in order */ rows: Payer[]; all: number; locked: boolean;
  years: { fy: number; label: string; total: number }[]; fy: number; view: DividendLook; set: (p: Partial<DividendLook>) => void; clear: () => void }) {
  const n = drawn(f.draw, rows.length), some = rows.slice(0, n), whole = rows.reduce((x, r) => x + r.amount, 0) || 1, line = [...years].sort((a, b) => a.fy - b.fy).slice(-8), by = !locked && all > 0;
  const steps = DRAWS.filter((o) => o.value === "all" || Number(o.value) < rows.length);
  const byYear = line.length > 1 && (
    <div className="viz-part"><div className="viz-headline"><h2>By financial year</h2>{line.length < years.length && <span className="k-note">The latest {line.length} years</span>}</div>
      <Columns label="Dividends by financial year" testId="dividend-years" bars={line.map((y) => ({ id: String(y.fy), name: y.label.replace("FY ", ""), value: y.total, text: inrCompact(y.total), title: `${y.label}: ${inr(y.total)}${y.fy === fy ? ", the year shown" : ""}` }))} /></div>);
  return (
    <Card className="viz-card" label={`Dividends, ${label}, in a picture`} testId="tools-picture">
      <FigureStrip label={`Dividends in ${label}`} figures={figures} />
      {(by || byYear) && <div className={by && byYear ? "viz-sides even" : undefined}>
        {by && <div className="viz-part">
          <div className="viz-headline"><h2>By company{badge && <> <Badge>{badge}</Badge></>}</h2>
            {all > 1 && <ViewControls><Pick label="Sort" value={f.sort} fallback="amount" options={DIVIDEND_SORTS} onChange={(sort) => set({ sort })} />
              {rows.length > 10 && <Pick label="Draw" value={n >= rows.length ? "all" : f.draw} fallback={rows.length > 20 ? "20" : "all"} options={steps} onChange={(draw) => set({ draw })} custom={{ kind: "number", unit: "companies", step: 1, min: 1, max: rows.length }} />}</ViewControls>}</div>
          {rows.length ? <ShareBars one label={`Dividends by company, ${label}`} testId="dividend-bars" rows={some.map((c) => ({ id: `${c.country}:${c.symbol}`, name: c.symbol, share: c.amount / whole * 100, text: inr(c.amount), href: `/research/${c.country}/${encodeURIComponent(c.symbol)}`,
              facts: `${c.name || c.symbol}: ${inr(c.amount)}${cutOf(c) > 0 ? `, ${inr(cutOf(c))} ${c.country === "US" ? "US tax withheld" : "TDS expected"}` : ""}, last on ${dateOnly(c.last)}` }))} />
            : <EmptyState title="No company matches these filters" action={{ label: "Clear filters", onClick: clear }}>Try another amount, or another word.</EmptyState>}
          {n < rows.length && <p className="k-note">{n} of {rows.length} companies drawn, all in the list below.</p>}
        </div>}
        {byYear}
      </div>}
    </Card>
  );
}

export type SoonLane = { key: string; bought: string; long_from: string; days_left: number; gain: number; text: string };
export type OpenLot = { key: string; bought: string; gain: number; term: "LT" | "ST" };
export function LotsPicture({ label, figures, exemption, today, soon, lots, all, locked, view: f, name, clear }: { label: string; figures: StripFigure[]; exemption: Exemption; today: string; soon: SoonLane[]; /** every open lot the filters leave, largest gain first */ lots: OpenLot[];
  /** the open lots in all */ all: number; locked: boolean; view: LotsLook; name: (key: string) => string; clear: () => void }) {
  const scale = lotScale(soon, today), gain = (v: number) => `${v > 0 ? "+" : ""}${inr(v)}`;
  const lanes: Lane[] = soon.map((r, i) => ({ id: `${i}`, name: name(r.key), from: r.bought, to: r.long_from, mark: today, tone: r.gain < 0 ? "down" : "blue", text: `${r.days_left} day${r.days_left === 1 ? "" : "s"}`, say: `${name(r.key)}: bought ${dateOnly(r.bought)}. ${r.text}` }));
  return (
    <Card className="viz-card" label={`Long-term exemption, ${label}, in a picture`} testId="tools-picture">
      <FigureStrip label={`Long-term exemption in ${label}`} figures={figures} />
      <div className="viz-part"><SplitBars label={`Long-term exemption, ${label}`} testId="tools-exemption" rows={[exemptionBar(exemption, "Exemption for the year")]} /></div>
      {!locked && all > 0 && (lots.length || soon.length ? <>
        <div className="viz-part"><div className="viz-headline"><h2>From the day bought to the day it turns long-term</h2><span className="k-note">Within {inDays(f.within)}</span></div>
          {soon.length ? <><Lanes rows={lanes} start={scale.from} end={scale.to} ticks={scale.ticks} label="Lots turning long-term" testId="tools-soon" high={420} />
            <Key items={[{ tone: "blue", text: "At a gain today", shape: "bar" }, ...(soon.some((r) => r.gain < 0) ? [{ tone: "down" as const, text: "At a loss today", shape: "bar" as const }] : [])]}>The notch: today. The figure: days left</Key></>
            : <p className="k-small k-muted">No open lot turns long-term within {inDays(f.within)}.</p>}</div>
        {lots.length > 0 && <div className="viz-part"><div className="viz-headline"><h2>Each open lot, gain or loss if sold today</h2><span className="k-note">{lots.length} lot{lots.length === 1 ? "" : "s"}</span></div>
          <MoveBars label="Open lots, gain or loss today" testId="tools-lots" rows={lots.map((r, i) => ({ id: `${r.key}-${i}`, name: name(r.key), title: `Bought ${dateOnly(r.bought)}, ${r.term === "LT" ? "long-term" : "short-term"} today`, value: r.gain, text: gain(r.gain), href: `/research/IN/${encodeURIComponent(r.key)}` }))} /></div>}
      </> : <div className="viz-part"><EmptyState title="No open lot matches these filters" action={{ label: "Clear filters", onClick: clear }}>Try another term, or another word.</EmptyState></div>)}
    </Card>
  );
}
