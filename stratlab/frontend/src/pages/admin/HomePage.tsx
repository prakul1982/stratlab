import { useEffect, useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { api } from "../../lib/api";
import { useApp } from "../../lib/app";
import { analyticsDashboard } from "../../lib/analytics";
import { usePricing } from "../../lib/currency";
import { IST, ago, fmtDateTime, istToday, money, safeHref } from "../../lib/format";
import { Card, ErrorState, FigureTable, HealthGrid, HealthTile, ScrollList, Skeleton, StatusList, StatusRow } from "../../components/kit";
import { Behind, CalmHead } from "../../components/viz";
import { useAdmin } from "./AdminContext";
import { RefreshButton, useNeeds } from "./AdminMenu";
import { FixesTable, FIX_COLUMNS } from "./Fixes";
import { answering, errorCounts, sourceDot, sourcesLine, fixRows, lights, paidUsers, quotaLine, revenueText, triage, withUsd, type Attention } from "./attention";
import { KINDS, jobLight, jobWord, kindOf } from "./jobsView";
import { aiSpendLine, failingLine, freshLine, usersNote, weeksLine } from "./keyNumbers";
import { weeksOf } from "./money";
import { Box, IconSquare } from "../../components/kit/blocks";
import { GROUPS, PAGES, pagesOf, PLACES, placePath } from "./places";
import "./jobs.css";
import "./home.css";

type InvoiceRow = { date: string; total: number; currency: string };
const ORDER = { bad: 0, warn: 1, ok: 2, idle: 3 };
const COUNT = ["Nothing needs", "One thing needs", "Two things need", "Three things need", "Four things need", "Five things need", "Six things need", "Seven things need", "Eight things need", "Nine things need"];
/** "Two things need you", for Home's title. */
export const needsTitle = (n: number): string => `${COUNT[n] ?? `${n} things need`} you`;

/** An item's words as a short name and the rest: at its first colon when that comes early, else after its first sentence. */
export function splitWords(text: string): { name: string; rest: string } {
  const colon = text.indexOf(": "), stop = text.search(/[.;] /), at = colon > 0 && colon < 70 && (stop < 0 || colon < stop) ? colon : stop > 0 ? stop : -1;
  if (at < 0) return { name: text.replace(/\.$/, ""), rest: "" };
  const rest = text.slice(at + 2).trim();
  return { name: text.slice(0, at), rest: rest && rest[0].toUpperCase() + rest.slice(1) };
}

/** Eight weeks as small columns, this week's last and coloured. */
function WeekBars({ counts, tone, what }: { counts: number[]; tone: "blue" | "green"; what: string }) {
  const top = Math.max(1, ...counts), wide = 18, gap = 5, h = 38;
  return (
    <svg className={`home-weeks ${tone}`} viewBox={`0 0 ${counts.length * (wide + gap) - gap} ${h}`} width={counts.length * (wide + gap) - gap} height={h} role="img" aria-label={`${what} by week, oldest first: ${counts.map((n) => Math.round(n)).join(", ")}`}>
      {counts.map((n, i) => { const bh = n ? Math.max(3, (n / top) * h) : 2; return <rect key={i} x={i * (wide + gap)} y={h - bh} width={wide} height={bh} rx="1.5" className={i === counts.length - 1 ? "now" : undefined}><title>{Math.round(n).toLocaleString("en-IN")}</title></rect>; })}
    </svg>
  );
}

const bill = (href: string, label: string) => <a className="link" href={href} target="_blank" rel="noopener noreferrer">{label}</a>;

/** Admin → Home: what needs the owner, the four figures read first, every job and every source at a glance, and the way to each page. */
export function HomePage() {
  const { fail } = useApp();
  const { ov, jobs, reported, loading, reload, showTest } = useAdmin();
  const [invoices, setInvoices] = useState<InvoiceRow[] | null>(null);
  const { rate } = usePricing();         // rupees a dollar, for the dollar figure beside each rupee sum (admin90)
  const inr = (v: number, c: string) => withUsd(v, c, (x, cur) => money(x, cur), rate);
  const needs = useNeeds();
  useEffect(() => {
    api<{ invoices: InvoiceRow[] }>("/admin/invoices").then((x) => setInvoices(x.invoices)).catch(fail);
  }, [fail, loading]);

  if (!ov) return <><CalmHead title="Admin" lede="Reading how everything is doing…"><RefreshButton /></CalmHead><Card label="Loading status">{loading ? <Skeleton label="Loading the server's status" page />
    : <ErrorState title="The server's status couldn't be read" action={{ label: "Try again", onClick: () => void reload() }} />}</Card></>;
  const sv = ov.server, st = ov.stats;
  // what only the owner can fix, and apart from it what StratLab is handling itself (Release 93; admin100)
  const { owner: todo, auto } = triage(ov, reported, jobs);
  const sources = sv.sources ?? [], fixes = fixRows(sv.autofix);
  const { services, feeds } = lights(ov, jobs);
  const today = istToday(), todays = (invoices ?? []).filter((i) => i.date.slice(0, 10) === today);
  const rupees = todays.filter((i) => i.currency === "INR").reduce((a, i) => a + i.total, 0);
  const others = [...new Set(todays.filter((i) => i.currency !== "INR").map((i) => i.currency))];
  const paid = paidUsers(st), errors = errorCounts(sv), quota = quotaLine(sv.admin_alerts?.quota), dash = analyticsDashboard();
  const aiOut = sv.ai.filter((a) => a.configured && (a.result === "quota" || a.quota_used)).length;
  const weeks = weeksLine(st.signups_weeks), spend = aiSpendLine(st.ai_spend), fresh = freshLine(sv.sources, jobs), failing = failingLine(jobs);
  const days = invoices?.map((i) => ({ ...i, date: i.date.slice(0, 10) })) ?? [];
  const left = new Date(Date.UTC(Number(today.slice(0, 4)), Number(today.slice(5, 7)), 0)).getUTCDate() - Number(today.slice(8));
  const fine = jobs?.filter((j) => j.state === "ok").length ?? 0;
  const tested = st.test_accounts ? (showTest ? `${st.test_accounts} test accounts counted` : `${st.test_accounts} test accounts left out`) : "";
  const four: { key: string; to: string; label: string; value: ReactNode; note: ReactNode; pic: ReactNode }[] = [
    { key: "users", to: "people/users", label: "People", value: st.users.toLocaleString("en-IN"), note: weeks ? `${weeks.value} joined this week` : usersNote(st), pic: weeks && <WeekBars counts={weeks.counts} tone="blue" what="Sign-ups" /> },
    { key: "paid", to: "money/payments", label: "Paying", value: paid.value, note: paid.note, pic: invoices && <WeekBars counts={weeksOf(days, today, () => 1)} tone="green" what="Payments" /> },
    { key: "rev30", to: "money/payments", label: "Money in 30 days", value: st.revenue_30d ? revenueText(st.revenue_30d.by_currency, inr) : "–", note: st.revenue_30d ? `${st.revenue_30d.count} invoice${st.revenue_30d.count === 1 ? "" : "s"}` : "Not read",
      pic: invoices && <WeekBars counts={weeksOf(days, today, (i) => (i.currency === "INR" ? i.total : i.currency === "USD" ? i.total * rate : 0))} tone="green" what="Rupees" /> },
    { key: "ai", to: "system/ai", label: "AI spend this month", value: spend?.value ?? "–", note: st.ai_spend?.budget_usd ? `of $${Math.round(st.ai_spend.budget_usd)}, ${left ? `${left} day${left === 1 ? "" : "s"} left` : "the last day"}` : spend?.note ?? "Not read",
      pic: spend?.share != null && <svg className="home-meter" viewBox="0 0 180 8" width="180" height="8" role="img" aria-label={`${spend.share}% of the month's limit used`}><rect width="180" height="8" rx="4" /><rect className="on" width={Math.max(6, Math.min(180, spend.share * 1.8))} height="8" rx="4" /></svg> },
  ];
  const act = (x: Attention) => (x.label === "Broker login" ? "Log in" : "Open");
  const stamp = new Date().toLocaleString("en-GB", { timeZone: IST, weekday: "long", day: "numeric", month: "long" });
  const time = new Date().toLocaleString("en-US", { timeZone: IST, hour: "numeric", minute: "2-digit" }).replace(" AM", " am").replace(" PM", " pm");
  const counted = [st.counted_at ? `Counted ${fmtDateTime(st.counted_at, { tz: IST, zone: true, year: false })}` : "", tested].filter(Boolean).join(", ");
  return (
    <>
      <CalmHead title={needsTitle(todo.length)} label="Admin home" lede={`${stamp}, ${time}. ${todo.length ? (auto.length ? `${auto.length} more ${auto.length === 1 ? "is" : "are"} being handled without you.` : "Everything else runs by itself.") : auto.length ? `${auto.length} ${auto.length === 1 ? "thing is" : "things are"} being handled without you.` : "Everything runs by itself."}`}><RefreshButton /></CalmHead>
      {todo.length > 0 && (
        <Card label="Needs your attention" className="adm-need-card" testId="needs-you">
          <ScrollList label="Needs your attention"><ul className="adm-need-list">{todo.map((x, i) => { const { name, rest } = splitWords(x.text); return (
            <li key={i}><i className={`jobs-dot ${x.bad ? "bad" : "warn"}`} aria-hidden="true" /><div title={x.full}><b>{name}</b>{rest && <p>{rest}</p>}</div>
              <Link className={`btn sm${i ? " outline" : ""}`} to={x.to} aria-label={`${act(x)}: ${x.label}`}>{act(x)}</Link></li>); })}</ul></ScrollList>
        </Card>)}
      <Card label="Key numbers" className="home-four" testId="key-numbers">
        {four.map((f) => <Link key={f.key} to={`/admin/${f.to}`} data-testid={`key-${f.key}`}><span>{f.label}</span><b>{f.value}</b><small>{f.note}</small>{f.pic}</Link>)}
      </Card>
      <Card label="Jobs and sources" className="home-two">
        <section aria-label="Jobs that run by themselves">
          <div className="viz-headline"><h2><Link to="/admin/data/jobs">Jobs that run by themselves</Link></h2><span className="k-note" data-testid="feeds-summary">{jobs ? `${fine} of ${jobs.length} fine` : "Reading…"}</span></div>
          <ul className="home-kinds">{KINDS.map((k) => { const own = (jobs ?? []).filter((j) => kindOf(j.id) === k.id); return (
            <li key={k.id}><Link to={`/admin/data/jobs?kind=${k.id}`}>{k.label}</Link><span>{own.map((j) => <Link key={j.id} className={j.running ? "running" : jobLight(j)} to={`/admin/data/jobs?job=${j.id}`} title={`${j.name}: ${jobWord(j)}`} aria-label={`${j.name}: ${jobWord(j)}`} />)}</span></li>); })}</ul>
        </section>
        <section aria-label="Where the data comes from">
          <div className="viz-headline"><h2><Link to="/admin/data/sources">Where the data comes from</Link></h2><span className="k-note" data-testid="sources-summary">{sourcesLine(sources)}</span></div>
          <ul className="home-sources">{[...sources].sort((a, b) => ORDER[sourceDot(a)] - ORDER[sourceDot(b)]).slice(0, 10).map((r) => (
            <li key={r.key}><i className={`jobs-dot ${sourceDot(r)}`} aria-hidden="true" /><span title={r.detail}><b>{r.label}</b> <span>{r.what}</span></span><small>{answering(r) ? (r.last_ok ? ago(r.last_ok) : r.word) : r.word}</small></li>))}</ul>
          {sources.length > 10 && <Link className="link" to="/admin/data/sources">All {sources.length} sources</Link>}
        </section>
      </Card>
      <section className="home-map" aria-label="Everything in Admin">
        <div><h2>Everything in Admin</h2><span className="k-note">{PAGES.length} pages with {PLACES.length} parts, each part does one job</span></div>
        <div>{GROUPS.map((g) => (
          <Box key={g.id} label={g.label} title={<span className="home-group"><IconSquare icon={g.icon} tint={g.tint} size={34} />{g.label}</span>} tools={needs.by[g.id] ? <i className="jobs-dot warn" role="img" aria-label="Something here needs you" /> : undefined}>
            <ul>{pagesOf(g.id).flatMap((x) => x.parts.map((t) => PLACES.find((p) => `${p.group}/${p.path}` === t.at)!)).map((p) => <li key={p.path}><Link to={placePath(p)} title={p.lede}>{p.label}</Link></li>)}</ul>
          </Box>))}</div>
      </section>
      <Behind page="admin-home" title="The rest of the numbers" rows={[
        { id: "numbers", name: "Today and this month", body: () => <>{counted && <p className="k-note">{counted}</p>}<FigureTable label="Today and this month" rows={[
          { key: "revenue", label: "Money today", value: invoices ? inr(rupees, "INR") : "–", note: invoices ? `${todays.length} invoice${todays.length === 1 ? "" : "s"}${others.length ? `, also in ${others.join(", ")}` : ""}` : undefined },
          { key: "signups", label: "Joined today", value: st.signups_today, note: `${st.new_7d} in 7 days` },
          ...(weeks ? [{ key: "weeks", label: "Joined this week", value: weeks.value, note: weeks.note }] : []),
          { key: "active", label: "Active in 7 days", value: st.active_7d ?? "–", note: st.active_7d == null ? "Not read" : "Signed in, or ran a test, an AI build or an AI read" },
          { key: "plans", label: "On Free, Basic and Pro", value: `${st.plans.free}, ${st.plans.basic}, ${st.plans.pro}`, note: paid.note },
          // only while paid plans aren't open: nobody waits for them once they are (admin209)
          ...(st.plan_interest != null && !sv.billing_enabled ? [{ key: "wait", label: "Waiting for plans", value: st.plan_interest, note: st.plan_interest === 1 ? "person asked to be told when plans open" : "people asked to be told when plans open" }] : []),
          { key: "exp", label: "Tests this month", value: st.experiments_month, note: "All users" }, { key: "ai", label: "AI builds this month", value: st.ai_month, note: "All users" },
          ...(st.ai_reads_month != null ? [{ key: "reads", label: "AI reads this month", value: st.ai_reads_month, note: "All users" }] : []),
          { key: "emails", label: "Emails sent today", value: sv.admin_alerts?.quota?.sent_today ?? "–", note: quota?.left ?? (sv.admin_alerts?.via === "Brevo" ? "Brevo didn't say" : `Not read from ${sv.admin_alerts?.via ?? "the email service"}`) },
          { key: "live", label: "Paper trading sessions now", value: sv.live_sessions, note: <Link className="link" to="/admin/people/live">See them</Link> },
          { key: "errors", label: "Server errors since the restart", value: errors.since, note: <Link className="link" to="/admin/system/errors">{errors.before ? `${errors.before} kept from before it` : "See them"}</Link> },
          ...(fresh ? [{ key: "fresh", label: "Jobs and sources that are fine", value: fresh.value, note: fresh.note }] : []), ...(failing ? [{ key: "failing", label: "Jobs failing", value: failing.value, note: failing.note }] : []),
          { key: "spend", label: "AI spend", value: spend?.value ?? "–", note: spend?.note ?? "Not read" }]} /></> },
        { id: "handled", icon: "clock", tint: "green", name: "Being handled without you", count: auto.length, what: "tried again by itself, or put right in the next update", testId: "self-fixing", body: () => (auto.length ? <><p className="k-note">Nothing for you to do.</p><ul className="k-small adm-list" aria-label="Handled by StratLab">{auto.map((x, i) => <li key={i}><span title={x.full}>{x.text}</span> <Link className="link" to={x.to}>{x.label}</Link></li>)}</ul></> : <p className="k-small k-muted">Nothing now.</p>) },
        { id: "services", icon: "sliders", tint: "purple", name: "Services", count: services.length, what: "the broker, AI, email, payments and holidays, each with its light", body: () => <HealthGrid label="Services">{services.map((l) => <HealthTile key={l.key} state={l.state} label={l.label} detail={l.detail} to={l.to} />)}</HealthGrid> },
        { id: "feeds", icon: "pulse", tint: "blue", name: "Every job's light", count: feeds.length, what: "when each last ran, trouble first", body: () => <ScrollList label="Every job"><StatusList label="Every job">{[...feeds].sort((a, b) => Number(a.state === "ok") - Number(b.state === "ok")).map((l) => <StatusRow key={l.key} state={l.state} label={l.label} detail={l.detail} actions={<Link className="btn quiet sm" to={l.to ?? "/admin/data/jobs"} aria-label={`Open ${l.label}`}>Open</Link>} />)}</StatusList></ScrollList> },
        { id: "fixes", icon: "check", tint: "green", name: "Fixed by itself", count: fixes.length, what: "the last 7 days", csv: { name: "admin-fixes", columns: FIX_COLUMNS, rows: fixes }, body: () => <FixesTable rows={fixes} /> },
        { id: "bills", icon: "receipt", tint: "gold", name: "Bills StratLab can't read", what: "each opens on its own site", testId: "cost-links", body: () => <div className="k-row">{bill("https://railway.com/dashboard", "Railway (usage and bill)")}{bill("https://dashboard.razorpay.com/", "Razorpay")}{bill("https://supabase.com/dashboard/projects", "Supabase (usage)")}
          {sv.admin_alerts?.quota?.dashboard && bill(safeHref(sv.admin_alerts.quota.dashboard) ?? "", "Brevo plan")}{dash && <a className="link" href={safeHref(dash)} target="_blank" rel="noopener noreferrer" data-testid="posthog-dashboard">Usage analytics dashboard</a>}
          {aiOut > 0 && <Link className="link" to="/admin/system/ai">{aiOut} AI provider{aiOut === 1 ? " is" : "s are"} out of free quota</Link>}</div> },
      ]} />
    </>
  );
}
