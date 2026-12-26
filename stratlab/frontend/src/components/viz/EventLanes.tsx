import { useMemo, useState, type PointerEvent, type ReactNode } from "react";
import { dayAt, stackUp, type Lane, type YearEvent } from "../../lib/filingsYear";
import { dayTicks } from "../../lib/vizMarks";
import { useSize } from "./useSize";
import "./lanes.css";

const NARROW = 620, LANE = 27, LANE_TALL = 42, R = 4;

/** What happened over a stretch of days, a row of marks for each kind, under the line they may have moved: a dot is one thing, on its day, and dots of one day stand on each other.
 * Things that happened to the line itself (a holder bought or sold) sit on it. A dot under the pointer, or pressed, says itself; a press keeps it open with its link. The rows' names
 * stand beside them, on a phone over them. */
export function EventLanes({ days, line, trades, lanes, label, facts, tip, link, testId = "event-lanes" }: { /** every calendar day drawn */ days: string[]; line: { day: string; v: number }[] | null; trades: YearEvent[]; lanes: Lane[]; label: string;
  /** what is said beside the line: its name, its highest and lowest */ facts: string[]; tip: (e: YearEvent) => ReactNode; link: (e: YearEvent) => ReactNode; testId?: string }) {
  const [box, { w }] = useSize<HTMLDivElement>(), [on, setOn] = useState<{ e: YearEvent; x: number; y: number; kept: boolean } | null>(null);
  const narrow = w > 0 && w < NARROW, side = narrow ? 0 : 214, lane = narrow ? LANE_TALL : LANE, priced = !!line && line.length > 1, high = priced ? (narrow ? 118 : 132) : 8, head = priced && narrow ? 20 : 0, H = head + high + lanes.length * lane + 30;
  const d = useMemo(() => {
    if (w < 120) return null;
    const W = w - side - 8, X = (day: string) => side + 4 + (dayAt(days, day) + 0.5) / days.length * W;
    const vs = (line ?? []).map((p) => p.v), a = Math.min(...vs), b = Math.max(...vs), Y = (v: number) => head + 14 + (1 - (v - a) / (b - a || 1)) * (high - 30);
    const pts = (line ?? []).map((p) => ({ ...p, x: X(p.day), y: Y(p.v) }));
    const near = (day: string) => pts.reduce<(typeof pts)[number] | null>((m, p) => (!m || Math.abs(dayAt(days, p.day) - dayAt(days, day)) < Math.abs(dayAt(days, m.day) - dayAt(days, day)) ? p : m), null);
    const marks = trades.map((e) => { const p = near(e.day); return { e, x: X(e.day), y: p ? p.y : head + high - 12 }; });
    const rows = lanes.map((l, i) => {
      const base = head + high + i * lane + (narrow ? lane - 13 : lane / 2 + 3), xs = l.events.map((e) => X(e.day)), up = stackUp(xs, R * 2);
      return { l, base, dots: l.events.map((e, k) => ({ e, x: xs[k], y: base - up[k] * (narrow ? 5 : 4) })) };
    });
    return { path: pts.map((p, i) => `${i ? "L" : "M"}${p.x.toFixed(1)} ${p.y.toFixed(1)}`).join(""), marks, rows, ticks: dayTicks(days, W, narrow ? 58 : 74).map((t) => ({ ...t, x: t.x + side + 4 })) };
  }, [w, days, line, trades, lanes, side, head, high, lane, narrow]);
  const all = d ? [...d.marks, ...d.rows.flatMap((r) => r.dots)] : [];
  /** the mark nearest the pointer, a finger's width away at most */
  const find = (e: PointerEvent) => { const r = e.currentTarget.getBoundingClientRect(), x = e.clientX - r.left, y = e.clientY - r.top; let best = null as (typeof all)[number] | null, far = e.pointerType === "touch" ? 22 : 11; for (const m of all) { const q = Math.hypot(m.x - x, m.y - y); if (q < far) { far = q; best = m; } } return best; };
  const move = (e: PointerEvent) => { if (on?.kept) return; const m = find(e); setOn(m ? { ...m, kept: false } : null); };
  const dot = (m: { e: YearEvent; x: number; y: number }, big?: boolean) => <circle key={m.e.id} cx={m.x} cy={m.y} r={big ? 5.5 : R} data-tone={m.e.tone} data-on={on?.e.id === m.e.id ? "" : undefined} />;
  return (
    <div className="viz-lanes" ref={box} style={{ height: H }} data-testid={testId} data-n={all.length}>
      {d && (
        <svg width={w} height={H} role="img" aria-label={label} onPointerMove={move} onPointerLeave={() => !on?.kept && setOn(null)} onPointerDown={(e) => { const m = find(e); setOn(m ? { ...m, kept: true } : null); }}>
          {priced && <>
            {facts.map((f, i) => (narrow ? null : <text key={f} className={i ? undefined : "n"} x="0" y={head + 22 + i * 19}>{f}</text>))}
            {narrow && <text className="n" x="0" y="13">{facts[0]}<tspan className="s" dx="8">{facts.slice(1).join(", ").replace(/ close/g, "")}</tspan></text>}
            <path d={d.path} />
          </>}
          {d.rows.map(({ l, base, dots }) => (
            <g key={l.id}>
              <text className="n" x="0" y={narrow ? base - 15 : base + 4}>{l.name}</text><text x={narrow ? w - 2 : side - 14} y={narrow ? base - 15 : base + 4} textAnchor="end">{l.events.length}</text>
              <line x1="0" x2={w} y1={base + (narrow ? 11 : lane / 2 - 3)} y2={base + (narrow ? 11 : lane / 2 - 3)} />
              {dots.map((m) => dot(m))}
            </g>))}
          {d.marks.map((m) => dot(m, true))}
          {d.ticks.map((t) => <text key={t.i} x={t.x} y={H - 6} textAnchor="middle">{t.t}</text>)}
        </svg>)}
      {on && <div className="viz-tip" role="status" data-kept={on.kept ? "" : undefined} style={{ ...(on.x > w / 2 ? { right: Math.max(0, w - on.x - (narrow ? 60 : -10)) } : { left: Math.max(0, on.x - (narrow ? 60 : -10)) }), top: on.y + 12 }}>{tip(on.e)}{on.kept && link(on.e)}</div>}
    </div>
  );
}
