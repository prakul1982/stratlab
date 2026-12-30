import { useEffect, useState } from "react";
import { api } from "../lib/api";
import { useApp } from "../lib/app";
import { dateOnly, inr } from "../lib/format";
import { track } from "../lib/analytics";
import { fyLink } from "../lib/fy";
import { roundedSaid } from "../lib/taxTools";
import { rupees } from "../lib/rupees";
import { editorLines, fyText, mergeRead, payKind, total, type PaidRow, type PaidYear, type Src, type TdsLine } from "../lib/advanceTax";
import { Card, CardHead, DataTable, DateField, EmptyState, Field, FormActions, FormGrid, Notes, Notice, PlanNote, Select, Skeleton, UploadButton, UploadProblem, useUploadProblem, type Column } from "./kit";
import { FactBoxes, SumRow } from "./kit/blocks";

/* tax106: the taxes already paid for a financial year (advance tax, self-assessment tax, TDS and TCS lines), typed in or
 * read from the AIS or Form 26AS, and the year's estimated tax less them as "still to pay" or "refund due", step by step.
 * Used on Tax tools (Advance tax) and the Tax report. Facts and arithmetic on the user's own figures; not tax advice. */

export type Standing = {
  fy: number; tax: number; tds: number; tcs: number; advance: number; self_assessment: number; paid: number; left: number; interest: number;
  fee: number; net: number; status: "to_pay" | "refund" | "settled" | "empty"; amount: number; running: boolean; steps: string[];
};
/** What /money/advance-tax sends that this needs. */
export type PaidView = { fy: number; label: string; locked: boolean; inputs?: PaidYear; standing?: Standing; sources?: Record<string, string>; dividend_tds?: number; payable?: { total?: number } | null;
  /** a salary is entered and no TDS: the tax on the salary alone, asked about before any interest (Release 225) */
  tds_ask?: { salary: number; tax: number } | null };
type Read = { source: "ais" | "26as"; fy: number | null; lines: (TdsLine & { entries?: number })[]; paid: PaidRow[]; notes: string[]; check: string };

const SRC: Record<Src, string> = { manual: "You", itr: "Filed ITR", ais: "AIS", "26as": "Form 26AS" };
const srcOf = (s?: Src) => SRC[s ?? "manual"];
const num = (s: string) => { const n = rupees(s); return n != null && n >= 0 ? n : NaN; };

/** A year with nothing entered (Release 236): what to add, on every page that would say what is due; never "nothing left to pay". */
export function NothingYet({ fy, label }: { fy: number; label: string }) {
  return <EmptyState title="Add your income and trades first" action={{ label: "Add them in the tax report", to: `${fyLink("/tax-report", fy)}#tax-inputs` }}>
    Nothing is entered for {label} yet, so what you owe isn't known.</EmptyState>;
}

/** The headline: still to pay, refund due or nothing, and how it is worked out. */
export function StandingBlock({ st, label, rounded }: { /** what the return rounds it to, when a year is over */ rounded?: number | null; st: Standing; label: string }) {
  if (st.status === "empty") return <NothingYet fy={st.fy} label={label} />;
  const head = st.status === "to_pay" ? "Still to pay" : st.status === "refund" ? "Refund due" : "Still to pay";
  return (
    <div className="k-stack" data-testid="tax-standing">
      <SumRow label="Estimated tax less taxes paid" parts={[
        { label: `${head}, ${label}${st.running ? " so far" : ""}`, value: inr(st.amount), note: roundedSaid(st, rounded, inr) || undefined, testId: "tax-standing-sum" },
        { op: "=", label: "Estimated tax", value: inr(st.tax), note: st.running ? "the year so far" : "for the whole year" },
        { op: "−", label: st.tcs ? "TDS and TCS" : "TDS", value: inr(st.tds + st.tcs), note: st.tcs ? `${inr(st.tds)} of TDS, ${inr(st.tcs)} of TCS` : "cut before you were paid" },
        { op: "−", label: "Paid by you", value: inr(st.advance + st.self_assessment), note: `${inr(st.advance)} advance tax, ${inr(st.self_assessment)} self-assessment` },
        (st.interest > 0 || st.fee > 0) && { op: "+", label: st.fee ? "Interest and late fee" : "Interest", value: inr(st.interest + st.fee), note: st.fee ? (st.interest > 0 ? `${inr(st.interest)} interest, ${inr(st.fee)} late fee` : "all of it the late fee, section 234F") : "sections 234A, 234B and 234C" },
      ]} />
      <FactBoxes label="How still to pay is worked out" facts={st.steps.map((t, i) => ({ icon: (["receipt", "wallet", "scale", "percent", "check"] as const)[Math.min(i, 4)], tint: "blue", text: t }))} />
    </div>
  );
}

/** Release 225 (P1-8): a salary with no TDS entered. The whole salary's tax was billed as unpaid advance tax, with interest, while the signed-out
 * page took it as cut by the employer. It is asked, once: one press adds the TDS, the other says none was cut. */
export function TdsAsk({ ask, label, busy, onCut, onNone }: { ask: { salary: number; tax: number }; label: string; busy: boolean; onCut: () => void; onNone: () => void }) {
  return (
    <Notice tone="warn" label="No TDS entered">
      <div className="k-stack" data-testid="tds-ask">
        <span><b>No TDS entered.</b> You entered a salary of {inr(ask.salary)} for {label}. The tax on the salary alone is {inr(ask.tax)}; an employer usually cuts it from your pay as TDS. Until you say, the
          figures below have all of it in them, and no interest is worked out.</span>
        <span className="k-row">
          <button type="button" className="btn sm" disabled={busy} onClick={onCut}>My employer cut the tax on my salary ({inr(ask.tax)})</button>
          <button type="button" className="btn quiet sm" disabled={busy} onClick={onNone}>No TDS was cut</button>
        </span>
        <span className="k-note">For the exact figure, add the line from your Form 16 or Form 26AS below.</span>
      </div>
    </Notice>
  );
}

/** The year's TDS and TCS lines and its payments, and what saves them, at once. */
export function usePaid(v: PaidView, onSaved: (next: PaidView) => void) {
  const { fail, notify } = useApp();
  const fy = v.fy;
  const [lines, setLines] = useState<TdsLine[]>(() => editorLines(v.inputs));
  const [paid, setPaid] = useState<PaidRow[]>(() => v.inputs?.paid ?? []);
  const [saving, setSaving] = useState(false);
  useEffect(() => { setLines(editorLines(v.inputs)); setPaid(v.inputs?.paid ?? []); }, [v.inputs]);

  const save = async (nextLines: TdsLine[], nextPaid: PaidRow[], said: string, none?: boolean) => {
    setSaving(true);
    try {
      const got = await api<PaidView>("/money/advance-tax", { method: "PUT", body: { fy, tds: 0, lines: nextLines, paid: nextPaid, ...(none == null ? {} : { tds_none: none }) } });
      onSaved(got);
      notify(said);
      track("taxes paid saved", { lines: nextLines.length, payments: nextPaid.length });
      return true;
    } catch (e) { fail(e); return false; } finally { setSaving(false); }
  };
  return { lines, paid, saving, save };
}

type Held = ReturnType<typeof usePaid>;
/** Whether TDS was cut on the salary entered, asked until it is answered. */
export function AskTds({ v, held }: { v: PaidView; held: Held }) {
  return v.tds_ask ? <TdsAsk ask={v.tds_ask} label={v.label} busy={held.saving}
    onCut={() => void held.save([...held.lines, { kind: "TDS", section: v.fy >= 2026 ? "392" : "192", who: "Employer, tax on salary", amount: v.tds_ask!.tax, src: "manual" }], held.paid, "TDS on your salary added. Still to pay is updated.")}
    onNone={() => void held.save(held.lines, held.paid, "Noted: no TDS on your salary.", true)} /> : null;
}
/** The AIS or Form 26AS read, and what it holds used for the year: with the taxes paid here, and a box of its own on Tax tools. */
export function ReadStatement({ v, held }: { v: PaidView; held: Held }) {
  return <StatementRead fy={v.fy} label={v.label} onUse={(r) => held.save(mergeRead(held.lines, r.lines.map(({ entries: _e, ...x }) => ({ ...x, src: r.source }))),
    mergeRead(held.paid, r.paid.map((p) => ({ ...p, src: r.source }))), `Used what was read from your ${r.source === "ais" ? "AIS" : "Form 26AS"}. Still to pay is updated.`)} />;
}

/** The year's taxes paid: two tables and a form for each, saved at once; the AIS or Form 26AS read first, then used. */
export function TaxesPaid({ v, onSaved }: { v: PaidView; onSaved: (next: PaidView) => void }) {
  const held = usePaid(v, onSaved), { lines, paid, saving, save } = held, fy = v.fy, [doing, setDoing] = useState<"pay" | "tds" | "read" | null>(null);
  const forms = [["pay", "Add a payment"], ["tds", "Add TDS or TCS"], ["read", "Fill from AIS or Form 26AS"]] as const;
  return (
    <>
      <AskTds v={v} held={held} />
      {v.standing ? <StandingBlock st={v.standing} label={v.label} rounded={v.payable?.total} /> : <Skeleton label="Working out still to pay" lines={3} />}
      <PaymentsTable fy={fy} rows={paid} busy={saving} adding={doing === "pay"} onChange={async (next, said) => { const ok = await save(lines, next, said); if (ok) setDoing(null); return ok; }} />
      <LinesTable rows={lines} busy={saving} dividendTds={v.dividend_tds} adding={doing === "tds"} onChange={async (next, said) => { const ok = await save(next, paid, said); if (ok) setDoing(null); return ok; }} />
      <div className="k-row" role="group" aria-label="Add what was paid">{forms.map(([id, name]) => <button key={id} type="button" className="btn quiet" aria-expanded={doing === id} onClick={() => setDoing(doing === id ? null : id)}>{name}</button>)}</div>
      {doing === "read" && <ReadStatement v={v} held={held} />}
    </>
  );
}

type PayDraft = { i: number | null; d: string; amount: string; kind: "advance" | "self"; bsr: string; challan: string };
const emptyPay: PayDraft = { i: null, d: "", amount: "", kind: "advance", bsr: "", challan: "" };

export function PaymentsTable({ fy, rows, busy, onChange, level = 3, adding = true }: { /** the form is there; else it comes with a press of Change */ adding?: boolean; /** the heading in its own box is the first there */ level?: 2 | 3; fy: number; rows: PaidRow[]; busy: boolean; onChange: (rows: PaidRow[], said: string) => Promise<boolean> }) {
  const [draft, setDraft] = useState<PayDraft>(emptyPay);
  const amount = num(draft.amount);
  const late = draft.kind === "advance" && draft.d > `${fy + 1}-03-31`;
  const ok = !!draft.d && amount > 0;
  const list = rows.map((r, i) => ({ ...r, i, k: payKind(fy, r) }));
  const cols: Column<(typeof list)[number]>[] = [
    { key: "d", header: "Date paid", rowHeader: true, sortValue: (r) => r.d, cell: (r) => dateOnly(r.d) },
    { key: "kind", header: "Kind", sortValue: (r) => r.k, cell: (r) => (r.k === "advance" ? "Advance tax" : "Self-assessment tax") },
    { key: "amount", header: "Amount", numeric: true, sortValue: (r) => r.amount, cell: (r) => inr(r.amount) },
    { key: "bsr", header: "BSR code", sortValue: (r) => r.bsr ?? "", cell: (r) => r.bsr || "–" },
    { key: "challan", header: "Challan no.", sortValue: (r) => r.challan ?? "", cell: (r) => r.challan || "–" },
    { key: "src", header: "From", sortValue: (r) => srcOf(r.src), cell: (r) => srcOf(r.src) },
    { key: "act", header: "", action: true, sortable: false, cell: (r) => (
      <span className="k-btn-pair">
        <button type="button" className="btn quiet sm" onClick={() => setDraft({ i: r.i, d: r.d, amount: String(r.amount), kind: r.k, bsr: r.bsr ?? "", challan: r.challan ?? "" })} aria-label={`Change the payment of ${dateOnly(r.d)}`}>Change</button>
        <button type="button" className="btn quiet sm" disabled={busy} onClick={() => void onChange(rows.filter((_, j) => j !== r.i), "Payment removed. Still to pay is updated.")} aria-label={`Remove the payment of ${dateOnly(r.d)}`}>Remove</button>
      </span>
    ) },
  ];
  const submit = async () => {
    const row: PaidRow = { d: draft.d, amount, kind: draft.kind, ...(draft.bsr ? { bsr: draft.bsr } : {}), ...(draft.challan ? { challan: draft.challan } : {}), src: "manual" };
    const next = draft.i == null ? [...rows, row] : rows.map((r, j) => (j === draft.i ? { ...row, src: r.src === "manual" || !r.src ? "manual" as const : r.src } : r));
    if (await onChange(next, draft.i == null ? "Payment added. Still to pay is updated." : "Payment changed. Still to pay is updated.")) setDraft(emptyPay);
  };
  const adv = list.filter((r) => r.k === "advance"), sat = list.filter((r) => r.k === "self");
  return (
    <section className="k-stack tp-part" aria-label="Advance and self-assessment tax paid">
      <CardHead title={`Advance and self-assessment tax paid, ${fyText(fy)}`} level={level}
        info="Each challan: its date, the amount, and the BSR code and serial number printed on it. Paid by 31 March, it is advance tax for the year; after that, self-assessment tax. The dates are what sections 234B and 234C interest is worked out from." />
      <DataTable label="Tax payments" rows={list} rowKey={(r) => String(r.i)} columns={cols} empty="None entered yet. Add each payment with its date."
        foot={list.length ? { d: "Total", kind: `${adv.length} advance, ${sat.length} self-assessment`, amount: inr(total(list)) } : undefined} />
      {(adding || draft.i != null) && <FormGrid label={draft.i == null ? "Add a payment" : "Change the payment"} onSubmit={(e) => { e.preventDefault(); if (ok && !busy) void submit(); }}>
        <DateField label="Date paid" value={draft.d} onChange={(d) => setDraft((x) => ({ ...x, d }))} ariaLabel="Date paid" />
        <Field label="Amount" unit="₹" inputMode="decimal" placeholder="e.g. 25000" value={draft.amount} onChange={(e) => setDraft((x) => ({ ...x, amount: e.target.value }))} aria-label="Amount paid" />
        <Field label="Kind">{(id) => (
          <Select id={id} label="Kind of payment" value={draft.kind} onChange={(k) => setDraft((x) => ({ ...x, kind: k as PayDraft["kind"] }))}
            options={[{ value: "advance", label: "Advance tax" }, { value: "self", label: "Self-assessment tax" }]} />
        )}</Field>
        <Field label="BSR code" optional inputMode="numeric" maxLength={7} value={draft.bsr} onChange={(e) => setDraft((x) => ({ ...x, bsr: e.target.value.replace(/\D/g, "") }))} />
        <Field label="Challan no." optional inputMode="numeric" maxLength={5} value={draft.challan} onChange={(e) => setDraft((x) => ({ ...x, challan: e.target.value.replace(/\D/g, "") }))} />
        {late && <p className="k-small k-muted k-field wide">Advance tax can't be paid after 31 March; this payment will count as self-assessment tax.</p>}
        <FormActions>
          <button type="submit" className="btn" disabled={!ok || busy}>{busy ? "Saving…" : draft.i == null ? "Add payment" : "Save the change"}</button>
          {draft.i != null && <button type="button" className="btn quiet" onClick={() => setDraft(emptyPay)}>Cancel</button>}
        </FormActions>
      </FormGrid>}
    </section>
  );
}

type LineDraft = { i: number | null; kind: "TDS" | "TCS"; section: string; who: string; tan: string; amount: string };
const emptyLine: LineDraft = { i: null, kind: "TDS", section: "", who: "", tan: "", amount: "" };

export function LinesTable({ rows, busy, dividendTds, onChange, level = 3, adding = true }: { /** the form is there; else it comes with a press of Change */ adding?: boolean; /** the heading in its own box is the first there */ level?: 2 | 3; rows: TdsLine[]; busy: boolean; dividendTds?: number; onChange: (rows: TdsLine[], said: string) => Promise<boolean> }) {
  const [draft, setDraft] = useState<LineDraft>(emptyLine);
  const amount = num(draft.amount);
  const ok = amount > 0;
  const list = rows.map((r, i) => ({ ...r, i }));
  const cols: Column<(typeof list)[number]>[] = [
    { key: "who", header: "Deductor or collector", rowHeader: true, wrap: true, sortValue: (r) => r.who || r.tan || "", cell: (r) => <>{r.who || "–"}{r.tan && <span className="k-sub-line">TAN {r.tan}</span>}</> },
    { key: "kind", header: "Kind", sortValue: (r) => r.kind, cell: (r) => r.kind },
    { key: "section", header: "Section", sortValue: (r) => r.section, cell: (r) => r.section || "–" },
    { key: "amount", header: "Amount", numeric: true, sortValue: (r) => r.amount, cell: (r) => inr(r.amount) },
    { key: "src", header: "From", sortValue: (r) => srcOf(r.src), cell: (r) => srcOf(r.src) },
    { key: "act", header: "", action: true, sortable: false, cell: (r) => (
      <span className="k-btn-pair">
        <button type="button" className="btn quiet sm" onClick={() => setDraft({ i: r.i, kind: r.kind, section: r.section, who: r.who, tan: r.tan ?? "", amount: String(r.amount) })} aria-label={`Change the ${r.kind} line of ${r.who || r.section || "the year"}`}>Change</button>
        <button type="button" className="btn quiet sm" disabled={busy} onClick={() => void onChange(rows.filter((_, j) => j !== r.i), "Line removed. Still to pay is updated.")} aria-label={`Remove the ${r.kind} line of ${r.who || r.section || "the year"}`}>Remove</button>
      </span>
    ) },
  ];
  const submit = async () => {
    const row: TdsLine = { kind: draft.kind, section: draft.section.trim().toUpperCase(), who: draft.who.trim(), ...(draft.tan ? { tan: draft.tan.trim().toUpperCase() } : {}), amount, src: "manual" };
    const next = draft.i == null ? [...rows, row] : rows.map((r, j) => (j === draft.i ? { ...row, src: r.src ?? "manual" } : r));
    if (await onChange(next, draft.i == null ? "Line added. Still to pay is updated." : "Line changed. Still to pay is updated.")) setDraft(emptyLine);
  };
  const tds = list.filter((r) => r.kind === "TDS"), tcs = list.filter((r) => r.kind === "TCS");
  return (
    <section className="k-stack tp-part" aria-label="TDS and TCS">
      <CardHead title="TDS and TCS" level={level}
        info={<>Tax deducted at source (TDS) and collected at source (TCS) for the year, one line per deductor and section, as Form 26AS or the AIS lists them: 192 salary, 194 dividends, 194A interest, 195 on a non-resident's payments (an NRI's broker), 206C TCS. Both come off the tax.{dividendTds ? ` The TDS expected on your dividends is ${inr(dividendTds)}.` : ""}</>} />
      <DataTable label="TDS and TCS lines" rows={list} rowKey={(r) => String(r.i)} columns={cols} empty="None entered yet. Add each line, or read them from your AIS or Form 26AS."
        foot={list.length ? { who: "Total", kind: tcs.length ? `TDS ${inr(total(tds))} · TCS ${inr(total(tcs))}` : "TDS", amount: inr(total(list)) } : undefined} />
      {(adding || draft.i != null) && <FormGrid label={draft.i == null ? "Add a TDS or TCS line" : "Change the line"} onSubmit={(e) => { e.preventDefault(); if (ok && !busy) void submit(); }}>
        <Field label="Kind">{(id) => (
          <Select id={id} label="TDS or TCS" value={draft.kind} onChange={(k) => setDraft((x) => ({ ...x, kind: k as LineDraft["kind"] }))}
            options={[{ value: "TDS", label: "TDS" }, { value: "TCS", label: "TCS" }]} />
        )}</Field>
        <Field label="Section" optional placeholder="e.g. 194A or 195" maxLength={12} value={draft.section} onChange={(e) => setDraft((x) => ({ ...x, section: e.target.value }))} />
        <Field label="Deductor" optional placeholder="e.g. your bank or broker" maxLength={80} value={draft.who} onChange={(e) => setDraft((x) => ({ ...x, who: e.target.value }))} />
        <Field label="Amount" unit="₹" inputMode="decimal" placeholder="e.g. 5000" value={draft.amount} onChange={(e) => setDraft((x) => ({ ...x, amount: e.target.value }))} aria-label="TDS or TCS amount" />
        <FormActions>
          <button type="submit" className="btn" disabled={!ok || busy}>{busy ? "Saving…" : draft.i == null ? "Add line" : "Save the change"}</button>
          {draft.i != null && <button type="button" className="btn quiet" onClick={() => setDraft(emptyLine)}>Cancel</button>}
        </FormActions>
      </FormGrid>}
    </section>
  );
}

const STATEMENT_HELP = "AIS: incometax.gov.in → Services → Annual Information Statement (AIS) → Proceed → AIS → pick the financial year → Annual Information Statement → Download → JSON. Form 26AS: e-File → Income Tax Returns → View Form 26AS → Confirm → Proceed (TRACES) → View Tax Credit (Form 26AS) → pick the assessment year, View As: Text → View / Download → Export as Text; open the ZIP (its password is your date of birth as DDMMYYYY) and upload the .txt inside.";

/** The AIS or Form 26AS read in memory (nothing kept), shown as what was read, then used or dropped. */
function StatementRead({ fy, label, onUse }: { fy: number; label: string; onUse: (r: Read) => Promise<boolean> }) {
  const { fail } = useApp();
  const { problem, clear, refused, reject } = useUploadProblem();
  const [busy, setBusy] = useState(false);
  const [read, setRead] = useState<Read | null>(null);
  const pick = async (files: FileList | null, reset: () => void) => {
    const f = files?.[0];
    reset();
    if (!f) return;
    clear();
    setRead(null);
    if (f.size > 5 * 1024 * 1024) { reject("That file is larger than 5 MB. An AIS JSON or Form 26AS text is much smaller; check it's the right file."); return; }
    setBusy(true);
    try { setRead(await api<Read>(`/money/tax-paid/read?filename=${encodeURIComponent(f.name.slice(0, 200))}`, { method: "POST", file: f })); }
    catch (e) { if (!refused(e)) fail(e); } finally { setBusy(false); }
  };
  const other = read && read.fy != null && read.fy !== fy;
  return (
    <section className="k-stack tp-part" aria-label="Read from your AIS or Form 26AS">
      <CardHead title="Fill from your AIS or Form 26AS" level={3} info={STATEMENT_HELP} infoLabel="How to download the AIS or Form 26AS" />
      <div className="k-row">
        <UploadButton quiet label="Upload AIS JSON or Form 26AS text" busy={busy} accept=".json,.txt,application/json,text/plain" ariaLabel="AIS JSON or Form 26AS text file" onFiles={pick} />
        <span className="k-note">Read on our server and dropped: only the figures you use are kept.</span>
      </div>
      <UploadProblem problem={problem} />
      {read && (
        <div className="k-stack" data-testid="statement-read">
          <p className="k-small"><b>What we read</b> from your {read.source === "ais" ? "AIS" : "Form 26AS"}{read.fy != null ? ` for ${fyText(read.fy)}` : ""}: {read.lines.length} TDS or TCS line{read.lines.length === 1 ? "" : "s"} and {read.paid.length} tax payment{read.paid.length === 1 ? "" : "s"}.</p>
          {other && <Notice tone="warn" label="Another year">This file is for {fyText(read.fy!)}, not {label}. Pick {fyText(read.fy!)} above to use it there.</Notice>}
          {read.lines.length > 0 && <DataTable label="TDS and TCS read" rows={read.lines.map((r, i) => ({ ...r, i }))} rowKey={(r) => String(r.i)} columns={[
            { key: "who", header: "Deductor or collector", rowHeader: true, wrap: true, sortValue: (r) => r.who || r.tan || "", cell: (r) => <>{r.who || "–"}{r.tan && <span className="k-sub-line">TAN {r.tan}</span>}</> },
            { key: "kind", header: "Kind", sortValue: (r) => r.kind, cell: (r) => r.kind },
            { key: "section", header: "Section", sortValue: (r) => r.section, cell: (r) => r.section || "–" },
            { key: "amount", header: "Amount", numeric: true, sortValue: (r) => r.amount, cell: (r) => inr(r.amount) },
          ]} />}
          {read.paid.length > 0 && <DataTable label="Tax payments read" rows={read.paid.map((r, i) => ({ ...r, i }))} rowKey={(r) => String(r.i)} columns={[
            { key: "d", header: "Date paid", rowHeader: true, sortValue: (r) => r.d, cell: (r) => dateOnly(r.d) },
            { key: "kind", header: "Kind", sortValue: (r) => r.kind ?? "", cell: (r) => (r.kind === "self" ? "Self-assessment tax" : "Advance tax") },
            { key: "amount", header: "Amount", numeric: true, sortValue: (r) => r.amount, cell: (r) => inr(r.amount) },
            { key: "bsr", header: "BSR code", sortValue: (r) => r.bsr ?? "", cell: (r) => r.bsr || "–" },
          ]} />}
          <Notes label="About what was read" items={[...read.notes, read.check]} />
          <FormActions>
            <button type="button" className="btn" disabled={!!other} onClick={async () => { if (await onUse(read)) setRead(null); }}>Use these for {label}</button>
            <button type="button" className="btn quiet" onClick={() => setRead(null)}>Not now</button>
          </FormActions>
          <p className="k-note">Using them puts them in place of any lines and payments read from a file before (a return, the AIS and Form 26AS list the same credits); what you typed in stays.</p>
        </div>
      )}
    </section>
  );
}

/** The Tax report's card: the year's taxes paid and still to pay, read for the year shown and again whenever its tax changes (`stamp`, Release
 * 225: the figure left from before is taken off while the new one is read; the tables and what is being typed in them stay) (the amounts are Pro's, as in Tax tools). */
export function TaxesPaidCard({ fy, stamp, onChanged }: { fy: number; stamp?: string; onChanged?: () => void }) {
  const { fail } = useApp();
  const [v, setV] = useState<PaidView | null>(null);
  useEffect(() => {
    let live = true;
    setV((x) => (x && x.fy === fy && !x.locked ? { ...x, standing: undefined, tds_ask: null } : null));
    api<PaidView>(`/money/advance-tax?fy=${fy}`).then((a) => { if (live) setV(a); }).catch((e) => { if (live) fail(e); });
    return () => { live = false; };
  }, [fy, stamp, fail]);
  return (
    <Card label="Taxes paid">
      <CardHead title={`Taxes paid and still to pay, ${fyText(fy)}`} info="The year's estimated tax less the TDS, TCS, advance tax and self-assessment tax already paid, with interest under sections 234A, 234B and 234C worked out from the dates you enter. An estimate, not tax advice; check with a CA." />
      {!v ? <Skeleton label="Reading your taxes paid" lines={2} />
        : v.locked ? <PlanNote>Entering the taxes you paid, and the tax still to pay or due back, is on the Pro plan, with Tax tools' advance tax amounts.</PlanNote>
        : <TaxesPaid v={v} onSaved={(n) => { setV(n); onChanged?.(); }} />}
    </Card>
  );
}
