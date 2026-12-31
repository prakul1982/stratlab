import { useRef, useState, type PointerEvent, type ReactNode } from "react";
import { useNavigate } from "react-router-dom";
import { useSize } from "./useSize";
import type { SpreadTone } from "./Spread";
import "./spread.css";
import "./ruleGrid.css";

export interface GridCol { id: string; short: string; name: string; facts: ReactNode[]; href?: string; /** the lines it has a dot on, and each dot's colour */ on: Record<string, SpreadTone> }
export interface GridLine { id: string; name: string; count: number }
const SIDE = 226, LINE = 36, SLIM = 42, TOP = 92, WIDE = 110, NAMED = 15;

/** Which of several things each company has (Release 249): a line for each rule, a column for each company, a dot where the two meet, so a company with two or three stands
 * out. The columns share the whole width, however few they are (31 Dec: two companies left the right half empty), and a name stands level where its column is wide. More have their names slanted; hundreds become thin marks, and the pointer or a press says whose. A click opens the company (on a touch
 * screen, a second press). The list with every one is the page's table. */
export function RuleGrid({ lines, cols, label, testId = "rule-grid" }: { lines: GridLine[]; cols: GridCol[]; label: string; testId?: string }) {
  const [box, { w }] = useSize<HTMLDivElement>(), [on, setOn] = useState<string | null>(null), was = useRef(false), touch = useRef(false), nav = useNavigate();
  const beside = w >= 620, left = beside ? SIDE : 0, level = cols.length > 0 && cols.length * WIDE <= w - left, step = cols.length ? (w - left - (level ? 0 : beside ? 26 : 34)) / cols.length : 0, named = step >= NAMED;
  const high = beside ? LINE : SLIM, top = level ? 34 : named || !w ? TOP : 30, deep = top + lines.length * high, dot = Math.min(10, step * 0.36), Y = (i: number) => top + i * high + (beside ? high / 2 : 29), X = (i: number) => left + (i + 0.5) * step;
  const hit = cols.findIndex((c) => c.id === on), c = cols[hit];
  const down = (id: string) => (e: PointerEvent) => { touch.current = e.pointerType !== "mouse"; was.current = !touch.current || on === id; setOn(id); };
  return (
    <div className="viz-spread viz-rulegrid" ref={box} data-testid={testId} data-n={cols.length} style={{ height: deep + 2 }} onPointerLeave={(e) => { if (e.pointerType === "mouse") setOn(null); }}>
      {w > 0 && (
        <svg width={w} height={deep + 2} role="img" aria-label={label}>
          {hit >= 0 && <rect className="rg-at" x={left + hit * step} y={top} width={Math.max(2, step)} height={deep - top} />}
          {lines.map((r, i) => (
            <g key={r.id}>
              {(!beside || level) && <line className="viz-spread-rule" x1={0} x2={w} y1={top + (i + 1) * high} y2={top + (i + 1) * high} />}
              <text className="viz-strong" x={0} y={beside ? Y(i) + 4 : top + i * high + 15}>{r.name}</text>
              <text className={r.count ? "rg-n" : undefined} x={beside ? left - 22 : w} y={beside ? Y(i) + 4 : top + i * high + 15} textAnchor="end">{r.count}</text>
              {dot >= 3.2 && cols.map((k, n) => !k.on[r.id] && <circle key={k.id} className="rg-none" cx={X(n)} cy={Y(i)} r={2} />)}
            </g>))}
          {level ? cols.map((k, i) => <text key={k.id} className="viz-strong" x={X(i)} y={top - 14} textAnchor="middle">{k.short}</text>)
            : named ? cols.map((k, i) => <text key={k.id} className={k.id === on ? "viz-strong" : undefined} transform={`translate(${X(i) + 1} ${top - 8}) rotate(-60)`}>{k.short}</text>)
            : <text x={left} y={top - 10}>{cols.length} companies, one mark each. {beside ? "Point at one for its name." : "Press one for its name."}</text>}
          {cols.map((k, i) => (
            <g key={k.id} data-id={k.id} onPointerEnter={(e) => { if (e.pointerType === "mouse") setOn(k.id); }} onPointerDown={down(k.id)} onClick={() => { if (k.href && was.current) nav(k.href); }}>
              <rect className="rg-touch" x={left + i * step} y={0} width={Math.max(1, step)} height={deep} />
              {lines.map((r, j) => k.on[r.id] && (dot >= 3.2 ? <circle key={r.id} data-tone={k.on[r.id]} cx={X(i)} cy={Y(j)} r={dot} />
                : <rect key={r.id} data-tone={k.on[r.id]} x={left + i * step} y={Y(j) - 8} width={Math.max(1.2, step * 0.72)} height={16} />))}
            </g>))}
        </svg>
      )}
      {c && (
        <div className="viz-tip" role="status" style={{ ...(X(hit) > w / 2 ? { right: Math.min(w - 170, w - X(hit) + 16) } : { left: Math.min(w - 170, X(hit) + 16) }), top: top + 6 }}>
          <b>{c.name}</b>{c.facts.map((f, i) => <span key={i}>{f}</span>)}{c.href && touch.current && <span className="viz-tip-go">Press it again for its page</span>}
        </div>
      )}
    </div>
  );
}
