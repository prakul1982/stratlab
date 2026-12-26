import { useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { bizChange, bizValueOne, periodName } from "../../lib/biz";
import { slots, type UpdateRow } from "../../lib/updatesView";
import "./updatesPicture.css";

const span = (r: UpdateRow) => r.span ?? "month";
/** The business updates page's picture: a small chart for each company, a bar a month or quarter it filed, the one shown in colour and the same one a year earlier in
 * light grey; a gap is a month with no figure on file. `together`: what the companies come to added up, in the last tile. */
export function UpdatesPicture({ rows, months, old, together }: { rows: UpdateRow[]; months: number; /** a company whose latest figure is behind the others', in words */ old: (r: UpdateRow) => string | null; together?: ReactNode }) {
  return (
    <ul className="upd-grid" data-testid="updates-picture" data-n={rows.length}>
      {rows.map((r) => <Tile key={r.symbol} r={r} months={months} old={old(r)} />)}
      {together && <li className="upd-all">{together}</li>}
    </ul>
  );
}

function Tile({ r, months, old }: { r: UpdateRow; months: number; old: string | null }) {
  const bars = slots(r, months), top = Math.max(...bars.map((b) => b.value ?? 0), 0);
  const [on, setOn] = useState<number | null>(null);
  const hit = on == null ? null : bars[on], tone = r.change_year == null || r.change_year === 0 ? "flat" : r.change_year > 0 ? "up" : "down";
  const pointAt = (x: number, box: DOMRect) => { const i = Math.floor(((x - box.left) / box.width) * bars.length); setOn(i >= 0 && i < bars.length ? i : null); };
  return (
    <li data-company={r.symbol} data-tone={tone}>
      <div className="upd-top"><Link to={`/research/IN/${encodeURIComponent(r.symbol)}#business-updates`}>{r.name}</Link><b title="Against the same period a year earlier">{bizChange(r.change_year, r.unit)}</b></div>
      <p title={r.metric ?? undefined}>{hit ? <>{periodName(hit.period, span(r))}: {hit.value == null ? "no figure on file" : bizValueOne(hit.value, r.unit)}</> : <>{bizValueOne(r.value, r.unit)} in {periodName(r.period!, span(r))}{old ? `, ${old}` : ""}</>}</p>
      <div className="upd-bars" role="img" aria-label={`${r.name}, ${r.metric ?? "figure"}: ${bars.filter((b) => b.value != null).length} of the last ${bars.length} ${span(r) === "quarter" ? "quarters" : "months"} have a figure on file, ${bizValueOne(r.value, r.unit)} in ${periodName(r.period!, span(r))}`}
        onPointerMove={(e) => pointAt(e.clientX, e.currentTarget.getBoundingClientRect())} onPointerDown={(e) => pointAt(e.clientX, e.currentTarget.getBoundingClientRect())} onPointerLeave={(e) => { if (e.pointerType === "mouse") setOn(null); }}>
        {bars.map((b, i) => <span key={b.period} data-role={b.role || undefined} className={on === i ? "on" : undefined}>{b.value != null && top > 0 && <i style={{ height: `${Math.max(3, (Math.max(0, b.value) / top) * 100)}%` }} />}</span>)}
      </div>
    </li>
  );
}
