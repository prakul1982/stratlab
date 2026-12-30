import { useMemo, useState, type CSSProperties } from "react";
import { useNavigate } from "react-router-dom";
import { axisScale, placeNames, placeOn, type Scale } from "../../lib/scatter";
import { useSize } from "./useSize";
import "./scatter.css";

export interface Dot { id: string; name: string; x: number; y: number; /** sizes the circle; none: all alike */ size?: number | null; /** a colour's name: up, down, flat, or a series s1 to s4 */ tone?: string; href?: string;
  /** its facts in the card that opens on it */ facts: { k: string; v: string }[]; /** drawn over the others, always named */ strong?: boolean; /** its words in the picture, when they aren't its id */ short?: string }
export interface Axis { label: string; fmt: (v: number) => string; log?: boolean; /** the axis always holds zero */ zero?: boolean; /** a level drawn across the picture ("The market's average") */ mark?: { value: number; label: string } | null }

/** Where a mark's card stands: beside it, on the side with room. */
export const beside = (at: { x: number; y: number; r: number }, w: number, h: number): CSSProperties => ({ ...(at.x > w / 2 ? { right: w - at.x + at.r + 8 } : { left: at.x + at.r + 8 }), ...(at.y > h / 2 ? { top: "auto", bottom: Math.max(0, h - at.y - 20) } : { top: Math.max(0, at.y - 20) }) });

/** Every one of a list as a circle, placed by two of its figures. The names go where they fit; each circle says all its facts when pointed at or tapped, and opens its page
 * on a click (a second tap on a phone). The box's height is the page's. */
export function Scatter({ dots, x, y, label, names = 24, testId = "scatter", corners, far }: { /** what each quarter of the picture is, said in its corner: top left, top right, bottom left, bottom right (both axes cross at zero) */ corners?: [string, string, string, string]; /** sized circles, but named from the outside in: the ones furthest from the crowd first */ far?: boolean; dots: Dot[]; x: Axis; y: Axis; label: string; names?: number; testId?: string }) {
  const [box, { w, h }] = useSize<HTMLDivElement>();
  const [on, setOn] = useState<string | null>(null);
  const nav = useNavigate();
  const d = useMemo(() => {
    if (w < 80 || h < 80 || !dots.length) return null;
    const sx = axisScale(dots.map((p) => p.x), { log: x.log, zero: x.zero, n: Math.max(2, Math.floor(w / 130)) }), sy = axisScale(dots.map((p) => p.y), { log: y.log, zero: y.zero, n: Math.max(3, Math.floor(h / 65)) });
    const left = Math.ceil(Math.max(...sy.ticks.map((t) => y.fmt(t).length)) * 7.1) + 10, top = 10, foot = 26, iw = w - left - 8, ih = h - top - foot;
    const X = (v: number) => left + 8 + placeOn(sx, v) * (iw - 16), Y = (v: number) => top + (1 - placeOn(sy, v)) * ih;
    const big = Math.max(...dots.map((p) => p.size ?? 0)), many = dots.length > 150, base = many ? 4.2 : dots.length > 60 ? 5 : 6;
    const R = (p: Dot) => (big > 0 ? Math.max(3, Math.sqrt((p.size ?? 0) / big) * (dots.length > 100 ? Math.min(20, w * 0.03) : Math.min(34, w * 0.045))) : base);
    const put = dots.map((p) => ({ p, x: X(p.x), y: Y(p.y), r: R(p) })).sort((a, b) => Number(!!a.p.strong) - Number(!!b.p.strong) || b.r - a.r);
    // the names: the ones the page asks for first, then those furthest from the crowd (the ends of the picture say the most)
    const cx = w / 2, cy = h / 2;
    const order = [...put].sort((a, b) => Number(!!b.p.strong) - Number(!!a.p.strong) || (big > 0 && !far ? b.r - a.r : Math.hypot((b.x - cx) / w, (b.y - cy) / h) - Math.hypot((a.x - cx) / w, (a.y - cy) / h)));
    const text = new Map(dots.map((p) => [p.id, p.short ?? p.id]));
    const near = (s: { x: number; y: number; end: boolean }) => !!corners && w > 480 && (s.y < top + 26 || s.y > h - foot - 26) && ([0, 1].some((i) => { const c = corners[(s.y < h / 2 ? 0 : 2) + i].length * 7.6 + 24; return i ? s.x > w - c - (s.end ? 0 : 60) : s.x < left + c + (s.end ? 60 : 0); }));    // a corner's own words keep their place
    const said = placeNames(order.map((q) => ({ id: q.p.id, x: q.x, y: q.y, r: q.r })), w, h - foot, { most: names, from: left, text: (id) => text.get(id) ?? id }).filter((s) => !near(s));
    // the marks along the foot: one that would touch the last one is left out
    let edge = -99;
    const across = sx.ticks.filter((t) => { const half = x.fmt(t).length * 3.6, c = X(t); if (c - half < edge + 10) return false; edge = c + half; return true; });
    return { across, sx, sy, left, top, foot, X, Y, put, said, text };
  }, [dots, x, y, w, h, names, far, corners]);
  const hit = d?.put.find((q) => q.p.id === on) ?? null;
  const more = (s: Scale) => s.over || s.under;
  return (
    <div className="viz-scatter" ref={box} data-testid={testId} data-n={dots.length}>
      {d && (
        <svg width={w} height={h} role="img" aria-label={`${label}: ${dots.length} drawn, ${x.label} across, ${y.label} up. The table below has the same figures.`} onPointerLeave={() => setOn(null)}>
          {d.sy.ticks.map((t) => <g key={`y${t}`}><line className={!d.sy.log && t === 0 && d.sy.min < 0 ? "viz-zero" : "viz-grid"} x1={d.left} x2={w} y1={d.Y(t)} y2={d.Y(t)} />
            <text x={d.left - 8} y={d.Y(t) + 4} textAnchor="end">{y.fmt(t)}</text></g>)}
          {!d.sx.log && d.sx.min < 0 && d.sx.max > 0 && <line className="viz-zero" x1={d.X(0)} x2={d.X(0)} y1={d.top} y2={h - d.foot} />}
          {d.across.map((t, i) => <text key={`x${t}`} x={d.X(t)} y={h - 5} textAnchor={i === 0 && d.X(t) < d.left + 24 ? "start" : i === d.across.length - 1 && d.X(t) > w - 30 ? "end" : "middle"}>{x.fmt(t)}</text>)}
          {y.mark && y.mark.value >= d.sy.min && y.mark.value <= d.sy.max && <g><line className="viz-mark" x1={d.left} x2={w} y1={d.Y(y.mark.value)} y2={d.Y(y.mark.value)} /><text className="viz-strong" x={w} y={d.Y(y.mark.value) - 6} textAnchor="end">{y.mark.label}</text></g>}
          {x.mark && x.mark.value >= d.sx.min && x.mark.value <= d.sx.max && <g><line className="viz-mark" x1={d.X(x.mark.value)} x2={d.X(x.mark.value)} y1={d.top} y2={h - d.foot} />
            <text className="viz-strong" x={d.X(x.mark.value) + 6} y={d.top + 10}>{x.mark.label}</text></g>}
          {d.put.map(({ p, x: px, y: py, r }) => (
            <circle key={p.id} className={`viz-pt ${p.tone ?? "s1"}${p.strong ? " strong" : ""}${on === p.id ? " on" : ""}`} cx={px} cy={py} r={r} data-id={p.id}
              onPointerEnter={(e) => { if (e.pointerType === "mouse") setOn(p.id); }}
              onClick={() => { if (on === p.id && p.href) nav(p.href); else setOn(p.id); }} />))}
          {corners && w > 480 && corners.map((c, i) => <text key={c} className={`viz-corner c${i}`} x={i % 2 ? w - 6 : d.left + 10} y={i < 2 ? d.top + 14 : h - d.foot - 10} textAnchor={i % 2 ? "end" : "start"}>{c}</text>)}
          {d.said.map((s) => <text key={s.id} className="viz-name" x={s.x} y={s.y} textAnchor={s.end ? "end" : "start"}>{d.text.get(s.id)}</text>)}
        </svg>
      )}
      {d && hit && (
        <div className="viz-tip" style={beside(hit, w, h)}>
          <b>{hit.p.name}</b>{hit.p.facts.map((f) => <span key={f.k}>{f.k} <strong>{f.v}</strong></span>)}
        </div>)}
      {d && (more(d.sx) || more(d.sy)) && <span className="sr-only">A circle at the picture's edge goes past its scale.</span>}
    </div>
  );
}
