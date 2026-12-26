import { useMemo, useRef, useState, type PointerEvent, type ReactNode } from "react";
import { useNavigate } from "react-router-dom";
import { fitTicks, packRow, placeCalls, type Dot, type Tick } from "../../lib/spread";
import { useSize } from "./useSize";
import "./spread.css";

export type SpreadTone = "up" | "down" | "flat" | "blue" | "orange" | "gold" | "pink" | "sand";
export interface SpreadItem extends Dot {
  /** what a press or the pointer says: the name, then its figures, a line each */ name: string; facts: ReactNode[];
  tone: SpreadTone; /** the words inside the circle, when they fit */ short?: string; /** the words over a circle worth naming even when it is small */ call?: string;
  href?: string; row?: string;
}
export interface SpreadRow { id: string; name: string; note?: string; height: number }
const FOOT = 26, GUTTER = 132, HEAD = 40;

/** The words inside a circle and how large they can be; under 10.5 they aren't written. */
function inside(p: { short?: string; r: number }) {
  const words = p.short ?? "", one = words ? Math.min(13.5, (p.r * 2 - 7) / words.length / 0.6) : 0;
  // a name of two words too long for its circle goes on two lines
  const pair = one < 10.5 && p.r > 18 ? words.split(" ") : [], two = pair.length === 2 ? Math.min(13.5, (p.r * 1.8 - 6) / Math.max(...pair.map((w) => w.length)) / 0.6) : 0;
  return { words, one, pair, two, size: Math.max(one, two) };
}

/** Every company, fund or issue as one circle along a scale: the picture of a whole list at a glance. One row, or several (`rows`), each with its name at the
 * left (over it on a phone). The pointer or a press says a circle's figures; a click opens its page (on a touch screen, a second press). The list itself is
 * the page's table. */
export function Spread({ items, label, min, max, ticks, mark, rows, height = 210, big = 46, small = 4, testId = "spread" }: { items: SpreadItem[]; label: string; min: number; max: number; ticks: Tick[];
  /** a line the circles are held against */ mark?: { at: number; text?: string } | null; rows?: SpreadRow[]; height?: number; big?: number; small?: number; testId?: string }) {
  const [box, { w }] = useSize<HTMLDivElement>();
  const [on, setOn] = useState<string | null>(null);
  const was = useRef(false), touch = useRef(false);
  const nav = useNavigate();
  const beside = !!rows && w >= 620, left = beside ? GUTTER : 0, cw = Math.max(0, w - left);
  const lanes = useMemo(() => {
    let top = 0;
    return (rows ?? [{ id: "", name: "", height }]).map((r) => {
      const head = rows && !beside ? HEAD : 0, lane = { ...r, top: top + head, head: top };
      top += head + r.height;
      return lane;
    });
  }, [rows, beside, height]);
  const deep = lanes.length ? lanes[lanes.length - 1].top + lanes[lanes.length - 1].height : 0;
  const X = (v: number) => (Math.max(min, Math.min(max, v)) - min) / (max - min) * cw;
  const put = useMemo(() => (cw > 60 ? lanes.flatMap((r) => packRow(items.filter((d) => (rows ? d.row === r.id : true)), cw, r.height - 4, { min, max, big: Math.min(big, cw * 0.14), small })
    .map((p) => ({ ...p, x: p.x + left, y: p.y + r.top + 2 }))) : []), [items, lanes, rows, cw, left, min, max, big, small]);
  // a name beside a circle, unless the circle itself already carries it
  const calls = useMemo(() => placeCalls(put.map((p) => (p.call && p.call === p.short && inside(p).size >= 10.5 ? { ...p, call: undefined } : p)), w, deep), [put, w, deep]);
  const hit = put.find((p) => p.id === on) ?? null;
  const enter = (id: string) => (e: PointerEvent) => { if (e.pointerType === "mouse") setOn(id); };
  const down = (id: string) => (e: PointerEvent) => { touch.current = e.pointerType !== "mouse"; was.current = !touch.current || on === id; setOn(id); };
  return (
    <div className="viz-spread" ref={box} data-testid={testId} data-n={put.length} style={{ height: deep + FOOT }}
      onPointerDown={(e) => { if (e.target === e.currentTarget || (e.target as Element).tagName === "svg") setOn(null); }} onPointerLeave={(e) => { if (e.pointerType === "mouse") setOn(null); }}>
      {w > 0 && (
        <svg width={w} height={deep + FOOT} role="img" aria-label={label}>
          {mark && <line className="viz-spread-mark" x1={left + X(mark.at)} x2={left + X(mark.at)} y1={0} y2={deep} />}
          {mark?.text && <text className="viz-strong" x={left + X(mark.at) + (X(mark.at) > cw * 0.6 ? -8 : 8)} y={12} textAnchor={X(mark.at) > cw * 0.6 ? "end" : "start"}>{mark.text}</text>}
          {rows && lanes.map((r, i) => (
            <g key={r.id}>
              {i > 0 && <line className="viz-spread-rule" x1={0} x2={w} y1={r.head} y2={r.head} />}
              <text className="viz-strong" x={0} y={beside ? r.top + r.height / 2 - 2 : r.head + 18}>{r.name}</text>
              {r.note && <text x={0} y={beside ? r.top + r.height / 2 + 15 : r.head + 34}>{r.note}</text>}
            </g>))}
          <line className="viz-spread-rule" x1={left} x2={w} y1={deep} y2={deep} />
          {put.map((p) => {
            const { words, one, pair, two, size } = inside(p);
            return (
              <g key={p.id} data-id={p.id} data-tone={p.tone} className={on === p.id ? "on" : undefined} onPointerEnter={enter(p.id)} onPointerDown={down(p.id)}
                onClick={() => { if (p.href && was.current) nav(p.href); }}>
                <circle cx={p.x} cy={p.y} r={p.r} />
                {p.r < 9 && <circle className="viz-spread-touch" cx={p.x} cy={p.y} r={Math.min(9, p.r + 3)} />}
                {size >= 10.5 && (two > one ? pair : [words]).map((w, i, all) => (
                  <text key={i} className="in" x={p.x} y={p.y + size * (0.34 + (i - (all.length - 1) / 2) * 1.15)} textAnchor="middle" style={{ fontSize: size }}>{w}</text>))}
              </g>
            );
          })}
          {calls.map(({ item, x, y }) => <text key={`c-${item.id}`} className="viz-strong call" x={x} y={y} textAnchor="middle">{item.call}</text>)}
          {fitTicks(ticks, X, cw).map((t) => <text key={t.text} x={left + t.x} y={deep + 19} textAnchor={t.anchor}>{t.text}</text>)}
        </svg>
      )}
      {hit && (
        <div className="viz-tip" role="status" style={{ ...(hit.x > w / 2 ? { right: Math.min(w - 170, w - hit.x + hit.r * 0.7 + 8) } : { left: Math.min(w - 170, hit.x + hit.r * 0.7 + 8) }), top: Math.max(0, Math.min(deep - 60, hit.y - 24)) }}>
          <b>{hit.name}</b>{hit.facts.map((f, i) => <span key={i}>{f}</span>)}{hit.href && touch.current && <span className="viz-tip-go">Press it again for its page</span>}
        </div>
      )}
    </div>
  );
}
