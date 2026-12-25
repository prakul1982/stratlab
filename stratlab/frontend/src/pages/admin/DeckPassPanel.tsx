import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../../lib/api";
import { useApp } from "../../lib/app";
import { dateOnly, money } from "../../lib/format";
import { Badge, Card, CardHead, DataTable, ErrorState, Skeleton, Stat, StatRow, type Column } from "../../components/kit";

type Row = { user: string | null; region: string; symbol: string; name: string; payment_id: string; amount: number; paid_at: string; until: string; state: "running" | "ended" | "refunded"; downloaded_at?: string | null; refundable?: boolean };
type View = { price: number; days: number; sold: number; running: number; ended: number; refunded: number; rows: Row[] };
const STATE = { running: ["Running", "ok"], ended: ["Ended", "plain"], refunded: ["Refunded", "warn"] } as const;

/** follow211: Admin → Money → Company decks sold (backend app/deck_pass.py): who bought which company's deck, and until when. Refunded as the
 * tax pass is: in Razorpay's dashboard, by the payment's id; the refund's webhook ends the days here. */
export function DeckPassPanel() {
  const { fail } = useApp();
  const [v, setV] = useState<View | null>(null);
  const [bad, setBad] = useState(false);
  useEffect(() => { api<View>("/admin/deck-passes").then(setV).catch((e) => { setBad(true); fail(e); }); }, [fail]);
  const cols: Column<Row>[] = [
    { key: "u", header: "User", rowHeader: true, wrap: true, sortValue: (r) => r.user ?? "", cell: (r) => <span className="k-stack tight"><span className="adm-break">{r.user ?? "Unknown user"}</span><span className="adm-mono k-muted">{r.payment_id}</span></span> },
    { key: "c", header: "Company", wrap: true, sortValue: (r) => r.name, cell: (r) => <Link className="link" to={`/research/${r.region}/${encodeURIComponent(r.symbol)}`}>{r.name}</Link> },
    { key: "a", header: "Amount", numeric: true, sortValue: (r) => r.amount, cell: (r) => money(r.amount, "INR", 0) },
    { key: "p", header: "Paid", sortValue: (r) => r.paid_at, cell: (r) => dateOnly(r.paid_at) },
    { key: "t", header: "Runs until", sortValue: (r) => r.until, cell: (r) => dateOnly(r.until) },
    { key: "d", header: "Downloaded", sortValue: (r) => r.downloaded_at ?? "", cell: (r) => (r.downloaded_at ? dateOnly(r.downloaded_at) : "Not yet") },
    { key: "r", header: "Refund if asked", cell: (r) => (r.state === "refunded" ? "Done" : r.refundable ? "Yes" : "No") },
    { key: "s", header: "State", sortValue: (r) => r.state, cell: (r) => <Badge tone={STATE[r.state][1]} dot={false}>{STATE[r.state][0]}</Badge> },
  ];
  return (
    <Card id="admin-deck-passes" label="Company decks sold" testId="admin-deck-passes">
      <CardHead title="Company decks sold" info="One company's full analysis for one payment, bought without a plan. To refund one, open Razorpay, find the payment by the id shown here and refund it in full: the deck closes for the buyer as soon as Razorpay tells us, and the refund shows in Refunds above." />
      {!v ? (bad ? <ErrorState title="The decks sold couldn't be read" /> : <Skeleton label="Reading the decks sold" lines={3} />) : <>
        <StatRow label="Company decks sold">
          <Stat label="Sold" value={String(v.sold)} note={`₹${v.price} each, ${v.days} days`} />
          <Stat label="Running" value={String(v.running)} />
          <Stat label="Ended" value={String(v.ended)} />
          <Stat label="Refunded" value={String(v.refunded)} />
        </StatRow>
        <DataTable label="Company decks sold, newest first" columns={cols} rows={v.rows} rowKey={(r) => r.payment_id} empty="None sold yet." stack />
      </>}
    </Card>
  );
}
