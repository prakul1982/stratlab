import { useCallback, useEffect, useState } from "react";
import { api } from "../../lib/api";
import { useApp } from "../../lib/app";
import { CheckField, ConfirmDialog, DataTable, Field, FormActions, FormGrid } from "../../components/kit";
import type { AIView, ClaudeKey } from "./AIPanel";

/** fill107 (owner, 2 Dec): each Claude key's credit is a grant the Anthropic Console shows, renewing to $100 a month on its own date.
 *  The owner enters per key what the Console says is left and when it renews; the key that renews first is asked first. */
export type KeyCredit = ClaudeKey & { console_left_usd?: number | null; console_set_at?: number | null; renews_at?: number | null; credit_left_usd?: number | null };

type Part = { queued: number; done: number; written: number; skipped: number; failed: number; usd: number; input: number; output: number; requests: number };
export type FillView = {
  state: "idle" | "running" | "done" | "stopped" | "billing" | "error" | "interrupted"; running: boolean;
  started_at: number | null; ended_at: number | null; cap_usd: number | null; reads_target: number; part: string | null;
  parts: Record<"reads" | "intros" | "drafts", Part>; labels: Record<string, string>;
  usd: number; input: number; output: number; requests: number;
  last_error: { at: number; text: string; kind: string } | null; stop_reason: string | null;
  room: { keys: Record<string, number | null>; total: number | null }; reserve_usd: number; default_cap_usd: number | null;
  ready: string | null; auto: { on: boolean; days: number; next: { at: number; until: number; why: string } | null }; estimate_note: string;
};

const PARTS = ["reads", "intros", "drafts"] as const;
const usd = (n: number | null | undefined) => (n == null ? "–" : `$${n.toFixed(2)}`);
const count = (n: number | undefined) => (n ?? 0).toLocaleString("en-IN");
const when = (t: number | null | undefined) => (t ? new Date(t * 1000).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" }) : "–");
/** A timestamp as a datetime-local box wants it (the browser's own time zone), and back. */
const toLocal = (t: number | null | undefined) => {
  if (!t) return "";
  const d = new Date(t * 1000);
  const p = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}`;
};
const fromLocal = (s: string) => (s ? Math.round(new Date(s).getTime() / 1000) : null);
const STATE: Record<FillView["state"], string> = {
  idle: "Not run yet", running: "Running", done: "Finished", stopped: "Stopped", billing: "Stopped: the credit ran out",
  error: "Stopped on an error", interrupted: "Interrupted by a restart",
};

/** One key's "Credit left (from Console)" and "Renews at", entered by the owner. */
function CreditRow({ k, onView }: { k: KeyCredit; onView: (v: AIView) => void }) {
  const { notify, fail } = useApp();
  const [left, setLeft] = useState(k.console_left_usd != null ? String(k.console_left_usd) : "");
  const [renews, setRenews] = useState(toLocal(k.renews_at));
  const [busy, setBusy] = useState(false);
  const save = async (clear = false) => {
    setBusy(true);
    try {
      const body = clear ? { slot: k.slot, left_usd: null, renews_at: null } : { slot: k.slot, left_usd: left === "" ? null : Number(left), renews_at: fromLocal(renews) };
      onView(await api<AIView>("/admin/ai/credit", { method: "POST", body }));
      if (clear) { setLeft(""); setRenews(""); }
      notify(clear ? `Key ${k.slot}'s credit is no longer entered.` : `Key ${k.slot}'s credit is saved; this app's spend from now on comes off it.`);
    } catch (e) { fail(e); } finally { setBusy(false); }
  };
  return (
    <FormGrid label={`Key ${k.slot} credit`} inline onSubmit={(e) => { e.preventDefault(); void save(); }}>
      <Field label={`Key ${k.slot} credit left (from Console)`} unit="$" type="number" min={0} step="0.01" value={left}
        onChange={(e) => setLeft(e.target.value)} optional hint={k.credit_left_usd != null ? `Left now: ${usd(k.credit_left_usd)}` : undefined} />
      <Field label="Renews at" type="datetime-local" value={renews} onChange={(e) => setRenews(e.target.value)} optional
        hint={k.renews_at ? `Then $100 again, a month on each time` : undefined} />
      <FormActions>
        <button type="submit" className="btn sm" disabled={busy}>Save</button>
        {(k.console_left_usd != null || k.renews_at) && <button type="button" className="btn quiet sm" disabled={busy} onClick={() => void save(true)}>Clear</button>}
      </FormActions>
    </FormGrid>
  );
}

/** Admin → System → AI and its cost: the Console's credit per Claude key, and the one-time "Fill the site with AI" run. */
export function FillSitePanel({ keys, onView }: { keys: KeyCredit[]; onView: (v: AIView) => void }) {
  const { notify, fail } = useApp();
  const [v, setV] = useState<FillView | null>(null);
  const [cap, setCap] = useState("");
  const [reads, setReads] = useState("500");
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  const load = useCallback(async () => { try { setV(await api<FillView>("/admin/ai/fill")); } catch (e) { fail(e); } }, [fail]);
  useEffect(() => { void load(); }, [load]);
  useEffect(() => {
    if (!v?.running) return;
    const t = window.setInterval(load, 4000);
    return () => window.clearInterval(t);
  }, [v?.running, load]);
  const act = async (path: string, body?: object, said?: string) => {
    setBusy(true);
    try { setV(await api<FillView>(path, { method: "POST", body: body ?? {} })); if (said) notify(said); } catch (e) { fail(e); } finally { setBusy(false); }
  };
  const on = keys.filter((k) => k.configured);
  const capNum = cap === "" ? null : Number(cap);
  return (
    <div className="k-stack k-small" aria-label="Claude credit and Fill the site" data-testid="fill-site">
      <b>Claude credit from the Anthropic Console</b>
      <span className="k-muted">Enter what the Console says each key has left and when it renews. This app's spend from then on comes off it; at the renewal it is $100 again, a month on each time. The key that renews first is asked first.</span>
      {on.map((k) => <CreditRow key={k.slot} k={k} onView={onView} />)}

      <b>Fill the site with AI</b>
      <span className="k-muted">A one-time run that spends what is left of the Claude credit on what the site shows: fresh AI reads for the most-visited companies, a checked plain-English intro for every theme, and up to 8 weekly theme article drafts (hidden until you publish them in Admin → Emails and posts → Blog). Each key keeps {usd(v?.reserve_usd ?? 3)} for people's own requests.</span>
      {!v ? <span className="k-muted">Loading…</span> : (
        <>
          <span><b>{STATE[v.state]}</b>{v.started_at ? <span className="k-muted"> · started {when(v.started_at)}{v.ended_at && !v.running ? `, ended ${when(v.ended_at)}` : ""}</span> : null}
            {v.running && v.part ? <span className="k-muted"> · now: {v.labels[v.part]}</span> : null}</span>
          <span>Spent by the run: <b>{usd(v.usd)}</b>{v.cap_usd != null ? ` of a ${usd(v.cap_usd)} cap` : ""} · {count(v.input)} prompt tokens · {count(v.output)} reply tokens · {count(v.requests)} requests
            <span className="k-muted"> · the keys can spend {usd(v.room.total)} more now (each less its reserve)</span></span>
          {v.stop_reason && !v.running && <span role="status">{v.stop_reason}</span>}
          {v.last_error && <span className="adm-warn-t">Last error ({when(v.last_error.at)}): {v.last_error.text}</span>}
          <DataTable label="Fill the site: progress per part" rows={PARTS.map((p) => ({ p, ...v.parts[p] }))} rowKey={(r) => r.p} columns={[
            { key: "part", header: "Part", rowHeader: true, cell: (r) => v.labels[r.p] ?? r.p, sortValue: (r) => PARTS.indexOf(r.p) },
            { key: "queued", header: "Queued", numeric: true, cell: (r) => count(r.queued), sortValue: (r) => r.queued },
            { key: "done", header: "Done", numeric: true, cell: (r) => count(r.done), sortValue: (r) => r.done },
            { key: "written", header: "Written", numeric: true, cell: (r) => count(r.written), sortValue: (r) => r.written },
            { key: "skipped", header: "Skipped", numeric: true, cell: (r) => count(r.skipped), sortValue: (r) => r.skipped },
            { key: "failed", header: "Failed", numeric: true, cell: (r) => count(r.failed), sortValue: (r) => r.failed },
            { key: "usd", header: "Spent (est.)", numeric: true, cell: (r) => usd(r.usd), sortValue: (r) => r.usd },
          ]} />
          <span className="k-muted">{v.estimate_note}</span>
          {v.ready && !v.running && <span className="adm-warn-t">{v.ready}</span>}
          <FormGrid label="Start the run" inline onSubmit={(e) => { e.preventDefault(); setAsking(true); }}>
            <Field label="Spend cap" unit="$" type="number" min={1} step="1" value={cap} onChange={(e) => setCap(e.target.value)} optional
              hint={`Empty: ${usd(v.default_cap_usd)} (what the keys have left, less the reserve)`} />
            <Field label="Companies to read" type="number" min={0} max={3000} step="50" value={reads} onChange={(e) => setReads(e.target.value)}
              hint="Most visited first, then the largest; about $0.03 each" />
            <FormActions>
              {v.running
                ? <button type="button" className="btn sm" disabled={busy} onClick={() => void act("/admin/ai/fill/stop", undefined, "Stopping after the requests under way.")}>Stop</button>
                : <button type="submit" className="btn sm" disabled={busy || !!v.ready || !v.default_cap_usd}>{v.state === "interrupted" || v.state === "stopped" ? "Start again (carries on)" : "Start"}</button>}
            </FormActions>
          </FormGrid>
          <CheckField label={`Use leftover credit automatically ${v.auto.days} days before each renewal`} checked={v.auto.on} disabled={busy}
            onChange={(x) => void act("/admin/ai/fill/auto", { on: x }, x ? "The run will start by itself before each renewal." : "The automatic run is off.")} />
          {v.auto.on && v.auto.next && <span className="k-muted">Next automatic run: from {when(v.auto.next.at)} ({v.auto.next.why} {when(v.auto.next.until)}).</span>}
        </>
      )}
      {asking && v && (
        <ConfirmDialog title="Start filling the site with AI?" confirmLabel="Start" danger={false} busy={busy} onClose={() => setAsking(false)}
          onConfirm={() => { setAsking(false); void act("/admin/ai/fill/start", { ...(capNum ? { cap_usd: capNum } : {}), reads: Math.max(0, Math.min(3000, Number(reads) || 0)) }, "Started. Progress updates here every few seconds."); }}>
          {`It spends up to ${usd(capNum ?? v.default_cap_usd)} of Claude credit (an estimate from token counts), in the background, two requests at a time. It stops by itself when the work is done, the cap is reached, or the API says the credit is used up; you can stop it at any time.`}
        </ConfirmDialog>
      )}
    </div>
  );
}
