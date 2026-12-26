import { useMemo } from "react";
import { dateSpots, onLine } from "../../lib/dateLine";
import { fmtDate } from "../../lib/format";
import { useSize } from "./useSize";
import "./dateline.css";

export interface DateDot { id: string; date: string; name: string; /** a colour's name: blue, orange, gold */ tone: string }

/** The dates ahead on one line, from today to the end of what is asked for: a dot a day, its date over or under it where the words have room, its name on hover. */
export function DateLine({ today, end, dots, label, testId }: { today: string; end: string; dots: DateDot[]; label: string; testId?: string }) {
  const [box, { w }] = useSize<HTMLDivElement>();
  const days = useMemo(() => { const by = new Map<string, DateDot[]>(); for (const d of [...dots].sort((a, b) => a.date.localeCompare(b.date))) by.set(d.date, [...(by.get(d.date) ?? []), d]); return [...by.values()]; }, [dots]);
  const spots = useMemo(() => (w < 80 ? [] : dateSpots([...(days[0]?.[0].date === today ? [] : [{ id: "today", at: onLine(today, today, end), label: "Today" }]),
    ...days.map((d) => ({ id: d[0].date, at: onLine(d[0].date, today, end), label: d[0].date === today ? "Today" : fmtDate(d[0].date, { year: false }) }))], w)), [days, today, end, w]);
  const at = new Map(days.map((d) => [d[0].date, d]));
  return (
    <div className="viz-dateline" ref={box} data-testid={testId}>
      {spots.length > 0 && <svg width={w} height={64} role="img" aria-label={`${label}: ${days.map((d) => `${fmtDate(d[0].date, { year: false })}, ${d.map((x) => x.name).join(" and ")}`).join("; ")}`}>
        <line x1="0" x2={w} y1="32" y2="32" />
        {spots.map((s) => { const d = at.get(s.id), half = s.label.length * 3.7;
          return (<g key={s.id} data-tone={d ? d[0].tone : "ink"}>
            <circle cx={s.x} cy="32" r="6"><title>{d ? d.map((x) => x.name).join(", ") : "Today"}</title></circle>
            {s.side && <text x={Math.max(half, Math.min(w - half, s.x))} y={s.side === "over" ? 14 : 58} textAnchor="middle">{s.label}</text>}
          </g>); })}
      </svg>}
    </div>
  );
}
