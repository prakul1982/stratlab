import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { api, type ApiError } from "../../lib/api";
import { numberProblem, type Limits } from "../../lib/validate";
import { useApp } from "../../lib/app";
import { useMarketRefresh } from "../../lib/marketLive";
import { LoanCheck } from "./LoanCheck";
import { fmtDate, asOf, axisInr, dateOnly, inr, inrCompact, istToday, pctPlain, signedInrCompact, dateOnceIn } from "../../lib/format";
import { loanRateText, mergeLiveNetWorth, netWorthDelta, pricedMarkets, restatedNote, sinceNote } from "../../lib/networth";
import { Modal } from "../../components/ui";
import { XYChart } from "../../components/Charts";
import { Download, Plus, Trash } from "../../components/Icons";
import { track } from "../../lib/analytics";
import { rupees } from "../../lib/rupees";
import { Card, ConfirmDialog, DateField, DataTable, Delta, EmptyState, ErrorState, Field, FormActions, FormGrid, Notice, Notes, PlanNote, Select, Skeleton, TilePicker, useRange, type Column, type TileGroup } from "../../components/kit";
import { download as saveFile } from "../../lib/share";
import { MemberScope, useOnePerson } from "../../components/MemberScope";
import { BoxRow, FigureLine, FigureTiles, IndexBars, Rows, ShareBoxes, SlimRow, SplitBar, SumRow, sharesOf, type Tint } from "../../components/kit/blocks";
import { iconOfClass, tintOfClass } from "../../lib/owned";
import { sortRows, type SortWay } from "../../lib/sortRows";
import { Behind, BehindPart, CalmHead, cutSpan, filterChips, FilterBar, holdsOf, HowMade, isSpan, parseCustom, Pick, spanName, SpanPick, useOpenRow, ViewControls } from "../../components/viz";
import { NW_BLOCKS, NW_LEAST, NW_ORDER, NW_SHOW, NW_VALUED, NW_VIEW, assetFits, nwFacts, oweBlocks, ownBlocks, soonRows, type Block } from "../../lib/netWorthPicture";
import { useEvenPairs } from "../../lib/evenPairs";
import { TYPED, useViewState } from "../../lib/viewState";
import "../../components/moneypic.css";
import "./networth.css";

/* /money/net-worth: what you own minus what you owe: stocks from My Holdings, plus the deposits, provident funds, gold,
 * property and loans added here, each with how it is worked out and its date. Built from the kit (components/kit). */

type Kind = "epf" | "ppf" | "nps" | "fd" | "rd" | "gold" | "sgb" | "cash" | "property" | "crypto" | "other" | "loan" | "policy";
type Entry = Record<string, string | number | null | undefined> & { kind: Kind; id: string; name?: string };
type Row = {
  id: string; kind: string; label: string; name: string; class?: string; value: number | null; as_of: string | null; basis: string; rule: string;
  facts: Record<string, any>; entry?: Entry; linked?: string | null;
};
type Policy = {
  id: string; label: string; name: string; insurer: string; sum_assured: number | null; premium: number; frequency: string; yearly_premium: number | null;
  next_due: string | null; due_in: number | null; nominee: string | null; entry: Entry;
};
type Snapshot = { d: string; net: number; assets: number; liabilities: number; why: string; partial?: string[]; added?: number; m?: number };
type View = {
  as_of: string; computed_at: string; totals: { assets: number; liabilities: number; net: number; oldest_as_of: string | null; partial?: string[] | null; partial_lasting?: boolean; notes?: string[] | null };
  allocation: { class: string; label: string; value: number; pct: number | null }[]; assets: Row[]; liabilities: Row[];
  insurance: { policies: Policy[]; yearly_premium: number; cover: Record<string, number>; next: string | null };
  gold_price: { per_g: number; as_of: string } | null; rates: { epf: number; epf_note: string; ppf: number; ppf_note: string; sgb: number };
  history: Snapshot[] | null; history_allowed: boolean; history_count: number; valuation?: number;
  limit: number | null; count: number; deposit_tax?: DepositTax | null;
};
type DepositTax = { tax_rate: number; basis: "estimate" | "slab"; items: Record<string, { interest: number; interest_after_tax: number }> };
type Prepay = {
  outstanding: number; amount: number; closes: boolean; emi: number; months_left: number; interest_left?: number; interest_saved?: number; note: string;
  tenure: { months_left: number; months_saved: number; interest_saved: number; ends: string } | null;
  lower_emi: { emi: number; emi_change: number; interest_saved: number; months_left: number } | null;
};
/** The orders each list had by its table's headings. */
const ASSET_WAYS: SortWay<Row>[] = [{ value: "value", label: "Largest first", of: (r) => r.value, down: true }, { value: "small", label: "Smallest first", of: (r) => r.value }, { value: "name", label: "By name", of: (r) => r.name }, { value: "day", label: "Oldest date first", of: (r) => r.as_of }];
const LOAN_WAYS: SortWay<Row>[] = [{ value: "owed", label: "Most owed first", of: (r) => r.value, down: true }, { value: "emi", label: "Largest EMI first", of: (r) => r.facts.emi, down: true }, { value: "interest", label: "Most interest first", of: (r) => r.facts.interest_fy, down: true }, { value: "ends", label: "Ends first", of: (r) => r.facts.ends }, { value: "name", label: "By name", of: (r) => r.name }];
const COVER_WAYS: SortWay<Policy>[] = [{ value: "due", label: "Next due first", of: (p) => p.next_due }, { value: "cover", label: "Largest cover first", of: (p) => p.sum_assured, down: true }, { value: "premium", label: "Largest premium first", of: (p) => p.premium, down: true }, { value: "name", label: "By name", of: (p) => p.name }];
const LOAN_ICON: Record<string, "home" | "card" | "book"> = { home: "home", credit_card: "card", education: "book" };
/** A share made to fit the 100% differs from the same share rounded alone (the boxes' rule): then the page says so. */
const moved = (list: Block[]) => { const s = list.reduce((a, b) => a + b.value, 0), fit = sharesOf(list.map((b) => b.value)); return s > 0 && list.some((b, i) => Math.abs(fit[i] - Math.round((b.value / s) * 1000) / 10) > 0.01); };
const loanIcon = (r?: Row) => LOAN_ICON[String(r?.entry?.loan_type)] ?? "card";
type Ask = { title: string; body: string; label: string; run: () => Promise<void> };

const opts = (o: [string, string][]) => o.map(([value, label]) => ({ value, label }));
const NW_ALLOWED = { show: NW_SHOW.map(([v]) => v), valued: NW_VALUED.map(([v]) => v), least: [...NW_LEAST.map(([v]) => v), TYPED], blocks: ["kinds", "entries"], order: ["size", "page"], hist: ["", TYPED], assets: ["", "value", "small", "name", "day"], loans: ["", "owed", "emi", "interest", "ends", "name"], cover: ["", "due", "cover", "premium", "name"] };
const day = (iso: string | null | undefined) => asOf(iso) ?? "–";
const today = () => istToday();      // India's day, not UTC's: between 00:00 and 05:30 IST UTC is still yesterday

/** Why a snapshot was taken, what of it is new entries, and what it leaves out. */
const howTaken = (h: Snapshot) => [h.why === "change" ? "taken when an entry changed" : h.why === "month" ? "monthly" : "", h.added ? `${signedInrCompact(h.added)} from entries added or changed` : "", h.partial?.length ? `partial (not counted: ${h.partial.join("; ")})` : ""].filter(Boolean).join(" · ");

type Ftype = "money" | "rate" | "date" | "int" | "num" | "text" | "select";
type F = {
  k: string; label: string; type: Ftype; options?: [string, string][]; optional?: boolean; hint?: string; unit?: string; info?: ReactNode;
  /** asked only for a floating-rate loan */ floating?: boolean;
};
const isFloating = (form: Record<string, string>) => !!form.benchmark && form.benchmark !== "fixed";
const NAME: F = { k: "name", label: "Name", type: "text", optional: true, hint: "e.g. HDFC savings" };
const AS_OF: F = { k: "as_of", label: "Value as of", type: "date", optional: true };
const RATE: F = { k: "rate", label: "Interest rate", type: "rate" };
/** What each kind of entry asks for. */
const FORM: Record<Kind, { title: string; fields: F[]; note?: string; /** the file whose figures can fill this in, read under Settings */ file?: string }> = {
  epf: { title: "EPF", fields: [NAME, { k: "balance", label: "Balance", type: "money" }, { k: "as_of", label: "Balance as of", type: "date", optional: true },
    { k: "monthly", label: "Monthly contribution", type: "money", optional: true, info: "Yours and your employer's together." },
    { ...RATE, optional: true, hint: "8.25", info: "Leave it empty to use the declared rate." }],
    note: "Interest is worked out monthly on the running balance and credited on 31 March, at the declared rate unless you enter another.", file: "passbook PDF" },
  ppf: { title: "PPF", fields: [NAME, { k: "balance", label: "Balance", type: "money" }, { k: "as_of", label: "Balance as of", type: "date", optional: true },
    { k: "paid_since", label: "Deposited since that date", type: "money", optional: true, info: "This year's deposit, when the balance above is from before it (the 1 April balance, say)." },
    { k: "yearly", label: "Yearly deposit (up to ₹1,50,000)", type: "money", optional: true }, { k: "opened", label: "Account opened on", type: "date", optional: true },
    { ...RATE, optional: true, hint: "7.1", info: "Leave it empty to use the declared rate." }],
    note: "Matures after 15 whole financial years from the end of the year it was opened in." },
  nps: { title: "NPS", fields: [NAME, { k: "tier1", label: "Tier I value", type: "money" }, { k: "tier2", label: "Tier II value", type: "money", optional: true }, AS_OF], file: "NPS statement PDF" },
  fd: { title: "Fixed deposit", fields: [NAME, { k: "principal", label: "Amount deposited", type: "money" }, RATE,
    { k: "compounding", label: "Interest compounds", type: "select", options: [["quarterly", "Every quarter"], ["monthly", "Every month"], ["half-yearly", "Every six months"], ["yearly", "Every year"], ["simple", "Simple interest"]] },
    { k: "start", label: "Start date", type: "date" }, { k: "maturity", label: "Maturity date", type: "date" }] },
  rd: { title: "Recurring deposit", fields: [NAME, { k: "monthly", label: "Monthly instalment", type: "money" }, RATE,
    { k: "start", label: "First instalment on", type: "date" }, { k: "maturity", label: "Maturity date", type: "date" }], note: "Each instalment compounds every quarter." },
  gold: { title: "Gold", fields: [NAME, { k: "grams", label: "Grams", type: "num", optional: true, unit: "g" },
    { k: "purity", label: "Purity", type: "select", options: [["24", "24 carat"], ["22", "22 carat"], ["18", "18 carat"], ["14", "14 carat"]] },
    { k: "price_per_g", label: "Your own price a gram", type: "money", optional: true },
    { k: "value", label: "Or its value", type: "money", optional: true, info: "Used when there's no price." }, AS_OF] },
  sgb: { title: "Sovereign gold bond", fields: [NAME, { k: "units", label: "Units", type: "num", unit: "grams" }, { k: "issue_price", label: "Issue price a gram", type: "money", optional: true },
    { k: "start", label: "Issue date", type: "date", optional: true }, { k: "maturity", label: "Maturity date", type: "date", optional: true, info: "8 years after the issue date when empty." }],
    note: "Interest of 2.5% a year on the issue price is paid every six months to your bank, so it isn't added to the value." },
  cash: { title: "Savings and cash", fields: [NAME, { k: "value", label: "Amount", type: "money" }, AS_OF] },
  property: { title: "Property", fields: [NAME, { k: "value", label: "Value", type: "money", info: "Your own estimate." }, AS_OF] },
  crypto: { title: "Crypto", fields: [NAME, { k: "coin", label: "Coin", type: "text", optional: true, hint: "BTC" }, { k: "qty", label: "Quantity", type: "num", optional: true },
    { k: "value", label: "Or its value", type: "money", optional: true, info: "Used when there's no price." }, AS_OF] },
  other: { title: "Other asset", fields: [NAME, { k: "value", label: "Value", type: "money" }, AS_OF] },
  loan: { title: "Loan or card", fields: [NAME, { k: "loan_type", label: "Kind", type: "select", options: [["home", "Home loan"], ["car", "Car loan"], ["personal", "Personal loan"], ["education", "Education loan"], ["credit_card", "Credit card"], ["other", "Other loan"]] },
    { k: "lender", label: "Lender", type: "text", optional: true }, { k: "principal", label: "Amount borrowed", type: "money", info: "For a card, the amount owed." },
    RATE, { k: "tenure_months", label: "Tenure", type: "int", optional: true, unit: "months", info: "Leave it empty for a card." },
    { k: "start", label: "Loan start date", type: "date", optional: true },
    { k: "benchmark", label: "Rate type", type: "select", options: [["fixed", "Fixed"], ["repo", "Floating: repo-linked"], ["tbill", "Floating: T-bill-linked"], ["mclr", "Floating: MCLR"], ["other", "Floating: other internal rate"]] },
    { k: "spread", label: "Spread over the benchmark", type: "rate", optional: true, hint: "2.75", floating: true, unit: "points" },
    { k: "reset_months", label: "Rate resets every", type: "select", options: [["3", "3 months"], ["1", "Month"], ["6", "6 months"], ["12", "12 months"]], floating: true },
    { k: "last_reset", label: "Last reset date", type: "date", optional: true, floating: true },
    { k: "current_rate", label: "Rate on your latest statement", type: "rate", optional: true, floating: true }],
    note: "With a tenure, the EMI, the balance owed today and this year's interest are worked out on reducing balance, the first EMI a month after the start. For a floating rate, the loan check below compares your statement's rate with the benchmark." },
  policy: { title: "Insurance policy", fields: [NAME, { k: "policy_type", label: "Kind", type: "select", options: [["term", "Term"], ["health", "Health"], ["life", "Life"], ["vehicle", "Vehicle"], ["other", "Other"]] },
    { k: "insurer", label: "Insurer", type: "text" }, { k: "sum_assured", label: "Sum assured", type: "money", optional: true }, { k: "premium", label: "Premium", type: "money" },
    { k: "frequency", label: "Paid", type: "select", options: [["yearly", "Every year"], ["half-yearly", "Every six months"], ["quarterly", "Every quarter"], ["monthly", "Every month"], ["single", "Once"]] },
    { k: "due", label: "Next premium due", type: "date", optional: true }, { k: "nominee", label: "Nominee", type: "text", optional: true }],
    note: "Policies are listed for their dates and premiums; they aren't counted in net worth." },
};

/** The entry types as tiles, grouped by what the person is adding. */
const ic = {
  cash: <path d="M3 7h18v10H3z M12 9.5a2.5 2.5 0 1 0 0 5 2.5 2.5 0 0 0 0-5z" />, fd: <path d="M4 20V9l8-5 8 5v11M9 20v-6h6v6" />,
  ret: <path d="M12 3v18M5 10l7-7 7 7" />, gold: <path d="M4 18h16l-3-6H7zM8 12l2-5h4l2 5" />, home: <path d="M3 11l9-7 9 7M5 10v10h14V10" />,
  loan: <><rect x="3" y="6" width="18" height="12" rx="2" /><path d="M3 10h18" /></>, shield: <path d="M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z" />,
  coin: <path d="M12 4a8 8 0 1 0 0 16 8 8 0 0 0 0-16zM9 9h4.5a2 2 0 010 4H9h5a2 2 0 010 4H9M11 7v12" />,
  // one picture per kind, so no two tiles look the same
  rd: <><rect x="4" y="5" width="16" height="15" rx="2" /><path d="M4 10h16M9 3v4M15 3v4M8 14h2M12 14h2M16 14h0" /></>,
  ppf: <path d="M5 20V10l7-6 7 6v10zM9 20v-5h6v5M12 8v3" />,
  nps: <path d="M4 19l5-6 4 3 7-9M15 7h5v5" />,
  bond: <><rect x="4" y="4" width="16" height="16" rx="2" /><path d="M8 9h8M8 13h8M8 17h5" /></>,
  other: <path d="M6 12h.01M12 12h.01M18 12h.01M4 6h16v12H4z" />,
};
const TILES: TileGroup[] = [
  { title: "Cash and deposits", tiles: [
    { value: "cash", title: "Savings and cash", sub: "Bank balances", icon: ic.cash }, { value: "fd", title: "Fixed deposit", sub: "Works out today's value", icon: ic.fd },
    { value: "rd", title: "Recurring deposit", sub: "Monthly instalments", icon: ic.rd }] },
  { title: "Retirement", tiles: [
    { value: "epf", title: "EPF", sub: "From your passbook", icon: ic.ret }, { value: "ppf", title: "PPF", sub: "Yearly deposits", icon: ic.ppf }, { value: "nps", title: "NPS", sub: "Tier I and II", icon: ic.nps }] },
  { title: "Gold, property and other", tiles: [
    { value: "gold", title: "Gold", sub: "Grams or value", icon: ic.gold }, { value: "sgb", title: "Sovereign gold bond", sub: "Units in grams", icon: ic.bond },
    { value: "property", title: "Property", sub: "Your estimate", icon: ic.home }, { value: "crypto", title: "Crypto", sub: "Coins held", icon: ic.coin }, { value: "other", title: "Other asset", sub: "Anything else", icon: ic.other }] },
  { title: "What you owe", tiles: [{ value: "loan", title: "Loan or card", sub: "Balance left", icon: ic.loan }] },
  { title: "Insurance", tiles: [{ value: "policy", title: "Insurance policy", sub: "Cover and premium", icon: ic.shield }] },
].map((g) => ({ ...g, tiles: g.tiles.map((t) => ({ ...t, tint: tintOfClass(t.value) })) }));

function blank(kind: Kind): Record<string, string> {
  const out: Record<string, string> = {};
  for (const f of FORM[kind].fields) out[f.k] = f.type === "select" ? f.options![0][0] : "";
  return out;
}
/** What a new entry starts with: the first option of each list, and today as the start of a deposit. */
function fresh(kind: Kind): Record<string, string> {
  const out = blank(kind);
  if (kind === "fd" || kind === "rd") out.start = today();
  return out;
}

/** A money box's text as plain digits, "25 lakh" included (lib/rupees, Release 225); anything else as typed. */
const plainMoney = (f: F, v: string) => { const n = f.type === "money" ? rupees(v) : null; return n == null || Number.isNaN(n) ? v : String(n); };

/** The form as the server takes it: numbers as numbers, empty fields left out. */
function body(kind: Kind, form: Record<string, string>) {
  const out: Record<string, string | number> = { kind };
  for (const f of FORM[kind].fields) {
    const v = plainMoney(f, (form[f.k] ?? "").trim());
    if (!v || (f.floating && !isFloating(form))) continue;
    const whole = f.k === "purity" || f.k === "reset_months";
    if (f.type === "money" || f.type === "rate" || f.type === "num" || f.type === "int" || (f.type === "select" && whole)) {
      const n = Number(v.replace(/,/g, ""));
      if (!Number.isFinite(n)) throw new Error(`${f.label}: enter a number.`);
      out[f.k] = f.type === "int" || whole ? Math.round(n) : n;
    } else out[f.k] = v;
  }
  return out;
}

/** The limits the server keeps for each kind of box (ItemReq in money_networth.py), checked here first so a problem is
 * said under its box with the limit named. */
const SMALL_MONEY = ["monthly", "yearly", "premium", "paid_since"];
const SMALL_NUM = ["grams", "price_per_g", "units", "issue_price"];
function limitsFor(f: F): Limits | null {
  const optional = !!f.optional;
  if (f.k === "purity") return { min: 1, max: 24, whole: true, optional };
  if (f.k === "tenure_months") return { min: 0, max: 600, whole: true, optional };
  if (f.k === "spread") return { min: -10, max: 30, optional, unit: "%" };
  // DP2-005: a required amount of 0 is no entry (a "0" took one of Free's five places)
  if (f.type === "money") return { min: 0, above: !optional, max: SMALL_MONEY.includes(f.k) ? 1e10 : SMALL_NUM.includes(f.k) ? 1e7 : 1e12, optional, unit: "₹" };
  if (f.type === "rate") return { min: 0, max: 60, optional, unit: "%" };
  if (f.type === "int") return { min: 0, whole: true, optional };
  if (f.type === "num") return { min: 0, max: SMALL_NUM.includes(f.k) ? 1e7 : 1e12, optional };
  return null;
}

/** Each box's problem, or none: numbers against their limits, and the boxes a kind needs filled in. */
function formProblems(kind: Kind, form: Record<string, string>): Record<string, string> {
  const out: Record<string, string> = {};
  for (const f of FORM[kind].fields) {
    if (f.floating && !isFloating(form)) continue;
    const v = plainMoney(f, form[f.k] ?? "");
    const lim = limitsFor(f);
    const p = lim ? numberProblem(v, lim) : !f.optional && f.type !== "select" && !v.trim() ? "Fill this in." : null;
    if (p) out[f.k] = p;
  }
  // DG-014: dates in the wrong order are said under the maturity date, not in a toast that goes in seconds
  if (form.start && form.maturity && (kind === "fd" || kind === "rd" || kind === "sgb") && form.maturity <= form.start && !out.maturity) {
    out.maturity = "The maturity date has to be after the start date.";
  }
  return out;
}

function EntryForm({ kind, start, busy, onSave, onCancel, onRemove, saveLabel, serverErrors }: { kind: Kind; start: Record<string, string>; busy: boolean; saveLabel: string;
  onSave: (b: Record<string, string | number>) => void; onCancel?: () => void; onRemove?: () => void; serverErrors?: Record<string, string> | null }) {
  const { notify } = useApp();
  const [form, setForm] = useState(start);
  const [errs, setErrs] = useState<Record<string, string>>({});
  useEffect(() => { setForm(start); setErrs({}); }, [start]);
  useEffect(() => { if (serverErrors) setErrs(serverErrors); }, [serverErrors]);     // the server's own checks, under their boxes
  const spec = FORM[kind];
  const submit = () => {
    const p = formProblems(kind, form);
    setErrs(p);
    if (Object.keys(p).length) return;
    try { onSave(body(kind, form)); } catch (e) { notify((e as Error).message); }
  };
  const set = (k: string) => (v: string) => {
    setForm((x) => ({ ...x, [k]: v }));
    const f = spec.fields.find((x) => x.k === k);
    const lim = f && limitsFor(f);
    // a number is checked as it's typed (an empty box only on Add, so the form doesn't start out red)
    setErrs((e) => { const n = { ...e }; const p = lim && v.trim() ? numberProblem(plainMoney(f!, v), lim) : null; if (p) n[k] = p; else delete n[k]; return n; });
  };
  return (
    <FormGrid label={spec.title} onSubmit={(e) => { e.preventDefault(); submit(); }}>
      {/* MONEY-5: what must be filled is said before Add, not first as an error after it (Instinct: an FD's maturity date) */}
      {spec.fields.some((f) => !f.optional && f.type !== "select") && <p className="k-note k-field wide" data-testid="entry-needed">Every box is needed unless it says optional.</p>}
      {spec.fields.filter((f) => !f.floating || isFloating(form)).map((f) => {
        const unit = f.unit ?? (f.type === "money" ? "₹" : f.type === "rate" ? "% / yr" : undefined);
        if (f.type === "select") {
          return <Field key={f.k} label={f.label} info={f.info}>{(id) => <Select id={id} value={form[f.k] ?? ""} onChange={set(f.k)} options={f.options!.map(([value, label]) => ({ value, label }))} />}</Field>;
        }
        if (f.type === "date") return <DateField key={f.k} label={f.label} optional={f.optional} info={f.info} value={form[f.k] ?? ""} onChange={set(f.k)} error={errs[f.k]} />;
        return <Field key={f.k} label={f.label} optional={f.optional} unit={f.type === "text" ? undefined : unit} info={f.info}
          value={form[f.k] ?? ""} type="text" inputMode={f.type === "text" ? undefined : "decimal"} error={errs[f.k]} aria-required={!f.optional || undefined}
          placeholder={f.hint ?? (f.type === "money" ? "1,00,000" : f.type === "rate" ? "7" : "")} maxLength={f.type === "text" ? 60 : undefined}
          onChange={(e) => set(f.k)(e.target.value)} />;
      })}
      {spec.note && <p className="k-note k-field wide">{spec.note}</p>}
      {spec.file && <p className="k-note k-field wide">Have the {spec.file}? <Link className="link" to="/settings#accounts">Upload it in Settings</Link> and the balance is read for you.</p>}
      <FormActions>
        <button type="submit" className="btn" disabled={busy}>{saveLabel}</button>
        {onCancel && <button type="button" className="btn quiet" onClick={onCancel}>Cancel</button>}
        {onRemove && <button type="button" className="btn danger" disabled={busy} onClick={onRemove}><Trash size={16} />Remove this entry</button>}
      </FormActions>
    </FormGrid>
  );
}

/** One line of figures under an entry: maturity, interest, EMIs, as the server worked them out. */
function Facts({ r, tax }: { r: Row; tax?: DepositTax | null }) {
  const f = r.facts || {};
  const bits: string[] = [];
  if (f.maturity) bits.push(`${f.matured ? "Matured" : "Matures"} ${day(f.maturity)}${f.maturity_value != null ? `: ${inr(f.maturity_value)}` : ""}`);
  if (f.maturity_rule && !f.matured) bits.push(f.maturity_rule.replace(/^If/, "if").replace(/\.$/, ""));
  if (f.interest_so_far != null && r.kind !== "loan") bits.push(`interest so far ${inr(f.interest_so_far)}`);
  if (f.year_end != null) bits.push(`${f.year_end_label}: ${inr(f.year_end)} projected`);
  // LIVE20B-008: a recurring deposit's instalments so far against all of them ("paid in ₹2,00,000" beside a maturity of ₹2,57,644 with ₹17,644 of
  // interest read as not adding up: by maturity ₹2,40,000 is paid in)
  if (f.paid_in != null) bits.push(f.total_in != null && f.total_in > f.paid_in ? `paid so far ${inr(f.paid_in)} of ${inr(f.total_in)}` : `paid in ${inr(f.paid_in)}`);
  if (f.yearly_interest != null) bits.push(`interest ${inr(f.yearly_interest)} a year`);
  if (f.next_interest) bits.push(`next interest ${day(f.next_interest)}`);
  const d = tax?.items?.[r.id];
  if (d) bits.push(`interest to maturity ${inr(d.interest)}, ${inr(d.interest_after_tax)} after tax at ${tax!.tax_rate}%${tax!.basis === "estimate" ? " (your estimate)" : ""}`);
  if (!bits.length) return null;
  return <span className="k-sub-line">{bits.join(" · ")}</span>;
}

/** A loan's rate: the sanctioned one, and today's after a floating rate's resets when it differs (DG-011). */
function loanRate(r: Row): string {
  const stmt = r.entry?.current_rate;
  return loanRateText(Number(r.entry?.rate), r.facts?.rate_now, stmt == null || stmt === "" ? null : Number(stmt));
}

function PrepayBox({ loan, onClose }: { loan: Row; onClose: () => void }) {
  const { fail } = useApp();
  const [amount, setAmount] = useState(""), [bad, setBad] = useState<string>();
  const [got, setGot] = useState<Prepay | null>(null);
  const [busy, setBusy] = useState(false);
  const work = async () => {
    const n = rupees(amount) ?? 0;
    if (!(n > 0)) { setBad("Type how much you would prepay, in rupees."); return; }
    setBad(undefined); setBusy(true);
    try { setGot(await api<Prepay>("/money/net-worth/prepay", { method: "POST", body: { id: loan.id, amount: n } })); }
    catch (e) { fail(e); } finally { setBusy(false); }
  };
  return (
    <Modal title={`Prepay: ${loan.name}`} onClose={onClose}>
      <div className="k-stack">
        <FigureLine label="The loan today" figures={[{ label: "Owed today", value: inr(loan.value), note: loanRate(loan) }, { label: "EMI", value: inr(loan.facts.emi) }, { label: "EMIs left", value: loan.facts.left }]} />
        <FormGrid onSubmit={(e) => { e.preventDefault(); void work(); }}>
          <Field label="Prepay" unit="₹" inputMode="decimal" placeholder="1,00,000" value={amount} error={bad} onChange={(e) => setAmount(e.target.value)} />
          <FormActions><button type="submit" className="btn" disabled={busy}>Work it out</button></FormActions>
        </FormGrid>
        {got && (got.closes
          ? <div role="status"><FigureTiles label="What prepaying does" tiles={[{ label: "The loan", value: "Repaid", note: `with ${inr(got.amount)}` }, { label: "Interest no longer paid", value: inr(got.interest_saved), tone: "up" }]} /></div>
          : (
            <div className="k-stack" role="status">
              <FigureTiles label="What prepaying does" cols={2} tiles={[
                got.tenure && { label: "Same EMI, shorter loan", value: `${got.tenure.months_saved} fewer EMIs`, tone: "up", note: `interest saved ${inr(got.tenure.interest_saved)}; ${got.tenure.months_left} left, the last on ${day(got.tenure.ends)}` },
                got.lower_emi && { label: "Same end date, smaller EMI", value: `${inr(Math.abs(got.lower_emi.emi_change))} less`, tone: "up", note: `interest saved ${inr(got.lower_emi.interest_saved)}; ${inr(got.lower_emi.emi)} a month` }]} />
              <p className="k-note">{got.note}</p>
            </div>
          ))}
      </div>
    </Modal>
  );
}

function NetWorthPageInner() {
  const one = useOnePerson();
  const { fail, notify, me } = useApp();
  const [view, setView] = useState<View | null>(null);
  const [error, setError] = useState<string | null>(null);
  const { view: look, set: setLook, reset, changed } = useViewState("networth", NW_VIEW, NW_ALLOWED);
  useEvenPairs();
  const openRow = useOpenRow("networth");
  const [kind, setKind] = useState<Kind>("cash");
  const [busy, setBusy] = useState(false);
  const [edit, setEdit] = useState<{ id: string; kind: Kind; form: Record<string, string> } | null>(null);
  const [prepay, setPrepay] = useState<Row | null>(null);
  const [addStart, setAddStart] = useState(() => fresh("cash"));
  const [ask, setAsk] = useState<Ask | null>(null);
  const [adding, setAdding] = useState(false), [every, setEvery] = useState(false);
  const [step, setStep] = useState<"pick" | "form">("pick");
  const [fieldErrs, setFieldErrs] = useState<Record<string, string> | null>(null);
  const readSeq = useRef(0);                       // one more with every full reading, so a price update begun before it is dropped
  const load = useCallback(() => {
    setError(null);
    readSeq.current++;
    return api<View>("/money/net-worth").then(setView).catch((e) => { setError(e instanceof Error ? e.message : "Your net worth couldn't be read."); fail(e); });
  }, [fail]);
  useEffect(() => { load(); }, [load]);
  // the values at market prices again each minute while the market behind one of them trades (LIVE-1): only the totals and rows are
  // read, the history, the deposits' tax and the uploads are not, and an edit's answer that lands first is never overwritten
  useMarketRefresh(pricedMarkets(view?.assets), () => {
    const n = readSeq.current;
    api<Partial<View>>("/money/net-worth?live=true").then((x) => { if (n === readSeq.current) setView((cur) => (cur ? mergeLiveNetWorth(cur, x) : cur)); }).catch(() => undefined);
  }, !!view && !busy);

  const send = async (path: string, method: string, b?: object, done?: string) => {
    setBusy(true);
    setFieldErrs(null);
    try {
      const got = await api<View>(path, { method, body: b });
      readSeq.current++;
      setView(got);
      if (done) notify(done);
      return true;
    } catch (e) {
      const f = (e as ApiError).fields;
      if (f && Object.keys(f).length) setFieldErrs(f);      // said under the boxes they belong to
      else fail(e);
      return false;
    } finally { setBusy(false); }
  };
  const addOne = async (b: Record<string, string | number>) => {
    if (await send("/money/net-worth/items", "POST", b, `${FORM[kind].title} added.`)) {
      track("net worth entry added", { kind });
      setAddStart(fresh(kind));
      setAdding(false); setStep("pick");
    }
  };
  const openAdd = () => { setStep("pick"); setFieldErrs(null); setAdding(true); };
  const startEdit = (e: Entry) => {
    const k = e.kind;
    const form = blank(k);
    for (const f of FORM[k].fields) if (e[f.k] != null) form[f.k] = String(e[f.k]);
    setEdit({ id: e.id, kind: k, form });
  };
  const askRemove = (id: string, name: string, then?: () => void) => setAsk({
    title: `Remove ${name}?`, // R62-005: earlier days' snapshots keep the entry, so the dialog says so instead of promising the history changes
    body: "It is taken out of your net worth from today. Earlier days in the history chart keep it until you remove that day's snapshot below the chart. Your other entries stay.", label: "Remove this entry",
    run: async () => { if (await send(`/money/net-worth/items/${id}`, "DELETE", undefined, "Removed.")) then?.(); },
  });
  const download = async () => {
    try {
      const r = await api<Response>("/money/net-worth/export", { raw: true });
      saveFile(await r.blob(), `stratlab-net-worth-${istToday()}.csv`);      // MONEY-3: the one save helper
    } catch (e) { fail(e); }
  };
  // one snapshot out of the history (R7O-013: a test's holdings left a snapshot that only "Delete my net worth data"
  // could clear); the entries and the other days stay
  const askRemoveSnapshot = (d: string) => setAsk({
    title: `Remove the snapshot of ${dateOnly(d)}?`, body: "Only that day's net worth leaves the history chart. Your entries and the other days stay.",
    label: "Remove this snapshot",
    run: async () => { await api(`/money/net-worth/history/${encodeURIComponent(d)}`, { method: "DELETE" }); await load(); notify("Snapshot removed."); },
  });
  const removeAll = () => setAsk({
    title: "Delete my net worth data?", body: "Every entry, loan, policy and the history is removed from StratLab. My Holdings isn't touched.", label: "Delete my net worth data",
    run: async () => { await api("/money/net-worth", { method: "DELETE" }); await load(); notify("Your net worth data is deleted."); },
  });
  const confirm = async () => {
    if (!ask) return;
    setBusy(true);
    try { await ask.run(); } catch (e) { fail(e); } finally { setBusy(false); setAsk(null); }
  };

  const t = view?.totals;
  const empty = view && !view.assets.length && !view.liabilities.length && !view.insurance.policies.length;
  const hist = useMemo(() => view?.history ?? [], [view?.history]);
  const full = view?.limit != null && view.count >= view.limit;

  // the history's range: the app's one range control, only the stretches the snapshots cover (O4)
  const days = useMemo(() => hist.map((h) => h.d), [hist]);
  const rng = useRange("networth", days);
  // two days typed under "Custom…" stand in place of one of the ranges, and live in the address like the filters
  const range = look.hist && isSpan(look.hist, days) ? look.hist : rng.value;
  // every snapshot is drawn; a partial one (something wasn't counted) is marked, so a dip it shows isn't read as a fall
  const shown = useMemo(() => cutSpan(hist.map((h) => ({ ...h, day: h.d })), range), [hist, range]);
  const marked = shown.flatMap((h, i) => (h.partial?.length ? [{ i, kind: "dot" as const, color: "var(--orange)" }] : []));
  const last = hist[hist.length - 1], move = t ? netWorthDelta(t.net, t.partial, hist, undefined, view?.valuation) : null;
  // LIVE7B-011: the chart is placed by date (the gap between two snapshots is the time between them, not one step each) and ends today, at
  // the total above, not at the last snapshot days ago; today's point is marked as the current total, not a snapshot
  const today = istToday();
  const nowPt = t && last && today > last.d.slice(0, 10) && shown[shown.length - 1]?.d === last.d ? { d: today, net: t.net, partial: t.partial ?? null } : null;
  const line = nowPt ? [...shown.map((h) => ({ d: h.d, net: h.net, partial: h.partial ?? null })), nowPt] : shown.map((h) => ({ d: h.d, net: h.net, partial: h.partial ?? null }));
  const lineMarks = nowPt ? [...marked, { i: line.length - 1, kind: "dot" as const, color: "var(--series-1)" }] : marked;

  const changeOf = move && <span className="nw-head-change"><Delta value={move.change}>{signedInrCompact(move.change)}</Delta> <span className="k-muted">{sinceNote(move, day, inrCompact)}</span></span>;
  const restated = t && !move ? restatedNote(hist, view?.valuation, day) : null;

  // the tables' columns, now what the CSV files hold; on the page each entry is an outlined row with its buttons in it (29 Dec 2026)
  const csvCol = <R,>(key: string, header: string, of: (r: R) => string | number | null | undefined): Column<R> => ({ key, header, cell: (r) => of(r) ?? "–", csv: (r) => of(r) ?? null });
  const assetCols: Column<Row>[] = [csvCol("asset", "Asset", (r) => r.name), csvCol("kind", "Kind", (r) => r.label), csvCol("how", "How it's worked out", (r) => r.rule), csvCol("day", "As of", (r) => r.as_of), csvCol("value", "Value", (r) => r.value)];
  // DG-011: a floating loan's rate after its resets, beside the sanctioned one
  const loanCols: Column<Row>[] = [csvCol("loan", "Loan", (r) => r.name), csvCol("rate", "Rate", loanRate), csvCol("owed", "Owed today", (r) => r.value), csvCol("emi", "EMI", (r) => r.facts.emi), csvCol("int", "Interest this FY", (r) => r.facts.interest_fy), csvCol("paid", "Interest paid so far", (r) => r.facts.interest_paid), csvCol("next", "Next EMI", (r) => r.facts.next_emi), csvCol("left", "EMIs left", (r) => r.facts.left), csvCol("ends", "Ends", (r) => r.facts.ends)];
  const policyCols: Column<Policy>[] = [csvCol("policy", "Policy", (p) => `${p.name}, ${p.label}, ${p.insurer}`), csvCol("sum", "Sum assured", (p) => p.sum_assured), csvCol("often", "Paid", (p) => p.frequency), csvCol("prem", "Premium", (p) => p.premium),
    ...(view?.insurance.policies.some((p) => p.next_due) ? [csvCol<Policy>("due", "Next due", (p) => p.next_due)] : []), csvCol("nom", "Nominee", (p) => p.nominee)];
  const editAct = (entry: Entry, id: string, name: string) => <><button type="button" className="btn quiet sm" onClick={() => startEdit(entry)} aria-label={`Edit ${name}`}>Edit</button>
    <button type="button" className="btn quiet sm" onClick={() => askRemove(id, name)} aria-label={`Remove ${name}`} title="Remove"><Trash size={14} /></button></>;
  const assetAct = (r: Row) => (r.entry ? editAct(r.entry, r.entry.id, r.name) : r.linked ? <Link className="btn quiet sm" to={r.linked} aria-label={`Open ${r.name}`}>Open</Link> : undefined);
  const loanAct = (r: Row) => <>{r.facts.left ? <button type="button" className="btn quiet sm" onClick={() => setPrepay(r)} aria-label={`Prepay ${r.name}`}>Prepay</button> : null}{editAct(r.entry!, r.entry!.id, r.name)}</>;
  const coverAct = (p: Policy) => editAct(p.entry, p.id, p.name);

  // the history's snapshots, each removable: under the chart when there is one (DP2-006), in the History row
  const snapCols: Column<Snapshot>[] = [
    { key: "d", header: "Date, and how it was taken", rowHeader: true, wrap: true, csv: (h) => h.d, cell: (h) => <><b>{dateOnly(h.d)}</b><span className="k-sub-line">{howTaken(h)}</span></> },
    { key: "n", header: "Net worth", numeric: true, csv: (h) => h.net, cell: (h) => <>{inr(h.net)}{h.partial?.length ? <span className="k-sub-line">partial</span> : null}</> },
    { key: "a", header: "Assets", numeric: true, csv: (h) => h.assets, cell: (h) => inr(h.assets) }, { key: "l", header: "Loans", numeric: true, csv: (h) => h.liabilities, cell: (h) => inr(h.liabilities) },
    { key: "x", header: "", action: true, corner: true, cell: (h) => (
      <button type="button" className="btn quiet sm" onClick={() => askRemoveSnapshot(h.d)} aria-label={`Remove the snapshot of ${dateOnly(h.d)}`} title="Remove this snapshot"><Trash size={14} /></button>) },
  ];
  // on the page the loans stand under the assets, so a side card holds crores without a sideways swipe; the CSV keeps a column for each
  const snapSeen = snapCols.filter((c) => c.key !== "l").map((c) => (c.key === "a" ? { ...c, header: "Assets, and loans", cell: (h: Snapshot) => <>{inr(h.assets)}<span className="k-sub-line">{h.liabilities ? `${inr(h.liabilities)} owed` : "no loans"}</span></> } : c));
  const snaps = [...hist].reverse(), snapsTable = <DataTable sort={false} label="The history's snapshots" rows={snaps} rowKey={(h) => h.d} columns={snapSeen} />;
  // "Prices as of" only over market prices: with none on the page the server dates it today, and "Prices as of 19 Oct" stood
  // before that day's open (R60-008)
  const drawn = (view?.assets ?? []).filter((r) => assetFits(r, look));
  const priced = !!view?.assets.some((r) => r.basis === "market price" && r.value);
  const drawable = !!view && (view.assets.some((x) => x.value) || view.liabilities.some((x) => x.value));
  const chips = filterChips([
    { label: "Show", value: look.show, fallback: "all", options: opts(NW_SHOW), onRemove: () => setLook({ show: "all" }) },
    { label: "Valued", value: look.valued, fallback: "any", options: opts(NW_VALUED), onRemove: () => setLook({ valued: "any" }) },
    { label: "Worth", value: look.least, fallback: "0", options: opts(NW_LEAST), unit: "₹", onRemove: () => setLook({ least: "0" }) },
    { label: "A block is", value: look.blocks, fallback: "kinds", options: opts(NW_BLOCKS), onRemove: () => setLook({ blocks: "kinds" }) },
    { label: "Order", value: look.order, fallback: "size", options: opts(NW_ORDER), onRemove: () => setLook({ order: "size" }) },
    { label: "History", value: look.hist, fallback: "", options: [{ value: look.hist, label: spanName(look.hist) }], onRemove: () => setLook({ hist: "" }) },
  ]);
  const historyPlan = view && <PlanNote>The net worth history is on the Basic plan{view.history_count ? ` (${view.history_count} snapshot${view.history_count === 1 ? "" : "s"} recorded so far)` : ""}.</PlanNote>;
  const goTo = (part: "assets" | "loans", id: string) => { openRow(part); window.setTimeout(() => document.getElementById(`nw-${id}`)?.scrollIntoView({ block: "center" }), 80); };
  // what is owned as a bar and a box a part, what is owed under it to the same scale; a part the filters leave out is grey and still counted
  const own = ownBlocks(view?.assets ?? [], look), owe = oweBlocks(view?.liabilities ?? []), ownSum = own.reduce((a, b) => a + b.value, 0), oweSum = owe.reduce((a, b) => a + b.value, 0), scale = Math.max(ownSum, oweSum);
  const partsOf = (part: "assets" | "loans", list: Block[]) => list.map((b) => ({ id: b.id, name: b.name, value: b.value, text: inr(b.value), icon: part === "loans" ? loanIcon(view?.liabilities.find((r) => r.id === b.rows[0])) : b.icon, tint: (b.faint ? "grey" : b.tint) as Tint, note: [b.rows.length > 1 && `${b.rows.length} entries`, b.faint && "left out by the filters"].filter(Boolean).join(", ") || undefined, onOpen: () => goTo(part, b.rows[0]) }));
  const cut = look.show !== "all" || look.valued !== "any" || look.least !== "0", facts = nwFacts(view?.assets ?? [], look), whole = ownBlocks(view?.assets ?? [], NW_VIEW), soon = soonRows(view?.assets ?? []);
  const of = (v: number) => (ownSum > 0 ? pctPlain((v / ownSum) * 100, v > 0 && v / ownSum < 0.1 ? 1 : 0) : "–");
  const sortPick = <R,>(ways: SortWay<R>[], key: "assets" | "loans" | "cover", n: number) => n > 1 && <Pick label="Sort" value={look[key]} fallback="" onChange={(v) => setLook({ [key]: v })} options={[{ value: "", label: "As added" }, ...ways.map((w) => ({ value: w.value, label: w.label }))]} testId={`nw-sort-${key}`} />;
  const noAct = <T,>(c: Column<T>[]) => c.filter((x) => !x.action);
  const classCols: Column<View["allocation"][number]>[] = [{ key: "n", header: "Asset class", cell: (x) => x.label, csv: (x) => x.label }, { key: "v", header: "Value", cell: (x) => x.value, csv: (x) => x.value }, { key: "p", header: "Share (%)", cell: (x) => x.pct, csv: (x) => x.pct }];
  return (
    <div className="k-page">
      <CalmHead eyebrow="Money · Portfolio" title="Net worth" asOf={dateOnceIn(view ?? error, priced ? view?.as_of : null)} asOfLabel="Prices as of"
        info="What you own minus what you owe: your stocks from My Holdings and mutual funds from your statement (both added on their own), plus the deposits, provident funds, gold, property and loans you add here. Each value shows how it's worked out and the date it's as of. Arithmetic on what you enter, not advice. Only you can see it, and you can delete it at any time." infoLabel="How this is worked out">
        {/* MO-2 (owner, 25 Oct): adding is the page's main action, so a full-size button at the top, not a small one in a card. (Owner, 29 Dec: one button; every kind is in its box.) */}
        {view ? <span className="nw-add">
          <button type="button" className="btn" disabled={!one} onClick={() => openAdd()}><Plus size={16} />Add an entry</button>
        </span> : error ? undefined : (
          // LIVE21B-008: the button's row is drawn with the page's first frame, the button held until the entries are read: the row came in at
          // 4.9-5.5 s live with the totals and moved everything under the lede 33 px (CLS 0.116 for a Free account)
          <span className="nw-add"><button type="button" className="btn" disabled><Plus size={16} />Add an entry</button></span>)}
      </CalmHead>

      {/* the row of filters and the picture's place are drawn with the first frame, so nothing moves when the totals come (LIVE21B-008) */}
      {(!view ? !error : drawable) && (
        <FilterBar label="Which of what you own" changed={changed} onReset={reset} chips={view ? chips : []} count={view ? `${drawn.length === view.assets.length ? "" : `${drawn.length} of `}${view.assets.length} asset${view.assets.length === 1 ? "" : "s"}` : undefined}>
          <Pick label="Show" value={look.show} fallback="all" onChange={(v) => setLook({ show: v })} options={opts(NW_SHOW)} disabled={!view} />
          <Pick label="Valued" value={look.valued} fallback="any" onChange={(v) => setLook({ valued: v })} options={opts(NW_VALUED)} disabled={!view} />
          <Pick label="Worth" value={look.least} fallback="0" onChange={(v) => setLook({ least: v })} options={opts(NW_LEAST)} disabled={!view} custom={{ kind: "range", unit: "₹", ...holdsOf((view?.assets ?? []).map((x) => x.value)) }} />
        </FilterBar>)}
      {!view && (error
        ? <ErrorState title="Your net worth couldn't be read" action={{ label: "Try again", onClick: () => { void load(); } }}>{error}</ErrorState>
        : <Card className="viz-hero"><div className="mp-pic mp-wait"><Skeleton label="Adding up your net worth" lines={8} /></div></Card>)}
      {view && t && (
        <>
          {empty && (
            // LIVE4-012: no second "Add an entry" 400px under the first: the button at the top is the way in, and the empty card says where it is
            <EmptyState title="Nothing added yet">
              Add your savings, deposits, EPF or a loan with Add an entry at the top. Stocks in <Link className="link" to="/holdings">My Holdings</Link> are added to the total on their own once you have some there.
            </EmptyState>
          )}
          {/* the history can hold a snapshot from entries since removed (R7M-012: ₹2,43,481.78 on 8 Oct beside "Nothing added yet"):
              it is said, and can be removed below, so it doesn't reappear in the chart when the next entry is added */}
          {empty && view.history_allowed && hist.length > 0 && (
            <Notice tone="warn" role="status" label="Kept history">
              The history still holds {hist.length === 1 ? "a snapshot" : `${hist.length} snapshots`} from earlier entries (latest {inr(hist[hist.length - 1].net)} on {day(hist[hist.length - 1].d)}), though nothing is entered now.
              {hist.length === 1 ? " It" : " They"} will show in the chart again once you add an entry; remove {hist.length === 1 ? "it" : "them"} below if {hist.length === 1 ? "it isn't" : "they aren't"} yours.
            </Notice>
          )}

          {empty && view.history_allowed && hist.length > 0 && <div className="nw-snaps" data-testid="nw-snapshots">{snapsTable}</div>}

          <Behind page="networth" rows={[
            { id: "stand", open: "wide", name: "Where you stand", what: "Only you can see this page", body: () => <BehindPart label="Totals">
              <SumRow label="Where you stand" parts={[{ label: "Net worth", value: inr(t.net), note: changeOf ?? undefined, testId: "nw-net" },
                { op: "=", label: "What you own", value: inr(t.assets), note: view.assets.length ? `in ${view.assets.length} place${view.assets.length === 1 ? "" : "s"}` : "nothing entered", testId: "nw-own" },
                { op: "−", label: "What you owe", value: inr(t.liabilities), note: view.liabilities.length ? `${view.liabilities.length} loan${view.liabilities.length === 1 ? "" : "s"}` : "no loans entered", testId: "nw-owe" }]} />
              {t.partial && t.partial.length > 0 && <Notice tone={t.partial_lasting ? "info" : "warn"} role="status" label="Partial total">Not in this total: {t.partial.join("; ")}. {t.partial_lasting ? "The history goes on meanwhile, with each snapshot marked partial." : "Only the monthly snapshot is kept meanwhile, marked partial."}</Notice>}
              <Notes testId="nw-notes" items={[restated, ...(t.notes ?? []), t.oldest_as_of && `The oldest value you entered is as of ${day(t.oldest_as_of)}.`]} />
            </BehindPart> },
            drawable && { id: "class", open: "wide", name: "What you own", what: "by asset class, and what you owe to the same scale", csv: { name: "net-worth-by-class", label: "By asset class", columns: classCols, rows: view.allocation }, body: () => <BehindPart label="What you own" tools={<ViewControls>
              <Pick label="A block is" value={look.blocks} fallback="kinds" onChange={(v) => setLook({ blocks: v })} options={opts(NW_BLOCKS)} />
              <Pick label="Order" value={look.order} fallback="size" onChange={(v) => setLook({ order: v })} options={opts(NW_ORDER)} />
            </ViewControls>}>
              <div className="nw-parts" data-testid="nw-picture">
                {own.length > 0 && <><SplitBar label="What you own" parts={partsOf("assets", own)} of={scale} /><ShareBoxes label="What you own" parts={partsOf("assets", own)} /></>}
                {cut && own.length > 0 && <p className="k-note" data-testid="nw-picked">Picked by the filters: {inr(facts.picked)}, {of(facts.picked)} of what you own. What they leave out is grey.</p>}
                {owe.length > 0 && <><h3 className="k-sub">What you owe</h3><SplitBar label="What you owe" parts={partsOf("loans", owe)} of={scale} /><ShareBoxes label="What you owe" parts={partsOf("loans", owe)} /></>}
                <p className="k-note">{own.length > 0 ? "Shares are of what you own" : ""}{owe.length ? `${own.length ? "; a" : "A"} loan's is of what you owe, drawn to the same scale.` : ". A loan is drawn under it to the same scale; you owe nothing now."}{moved(own) && " Shares are rounded so that they add up to 100%. The CSV has each share on its own."}</p>
                {own.length > 0 && <FigureTiles label="What it is made of" cols={4} testId="nw-tiles" tiles={[{ icon: "line", tint: "blue", label: "In shares and funds", value: of(facts.shares), note: "of what you own" }, { icon: "star", tint: "gold", label: "The largest part", value: of(whole[0]?.value ?? 0), note: whole[0]?.name },
                  { icon: "card", tint: "red", label: "Loans", value: of(oweSum), note: "of what you own" }, { icon: "list", tint: "grey", label: "Entries", value: view.assets.length, note: view.liabilities.length ? `and ${view.liabilities.length} loan${view.liabilities.length === 1 ? "" : "s"}` : "and no loan" }]} />}
              </div>
            </BehindPart> },
            ownSum > 0 && { id: "soon", open: "side", name: "How soon you can use it", what: "every rupee of what you own is in one of these", body: () => <BehindPart label="How soon you can use it">
              <IndexBars label="How soon you can use it" testId="nw-soon" rows={soon.map((x) => ({ id: x.id, name: x.name, sub: x.what, value: x.value, text: inr(x.value), tint: x.tint, tag: <span className="k-muted">{of(x.value)}</span> }))} />
              <p className="k-note">Shares are of what you own, {inr(t.assets)}. What can be sold or taken out, never whether to.</p>
            </BehindPart> },
            // the chart waits for a third snapshot (RC2B-020); until then this row says when it starts and lists the ones there are
            view.history_allowed && !empty && { id: "history", open: "main", name: "Over time", count: hist.length, what: hist.length >= 3 ? `since ${day(hist[0].d)}` : "the chart starts at the third snapshot", csv: { name: "net-worth-history", label: "Net worth at each snapshot", columns: [...noAct(snapCols), { key: "w", header: "How it was taken", csv: howTaken, cell: howTaken }], rows: snaps },
              body: () => <BehindPart label="Over time" tools={hist.length >= 3 && <SpanPick times={days} options={rng.options} value={range} fallback="all" onChange={(v) => { if (parseCustom(v)) setLook({ hist: v }); else { setLook({ hist: "" }); rng.pick(v); } }} testId="nw-range" />}
                info="Net worth at each snapshot: the 1st of each month and the days you changed an entry.">
              {hist.length >= 3 ? every ? null : line.length > 1 ? (
              <XYChart series={[{ values: line.map((h) => h.net), color: "var(--series-1)", label: "Net worth", area: { color: "var(--series-1)", base: 0 } }]}
                times={line.map((h) => h.d)} x={line.map((h) => Date.parse(h.d))} labels={nowPt ? line.map((h, i) => (i === line.length - 1 ? `${dateOnly(h.d)} · now (not a snapshot)` : dateOnly(h.d))) : undefined} points={lineMarks} format={(v) => inr(v)} axisFormat={(v) => axisInr(v)} ariaLabel="Net worth over time" height={220} testId="networth-chart" ranges={false} table={false} />
              ) : <p className="k-note">Fewer than two snapshots between those days.</p>
                : <p className="k-note">A snapshot is taken on the 1st of each month and whenever you change an entry; the chart starts at the third{hist.length > 0 ? ` (${hist.length === 1 ? `the first is from ${day(hist[0].d)}` : `${hist.length} so far, the latest from ${day(last.d)}`})` : ""}.</p>}
              {hist.length >= 3 && <div className="nw-hist-foot"><p className="k-note">{hist.length} snapshots, on the 1st of each month and whenever you change an entry, the last on {day(last.d)}{nowPt ? "; the line ends today at the total above" : ""}.{marked.length > 0 && " Marked points are partial: something wasn't counted that day (named in the list)."}</p>
                <button type="button" className="btn quiet sm" aria-expanded={every} onClick={() => setEvery(!every)}>{every ? "Back to the line" : "See every date"}</button></div>}
              {hist.length > 0 && (every || hist.length < 3) && <div className="nw-snaps" data-testid="nw-snapshots">{snapsTable}</div>}
            </BehindPart> },
            !view.history_allowed && !empty && { id: "history", open: "main", name: "Over time", what: "net worth at each snapshot", body: () => <BehindPart label="Over time">{historyPlan}</BehindPart> },
            view.assets.length > 0 && { id: "assets", open: "wide", name: "Assets", count: drawn.length, what: "each value, how it's worked out and its date", csv: { name: "net-worth-assets", label: "Assets", columns: noAct(assetCols), rows: drawn }, body: () => <BehindPart label="Your assets" tools={sortPick(ASSET_WAYS, "assets", drawn.length)}>
              {drawn.length ? <div className="rows-long"><Rows label="Assets">{sortRows(drawn, ASSET_WAYS, look.assets).map((r) => (
                <BoxRow key={r.id} id={`nw-${r.id}`} icon={iconOfClass(r.kind)} tint={tintOfClass(r.class ?? r.kind)} name={<>{r.name}{!r.name.endsWith(r.label) && <span className="k-note"> · {r.label}</span>}{r.basis === "as entered" && <span className="k-note"> · as entered</span>}</>}
                  value={r.value == null ? "–" : inr(r.value)} under={`as of ${day(r.as_of)}`} actions={assetAct(r)}>{r.rule}<Facts r={r} tax={view.deposit_tax} /></BoxRow>))}</Rows></div>
                : <p className="k-note">No asset matches the filters at the top.</p>}
              {view.gold_price && <p className="k-note">Gold at {inr(view.gold_price.per_g)} a gram (24 carat), from the front-month gold future on the commodity exchange, as of {day(view.gold_price.as_of)}.</p>}
            </BehindPart> },
            view.liabilities.length > 0 && { id: "loans", open: "wide", name: "Loans", count: view.liabilities.length, what: "owed today, EMI, interest and end date; prepay here", csv: { name: "net-worth-loans", label: "Loans", columns: noAct(loanCols), rows: view.liabilities }, body: () => <BehindPart label="Your loans" tools={sortPick(LOAN_WAYS, "loans", view.liabilities.length)}>
              <Rows label="Loans">{sortRows(view.liabilities, LOAN_WAYS, look.loans).map((r) => (
                <BoxRow key={r.id} id={`nw-${r.id}`} icon={loanIcon(r)} tint={tintOfClass("loan")} name={r.name} actions={loanAct(r)}
                  below={<FigureLine label={r.name} figures={[{ label: "Owed today", value: inr(r.value) }, { label: "EMI", value: r.facts.emi != null ? inr(r.facts.emi) : "–" }, { label: "Interest this FY", value: r.facts.interest_fy != null ? inr(r.facts.interest_fy) : "–" },
                    r.facts.interest_paid != null && { label: "Interest so far", value: inr(r.facts.interest_paid) },
                    r.facts.left != null && { label: "EMIs left", value: r.facts.left, note: r.facts.next_emi ? `next ${fmtDate(r.facts.next_emi, { year: false })}` : undefined }, { label: "Ends", value: r.facts.ends ? day(r.facts.ends) : "–" }]} />}>{loanRate(r)}{r.basis === "as entered" ? " · as entered" : ""}</BoxRow>))}</Rows>
              <p className="k-note">Owed as of {day(view.as_of)}, worked out from the amount, rate, tenure and start date you entered (reducing balance, monthly EMIs). Your lender's statement is the final word.</p>
            </BehindPart> },
            view.liabilities.length > 0 && { id: "loan-check", open: "wide", name: "Is your rate following its benchmark?", what: "a floating loan's rate against the repo or T-bill rate", body: () => <LoanCheck version={`${view.count}|${view.liabilities.map((l) => JSON.stringify(l.entry)).join("|")}`} /> },
            view.insurance.policies.length > 0 && { id: "policies", open: "wide", name: "Insurance policies", count: view.insurance.policies.length, what: "each policy's cover, premium and next date", now: <>Premiums a year: {inr(view.insurance.yearly_premium)}</>, csv: { name: "insurance-policies", label: "Insurance policies", columns: noAct(policyCols), rows: view.insurance.policies }, body: () => <BehindPart label="Your policies" tools={sortPick(COVER_WAYS, "cover", view.insurance.policies.length)}>
              <Rows label="Insurance policies">{sortRows(view.insurance.policies, COVER_WAYS, look.cover).map((p) => (
                <BoxRow key={p.id} icon="shield" tint={tintOfClass("policy")} name={p.name} actions={coverAct(p)} below={<FigureLine label={p.name} figures={[{ label: "Sum assured", value: inr(p.sum_assured) }, { label: "Premium", value: inr(p.premium), note: p.frequency === "single" ? "once" : p.frequency },
                  !!p.next_due && { label: "Next due", value: day(p.next_due), note: p.due_in === 0 ? "due today" : `due in ${p.due_in} day${p.due_in === 1 ? "" : "s"}`, tone: (p.due_in ?? 99) <= 30 ? "due" : undefined }, { label: "Nominee", value: p.nominee || "Not entered" }]} />}>{p.label} · {p.insurer}</BoxRow>))}</Rows>
              <p className="k-note">A due date that has passed moves on by the payment period. Policies aren't counted in net worth.</p>
            </BehindPart> },
            !empty && { id: "yours", open: "wide", name: "Your data", what: "every entry in one file, or all of it gone", body: () => <BehindPart label="Your data"><SlimRow name={`${view.count} ${view.count === 1 ? "entry" : "entries"} of your own`} testId="nw-yours" actions={<>
              {!empty && <button type="button" className="btn quiet" onClick={download}><Download size={16} />Download CSV</button>}
              <button type="button" className="btn danger" onClick={removeAll}><Trash size={16} />Delete my net worth data</button></>}>Kept with your account only.</SlimRow></BehindPart> },
            // TABLE-SWEEP: the qualifiers as numbered notes, not one long paragraph
            { id: "how", name: "How the values are worked out", body: () => <HowMade><Notes label="How the values are worked out" items={[
              <>Rates used unless you enter your own: EPF {view.rates.epf_note}; PPF {view.rates.ppf_note}; sovereign gold bonds {view.rates.sgb}% a year on the issue price.</>,
              "Deposits use the bank's usual method: whole periods compounded, simple interest on the days after.",
              "Values are before tax. Property and anything marked \"as entered\" is your own figure.",
              "Your entries are stored with your account only and never shared.",
            ]} /></HowMade> },
          ]} />
          <p className="k-note">Arithmetic on what you enter, not advice.</p>
          {/* what the plan includes, said where the numbers are: the menu has no lock on this page, it is free in the main */}
          {view.limit != null && <SlimRow icon="list" name={<>{view.count} of {view.limit} free entries used</>} actions={<Link className="btn quiet" to="/plans">See Basic</Link>}>Basic keeps as many as you like, with the monthly history.</SlimRow>}
          {!view.history_allowed && empty && historyPlan}
        </>
      )}

      {/* adding: pick what it is, then its few boxes, in one pop-up (the page stays where it was) */}
      {adding && view && (
        <Modal title={step === "form" ? `Add: ${FORM[kind].title}` : "Add an entry"} onClose={() => { setAdding(false); setStep("pick"); }} wide>
          <div className="k-stack">
            {/* LIVE1B-073: at the limit the note below says it (and the page behind it says the count): not three times in one dialog */}
            {view.limit != null && !full && <span className="k-note">{view.count} of {view.limit} entries on your plan · <Link className="link" to="/plans">more with Basic</Link></span>}
            {/* the one lock wording (DP2-022): the plan and its count, then what Basic gives; the note adds the price */}
            {full ? <PlanNote plan="basic">Your {me?.plan_info.name ?? "Free"} plan keeps {view.limit} entries. Delete one to add another. Basic has no limit on entries, and adds the monthly history chart.</PlanNote>
              : step === "pick" ? <div className="nw-kinds"><p>Pick what it is, then fill in a few boxes.</p>
                <TilePicker label="What is it?" groups={TILES} value={kind} onChange={(k) => { setKind(k as Kind); setAddStart(fresh(k as Kind)); setStep("form"); setFieldErrs(null); }} />
                <p>Shares and mutual funds come in on their own, from My Holdings and your fund statement.</p></div>
              : <>
                <button type="button" className="btn quiet sm k-btn-end" onClick={() => setStep("pick")}>← Back</button>
                <EntryForm key={kind} kind={kind} start={addStart} busy={busy} saveLabel="Add" onSave={addOne} serverErrors={fieldErrs} onCancel={() => { setAdding(false); setStep("pick"); }} />
              </>}
          </div>
        </Modal>
      )}
      {edit && (
        <Modal title={`Edit: ${FORM[edit.kind].title}`} onClose={() => setEdit(null)} wide>
          <EntryForm kind={edit.kind} start={edit.form} busy={busy} saveLabel="Save" serverErrors={fieldErrs}
            onSave={async (b) => { if (await send(`/money/net-worth/items/${edit.id}`, "PUT", b, "Saved.")) setEdit(null); }} onCancel={() => setEdit(null)}
            onRemove={() => { const id = edit.id, name = String(edit.form.name || FORM[edit.kind].title); setEdit(null); askRemove(id, name); }} />
        </Modal>
      )}
      {prepay && <PrepayBox loan={prepay} onClose={() => setPrepay(null)} />}
      {ask && <ConfirmDialog title={ask.title} confirmLabel={ask.label} busy={busy} onConfirm={() => void confirm()} onClose={() => setAsk(null)}>{ask.body}</ConfirmDialog>}
    </div>
  );
}

/** feat111: the member switcher on top, the page below drawn again for the person picked. */
export function NetWorthPage() {
  return <MemberScope family><NetWorthPageInner /></MemberScope>;
}
