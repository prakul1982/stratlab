import { useMemo, type ReactNode } from "react";
import { fmtDate, inr, inrCompact, pct, pctPlain } from "../lib/format";
import { sipDays, sipTitle, sipWords, type SipAsk, type SipPoint } from "../lib/sipPicture";
import type { Figure } from "../lib/viz";
import { Card, Skeleton } from "./kit";
import { FigureStrip, Lines, type LineOf } from "./viz";
import "./viz/scatter.css";
import "./moneypic.css";

interface Ran { start: string; end: string; instalments: number; invested: number; value: number; gain: number; gain_pct: number; xirr: number | null; charges: number; days?: number; days_below?: number; deepest_fall_pct: number; series?: SipPoint[] }
export interface SipDrawn { /** the last day, when the window ends before the prices do */ until?: string; ask: SipAsk; legs: { symbol: string; name?: string; weight: number }[]; result: Ran; lump: { value: number; gain: number; series: { d: string; value: number }[] } | null }

/** Test a SIP's first card: the money put in, and what it was worth every day, with the figures of the test under it. */
export function SipPicture({ drawn, also, unit, controls, note }: { drawn: SipDrawn | null; also: string; unit: string; controls: ReactNode; /** what is happening, in place of a picture; over it, what to know about the result drawn */ note: ReactNode }) {
  const r = drawn?.result, gain = unit === "gain";
  const d = useMemo(() => (r?.series ? sipDays(r.series, also === "lump" ? drawn?.lump?.series : undefined, r.invested, unit) : null), [r, drawn, also, unit]);
  if (!drawn || !r || !d || d.days.length < 2) return <Card label="Your money in, and what it was worth" className="viz-hero" testId="sip-picture"><section className="mp-pic mp-wait">{note ?? <Skeleton label="Working out the SIP" lines={8} />}</section></Card>;
  const up = r.gain >= 0, end = (v: (number | null)[]) => v[v.length - 1], say = (v: number) => (gain ? pct(v) : inr(v));
  const lines: LineOf[] = [
    { id: "put", name: "Put in", text: gain ? "" : `Put in ${inrCompact(r.invested)}`, values: d.put, tone: "ink", dash: true },
    ...(also === "lump" && drawn.lump ? [{ id: "lump", name: "All on day one", text: `All on day one ${gain ? pct(end(d.lump) ?? 0) : inrCompact(drawn.lump.value)}`, values: d.lump, tone: "s4" }] : []),
    { id: "worth", name: gain ? "Gain on the money in" : "Worth", text: gain ? `Gain ${pct(end(d.worth) ?? 0)}` : `Worth ${inrCompact(r.value)}`, values: d.worth, tone: up ? "up" : "down", fill: true },
  ];
  const figures: Figure[] = [
    { label: up ? "You gained" : "You lost", value: inrCompact(Math.abs(r.gain)), note: `${pct(r.gain_pct)} on your money`, tone: up ? "up" : "down" },
    { label: "A year", value: r.xirr == null ? "–" : pct(r.xirr * 100), note: "by when each rupee went in" },
    ...(drawn.lump ? [{ label: "All on day one", value: inrCompact(drawn.lump.value), note: "the same money, once" }] : []),
    ...(r.days ? [{ label: "Days in loss", value: pctPlain((r.days_below ?? 0) / r.days * 100, 0), note: `${(r.days_below ?? 0).toLocaleString("en-IN")} of ${r.days.toLocaleString("en-IN")} trading days` }] : []),
    { label: "Worst fall", value: pctPlain(r.deepest_fall_pct, 1), note: "from a high, instalments aside" },
    { label: "Instalments", value: String(r.instalments), note: `${inr(r.charges)} of charges counted` },
  ];
  return (
    <Card label="Your money in, and what it was worth" className="viz-hero" testId="sip-picture">
      <section className="mp-pic">
        <div className="mp-head"><h2 data-testid="sip-title">{sipTitle(drawn.ask, r.value)}</h2><p>{sipWords(drawn.ask, drawn.legs, r.start, r.invested, drawn.until)}</p>{note}</div>
        <div className="viz-headline"><h3>{gain ? "Gain or loss on the money in so far" : "Your money in, and what it was worth"}</h3>{controls}</div>
        <Lines days={d.days} lines={lines} fmt={say} mark={gain ? (v) => pct(v, 0) : inrCompact} zero label="The SIP's value and the money put in, over time" dayText={(x) => fmtDate(x)} testId="sip-lines"
          facts={(i) => { const p = r.series![i], g = p.value - p.invested; return <span>{g < 0 ? "Behind" : "Ahead"} by {inr(Math.abs(g))}{p.invested ? ` (${pct((p.value / p.invested - 1) * 100)})` : ""}</span>; }} />
      </section>
      <FigureStrip figures={figures} label="What the SIP came to" />
    </Card>
  );
}
