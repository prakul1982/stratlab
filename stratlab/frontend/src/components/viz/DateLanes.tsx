import { useMemo, useState, type ReactNode } from "react";
import { LINE, placeMarks, type DateLane, type LaneMark } from "../../lib/foView";
import { dayTicks } from "../../lib/vizMarks";
import { useSize } from "./useSize";
import "./datelanes.css";

const MS = 86_400_000, at = (d: string) => Date.parse(`${d}T00:00:00Z`);

/** Dated things in rows, one row a kind: a mark on each day with the names of what it touches beside it, or how many there are where the names don't fit, and a line at today, so what
 * is still ahead is right of it. A mark under the pointer says what it is; a press keeps that open. The rows' names stand beside them, on a phone over them. */
export function DateLanes({ lanes, span, today, label, noun, tip, testId = "date-lanes" }: { lanes: DateLane[]; span: { from: string; to: string }; today: string; label: string; /** what a circle counts: "changes" */ noun: string; tip: (m: LaneMark, l: DateLane, kept: boolean) => ReactNode; testId?: string }) {
  const [box, { w }] = useSize<HTMLDivElement>(), [on, setOn] = useState<{ id: string; kept: boolean } | null>(null);
  const narrow = w > 0 && w < 620, side = narrow ? 0 : 150;
  const d = useMemo(() => {
    if (w < 120) return null;
    const n = Math.max(1, Math.round((at(span.to) - at(span.from)) / MS)), days = Array.from({ length: n + 1 }, (_, i) => new Date(at(span.from) + i * MS).toISOString().slice(0, 10)), W = w - side - 10;
    const X = (day: string) => side + 6 + (Math.round((at(day) - at(span.from)) / MS) + 0.5) / (n + 1) * W, most = Math.max(1, ...lanes.flatMap((l) => l.marks.map((m) => m.size)));
    let y = 26;
    const rows = lanes.map((l) => {
      const put = placeMarks(l.marks, X, w, { quiet: l.quiet, most, left: side }), deep = Math.max(1, ...put.map((p) => p.names.length)), big = Math.max(...put.map((p) => p.r), 6), head = narrow ? 22 : 0;
      const high = head + Math.max(narrow ? 26 : 34, deep * LINE + 18, big * 2 + 10), row = { l, y, high, base: y + head + (deep > 1 ? Math.max(17, big + 5) : (high - head) / 2), put };
      y += high; return row;
    });
    return { rows, H: y + 4, X, ticks: dayTicks(days, W, narrow ? 52 : 70).map((t) => ({ ...t, x: t.x + side + 6 })), now: today >= span.from && today <= span.to ? X(today) : null };
  }, [w, lanes, span.from, span.to, today, side, narrow]);
  const hit = on && d ? d.rows.flatMap((r) => r.l.marks.map((m, i) => ({ m, l: r.l, p: r.put[i], base: r.base }))).find((x) => x.m.id === on.id) ?? null : null;
  return (
    <div className="viz-dates" ref={box} style={{ height: d?.H ?? 320 }} data-testid={testId} data-n={lanes.reduce((n, l) => n + l.n, 0)}>
      {d && (
        <svg width={w} height={d.H} role="img" aria-label={label} onPointerLeave={() => !on?.kept && setOn(null)} onPointerDown={(e) => { if ((e.target as Element).tagName === "svg") setOn(null); }}>
          {d.ticks.filter((t) => d.now == null || Math.abs(t.x - d.now) > 44).map((t) => <g key={t.i}><line className="g" x1={t.x} x2={t.x} y1="22" y2={d.H - 4} /><text x={t.x} y="12" textAnchor="middle">{t.t}</text></g>)}
          {d.rows.map(({ l, y, high, base }) => (
            <g key={l.id}><text className="n" x="0" y={narrow ? y + 15 : base + 4}>{l.name}</text><text x={narrow ? w - 2 : side - 14} y={narrow ? y + 15 : base + 4} textAnchor="end">{l.n}</text><line x1="0" x2={w} y1={y + high} y2={y + high} /></g>))}
          {d.now != null && <><line className="now" x1={d.now} x2={d.now} y1="20" y2={d.H - 4} /><text className="now" x={d.now} y="12" textAnchor="middle">Today</text></>}
          {d.rows.map(({ l, put, base }) => (
            <g key={l.id} data-lane={l.id}>{l.marks.map((m, i) => { const p = put[i], x = p.side === "left" ? p.x - p.r - 6 : p.x + p.r + 6; return (
              <g key={m.id} className="m" data-on={on?.id === m.id ? "" : undefined} data-day={m.day} onPointerEnter={(e) => { if (e.pointerType === "mouse" && !on?.kept) setOn({ id: m.id, kept: false }); }} onClick={() => setOn(on?.id === m.id && on.kept ? null : { id: m.id, kept: true })}>
                <circle className="hit" cx={p.x} cy={base} r={Math.max(12, p.r + 4)} /><circle cx={p.x} cy={base} r={p.r} data-tone={m.tone} />
                {p.names.map((n, k) => <text key={n} className="s" x={x} y={base + 4 + k * LINE} textAnchor={p.side === "left" ? "end" : "start"}>{n}</text>)}
              </g>); })}
              {put.map((p) => p.count > 0 && <text key={p.x} className="c" x={p.x} y={base + 4} textAnchor="middle">{p.count}</text>)}</g>))}
        </svg>)}
      {hit && on && <div className="viz-tip" role="status" data-kept={on.kept ? "" : undefined} style={{ ...(hit.p.x > w / 2 ? { right: Math.max(0, Math.min(w - 250, w - hit.p.x - 20)) } : { left: Math.max(0, Math.min(w - 250, hit.p.x - 20)) }), top: hit.base + hit.p.r + 8 }}>{tip(hit.m, hit.l, on.kept)}</div>}
      {d && <p className="sr-only">{lanes.map((l) => `${l.name}: ${l.n} ${noun}`).join(". ")}.</p>}
    </div>
  );
}
