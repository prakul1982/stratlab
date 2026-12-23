import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../../lib/api";
import { useApp } from "../../lib/app";
import { ago, dateOnly, money } from "../../lib/format";
import { useMoreColumns } from "../../components/MoreColumns";
import { Badge, Card, CardHead, CheckField, ConfirmDialog, DataTable, EmptyState, ErrorState, Field, FormActions, FormGrid, Seg, Skeleton, type Column } from "../../components/kit";
import { endsAt } from "../../lib/offer";
import { useAdmin, type Plan } from "./AdminContext";
import { UserDialog } from "./UserDialog";
import { StudentRequests } from "./OffersPanel";
import { GrowthPanel } from "./GrowthPanel";
import { MakerPanel } from "./MakerPanel";
import { PLAN_FILTERS, PLAN_NAME, PLAN_RANK, monthShort, planNote, trialNote, untilWords, usersPath, type PlanFilter, type UserRow } from "./users";

/** An address that breaks after its "@" when its column is narrow, never inside a word ("load59@example .com", admin90). */
export function Email({ value }: { value: string | null | undefined }) {
  if (!value) return <>–</>;
  const at = value.indexOf("@");
  return <span className="adm-email">{at > 0 ? <>{value.slice(0, at)}<wbr />{value.slice(at)}</> : value}</span>;
}

interface SessionRow { id: string; name: string; email: string | null; symbol: string; market: string; started_at: string; capital: number | null; equity: number | null; trades: number | null; currency?: string | null }


type AccountsView = { orphans: { id: string; email: string | null; created_at: string | null; last_sign_in: string | null }[];
  ending: { id: string; email: string | null; plan: "basic" | "pro"; until: string; ended: boolean; plan_now: string }[];
  sign_ins_error: string | null; accounts: number | null };

/** Beside the users (DJ-010, DJ-011): accounts that signed in but have no profile here, so they appear nowhere else, and
 * plans given by hand that end within a week or ended in the last one. Read only. */
function AccountsCard({ test }: { test: boolean }) {
  const { fail, notify } = useApp();
  const { ov, reload } = useAdmin();
  const [v, setV] = useState<AccountsView | null>(null);
  const [removing, setRemoving] = useState(false);
  const [busy, setBusy] = useState(false);
  const stray = ov?.stats.stray_profiles ?? 0;
  const removeStray = async () => {
    setBusy(true);
    try { const r = await api<{ removed: number }>("/admin/stray-profiles/remove", { method: "POST" }); notify(`Removed ${r.removed} stray profile row${r.removed === 1 ? "" : "s"}.`); setRemoving(false); await reload(); }
    catch (e) { fail(e); } finally { setBusy(false); }
  };
  const [failed, setFailed] = useState(false);
  useEffect(() => { setFailed(false); api<AccountsView>(`/admin/accounts${test ? "?test=1" : ""}`).then(setV).catch((e) => { setFailed(true); fail(e); }); }, [fail, test]);
  if (!v) return <Card label="Plans ending and sign-ins without a profile">{failed ? <ErrorState title="These couldn't be read" /> : <Skeleton label="Loading" lines={2} />}</Card>;
  return (
    <Card testId="admin-accounts" label="Plans ending and sign-ins without a profile">
      <CardHead title="Plans ending and sign-ins without a profile" info="Plans you gave by hand that end within 7 days or ended in the last 7, and accounts the sign-in service has that never got a profile here (they appear nowhere else in Admin). Nothing here changes anything." />
      <h3 className="adm-sub">Given plans ending ({v.ending.length})</h3>
      {!v.ending.length ? <p className="k-small k-muted">None in the 7 days either side of today.</p> : (
        <ul className="k-small adm-list">{v.ending.map((e) => (
          <li key={e.id}><b>{e.email ?? e.id}</b> · {PLAN_NAME[e.plan]} · <span className={e.ended ? "k-down" : ""}>{untilWords(e.until)}</span>
            {e.ended && e.plan_now !== "free" ? <span className="k-muted"> (on the plan one more day, the grace period)</span> : ""}</li>))}</ul>
      )}
      <h3 className="adm-sub">Signed in, no profile ({v.sign_ins_error ? "–" : v.orphans.length})</h3>
      {v.sign_ins_error ? <p className="k-small k-down">{v.sign_ins_error}</p> : !v.orphans.length
        ? <p className="k-small k-muted">None: every account the sign-in service has{v.accounts != null ? ` (${v.accounts})` : ""} has a profile.</p> : (
          <ul className="k-small adm-list">{v.orphans.map((o) => (
            <li key={o.id}><b>{o.email ?? o.id}</b> · made {dateOnly(o.created_at)}{o.last_sign_in ? ` · last signed in ${ago(o.last_sign_in)}` : " · never signed in"}</li>))}</ul>
        )}
      {/* admin90: profile rows no sign-in account has (a settings key's tail taken for a user id), already left out of every count */}
      {stray > 0 && <>
        <h3 className="adm-sub">Stray profile rows ({stray})</h3>
        <div className="k-spread" data-testid="stray-profiles">
          <span className="k-small k-muted">Rows made by a background job for a key that isn't a user. They have no sign-in, plan or data, and are left out of every count.</span>
          <button type="button" className="btn quiet sm" onClick={() => setRemoving(true)}>Remove them</button>
        </div>
      </>}
      {removing && <ConfirmDialog title={`Remove ${stray} stray profile row${stray === 1 ? "" : "s"}?`} confirmLabel="Remove" busy={busy} onConfirm={removeStray} onClose={() => setRemoving(false)}>
        Only rows whose id isn't a sign-in account's are removed. No user, plan or data is touched.</ConfirmDialog>}
    </Card>
  );
}

type TestAccount = { email: string; label: string; plan: string; at: string | null };

/** owner, 26 Nov ("make a button"): test accounts were only reachable through the API. Each is a "+" alias of the admin's own address on
 * the plan picked here; the server emails that alias (your own inbox) a one-time sign-in link that expires in an hour. Re-using a label
 * sends a fresh link and sets that account's plan again. */
function TestAccountsCard() {
  const { fail, notify } = useApp();
  const [v, setV] = useState<{ accounts: Record<string, TestAccount>; max: number } | null>(null);
  const [failed, setFailed] = useState(false);
  const [label, setLabel] = useState("");
  const [plan, setPlan] = useState<Plan>("pro");
  const [busy, setBusy] = useState(false);
  const [sent, setSent] = useState<string | null>(null);
  const load = useCallback(() => { setFailed(false); api<{ accounts: Record<string, TestAccount>; max: number }>("/admin/test-accounts").then(setV).catch((e) => { setFailed(true); fail(e); }); }, [fail]);
  useEffect(load, [load]);
  const ok = /^[a-z0-9][a-z0-9-]{0,19}$/.test(label);
  const send = async (lab: string, pl: Plan) => {
    setBusy(true);
    try {
      await api("/admin/test-account", { method: "POST", body: { label: lab, plan: pl } });
      const msg = `A one-time sign-in link for "${lab}" (${PLAN_NAME[pl]}) was sent to your own inbox. It works once and expires in an hour.`;
      notify(msg); setSent(msg); setLabel(""); load();
    } catch (e) { fail(e); } finally { setBusy(false); }
  };
  if (!v) return <Card label="Test accounts">{failed ? <ErrorState title="The test accounts couldn't be read" action={{ label: "Try again", onClick: load }} /> : <Skeleton label="Loading" lines={2} />}</Card>;
  const rows = Object.entries(v.accounts).map(([id, a]) => ({ id, ...a })).sort((a, b) => (b.at ?? "").localeCompare(a.at ?? ""));
  const full = rows.length >= v.max && !rows.some((r) => r.label === label);
  return (
    <Card testId="admin-test-accounts" label="Test accounts">
      <CardHead title={`Test accounts (${rows.length} of ${v.max})`} info="Accounts on a + alias of your own address, for trying a plan as a user would or for the automated reviewer. Each sign-in link goes to your own inbox, works once and expires in an hour. Test accounts are left out of every count unless Show test accounts is ticked." />
      {!rows.length ? <p className="k-small k-muted">None yet.</p> : (
        <ul className="k-small adm-list" data-testid="test-account-list">{rows.map((r) => (
          <li key={r.id} className="k-spread"><span><b>{r.label}</b> · <span className="adm-break">{r.email}</span> · {PLAN_NAME[r.plan as Plan] ?? r.plan}{r.at ? ` · made ${dateOnly(r.at)}` : ""}</span>
            <button type="button" className="btn quiet sm" disabled={busy} onClick={() => void send(r.label, (r.plan as Plan) in PLAN_NAME ? r.plan as Plan : "free")}>Email a new link</button></li>))}</ul>
      )}
      <FormGrid label="Make a test account" onSubmit={(e) => { e.preventDefault(); if (ok && !full) void send(label, plan); }}>
        <Field label="Name" value={label} onChange={(e) => setLabel(e.target.value.toLowerCase())} placeholder="e.g. pro-check" maxLength={20}
          hint="Lower-case letters, digits and dashes; up to 20. It becomes the alias: you+name@…" />
        <Seg label="Tier" options={(["free", "basic", "pro"] as Plan[]).map((p) => ({ value: p, label: PLAN_NAME[p] }))} value={plan} onChange={(x) => setPlan(x as Plan)} />
        <FormActions><button type="submit" className="btn outline sm" disabled={busy || !ok || full}>{busy ? "Sending…" : "Make it and email a sign-in link"}</button></FormActions>
        {full && <p className="k-small k-muted">All {v.max} test accounts are made. Re-send a link to one above.</p>}
      </FormGrid>
      {sent && <p className="k-small" role="status">{sent}</p>}
    </Card>
  );
}

type RewardRow = { newcomer: string; newcomer_email: string | null; referrer: string; referrer_email: string | null; at: string | null;
  status: string; given_at: string | null; signups_that_day: number; months: number; capped: boolean;
  reward?: string | null; reward_label?: string };
type RewardsView = { review: RewardRow[]; given: RewardRow[]; months_given: number; waiting: number; extras_given?: number; waiting_to_subscribe?: number };

/** Rewards waiting for review (a link that brought more than 5 sign-ups in a day), and the newest given. Approved, a
 * reward is given once the friend is active; rejected, nothing is given. */
function InviteRewards({ onChanged }: { onChanged: () => void }) {
  const { notify, fail } = useApp();
  const [v, setV] = useState<RewardsView | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [failed, setFailed] = useState(false);
  const [tries, setTries] = useState(0);
  useEffect(() => { setFailed(false); api<RewardsView>("/admin/invite-rewards").then(setV).catch((e) => { setFailed(true); fail(e); }); }, [fail, tries]);
  const decide = async (r: RewardRow, decision: "approve" | "reject") => {
    setBusy(r.newcomer);
    try {
      const out = await api<RewardsView & { status: string }>(`/admin/invite-rewards/${encodeURIComponent(r.newcomer)}/${decision}`, { method: "POST" });
      setV(out);
      notify(decision === "reject" ? "Rejected: no free months for this invite."
        : out.status === "given" ? "Approved and given: the friend has a free month of Basic, and the inviter's reward is counted."
          : out.status === "expired" ? "Approved, but the friend's first 14 days ended without 3 active days, so there's nothing to give."
            : "Approved: given once the friend is active.");
      onChanged();
    } catch (e) { fail(e); } finally { setBusy(null); }
  };
  if (!v) return <Card label="Invite rewards">{failed ? <ErrorState title="Invite rewards couldn't be read" action={{ label: "Try again", onClick: () => setTries((n) => n + 1) }} /> : <Skeleton label="Loading invite rewards" lines={2} />}</Card>;
  const review: Column<RewardRow>[] = [
    { key: "friend", header: "Friend", rowHeader: true, cell: (r) => r.newcomer_email ?? r.newcomer },
    { key: "by", header: "Invited by", cell: (r) => r.referrer_email ?? r.referrer },
    { key: "at", header: "Joined", cell: (r) => dateOnly(r.at) },
    { key: "n", header: "That day", info: "Sign-ups through this link that day", numeric: true, cell: (r) => r.signups_that_day },
    { key: "do", header: <span className="sr-only">Decide</span>, action: true, cell: (r) => (
      <span className="k-row">
        <button type="button" className="btn quiet sm" disabled={busy === r.newcomer} onClick={() => decide(r, "approve")}>Approve</button>
        <button type="button" className="btn quiet sm danger" disabled={busy === r.newcomer} onClick={() => decide(r, "reject")}>Reject</button>
      </span>) },
  ];
  const given: Column<RewardRow>[] = [
    { key: "friend", header: "Friend", rowHeader: true, cell: (r) => r.newcomer_email ?? r.newcomer },
    { key: "by", header: "Invited by", cell: (r) => r.referrer_email ?? r.referrer },
    { key: "at", header: "Given", cell: (r) => dateOnly(r.given_at) },
    { key: "type", header: "Reward", info: "How the inviter earned: the friend's use, or the friend's first payment", cell: (r) => <span data-testid="reward-type">{r.reward_label || "None"}</span> },
    { key: "m", header: "Months", numeric: true, cell: (r) => r.months },
  ];
  return (
    <Card testId="invite-rewards" label="Invite rewards">
      <CardHead title="Invite rewards" info="A friend who joins through someone's link and uses the app on 3 different days in their first 2 weeks gets a free month of Basic. The inviter gets a free month for each of their first 2 such friends in a rolling year (Use), and for each of their first 2 friends whose first real payment comes within 90 days of joining (Payment); after that each paying friend gives them 25% of a month as 8 days of free time, at most 8 a year. One reward per friend; a refund or dispute within 7 days of the payment takes it back. More than 5 sign-ups through one link in a day wait here; the sign-ups themselves go through."
        actions={<span className="k-small k-muted">{v.months_given} free {v.months_given === 1 ? "month" : "months"} given · {v.extras_given ?? 0} extra credits · {v.waiting} waiting for the friend to be active · {v.waiting_to_subscribe ?? 0} waiting to subscribe</span>} />
      {/* two empty tables with full headers were 100px of nothing: one line until there is a row (LIVE1C-012) */}
      {!v.review.length && !v.given.length ? <p className="k-small k-muted" data-testid="rewards-none">No invite rewards yet: nothing waits for your review and none has been given.</p> : (
        <>
          <h3 className="adm-sub">Waiting for your review ({v.review.length})</h3>
          {v.review.length ? <DataTable label="Invite rewards waiting for review" rows={v.review} rowKey={(r) => r.newcomer} columns={review} />
            : <p className="k-small k-muted">Nothing to review.</p>}
          <h3 className="adm-sub">Given</h3>
          {v.given.length ? <DataTable label="Invite rewards given" rows={v.given.slice(0, 50)} rowKey={(r) => r.newcomer} columns={given} />
            : <p className="k-small k-muted">None yet.</p>}
        </>
      )}
    </Card>
  );
}

/** Admin → Users and growth: the users (search by email, change a plan), invite rewards, the launch offer, and the paper
 * trading sessions running now. */
export function UsersSection() {
  const { me, notify, fail } = useApp();
  const { ov, reload, showTest, setShowTest } = useAdmin();
  const [users, setUsers] = useState<UserRow[] | null>(null);
  const [q, setQ] = useState("");
  const [plan, setPlan] = useState<PlanFilter>("all");
  const [open, setOpen] = useState<UserRow | null>(null);
  const [sessions, setSessions] = useState<SessionRow[] | null>(null);
  const [usersFailed, setUsersFailed] = useState(false);
  const [sessionsFailed, setSessionsFailed] = useState(false);
  const [stopping, setStopping] = useState<SessionRow | null>(null);
  const [promo, setPromo] = useState<"start" | "end" | null>(null);
  const [promoDays, setPromoDays] = useState("10");
  const [busy, setBusy] = useState(false);
  const more = useMoreColumns("admin-users", 2);      // invite counts: one click away, so the users table fits a laptop

  const seq = useRef(0);       // the answer to the last search or filter is the one shown, whatever order they come in
  const loadUsers = useCallback(async (query: string, on: PlanFilter) => {
    const n = ++seq.current;
    try { const r = await api<UserRow[]>(usersPath(query, on, showTest)); if (n === seq.current) { setUsers(r); setUsersFailed(false); } } catch (e) { if (n === seq.current) { setUsersFailed(true); fail(e); } }
  }, [fail, showTest]);
  // the test accounts' sessions follow the same switch as the users and every count (LIVE1C-011)
  const loadSessions = useCallback(async () => { try { setSessions(await api<SessionRow[]>(`/admin/sessions${showTest ? "?test=1" : ""}`)); setSessionsFailed(false); } catch (e) { setSessionsFailed(true); fail(e); } }, [fail, showTest]);
  useEffect(() => {
    if (!me?.is_admin) return;
    const t = window.setTimeout(() => loadUsers(q, plan), q ? 300 : 0);
    return () => window.clearTimeout(t);
  }, [q, plan, me?.is_admin, loadUsers]);
  useEffect(() => { loadSessions(); }, [loadSessions]);

  const days = Math.max(1, Math.min(90, Number(promoDays) || 1));
  const doPromo = async () => {
    setBusy(true);
    try {
      if (promo === "start") { await api("/admin/promo", { method: "POST", body: { days } }); notify(`Launch offer on for ${days} ${days === 1 ? "day" : "days"}.`); }
      else { await api("/admin/promo", { method: "DELETE" }); notify("Launch offer ended."); }
      setPromo(null); await reload();
    } catch (e) { fail(e); } finally { setBusy(false); }
  };
  const doStop = async () => {
    if (!stopping) return;
    setBusy(true);
    try { await api(`/admin/sessions/${stopping.id}/stop`, { method: "POST" }); notify("Session stopped."); setStopping(null); await loadSessions(); } catch (e) { fail(e); } finally { setBusy(false); }
  };

  const mon = monthShort();
  const cols: Column<UserRow>[] = [
    // a long address breaks inside its cell, so the ⋯ button stays in view at 1280 on any font (site83 CI)
    { key: "email", header: "Email", rowHeader: true, wrap: true, sortValue: (u) => u.email ?? null, cell: (u) => <><Email value={u.email} />{u.test && <> <Badge dot={false}>Test</Badge></>}</> },
    // the badge with its note under it, always: a note that sometimes wrapped made uneven rows (DJ-014)
    { key: "plan", header: "Plan", sortValue: (u) => PLAN_RANK[u.plan], cell: (u) => (
      <span className="k-stack adm-plan"><Badge tone={u.plan === "free" && u.pro_trial?.state !== "running" ? "plain" : "ok"} dot={false}>{u.plan === "free" && u.pro_trial?.state === "running" ? "Trial" : PLAN_NAME[u.plan]}</Badge>
        {u.plan !== "free" && <span className="k-small k-muted">{planNote(u)}</span>}
        {u.pro_trial && <span className="k-small k-muted" data-testid="admin-trial">{trialNote(u.pro_trial)}</span>}</span>) },
    // every header sorts (owner rule; admin90: only Joined and Last active did), each by its value, not its words; as listed, newest first
    { key: "joined", header: "Joined", sortValue: (u) => (u.created_at ? Date.parse(u.created_at) : null), cell: (u) => dateOnly(u.created_at) },
    { key: "active", header: "Last active", sortValue: (u) => (u.last_active ? Date.parse(u.last_active) : null), info: "The later of the last sign-in and the last experiment or AI build this month",
      cell: (u) => (u.last_active ? <span title={u.last_sign_in ? `Last signed in ${dateOnly(u.last_sign_in)}` : undefined}>{ago(u.last_active)}</span>
        : <span className="k-muted">{u.sign_ins_unread ? "Not read" : "Not yet"}</span>) },
    { key: "exp", header: `Experiments (${mon})`, cardLabel: `Experiments (${mon})`, numeric: true, cell: (u) => u.experiments },
    { key: "ai", header: `AI builds (${mon})`, cardLabel: `AI builds (${mon})`, numeric: true, cell: (u) => u.ai_builds },
    ...(more.on ? [
      { key: "inv", header: "Invited", info: "Accounts that signed up through this user's invite link", numeric: true, cell: (u: UserRow) => u.referrals ?? 0 },
      { key: "fam", header: "Family members", info: "How many family members this account keeps (a number only: Admin never sees their names or PANs)", numeric: true, cell: (u: UserRow) => u.family_members ?? 0 },
      { key: "free", header: "Free months", info: "Free months of Basic this user earned from invites", numeric: true, cell: (u: UserRow) => u.free_months ?? 0 },
    ] : []),
    { key: "do", header: <span className="sr-only">Actions</span>, action: true, cell: (u) => (
      <button type="button" className="btn quiet sm" aria-haspopup="dialog" aria-label={`Actions for ${u.email ?? "this user"}`} title="Change plan, delete data or delete the user"
        onClick={() => setOpen(u)}>⋯</button>) },
  ];
  const sess: Column<SessionRow>[] = [
    // long names and addresses break inside the card, so the Stop buttons stay in view (DJ-013)
    { key: "name", header: "Session", rowHeader: true, wrap: true, cell: (s) => <span className="adm-break">{s.name}</span> },
    { key: "user", header: "User", wrap: true, cell: (s) => <span className="adm-break">{s.email}</span> },
    { key: "sym", header: "Instrument", cell: (s) => s.symbol },          // a symbol: no 7rem column of words (site83: the table fits the centred column at 1280)
    { key: "at", header: "Started", cell: (s) => ago(s.started_at) },
    { key: "eq", header: "Equity", numeric: true, cell: (s) => (s.equity != null ? money(s.equity, s.currency ?? "INR") : "–") },
    { key: "tr", header: "Trades", numeric: true, cell: (s) => s.trades ?? 0 },
    { key: "do", header: <span className="sr-only">Actions</span>, action: true, cell: (s) => <button type="button" className="btn quiet sm" aria-label={`Stop ${s.name} (${s.email ?? "no email"})`} onClick={() => setStopping(s)}>Stop</button> },
  ];
  const until = ov?.server.promo_until;

  return (
    <>
      <Card label="Users">
        <CardHead title="Users" info="Experiments and AI builds are for this month; Invited is everyone who signed up through the user's invite link, ever; Free months are the months of Basic they earned from invites. The newest 200 users are loaded; search by email to find others. The … button on a row changes the plan, deletes the user's data or deletes the user. Test accounts (the +sl- addresses made for reviewers) are left out of the list and of every count on Overview unless shown."
          actions={<>
            <CheckField label={`Show test accounts${ov?.stats.test_accounts ? ` (${ov.stats.test_accounts})` : ""}`} checked={showTest} onChange={setShowTest} />
            {more.toggle}
          </>} />
        <div className="k-row adm-filters">
          <input className="k-input adm-search" type="search" placeholder="Search by email" value={q} onChange={(e) => { setQ(e.target.value); }} aria-label="Search users by email" />
          <Seg label="Plan" options={PLAN_FILTERS} value={plan} onChange={(v) => { setPlan(v as PlanFilter); }} />
        </div>
        {!users ? (usersFailed ? <ErrorState title="The users couldn't be read" action={{ label: "Try again", onClick: () => void loadUsers(q, plan) }} /> : <Skeleton label="Loading users" />) : users.length === 0 ? (
          <EmptyState title="No users match">{plan === "all" ? "Try part of an email address." : `No ${PLAN_NAME[plan]} users${q ? " with that in their email" : ""}.`}</EmptyState>
        ) : (
          <>
            {/* site87 (owner: no paging buttons): every user loaded, the table a block sized to the screen that scrolls inside itself */}
            <DataTable label="Users" rows={users} rowKey={(u) => u.id} columns={cols} stack />
            {users.length >= 200 && <p className="k-small k-muted">The newest 200 are listed. Search by email to find others.</p>}
          </>
        )}
      </Card>

      <AccountsCard test={showTest} />

      {/* admin209: what waits for you first (invite rewards and student requests to review), then the growth loops and the offer, then
          the tools (test accounts, the landing page's maker block) */}
      <InviteRewards onChanged={() => loadUsers(q, plan)} />
      <StudentRequests />
      <GrowthPanel />

      <Card label="Launch offer">
        {/* nothing until the overview is read: "Off … Start now" flashed for 2 s while the offer was on (R70-009) */}
        <CardHead title="Launch offer" actions={!ov ? undefined : until ? <Badge tone="ok">On</Badge> : <Badge>Off</Badge>} />
        {!ov ? <Skeleton label="Reading the launch offer" lines={2} /> : until ? (
          <div className="k-spread">
            <span>Every user has every Pro feature free until <b>{endsAt(until)}</b>. Then plans apply again by themselves.</span>
            <button type="button" className="btn quiet sm danger" onClick={() => setPromo("end")}>End now</button>
          </div>
        ) : (
          <FormGrid label="Start the launch offer" onSubmit={(e) => { e.preventDefault(); setPromo("start"); }}>
            <p className="k-small k-muted">Start it to give everyone every Pro feature free for a while, e.g. at launch. Payments keep working, so people can still subscribe.</p>
            <Field label="Days" type="number" min={1} max={90} value={promoDays} onChange={(e) => setPromoDays(e.target.value)} />
            <FormActions><button type="submit" className="btn outline sm">Start now</button></FormActions>
          </FormGrid>
        )}
      </Card>

      <Card label="Paper trading now">
        <CardHead title={`Paper trading now (${sessions?.length ?? 0})`} />
        {/* none running: one line, not a table of headers over nothing (admin90, as LIVE1C-012 did for invite rewards) */}
        {!sessions ? (sessionsFailed ? <ErrorState title="The sessions couldn't be read" action={{ label: "Try again", onClick: () => void loadSessions() }} /> : <Skeleton label="Loading sessions" lines={2} />)
          : !sessions.length ? <p className="k-small k-muted" data-testid="sessions-none">No paper trading session is running{showTest ? "" : " (test accounts' sessions are left out unless shown)"}.</p>
            : <DataTable label="Paper trading sessions" rows={sessions} rowKey={(s) => s.id} columns={sess} stack />}
      </Card>

      <TestAccountsCard />
      <MakerPanel />

      {open && <UserDialog user={open} onClose={() => setOpen(null)} onChanged={() => { void loadUsers(q, plan); void reload(); }} />}
      {promo === "start" && <ConfirmDialog title={`Start the launch offer for ${days} days?`} confirmLabel="Start the offer" danger={false} busy={busy} onConfirm={doPromo} onClose={() => setPromo(null)}>Every user gets every Pro feature, free, for {days} days starting now.</ConfirmDialog>}
      {promo === "end" && <ConfirmDialog title="End the launch offer now?" confirmLabel="End the offer" busy={busy} onConfirm={doPromo} onClose={() => setPromo(null)}>Everyone goes back to their own plan within a minute.</ConfirmDialog>}
      {stopping && <ConfirmDialog title={`Stop "${stopping.name}"?`} confirmLabel="Stop the session" busy={busy} onConfirm={doStop} onClose={() => setStopping(null)}>This ends {stopping.email}'s paper trading session now.</ConfirmDialog>}
    </>
  );
}
