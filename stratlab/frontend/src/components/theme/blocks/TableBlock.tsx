import { useLayoutEffect, useReducer, useRef, useState } from "react";
import { DataTable, usePhone, type Column } from "../../kit";
import { periodWindow } from "../../../lib/companyTables";
import { useRowPieces } from "../usePieces";
import { cellName, cellRef, cellText, rowCells, rowKey, tableColumns, type Block, type Row } from "../docspec";
import { Link } from "react-router-dom";
import { safeHref } from "../../../lib/format";
import "../../companyTables.css";

/** deep206web: a cell's source as a link where the server gave one ("linked where the exchange holds it" drew no link); a dash with a link
 *  (a page of a report) reads "Open ↗"; several sources (a check's filings) each its own link. */
function Linked({ text, url, r }: { text: string; url?: unknown; r?: string }) {
  const href = typeof url === "string" ? safeHref(url) : undefined;
  if (!href) return <span data-ref={r}>{text}</span>;
  // (a long quotation stays plain text, its link a mark after it, not a paragraph of link colour)
  if (text.length > 48) return <span data-ref={r}>{text} <a className="link" href={href} target="_blank" rel="noopener noreferrer" aria-label="Open the page it is on">↗</a></span>;
  return <a className="link" href={href} target="_blank" rel="noopener noreferrer" data-ref={r}>{text === "–" ? "Open" : text} ↗</a>;
}

const PERIOD = /^((Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) \d{4}|FY\d{2,4}|TTM)$/;

/** rel219 (Apple's twelve quarters at 1280: the newest three past the table's edge): a table of periods wider than its card shows as many as fit,
 *  the newest first, with Earlier and Later beside them (as the statements' own table does on a phone). On a phone the rows are cards. */
function PeriodTable({ label, cols, rows }: { label: string; cols: Column<Row>[]; rows: Row[] }) {
  const phone = usePhone();
  const box = useRef<HTMLDivElement>(null);
  const [per, setPer] = useState<number | null>(null);          // null: all of them, measured first
  const [back, setBack] = useState(0);
  const n = cols.length - 1;
  // a new width of the card starts over; a table that got wider by itself (its font arrived late) is measured again as it stands
  const [, again] = useReducer((x: number) => x + 1, 0);
  useLayoutEffect(() => {
    const el = box.current, table = el?.querySelector("table");
    if (!el || !table || phone) { setPer(null); return; }
    let w = 0;
    const fit = () => {
      const now = el.clientWidth;
      if (now && now !== w) { w = now; setPer(null); setBack(0); }
      again();
    };
    fit();
    const ro = new ResizeObserver(fit);
    ro.observe(el); ro.observe(table);
    return () => ro.disconnect();
  }, [phone, n]);
  useLayoutEffect(() => {
    const wrap = box.current?.querySelector<HTMLElement>(".k-tbl-wrap");
    if (!wrap || phone || !wrap.clientWidth || wrap.scrollWidth <= wrap.clientWidth + 1) return;
    const heads = Array.from(wrap.querySelectorAll<HTMLElement>("thead th")).map((h) => h.getBoundingClientRect().width);
    const each = Math.max(...heads.slice(1));
    const fits = Math.max(3, Math.min(n - 1, Math.floor((wrap.clientWidth - heads[0]) / each)));
    // (one fewer when the count it already has is still too wide; three is the least)
    setPer((p) => (p === null ? fits : Math.max(3, Math.min(p - 1, fits))));
  });
  const win = periodWindow(n, per ?? n, back);
  const seen = [cols[0], ...cols.slice(1 + win.from, 1 + win.to)];
  return (
    <div ref={box}>
      {per !== null && (
        <div className="k-row ct-window" data-testid="te-window">
          <button type="button" className="btn quiet sm" disabled={!win.earlier} onClick={() => setBack((b) => b + 1)}>← Earlier</button>
          <span className="k-small">{String(cols[1 + win.from].header)} to {String(cols[win.to].header)}</span>
          <button type="button" className="btn quiet sm" disabled={!win.later} onClick={() => setBack((b) => Math.max(0, b - 1))}>Later →</button>
        </div>
      )}
      <DataTable label={label} columns={seen} rows={rows} rowKey={rowKey} />
    </div>
  );
}

const NO_ROWS: Row[] = [];

/** A table from the block's display rows: the server's columns and strings, numeric columns right-aligned and never wrapped. A cell that
 *  names a company links to its page. */
export function TableBlock({ block, region, lines, name }: { block: Block; region?: string; lines?: string[]; name?: string }) {
  const rows = useRowPieces(block.rows ?? NO_ROWS);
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
  // (oldest to newest, as the statements run; a table the other way round shows its newest first already)
  const year = (c: Column<Row>) => Number(String(c.header).match(/\d{2,4}$/)?.[0] ?? 9999);
  const byPeriod = cols.length > 6 && cols.slice(1).every((c) => PERIOD.test(String(c.header))) && year(cols[1]) <= year(cols[cols.length - 1]);
  const table = byPeriod ? <PeriodTable label={name || block.title || "Table"} cols={cols} rows={rows} />
    : <DataTable label={name || block.title || "Table"} columns={cols} rows={rows} rowKey={rowKey} />;
  if (!lines?.length) return table;
  return <>{table}{lines.map((l, i) => <p key={i} className="k-note te-folded" data-testid="te-folded-rows">{l}</p>)}</>;
}
