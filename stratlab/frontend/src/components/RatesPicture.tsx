import { useState, type CSSProperties, type ReactNode } from "react";
import { dateOnly, pctPlain } from "../lib/format";
import { barName, kept, ratesLine, type RateBar } from "../lib/ratesPicture";
import type { Figure } from "../lib/viz";
import { Card } from "./kit";
import { FigureStrip, useSize } from "./viz";
import "./moneypic.css";

const wide = (x: number): CSSProperties => ({ width: `${(x * 100).toFixed(2)}%` });
const left = (x: number): CSSProperties => ({ left: `${(x * 100).toFixed(2)}%` });
const at = ({ top, left: x }: { top: number; left: number }): CSSProperties => ({ top, left: x });
const two = (v: number) => pctPlain(v, 2);

/** The Rates page's first card: a bar a rate, what you keep of it, what goes in tax, and the rate you are quoted at its end. Press one for its row in the tables. */
export function RatesPicture({ bars, taxRate, taxText, figures, basis, onPick }: { bars: RateBar[]; taxRate: number; taxText: Record<string, string>; figures: Figure[];
  /** the tax rate the figures use, in words */ basis: ReactNode; /** a bar was pressed: its row, in the figures behind the picture */ onPick: (r: RateBar) => void }) {
  const [on, setOn] = useState<{ r: RateBar; top: number; left: number } | null>(null);
  const [root, { w }] = useSize<HTMLElement>();
  const top = Math.max(1, ...bars.map((r) => r.gross)), end = Math.ceil(top * 1.04), step = end > 10 ? 4 : w > 560 ? 1 : 2, ticks = Array.from({ length: Math.floor(end / step) + 1 }, (_, i) => i * step);
  const point = (r: RateBar, el: HTMLElement) => {
    const a = el.getBoundingClientRect(), b = root.current?.getBoundingClientRect();
    if (b) setOn({ r, top: Math.max(0, Math.min(a.bottom - b.top + 2, b.height - 170)), left: Math.max(8, Math.min(b.width - 288, b.width * 0.55)) });
  };
  const said = (r: RateBar) => `${r.name}: you keep ${two(r.after_tax!)} a year of ${two(r.rate)} quoted${r.tax === "eee" ? ", tax free" : `, ${two(r.gross - r.after_tax!)} goes in tax`}`;
  return (
    <Card label="What you keep after tax" className="viz-hero" testId="rates-picture">
      <section className="mp-pic" ref={root}>
        <div className="mp-head"><h2>What you keep after tax</h2><p data-testid="rates-line">{ratesLine(bars, taxRate)}</p>{basis}</div>
        <p className="viz-key mp-key"><span><i className="blue" /> What you keep</span><span><i className="up" /> Tax free</span><span><i className="gone" /> Goes in tax</span><span>The figure at the end is the rate you are quoted</span></p>
        {bars.length === 0 ? <p className="k-note">No rate matches these filters.</p> : (
          <div className="mp-bars" role="list" aria-label="What you keep of each rate" data-testid="rates-bars" data-n={bars.length} onPointerLeave={() => setOn(null)}>
            <div className="mp-axis" aria-hidden="true"><span className="mp-track">{ticks.map((t) => <i key={t} style={left(t / end)}>{t}%</i>)}</span></div>
            {bars.map((r) => { const free = r.tax === "eee", x = r.gross / end; return (
              <div role="listitem" key={r.key}>
                <button type="button" className="mp-row" aria-label={said(r)} data-key={r.key} onClick={() => onPick(r)} onPointerEnter={(e) => point(r, e.currentTarget)} onFocus={(e) => point(r, e.currentTarget)} onBlur={() => setOn(null)}>
                  <span className="mp-name">{barName(r.name)}</span>
                  <span className="mp-track" aria-hidden="true">
                    {ticks.map((t) => <i key={t} className="mp-line" style={left(t / end)} />)}
                    <i className="mp-gross" style={wide(x)} /><i className={`mp-kept ${free ? "up" : "blue"}`} style={wide(x * kept(r))}><b>{two(r.after_tax!)}</b></i>
                    <em className={free ? "up" : ""} style={left(x)}>{free ? "No tax" : two(r.rate)}</em>
                  </span>
                </button>
              </div>); })}
          </div>)}
        {on && (
          <div className="viz-tip mp-tip" style={at(on)}>
            <b>{on.r.name}</b>
            <span>Quoted <strong>{two(on.r.rate)}</strong>{on.r.effective != null && <>, {two(on.r.effective)} a year compounded</>}</span>
            <span>You keep <strong>{two(on.r.after_tax!)}</strong></span>
            {on.r.tax !== "eee" && <span>Goes in tax <strong>{two(on.r.gross - on.r.after_tax!)}</strong></span>}
            <span>{on.r.how}</span><span>{taxText[on.r.tax]}{on.r.c80 && on.r.tax !== "eee" ? "; the deposit counts under 80C" : ""}</span>
            {on.r.from && on.r.to && <span>{dateOnly(on.r.from)} to {dateOnly(on.r.to)}</span>}{on.r.as_of && <span>As on {dateOnly(on.r.as_of)}</span>}
          </div>)}
        <p className="k-note">Press a bar for its full row. Where interest compounds within the year, the bar runs to what it comes to over a year. Rates as published, not a ranking of where to put money.</p>
      </section>
      <FigureStrip figures={figures} label="Rates today" />
    </Card>
  );
}
