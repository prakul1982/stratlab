import { useState, type ReactNode } from "react";
import { DataTable, Field, FormActions, FormGrid, Select, type Column } from "../../components/kit";
import { BoxRow, FigureLine, FigureTiles, Rows, SlimRow, Tag, Turn, type Tint } from "../../components/kit/blocks";
import { dateOnly, inr, price, qty as qtyText, signTone, signed } from "../../lib/format";
import { fundName, heldFor, kindName, planOf, type Benches, type FundLine } from "../../lib/myFunds";
import { CostDetail, costOf, ter, type CostsQuery } from "./FundCosts";
import { BehaviourDetail, behaviourOf, type BehaviourQuery } from "./FundBehaviour";

/* Your schemes: an outlined row for each, its figures on one strip; opened, eight figures of its own and, one press further, its redemptions, its costs, how it was
 * invested in and how it is taxed. Everything about a scheme is said here once (MF-1, RC2B-047). */

export type Kind = "equity" | "debt" | "hybrid" | "other";
export type Scheme = FundLine & {
  isin: string; amfi: string;
  kind: Kind; kind_auto: Kind; kind_basis?: "category" | "hint" | "name"; kind_set: boolean; nav_date: string | null; nav_source: "daily" | "statement" | null;
  xirr: number | null; realised: number | null;
  cost_unknown: boolean; short_units: number | null; short_sale?: number | null; elss_early_units?: number | null; held_days?: number | null; elss: { locked_units: number; next_free: string; all_free: string } | null; txns: number;
  fmv_2018: number | null; fmv_yours: boolean;
};
export type Sale = { key: string; bought: string; sold: string; qty: number; cost: number; sale: number; gain: number; term: "ST" | "LT"; gf: "applied" | "missing" | null; rate: number | null; kind?: Kind };
export type SaleIn = Sale & { fy: string };

// short enough for a narrow box (DG-026: "Equity-oriente"); the full meanings are listed at the foot of the page
export const KIND_SHORT: Record<Kind, string> = { equity: "Equity", debt: "Debt", hybrid: "35–65% equity", other: "Under 35% equity" };
export const rate = (r: number | null, slab?: boolean) => (r == null || slab ? "Slab" : `${+(r * 100).toFixed(2)}%`);
const tone = (v: number | null | undefined) => { const t = signTone(v); return t ? `k-${t}` : undefined; };
const times = (n: number) => `${n} time${n === 1 ? "" : "s"}`;
/** A folio in a row: a long one by its end, as statements do; the whole of it is in the opened row. */
const folioShort = (f: string) => (!f ? "no folio" : f.length > 8 ? `folio ending ${f.replace(/\s*\/\s*\d*$/, "").slice(-4)}` : `folio ${f}`);

/** A plan that pays its gains out: said in the row, whose short name leaves the plan and the option out (a "Dividend Yield" fund isn't one). */
const IDCW = /\bidcw\b|\bdividend\s+(payout|re-?invest\w*|option|plan)\b/i;
/** What a scheme's row says without being opened: the facts that make its figures not what they seem. */
export function flagsOf(s: Scheme, needsFmv: boolean): string[] {
  return [
    s.cost_unknown && "Some units have no known cost",
    (s.short_units ?? 0) > 0 && "Redeemed more than the statement shows bought",
    (s.elss_early_units ?? 0) > 0 && "ELSS units redeemed inside the lock-in",
    needsFmv && "Needs its 31 Jan 2018 NAV",
  ].filter((f): f is string => !!f);
}
/** Where the tax kind came from: yours, the category, the statement's own mark, or (RC3M-010) only words in the name, which is a guess. */
function kindBasis(s: Pick<Scheme, "kind_set" | "kind_basis">): string {
  if (s.kind_set) return "Set by you";
  if (s.kind_basis === "name") return "Guessed from the fund's name; change it if it is wrong";
  return s.kind_basis === "hint" ? "From your statement" : "From the category";
}

/** One figure of a scheme's strip, with the line under it. */
export interface Figure { key: string; label: string; of: (s: Scheme) => { value: ReactNode; note?: ReactNode; tone?: Tone } }
type Tone = "up" | "down" | "due";

export interface FundRowsProps {
  rows: Scheme[]; label: string; /** the figures picked under Columns, in their order */ figures: Figure[]; costs: CostsQuery; habits: BehaviourQuery; bench: Benches | null; tint: (kind: string) => Tint; asOf: string;
  sales: Map<string, SaleIn[]>; missing: Set<string>; gfFor: string; setKind: (key: string, kind: Kind | null) => void; setFmv: (key: string, nav: number | null) => void;
}
export function FundRows(p: FundRowsProps) {
  // a scheme with something to look at opens on its own; the reader's own press counts after that
  const [open, setOpen] = useState<Record<string, boolean>>({});
  return (
    <div className="mf-rows"><Rows label={p.label} scroll={p.rows.length > 8 ? 860 : undefined}>
      {p.rows.map((s) => {
        const flags = flagsOf(s, p.missing.has(s.key)), on = open[s.key] ?? flags.length > 0, plan = planOf(s, p.bench?.schemes[s.key]);
        return (
          <BoxRow key={s.key} testId="mf-scheme" icon="pie" tint={p.tint(kindName(s))} name={fundName(s.name)} open={on} onOpen={() => setOpen({ ...open, [s.key]: !on })}
            tags={plan ? <Tag tint={plan === "direct" ? "green" : "orange"}>{plan === "direct" ? "Direct" : "Regular"}</Tag> : undefined}
            actions={<><FigureLine label={`Figures, ${s.name}`} figures={p.figures.map((x) => ({ label: x.label, ...x.of(s) }))} /><Turn /></>}
            below={on ? <Opened {...p} s={s} /> : undefined}>
            {kindName(s)}{IDCW.test(s.name) ? ", IDCW" : ""}, {folioShort(s.folio)}{flags.length > 0 && <span className="k-down"> · {flags.join(" · ")}</span>}</BoxRow>);
      })}
    </Rows></div>);
}
type Part = "sales" | "cost" | "habits" | "tax";
function Opened({ s, costs, habits, sales, missing, gfFor, setKind, setFmv, asOf }: FundRowsProps & { s: Scheme }) {
  const [part, setPart] = useState<Part | null>(null), c = costOf(costs, s.key), b = behaviourOf(habits, s.key), sold = sales.get(s.key) ?? [], full = !!costs.c?.full;
  const first = s.held_days ? new Date(new Date(`${asOf.slice(0, 10)}T00:00:00Z`).getTime() - s.held_days * 86400000).toISOString().slice(0, 10) : null;
  const other = c?.plan === "regular" ? "Direct" : "Regular", less = c?.gap_year != null ? Math.abs(c.gap_year) : null, sip = b?.sip, days = new Set(sold.map((x) => x.sold)).size;
  const unlisted = !c && !!costs.c?.unmatched.some((u) => u.key === s.key);
  const parts: [Part, string, boolean][] = [["sales", "See redemptions", sold.length > 0], ["cost", "What it costs", !!c || unlisted], ["habits", "How you invested", !!b], ["tax", "Change how it is taxed", true]];
  return (
    <div className="mf-open">
      <p className="k-note" data-testid="mf-full-name">{s.name}</p>
      <p className="k-note" data-testid="mf-category">{s.category ? `Official category: ${s.category}` : "No category in the statement"}</p>
      <FigureTiles label={`What you hold in ${s.name}`} cols={4} tiles={[
        { icon: "layers", tint: "purple", label: "Units", value: qtyText(s.units), note: s.folio ? `folio ${s.folio}` : "no folio in the statement" },
        { icon: "line", tint: "blue", label: "NAV", value: price(s.nav, "INR"), note: s.nav_date ? `${dateOnly(s.nav_date)}${s.nav_source === "statement" ? ", from your statement" : ""}` : "none yet" },
        { icon: "receipt", tint: "blue", label: "Taxed as", value: KIND_SHORT[s.kind], note: kindBasis(s), testId: "mf-kind-basis" },
        full && c?.other_cost_year != null ? { icon: "coins", tint: "orange", label: `${other} plan would cost`, value: `${inr(c.other_cost_year)} a year`, note: less ? `${inr(less)} ${other === "Direct" ? "less" : "more"}` : "the same" }
          : c ? { icon: "coins", tint: "orange", label: "Its expense ratio", value: ter(c.ter), note: `as of ${dateOnly(c.ter_date)}` } : unlisted && { icon: "coins", tint: "grey", label: "Its expense ratio", value: "–", note: "not in the TER disclosure yet" },
        !!sip && { icon: "calendar", tint: "green", label: "SIP", value: `${sip.months_paid} month${sip.months_paid === 1 ? "" : "s"} paid`, note: `${sip.stopped ? "stopped" : "running"}, ${sip.months_missed ? `${sip.months_missed} missed` : "none missed"}` },
        b?.gap_pp != null && { icon: "clock", tint: "orange", label: "Your timing", value: `${signed(b.gap_pp, 1)} points`, tone: signTone(b.gap_pp), note: "against the fund's own return" },
        days > 0 && { icon: "swap", tint: "blue", label: "Redeemed", value: times(days), note: `matched to ${sold.length} purchase${sold.length === 1 ? "" : "s"}` },
        !!first && s.units > 0 && { icon: "clock", tint: "green", label: "Held longest", value: heldFor(s.held_days!), note: `first bought ${dateOnly(first)}` },
      ]} />
      {s.elss && <SlimRow icon="lock" tint="blue" name="ELSS lock-in">{qtyText(s.elss.locked_units)} units locked; the next free on {dateOnly(s.elss.next_free)}, all by {dateOnly(s.elss.all_free)}.</SlimRow>}
      {s.cost_unknown && <SlimRow icon="warn" tint="orange" name="Some units have no known cost">They have no purchase in the statement. A statement from your first investment fixes this.</SlimRow>}
      {/* DG-021: units redeemed with no purchase before them, and the sale value that isn't in the capital gains */}
      {(s.short_units ?? 0) > 0 && <SlimRow icon="warn" tint="orange" testId="mf-short" name="Redeemed more than the statement shows bought">{qtyText(s.short_units!)} units were redeemed with no purchase before them in your files{s.short_sale ? `, so ${inr(s.short_sale)} of sale value is left out of the capital gains` : ""}. A statement from your first investment fixes this.</SlimRow>}
      {/* DG-024: ELSS units redeemed inside their three-year lock-in */}
      {(s.elss_early_units ?? 0) > 0 && <SlimRow icon="warn" tint="orange" testId="mf-elss-early" name="ELSS units redeemed inside the lock-in">{qtyText(s.elss_early_units!)} ELSS units were redeemed within 3 years of buying them, inside the lock-in. Check the dates in your statement.</SlimRow>}
      {missing.has(s.key) && (
        <section className="mf-part" aria-label={`31 Jan 2018 NAV, ${s.name}`}>
          {/* DG-020: the year the sales are in is named, so the ask isn't under another year's tab */}
          <h3>Its NAV on 31 Jan 2018 is needed</h3>
          <p className="k-note">Units held on 31 Jan 2018 cost at least that day's NAV{gfFor ? `, for sales in ${gfFor}` : ""}. It couldn't be found for this scheme; enter it to use it.</p>
          <FmvRow onSave={(v) => setFmv(s.key, v)} />
        </section>)}
      {s.fmv_yours && <SlimRow icon="check" tint="green" name={`Your 31 Jan 2018 NAV of ${price(s.fmv_2018, "INR")} is used`} actions={<button type="button" className="btn quiet sm" onClick={() => setFmv(s.key, null)}>Clear it</button>} />}
      <div className="mf-do">{parts.filter((x) => x[2]).map(([id, name]) => <button key={id} type="button" className="btn quiet" aria-expanded={part === id} onClick={() => setPart(part === id ? null : id)}>{name}</button>)}</div>
      {part && <div className="mf-part">
        {part === "sales" && <SchemeSales sales={sold} name={s.name} />}
        {part === "cost" && <CostDetail q={costs} id={s.key} name={s.name} />}
        {part === "habits" && <BehaviourDetail q={habits} id={s.key} name={s.name} />}
        {part === "tax" && (
          <section aria-label={`How it is taxed, ${s.name}`}>
            <h3>Change how it is taxed</h3>
            <div className="mf-kind">
              <b className="k-small">Taxed as</b>
              <Select label={`How ${s.name} is taxed`} value={s.kind} onChange={(k) => setKind(s.key, k === s.kind_auto ? null : k as Kind)} options={(Object.keys(KIND_SHORT) as Kind[]).map((k) => ({ value: k, label: KIND_SHORT[k] }))} />
              <span className="k-note">{kindBasis(s)}</span>
            </div>
            <p className="k-note">Where your fund's documents say otherwise. What each kind means is under How these figures are made; the gains are worked out again at once.</p>
          </section>)}
      </div>}
    </div>);
}

function FmvRow({ onSave }: { onSave: (v: number | null) => void }) {
  const [v, setV] = useState("");
  return (
    <FormGrid onSubmit={(e) => { e.preventDefault(); if (Number(v) > 0) onSave(Number(v)); }}>
      <Field label="NAV on 31 Jan 2018" unit="₹" inputMode="decimal" placeholder="e.g. 42.15" value={v} onChange={(e) => setV(e.target.value)} />
      <FormActions><button type="submit" className="btn" disabled={!(Number(v) > 0)}>Save</button></FormActions>
    </FormGrid>
  );
}

/** The redemptions of one scheme matched to its purchases, every year in one table. */
function SchemeSales({ sales, name }: { sales: SaleIn[]; name: string }) {
  if (!sales.length) return null;
  const cols: Column<SaleIn & { i: number }>[] = [
    { key: "fy", header: "Year", rowHeader: true, cell: (r) => <>{r.fy}{r.gf === "applied" && <span className="k-note"> grandfathered</span>}{r.gf === "missing" && <span className="k-note k-down"> 31 Jan 2018 NAV missing</span>}</> },
    // site83 (owner, 20 Nov): nine columns ran past the opened scheme's row at 1000px ("Ga…" cut off): the two dates share a column (bought,
    // then sold under it) and the term its rate, so the table is the row's width with nothing cut
    { key: "held", header: "Bought, sold", numeric: true, cell: (r) => <>{dateOnly(r.bought)}<span className="k-sub-line">{dateOnly(r.sold)}</span></> },
    { key: "units", header: "Units", numeric: true, cell: (r) => qtyText(r.qty) },
    { key: "cost", header: "Cost", numeric: true, cell: (r) => inr(r.cost) },
    { key: "sale", header: "Sale", numeric: true, cell: (r) => inr(r.sale) },
    { key: "gain", header: "Gain or loss", numeric: true, cell: (r) => <span className={tone(r.gain)}>{inr(r.gain)}</span> },
    { key: "term", header: "Term", cell: (r) => <>{r.term === "LT" ? "Long" : "Short"}<span className="k-sub-line">{rate(r.rate)}</span></> },
  ];
  return (
    <section aria-label={`Sales, ${name}`}>
      <h3>Redemptions matched to purchases</h3>
      {/* TABLE-SWEEP: every redemption, none held back behind a "Show all" */}
      <DataTable label={`Redemptions matched to purchases, ${name}`} stack columns={cols} rows={sales.map((r, i) => ({ ...r, i }))} rowKey={(r) => String(r.i)} />
      <p className="k-note">Purchases are matched oldest first.</p>
    </section>
  );
}
