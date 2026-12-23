import { useEffect, useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { api } from "../../lib/api";
import { useApp } from "../../lib/app";
import { analyticsDashboard } from "../../lib/analytics";
import { IST, fmtDateTime, money, safeHref } from "../../lib/format";
import { Badge, Card, CardHead, DataTable, Disclosure, EmptyState, ErrorState, FigureTable, HealthGrid, HealthTile, Skeleton, Stat, StatRow, StatusList, StatusRow, type Column } from "../../components/kit";
import { ViewAsCard } from "../../components/ViewAs";
import { useAdmin } from "./AdminContext";
import { errorCounts, fixRows, lights, paidUsers, quotaLine, revenueText, triage, withUsd, type FixRow } from "./attention";
import { usePricing } from "../../lib/currency";
import { aiSpendLine, failingLine, freshLine, usersNote, weeksLine } from "./keyNumbers";

type InvoiceRow = { date: string; total: number; currency: string };

// the self-healing's history: when, which check, what happened (owner, 4 Nov)
const FIXES: Column<FixRow>[] = [
  { key: "at", header: "When", cell: (r) => (r.at ? fmtDateTime(r.at, { tz: IST, zone: true }) : "–") },
  { key: "name", header: "Check", rowHeader: true, cell: (r) => <Link className="link" to={r.to}>{r.name}</Link> },
  { key: "what", header: "What happened", wrap: true, cell: (r) => (r.tone === "plain" ? r.what : <><Badge tone={r.tone}>{r.tone === "ok" ? "Fixed" : "Emailed you"}</Badge> {r.what}</>) },
];

const istDay = (d: Date) => d.toLocaleDateString("en-CA", { timeZone: "Asia/Kolkata" });

/** admin209: the eight weeks' sign-ups as small columns, this week's last and darker (each column's count in its title). */
function WeekBars({ counts }: { counts: number[] }) {
  const top = Math.max(1, ...counts);
  const w = 8, gap = 4, h = 28;
  return (
    <svg className="adm-weeks" viewBox={`0 0 ${counts.length * (w + gap) - gap} ${h}`} width={counts.length * (w + gap) - gap} height={h} role="img"
      aria-label={`Sign-ups by week, oldest first: ${counts.join(", ")}`}>
      {counts.map((n, i) => {
        const bh = n ? Math.max(2, Math.round((n / top) * h)) : 1;
        return <rect key={i} x={i * (w + gap)} y={h - bh} width={w} height={bh} rx={1.5} className={i === counts.length - 1 ? "now" : undefined}><title>{n}</title></rect>;
      })}
    </svg>
  );
}

/** Admin → Overview: the key numbers, what needs you, today's and this month's figures, and a light for every service and data feed. */
export function OverviewSection() {
  const { fail } = useApp();
  const { ov, jobs, reported, loading, reload, showTest } = useAdmin();
  const [invoices, setInvoices] = useState<InvoiceRow[] | null>(null);
  const { rate } = usePricing();         // rupees a dollar, for the dollar figure beside each rupee sum (admin90)
  const inr = (v: number, c: string) => withUsd(v, c, (x, cur) => money(x, cur), rate);
  useEffect(() => {
    api<{ invoices: InvoiceRow[] }>("/admin/invoices").then((x) => setInvoices(x.invoices)).catch(fail);
  }, [fail, loading]);

  if (!ov) return <Card label="Loading status">{loading ? <Skeleton label="Loading the server's status" />
    : <ErrorState title="The server's status couldn't be read" action={{ label: "Try again", onClick: () => void reload() }} />}</Card>;
  const sv = ov.server, st = ov.stats;
  // what only the owner can fix, and apart from it what StratLab is handling itself (Release 93; admin100)
  const { owner: todo, auto } = triage(ov, reported, jobs);
  const sources = sv.sources ?? [];
  const lookSources = sources.filter((r) => r.state !== "ok" || r.word === "Retrying" || r.word === "Fix"), okSources = sources.filter((r) => !lookSources.includes(r));
  const fixes = fixRows(sv.autofix);
  const { services, feeds } = lights(ov, jobs);
  const today = istDay(new Date());
  const todays = (invoices ?? []).filter((i) => i.date === today);
  const rupees = todays.filter((i) => i.currency === "INR").reduce((a, i) => a + i.total, 0);
  const others = [...new Set(todays.filter((i) => i.currency !== "INR").map((i) => i.currency))];
  const paidStat = paidUsers(st);
  const errors = errorCounts(sv);
  const dash = analyticsDashboard();
  const quota = quotaLine(sv.admin_alerts?.quota);
  const aiOut = sv.ai.filter((a) => a.configured && (a.result === "quota" || a.quota_used)).length;
  // the feeds that need a look stay in view; the rest are one line until opened (DJ-008: twenty green tiles)
  const okFeeds = feeds.filter((l) => l.state === "ok"), lookFeeds = feeds.filter((l) => l.state !== "ok");
  const tested = st.test_accounts ? (showTest ? `${st.test_accounts} test accounts counted` : `${st.test_accounts} test accounts left out`) : "";
  // when the counts were read: the server keeps them 45 s, and Refresh reads them again (admin90: the numbers had no time beside them)
  const counted = st.counted_at ? `Counted ${fmtDateTime(st.counted_at, { tz: IST, zone: true, year: false })}` : "";
  // admin209: the key numbers, eight tiles (two rows of four on a desktop, two across on a phone); a figure not read says so
  const weeks = weeksLine(st.signups_weeks), spend = aiSpendLine(st.ai_spend), fresh = freshLine(sv.sources, jobs), failing = failingLine(jobs);
  const keys: { key: string; label: string; value: ReactNode; note: ReactNode }[] = [
    { key: "users", label: "Users", value: st.users, note: usersNote(st) },
    { key: "weeks", label: "Sign-ups by week", value: weeks?.value ?? `${st.new_7d} in 7 days`,
      note: weeks ? <><WeekBars counts={weeks.counts} /><span className="adm-key-note">{weeks.note}</span></> : "By week: not counted by this server" },
    { key: "active", label: "Active users, last 7 days", value: st.active_7d ?? "–", note: st.active_7d == null ? "Not read" : "signed in, or ran an experiment, an AI build or an AI read" },
    { key: "paid", label: paidStat.label, value: paidStat.value, note: paidStat.note },
    { key: "rev30", label: "Revenue, last 30 days", value: st.revenue_30d ? revenueText(st.revenue_30d.by_currency, inr) : "–",
      note: st.revenue_30d ? `${st.revenue_30d.count} invoice${st.revenue_30d.count === 1 ? "" : "s"}` : "Not read" },
    { key: "ai", label: "Claude spend", value: spend?.value ?? "–", note: spend ? <Link className="link" to="/admin/system">{spend.note}</Link> : "Not read" },
    { key: "fresh", label: "Data freshness", value: fresh?.value ?? "–", note: fresh ? <Link className="link" to="/admin/data">{fresh.note}</Link> : "Loading the jobs" },
    { key: "failing", label: "Jobs failing", value: failing?.value ?? "–", note: failing ? <Link className="link" to="/admin/data">{failing.note}</Link> : "Loading the jobs" },
  ];

  return (
    <>
      {/* what needs you today first, on a phone too (failed jobs, money, mail limits); View as further down (DJ-006) */}
      <Card label="Needs your attention">
        <CardHead title="Needs your attention" actions={todo.length ? <Badge tone="warn">{todo.length} need{todo.length === 1 ? "s" : ""} a look</Badge> : <Badge tone="ok">All clear</Badge>} />
        {!todo.length ? (
          <EmptyState title="Nothing needs you">The broker is logged in, AI is answering, and there are no reports or settings waiting for you. What fails is retried by itself first (Automatic fixes, below); only what that can't clear is listed here and emailed to you.</EmptyState>
        ) : (
          <div className="adm-todo">
            {todo.map((x, i) => (
              <div key={i}>
                <span className="adm-todo-t"><Badge tone={x.bad ? "warn" : "plain"}>{x.bad ? "Fix" : "Look"}</Badge><span className="adm-todo-body"><span title={x.full}>{x.text}</span><Link className="link" to={x.to}>Open {x.label} →</Link></span></span>
              </div>
            ))}
          </div>
        )}
        {/* apart from what needs the owner: what StratLab is handling itself, or a developer looks at (admin100) */}
        {auto.length > 0 && (
          <Disclosure summary={`${auto.length} thing${auto.length === 1 ? "" : "s"} StratLab is handling itself: nothing for you to do`} testId="self-fixing">
            <ul className="k-small adm-list" aria-label="Handled by StratLab">
              {auto.map((x, i) => <li key={i}><span title={x.full}>{x.text}</span> <Link className="link" to={x.to}>{x.label} →</Link></li>)}
            </ul>
          </Disclosure>
        )}
      </Card>

      {/* admin209 (owner 23 Dec): the figures the owner reads first, under what needs them */}
      <Card label="Key numbers" testId="key-numbers" className="adm-key">
        <CardHead title="Key numbers" info={`Users and sign-ups count sign-in accounts (sign-ups by week run Monday to Sunday, India time). Paying users have a subscription behind them; plans you gave by hand are told apart. Revenue is StratLab's own invoices. Claude's spend is both keys' meters this month against their credit. Data freshness counts every outside source and background job whose light is OK. Test accounts (the +sl- addresses made for reviewers) are ${showTest ? "counted, as asked in Users and growth" : "left out of every count; Users and growth can show them"}.`}
          actions={tested || counted ? <span className="k-small k-muted" data-testid="counted-at">{[counted, tested].filter(Boolean).join(" · ")}</span> : undefined} />
        <StatRow label="Key numbers">
          {keys.map((k) => <Stat key={k.key} label={k.label} value={k.value} note={k.note} testId={`key-${k.key}`} />)}
        </StatRow>
      </Card>

      <Card label="Today and this month">
        <CardHead title="Today and this month" info="Revenue today is for today in India (IST). Server errors are the crashes since the server last started. Bills StratLab can't read (hosting, payments, the database) are linked to their own dashboards rather than guessed." />
        <FigureTable label="Today and this month" rows={[
          { key: "revenue", label: "Revenue today", value: invoices ? inr(rupees, "INR") : "–",
            note: invoices ? `${todays.length} invoice${todays.length === 1 ? "" : "s"}${others.length ? ` · also in ${others.join(", ")}` : ""}` : undefined },
          // named for what it counts, which isn't today (DJ-005)
          { key: "errors", label: "Server errors (since restart)", value: errors.since, note: <Link className="link" to="/admin/system">{errors.before ? `${errors.before} kept from before it` : "see System"}</Link> },
          // only while paid plans aren't open: nobody waits for them once they are (admin209)
          ...(st.plan_interest != null && !sv.billing_enabled ? [{ key: "plans", label: "Waiting for plans", value: st.plan_interest, note: st.plan_interest === 1 ? "person asked to be told when plans open" : "people asked to be told when plans open" }] : []),
          { key: "emails", label: "Emails sent today", value: sv.admin_alerts?.quota?.sent_today ?? "–",
            note: quota?.left ?? (sv.admin_alerts?.via === "Brevo" ? "Brevo didn't say" : `Not read from ${sv.admin_alerts?.via ?? "the email service"}`) },
          // the month's two counts sit with the other counts, not alone in a full-width card (LIVE1C-005)
          { key: "exp", label: "Experiments this month", value: st.experiments_month, note: "all users" },
          { key: "ai", label: "AI builds this month", value: st.ai_month, note: `all users${st.ai_reads_month != null ? (st.ai_reads_month === 1 ? "; 1 AI read" : `; ${st.ai_reads_month} AI reads`) : ""}` },
        ]} />
        <p className="k-small k-muted" data-testid="cost-links">
          Bills StratLab can't read: <a className="link" href="https://railway.com/dashboard" target="_blank" rel="noopener noreferrer">Railway (usage and bill)</a>
          {" · "}<a className="link" href="https://dashboard.razorpay.com/" target="_blank" rel="noopener noreferrer">Razorpay</a>
          {" · "}<a className="link" href="https://supabase.com/dashboard/projects" target="_blank" rel="noopener noreferrer">Supabase (usage)</a>
          {sv.admin_alerts?.quota?.dashboard && <>{" · "}<a className="link" href={safeHref(sv.admin_alerts.quota.dashboard)} target="_blank" rel="noopener noreferrer">Brevo plan</a></>}
          {aiOut > 0 && <>{" · "}{aiOut} AI provider{aiOut === 1 ? " is" : "s are"} out of free quota (<Link className="link" to="/admin/system">System</Link>)</>}
          {dash && <>{" · "}<a className="link" href={safeHref(dash)} target="_blank" rel="noopener noreferrer" data-testid="posthog-dashboard">Usage analytics dashboard</a></>}
        </p>
      </Card>

      <Card label="Automatic fixes">
        <CardHead title="Automatic fixes" info="A failed or stuck job is re-run by itself (up to three times, 15 minutes, 45 minutes and 2 hours apart), the exchange holidays read again, an AI provider measured again. Only what that can't fix is emailed to you, once per issue, and listed under Needs your attention." />
        {fixes.length ? <DataTable label="Automatic fixes" rows={fixes} rowKey={(r) => r.key} columns={FIXES} stack />
          : <p className="k-small k-muted">Nothing needed fixing in the last 7 days.</p>}
      </Card>

      <Card label="Services">
        <CardHead title="Services" info="Each light has its word: OK, Check (look when you can) or Problem (fix it). A tile opens where it is fixed." />
        <HealthGrid label="Services">
          {services.map((l) => <HealthTile key={l.key} state={l.state} label={l.label} detail={l.detail} to={l.to} />)}
        </HealthGrid>
      </Card>

      {sources.length > 0 && (
        <Card label="Data sources" testId="data-sources">
          <CardHead title="Data sources" info="Every outside source StratLab reads, with its last good answer and its last failure. A good answer clears a source at once; a failed read is retried by itself (Retrying), a run of failures over half an hour is Not answering, and a day with none is Down. Only the email service and payments can need you (Fix): the rest is the source's side, and StratLab keeps asking." />
          <p className="k-small" data-testid="sources-summary">{[...new Set(sources.map((r) => r.word))].map((w) => `${sources.filter((r) => r.word === w).length} ${w}`).join(" · ")}</p>
          {lookSources.length > 0 && (
            <StatusList label="Data sources that need a look">
              {lookSources.map((r) => <StatusRow key={r.key} state={r.state} word={r.word} label={r.label} detail={r.detail} />)}
            </StatusList>
          )}
          {okSources.length > 0 && (
            <Disclosure summary={`Show the other ${okSources.length} source${okSources.length === 1 ? "" : "s"}`} testId="sources-ok">
              <StatusList label="Data sources">
                {okSources.map((r) => <StatusRow key={r.key} state={r.state} word={r.word} label={r.label} detail={r.detail} />)}
              </StatusList>
            </Disclosure>
          )}
        </Card>
      )}

      <Card label="Data feeds">
        <CardHead title="Data feeds" actions={<Link className="btn quiet sm" to="/admin/data">Data and jobs</Link>} />
        {!jobs ? <Skeleton label="Loading the data feeds" lines={2} /> : (
          <>
            <p className="k-small" data-testid="feeds-summary">{[okFeeds.length && `${okFeeds.length} OK`, lookFeeds.filter((l) => l.state === "warn").length && `${lookFeeds.filter((l) => l.state === "warn").length} Check`,
              lookFeeds.filter((l) => l.state === "bad").length && `${lookFeeds.filter((l) => l.state === "bad").length} Problem`].filter(Boolean).join(" · ")}</p>
            {lookFeeds.length > 0 && (
              // one row each, as Data and jobs lists them: a grid of tiles left the last feed alone on its line whenever seven needed a look
              // (no column count avoids 6 + 1 in a three-wide grid; ui-lint R9), and a list of records reads better as rows
              <StatusList label="Data feeds that need a look">
                {lookFeeds.map((l) => <StatusRow key={l.key} state={l.state} label={l.label} detail={l.detail} />)}
              </StatusList>
            )}
            {okFeeds.length > 0 && (
              <Disclosure summary={`Show the ${okFeeds.length} feeds that are OK`} testId="feeds-ok">
                <HealthGrid label="Data feeds">
                  {okFeeds.map((l) => <HealthTile key={l.key} state={l.state} label={l.label} detail={l.detail} to={l.to} />)}
                </HealthGrid>
              </Disclosure>
            )}
          </>
        )}
      </Card>

      <ViewAsCard />
    </>
  );
}
