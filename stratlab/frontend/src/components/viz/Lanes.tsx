import { Fragment, type CSSProperties, type ReactNode } from "react";
import { Scroller } from "./Scroller";
import type { SpreadTone } from "./Spread";
import "./laneBars.css";

export interface Lane { id: string; name: string; note?: ReactNode; from: string; to: string; /** a day in between that means something: a notch in the bar */ mark?: string | null; tone: SpreadTone | "ink";
  /** the figure at the end of its line */ text: string; textTone?: "up" | "down"; /** the whole of it in words, on hover and for a screen reader */ say: string; /** the group it stands under */ group?: string }
export interface LaneTick { at: string; label: string; /** left out where there is little room */ minor?: boolean }

const ms = (d: string) => Date.parse(`${d.slice(0, 10)}T00:00:00Z`);
// places on the scale are the data itself
const from = (x: number): CSSProperties => ({ left: `${x}%` });
const across = (a: number, b: number): CSSProperties => ({ left: `${a}%`, width: `${Math.max(0, b - a)}%` });
/** Lengths of time on one scale (Release 246): a bar a line, from its first day to its last, with its figure at the end; the lines share the scale of days under them. A long
 * list scrolls in place over it. `band`: a stretch of the scale the page is about (the tax year picked). */
export function Lanes({ rows, start, end, ticks, band, label, testId = "lanes", high = 620 }: { rows: Lane[]; start: string; end: string; ticks: LaneTick[]; band?: [string, string]; label: string; testId?: string; high?: number }) {
  const a = ms(start), whole = ms(end) - a || 1, X = (d: string) => Math.min(100, Math.max(0, (ms(d) - a) / whole * 100));
  return (
    <div className="viz-lanebars" data-testid={testId}>
      <Scroller high={high} label={label}>
        <ul aria-label={label}>
          {rows.map((r, i) => {
            const x = X(r.from), y = X(r.to);
            return (
              <Fragment key={r.id}>
                {r.group && r.group !== rows[i - 1]?.group && <li className="viz-lanebars-g">{r.group}</li>}
                <li title={r.say}>
                  <span className="viz-lanebars-n" aria-hidden="true"><b>{r.name}</b>{r.note && <small>{r.note}</small>}</span>
                  <span className="viz-lanebars-w" aria-hidden="true">
                    {band && <i className="band" style={across(X(band[0]), X(band[1]))} />}
                    {ticks.map((t) => <i key={t.at} className="grid" style={from(X(t.at))} />)}
                    <i className="bar" data-tone={r.tone} style={across(x, y)} />
                    {r.mark && <i className="mark" style={from(X(r.mark))} />}
                  </span>
                  <span className="viz-lanebars-v" aria-hidden="true" data-dir={r.textTone}>{r.text}</span>
                  <span className="sr-only">{r.say}</span>
                </li>
              </Fragment>);
          })}
        </ul>
      </Scroller>
      <div className="viz-lanebars-foot" aria-hidden="true"><span className="viz-lanebars-w">{ticks.map((t, i) => t.label && <span key={t.at} data-minor={t.minor ? "" : undefined} data-last={i === ticks.length - 1 ? "" : undefined} style={from(X(t.at))}>{t.label}</span>)}</span></div>
    </div>
  );
}
