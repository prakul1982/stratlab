import { useCallback, useEffect, useState } from "react";
import { api } from "../../lib/api";
import { useApp } from "../../lib/app";
import { fmtDateTime, IST } from "../../lib/format";
import { Badge, Card, CardHead, ConfirmDialog, Disclosure, ErrorState, Skeleton } from "../../components/kit";
import { useAdmin } from "./AdminContext";

/* Admin → Money → Payments: the owner's switch for new payments (owner, 29 Dec 2026: "stop accepting payment for now"). Backend:
 * GET and PUT /admin/payments-pause (app/pay_pause.py), which every order and subscription asks before it starts. */

type Change = { on: boolean; by: string | null; at: string };
export type Pause = { paused: boolean; forced: boolean; on: boolean; by: string | null; at: string | null; log: Change[]; words: string };

/** What the switch says, in one line. */
export function pauseLine(p: Pick<Pause, "paused" | "forced">): string {
  if (p.forced) return "Paused by the server's own setting (PAYMENTS_PAUSED in Railway). Take that setting off there to accept payments again; the switch here can't.";
  return p.paused ? "Nobody can start a new payment. Prices stay on the pages, with a short notice."
    : "New payments are accepted.";
}
const KEEPS = "Free accounts, sign-in, plans already bought, renewals, cancelling, refunds and invoices go on as usual. A payment window that is already open can still be paid.";

export function PaymentsPausePanel() {
  const { fail, notify, refreshMe } = useApp();
  const { reload } = useAdmin();
  const [p, setP] = useState<Pause | null>(null);
  const [failed, setFailed] = useState(false);
  const [ask, setAsk] = useState(false);
  const [busy, setBusy] = useState(false);
  const load = useCallback(async () => {
    setFailed(false);
    try { setP(await api<Pause>("/admin/payments-pause")); } catch { setFailed(true); }
  }, []);
  useEffect(() => { void load(); }, [load]);
  if (!p) return <Card label="New payments">{failed ? <ErrorState title="The payments switch couldn't be read" action={{ label: "Try again", onClick: () => void load() }} /> : <Skeleton label="Loading the payments switch" lines={2} />}</Card>;
  const flip = async () => {
    setBusy(true);
    try {
      const now = await api<Pause>("/admin/payments-pause", { method: "PUT", body: { on: !p.on } });
      setP(now);
      notify(now.paused ? "New payments are paused." : "New payments are accepted again.");
      void refreshMe();          // this page's own pay buttons, and Home's list
      void reload();
    } catch (e) { fail(e); } finally { setBusy(false); setAsk(false); }
  };
  const when = (c: { by: string | null; at: string | null }) => `${c.at ? fmtDateTime(c.at, { tz: IST, zone: true }) : "–"}${c.by ? `, by ${c.by}` : ""}`;
  return (
    <Card label="New payments" testId="payments-pause">
      <CardHead title="New payments" info={`${KEEPS} The change reaches every page within seconds.`}
        actions={<Badge tone={p.paused ? "warn" : "ok"}>{p.paused ? "Paused" : "Accepted"}</Badge>} />
      <div className="k-spread">
        <span className="k-small"><span data-testid="payments-pause-line">{pauseLine(p)}</span>
          {p.at && <><br /><span className="k-muted" data-testid="payments-pause-who">{p.on ? "Paused" : "Turned on again"} {when(p)}</span></>}</span>
        {!p.forced && <button type="button" className={`btn sm${p.on ? "" : " outline"}`} onClick={() => setAsk(true)}>{p.on ? "Accept payments again" : "Pause new payments"}</button>}
      </div>
      {p.log.length > 1 && <Disclosure summary="Earlier changes">
        <ul className="k-list" data-testid="payments-pause-log">{p.log.slice(1).map((c) => <li key={c.at + String(c.on)}>{c.on ? "Paused" : "Accepted again"} {when(c)}</li>)}</ul></Disclosure>}
      {ask && (
        <ConfirmDialog title={p.on ? "Accept payments again?" : "Pause new payments?"} confirmLabel={p.on ? "Accept payments" : "Pause payments"} danger={!p.on} busy={busy}
          onConfirm={() => void flip()} onClose={() => setAsk(false)}>
          {p.on ? "Every pay button works again within seconds." : <>Every pay button changes to "Payments paused" and says: "{p.words}" {KEEPS}</>}
        </ConfirmDialog>
      )}
    </Card>
  );
}
