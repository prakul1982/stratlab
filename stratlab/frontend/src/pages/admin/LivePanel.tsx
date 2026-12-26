import { useCallback, useEffect, useState } from "react";
import { api } from "../../lib/api";
import { useApp } from "../../lib/app";
import { ago, money } from "../../lib/format";
import { Card, CardHead, ConfirmDialog, DataTable, ErrorState, Skeleton, type Column } from "../../components/kit";
import { useAdmin } from "./AdminContext";

interface SessionRow { id: string; name: string; email: string | null; symbol: string; market: string; started_at: string; capital: number | null; equity: number | null; trades: number | null; currency?: string | null }

/** Admin → People → Paper trading now: every running session, and a button that stops one. */
export function LivePanel() {
  const { notify, fail } = useApp();
  const { showTest } = useAdmin();
  const [sessions, setSessions] = useState<SessionRow[] | null>(null);
  const [sessionsFailed, setSessionsFailed] = useState(false);
  const [stopping, setStopping] = useState<SessionRow | null>(null);
  const [busy, setBusy] = useState(false);
  // the test accounts' sessions follow the same switch as the users and every count (LIVE1C-011)
  const loadSessions = useCallback(async () => { try { setSessions(await api<SessionRow[]>(`/admin/sessions${showTest ? "?test=1" : ""}`)); setSessionsFailed(false); } catch (e) { setSessionsFailed(true); fail(e); } }, [fail, showTest]);
  useEffect(() => { loadSessions(); }, [loadSessions]);
  const doStop = async () => {
    if (!stopping) return;
    setBusy(true);
    try { await api(`/admin/sessions/${stopping.id}/stop`, { method: "POST" }); notify("Session stopped."); setStopping(null); await loadSessions(); } catch (e) { fail(e); } finally { setBusy(false); }
  };

  const sess: Column<SessionRow>[] = [
    // long names and addresses break inside the card, so the Stop buttons stay in view (DJ-013)
    { key: "name", header: "Session", rowHeader: true, wrap: true, cell: (s) => <span className="adm-break">{s.name}</span> },
    { key: "user", header: "User", wrap: true, cell: (s) => <span className="adm-break">{s.email}</span> },
    { key: "sym", header: "Instrument", cell: (s) => s.symbol },          // a symbol: no 7rem column of words (site83: the table fits the centred column at 1280)
    { key: "at", header: "Started", cell: (s) => ago(s.started_at) },
    { key: "eq", header: "Equity", numeric: true, cell: (s) => (s.equity != null ? money(s.equity, s.currency ?? "INR") : "–") },
    { key: "tr", header: "Trades", numeric: true, cell: (s) => s.trades ?? 0 },
    { key: "do", header: <span className="sr-only">Actions</span>, action: true, cell: (s) => <button type="button" className="btn quiet sm" aria-label={`Stop ${s.name} (${s.email ?? "no email"})`} onClick={() => setStopping(s)}>Stop</button> },
  ];
  return (
    <>
      <Card label="Paper trading now">
        <CardHead title={`Paper trading now (${sessions?.length ?? 0})`} />
        {/* none running: one line, not a table of headers over nothing (admin90, as LIVE1C-012 did for invite rewards) */}
        {!sessions ? (sessionsFailed ? <ErrorState title="The sessions couldn't be read" action={{ label: "Try again", onClick: () => void loadSessions() }} /> : <Skeleton label="Loading sessions" lines={2} />)
          : !sessions.length ? <p className="k-small k-muted" data-testid="sessions-none">No paper trading session is running{showTest ? "" : " (test accounts' sessions are left out unless shown)"}.</p>
            : <DataTable label="Paper trading sessions" rows={sessions} rowKey={(s) => s.id} columns={sess} stack />}
      </Card>
      {stopping && <ConfirmDialog title={`Stop "${stopping.name}"?`} confirmLabel="Stop the session" busy={busy} onConfirm={doStop} onClose={() => setStopping(null)}>This ends {stopping.email}'s paper trading session now.</ConfirmDialog>}
    </>
  );
}
