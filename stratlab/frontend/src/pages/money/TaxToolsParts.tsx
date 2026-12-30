import { useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { CardHead, EmptyState, FigureTable } from "../../components/kit";
import { Info } from "../../components/ui";
import { BoxRow, DATED, DateTile, FactBoxes, FigureLine, FigureTiles, GainBars, IndexBars, Rows, SlimRow, SplitBar, SumRow, Tag, type FigureTile, type Tint } from "../../components/kit/blocks";
import { Lock } from "../../components/Icons";
import { InputsPanel, type TaxInputs } from "../../components/TaxIncome";
import { AskTds, LinesTable, NothingYet, PaymentsTable, ReadStatement, usePaid, type PaidView } from "../../components/TaxesPaid";
import { b234Note } from "../../lib/advanceTax";
import { dateOnly, inr, money, qty as qtyText, signTone } from "../../lib/format";
import { fyLink } from "../../lib/fy";
import { fundName } from "../../lib/myFunds";
import { form } from "../../lib/taxForms";
import { cutOf, dateState, dueColumns, heldSoFar, inDays, partLines, STATE_NAME, type Advance, type Ahead, type Company, type DateState, type DivYear, type Dividends, type DueDate, type Ltcg, type LtLot, type Payable, type Schedule, type SoonLot } from "../../lib/taxTools";
import { usSharesNote } from "../../lib/usGains";
import "../../components/holdpic.css";
import "./taxtools.css";

/* What Tax tools' three tabs are made of (the approved design, 30 Dec 2026): a box for each due date, the year as one sum, the dividends by company, and the lots by the day each turns
 * long-term. Every figure is the server's (GET /money/advance-tax, /money/dividends, /money/ltcg). */

const usd = (v: number | null | undefined) => money(v, "USD", 2), signed = (v: number) => `${v > 0 ? "+" : ""}${inr(v)}`;
const plural = (n: number, one: string, many = `${one}s`) => `${n.toLocaleString("en-IN")} ${n === 1 ? one : many}`;
/** A thin bar of how much of a whole there is: the part in colour, the rest grey. */
const Part = ({ part, whole, tint, label, name, rest, thick }: { part: number; whole: number; tint: Tint; label: string; name: string; rest: string; thick?: boolean }) => {
  const pct = whole > 0 ? Math.round((Math.min(part, whole) / whole) * 100) : 0;
  return <div className="tt-track" data-thick={thick ? "" : undefined} role="img" aria-label={`${label}: ${name} ${pct}%, ${rest} ${100 - pct}%`}><SplitBar thin={!thick} label={label} of={whole} parts={[{ id: "part", name, value: Math.min(part, whole), tint }]} /></div>;
};

// ---------- advance tax ----------
export type DateRow = DueDate & { required: number; paid: number; status: string; short?: number; to_pay?: number; tolerated?: boolean; interest_234c?: number; interest_if_missed?: number };
const STATE_TINT: Record<DateState, Tint> = { done: "green", short: "red", passed: "grey", next: "orange", ahead: DATED.tax };
/** The year's due dates, a box each: its share, what is due by then, what was paid, and what is short with the interest on it. `known`: what was paid is known (the Pro amounts);
 * `due`: advance tax is due for the year, so a date can be short. `shown`: the columns picked. */
export function DueBoxes({ rows, shown, show, known, due, label }: { rows: DateRow[]; shown: Set<string>; show: string; known: boolean; due: boolean; label: string }) {
  const cols = dueColumns(rows, show), each = show === "each";
  if (!cols.some((c) => c.whole > 0 || c.part > 0) && known) return <EmptyState title="Nothing due on any date">The tax for {label} is {inr(0)} on what is entered so far, so no date has an instalment.</EmptyState>;
  return (
    <div className="tt-dates" role="list" aria-label={`Advance tax by date, ${label}`} data-testid="tools-dates">
      {rows.map((r, i) => {
        const st = dateState(r, known && due), c = cols[i], short = r.short ?? 0, late = r.interest_234c ?? 0, missed = r.interest_if_missed ?? 0;
        return (
          <div key={r.n} role="listitem" data-state={st}>
            <BoxRow lead={<DateTile date={r.date} tint={STATE_TINT[st]} />} name={STATE_NAME[st]} below={<div className="tt-due">
              {shown.has("req") && c.whole > 0 && <><span>{each ? "Due on the date" : "Due by then"}</span><strong>{inr(c.whole)}</strong></>}
              {known && shown.has("paid") && <>{c.whole > 0 && <Part label={`Paid by ${r.label}`} part={c.part} whole={c.whole} tint="blue" name="Paid" rest="Not paid" />}<span>{inr(c.part)} {each ? "paid since the date before" : "paid by then"}</span></>}
              {known && due && shown.has("short") && (st === "short" ? <b data-tone="down">{inr(short)} short</b> : st === "done" ? <b data-tone="up">{short > 0 ? `${inr(short)} short, within ${r.n === 0 ? "12%" : "36%"}` : "Paid in full"}</b>
                : (r.to_pay ?? 0) > 0 ? <b data-tone={st === "next" ? "due" : undefined}>{st === "next" ? `Pay ${inr(r.to_pay)}` : `${inr(r.to_pay)} left by then`}</b> : <b data-tone="up">Paid up to this date</b>)}
              {known && due && shown.has("int") && (r.status === "passed" ? <span>{late > 0 ? <><b data-tone="down">{inr(late)}</b> of 234C interest</> : "No 234C interest"}</span> : missed > 0 ? <span>{inr(missed)} of 234C interest if not paid</span> : null)}
            </div>}>{r.date.slice(0, 4)}{shown.has("share") ? `, ${r.pct >= 1 ? "all" : `${Math.round(r.pct * 100)}%`} of the tax` : ""}</BoxRow>
          </div>);
      })}
    </div>);
}

export type YearForm = "income" | "tds" | "paid";
type LeftProps = { v: Advance; /** the income entered, without the dividends */ other: number; saved: "new" | "old"; onSaved: (n: Advance) => void; onIncome: (fy: number, x: Omit<TaxInputs, "saved">) => Promise<void>; onOpen: (id: string) => void; exemption: ReactNode };
/** What is left for the year as one sum: the tax, what others cut, what you paid, the interest, and what is still to pay. The three entries behind it open in place under it. */
export function LeftForYear({ v, other, saved, onSaved, onIncome, onOpen, exemption }: LeftProps) {
  const held = usePaid(v as PaidView, (n) => onSaved(n as Advance)), { lines, paid, saving, save } = held, [doing, setDoing] = useState<YearForm | null>(null), s = v.schedule, st = v.standing;
  const button = (id: YearForm, text: string) => <button type="button" className="link tt-do" aria-expanded={doing === id} data-testid={`tools-${id}`} onClick={() => setDoing(doing === id ? null : id)}>{text}</button>;
  const cut = s ? s.tds + (s.tcs ?? 0) : 0, own = st ? st.advance + st.self_assessment : s?.paid ?? 0, extra = st ? st.interest + st.fee : 0, rounded = v.payable?.total;
  const head = st?.status === "refund" ? "Refund due" : "Still to pay", from = <Link className="link" to={fyLink("/tax-report", v.fy)}>tax report</Link>;
  const made = s && !v.empty ? [
    ...partLines(v.parts, other), ...((v.dividends_in_estimate ?? 0) > 0 ? [{ label: "Dividends counted in it", value: v.dividends_in_estimate! }] : [])].map((x) => ({ label: x.label, value: inr(x.value) })) : [];
  return (
    <div className="tt-left" data-testid={s && !v.empty ? "tools-left" : undefined}>
      <AskTds v={v as PaidView} held={held} />
      {s && st && !v.empty ? <SumRow label="What is left for the year" parts={[
        { label: head, value: inr(st.amount), testId: "tax-standing-sum", note: st.status === "to_pay" && rounded != null && Math.round(rounded) !== Math.round(st.amount) ? `${inr(rounded)} as the return rounds it` : st.running ? "for the whole year, so far" : "for the whole year" },
        { op: "=", label: "Tax for the year", value: inr(st.tax), note: <span className="tt-note"><span>an estimate, from your {from}</span>{v.income && button("income", "Your income")}</span> },
        { op: "−", label: "TDS and TCS", value: inr(cut), note: <span className="tt-note"><span>{v.tds_ask ? "none entered: was it cut on your salary?" : cut > 0 ? (s.tcs ? `${inr(s.tds)} of TDS, ${inr(s.tcs)} of TCS` : "as you entered it") : "none entered"}</span>{v.inputs && button("tds", cut > 0 ? "Edit" : "Add")}</span> },
        { op: "−", label: "Tax you paid", value: inr(own), note: <span className="tt-note"><span>{paid.length ? `${plural(paid.length, "payment")}${st.self_assessment > 0 ? `, ${inr(st.self_assessment)} of it self-assessment` : ""}` : "none entered"}</span>{v.inputs && button("paid", paid.length ? "Edit" : "Add")}</span> },
        (s.due || extra > 0) && { op: "+", label: st.fee ? "Interest and late fee" : "Interest", value: v.tds_ask ? "–" : inr(extra),
          note: v.tds_ask ? "once the TDS on your salary is entered" : st.fee ? `${inr(st.interest)} interest, ${inr(st.fee)} late fee` : st.running ? "so far, section 234C" : "sections 234A, 234B and 234C" },
      ]} /> : <>
        {v.empty && <NothingYet fy={v.fy} label={v.label} />}
        {(v.income || v.inputs) && <div className="tt-items" role="group" aria-label="Enter what the year is worked out on">
          {v.income && <SlimRow icon="coins" tint="blue" name="Your income" actions={button("income", v.income.saved ? "Edit" : "Add")}>{v.income.saved ? `${inr(other)} besides your trades` : "Not entered: the year is worked out on your trades alone"}</SlimRow>}
          {s && v.inputs && <SlimRow icon="receipt" tint="blue" name="TDS and TCS" actions={button("tds", cut > 0 ? "Edit" : "Add")}>{cut > 0 ? inr(cut) : "None entered"}</SlimRow>}
          {s && v.inputs && <SlimRow icon="wallet" tint="blue" name="Tax you paid" actions={button("paid", paid.length ? "Edit" : "Add")}>{own > 0 ? inr(own) : "None entered"}</SlimRow>}
        </div>}</>}
      {doing && <div className="hold-box tt-form" role="group" aria-label={doing === "income" ? "Your income" : doing === "tds" ? "TDS and TCS" : "Tax already paid"}>
        {doing === "income" && v.income && <InputsPanel key={`${v.fy}-${v.income.other}-${v.income.regime}`} y={{ fy: v.fy, label: v.label, inputs: { ...v.income, regime: saved } }} onSave={async (y, x) => { await onIncome(y, x); setDoing(null); }} />}
        {doing === "tds" && <LinesTable rows={lines} busy={saving} dividendTds={v.dividend_tds} onChange={(next, said) => save(next, paid, said)} />}
        {doing === "paid" && <PaymentsTable fy={v.fy} rows={paid} busy={saving} onChange={(next, said) => save(lines, next, said)} />}
      </div>}
      {s?.b234.applies && !v.empty && <SlimRow icon="warn" tint="red" testId="tools-234b" name={s.b234.to_today || s.b234.fully_paid ? `Interest (234B): ${inr(s.b234.interest)}` : `Pay late and ${inr(s.b234.interest)} more is added`}
        actions={<button type="button" className="link tt-do" onClick={() => onOpen("advance-working")}>See the working</button>}>
        {s.b234.to_today || s.b234.fully_paid ? b234Note(s.b234, inr) : `Interest (234B), ${b234Note(s.b234, inr)}`}</SlimRow>}
      {s && !v.empty && <FigureLine label={`What ${v.label}'s advance tax is made of`} figures={[...made,
        { label: "Advance tax for the year", value: s.due ? inr(s.net) : "None due", note: v.tds_ask ? "before the TDS on your salary" : s.due ? `less TDS, ${inr(s.paid)} paid so far` : `below ${inr(s.threshold)}` },
        s.due && { label: "Interest so far (234C)", value: v.tds_ask ? "–" : inr(s.interest_234c), tone: s.interest_234c > 0 && !v.tds_ask ? "down" as const : undefined, note: v.tds_ask ? "once the TDS is entered" : "on instalments already due" }]} />}
      {exemption}
    </div>);
}

/** The AIS or Form 26AS read in a box of its own: its lines go in with the ones entered. */
export function StatementDoor({ v, onSaved }: { v: Advance; onSaved: (n: Advance) => void }) { return <ReadStatement v={v as PaidView} held={usePaid(v as PaidView, (n) => onSaved(n as Advance))} />; }

/** This year's long-term exemption in one line, with the way to its own tab. */
export function ExemptionLine({ e, label, onOpen }: { e: Ltcg["exemption"] | undefined; label: string; onOpen: () => void }) {
  if (!e) return <BoxRow icon="shield" tint="green" name="Long-term exemption for the year">Adding up your sales…</BoxRow>;
  return (
    <BoxRow testId="tools-exemption" icon="shield" tint="green" name="Long-term exemption for the year" value={`${inr(e.left)} left`} onOpen={onOpen}
      below={<Part label={`Long-term exemption, ${label}`} part={e.used} whole={e.limit} tint="green" name="Used" rest="Left" />}>
      {inr(e.used)} of {inr(e.limit)} used. Long-term gains above it are taxed at 12.5%; yours this year are {inr(e.realised_lt_net)}.</BoxRow>);
}

/** DH-003: what a past year still needs, as one figure, with each line that makes it up. */
export function PayableCard({ p }: { p: Payable }) {
  return (
    <div className="tt-left">
      <CardHead title={`Payable now, ${p.label}`} level={3} info="The tax as the return rounds it, less the TDS and the advance and self-assessment tax you entered, plus interest under sections 234A (a late return), 234B and 234C, and the section 234F fee once the due date has passed. The whole is rounded to ₹10 as the return rounds it (section 288B)." />
      <div className="tt-pay">
        <BoxRow on lead={<DateTile date={p.due} tint="orange" year />} name={<strong className="tt-amount" aria-label="Payable now">{inr(p.total)}</strong>}>
          {/* the day is named, never "today" (owner, 29 Dec 2026) */}
          {p.past_due ? `As if paid and filed on ${dateOnly(p.on)}: the return's due date, ${dateOnly(p.due)}, has passed. Interest under sections 234A and 234B grows by 1% a month of the tax unpaid.`
            : `As if paid, and the return filed, by its due date, ${dateOnly(p.due)}. Each month after it adds interest under sections 234A and 234B.`}
          {p.refund > 0.5 ? ` TDS and tax paid are more than the tax by ${inr(p.refund)}.` : ""}</BoxRow>
        <FigureTable label="How the payable figure adds up" header="Line" valueHeader="Amount" noteHeader={null} rows={p.lines.map((l, i) => {
          // TABLE-SWEEP: the last line is the figure the lines add up to, so it reads as the total
          const total = i === p.lines.length - 1;
          return { key: l.label, label: total ? <b>{l.label}</b> : l.label, value: total ? <b>{inr(l.amount)}</b> : inr(l.amount) };
        })} />
      </div>
      {p.interest_held && <SlimRow icon="question" tint="orange" testId="payable-held" name="Before the TDS on your salary">No TDS is entered, so all of the salary's tax is in this figure and no interest is worked out yet. Answer it under What is left for the year.</SlimRow>}
      {/* Release 225: which of the law's tests need a return, from backend return_duty; never "no return is needed" from the income alone */}
      {p.return?.text && <SlimRow icon="doc" tint="purple" testId="payable-return" name={`Return for ${p.label}`}>{p.return.text}.</SlimRow>}
    </div>);
}

/** The advance tax worked out, step by step, and then what is still to pay. */
export function Working({ s, v }: { s: Schedule; v: Advance }) {
  const steps = v.tds_ask ? s.steps.slice(0, 1) : s.steps, rest = v.standing?.steps ?? [];
  return (
    <div className="tt-left">
      <FactBoxes label="How the advance tax is worked out" facts={steps.map((text) => ({ icon: /^By /.test(text) ? "calendar" : /234B/.test(text) ? "percent" : "scale", tint: /Short by|234B/.test(text) ? "orange" : "blue", text }))} />
      {rest.length > 0 && <><h3 className="k-sub">What is still to pay</h3><FactBoxes label="How still to pay is worked out" facts={rest.map((text, i) => ({ icon: (["receipt", "wallet", "scale", "percent", "check"] as const)[Math.min(i, 4)], tint: "green", text }))} /></>}
    </div>);
}

// ---------- dividends ----------
/** The year's dividends in figures: what came, by market, the tax cut from it, and what is still coming. */
export function DividendFigures({ y, ahead, aheadTotal }: { y: DivYear; ahead: Ahead[]; aheadTotal: number }) {
  const t = y.tds;
  return (
    <FigureTiles label={`Dividends, ${y.label}`} testId="tools-picture" tiles={[
      { label: "Dividend income", value: <span aria-label="Dividend income">{inr(y.total)}</span>, on: true, note: `${plural(y.count, "payment")} from ${plural(y.companies_count, "company", "companies")}${!y.us && t.threshold == null ? ", exempt that year" : ""}` },
      // RC2B-046: with no US dividends the Indian total is the income above, the same figure twice
      ...(y.us ? [{ label: "Indian companies", value: inr(y.india_total), note: t.threshold != null ? `TDS above ${inr(t.threshold)} a company` : "Exempt that year" }] : []),
      !y.locked && t.threshold != null && { label: "TDS expected", value: inr(t.expected), note: <>{t.companies_over ? `${plural(t.companies_over, "company", "companies")} over the threshold` : `cut above ${inr(t.threshold)} a company`}{t.in_file != null ? `, ${inr(t.in_file)} in your file` : ""} <Info label="About TDS on dividends">A company cuts {+(y.tds.rate * 100).toFixed(2)}% TDS (20% without a PAN) from a resident once its dividends to you in the year are over the threshold, on the whole amount: {inr(t.threshold)} for {y.label} under {t.section}.{y.tds.note ? ` ${y.tds.note}` : ""} Form 26AS or the AIS shows what was actually cut.</Info></> },
      !y.locked && y.us && { label: "US dividends", value: inr(y.us.gross), note: usd(y.us.gross_usd) },
      !y.locked && y.us && { label: "US tax withheld", value: inr(y.us.withheld), note: <>{usd(y.us.withheld_usd)}, can be claimed back in part <Info label="About US dividends">The US withholds 25% under the India-US tax treaty (with a W-8BEN). In India the dividend is taxed at your slab rate, and the US tax can be claimed as a foreign tax credit, up to the Indian tax on that income, by filing {form("ftc", y.fy)} by the end of the assessment year (31 March {y.fy + 2}; Rule 128(9)).</Info></> },
      { label: "Still coming", value: ahead.length ? inr(aheadTotal) : "None", note: ahead.length ? plural(ahead.length, "ex-date") + " ahead" : "No ex-date is known yet" },
    ]} />);
}

const research = (c: "IN" | "US", s: string) => `/research/${c}/${encodeURIComponent(s)}`;
/** Each company's dividends of the year, a bar on one scale; its payments, its dollars and the tax cut from it beside them. */
export function CompanyRows({ rows, shown, label }: { rows: Company[]; shown: Set<string>; label: string }) {
  const most = Math.max(...rows.map((c) => c.amount), 1);
  const cut = (c: Company) => (c.country === "US" ? shown.has("us") && `US tax ${usd(c.withheld_usd)}${c.withheld != null ? ` (${inr(c.withheld)})` : ""}` : shown.has("tds") && (cutOf(c) > 0 ? `TDS ${inr(cutOf(c))}` : "no TDS"));
  return (
    <div className="tt-list" data-testid="dividend-bars"><Rows label={`Dividends by company, ${label}`} scroll={rows.length > 9 ? 700 : undefined}><div role="list" className="tt-items">
      {rows.map((c) => (
        <div key={`${c.country}:${c.symbol}`} role="listitem" title={c.name || undefined}><BoxRow name={c.symbol} to={research(c.country, c.symbol)} tags={c.country === "US" ? <Tag tint="teal">US</Tag> : undefined}
          value={shown.has("amt") ? inr(c.amount) : undefined} under={cut(c) || undefined} below={shown.has("amt") ? <Part label={`${c.symbol}'s part of the largest`} part={c.amount} whole={most} tint={DATED.dividend} name={c.symbol} rest="Less than the largest" /> : undefined}>
          {[shown.has("n") && plural(c.count, "payment"), shown.has("last") && `last on ${dateOnly(c.last)}`, shown.has("amt") && c.amount_usd != null && usd(c.amount_usd)].filter(Boolean).join(", ")}</BoxRow></div>))}
    </div></Rows></div>);
}

const cur = (c: string) => (c === "USD" ? "USD" as const : "INR" as const);
/** The dividends declared whose ex-date hasn't come, and the years so far as bars. */
export function StillComing({ v, fy }: { v: Dividends; fy: number }) {
  const years = v.years.filter((y) => y.count > 0).sort((a, b) => b.fy - a.fy);
  return (
    <div className="tt-left">
      {v.ahead.length > 0 && <><p className="k-note">{inr(v.ahead_total)} at the shares you hold now. Not counted in the year until paid.</p>
        <Rows label="Dividends declared, ex-date ahead" scroll={v.ahead.length > 6 ? 430 : undefined}>{v.ahead.map((a, i) => (
          <BoxRow key={`${a.symbol}:${a.ex_date}:${i}`} testId="dividend-ahead" lead={<DateTile date={a.ex_date} tint={DATED.dividend} />} name={a.symbol} value={money(a.amount, cur(a.currency), 0)}>
            {a.label ?? "Dividend"}, {money(a.per_share, cur(a.currency), 2)} a share, {plural(a.qty, "share")}</BoxRow>))}</Rows></>}
      {years.length > 1 && <section aria-label="By financial year">{v.ahead.length > 0 && <h3 className="k-sub">By financial year</h3>}
        <IndexBars label="Dividends by financial year" testId="dividend-years" rows={years.map((y) => ({ id: String(y.fy), name: y.label, value: y.total, text: inr(y.total), tint: DATED.dividend, own: y.fy === fy }))} /></section>}
      {!v.ahead.length && <p className="k-note">No ex-date is known yet for the shares you hold.</p>}
    </div>);
}

/** Whether the year's dividends are in the estimate, in words, and what else the figure is and isn't. */
export function DividendNotes({ y }: { y: DivYear }) {
  const estimate = <Link className="link" to={fyLink("/tax-report", y.fy)}>total tax estimate</Link>;
  return (
    <FactBoxes label="About these dividends" facts={[
      { icon: y.include && y.taxed ? "check" : "receipt", tint: y.include && y.taxed ? "green" : "grey", text: y.taxed ? (y.include
        ? <>Counted in the {estimate} as income from other sources, at your slab rate.</>
        : <>Not counted in the <Link className="link" to={fyLink("/tax-report", y.fy)}>total tax estimate</Link>{y.source === "estimated" ? " until you include it" : ""}.</>)
        : "Dividends were exempt in your hands before FY 2020-21 (the company paid dividend distribution tax)." },
      { icon: "calendar", tint: "blue", text: <>Added up by financial year, each payment in the year of its record date. <Link className="link" to="/holdings">My Holdings</Link> shows the last 12 months instead, a different slice of the same dividends.</> },
      y.source === "files" && y.estimate_total != null && { icon: "scale", tint: "purple", text: <>From your holdings, the estimate for {y.label} is {inr(y.estimate_total)}.</> },
      !!y.ais_note && { icon: "doc", tint: "gold", text: y.ais_note },
      y.unpriced > 0 && { icon: "warn", tint: "orange", text: <>{y.unpriced} US payment{y.unpriced === 1 ? " isn't" : "s aren't"} counted: the dollar rate isn't available right now.</> },
    ]} />);
}

// ---------- tax-free gains ----------
// a locked figure is "–" with the lock, never a 0 that reads as a fact (DP2-003)
const lockedFig = (label: string): FigureTile => ({ label, value: <span aria-label={`${label}: on the Pro plan`}><Lock />–</span>, note: "On the Pro plan" });
/** The year's exemption as one bar, used and left, then the gains realised, the lots held long enough and the ones turning. */
export function ExemptionCard({ v }: { v: Ltcg }) {
  const ex = v.exemption, realised = ex.realised_us_lt_net != null ? "Long-term gains realised, Indian shares and funds (net)" : "Long-term gains realised (net)";
  return (
    <div className="tt-left">
      <div data-testid="tools-exemption" className="tt-meter">
        <FigureLine label={`Long-term exemption, ${v.label}`} figures={[
          { label: "Used by gains realised", value: <span aria-label="Exemption used">{inr(ex.used)}</span>, note: `of ${inr(ex.limit)}` },
          { label: `Left until 31 March ${v.fy + 1}`, value: inr(ex.left), tone: ex.left > 0 ? "up" : undefined, note: "it doesn't carry forward to next year" }]} />
        <Part thick label={`Long-term exemption, ${v.label}`} part={ex.used} whole={ex.used + ex.left} tint="green" name="Used" rest="Left" />
      </div>
      <FigureTiles label={`Long-term gains and open lots, ${v.label}`} cols={3} tiles={[
        { label: realised, value: inr(ex.realised_lt_net), tone: signTone(ex.realised_lt_net), note: `Short-term ${inr(ex.realised_st_net)}. Above the exemption, taxed at 12.5%` },
        v.open_lt ? { label: "Open long-term lots", value: v.open_lt.lots, note: `Unrealised gains ${inr(v.open_lt.gains)}${v.open_lt.losses < 0 ? `, losses ${inr(v.open_lt.losses)}` : ""}` } : lockedFig("Open long-term lots"),
        v.soon_counts ? { label: "Turning long-term soon", value: v.soon_counts["90"], note: `${v.soon_counts["30"]} in 30 days, ${v.soon_counts["60"]} in 60, ${v.soon_counts["90"]} in 90` } : lockedFig("Turning long-term soon"),
      ]} />
      {ex.realised_us_lt_net != null && <p className="k-small k-muted" data-testid="ltcg-us-apart">{usSharesNote(ex.realised_us_st_net, ex.realised_us_lt_net, inr)} The exemption is for Indian shares and equity funds only.</p>}
    </div>);
}

const unit = (v: Ltcg, key: string) => (v.names[key]?.mf ? "unit" : "share");
/** A lot in one line: when it was bought, how many, its cost for tax and what it is worth, by the columns picked. */
const lotSays = (r: LtLot, shown: Set<string>, one: string) => [shown.has("b") && `Bought ${dateOnly(r.bought)}`, shown.has("q") && `${qtyText(r.qty)} ${one}${r.qty === 1 ? "" : "s"}`, shown.has("c") && `cost ${inr(r.cost)}`, shown.has("v") && `now ${inr(r.value)}`].filter(Boolean).join(", ").replace(/^./, (c) => c.toUpperCase());
const tags = (r: LtLot) => (r.grandfathered || r.bonus ? <>{r.grandfathered && <Tag>grandfathered</Tag>}{r.bonus && <Tag>bonus</Tag>}</> : undefined);

/** The lots still short-term, by the day each turns long-term, with how much of the twelve months is behind it. */
export function SoonRows({ v, rows, shown, name, within }: { v: Ltcg; rows: SoonLot[]; shown: Set<string>; name: (k: string) => string; within: string }) {
  if (!rows.length) return <EmptyState title={`Nothing turns long-term in ${inDays(within)}`}>No open lot turns long-term in {inDays(within)}.</EmptyState>;
  return (
    <Rows label="Lots turning long-term" scroll={rows.length > 7 ? 620 : undefined}><div role="list" className="tt-items" data-testid="tools-soon">
      {rows.map((r, i) => { const h = heldSoFar(r); return (
        <div key={`${r.key}${r.bought}${r.qty}-${i}`} role="listitem" title={r.text}><BoxRow lead={<DateTile date={r.long_from} tint={r.gain < 0 ? "red" : "green"} />} name={fundName(name(r.key))} tags={tags(r)} value={shown.has("g") ? signed(r.gain) : undefined} tone={signTone(r.gain) || undefined} under={shown.has("d") ? plural(r.days_left, "day") + " left" : undefined}
          below={<Part label={`${name(r.key)}, held so far`} part={h.gone} whole={h.gone + h.left} tint={r.gain < 0 ? "red" : "green"} name="Days held" rest="Days left" />}>{lotSays(r, shown, unit(v, r.key))}</BoxRow></div>); })}
    </div></Rows>);
}
/** The lots held for more than twelve months, with the gain or loss on each at the latest price. */
export function LongRows({ v, rows, shown, name }: { v: Ltcg; rows: LtLot[]; shown: Set<string>; name: (k: string) => string }) {
  return (
    <Rows label="Open long-term lots" scroll={rows.length > 8 ? 620 : undefined}><div role="list" className="tt-items" data-testid="tools-long">
      {rows.map((r, i) => <div key={`${r.key}${r.bought}${r.qty}-${i}`} role="listitem" title={r.text}><BoxRow name={fundName(name(r.key))} to={v.names[r.key]?.mf ? undefined : research("IN", r.key)} tags={tags(r)} value={shown.has("g") ? signed(r.gain) : undefined} tone={signTone(r.gain) || undefined}>{lotSays(r, shown, unit(v, r.key))}</BoxRow></div>)}
    </div></Rows>);
}
/** Every open lot on one scale: gains right of the line, losses left. */
export function EveryLot({ v, lots, name }: { v: Ltcg; lots: (LtLot & { term: "LT" | "ST" })[]; name: (k: string) => string }) {
  return <GainBars label="Open lots, gain or loss today" testId="tools-lots" scroll={lots.length > 14 ? 620 : undefined} rows={lots.map((r, i) => ({ id: `${r.key}-${i}`, name: fundName(name(r.key)), to: v.names[r.key]?.mf ? undefined : research("IN", r.key), sub: `Bought ${dateOnly(r.bought)}, ${r.term === "LT" ? "long-term" : "short-term"} today`, value: r.gain, text: signed(r.gain) }))} />;
}
