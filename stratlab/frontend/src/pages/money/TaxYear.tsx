import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Meter } from "../../components/kit";
import { Box, BoxRow, DateTile, FigureLine, FigureTiles, ShareBoxes, SlimRow, SplitBar, SumRow, Turn, type SharePart, type Tint } from "../../components/kit/blocks";
import type { Age } from "../../components/TaxIncome";
import { api } from "../../lib/api";
import { dateOnly, inr, signTone } from "../../lib/format";
import { fyLink } from "../../lib/fy";
import { regimesSaid, type TaxYear } from "../../lib/moneyHome";
import { gainBars } from "../../lib/taxPicture";
import { incomeMissing, lossLines, nextPayment, notCounted, rateText, REGIME, type AdvanceYear, type Bucket, type Payable, type RegimeSum, type Year } from "../../lib/taxReport";
import { gainLabel, usSharesNote } from "../../lib/usGains";
import "./tax.css";

/* The two cards at the top of the tax report (30 Dec 2026): the year's tax as one sum with the next payment beside it, and how the year's gains are taxed, a box for each rate.
 * Every figure is the server's (GET /tax, GET /money/advance-tax); nothing about the tax is worked out here. */

const AGE_TEXT: Record<Age, string> = { below60: "below 60", "60to79": "60 to 79", "80plus": "80 or more" };

/** Tax tools' own answer for the year, for its next date and what is paid; read again whenever the year's tax changes. Only the year running and the one being filed have one. */
export function useAdvanceYear(fy: number | null, stamp: string): AdvanceYear | null {
  const [v, setV] = useState<AdvanceYear | null>(null);
  useEffect(() => {
    let live = true;
    setV(null);
    if (fy == null) return;
    // it is beside the year's tax: if it can't be read, the card says nothing rather than an error over the whole page
    api<AdvanceYear>(`/money/advance-tax?fy=${fy}`).then((a) => live && setV(a)).catch(() => undefined);
    return () => { live = false; };
  }, [fy, stamp]);
  return v?.fy === fy ? v : null;
}

/** What is paid next: the date's tile, the amount and what it is after, and the press opens the taxes paid. */
function NextToPay({ y, payable, next, onPaid }: { y: Year; payable: Payable | null; next: ReturnType<typeof nextPayment>; onPaid: () => void }) {
  const row = { onOpen: onPaid, actions: <Turn /> }, amount = (v: number) => <strong className="tx-amount">{inr(v)}</strong>;
  if (payable && !payable.locked && payable.total != null) {
    const paid = (payable.tds ?? 0) + (payable.tcs ?? 0) + (payable.advance ?? 0) + (payable.self_assessment ?? 0);
    if (!(payable.total > 0.5)) return <BoxRow testId="tax-payable" icon="check" tint="green" name={payable.refund ? "Refund due" : "Nothing left to pay"} value={payable.refund ? inr(payable.refund) : undefined} onOpen={onPaid} actions={<Turn />}>{payable.refund ? "More was paid than the year's tax" : `${inr(paid)} paid for ${y.label}`}</BoxRow>;
    return (
      <BoxRow {...row} testId="tax-payable" lead={payable.due ? <DateTile date={payable.due} tint="orange" /> : undefined} name={payable.interest_held ? "Payable now, before the TDS on your salary" : "Payable now, with interest"}>
        {amount(payable.total)}{payable.interest_held ? <>All of your salary's tax is still in it: enter the TDS your employer cut</>
          // Release 225: income within the exemption limit is one of the law's tests, so it is said as that, never "no return is needed"
          : payable.return_needed === false && payable.return?.text ? <>Less TDS and tax paid</>
          // RC2B-003: the late fee is named beside the interest when the figure holds one; the day is named, never "today" (owner, 29 Dec 2026)
          : <>Less TDS and tax paid, plus 234A, 234B and 234C{payable.fee_234f ? " and the 234F late fee" : ""}{payable.due ? `, as if paid by ${dateOnly(payable.past_due ? payable.on ?? payable.due : payable.due)}` : ""}</>}</BoxRow>);
  }
  if (!next) return null;
  return (
    <BoxRow {...row} testId="tax-next" lead={<DateTile date={next.date} tint="orange" />} name="Next to pay">
      {amount(next.amount)}{next.share != null ? `${Math.round(next.share * 100)}% of the year's tax by ${next.by}, before TDS and what you paid` : next.ask ? "Before the TDS on your salary: say if it was cut" : (next.paid ?? 0) > 0 ? `${inr(next.paid)} paid so far` : `Advance tax by ${next.by}, none paid so far`}</BoxRow>);
}

/** What the headline tax leaves out, beside it (P1-9, P2-13): a sale with no purchase, and a salary not entered. */
function Missing({ y, onIncome }: { y: Year; onIncome: () => void }) {
  const n = y.not_counted?.sales ?? 0;
  if (!n && y.inputs.saved) return null;
  return (
    <SlimRow icon="warn" tint="orange" testId="tax-head-missing" name={n > 0 ? notCounted(n) : "Without your salary or other income"}
      actions={<>{n > 0 && <a className="btn quiet sm" href="#tax-check">Which</a>}{!y.inputs.saved && <a className="btn quiet sm" href="#tax-inputs" onClick={onIncome}>Add your income</a>}</>}>
      {n > 0 ? (y.inputs.saved ? "Their gain isn't in this tax." : <>Your salary and other income aren't entered either. {incomeMissing(y, inr)}</>) : incomeMissing(y, inr)}</SlimRow>);
}

const under = (r: RegimeSum | null | undefined, label: string) => (r ? [
  { label: "Tax at the slabs", value: inr(r.slab_tax) }, { label: "On your gains", value: inr(r.special_tax) }, (r.rebate ?? 0) > 0 && { label: "87A rebate", value: inr(-(r.rebate ?? 0)) },
  (r.surcharge ?? 0) > 0 && { label: "Surcharge", value: inr(r.surcharge) }, { label: "Cess, 4%", value: inr(r.cess) }, { label, value: inr(r.total) }] : []);

export interface YearProps { y: Year; payable: Payable | null; advance: AdvanceYear | null; /** the regime looked at when it isn't the person's own */ other: "new" | "old" | null; onIncome: () => void; onOpen: (id: string, part?: string) => void }
/** The year's tax: on the income plus on the sales, and the next payment; under it, which regime costs less and whatever the total leaves out. */
export function YourTax({ y, payable, advance, other, onIncome, onOpen }: YearProps) {
  const t = y.total, [both, setBoth] = useState(false), o = y.other_regime, look = other && o?.regime === other ? o : null;
  const rounds = t.rounded != null && t.rounded.tax !== Math.round(t.total), next = nextPayment(advance), said = regimesSaid(y as unknown as TaxYear);
  const slot = (payable && !payable.locked && payable.total != null) || next ? <NextToPay y={y} payable={payable} next={next} onPaid={() => onOpen("tax-paid")} /> : null;
  // RC2B-004: the rounded line only when the return rounds it to something else
  const note = rounds && t.rounded ? `${inr(t.rounded.tax)} as the return rounds it (sections 288A and 288B${t.sections ? " of the 1961 Act" : ""})` : "an estimate so far";
  const div = (t.income as { dividends?: number } | undefined)?.dividends ?? 0;
  const parts = !t.available ? [{ label: "Tax on these sales", value: inr(y.tax_with_cess), note: "With 4% cess, before your other income" }]
    : look ? [{ label: `Estimated tax, ${REGIME[look.regime].toLowerCase()}`, value: inr(look.total), note: `${REGIME[t.regime]}, your own choice: ${inr(t.total)}`, testId: "tax-year-total" },
      { op: "=" as const, label: "Tax at the slabs", value: inr(look.slab_tax), note: "on your income" }, { op: "+" as const, label: "On your gains", value: inr(look.special_tax), note: "at their own rates" },
      (look.rebate ?? 0) > 0 && { op: "−" as const, label: "87A rebate", value: inr(look.rebate) }, { op: "+" as const, label: "Surcharge and cess", value: inr((look.surcharge ?? 0) + (look.cess ?? 0)) }]
    : [{ label: `Estimated tax for ${y.label}`, value: inr(t.total), note, testId: "tax-year-total" },
      { op: "=" as const, label: "On your income", value: inr(t.parts?.other), note: y.inputs.saved ? `on ${inr(y.inputs.other)}${div > 0 ? ` and ${inr(div)} of dividends` : ""}` : div > 0 ? `on ${inr(div)} of dividends` : "none entered yet" },
      { op: "+" as const, label: "On your sales", value: inr(t.parts?.capital_gains), note: `${y.count} sale${y.count === 1 ? "" : "s"}, with its cess` },
      Math.round(t.parts?.intraday ?? 0) !== 0 && { op: "+" as const, label: "On intraday", value: inr(t.parts.intraday), note: "at your slab rate" },
      Math.round(t.parts?.fno ?? 0) !== 0 && { op: "+" as const, label: "On F&O", value: inr(t.parts.fno), note: "at your slab rate" }];
  return (
    <div className="tx-year">
      {/* beside the sum while the sum is three boxes, under it when it has more */}
      <div className="tx-head" data-slot={!slot ? undefined : parts.filter(Boolean).length > 3 ? "under" : "beside"}><SumRow label={`Tax for ${y.label}`} parts={parts} />{slot && <div className="tx-next">{slot}</div>}</div>
      {t.available && <p className="k-note">{REGIME[t.regime]} · {y.inputs.resident ? "resident" : "non-resident"}, aged {AGE_TEXT[y.inputs.age ?? "below60"]}{t.rebate > 0 ? ` · 87A rebate ${inr(t.rebate)}` : ""}{t.surcharge > 0 ? ` · surcharge ${inr(t.surcharge)}` : ""} · cess {inr(t.cess)}{!y.inputs.saved ? " · no other income entered yet" : ""}. Only you can see this page.</p>}
      {!t.available && <p className="k-small k-muted">{t.reason}</p>}
      <Missing y={y} onIncome={onIncome} />
      {said && o && <SlimRow icon={said.less === t.regime ? "check" : "scale"} tint={said.less === t.regime ? "green" : "orange"} testId="tax-regimes" name={said.by < 0.5 ? "Both regimes come to the same" : `The ${said.less} regime costs you less`} actions={<button type="button" className="btn quiet sm" aria-expanded={both} onClick={() => setBoth(!both)}>{both ? "Hide both" : "See both"}</button>}>
        {said.by < 0.5 ? `${inr(t.total)} on the same figures${o.regime === "old" || t.regime === "old" ? ", with the deductions entered, if any" : ""}` : `The ${said.other} one comes to ${inr(said.otherTotal)} on the same figures, ${inr(said.by)} more${y.inputs.deductions ? ` (the old regime with your ${inr(y.inputs.deductions)} of deductions)` : ""}. ${said.less === t.regime ? "" : "Change it under Your income."}`}</SlimRow>}
      {both && o && <div className="tx-both">{[t as RegimeSum, o].map((r) => <section key={r.regime} aria-label={REGIME[r.regime]}><h3 className="k-sub">{REGIME[r.regime]}{r.regime === t.regime ? ", yours" : ""}</h3><FigureLine label={`${REGIME[r.regime]}, line by line`} figures={under(r, "Tax for the year")} /></section>)}</div>}
      {(y.dividends_left_out ?? 0) > 0 && (
        /* a box like the others here, its button quiet: the page's one filled button is Upload trades */
        <div role="note" aria-label="Dividends left out"><SlimRow icon="warn" tint="orange" name={`Dividends of ${inr(y.dividends_left_out)} in ${y.label} are not counted in this total.`}
          actions={<Link className="btn quiet sm" to={fyLink("/money/tax-tools", y.fy)}>Include them in Tax tools</Link>}>They are taxable income; the total counts them once you include them in Tax tools.</SlimRow></div>)}
      {t.confirmed === false && <SlimRow icon="warn" tint="orange" name="Rules for this year not yet confirmed">The figures repeat the year before until they are checked against the Finance Act.</SlimRow>}
      {/* the Act's renumbering is said once, in the working, not here as well (LIVE9B-018: printed twice on the page) */}
      {t.available && (t.notes ?? []).filter((n) => !/not yet confirmed/.test(n) && !/Income-tax Act, 2025/.test(n)).map((n) => <SlimRow key={n} icon="question" tint="blue" name="Note">{n}</SlimRow>)}
      {t.available && (t.carry_forward.speculative > 0 || t.carry_forward.business > 0) && (
        <SlimRow icon="line" tint="orange" name="To carry forward">{t.carry_forward.speculative > 0 && <>Intraday (speculative) loss <b className="k-down">{inr(t.carry_forward.speculative)}</b> (4 years, against speculative income only)</>}{t.carry_forward.speculative > 0 && t.carry_forward.business > 0 && "; "}{t.carry_forward.business > 0 && <>business loss <b className="k-down">{inr(t.carry_forward.business)}</b> (8 years, against business income)</>}. Only if the return is filed by its due date.</SlimRow>)}
      {y.filing.length > 0 && <SlimRow icon="doc" tint="purple" name="Which return, and whether a tax audit applies" actions={<button type="button" className="btn quiet sm" onClick={() => onOpen("tax-fno", "tax-filing")}>See it</button>}>You have intraday or F&amp;O results this year, so the return differs.</SlimRow>}
      {payable && !payable.locked && payable.return_needed === false && payable.return?.text && <SlimRow icon="question" tint="blue" name="Do you have to file a return?">{payable.return.text}</SlimRow>}
      {payable?.locked && <SlimRow icon="lock" tint="gold" testId="tax-payable-locked" name={`What is still payable is on the ${payable.plan ?? "Pro"} plan`} actions={<Link className="btn quiet sm" to={fyLink("/money/tax-tools", y.fy) + "&tab=advance"}>Tax tools</Link>}>With your TDS and payments taken off and the interest under sections 234A, 234B and 234C added.</SlimRow>}
    </div>);
}

const PART: Record<string, Tint> = { off: "red", free: "green", taxed: "blue", used: "grey", left: "orange" };
/** A rate's box: "Short-term gains", and the rest of its name (whose, from when, at what rate) beside it. */
function headOf(b: Bucket): { title: string; note?: string } {
  if (/^(loss_|bf_)/.test(b.key)) return { title: b.label };
  const [, first, rest] = b.label.match(/^((?:Short|Long)-term),?\s*(.*)$/) ?? [];
  if (!first) return { title: b.label };
  return { title: `${first} gains`, note: `${rest}${/%|slab/.test(rest) ? "" : `${rest ? ", " : ""}${rateText(b.rate, b.slab)}`}` };
}
/** How the year's gains are taxed: what the gains came to, then a box for each rate with its tax and what its gains are made of, and one for each loss. */
export function GainsTaxed({ y }: { y: Year }) {
  const lines = [...y.buckets, ...lossLines(y)], bars = gainBars(y.buckets, lossLines(y)), net = y.stcg.net + y.ltcg.net, by = (k: string) => lines.find((b) => b.key === k)!;
  return (
    <div className="tx-gains">
      <FigureTiles label={`Gains in ${y.label}`} cols={5} testId="tax-gain-figures" tiles={[
        y.count > 0 && { label: "Gains less losses", value: inr(net), tone: signTone(net), note: `${inr(y.stcg.net)} short-term, ${inr(y.ltcg.net)} long-term${y.foreign ? ", without US shares" : ""}` },
        { label: gainLabel("st", !!y.foreign), value: inr(y.stcg.net), tone: signTone(y.stcg.net), note: `${inr(y.stcg.gains)} gains · ${inr(y.stcg.losses)} losses` },
        { label: gainLabel("lt", !!y.foreign), value: inr(y.ltcg.net), tone: signTone(y.ltcg.net), note: `${inr(y.ltcg.gains)} gains · ${inr(y.ltcg.losses)} losses` },
        { label: "Long-term exemption used", value: inr(y.exemption.used), note: `of ${inr(y.exemption.limit)}${y.exemption.limit ? ` · ${inr(y.exemption.left)} left` : ""}`, under: y.exemption.limit > 0 && y.exemption.used > 0 && <Meter pct={Math.max(0, Math.min(100, (y.exemption.used / y.exemption.limit) * 100))} /> },
        y.buckets.length > 0 && { label: "Tax on these sales", value: inr(y.tax_with_cess), note: "With 4% cess, before your other income", testId: "tax-on-sales" },
      ]} />
      {bars.length > 0 && <div className="tx-rates" data-testid="tax-bars" role="list" aria-label="Gains by rate">
        {bars.map((b) => { const h = headOf(by(b.id)), parts: SharePart[] = b.parts.map((p) => ({ id: p.id, name: p.name.replace(/^\S+ /, "").replace(/^./, (c) => c.toUpperCase()), value: p.value, text: inr(p.value), tint: PART[p.id] })); return (
          <div key={b.id} role="listitem"><Box title={h.title} note={h.note} label={by(b.id).label} tools={<b className="tx-tax">{b.end}</b>}><SplitBar parts={parts} label={by(b.id).label} /><ShareBoxes parts={parts} cols={parts.length > 2 ? 3 : 2} label={`What ${by(b.id).label} is made of`} /></Box></div>); })}
      </div>}
      {y.foreign && <p className="k-small k-muted" data-testid="tax-us-apart">{usSharesNote(y.foreign.st.net, y.foreign.lt.net, inr)} Their tax is added in the year's total tax estimate; Funds and US shares has each sale.</p>}
    </div>);
}
