import { useId, useMemo, useState, type PointerEvent, type ReactNode } from "react";
import { fmtDate } from "../../lib/format";
import { dayMarks, labelSpots, runsThrough } from "../../lib/lines";
import { trueSteps } from "../../lib/chartFormat";
import { niceStep } from "../../lib/scatter";
import { useSize } from "./useSize";
import "./scatter.css";

export interface LineOf { id: string; /** its name in the card that follows the pointer */ name: string; /** its words in the picture, on the line itself */ text?: string; values: (number | null)[];
  /** a colour's name: s1 to s4, up, down, ink, muted */ tone: string; dash?: boolean; /** a light fill down to the base level (or the foot) */ fill?: boolean }

/** Several lines over the same days, each named on itself. `base`: a level drawn across ("Half bought, half sold"). The box's height is the page's; pointing or pressing
 * shows a day's figures. */
export function Lines({ days, lines, base, fmt, mark, label, zero, facts, shade, under, dots, testId = "lines", dayText = fmtDate, tz }: { days: string[]; lines: LineOf[]; base?: { value: number; label?: string }; fmt: (v: number) => string;
  /** the scale's own marks, when they aren't `fmt` */ mark?: (v: number) => string; label: string; /** the scale always holds zero */ zero?: boolean; /** a strip of its own under the lines, on the same days and drawn from nothing: how far under the best, how far ahead */ under?: { name: string; values: (number | null)[]; fmt: (v: number) => string; tone: string } | null;
  /** more of a day's facts for the card */ facts?: (i: number) => ReactNode; /** the days from here on stand on a tint, named at its top ("Unseen part") */ shade?: { from: number; label: string; /** its name where the tint is too narrow for the whole one */ short?: string }; /** marks on one of the lines (where a trade closed), coloured by their tone */ dots?: { line: string; at: { i: number; tone: string }[] };
  testId?: string; dayText?: (d: string) => string; /** the clock a line within one day is marked by */ tz?: string }) {
  const [box, { w, h }] = useSize<HTMLDivElement>();
  const [at, setAt] = useState<number | null>(null);
  const uid = useId();
  const d = useMemo(() => {
    const all = lines.flatMap((l) => l.values).filter((v): v is number => v != null && Number.isFinite(v));
    if (w < 80 || h < 80 || days.length < 2 || !all.length) return null;
    if (base) all.push(base.value);
    if (zero) all.push(0);
    let lo = Math.min(...all), hi = Math.max(...all);
    const pad = (hi - lo || Math.abs(hi) || 1) * 0.08;
    if (!(zero && lo === 0)) lo -= pad;
    hi += pad;
    const say = mark ?? fmt, ticks = trueSteps((n) => { const step = niceStep(hi - lo, n), out: number[] = []; for (let v = Math.ceil(lo / step) * step; v <= hi; v += step) out.push(Number(v.toPrecision(10))); return out; }, Math.max(2, Math.floor(h / 70)), say);
    const left = Math.ceil(Math.max(...ticks.map((t) => say(t).length)) * 7.2) + 10, foot = 26, iw = w - left - 6, strip = under ? Math.round((h - foot) * 0.25) : 0, ih = h - foot - (strip ? strip + 22 : 0);
    const X = (i: number) => left + i / (days.length - 1) * iw, Y = (v: number) => 4 + (1 - (v - lo) / (hi - lo)) * (ih - 8);
    const ys = lines.map((l) => l.values.map((v) => (v == null ? null : Y(v))));
    const path = (row: (number | null)[]) => { let out = "", on = false; row.forEach((y, i) => { if (y == null) { on = false; return; } out += `${on ? "L" : "M"}${X(i).toFixed(1)},${y.toFixed(1)}`; on = true; }); return out; };
    const floor = base ? Y(base.value) : ih;
    const fill = (row: (number | null)[]) => { const a = row.findIndex((y) => y != null), z = row.length - 1 - [...row].reverse().findIndex((y) => y != null); return a < 0 ? "" : `${path(row)}L${X(z).toFixed(1)},${floor}L${X(a).toFixed(1)},${floor}Z`; };
    const us = under?.values.filter((v): v is number => v != null) ?? [], uhi = Math.max(0, ...us), ulo = Math.min(0, ...us), U = (v: number) => h - foot - strip + (uhi - v) / (uhi - ulo || 1) * strip;
    const uy = under ? under.values.map((v) => (v == null ? null : U(v))) : null, ends = uy ? [uhi, ulo].filter((v) => v !== 0) : [];
    // the level's own name stands at the left; at the right when a line runs through it there and not here ("Started with" under a line that leaves it at once)
    const words = base?.label ? base.label.length * 6.9 : 0, by = base ? Y(base.value) : 0, cut = (x0: number) => runsThrough(ys, iw, x0, x0 + words, by - 18, by - 2), right = words > 0 && cut(0) && !cut(iw - words);
    const named = labelSpots(lines.flatMap((l, k) => (l.text ? [{ id: l.id, ys: ys[k], width: l.text.length * 7.3 }] : [])), iw, ih, words ? [{ x0: right ? iw - words : 0, x1: right ? iw : words, y0: by - 18, y1: by }] : []);
    return { right, left, foot, X, Y, ys, ticks, say, path, fill, under: uy && { y: uy, zero: U(0), ends: ends.map((v) => ({ v, y: v > 0 ? U(v) + 9 : U(v) })), path: path(uy), fill: (() => { const a = uy.findIndex((y) => y != null), z = uy.length - 1 - [...uy].reverse().findIndex((y) => y != null); return a < 0 ? "" : `${path(uy)}L${X(z).toFixed(1)},${U(0)}L${X(a).toFixed(1)},${U(0)}Z`; })() }, named: new Map(named.map((s) => [s.id, s])), marks: dayMarks(days, iw, undefined, tz) };
  }, [days, lines, base, zero, under, w, h]); // eslint-disable-line react-hooks/exhaustive-deps
  const move = (e: PointerEvent) => {
    if (!d) return;
    const r = e.currentTarget.getBoundingClientRect(), n = days.length;
    setAt(Math.max(0, Math.min(n - 1, Math.round((e.clientX - r.left - d.left) / (w - d.left - 6) * (n - 1)))));
  };
  const last = days.length - 1;
  const unsaid = lines.filter((l) => l.text && d && !d.named.has(l.id));
  return (
    <div className="viz-lines-box">
      <div className="viz-lines" ref={box} data-testid={testId} data-n={days.length}>
        {d && (
          <svg width={w} height={h} role="img" aria-label={`${label}, ${dayText(days[0])} to ${dayText(days[last])}. ${lines.map((l) => { const v = [...l.values].reverse().find((x) => x != null); return `${l.name}: ${v == null ? "no figure" : fmt(v)}`; }).join(". ")}.${under ? ` ${under.name}: ${under.values[last] == null ? "no figure" : under.fmt(under.values[last]!)}.` : ""}`}
            onPointerMove={move} onPointerDown={move} onPointerLeave={() => setAt(null)}>
            {shade && shade.from > 0 && shade.from < last && <g className="viz-shade"><rect x={d.X(shade.from)} y={0} width={Math.max(0, d.X(last) - d.X(shade.from))} height={h - d.foot} /></g>}
            {d.ticks.map((t) => <g key={t}><line className="viz-grid" x1={d.left} x2={w} y1={d.Y(t)} y2={d.Y(t)} /><text x={d.left - 8} y={d.Y(t) + 4} textAnchor="end">{d.say(t)}</text></g>)}
            {base && <><line className="viz-avg" x1={d.left} x2={w} y1={d.Y(base.value)} y2={d.Y(base.value)} />{base.label && <text x={d.right ? w - 6 : d.left} textAnchor={d.right ? "end" : undefined} y={d.Y(base.value) - 6}>{base.label}</text>}</>}
            {lines.map((l, k) => l.fill && <path key={`${uid}${l.id}`} className={`viz-lfill ${l.tone}`} d={d.fill(d.ys[k])} />)}
            {shade && shade.from > 0 && shade.from < last && <g className="viz-shade">{(() => { const room = d.X(last) - d.X(shade.from) - 8, say = [shade.label, shade.short].find((t) => t && t.length * 7 < room); return say && <text x={d.X(shade.from) + 8} y={15}>{say}</text>; })()}</g>}
            {lines.map((l, k) => <path key={l.id} className={`viz-l ${l.tone}${l.dash ? " dash" : ""}`} d={d.path(d.ys[k])} />)}
            {lines.map((l, k) => { const y = d.ys[k][last]; return y == null ? null : <circle key={l.id} className={`viz-lend ${l.tone}`} cx={d.X(last)} cy={y} r="4" />; })}
            {dots && (() => { const row = d.ys[lines.findIndex((l) => l.id === dots.line)], small = dots.at.length > w / 14; return row && <g className="viz-ldots">{dots.at.map((x) => row[x.i] != null && <circle key={x.i} className={x.tone} cx={d.X(x.i)} cy={row[x.i]!} r={small ? 3 : 4.5} />)}</g>; })()}
            {lines.map((l) => { const s = d.named.get(l.id); return s && <text key={l.id} className={`viz-ltext ${l.tone}`} x={d.left + s.x} y={s.y} textAnchor="middle">{l.text}</text>; })}
            {d.under && under && <g data-under=""><line className="viz-grid" x1={d.left} x2={w} y1={d.under.zero} y2={d.under.zero} /><path className={`viz-lfill strong ${under.tone}`} d={d.under.fill} /><path className={`viz-l thin ${under.tone}`} d={d.under.path} />
              {d.under.ends.map((t) => <text key={t.v} x={d.left - 8} y={t.y} textAnchor="end">{under.fmt(t.v)}</text>)}</g>}
            {d.marks.map((m) => <text key={m.i} x={d.X(m.i)} y={h - 5} textAnchor="middle">{m.text}</text>)}
            {at != null && <g className="viz-cross"><line x1={d.X(at)} x2={d.X(at)} y1={0} y2={h - d.foot} />{lines.map((l, k) => { const y = d.ys[k][at]; return y == null ? null : <circle key={l.id} cx={d.X(at)} cy={y} r="4" />; })}</g>}
          </svg>)}
        {d && at != null && (
          <div className="viz-tip" style={d.X(at) > w / 2 ? { right: w - d.X(at) + 10 } : { left: d.X(at) + 10 }}>
            <b>{dayText(days[at])}</b>
            {lines.map((l) => <span key={l.id}>{l.name} <strong>{l.values[at] == null ? "no figure" : fmt(l.values[at]!)}</strong></span>)}
            {under && <span>{under.name} <strong>{under.values[at] == null ? "no figure" : under.fmt(under.values[at]!)}</strong></span>}
            {facts?.(at)}
          </div>)}
      </div>
      {unsaid.length > 0 && <ul className="viz-keys">{unsaid.map((l) => <li key={l.id}><i className={l.tone} />{l.text}</li>)}</ul>}
    </div>
  );
}
