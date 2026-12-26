import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../../lib/api";
import { useApp } from "../../lib/app";
import { IST, dateOnly, fmtDateTime } from "../../lib/format";
import { Card, CardHead, DataTable, FigureTable, Skeleton, type Column } from "../../components/kit";
import { Behind } from "../../components/viz";
import { IpoQueuePanel } from "./IpoQueuePanel";

type Pass = { at: string; rows: number; added: number; detailed: number; priced: number; pending_details: number; pending_prices: number; problems: string[] };
type History = { as_of: string | null; rows: number; segments: Record<string, number>; from: string | null; to: string | null; with_bids: number; with_trading: number; last_runs: Pass[]; running: boolean; error: string | null };
const PASSES: Column<Pass>[] = [
  { key: "at", header: "Read on", rowHeader: true, sortValue: (r) => r.at, cell: (r) => fmtDateTime(r.at, { tz: IST, zone: true }) }, { key: "r", header: "IPOs", numeric: true, cell: (r) => r.rows }, { key: "a", header: "New", numeric: true, cell: (r) => r.added },
  { key: "d", header: "Details read", numeric: true, cell: (r) => r.detailed }, { key: "p", header: "Prices read", numeric: true, cell: (r) => r.priced }, { key: "w", header: "Still waiting", numeric: true, cell: (r) => r.pending_details + r.pending_prices },
  { key: "x", header: "Problems", wrap: true, cell: (r) => (r.problems.length ? r.problems.join("; ") : "None") }];

/** Admin → Data → IPO documents: the queue of offer documents, and the two years of past IPOs kept for the IPO pages. */
export function IpoPage() {
  const { fail } = useApp();
  const [h, setH] = useState<History | null>(null);
  useEffect(() => { api<History>("/admin/ipos/history").then(setH).catch(fail); }, [fail]);
  return (
    <>
      <IpoQueuePanel />
      <Card label="Past IPOs">
        <CardHead title="Past IPOs kept" actions={<Link className="btn quiet sm" to="/admin/data/jobs?job=ipo">The IPO job</Link>} />
        {!h ? <Skeleton label="Loading the past IPOs" lines={4} /> : <>
          {h.error && <p className="k-small k-down" role="alert">{h.error}</p>}
          <FigureTable label="Past IPOs" rows={[
            { key: "n", label: "IPOs", value: h.rows, note: h.from && h.to ? `Listed ${dateOnly(h.from)} to ${dateOnly(h.to)}` : undefined },
            ...Object.entries(h.segments).map(([k, v]) => ({ key: k, label: k === "mainboard" ? "Main board" : k === "sme" ? "SME" : "Board not recorded", value: v, note: h.rows ? `${Math.round((v / h.rows) * 100)}% of them` : undefined })),
            { key: "b", label: "With bids by group", value: h.with_bids, note: `${h.rows - h.with_bids} without` }, { key: "t", label: "With prices since listing", value: h.with_trading, note: `${h.rows - h.with_trading} without` },
            { key: "at", label: "Last read", value: h.as_of ? fmtDateTime(h.as_of, { tz: IST, zone: true }) : "–", note: h.running ? "Reading now" : undefined }]} /></>}
      </Card>
      {h && <Behind page="admin-ipos" rows={[{ id: "passes", name: "Each reading", count: h.last_runs.length, what: "what the newest readings added and what went wrong", csv: { name: "ipo-history-reads", columns: PASSES, rows: h.last_runs }, body: () => <DataTable label="Each reading" rows={h.last_runs} rowKey={(r) => r.at} columns={PASSES} empty="Not read yet." stack /> }]} />}
    </>
  );
}
