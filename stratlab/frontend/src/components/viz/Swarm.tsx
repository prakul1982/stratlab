import { useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { pct } from "../../lib/format";
import { moveScale, packBubbles, type Bubble, type Scale } from "../../lib/viz";
import { useSize } from "./useSize";

const FOOT = 26, HEAD = 22;      // the axis under the circles, and the marked line's name over them

/** Every company as a circle: across by its move, as large as it is worth, green when it beat the marked line and red when it didn't. A press opens its page; the
 * card under the pointer says its name, move and worth. */
export function Swarm({ items, label, mark, worth, scale, say = (v) => pct(v), tick = (v) => pct(v, 0) }: { items: Bubble[]; label: string;
  /** the index the companies are held against */ mark?: { name: string; value: number } | null; /** its second line on the card */ worth: (b: Bubble) => string;
  /** how a value reads, and on the axis (a move in percent unless said) */ say?: (v: number) => string; tick?: (v: number) => string; scale?: Scale }) {
  const [box, { w, h }] = useSize<HTMLDivElement>();
  const [on, setOn] = useState<string | null>(null);
  const nav = useNavigate();
  const s = useMemo(() => scale ?? moveScale([...items.map((b) => b.value), ...(mark ? [mark.value] : [])]), [items, mark, scale]);
  const top = mark ? HEAD : 0;
  const put = useMemo(() => (w > 60 && h > 80 ? packBubbles(items, w, h - FOOT - top, { min: s.min, max: s.max, big: Math.min(h * 0.26, w * 0.16) }).map((p) => ({ ...p, y: p.y + top })) : []), [items, s, w, h, top]);
  const X = (v: number) => (Math.max(s.min, Math.min(s.max, v)) - s.min) / (s.max - s.min) * w;
  const hit = put.find((p) => p.id === on) ?? null;
  const base = mark?.value ?? 0, mx = mark ? X(mark.value) : 0;
  const beat = items.filter((b) => b.value > base).length;
  // the axis: every mark that has room beside the ends, which always stand
  const ends = (i: number) => i === 0 || i === s.ticks.length - 1;
  const said = (t: number, i: number) => `${tick(t)}${i === s.ticks.length - 1 && s.over ? " or more" : i === 0 && s.under ? " or less" : ""}`;
  const place = (t: number, i: number) => { const wide = said(t, i).length * 6.7; const x = Math.max(wide / 2, Math.min(w - wide / 2, X(t))); return { t, i, x, a: x - wide / 2 - 8, b: x + wide / 2 + 8 }; };
  const spots = s.ticks.map(place), first = spots[0], last = spots[spots.length - 1];
  const axis = spots.filter((p, k) => ends(p.i) || (p.a > first.b - 8 && p.b < last.a + 8 && (spots.length < 5 || p.b - p.a < w / spots.length || p.t === 0 || k % 2 === 0)));
  return (
    <div className="viz-swarm" ref={box} data-testid="swarm">
      {put.length > 0 && (
        <svg width={w} height={h} role="img" aria-label={`${label}: ${items.length} ${items.length === 1 ? "company" : "companies"}${mark ? `, ${beat} above ${mark.name}, ${say(mark.value)}` : ""}.`} onPointerLeave={() => setOn(null)}>
          {mark && <><line className="viz-mark" x1={mx} x2={mx} y1="0" y2={h - FOOT} />
            <text className="viz-strong" x={mx + (mx > w * 0.3 ? -8 : 8)} y="13" textAnchor={mx > w * 0.3 ? "end" : "start"}>{mark.name} {say(mark.value)}</text></>}
          {put.map((p) => {
            const fits = p.r > 17 && p.r * 2 - 8 > p.id.length * 7.2, two = fits && p.r > 28;
            const size = Math.min(p.r > 45 ? 17 : 13, (p.r * 2 - 8) / p.id.length / 0.66);
            return (
              <g key={p.id} className={`viz-bub ${p.tone ?? (p.value > base ? "up" : "down")}${on === p.id ? " on" : ""}`} onPointerEnter={() => setOn(p.id)} onPointerDown={() => setOn(p.id)}
                onClick={() => p.href && on === p.id && nav(p.href)}>
                <circle cx={p.x} cy={p.y} r={p.r} />
                {fits && <text x={p.x} y={p.y + (two ? -2 : 4)} textAnchor="middle" style={{ fontSize: size, fontWeight: 600 }}>{p.id}</text>}
                {two && <text x={p.x} y={p.y + 16} textAnchor="middle">{tick(p.value)}</text>}
              </g>
            );
          })}
          {axis.map((p) => <text key={p.t} x={p.x} y={h - 5} textAnchor="middle">{said(p.t, p.i)}</text>)}
        </svg>
      )}
      {hit && <div className="viz-tip" style={{ ...(hit.x > w / 2 ? { right: w - hit.x + hit.r * 0.7 + 8 } : { left: hit.x + hit.r * 0.7 + 8 }), top: Math.max(0, hit.y - 24) }}>
        <b>{hit.name}</b><span>{say(hit.value)}</span><span>{worth(hit)}</span></div>}
    </div>
  );
}
