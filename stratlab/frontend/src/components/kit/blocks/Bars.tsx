import type { CSSProperties, ReactNode } from "react";
import { Link } from "react-router-dom";
import { minusNode } from "../../../lib/format";
import { useScrolls } from "./parts";
import { sides } from "./sums";
import type { Tint } from "./icons";

const css = (o: Record<string, string | number>) => o as CSSProperties;
const Name = ({ name, to, sub }: { name: ReactNode; to?: string; sub?: ReactNode }) => <span className="kb-words"><b>{to ? <Link to={to}>{name}</Link> : name}</b>{sub && <em>{sub}</em>}</span>;

export interface GainBar { id: string; name: ReactNode; to?: string; sub?: ReactNode; /** what the bar is drawn from; null: said, no bar */ value: number | null; text: ReactNode; pct?: ReactNode; /** why there is no bar */ why?: ReactNode }
/** Gain by stock, most gained first: green to the right of one middle line and red to its left, both sides on ONE scale. The total stands at the foot. */
export function GainBars({ rows, label, total, scroll, testId }: { rows: GainBar[]; label: string; total?: { text: ReactNode; pct?: ReactNode; value: number } | null; scroll?: number; testId?: string }) {
  const { zero, unit } = sides(rows.map((r) => r.value ?? 0)), el = useScrolls<HTMLUListElement>();
  return (
    <div className="kb-bars" data-testid={testId}>
      <ul ref={el} aria-label={label} data-scroll={scroll ? "" : undefined} tabIndex={scroll ? 0 : undefined} style={scroll ? { maxHeight: scroll } : undefined}>
        {rows.map((r, i) => {
          const v = r.value ?? 0, w = Math.abs(v) * unit;
          return (
            <li key={r.id} data-id={r.id}><Name name={r.name} to={r.to} sub={r.sub} />
              <span className="kb-track" aria-hidden="true"><s style={{ left: `${zero * 100}%` }} />{v !== 0 && <u data-tint={v > 0 ? "green" : "red"} style={css({ left: `${(v > 0 ? zero : zero - w) * 100}%`, width: `${w * 100}%`, "--i": Math.min(i, 14), "--from": v > 0 ? "left" : "right" })} />}</span>
              <b className={`kb-fig${r.value == null || v === 0 ? "" : v > 0 ? " kb-up" : " kb-down"}`}>{r.value == null ? <i>{r.why ?? "not known"}</i> : minusNode(r.text)}{r.pct != null && <small>{minusNode(r.pct)}</small>}</b></li>);
        })}
      </ul>
      {total && <div className="kb-foot"><b>Total</b><b className={`kb-fig${total.value === 0 ? "" : total.value > 0 ? " kb-up" : " kb-down"}`}>{minusNode(total.text)}{total.pct != null && <small>{minusNode(total.pct)}</small>}</b></div>}
    </div>);
}

export interface PlainBar { id: string; name: ReactNode; to?: string; sub?: ReactNode; value: number | null; text: ReactNode; tint?: Tint; /** the reader's own, or the one the others are held against: full colour, the rest quiet */ own?: boolean; tag?: ReactNode; onOpen?: () => void }
/** A bar for each on one scale: the reader beside each index, a fund beside its index, a stock's weight. A figure under zero goes left of a zero line. */
export function IndexBars({ rows, label, testId, scroll }: { rows: PlainBar[]; label: string; testId?: string; scroll?: number }) {
  const { zero, unit } = sides(rows.map((r) => r.value ?? 0)), el = useScrolls<HTMLUListElement>();
  return (
    <div className="kb-bars" data-testid={testId}><ul ref={el} aria-label={label} data-scroll={scroll ? "" : undefined} tabIndex={scroll ? 0 : undefined} style={scroll ? { maxHeight: scroll } : undefined}>
      {rows.map((r, i) => {
        const v = r.value ?? 0, w = Math.abs(v) * unit;
        return (
          <li key={r.id} data-id={r.id} data-own={r.own ? "" : undefined}><Name name={r.onOpen ? <button type="button" className="link" onClick={r.onOpen}>{r.name}</button> : r.name} to={r.to} sub={r.sub} />
            <span className="kb-track" aria-hidden="true">{zero > 0 && <s style={{ left: `${zero * 100}%` }} />}{v !== 0 && <u data-tint={r.tint ?? (r.own ? "blue" : "grey")} style={css({ left: `${(v > 0 ? zero : zero - w) * 100}%`, width: `${w * 100}%`, "--i": Math.min(i, 14), "--from": v > 0 ? "left" : "right" })} />}</span>
            <b className="kb-fig">{r.tag}{r.value == null ? <i>{r.text}</i> : minusNode(r.text)}</b></li>);
      })}</ul></div>);
}

export interface FallBar { id: string; name: ReactNode; /** how far it fell, in percent: 23.4 for a fall of 23.4% */ depth: number; text: ReactNode; from?: ReactNode; back?: ReactNode }
/** Falls from a high as bars that hang down on one scale, with when each began and when it was made up. */
export function FallBars({ falls, label, testId }: { falls: FallBar[]; label: string; testId?: string }) {
  const most = Math.max(...falls.map((f) => Math.abs(f.depth)), 0);
  if (!most) return null;
  return (
    <ul className="kb-falls" aria-label={label} data-testid={testId} style={css({ "--n": falls.length })}>
      {falls.map((f, i) => (
        <li key={f.id}><b className="kb-k">{f.name}</b><span className="kb-hang" aria-hidden="true"><u style={css({ height: `${(Math.abs(f.depth) / most) * 100}%`, "--i": i })} /></span>
          <b className="kb-v kb-down">{minusNode(f.text)}</b><span className="kb-d">{f.from}{f.back && <><br />{f.back}</>}</span></li>))}
    </ul>);
}

/** Where a figure stands between two others: the usual range of its kind as a band, the figure as a dot (blue when it is outside). The words beside it say the same. */
export function RangeBar({ low, high, value, min, max, label, tint }: { /** the band */ low: number; high: number; value: number; /** the ends of the bar */ min: number; max: number; label: string; tint?: Tint }) {
  const at = (x: number) => (max > min ? Math.max(0, Math.min(1, (x - min) / (max - min))) * 100 : 50), inside = value >= low && value <= high;
  return (
    <span className="kb-range" role="img" aria-label={label}><i style={{ left: `${at(low)}%`, width: `${Math.max(1, at(high) - at(low))}%` }} /><u data-tint={tint ?? (inside ? undefined : "blue")} style={{ left: `clamp(7px, ${at(value)}%, calc(100% - 7px))` }} /></span>);
}
