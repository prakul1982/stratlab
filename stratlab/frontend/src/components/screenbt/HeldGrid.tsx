import { useMemo, useState, type CSSProperties, type PointerEvent } from "react";
import { Link } from "react-router-dom";
import { fmtDate } from "../../lib/format";
import type { Region } from "../../lib/research";
import { gridMarks, heldRows, type BtResult } from "../../lib/screenBt";
import { useSize } from "../viz";

/* What the basket held, rebalance by rebalance (Release 241, picture 73): a company a row, held longest first, a rebalance a column; a filled box means it was held
 * after that rebalance. With more rebalances than the width has room for boxes, the boxes of one stay run together as a bar, and the grid scrolls inside itself. */
const ROW = 27, HEAD = 26;
const tall = (rows: number): CSSProperties => ({ height: rows * ROW });
const cols = (name: number, w: number): CSSProperties => ({ gridTemplateColumns: `${name}px ${w}px` });
const tipAt = (x: number, y: number, flip: boolean): CSSProperties => (flip ? { right: `calc(100% - ${x - 10}px)`, top: y } : { left: x + 10, top: y });

export function HeldGrid({ r, region }: { r: BtResult; region: Region }) {
  const [box, { w }] = useSize<HTMLDivElement>();
  const [at, setAt] = useState<{ row: number; i: number } | null>(null);
  const rows = useMemo(() => heldRows(r.holdings, r.names), [r]), n = r.holdings.length;
  const name = w && w < 560 ? 104 : 136, cell = Math.max(8, Math.floor((w - name - 2) / Math.max(1, n) * 100) / 100), wide = cell * n, boxes = cell >= 13;
  const marks = useMemo(() => gridMarks(r.holdings.map((h) => h.date), cell), [r, cell]);
  const gap = boxes ? Math.min(5, cell * 0.12) : 0;
  const path = (runs: [number, number][], y: number) => runs.flatMap(([a, b]) => (boxes ? Array.from({ length: b - a + 1 }, (_, k) => [a + k, a + k]) : [[a, b]]))
    .map(([a, b]) => `M${(a * cell + gap / 2).toFixed(1)},${y + 4}h${((b - a + 1) * cell - gap).toFixed(1)}v${ROW - 8}h${(-((b - a + 1) * cell - gap)).toFixed(1)}z`).join("");
  const move = (e: PointerEvent<SVGSVGElement>) => {
    const b = e.currentTarget.getBoundingClientRect();
    setAt({ row: Math.max(0, Math.min(rows.length - 1, Math.floor((e.clientY - b.top) / ROW))), i: Math.max(0, Math.min(n - 1, Math.floor((e.clientX - b.left) / cell))) });
  };
  const on = at && rows[at.row], day = at && r.holdings[at.i], share = at && on?.weights.get(at.i);
  return (
    <div className="held" ref={box} role="group" aria-label="What it held at each rebalance; it scrolls" tabIndex={0} data-testid="held-grid" data-rows={rows.length}>
      {w > 0 && (
        <div className="held-in" style={cols(name, wide)}>
          <span className="held-corner" />
          <svg className="held-dates" width={wide} height={HEAD} aria-hidden="true">{marks.map((m) => <text key={m.i} x={m.i * cell + (boxes ? cell / 2 : 0)} y={17} textAnchor={boxes && m.i ? "middle" : "start"} dx={boxes && !m.i ? -cell / 2 + 1 : 0}>{m.text}</text>)}</svg>
          <ul className="held-names">{rows.map((x, k) => <li key={x.symbol} data-on={at?.row === k ? "" : undefined}><Link to={`/research/${region}/${encodeURIComponent(x.symbol)}`} title={x.name}>{x.symbol}</Link></li>)}</ul>
          <div className="held-body" style={tall(rows.length)}>
            <svg width={wide} height={rows.length * ROW} role="img" onPointerMove={move} onPointerDown={move} onPointerLeave={() => setAt(null)}
              aria-label={`${rows.length} companies over ${n} rebalances. Held longest: ${rows.slice(0, 5).map((x) => `${x.name}, ${x.times} of ${n}`).join("; ")}.`}>
              {rows.map((x, k) => <g key={x.symbol}><rect className="held-track" x={0} y={k * ROW + 4} width={Math.max(0, wide - gap / 2)} height={ROW - 8} rx={2} /><path className="held-on" d={path(x.runs, k * ROW)} /></g>)}
              {boxes && Array.from({ length: n - 1 }, (_, k) => <rect key={k} className="held-gap" x={(k + 1) * cell - gap / 2} y={0} width={gap} height={rows.length * ROW} />)}
              {at && <rect className="held-at" x={at.i * cell + gap / 2} y={at.row * ROW + 2} width={cell - gap} height={ROW - 4} rx={2} />}
            </svg>
            {at && on && day && (
              <div className="viz-tip" style={tipAt(at.i * cell + cell / 2, Math.max(0, Math.min(rows.length * ROW - 92, at.row * ROW - 20)), at.i > n / 2)}>
                <b>{on.name}</b><span>{fmtDate(day.date)}</span>
                <span>{share != null ? <><strong>{share.toFixed(1)}%</strong> of the account</> : "Not held"}</span><span>Held after {on.times} of {n} rebalances</span>
              </div>)}
          </div>
        </div>)}
    </div>
  );
}
