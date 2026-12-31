import { useState, type CSSProperties, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { bizChange, bizValueOne, periodName } from "../../lib/biz";
import { slots, type Slot, type UpdateRow } from "../../lib/updatesView";
import { evenRows, Tag } from "../kit/blocks";
import "./updatesPicture.css";

const tracks = (n: number) => ({ "--t": n } as CSSProperties), wide = (n: number) => ({ "--s": n } as CSSProperties);

const span = (r: UpdateRow) => r.span ?? "month";
/** The business updates page's picture: a small chart for each company, a bar a month or quarter it filed, the one shown in colour and the same one a year earlier in
 * light grey; a gap is a month with no figure on file. A month none of them has a figure for takes no room before the first bar and a sliver after it (31 Dec: two bars stood
 * a year of empty months apart), and up to four bars say their month and figure under them. `together`: what the companies come to added up, in the last tile. */
export function UpdatesPicture({ rows, months, old, together }: { rows: UpdateRow[]; months: number; /** a company whose latest figure is behind the others', in words */ old: (r: UpdateRow) => string | null; together?: ReactNode }) {
  const all = rows.map((r) => slots(r, months)), filed = new Set(all.flatMap((b) => b.filter((x) => x.value != null).map((x) => x.period)));
  const g = evenRows(rows.length + (together ? 1 : 0), 4);
  return (
    <ul className="upd-grid" data-testid="updates-picture" data-n={rows.length} style={tracks(g.tracks)}>
      {rows.map((r, i) => <Tile key={r.symbol} r={r} bars={all[i]} filed={filed} old={old(r)} at={g.span[i]} />)}
      {together && <li className="upd-all" style={wide(g.span[rows.length])}>{together}</li>}
    </ul>
  );
}

function Tile({ r, bars, filed, old, at }: { r: UpdateRow; bars: Slot[]; /** the periods any of the companies has a figure for */ filed: Set<string>; old: string | null; at: number }) {
  const top = Math.max(...bars.map((b) => b.value ?? 0), 0), first = bars.findIndex((b) => filed.has(b.period)), few = bars.filter((b) => filed.has(b.period)).length <= 4;
  const [on, setOn] = useState<number | null>(null);
  const hit = on == null ? null : bars[on], tone = r.change_year == null || r.change_year === 0 ? "flat" : r.change_year > 0 ? "up" : "down";
  const pointAt = (x: number, box: HTMLElement) => { const i = [...box.children].findIndex((c) => { const q = c.getBoundingClientRect(); return q.width > 0 && x >= q.left - 1 && x <= q.right + 1; }); setOn(i >= 0 ? i : null); };
  return (
    <li data-company={r.symbol} data-tone={tone} style={wide(at)}>
      <div className="upd-top"><Link to={`/research/IN/${encodeURIComponent(r.symbol)}#business-updates`}>{r.name}</Link>{old ? <Tag>{old}</Tag> : <b title="Against the same period a year earlier">{bizChange(r.change_year, r.unit)}</b>}</div>
      <p title={r.metric ?? undefined}>{hit ? <>{periodName(hit.period, span(r))}: {hit.value == null ? "no figure on file" : bizValueOne(hit.value, r.unit)}</> : few && r.metric && !old ? r.metric : <>{bizValueOne(r.value, r.unit)} in {periodName(r.period!, span(r))}{old && r.change_year != null ? `, ${bizChange(r.change_year, r.unit)} on the year` : ""}</>}</p>
      <div className="upd-bars" data-few={few ? "" : undefined} role="img" aria-label={`${r.name}, ${r.metric ?? "figure"}: ${bars.filter((b) => b.value != null).length} of the last ${bars.length} ${span(r) === "quarter" ? "quarters" : "months"} have a figure on file, ${bizValueOne(r.value, r.unit)} in ${periodName(r.period!, span(r))}`}
        onPointerMove={(e) => pointAt(e.clientX, e.currentTarget)} onPointerDown={(e) => pointAt(e.clientX, e.currentTarget)} onPointerLeave={(e) => { if (e.pointerType === "mouse") setOn(null); }}>
        {bars.map((b, i) => <span key={b.period} data-role={b.role || undefined} data-none={filed.has(b.period) ? undefined : i < first ? "before" : "between"} className={on === i ? "on" : undefined}>{b.value != null && top > 0 && <i style={{ height: `calc(var(--bar, 100%) * ${Math.max(0.03, Math.max(0, b.value) / top).toFixed(4)})` }} />}
          {few && filed.has(b.period) && <small>{periodName(b.period, span(r))}<b>{b.value == null ? "no figure" : bizValueOne(b.value, r.unit)}</b></small>}</span>)}
      </div>
    </li>
  );
}
