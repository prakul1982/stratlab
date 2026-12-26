import { useCallback, useEffect, useState } from "react";
import { api } from "../../lib/api";
import { useApp } from "../../lib/app";
import { Card, DataTable, ErrorState, FigureTable, Skeleton, type Column } from "../../components/kit";
import { Behind, FigureStrip } from "../../components/viz";
import { useAdmin } from "./AdminContext";

type Kept = { name: string; items: number; mb: number };
type Memory = { running: string | null; since: number | null; waiting: number; rss_mb: number | null; workers_mb: number[]; cache_mb: number; cache_budget_mb: number;
  collections?: { full_s: number | null; slowest_s: number | null; deep_s: number | null; frozen: boolean; all?: { n: number; total_s: number; slowest_s: number } };
  allocators?: Record<string, string | boolean | null>; census?: { caches?: Kept[]; largest?: { name: string; items?: number; mb?: number }[]; types?: { type: string; count: number }[] } };
const mb = (v: number | null | undefined) => (v == null ? "–" : v >= 1024 ? `${(v / 1024).toFixed(2)} GB` : `${Math.round(v)} MB`);
const CACHES: Column<Kept>[] = [{ key: "n", header: "What is kept", rowHeader: true, wrap: true, cell: (r) => <span className="adm-mono adm-break">{r.name}</span> }, { key: "i", header: "Items", numeric: true, cell: (r) => r.items.toLocaleString("en-IN") }, { key: "m", header: "Size", numeric: true, sortValue: (r) => r.mb, cell: (r) => mb(r.mb) }];

/** Admin → System → Memory: what the server holds now, which heavy job has its turn, and on request what fills it. */
export function MemoryPage() {
  const { fail } = useApp();
  const { loading } = useAdmin();
  const [m, setM] = useState<Memory | null>(null);
  const [failed, setFailed] = useState(false);
  const [busy, setBusy] = useState(false);
  const load = useCallback((detail = false) => { setFailed(false); if (detail) setBusy(true); return api<Memory>(`/admin/memory${detail ? "?detail=true" : ""}`).then((x) => setM((o) => ({ ...x, census: x.census ?? o?.census }))).catch((e) => { setFailed(true); fail(e); }).finally(() => setBusy(false)); }, [fail]);
  useEffect(() => { if (!loading) void load(); }, [load, loading]);
  if (!m) return <Card label="Memory">{failed ? <ErrorState title="The memory couldn't be read" action={{ label: "Try again", onClick: () => void load() }} /> : <Skeleton label="Reading the memory" lines={4} />}</Card>;
  const c = m.collections, caches = m.census?.caches ?? [];
  return (
    <>
      <Card label="Memory now" className="adm-figs">
        <FigureStrip label="Memory now" figures={[
          { label: "Held by the server", value: mb(m.rss_mb), note: "restart it above 2 GB" },
          { label: "Kept to answer faster", value: mb(m.cache_mb), note: `of ${mb(m.cache_budget_mb)} allowed` },
          { label: "Heavy job now", value: m.running ? "One" : "None", note: m.running ? `${m.running}${m.since ? `, ${Math.max(1, Math.round((Date.now() / 1000 - m.since) / 60))} min` : ""}` : "one at a time" },
          { label: "Jobs waiting their turn", value: String(m.waiting), note: m.workers_mb.length ? `helpers hold ${m.workers_mb.map(mb).join(", ")}` : "no helper running" }]} />
      </Card>
      <Behind page="admin-memory" rows={[
        { id: "caches", open: "wide", name: "What fills it", count: m.census ? caches.length : null, what: "each kept list, largest first", csv: caches.length ? { name: "memory-kept", columns: CACHES, rows: caches } : null, body: () => (m.census ? <DataTable label="What fills the memory" rows={caches} rowKey={(r) => r.name} columns={CACHES} empty="Nothing is kept now." stack />
          : <div className="k-row"><button type="button" className="btn outline sm" disabled={busy} onClick={() => void load(true)}>{busy ? "Counting…" : "Count it now"}</button><span className="k-small k-muted">It walks through everything the server holds, which takes a few seconds.</span></div>) },
        { id: "cleaner", open: "wide", name: "The cleaner", what: "how long each clean-up of unused memory takes", body: () => <FigureTable label="The memory cleaner" rows={[
          { key: "full", label: "Last whole clean-up", value: c?.full_s != null ? `${c.full_s} s` : "–", note: "Requests wait this long" }, { key: "slow", label: "Slowest one", value: c?.slowest_s != null ? `${c.slowest_s} s` : "–", note: "Since the server started" },
          { key: "deep", label: "Last deep one", value: c?.deep_s != null ? `${c.deep_s} s` : "None yet", note: "Only when memory is high" }, { key: "all", label: "Whole ones so far", value: c?.all?.n ?? "–", note: c?.all ? `${c.all.total_s} s in all` : undefined },
          ...Object.entries(m.allocators ?? {}).map(([k, v]) => ({ key: k, label: k, value: v == null ? "–" : String(v), note: "The server's own setting" }))]} /> }]} />
    </>
  );
}
