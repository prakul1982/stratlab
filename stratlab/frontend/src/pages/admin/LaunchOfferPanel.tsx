import { useState } from "react";
import { api } from "../../lib/api";
import { useApp } from "../../lib/app";
import { Badge, Card, CardHead, ConfirmDialog, Field, FormActions, FormGrid, Skeleton } from "../../components/kit";
import { endsAt } from "../../lib/offer";
import { useAdmin } from "./AdminContext";

/** Admin → Money → Offers and students: the launch offer (every Pro feature free for everyone, for some days). */
export function LaunchOfferPanel() {
  const { notify, fail } = useApp();
  const { ov, reload } = useAdmin();
  const [promo, setPromo] = useState<"start" | "end" | null>(null);
  const [promoDays, setPromoDays] = useState("10");
  const [busy, setBusy] = useState(false);
  const days = Math.max(1, Math.min(90, Number(promoDays) || 1));
  const doPromo = async () => {
    setBusy(true);
    try {
      if (promo === "start") { await api("/admin/promo", { method: "POST", body: { days } }); notify(`Launch offer on for ${days} ${days === 1 ? "day" : "days"}.`); }
      else { await api("/admin/promo", { method: "DELETE" }); notify("Launch offer ended."); }
      setPromo(null); await reload();
    } catch (e) { fail(e); } finally { setBusy(false); }
  };
  const until = ov?.server.promo_until;

  return (
    <>
      <Card label="Launch offer">
        {/* nothing until the overview is read: "Off … Start now" flashed for 2 s while the offer was on (R70-009) */}
        <CardHead title="Launch offer" actions={!ov ? undefined : until ? <Badge tone="ok">On</Badge> : <Badge>Off</Badge>} />
        {!ov ? <Skeleton label="Reading the launch offer" lines={2} /> : until ? (
          <div className="k-spread">
            <span>Every user has every Pro feature free until <b>{endsAt(until)}</b>. Then plans apply again by themselves.</span>
            <button type="button" className="btn quiet sm danger" onClick={() => setPromo("end")}>End now</button>
          </div>
        ) : (
          <FormGrid label="Start the launch offer" onSubmit={(e) => { e.preventDefault(); setPromo("start"); }}>
            <p className="k-small k-muted">Start it to give everyone every Pro feature free for a while, e.g. at launch. Payments keep working, so people can still subscribe.</p>
            <Field label="Days" type="number" min={1} max={90} value={promoDays} onChange={(e) => setPromoDays(e.target.value)} />
            <FormActions><button type="submit" className="btn outline sm">Start now</button></FormActions>
          </FormGrid>
        )}
      </Card>
      {promo === "start" && <ConfirmDialog title={`Start the launch offer for ${days} days?`} confirmLabel="Start the offer" danger={false} busy={busy} onConfirm={doPromo} onClose={() => setPromo(null)}>Every user gets every Pro feature, free, for {days} days starting now.</ConfirmDialog>}
      {promo === "end" && <ConfirmDialog title="End the launch offer now?" confirmLabel="End the offer" busy={busy} onConfirm={doPromo} onClose={() => setPromo(null)}>Everyone goes back to their own plan within a minute.</ConfirmDialog>}
    </>
  );
}
