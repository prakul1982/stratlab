import { DataTable, type Column } from "../../kit";
import { cellName, cellRef, cellText, rowCells, rowKey, tableColumns, type Block, type Row } from "../docspec";
import { Link } from "react-router-dom";
import { safeHref } from "../../../lib/format";

/** deep206web: a cell's source as a link where the server gave one ("linked where the exchange holds it" drew no link); a dash with a link
 *  (a page of a report) reads "Open ↗"; several sources (a check's filings) each its own link. */
function Linked({ text, url, r }: { text: string; url?: unknown; r?: string }) {
  const href = typeof url === "string" ? safeHref(url) : undefined;
  if (!href) return <span data-ref={r}>{text}</span>;
  // (a long quotation stays plain text, its link a mark after it, not a paragraph of link colour)
  if (text.length > 48) return <span data-ref={r}>{text} <a className="link" href={href} target="_blank" rel="noopener noreferrer" aria-label="Open the page it is on">↗</a></span>;
  return <a className="link" href={href} target="_blank" rel="noopener noreferrer" data-ref={r}>{text === "–" ? "Open" : text} ↗</a>;
}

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
      const o = typeof v === "object" && v !== null ? (v as { url?: unknown; sources?: { text: string; url?: string }[]; sources_label?: string }) : null;
      if (o && Array.isArray(o.sources)) return (
        <span className="te-withsrc"><span data-ref={cellRef(v)}>{cellText(v)}</span>
          <span className="te-src" aria-label={o.sources_label}>{o.sources.map((p, k) => <span key={k}>{k > 0 && " · "}<Linked text={p.text} url={p.url} /></span>)}</span></span>);
      if (o && o.url) return <Linked text={cellText(v)} url={o.url} r={cellRef(v)} />;
      return c.numeric ? <span className="te-num" data-ref={cellRef(v)}>{cellText(v)}</span> : <span data-ref={cellRef(v)}>{cellText(v)}</span>;
    },
  }));
  if (cols.length === 0) return null;
  const table = <DataTable label={block.title || "Table"} columns={cols} rows={rows} rowKey={rowKey} />;
  if (!lines?.length) return table;
  return <>{table}{lines.map((l, i) => <p key={i} className="k-note te-folded" data-testid="te-folded-rows">{l}</p>)}</>;
}
