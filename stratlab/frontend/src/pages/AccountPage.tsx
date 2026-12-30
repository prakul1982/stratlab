import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, supabase } from "../lib/api";
import { leavePush } from "../lib/pwa";
import { markSignOutOnPurpose, signOutHere } from "../lib/signout";
import { emailSignInOn } from "../lib/signin";
import { useApp } from "../lib/app";
import { download } from "../lib/share";
import { dateOnly } from "../lib/format";
import { endsAt, viewingPlansNote } from "../lib/offer";
import { HELP } from "../lib/help";
import { LegalLinks } from "../components/LegalLinks";
import { InvoicesCard } from "../components/InvoicesCard";
import { ResearchSharesCard } from "../components/ResearchSharesCard";
import { Badge, Card, CardHead, ConfirmDialog, Field, FormActions, FormGrid, LinkCard, Notice, PageHeader } from "../components/kit";
import { FreeChangeNotice } from "../components/FreeChangeNotice";
import { PaymentsPausedNotice } from "../components/PaymentsPaused";
import { LIMITS } from "../lib/plans";
import { AccountWait } from "../components/AccountWait";
import { Modal } from "../components/ui";
import { accountMethod, aiBuildsUse, confirmMatches, EMAIL_LINK_NOTE, keptRow, monthlyUse, noneOnPlan, plannedKept, planLabel, planRow, planRun, sessionsRunning, trialLeft, trialPrompt, trialUse, usageSpans, type KeptLimit } from "../lib/account";
import { foundingOf } from "../lib/founding";
import { aiReadsUse } from "../lib/aiReason";
import { TileGrid } from "../components/TileGrid";
import { ExitSurvey } from "../components/ExitSurvey";
import { publicPost } from "../lib/http";

const PLAN_NAME: Record<string, string> = { free: "Free", basic: "Basic", pro: "Pro" };


/** Where each kind of saved data can be deleted on its own page: each one links to the page that has its own delete button.
 * The card also has one download of everything (`/me/export`) and one delete-everything button. */
// the delete instruction is said once, in the card's line above them (LIVE1B-087: "Delete them on that page" six times)
const DATA: { to: string; title: string; what: string }[] = [
  { to: "/holdings", title: "My Holdings", what: "Your shares and ETFs." },
  { to: "/tax-report", title: "Tax report", what: "Your uploaded tradebooks." },
  { to: "/money/mutual-funds", title: "Mutual funds", what: "Your statement and its schemes." },
  { to: "/money/net-worth", title: "Net worth", what: "What you own and owe." },
  { to: "/notebooks", title: "Notebooks and experiments", what: "Your strategies and their results." },
  { to: "/alerts", title: "Stock alerts", what: "The alerts you set." },
];

export function AccountPage() {
  const { me, session, fail, notify, refreshMe } = useApp();
  const [ask, setAsk] = useState<"cancel" | "everywhere" | "erase" | "close" | null>(null);
  const [busy, setBusy] = useState(false);
  const [exporting, setExporting] = useState(false);
  // feat207cal: once a cancel has gone through, "What stopped you?" under Plan and usage (optional, one tap, Skip closes it)
  const [why, setWhy] = useState(false);
  // every kept-count limit Plans lists, with what the account holds (DP2-031); its own call, so /me reads no more
  const [kept, setKept] = useState<KeptLimit[] | null>(null);
  useEffect(() => {
    if (!me?.id) return;
    let live = true;
    api<{ rows: KeptLimit[] }>("/me/limits").then((r) => { if (live) setKept(r.rows); }).catch(() => { if (live) setKept(null); });
    return () => { live = false; };
  }, [me?.id, me?.plan]);
  if (!me) return <div className="k-page"><PageHeader title="Account" /><Card label="Loading your account"><AccountWait label="Loading your account" /></Card></div>;
  const b = me.billing, u = me.usage;
  const meta = session?.user.user_metadata as { full_name?: string; name?: string } | undefined;
  const name = meta?.full_name || meta?.name || "";
  const provider = (session?.user.app_metadata?.provider as string | undefined) || me.signed_in_with || undefined;
  const method = accountMethod(provider, session?.user.app_metadata?.providers, null);
  const run = planRun(me), row = planRow(me);   // the plan they have, not the launch offer (me.plan is Pro for everyone then)
  const until = b.renews_or_ends ? ` (${dateOnly(b.renews_or_ends)})` : "";
  const planName = planLabel(me);

  const cancel = async () => {
    setBusy(true);
    try { await api("/billing/cancel", { method: "POST" }); await refreshMe(); setAsk(null); setWhy(true); /* feat207cal: said in the question's card, not a toast over its buttons */ } catch (e) { fail(e); } finally { setBusy(false); }
  };
  const exportAll = async () => {
    setExporting(true);
    try {
      const r = await api<Response>("/me/export", { raw: true });
      download(await r.blob(), "stratlab-my-data.json");
      notify("Your data is downloaded: stratlab-my-data.json.");
    } catch (e) { fail(e); } finally { setExporting(false); }
  };
  const everywhere = async () => {
    setBusy(true);
    try { markSignOutOnPurpose(); await leavePush(); const { error } = await supabase.auth.signOut({ scope: "global" }); if (error) throw error; } catch (e) { fail(e); setBusy(false); }
  };

  const usage: [string, string][] = [
    ...(me.promo ? [["Launch offer", `Every Pro feature free until ${endsAt(me.promo.until)}`] as [string, string]] : []),
    ...(!me.promo && me.free_basic_until ? [["Free Basic from invites", `Until ${dateOnly(me.free_basic_until)}`] as [string, string]] : []),
    ...(!me.promo && me.pro_trial ? [["Pro trial", `${trialLeft(me.pro_trial).replace("Pro trial: ", "")}, until ${dateOnly(me.pro_trial.until)}`] as [string, string]] : []),
    // a plan given by the owner under the launch offer: one statement, so "ends 22 Oct" never sits beside "No end date"
    // a plan StratLab gave has nothing to renew or cancel: said, as there's no Cancel button for it (DP2-031)
    ...(row ? [me.promo && row[0] === "Given by StratLab" ? ["After the launch offer", `${planName}, given by StratLab. ${row[1]}`] as [string, string]
      : row[0] === "Given by StratLab" ? [row[0], `${row[1]}. Nothing renews and there's nothing to cancel.`] as [string, string] : row] : []),
    ["Backtests this month", monthlyUse(u.backtests_used, u.backtests_limit)],
    ["AI builds this month", aiBuildsUse(u.ai_used, u.ai_limit, u.ai_builds_per_day, !!me.is_admin)],
    // the plan's own limits are the Plans page's; when early access or the launch offer lifts them, it says so
    ...(u.deepdive_used != null ? [["Company analyses this month", monthlyUse(u.deepdive_used, u.deepdive_limit, u.deepdive_plan_limit, u.lifted_by, planName)] as [string, string]] : []),
    ...(u.deck_used != null ? [["Slide decks this month", u.deck_limit === 0 ? noneOnPlan(planName, "Basic", LIMITS.basic.decks_per_month, "The sample deck is on Plans.")
      : monthlyUse(u.deck_used, u.deck_limit, u.deck_plan_limit, u.lifted_by, planName)] as [string, string]] : []),
    // FREE-TIER: new themes mapped this month (every theme already in the library opens on every plan)
    ...(u.theme_used != null && u.theme_limit !== undefined ? [["New themes this month", monthlyUse(u.theme_used, u.theme_limit)] as [string, string]] : []),
    // the daily cap on fresh AI reads, said plainly with today's count (R8O-002); a company's read already written today
    // and the market mood never count
    ...(u.ai_reads_today != null ? [["Fresh AI reads today", aiReadsUse(u.ai_reads_today, u.ai_reads_limit ?? null, u.ai_reads_cap_for ?? null, u.ai_reads_plan_limit)] as [string, string]] : []),
    // the search box's AI answers have their own daily count on every plan, Pro too (LIVE20B-017: the "no daily cap" above is for fresh reads only)
    ...(me.plan_info.search_ai_per_day != null ? [["AI answers in the search box", `${me.plan_info.search_ai_per_day} a day (starts again at midnight India time)`] as [string, string]] : []),
    // Free's sessions run in the trial: its days left, or that it ended (DP2-031)
    ["Paper sessions running", me.trial ? trialUse(me) : sessionsRunning(me)],
    ...((kept ?? plannedKept(me.plan_info as unknown as Record<string, unknown>)).map(keptRow).filter((r): r is [string, string] => !!r)),
  ];

  return (
    <div className="k-page">
      <PageHeader title="Account" lede="Who you are, your plan and invoices, how you sign in, and where your data lives. Alerts, emails and what you see first are in Settings."
        actions={<Link to="/settings" className="btn outline sm">Settings</Link>} />
      <FreeChangeNotice />

      <Card id="profile" label="Profile">
        <CardHead title="Profile" />
        <dl className="k-dl spread">
          {name && <div><dt>Name</dt><dd>{name}</dd></div>}
          <div><dt>Email</dt><dd>{me.email ?? session?.user.email ?? "–"}</dd></div>
          {method && <div><dt>Signed in with</dt><dd>{method}{method === "Email link" && !emailSignInOn() && <span className="k-sub-line" data-testid="email-link-note">{EMAIL_LINK_NOTE}</span>}</dd></div>}
          {/* the plan is named once on this page, on Plan and usage just below (LIVE9B-028: Profile, the card's pill and the sidebar said it three times) */}
        </dl>
      </Card>

      <Card id="plan" label="Plan and usage">
        <CardHead title="Plan and usage" info={HELP.experimentsQuota}
          actions={<Badge tone="plain" dot={false}>{me.pro_trial && !me.promo ? trialLeft(me.pro_trial) : <>{planName}{me.promo ? " (launch offer)" : me.free_basic_until ? " (free from invites)" : ""}</>}</Badge>} />
        <PaymentsPausedNotice />
        {/* auto105: the trial's end said honestly, with the founding prices while they run, and the way to choose a plan */}
        {me.pro_trial && !me.promo && <Notice label="Pro trial" actions={<Link className="btn sm" to="/plans">See plans</Link>}><span data-testid="trial-prompt">{trialPrompt(me.pro_trial, foundingOf(me.offer)?.line)}</span></Notice>}
        {/* View as shows the viewed plan's limits beside the account's own use: said, so "5 of 2" never reads as a fault (R6O-013) */}
        {me.view_as && <p className="k-small k-muted k-hint-line" data-testid="viewas-usage">Your own use this month, against the {me.plan_info.name} plan's limits you're viewing as. Your real plan's limits are unchanged.</p>}
        {/* VR2-008: a long value takes the whole row (it wrapped to a second line and made its neighbour in the other column as tall) */}
        {/* VR6-014: a row left alone in its line (the last one when the count is odd, or one before a long value) takes the whole line, so no cell stands empty beside it */}
        <div className={`k-rows${usage.length > 6 ? " two" : ""}`}>{usageSpans(usage.map(([, v]) => v.length > 44)).map((wide, i) => <div key={usage[i][0]} className={[wide ? "wide" : "", usage[i][1].length > 44 ? "long" : ""].filter(Boolean).join(" ") || undefined}><span>{usage[i][0]}</span><b>{usage[i][1]}</b></div>)}</div>
        <div className="k-row">
          {run === "free" ? <Link to="/plans" className="btn">See paid plans</Link>
            : run === "given" ? <Link to="/plans" className="btn outline">Compare plans</Link>
            : run === "viewing" ? <><span className="k-small k-muted" data-testid="viewas-billing">{viewingPlansNote(PLAN_NAME[me.view_as ?? ""] ?? planName)}</span><Link to="/plans" className="btn outline">Compare plans</Link></>
            : run === "cancelled" ? <><span className="k-small k-muted">Cancelled. You keep {planName} until {dateOnly(b.renews_or_ends)}.</span><Link to="/plans" className="btn outline">Compare plans</Link></>
              : <><Link to="/plans" className="btn outline">Change plan</Link><button type="button" className="btn quiet danger" onClick={() => setAsk("cancel")}>Cancel subscription</button></>}
        </div>
        {why && <div className="xs-panel"><ExitSurvey send={(reason, text) => api("/me/exit-survey", { method: "POST", body: { reason, text, where: "cancel" } })}
          lede={`Cancelled: your plan stays until the end of the paid period${until}, and you won't be charged again. One tap, optional.`} onDone={() => setWhy(false)} /></div>}
      </Card>

      {/* the invite page was reachable from the account menu only (DP2-035) */}
      <Card compact label="Invite friends">
        <p className="k-small">A friend who joins with your link and uses StratLab gets a month of Basic free, and you earn free time too.</p>
        <Link to="/invite" className="btn outline sm">Your invite link</Link>
      </Card>

      <ResearchSharesCard />

      <InvoicesCard />

      <Card id="security" label="Sign-in and security">
        <CardHead title="Sign-in and security" />
        <p className="k-small k-muted k-hint-line">
          {provider === "google" ? "You sign in with your Google account, so your password and two-step settings are managed there. " : ""}
          StratLab keeps you signed in on each device until you sign out.
        </p>
        <div className="k-row">
          <button type="button" className="btn outline" onClick={() => void signOutHere(supabase.auth)}>Sign out</button>
          <button type="button" className="btn quiet" onClick={() => setAsk("everywhere")}>Sign out everywhere</button>
        </div>
      </Card>

      <Card id="data" label="Your data">
        <CardHead title="Your data" info="Download everything StratLab keeps for you as one file (tokens and passwords are left out), delete each kind of data on its own page, or delete all of it at once below." />
        <p className="k-small k-muted k-hint-line">What you have saved stays with your account and is never shared. Open one of these to delete just that kind: each page has its own Delete button.</p>
        {/* six cards share the row: in four columns the last two left the right half of a row empty (VR4-001) */}
        <TileGrid className="k-linkcards" fill>{DATA.map((d) => <LinkCard key={d.to} to={d.to} title={d.title}>{d.what}</LinkCard>)}</TileGrid>
        <h3 className="k-sub">Download everything</h3>
        <p className="k-small k-muted k-hint-line">One JSON file with everything StratLab keeps for you: your profile, holdings, tradebooks and funds, net worth,
          notebooks and experiments, journal, drawings, alerts and preferences. Tokens and passwords are left out.</p>
        <div className="k-row"><button type="button" className="btn outline" disabled={exporting} onClick={() => void exportAll()}>{exporting ? "Preparing…" : "Download all my data"}</button></div>
        <h3 className="k-sub">Delete everything</h3>
        <p className="k-small k-muted k-hint-line">
          Removes everything above, plus your chart drawings, connected accounts, alerts and preferences, with no way back. Your sign-in account,
          plan, payment records and usage counts for your plan's limits stay: payment records are kept as the law asks.
        </p>
        <div className="k-row"><button type="button" className="btn quiet danger" onClick={() => setAsk("erase")}>Delete all my data…</button></div>
        {/* closing the account in the page, not by asking us (RC2B-031) */}
        <h3 className="k-sub">Delete my account</h3>
        <p className="k-small k-muted k-hint-line">
          Deletes all of the above and then your sign-in account, with no way back. Invoices and the payment records behind them are kept, as tax law asks.
          Your usage counts go with the account. If you pay for a plan, cancel it first (Plan and usage, above) so you aren't charged again.
        </p>
        <div className="k-row"><button type="button" className="btn quiet danger" onClick={() => setAsk("close")}>Delete my account…</button></div>
      </Card>

      <LegalLinks blog />

      {ask === "cancel" && <ConfirmDialog title="Cancel your subscription?" confirmLabel="Cancel subscription" busy={busy} onConfirm={() => void cancel()} onClose={() => setAsk(null)}>
        You keep your plan until the end of the period you've paid for{until}, and you won't be charged again.</ConfirmDialog>}
      {ask === "everywhere" && <ConfirmDialog title="Sign out on every device?" confirmLabel="Sign out everywhere" busy={busy} onConfirm={() => void everywhere()} onClose={() => setAsk(null)}>
        You'll be signed out here and on every other phone or computer where you're signed in. Sign in again to carry on.</ConfirmDialog>}
      {ask === "erase" && <DeleteMyData email={me.email ?? session?.user.email ?? ""} onClose={() => setAsk(null)} />}
      {ask === "close" && <DeleteMyAccount email={me.email ?? session?.user.email ?? ""} onClose={() => setAsk(null)} />}
    </div>
  );
}

/** Deleting all your own data, in the page: the account's email typed in first (never the browser's own box). */
function DeleteMyData({ email, onClose }: { email: string; onClose: () => void }) {
  const { notify, fail, refreshMe } = useApp();
  const [typed, setTyped] = useState("");
  const [busy, setBusy] = useState(false);
  const ok = confirmMatches(typed, email);
  const erase = async () => {
    if (!ok) return;
    setBusy(true);
    try {
      const r = await api<{ ok: boolean; failed: { label: string }[] }>("/me/delete-data", { method: "POST", body: { confirm: typed } });
      notify(r.ok ? "Your data is deleted. Your sign-in account, plan, payment records and usage counts stay." : `Deleted, except: ${r.failed.map((f) => f.label).join(", ")}. Try again to finish.`);
      await refreshMe();
      onClose();
    } catch (e) { fail(e); } finally { setBusy(false); }
  };
  return (
    <Modal title="Delete all your data?" onClose={onClose}>
      <div className="k-stack">
        <p className="k-small k-muted">Your holdings, tradebooks, funds, net worth, notebooks and experiments, chart drawings, connected accounts, alerts and
          preferences are removed, with no way back. Your sign-in account, plan, payment records and usage counts stay.</p>
        <FormGrid label="Delete all my data" onSubmit={(e) => { e.preventDefault(); void erase(); }}>
          <Field label="Type your email to confirm" wide value={typed} onChange={(e) => setTyped(e.target.value)} placeholder={email} autoComplete="off" spellCheck={false} />
          <FormActions>
            <button type="submit" className="btn danger" disabled={!ok || busy}>{busy ? "Deleting…" : "Delete all my data"}</button>
            <button type="button" className="btn quiet" onClick={onClose}>Cancel</button>
          </FormActions>
        </FormGrid>
      </div>
    </Modal>
  );
}

/** Deleting the account itself (RC2B-031): the account's email typed in first, then the data and the sign-in account go in one
 * step. A plan still being billed, or a store that could not be cleared, says so here and leaves the account as it was. Once it
 * is gone the saved sign-in is dropped and the page goes to the home page. */
function DeleteMyAccount({ email, onClose }: { email: string; onClose: () => void }) {
  const [typed, setTyped] = useState("");
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [gone, setGone] = useState(false);
  // feat207cal: the delete hands back a one-hour ticket for one answer to "What stopped you?", sent without the account (it is gone)
  const [ticket, setTicket] = useState<string | null>(null);
  const ok = confirmMatches(typed, email);
  const leave = async () => { await signOutHere(supabase.auth, () => location.assign("/")); location.assign("/"); };
  const close = async () => {
    if (!ok) return;
    setBusy(true); setProblem(null);
    try {
      const r = await api<{ ok: boolean; closed: boolean; failed: { label: string }[]; survey?: string | null }>("/me/delete-account", { method: "POST", body: { confirm: typed } });
      if (r.closed) { setTicket(r.survey ?? null); setGone(true); }
      else setProblem(`Your account is still open. Not finished: ${r.failed.map((f) => f.label).join(", ")}. Try again to finish.`);
    } catch (e) { setProblem((e as Error).message); } finally { setBusy(false); }
  };
  if (gone) {
    return (
      <Modal title="Your account is deleted" onClose={() => void leave()}>
        <div className="k-stack">
          <p className="k-small">Your data and your sign-in account are gone. Invoices and the payment records behind them are kept, as tax law asks.</p>
          {ticket && <ExitSurvey send={(reason, text) => publicPost("/public/exit-survey", { ticket, reason, text })} onDone={() => setTicket(null)}
            note="Kept without your account, which is deleted." />}
          <div className="k-row"><button type="button" className="btn" onClick={() => void leave()}>Done</button></div>
        </div>
      </Modal>
    );
  }
  return (
    <Modal title="Delete your account?" onClose={onClose}>
      <div className="k-stack">
        <p className="k-small k-muted">Everything you saved is deleted: holdings, tradebooks, funds, net worth, notebooks and experiments, chart drawings, connected
          accounts, alerts and preferences. Then your sign-in account is deleted, with no way back. Invoices and the payment records behind them are kept, as tax law
          asks. A plan that is still billed has to be cancelled first, under Plan and usage.</p>
        <FormGrid label="Delete my account" onSubmit={(e) => { e.preventDefault(); void close(); }}>
          <Field label="Type your email to confirm" wide value={typed} onChange={(e) => setTyped(e.target.value)} placeholder={email} autoComplete="off" spellCheck={false} error={problem} />
          <FormActions>
            <button type="submit" className="btn danger" disabled={!ok || busy}>{busy ? "Deleting…" : "Delete my account"}</button>
            <button type="button" className="btn quiet" onClick={onClose}>Cancel</button>
          </FormActions>
        </FormGrid>
      </div>
    </Modal>
  );
}
