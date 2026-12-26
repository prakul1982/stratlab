import { useState } from "react";
import { api } from "../../lib/api";
import { useApp } from "../../lib/app";
import { Badge, Card, CardHead, ConfirmDialog, EmptyState, Seg } from "../../components/kit";
import { usePersisted } from "../../lib/persist";
import { useAdmin, type ReportedRow } from "./AdminContext";
import { AuditPanel, MarketAuditPanel, type Region } from "./AuditPanel";
import { isEngineNote } from "./attention";

/** The market both checks are read for: one choice for the two pages, kept on this device. */
function MarketPick({ region, setRegion }: { region: Region; setRegion: (r: Region) => void }) {
  return (
      <div className="k-toolbar">
        <Seg label="Market" value={region} onChange={(v) => setRegion(v as Region)} options={[{ value: "IN", label: "India" }, { value: "US", label: "US" }]} />
      </div>
  );
}
const useMarket = () => usePersisted<Region>("stratlab.admin.market", "IN");

/** Admin → Checks → Whole market: every listed company's figures against their source, one at a time. */
export function MarketPage() {
  const [region, setRegion] = useMarket();
  return <><MarketPick region={region} setRegion={setRegion} /><MarketAuditPanel region={region} /></>;
}

/** Admin → Checks → Company audit: the full analysis run on a chosen set of companies. */
export function AuditPage() {
  const [region, setRegion] = useMarket();
  return <><MarketPick region={region} setRegion={setRegion} /><AuditPanel region={region} /></>;
}

/** Admin → Checks → Theme notes: what the theme engine noticed about a theme's coverage (owner, 26 Nov: nothing to fix by hand). */
export function NotesPage() {
  const { notify, fail } = useApp();
  const { reload, ov } = useAdmin();
  const notes = (ov?.server.autofix?.escalated ?? []).filter((e) => isEngineNote(e.id));
  const [busy, setBusy] = useState<string | null>(null);
  const retryAll = async () => {
    setBusy("retry");
    try {
      const got = await api<{ retried: number }>("/admin/autofix/retry", { method: "POST" });
      notify(got.retried ? `Trying ${got.retried} again now; they clear here as their fixes land.` : "Nothing to try again.");
      await reload();
    } catch (e) { fail(e); } finally { setBusy(null); }
  };

  return (
      <Card testId="theme-engine-notes" label="Theme engine notes">
        <CardHead title={`Theme engine notes (${notes.length})`} info="What the theme engine noticed about a theme's coverage or its companies' missing data. The engine works on these itself; nothing here needs a manual fix." />
        {!notes.length ? <p className="k-small k-muted">None right now.</p> : (
          <>
            <ul className="k-small adm-list">{notes.map((n) => <li key={n.id}><b>{n.name}</b>: {n.problem ?? "noted"}</li>)}</ul>
            {/* fix155 (owner, 8 Dec): the engine's fixes tried again from the start, now (each one's own retries, in the background) */}
            <div className="k-row"><button type="button" className="btn quiet sm" disabled={busy === "retry"} onClick={() => void retryAll()} data-testid="engine-notes-retry">Try all again</button></div>
          </>
        )}
      </Card>
  );
}

/** Admin → Checks → Reported strategies: library entries users reported, to keep, hide or delete. */
export function ReportedPage() {
  const { notify, fail } = useApp();
  const { reported, reload } = useAdmin();
  const [busy, setBusy] = useState<string | null>(null);
  const [asking, setAsking] = useState<ReportedRow | null>(null);
  const moderate = async (r: ReportedRow, action: "hide" | "restore" | "delete") => {
    setBusy(r.id);
    try {
      await api(`/admin/library/${r.id}`, { method: "POST", body: { action } });
      notify(action === "restore" ? "Back in the library, reports cleared." : action === "hide" ? "Hidden." : "Deleted.");
      setAsking(null); await reload();
    } catch (e) { fail(e); } finally { setBusy(null); }
  };
  const entries = reported?.entries ?? [];

  return (
    <>
      <Card label="Reported strategies">
        <CardHead title={`Reported strategies (${entries.length})`} info="An entry is hidden by itself after 3 reports from different people, until you look at it here." />
        {!entries.length ? <EmptyState title="Nothing reported">Library strategies that users report show up here.</EmptyState> : (
          <div className="k-stack">{entries.map((r) => (
            <div key={r.id} className="k-stack adm-reported">
              <div className="k-spread">
                <b>{r.name} <span className="k-small k-muted">by {r.author}{r.email ? ` (${r.email})` : ""}</span></b>
                {r.hidden ? <Badge tone="warn">Hidden{r.hidden_by === "admin" ? " by you" : " by reports"}</Badge> : <Badge>Showing</Badge>}
              </div>
              {r.description && <p className="k-small k-muted">{r.description}</p>}
              <span className="k-small">{r.reports} report{r.reports === 1 ? "" : "s"}{r.reports ? ": " + Object.entries(r.reasons).map(([k, n]) => `${reported?.reasons[k] ?? k} (${n})`).join(", ") : ""}</span>
              <div className="k-row">
                <button type="button" className="btn quiet sm" disabled={busy === r.id} onClick={() => moderate(r, "restore")}>{r.hidden ? "Restore" : "Keep, clear reports"}</button>
                {!r.hidden && <button type="button" className="btn quiet sm" disabled={busy === r.id} onClick={() => moderate(r, "hide")}>Hide</button>}
                <button type="button" className="btn quiet sm danger" disabled={busy === r.id} onClick={() => setAsking(r)}>Delete</button>
              </div>
            </div>
          ))}</div>
        )}
      </Card>
      {asking && <ConfirmDialog title={`Delete "${asking.name}"?`} confirmLabel="Delete for good" busy={busy === asking.id} onConfirm={() => moderate(asking, "delete")} onClose={() => setAsking(null)}>It leaves the library for good.</ConfirmDialog>}
    </>
  );
}
