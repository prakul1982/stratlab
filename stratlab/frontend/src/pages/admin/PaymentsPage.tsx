import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../../lib/api";
import { useApp } from "../../lib/app";
import { usePricing } from "../../lib/currency";
import { ago, dateOnly, istToday, money } from "../../lib/format";
import { TYPED, useViewState } from "../../lib/viewState";
import { openInvoice } from "../../components/InvoicesCard";
import { Card, DataTable, ErrorState, Notice, Skeleton, StatusList, StatusRow, type Column } from "../../components/kit";
import { Behind, FigureStrip, FilterBar, FindBox, Pick, filterChips, useSize } from "../../components/viz";
import { useAdmin } from "./AdminContext";
import { AdminHead } from "./AdminHead";
import { invoiceWarning, withUsd } from "./attention";
import { SUB_WORDS, THINGS, monthBars, periodDays, shortRupees, subState, thingLabel, type MonthBar, type Payment, type SubState } from "./money";
import { subsSummary } from "./subs";
import { PaymentsPausePanel } from "./PaymentsPausePanel";
import "./payments.css";

interface BillingCheck {
  key_id: string; mode: string; secret_length: number; webhook_secret_set: boolean; keys_ok: boolean; keys_error: string | null;
  plans: { label: string; id: string | null; ok: boolean; detail: string | null }[];
  international?: { enabled: boolean | null; info?: boolean; detail: string }; currencies?: string[];
}
type Sub = { id: string; status: string; plan: string | null; plan_id: string | null; created_at: string | null; current_end: string | null; paid_count: number | null;
  /** who it is for (a real user's address, "Test account"), what it charges and how often (LIVE1C-007) */
  user?: string | null; amount?: number | null; currency?: string | null; period?: string | null };
type Refund = { id: string; payment_id: string; amount: number; currency: string; status: string; created_at: string | null };
type Failed = { id: string; amount: number; currency: string; created_at: string | null; why: string | null };
type Month = { month: string; by_currency: Record<string, number>; bought?: Record<string, { count: number; by_currency: Record<string, number> }> };
/** Straight from Razorpay (DJ-016, DJ-017), read only: the key's mode, the last webhook, and the newest subscriptions,
 * refunds and failed payments; with StratLab's own invoices of the last two financial years. */
export type Activity = { provider?: string; mode: string; enabled: boolean; last_webhook: { at: string; event: string } | null; currency_plans: string[];
  subscriptions: Sub[]; refunds: Refund[]; failed: Failed[]; errors: Record<string, string>; revenue_by_month?: Month[]; payments?: Payment[] };

const subsCols = (rate: number): Column<Sub>[] => [
  { key: "user", header: "User", rowHeader: true, wrap: true, cell: (x) => (
    <span className="k-stack tight"><span className="adm-break">{x.user ?? "Unknown user"}</span><span className="adm-mono k-muted">{x.id}</span></span>) },
  { key: "plan", header: "Plan", cell: (x) => (x.plan ? x.plan[0].toUpperCase() + x.plan.slice(1) : x.plan_id ?? "–") },
  { key: "amt", header: "Amount", numeric: true, sortValue: (x) => x.amount ?? null, cell: (x) => (x.amount != null ? `${withUsd(x.amount, x.currency ?? "INR", (v, c) => money(v, c), rate)} ${x.period === "year" ? "a year" : "a month"}` : "–") },
  { key: "st", header: "State", cell: (x) => <>{SUB_WORDS[subState(x)]} <span className="k-muted">({x.status})</span></> },
  { key: "made", header: "Started", cell: (x) => dateOnly(x.created_at) },
  { key: "end", header: "Paid to", cell: (x) => dateOnly(x.current_end) },
  { key: "n", header: "Payments", numeric: true, cell: (x) => x.paid_count ?? 0 },
];
const REFUNDS: Column<Refund>[] = [
  { key: "id", header: "Refund", rowHeader: true, cell: (x) => <span className="adm-mono">{x.id}</span> },
  { key: "pay", header: "Payment", cell: (x) => <span className="adm-mono">{x.payment_id}</span> },
  { key: "amt", header: "Amount", numeric: true, cell: (x) => money(x.amount, x.currency, 2) },
  { key: "st", header: "State", cell: (x) => x.status },
  { key: "at", header: "When", cell: (x) => dateOnly(x.created_at) },
];
const FAILED: Column<Failed>[] = [
  { key: "id", header: "Payment", rowHeader: true, cell: (x) => <span className="adm-mono">{x.id}</span> },
  { key: "amt", header: "Amount", numeric: true, cell: (x) => money(x.amount, x.currency, 2) },
  { key: "why", header: "Why", wrap: true, cell: (x) => x.why ?? "–" },
  { key: "at", header: "When", cell: (x) => dateOnly(x.created_at) },
];
const monthName = (m: string, year = false) => new Date(`${m}-01T00:00:00Z`).toLocaleDateString("en-GB", { month: "short", ...(year ? { year: "numeric" } : {}), timeZone: "UTC" }).replace("Sept", "Sep");

/** The Payments row's facts (DJ-017): the mode, when Razorpay last reached us, and which currencies charge as themselves. */
export function paymentsFacts(a: Activity | null): string {
  if (!a) return "";
  const hook = a.last_webhook?.at ? `last webhook ${ago(a.last_webhook.at)}${a.last_webhook.event ? ` (${a.last_webhook.event})` : ""}` : "no webhook received yet";
  const cur = a.currency_plans.length ? `plans of their own in ${a.currency_plans.join(", ")}` : "every currency charged in rupees";
  return `${a.mode === "live" ? "Live" : a.mode === "test" ? "Test" : "Unknown"} mode, ${hook}, ${cur}`;
}

/** The months as bars, each stacked by what was bought, its total over it. */
function MoneyBars({ bars }: { bars: MonthBar[] }) {
  const [box, { w, h }] = useSize<HTMLDivElement>();
  const [on, setOn] = useState<number | null>(null);
  const top = Math.max(...bars.map((b) => b.total), 1), slot = w / Math.max(1, bars.length), wide = Math.min(54, slot * 0.62), base = h - 24, tall = base - 24, every = Math.max(1, Math.ceil(34 / slot));
  const b = on != null ? bars[on] : null;
  return (
    <div ref={box} className="pay-bars" onPointerLeave={() => setOn(null)}>
      {w > 0 && <svg width={w} height={h} role="img" aria-label={`Money in by month: ${bars.map((x) => `${monthName(x.month, true)} ${shortRupees(x.total)}`).join(", ")}`}>
        <line className="viz-grid" x1="0" x2={w} y1={base} y2={base} />
        {bars.map((x, i) => {
          let y = base;
          return (
            <g key={x.month} onPointerEnter={() => setOn(i)} onPointerDown={() => setOn(i)}>
              <rect x={i * slot} width={slot} height={h} fill="transparent" />
              {x.parts.filter((p) => p.value > 0).map((p) => { const ph = Math.max(1.5, (p.value / top) * tall); y -= ph; return <rect key={p.id} className={`pay-c ${p.id}`} x={i * slot + (slot - wide) / 2} y={y} width={wide} height={Math.max(1, ph - 1.5)} rx="1.5" />; })}
              {x.total > 0 && slot > 40 && <text className="viz-bold" x={(i + .5) * slot} y={y - 7} textAnchor="middle">{shortRupees(x.total)}</text>}
              {(i % every === 0) && <text x={(i + .5) * slot} y={h - 6} textAnchor="middle">{monthName(x.month)}</text>}
            </g>);
        })}
      </svg>}
      {b && <p className="pay-tip" role="status"><b>{monthName(b.month, true)}</b> {!b.count ? "nothing came in" : `${money(b.total, "INR")} from ${b.count} payment${b.count === 1 ? "" : "s"}: ${b.parts.filter((p) => p.value).map((p) => `${thingLabel(p.id)} ${money(p.value, "INR")}`).join(", ")}`}</p>}
    </div>
  );
}

/** How many people are on each plan, on a root scale. */
function PlanBars({ rows }: { rows: { id: string; label: string; n: number }[] }) {
  const [box, { w }] = useSize<HTMLUListElement>();
  const top = Math.sqrt(Math.max(...rows.map((r) => r.n), 1));
  return (
    <ul className="pay-plans" ref={box}>{rows.map((r) => (
      <li key={r.id}><span>{r.label}</span><b>{r.n.toLocaleString("en-IN")}</b>
        <svg width="100%" height="8" aria-hidden="true">{r.n > 0 && <rect className={`pay-c ${r.id}`} width={Math.max(4, (Math.sqrt(r.n) / top) * w)} height="8" rx="3" />}</svg></li>))}</ul>
  );
}

const STATES: { value: string; label: string }[] = [{ value: "all", label: "All" }, ...(Object.keys(SUB_WORDS) as SubState[]).map((v) => ({ value: v as string, label: SUB_WORDS[v] }))];
const PLANS = [{ value: "all", label: "All" }, ...THINGS.map((t) => ({ value: t.id as string, label: t.label }))];
const PERIODS = [{ value: "3m", label: "3 months" }, { value: "6m", label: "6 months" }, { value: "12m", label: "12 months" }];

/** Admin → Money → Payments: the money that came in by month and by what was bought, who is on which plan, what renews or failed, and every list closed under it. Read only, but for the switch
 * that pauses new payments (PaymentsPausePanel.tsx). */
export function PaymentsPage() {
  const { fail } = useApp();
  const { ov } = useAdmin();
  const go = useNavigate();
  const [check, setCheck] = useState<BillingCheck | null>(null);
  const [busy, setBusy] = useState(false);
  const [act, setAct] = useState<Activity | null>(null);
  const [actFailed, setActFailed] = useState(false);
  const [q, setQ] = useState("");
  const { rate } = usePricing();          // rupees a dollar, for the dollar figure beside each rupee sum (admin90)
  const { view, set, reset } = useViewState("admin-payments", { plan: "all", state: "all", period: "6m" }, { plan: PLANS.map((p) => p.value), state: STATES.map((s) => s.value), period: [...PERIODS.map((p) => p.value), TYPED] });
  useEffect(() => { api<Activity>("/admin/billing/activity").then(setAct).catch((e) => { setActFailed(true); fail(e); }); }, [fail]);
  const run = async () => {
    setBusy(true);
    try { setCheck(await api<BillingCheck>("/admin/billing/check", { method: "POST" })); } catch (e) { fail(e); } finally { setBusy(false); }
  };
  const cf = act?.provider === "cashfree", who = cf ? "Cashfree" : "Razorpay";
  const on = !!ov?.server.billing_enabled, st = ov?.stats, today = istToday();
  const empty = invoiceWarning(ov?.server.invoice_seller);        // R7M-001: the first invoice would contradict the Plans page
  const { from, to } = periodDays(view.period, today), word = q.trim().toLowerCase();
  const inPeriod = (d: string | null) => !d || (d.slice(0, 10) >= from && d.slice(0, 10) <= to), has = (...t: (string | null | undefined)[]) => !word || t.some((x) => x?.toLowerCase().includes(word));
  const got = useMemo(() => {
    const payments = (act?.payments ?? []).filter((p) => (view.plan === "all" || thingLabel(p.bought) === thingLabel(view.plan)) && p.date >= from && p.date <= to && (!word || [p.email, p.number].some((x) => x?.toLowerCase().includes(word))));
    return { payments, ...monthBars(payments, from, to, rate) };
  }, [act, view.plan, from, to, word, rate]);
  const subs = (act?.subscriptions ?? []).filter((x) => (view.plan === "all" || x.plan === view.plan) && (view.state === "all" || subState(x) === view.state) && inPeriod(x.created_at) && has(x.user, x.id));
  const refunds = (act?.refunds ?? []).filter((x) => inPeriod(x.created_at) && has(x.id, x.payment_id)), failed = (act?.failed ?? []).filter((x) => inPeriod(x.created_at) && has(x.id, x.why));
  const soon = new Date(Date.parse(`${today}T00:00:00Z`) + 7 * 864e5).toISOString().slice(0, 10);
  const renew = (act?.subscriptions ?? []).filter((x) => subState(x) === "paid" && x.current_end && x.current_end.slice(0, 10) >= today && x.current_end.slice(0, 10) <= soon);
  const total = got.bars.reduce((n, b) => n + b.total, 0), unpaid = (act?.subscriptions ?? []).filter((x) => x.status === "created").length;
  const paying = st?.paying ? st.paying.basic + st.paying.pro : null, given = st?.given ? st.given.basic + st.given.pro : null;
  const payCols: Column<Payment>[] = [
    { key: "who", header: "Person", rowHeader: true, wrap: true, cell: (p) => p.email ?? "–" }, { key: "what", header: "Bought", cell: (p) => thingLabel(p.bought) },
    { key: "amt", header: "Amount", numeric: true, sortValue: (p) => p.total, cell: (p) => withUsd(p.total, p.currency, (v, c) => money(v, c, 2), rate) }, { key: "at", header: "Paid on", sortValue: (p) => p.date, cell: (p) => dateOnly(p.date) },
    { key: "inv", header: "Invoice", cell: (p) => (p.number ? <button type="button" className="link" onClick={() => openInvoice(p.number!).catch(fail)}>{p.number}</button> : "–") }];
  const monthCols: Column<MonthBar>[] = [{ key: "m", header: "Month", rowHeader: true, sortValue: (b) => b.month, cell: (b) => monthName(b.month, true) }, { key: "n", header: "Payments", numeric: true, cell: (b) => b.count },
    ...THINGS.map((t): Column<MonthBar> => ({ key: t.id, header: t.label, numeric: true, sortValue: (b) => b.parts.find((p) => p.id === t.id)!.value, cell: (b) => money(b.parts.find((p) => p.id === t.id)!.value, "INR") })),
    { key: "t", header: "Total", numeric: true, sortValue: (b) => b.total, cell: (b) => withUsd(b.total, "INR", (v, c) => money(v, c), rate) }];
  const held = act?.payments?.length ? act.payments[act.payments.length - 1].date : undefined;
  const custom = { kind: "dates" as const, max: today, ...(held ? { min: held } : {}) };
  const err = (key: string) => act?.errors[key] && <p className="k-small k-down">{act.errors[key]}</p>;
  return (
    <>
      <AdminHead lede="Read from the payment service now. Nothing on this page changes anything there. New payments can be paused here.">
        <button type="button" className="btn outline sm" disabled={busy} onClick={run}>{busy ? `Asking ${who}…` : "Check the setup"}</button>
        <a className="btn outline sm" href={cf ? "https://merchant.cashfree.com/" : "https://dashboard.razorpay.com/"} target="_blank" rel="noopener noreferrer">Open {who}</a>
      </AdminHead>
      {empty && (
        <Notice tone="warn" role="status" label="Invoice seller details" className="adm-invoice-warning" action={{ label: "Fill them in", onClick: () => go("/admin/money/invoices") }}>{empty}</Notice>
      )}
      <PaymentsPausePanel />
      <FilterBar onReset={() => { setQ(""); reset(); }} chips={filterChips([
        { label: "Plan", value: view.plan, fallback: "all", options: PLANS, onRemove: () => set({ plan: "all" }) }, { label: "State", value: view.state, fallback: "all", options: STATES, onRemove: () => set({ state: "all" }) },
        { label: "Period", value: view.period, fallback: "6m", options: PERIODS, onRemove: () => set({ period: "6m" }) }])}>
        <Pick label="Plan" value={view.plan} fallback="all" options={PLANS} onChange={(plan) => set({ plan })} />
        <Pick label="State" value={view.state} fallback="all" options={STATES} onChange={(state) => set({ state })} />
        <Pick label="Period" value={view.period} fallback="6m" options={PERIODS} custom={custom} onChange={(period) => set({ period })} />
        <FindBox label="Find a person" value={q} onChange={setQ} />
      </FilterBar>
      {check && (
        <Card label="Payments setup" testId="billing-check">
          <h2 className="adm-sub">The setup, as {who} answers it now</h2>
          <StatusList label="Payments setup">
            <StatusRow state={check.keys_ok ? "ok" : "bad"} label={`Keys (${check.mode} mode)`}
              detail={check.keys_ok ? `${who} accepts key ${check.key_id}` : `Key ${check.key_id}, secret ${check.secret_length} characters: ${check.keys_error}. Check the key in ${who} and paste BOTH the new Key ID and secret into Railway.`} />
            {check.plans.map((p) => <StatusRow key={p.label} state={p.ok ? "ok" : p.id ? "bad" : "warn"} label={p.label} detail={p.detail ?? ""} />)}
            <StatusRow state={check.webhook_secret_set ? "ok" : "bad"} label="Webhook secret" detail={check.webhook_secret_set ? "Set" : "RAZORPAY_WEBHOOK_SECRET is missing"} />
            {check.international && <StatusRow state={check.international.enabled === true ? "ok" : check.international.info ? "warn" : check.international.enabled === false ? "bad" : "warn"}
              label="International cards" detail={`${check.international.detail}${check.currencies?.length ? ` Plans are priced in ${check.currencies.join(", ")}.` : ""}`} />}
          </StatusList>
        </Card>
      )}
      <Card label="Money in" className="pay-card" testId="pay-picture">
        {!act ? (actFailed ? <ErrorState title={`${who} couldn't be read`} /> : <Skeleton label="Reading the payments" lines={8} />) : <>
          <div className="pay-two">
            <section aria-label="Money in, by what was bought">
              <div className="viz-headline"><h2>Money in, by what was bought</h2><span className="k-note">{total ? withUsd(Math.round(total), "INR", (v, c) => money(v, c), rate) : `${dateOnly(from)} to ${dateOnly(to)}`}</span></div>
              {total ? <MoneyBars bars={got.bars} /> : <div className="pay-none"><b>No money came in between {dateOnly(from)} and {dateOnly(to)}{view.plan !== "all" || word ? " with these choices" : ""}.</b><span>Each payment draws itself here by month, split by what was bought.</span></div>}
              <ul className="pay-legend" aria-label="What the colours mean">{THINGS.filter((t) => t.id !== "other" || got.bars.some((b) => b.parts.some((p) => p.id === "other" && p.value))).map((t) => <li key={t.id}><i className={t.id} />{t.label}</li>)}</ul>
              {got.left > 0 && <p className="k-note">{got.left} payment{got.left === 1 ? "" : "s"} in other currencies {got.left === 1 ? "is" : "are"} in the list below, not in the bars.</p>}
            </section>
            <section aria-label="People on each plan">
              <h2>People on each plan</h2>
              {!st ? <Skeleton label="Counting" lines={3} /> : <PlanBars rows={[{ id: "free", label: "Free", n: st.plans.free }, { id: "basic", label: "Basic, paying", n: st.paying?.basic ?? st.plans.basic }, { id: "pro", label: "Pro, paying", n: st.paying?.pro ?? st.plans.pro },
                ...(given != null ? [{ id: "given", label: "Given by you", n: given }] : [])]} />}
              <p className="k-note">Bar length is on a root scale, so small plans can be seen.</p>
            </section>
          </div>
          <FigureStrip label="Payments now" figures={[
            { label: "Paid now", value: paying == null ? "–" : paying.toLocaleString("en-IN"), note: st ? `of ${st.users.toLocaleString("en-IN")} people` : undefined },
            { label: "Renew this week", value: String(renew.length), note: renew.length ? money(renew.reduce((n, x) => n + (x.currency === "INR" || !x.currency ? x.amount ?? 0 : 0), 0), "INR") : "none in 7 days" },
            { label: "Payment failed", value: String(failed.length), note: failed[0] ? `newest ${dateOnly(failed[0].created_at)}` : "none in this period" },
            { label: "Refunds", value: String(refunds.length), note: refunds.length ? money(refunds.reduce((n, x) => n + (x.currency === "INR" ? x.amount : 0), 0), "INR") : "none in this period" },
            { label: "Checkouts not paid", value: String(unpaid), note: "opened, never finished" }]} />
        </>}
      </Card>
      {act && (act.errors.all ? <Card label={who}><p className="k-small k-muted">{act.errors.all}</p></Card> : (
        <Behind page="admin-payments" title="The lists behind it" rows={[
          { id: "payments", icon: "wallet", tint: "green", name: "Payments", count: got.payments.length, what: "person, what they bought, amount, day, invoice", csv: { name: "payments", columns: payCols, rows: got.payments }, body: () => <DataTable label="Payments" rows={got.payments} rowKey={(p, i) => p.number ?? String(i)} columns={payCols} empty="No payment in this period." stack /> },
          { id: "subscriptions", icon: "calendar", tint: "blue", name: "Subscriptions", count: subs.filter((x) => x.status !== "created").length, what: "plan, started, paid to, how many payments", csv: { name: "subscriptions", columns: subsCols(rate), rows: subs.filter((x) => x.status !== "created") },
            body: () => <>{err("subscriptions") || <><p className="k-small" data-testid="subs-summary">{subsSummary(act)}</p><DataTable label="Subscriptions" rows={subs.filter((x) => x.status !== "created")} rowKey={(x) => x.id} columns={subsCols(rate)} empty="No subscription fits these choices." stack /></>}</> },
          { id: "unpaid", icon: "clock", tint: "orange", name: "Unpaid checkouts", count: subs.filter((x) => x.status === "created").length, what: "opened and never paid", testId: "subs-unpaid", csv: { name: "unpaid-checkouts", columns: subsCols(rate), rows: subs.filter((x) => x.status === "created") },
            body: () => <DataTable label="Unpaid checkouts" rows={subs.filter((x) => x.status === "created")} rowKey={(x) => x.id} columns={subsCols(rate)} empty="None in this period." stack /> },
          { id: "failed", icon: "warn", tint: "red", name: "Failed payments", count: failed.length, what: "amount, and why it failed", csv: { name: "failed-payments", columns: FAILED, rows: failed }, body: () => <>{err("failed") || <DataTable label="Failed payments" rows={failed} rowKey={(x) => x.id} columns={FAILED} empty="No failed payment in this period." stack />}</> },
          { id: "refunds", icon: "swap", tint: "purple", name: "Refunds", count: refunds.length, what: "each refund and the payment it was for", csv: { name: "refunds", columns: REFUNDS, rows: refunds }, body: () => <>{err("refunds") || <DataTable label="Refunds" rows={refunds} rowKey={(x) => x.id} columns={REFUNDS} empty="No refund in this period." stack />}</> },
          { id: "months", icon: "bars", tint: "gold", name: "Money by month", count: got.bars.length, what: "what each plan, deck and pass brought in", csv: { name: "money-by-month", columns: monthCols, rows: got.bars }, body: () => <DataTable label="Money by month" rows={[...got.bars].reverse()} rowKey={(b) => b.month} columns={monthCols} stack /> },
          { id: "razorpay", icon: "link", tint: "grey", name: `${who}'s connection`, what: on ? paymentsFacts(act) : "not set up", body: () => (
            <StatusList label="Payments"><StatusRow state={on ? (act.mode === "live" && !act.last_webhook?.at ? "warn" : "ok") : "warn"} label={who}
              detail={on ? `Connected. ${paymentsFacts(act)}${act.mode === "live" && !act.last_webhook?.at ? ". Send a test event from ${who}'s dashboard before the first payment: without a webhook a paid plan is not switched on by itself" : ""}` : "Not set up, so paid plans show \"Coming soon\". Grant plans by hand under Users until the payment keys are on the server."} /></StatusList>) },
        ]} />))}
    </>
  );
}
