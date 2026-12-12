import { DataTable, type Column } from "../../kit";
import { cellRef, cellText, tableColumns, type Block, type Row } from "../docspec";
import { Link } from "react-router-dom";

/** A table from the block's display rows: the server's columns and strings, numeric columns right-aligned and never wrapped. A cell that
 *  names a company links to its page. */
export function TableBlock({ block, region }: { block: Block; region?: string }) {
  const rows = block.rows ?? [];
  const cols: Column<Row>[] = tableColumns(block).map((c, i) => ({
    key: c.id, header: c.label ?? c.id, numeric: !!c.numeric, rowHeader: i === 0, wrap: !c.numeric,
    sortValue: (r: Row) => { const v = r[c.id]; const raw = typeof v === "object" && v !== null && "value" in v ? (v as { value?: unknown }).value : v;
      return typeof raw === "number" ? raw : cellText(v); },
    cell: (r: Row) => {
      const v = r[c.id];
      const name = typeof v === "object" && v !== null && "name" in v ? String((v as { name?: unknown }).name ?? "") : "";
      if (name && region) return <Link className="link" to={`/research/${region}/${encodeURIComponent(name)}`}><b>{cellText(v)}</b></Link>;
      return c.numeric ? <span className="te-num" data-ref={cellRef(v)}>{cellText(v)}</span> : <span data-ref={cellRef(v)}>{cellText(v)}</span>;
    },
  }));
  if (cols.length === 0) return null;
  return <DataTable label={block.title || "Table"} columns={cols} rows={rows} rowKey={(r, i) => String(r.symbol ?? i)} />;
}
