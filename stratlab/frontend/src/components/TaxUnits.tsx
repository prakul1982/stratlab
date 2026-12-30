import { dateOnly, inr, qty as qtyText, signTone } from "../lib/format";
import { DataTable, type Column } from "./kit";
import { FactBoxes, FigureTiles } from "./kit/blocks";

/** Gold, silver, international and debt ETFs and gold bonds in one year: each sale under the head the law puts it,
 * from the server's instrument_kinds.other_year. Equity ETFs, REITs and InvITs are taxed like shares and sit with them. */
export type UnitSale = { key: string; kind: string; label: string; bought: string; sold: string; qty: number; cost: number; sale: number; gain: number;
  head: "slab" | "lt" | "lt_idx" | "lt_10" | "exempt" | "old"; why: string; indexed_cost?: number; taxed_gain?: number };
type Group = { gains: number; losses: number; taxable: number; rate: number; tax: number };
export type Units = {
  rows: UnitSale[]; count: number; slab: { gains: number; losses: number; taxable: number };
  lt: Group; lt_idx?: Group | null; lt_10?: Group | null; exempt: number; old: number | null;
  carry_forward: { st: number; lt: number };
};

const HEADS: Record<UnitSale["head"], string> = { slab: "Short term, slab rate", lt: "Long term, 12.5%", lt_idx: "Long term, 20% with indexation",
  lt_10: "Long term, 10% without indexation", exempt: "Exempt", old: "Old rules, not worked out" };
const tone = (v: number) => { const t = signTone(v); return t ? `k-${t}` : undefined; };

export function UnitsCard({ units, name, label }: { units: Units | null | undefined; name: (k: string) => string; label: string }) {
  if (!units) return null;
  // SCROLL (owner, 21 Nov: "add a scroll, don't extend it"): every row, scrolling inside the card past fifteen (it was the first twenty and "Show all")
  const rows = units.rows.map((r, i) => ({ ...r, i }));
  const cols: Column<UnitSale & { i: number }>[] = [
    { key: "unit", header: "Unit", rowHeader: true, cell: (r) => <><b>{name(r.key)}</b> <span className={`badge kind-${r.kind.split("-")[0]}`}>{r.label}</span></> },
    { key: "bought", header: "Bought", numeric: true, cell: (r) => dateOnly(r.bought) },
    { key: "sold", header: "Sold", numeric: true, cell: (r) => dateOnly(r.sold) },
    { key: "qty", header: "Qty", numeric: true, cell: (r) => qtyText(r.qty) },
    { key: "cost", header: "Cost", numeric: true, cell: (r) => inr(r.cost) },
    { key: "sale", header: "Sale", numeric: true, cell: (r) => inr(r.sale) },
    { key: "gain", header: "Gain or loss", numeric: true, cell: (r) => <span className={tone(r.gain)}>{inr(r.gain)}</span> },
    { key: "head", header: "Head", wrap: true, cell: (r) => <span title={r.why}>{HEADS[r.head]}<span className="k-sub-line">{r.why}</span></span> },
  ];
  const of = (g: { gains: number; losses: number }) => ({ value: inr(g.gains), note: g.losses > 0 ? `of gains, ${inr(g.losses)} of losses` : "of gains" });
  return (
    <section className="tx-rate" role="region" aria-label="ETFs and gold bonds">
      <h3>ETFs and gold bonds under other rules</h3>
      <FigureTiles label="ETFs and gold bonds" tiles={[
        { label: "Sales", value: units.count.toLocaleString("en-IN"), note: `in ${label}` },
        { label: "Short-term, at your slab rate", ...of(units.slab) },
        { label: "Long-term, 12.5%", ...of(units.lt) },
        !!units.exempt && { label: "Exempt", value: inr(units.exempt), note: "gold bonds redeemed at maturity" },
        units.lt_idx && { label: "20% with indexation", ...of(units.lt_idx) },
        units.lt_10 && { label: "10% without indexation", ...of(units.lt_10) },
        units.old != null && { label: "Not worked out", value: inr(units.old), note: "sold before 23 Jul 2024, old rules" },
      ]} />
      <DataTable label="ETF and gold bond sales" columns={cols} rows={rows} rowKey={(r) => String(r.i)} />
      <FactBoxes label="How ETFs and gold bonds are taxed" facts={[
        { icon: "coins", tint: "gold", text: "Gold, silver, international and debt ETFs and Sovereign Gold Bonds aren't taxed like shares. Short-term gains are at your slab rate; long-term at 12.5% (section 112, no exemption)." },
        { icon: "scale", tint: "blue", text: "They are set off with your share gains and losses in the year's set-off, which gives the taxable amounts, the total tax estimate and what's carried forward." },
        units.lt_idx && { icon: "clock", tint: "grey", text: "Sold before 23 Jul 2024 after the old long-term holding period: 20% with indexation, on the gain as taxed." },
        units.lt_10 && { icon: "percent", tint: "grey", text: "Gold bonds where 10% without indexation is the lower tax are taxed at that." },
        units.old != null && { icon: "warn", tint: "orange", text: "Sold before 23 Jul 2024 under the old long-term rules, but the cost can't be indexed (bought before the index starts), so not worked out." },
      ]} />
    </section>
  );
}
