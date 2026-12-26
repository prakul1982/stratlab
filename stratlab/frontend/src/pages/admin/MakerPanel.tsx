import { useEffect, useState } from "react";
import { api } from "../../lib/api";
import { useApp } from "../../lib/app";
import { Card, CardHead, Field, FormActions, FormGrid, Skeleton } from "../../components/kit";

/* LIVE20B-010 (auto105): Admin → Emails and posts → "Who makes StratLab": the owner's name and one or two lines of background for the block on the landing
 * page and About. While the name is empty the block is hidden; nothing is ever filled in for them. The contact is the server's REPLY_TO_EMAIL. */
type MakerView = { maker: { name: string; background: string; photo: string }; contact: string; floor: number; backtests: number | null };

export function MakerPanel() {
  const { fail, notify } = useApp();
  const [v, setV] = useState<MakerView | null>(null);
  const [name, setName] = useState("");
  const [background, setBackground] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    api<MakerView>("/admin/maker").then((x) => { setV(x); setName(x.maker.name); setBackground(x.maker.background); }).catch(fail);
  }, [fail]);
  const save = async () => {
    setBusy(true);
    try {
      const x = await api<MakerView>("/admin/maker", { method: "PUT", body: { name, background } });
      setV(x);
      notify(x.maker.name ? "Saved. The block shows on the landing page and About." : "Saved. With no name, the block is hidden.");
    } catch (e) { fail(e); } finally { setBusy(false); }
  };
  if (!v) return <Card label="Who makes StratLab"><Skeleton label="Loading" lines={2} /></Card>;
  return (
    <Card label="Who makes StratLab" testId="admin-maker">
      <CardHead title="Who makes StratLab" info="A short block on the landing page and About: your name, one or two lines about you, and where to write. Hidden while the name is empty." />
      <FormGrid label="Who makes StratLab" onSubmit={(e) => { e.preventDefault(); void save(); }}>
        <Field label="Name" optional value={name} onChange={(e) => setName(e.target.value)} maxLength={80} wide />
        <Field label="Background, one or two lines" optional value={background} onChange={(e) => setBackground(e.target.value)} maxLength={300} wide />
        <p className="k-small k-muted">Contact shown: {v.contact}. Usage line: {v.backtests == null ? "not counted yet" : `${v.backtests.toLocaleString("en-IN")} backtests run (yours and test accounts' left out)`}; shown from {v.floor.toLocaleString("en-IN")} up.</p>
        <FormActions><button type="submit" className="btn sm" disabled={busy}>Save</button></FormActions>
      </FormGrid>
    </Card>
  );
}
