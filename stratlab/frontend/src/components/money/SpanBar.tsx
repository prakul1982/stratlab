import type { CSSProperties } from "react";
import type { Tint } from "../kit/blocks";
import { dateOnly } from "../../lib/format";
import "./spanbar.css";

const css = (o: Record<string, string | number>) => o as CSSProperties;
const day = (d: string) => Date.parse(`${d}T00:00:00Z`);
/** One holding from the day it was bought to the day it was sold (or turns long-term), on the scale of the whole list: a bar between its two dates, and a notch at a day in between.
 * Each row of a list draws its own, so the dates stand at the ends of the same line. (The shared Lanes is one picture with its own names; asked for as a block, 30 Dec 2026.) */
export function SpanBar({ from, to, start, end, mark, tint, left = true, right = true }: { from: string; to: string; /** the ends of the scale the list shares */ start: string; end: string; mark?: string | null; tint: Tint; /** its dates are said at its ends */ left?: boolean; right?: boolean }) {
  const [a, b] = [day(start), day(end)], at = (d: string) => Math.max(0, Math.min(100, ((day(d) - a) / Math.max(1, b - a)) * 100));
  return (
    <span className="span"><span className="span-day">{left && dateOnly(from)}</span>
      <span className="span-track" aria-hidden="true"><u data-tint={tint} style={css({ left: `${at(from)}%`, width: `${Math.max(0.8, at(to) - at(from))}%` })} />{mark && <s style={css({ left: `${at(mark)}%` })} />}</span>
      <span className="span-day">{right && dateOnly(to)}</span></span>);
}
