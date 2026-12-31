import { memo, useMemo, useRef, useState, type PointerEvent, type ReactNode } from "react";
import { useNavigate } from "react-router-dom";
import { useSize } from "./useSize";
import "./plot.css";

export type Tone = "up" | "down" | "flat" | "blue" | "orange" | "ink";
export interface Mark { id: string; x: number; y: number; r: number; tone: Tone; /** how strongly it is drawn, 0 to 1; "name": as a circle large enough for a name, so that one with its name is no other colour than one without */ o?: number | "name"; /** its page */ href?: string; /** a name inside it, when it fits */ text?: string }
export interface Drawn { marks: Mark[]; under?: ReactNode; over?: ReactNode }

/** The marks, drawn once: the pointer moving over them redraws only the ring round the one it is on. */
const Layer = memo(function Layer({ marks }: { marks: Mark[] }) {
  const at = (m: Mark) => Math.min(13, (2 * m.r - 7) / (m.text?.length || 1) / 0.64);          // a name under 12px is left to the circle's card
  return <>{marks.map((m) => (
    <g key={m.id} className={`viz-dotm ${m.tone}${m.o === "name" ? " named" : ""}`}>
      <circle cx={m.x} cy={m.y} r={m.r} fillOpacity={m.o === "name" ? undefined : m.o ?? 0.66} />
      {m.text && !m.text.includes("\n") && at(m) >= 12 && <text x={m.x} y={m.y + 4} textAnchor="middle" style={{ fontSize: at(m) }}>{m.text}</text>}
      {m.text?.includes("\n") && <text y={m.y - 4} textAnchor="middle" style={{ fontSize: 12 }}>{m.text.split("\n").map((l, i) => <tspan key={i} x={m.x} dy={i * 13}>{l}</tspan>)}</text>}
    </g>))}</>;
});
/** Whether a name fits inside a circle at a size that reads. */
export const nameFits = (text: string, r: number): boolean => r > 14 && (2 * r - 7) / text.length / 0.64 >= 12;
/** What a circle says inside: the symbol when it fits, else the first two words of the name on two lines, else nothing. */
export function circleName(symbol: string, name: string, r: number): string | undefined {
  if (nameFits(symbol, r)) return symbol;
  const w = name.replace(/\b(Ltd|Limited|Inc|Corp|Corporation|Company|Co)\b\.?/gi, "").trim().split(/\s+/).slice(0, 2);
  return w.length === 2 && r >= 20 && Math.max(w[0].length, w[1].length) * 7.3 <= 2 * r * 0.88 ? w.join("\n") : undefined;
}

/** A picture of many marks (Release 241): each company a circle. The box's height is the page's own (a class), so nothing under it moves while the figures
 * load. The nearest mark to the pointer says its full facts; a click opens its page, on a phone the first press shows the facts and the second opens it. */
export function Plot({ label, draw, tip, testId, className, reach = 7 }: { label: string; /** kept by the caller (useCallback): it redraws when this changes */ draw: ((w: number, h: number) => Drawn) | null;
  tip?: (id: string) => ReactNode; testId?: string; className?: string; /** how far off a mark still counts as on it, in px */ reach?: number }) {
  const [box, { w, h }] = useSize<HTMLDivElement>();
  const [on, setOn] = useState<string | null>(null);
  const press = useRef<{ touch: boolean; was: string | null }>({ touch: false, was: null });
  const nav = useNavigate();
  const d = useMemo(() => (draw && w > 60 && h > 30 ? draw(w, h) : null), [draw, w, h]);
  const hit = d?.marks.find((m) => m.id === on) ?? null;
  const near = (e: PointerEvent<SVGSVGElement>): Mark | null => {
    const b = e.currentTarget.getBoundingClientRect(), x = e.clientX - b.left, y = e.clientY - b.top;
    let best: Mark | null = null, far = reach;
    for (const m of d?.marks ?? []) { const q = Math.hypot(m.x - x, m.y - y) - m.r; if (q < far || (q < 0 && best && m.r < best.r)) { far = q; best = m; } }
    return best;
  };
  const said = hit && tip ? tip(hit.id) : null;
  const side = hit && (hit.x > w / 2 ? { right: Math.max(0, Math.min(w - 150, w - hit.x + hit.r + 9)) } : { left: Math.min(Math.max(0, w - 150), hit.x + hit.r + 9) });
  return (
    <div ref={box} className={`viz-plot${className ? ` ${className}` : ""}`} data-testid={testId}>
      {!d && <span className="viz-wait" role="img" aria-label={`Loading: ${label}`} />}
      {d && (
        <svg width={w} height={h} role="img" aria-label={label} data-n={d.marks.length} style={{ cursor: hit?.href ? "pointer" : undefined }}
          onPointerMove={(e) => setOn(near(e)?.id ?? null)} onPointerLeave={(e) => { if (e.pointerType === "mouse") setOn(null); }}
          onPointerDown={(e) => { const m = near(e); press.current = { touch: e.pointerType !== "mouse", was: on }; setOn(m?.id ?? null); }}
          onClick={() => { const p = press.current; if (hit?.href && (!p.touch || p.was === hit.id)) nav(hit.href); }}>
          {d.under}
          <Layer marks={d.marks} />
          {d.over}
          {hit && <circle className="viz-ring" cx={hit.x} cy={hit.y} r={hit.r + 1.5} />}
        </svg>
      )}
      {hit && said && side && <div className="viz-tip" role="status" data-testid="viz-tip" style={{ ...side, ...(hit.y > h / 2 ? { top: "auto", bottom: Math.max(0, h - hit.y - 24) } : { top: Math.max(0, hit.y - 24) }) }}>{said}</div>}
    </div>
  );
}

/** A mark's facts: its name, then each figure on a line of its own. */
export function Facts({ name, rows }: { name: ReactNode; rows: [string, ReactNode][] }) {
  return <><b>{name}</b><dl className="viz-facts">{rows.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl></>;
}
