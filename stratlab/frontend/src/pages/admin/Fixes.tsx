import { Link } from "react-router-dom";
import { Badge, DataTable, type Column } from "../../components/kit";
import { IST, fmtDateTime } from "../../lib/format";
import type { FixRow } from "./attention";
import { moved } from "./places";

/** An address the server wrote for the Admin, as the page it opens today. */
const today = (to: string) => { const [path, q] = to.split("?"); return moved(path, q && `?${q}`) ?? to; };

/** The self-healing's history: when, which check, what happened (the owner, 4 Nov). */
export const FIX_COLUMNS: Column<FixRow>[] = [
  { key: "at", header: "When", cell: (r) => (r.at ? fmtDateTime(r.at, { tz: IST, zone: true }) : "–") },
  { key: "name", header: "Check", rowHeader: true, cell: (r) => <Link className="link" to={today(r.to)}>{r.name}</Link> },
  { key: "what", header: "What happened", wrap: true, cell: (r) => (r.tone === "plain" ? r.what : <><Badge tone={r.tone}>{r.tone === "ok" ? "Fixed" : "Emailed you"}</Badge> {r.what}</>) },
];
export function FixesTable({ rows }: { rows: FixRow[] }) {
  return rows.length ? <DataTable label="Automatic fixes" rows={rows} rowKey={(r) => r.key} columns={FIX_COLUMNS} stack /> : <p className="k-small k-muted">Nothing needed fixing in the last 7 days.</p>;
}
