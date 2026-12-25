import { useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { pct } from "../../lib/format";
import { moveScale, packBubbles, type Bubble } from "../../lib/viz";
import { useSize } from "./useSize";

const FOOT = 26;

/** Every company as a circle: across by its move, as large as it is worth, green when it beat the marked line and red when it didn't. A press opens its page; the
 * card under the pointer says its name, move and worth. */
export function Swarm({ items, label, mark, worth, scale }: { items: Bubble[]; label: string;
  /** the index the companies are held against */ mark?: { name: string; value: number } | null; worth: (b: Bubble) => string;
  scale?: { min: number; max: number; ticks: number[]; over: boolean; under: boolean } }) {
  const [box, { w, h }] = useSize<HTMLDivElement>();
  const [on, setOn] = useState<string | null>(null);
  const nav = useNavigate();
  const s = useMemo(() => scale ?? moveScale([...items.map((b) => b.value), ...(mark ? [mark.value] : [])]), [items, mark, scale]);
  const put = useMemo(() => (w > 60 && h > 80 ? packBubbles(items, w, h - FOOT, { min: s.min, max: s.max, big: Math.min(h * 0.26, w * 0.16) }) : []), [items, s, w, h]);
  const X = (v: number) => (Math.max(s.min, Math.min(s.max, v)) - s.min) / (s.max - s.min) * w;
  const hit = put.find((p) => p.id === on) ?? null;
  const base = mark?.value ?? 0, mx = mark ? X(mark.value) : 0;
  const beat = items.filter((b) => b.value > base).length;
  return (
    <div className="viz-swarm" ref={box} data-testid="swarm">
      {put.length > 0 && (
        <svg width={w} height={h} role="img" aria-label={`${label}: ${items.length} companies${mark ? `, ${beat} above the ${mark.name}'s ${pct(mark.value)}` : ""}.`} onPointerLeave={() => setOn(null)}>
          {mark && <><line className="viz-mark" x1={mx} x2={mx} y1="0" y2={h - FOOT} />
            <text className="viz-strong" x={mx + (mx > w * 0.3 ? -8 : 8)} y="13" textAnchor={mx > w * 0.3 ? "end" : "start"}>{mark.name} {pct(mark.value)}</text></>}
          {put.map((p) => {
            const fits = p.r > 17 && p.r * 2 - 8 > p.id.length * 7.2, two = fits && p.r > 28;
            const size = Math.min(p.r > 45 ? 17 : 13, (p.r * 2 - 8) / p.id.length / 0.66);
            return (
              <g key={p.id} className={`viz-bub ${p.tone ?? (p.value > base ? "up" : "down")}${on === p.id ? " on" : ""}`} onPointerEnter={() => setOn(p.id)} onPointerDown={() => setOn(p.id)}
                onClick={() => p.href && on === p.id && nav(p.href)}>
                <circle cx={p.x} cy={p.y} r={p.r} />
                {fits && <text x={p.x} y={p.y + (two ? -2 : 4)} textAnchor="middle" style={{ fontSize: size, fontWeight: 600 }}>{p.id}</text>}
                {two && <text x={p.x} y={p.y + 16} textAnchor="middle">{pct(p.value, 0)}</text>}
              </g>
            );
          })}
          {s.ticks.map((t, i) => <text key={t} x={i === 0 ? Math.max(X(t), 18) : i === s.ticks.length - 1 && s.over ? w : Math.min(X(t), w - 20)} y={h - 5} textAnchor={i === s.ticks.length - 1 && s.over ? "end" : "middle"}>
            {pct(t, 0)}{(i === s.ticks.length - 1 && s.over) ? " or more" : ""}</text>)}
        </svg>
      )}
      {hit && <div className="viz-tip" style={{ ...(hit.x > w / 2 ? { right: w - hit.x + hit.r * 0.7 + 8 } : { left: hit.x + hit.r * 0.7 + 8 }), top: Math.max(0, hit.y - 24) }}>
        <b>{hit.name}</b><span>{pct(hit.value)}</span><span>{worth(hit)}</span></div>}
    </div>
  );
}
