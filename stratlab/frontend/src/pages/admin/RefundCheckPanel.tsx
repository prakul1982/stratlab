import { useState, type FormEvent } from "react";
import { api } from "../../lib/api";
import { useApp } from "../../lib/app";
import { dateOnly, money } from "../../lib/format";
import { Badge, Card, CardHead, DataTable, type Column } from "../../components/kit";

type Row = { payment_id: string; date: string; what: string; total: number; currency: string; refund: boolean | null; why: string };
type View = { found: boolean; email: string; rows: Row[] };

/** Release 229: Admin → Money → Can this be refunded? (backend app/refunds.py). A person's payments, and whether the Refunds page's rules still give
 * each one back if they ask today. The refund itself is made in Razorpay, by the payment's id. */
export function RefundCheckPanel() {
  const { fail } = useApp();
  const [email, setEmail] = useState("");
  const [v, setV] = useState<View | null>(null);
  const [busy, setBusy] = useState(false);
  const look = async (e: FormEvent) => {
    e.preventDefault();
    if (!email.trim() || busy) return;
    setBusy(true); setV(null);
    try { setV(await api<View>(`/admin/refund-check?email=${encodeURIComponent(email.trim())}`)); } catch (x) { fail(x); } finally { setBusy(false); }
  };
  const cols: Column<Row>[] = [
    { key: "p", header: "Paid", rowHeader: true, cell: (r) => dateOnly(r.date) },
    { key: "w", header: "For", wrap: true, cell: (r) => <span className="k-stack tight"><span>{r.what}</span><span className="adm-break k-muted">{r.payment_id}</span></span> },
    { key: "a", header: "Amount", numeric: true, cell: (r) => money(r.total, r.currency) },
    { key: "r", header: "Refund if they ask today", cell: (r) => <Badge tone={r.refund ? "ok" : r.refund === null ? "warn" : "plain"} dot={false}>{r.refund ? "Yes" : r.refund === null ? "Check by hand" : "No"}</Badge> },
    { key: "y", header: "Why", wrap: true, cell: (r) => r.why },
  ];
  return (
    <Card id="admin-refund-check" label="Can this be refunded?" testId="admin-refund-check">
      <CardHead title="Can this be refunded?" info="Type the email of the person asking. Each payment says whether the rules on the Refunds page still give it back, from what they have downloaded since. Someone charged twice, or for something that doesn't work, is always refunded whatever this says. To refund one, find the payment by its id in Razorpay." />
      <form className="k-row" onSubmit={(e) => void look(e)}>
        <label className="k-field"><span>Their email</span><input className="k-input" type="email" value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="off" required /></label>
        <button type="submit" className="btn" disabled={busy}>{busy ? "Looking…" : "Look up"}</button>
      </form>
      {v && (!v.found ? <p className="k-small" role="status">No account uses {v.email}.</p>
        : <DataTable label={`Payments of ${v.email}, newest first`} columns={cols} rows={v.rows} rowKey={(r) => r.payment_id} empty="They have paid for nothing." stack />)}
    </Card>
  );
}
