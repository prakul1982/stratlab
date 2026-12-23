import { DataTable, type Column } from "../../kit";
import { cellName, cellRef, cellText, rowCells, rowKey, tableColumns, type Block, type Row } from "../docspec";
import { Link } from "react-router-dom";

/** A table from the block's display rows: the server's columns and strings, numeric columns right-aligned and never wrapped. A cell that
 *  names a company links to its page. */
export function TableBlock({ block, region, lines }: { block: Block; region?: string; lines?: string[] }) {
  const rows = block.rows ?? [];
  const cols: Column<Row>[] = tableColumns(block).map((c, i) => ({
    key: c.id, header: c.label ?? c.id, numeric: !!c.numeric, rowHeader: i === 0, wrap: !c.numeric,
    sortValue: (r: Row) => { const v = rowCells(r)[c.id]; const raw = typeof v === "object" && v !== null && "value" in v ? (v as { value?: unknown }).value : v;
      return typeof raw === "number" ? raw : cellText(v); },
    cell: (r: Row) => {
      const v = rowCells(r)[c.id];
      const name = cellName(v);
      if (name && region) return <Link className="link" to={`/research/${region}/${encodeURIComponent(name)}`}><b>{cellText(v)}</b></Link>;
      return c.numeric ? <span className="te-num" data-ref={cellRef(v)}>{cellText(v)}</span> : <span data-ref={cellRef(v)}>{cellText(v)}</span>;
    },
  }));
  if (cols.length === 0) return null;
  const table = <DataTable label={block.title || "Table"} columns={cols} rows={rows} rowKey={rowKey} />;
  if (!lines?.length) return table;
  return <>{table}{lines.map((l, i) => <p key={i} className="k-note te-folded" data-testid="te-folded-rows">{l}</p>)}</>;
}
