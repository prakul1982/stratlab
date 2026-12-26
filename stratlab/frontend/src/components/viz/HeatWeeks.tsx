import { useEffect, useRef, useState, type CSSProperties, type KeyboardEvent } from "react";
import type { SpreadTone } from "./Spread";
import "./heatWeeks.css";

export interface HeatCol { id: string; /** under the column */ name: string; /** the days it stands for */ full: string; n: number; facts: string }
export interface HeatRow { id: string; name: string; tone: SpreadTone; n: number; facts: string; cells: { n: number; /** 0 to 1 */ shade: number; facts: string }[] }
export interface HeatAt { row: string; col: string }

const said = (n: number) => n.toLocaleString("en-IN");
/** How many of each thing there were in each week (web246, Filings and red flags): a row a kind, a column a week, the busier the deeper; the whole of each week as a bar over its column and
 * the whole of each kind at the end of its row. It is a table: a screen reader reads it as one. A press on a square chooses it; the arrow keys walk from square to square. */
export function HeatWeeks({ cols, rows, at, onAt, all, label, testId = "heat-weeks" }: { cols: HeatCol[]; rows: HeatRow[]; at: HeatAt | null; onAt: (at: HeatAt | null) => void; /** the bars' row */ all: string; label: string; testId?: string }) {
  const box = useRef<HTMLDivElement>(null), [stop, setStop] = useState<[number, number]>([0, cols.length - 1]);
  // the newest weeks are in view when there are more than the screen holds
  useEffect(() => { const b = box.current; if (b) b.scrollLeft = b.scrollWidth; }, [cols.length, cols[0]?.id]);
  const top = Math.max(1, ...cols.map((c) => c.n)), every = Math.max(1, Math.ceil(cols.length / 7));
  const walk = (e: KeyboardEvent<HTMLTableElement>) => {
    const step = ({ ArrowLeft: [0, -1], ArrowRight: [0, 1], ArrowUp: [-1, 0], ArrowDown: [1, 0] } as Record<string, [number, number]>)[e.key], b = (e.target as Element).closest<HTMLElement>("button[data-r]");
    if (!step || !b) return;
    e.preventDefault();
    // the next square that way with something in it
    let r = Number(b.dataset.r) + step[0], c = Number(b.dataset.c) + step[1];
    while (rows[r]?.cells[c] && !rows[r].cells[c].n) { r += step[0]; c += step[1]; }
    if (!rows[r]?.cells[c]) return;
    setStop([r, c]);
    box.current?.querySelector<HTMLElement>(`button[data-r="${r}"][data-c="${c}"]`)?.focus();
  };
  // one stop for the Tab key: the square last on, else the newest of the first row that has one
  const [r0, c0] = rows[stop[0]]?.cells[stop[1]]?.n ? stop : (() => { const r = Math.max(0, rows.findIndex((x) => x.cells.some((c) => c.n))); return [r, rows[r]?.cells.reduce((a, c, i) => (c.n ? i : a), 0) ?? 0]; })();
  return (
    <div className="viz-heatw" ref={box} data-testid={testId} style={{ "--n": cols.length } as CSSProperties}>
      <table aria-label={label} onKeyDown={walk}>
        <thead><tr>
          <th scope="col"><div><span>{all}</span></div></th>
          {cols.map((c) => <th key={c.id} scope="col" title={`${c.full}\n${c.facts}`}><div><span className="sr-only">{c.full}: </span><b>{said(c.n)}</b><i aria-hidden="true" style={{ height: `${(c.n / top) * 48}px` }} /></div></th>)}
          <th scope="col"><span className="sr-only">In all</span></th>
        </tr></thead>
        <tbody>
          {rows.map((r, ri) => (
            <tr key={r.id} data-tone={r.tone} data-id={r.id}>
              <th scope="row" title={r.facts}><i aria-hidden="true" /><span>{r.name}</span></th>
              {r.cells.map((c, ci) => {
                const on = at?.row === r.id && at.col === cols[ci].id;
                return <td key={cols[ci].id}>{c.n > 0
                  ? <button type="button" data-r={ri} data-c={ci} tabIndex={ri === r0 && ci === c0 ? 0 : -1} aria-pressed={on} title={`${r.name}, ${cols[ci].full}\n${c.facts}`} style={{ "--h": `${Math.round(14 + c.shade * 48)}%` } as CSSProperties}
                      onFocus={() => setStop([ri, ci])} onClick={() => onAt(on ? null : { row: r.id, col: cols[ci].id })}>{said(c.n)}</button>
                  : <span data-r={ri} data-c={ci}><span className="sr-only">0</span></span>}</td>;
              })}
              <td title={r.facts}><b>{said(r.n)}</b></td>
            </tr>))}
        </tbody>
        <tfoot aria-hidden="true"><tr><td />{cols.map((c, i) => <td key={c.id}>{(cols.length - 1 - i) % every === 0 && <span data-spare={(cols.length - 1 - i) / every % 2 ? "" : undefined}>{c.name}</span>}</td>)}<td /></tr></tfoot>
      </table>
    </div>
  );
}
