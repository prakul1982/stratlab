import { useSettleOrder } from "../lib/settleOrder";
import { useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { api, supabase } from "../lib/api";
import { leavePush } from "../lib/pwa";
import { markSignOutOnPurpose, signOutHere } from "../lib/signout";
import { emailSignInOn } from "../lib/signin";
import { useApp } from "../lib/app";
import { download } from "../lib/share";
import { dateOnly } from "../lib/format";
import { endsAt, viewingPlansNote } from "../lib/offer";
import { LegalLinks } from "../components/LegalLinks";
import { InvoicesCard } from "../components/InvoicesCard";
import { ResearchSharesCard } from "../components/ResearchSharesCard";
import { Card, CardHead, ConfirmDialog, Field, FormActions, FormGrid, Notice, PageHeader, TitleNote } from "../components/kit";
import { BoxRow, IconSquare, SlimRow, Tag, type IconName, type Tint } from "../components/kit/blocks";
import { FactLines, SetBox, SetBoxes } from "../components/SetBox";
import { ClosestCard } from "../components/UsageCards";
import { FreeChangeNotice } from "../components/FreeChangeNotice";
import { CalmHead } from "../components/viz/Calm";
import { PaymentsPausedNotice } from "../components/PaymentsPaused";
import { AccountWait } from "../components/AccountWait";
import { Modal } from "../components/ui";
import { accountMethod, confirmMatches, EMAIL_LINK_NOTE, planLabel, planRow, planRun, trialLeft, trialPrompt } from "../lib/account";
import { foundingOf } from "../lib/founding";
import { ExitSurvey } from "../components/ExitSurvey";
import { publicPost } from "../lib/http";
import "./account.css";

const PLAN_NAME: Record<string, string> = { free: "Free", basic: "Basic", pro: "Pro" };

/** Where each kind of saved data can be deleted on its own page: each one links to the page that has its own delete button.
 * The card also has one download of everything (`/me/export`) and one delete-everything button. */
// the delete instruction is said once, in the card's line above them (LIVE1B-087: "Delete them on that page" six times)
const DATA: { to: string; title: string; what: string; icon: IconName; tint: Tint }[] = [
  { to: "/holdings", title: "My Holdings", what: "Your shares and ETFs", icon: "list", tint: "blue" },
  { to: "/tax-report", title: "Tax report", what: "Your uploaded tradebooks", icon: "doc", tint: "orange" },
  { to: "/money/mutual-funds", title: "Mutual funds", what: "Your statement and its schemes", icon: "percent", tint: "purple" },
  { to: "/money/net-worth", title: "Net worth", what: "What you own and owe", icon: "wallet", tint: "green" },
  { to: "/notebooks", title: "Notebooks and tests", what: "Your strategies and their results", icon: "book", tint: "gold" },
  { to: "/alerts", title: "Stock alerts", what: "The alerts you set", icon: "bell", tint: "grey" },
];

export function AccountPage() {
  useSettleOrder();
  const { me, session, fail, notify, refreshMe } = useApp();
  const [ask, setAsk] = useState<"cancel" | "everywhere" | "erase" | "close" | null>(null);
  const [busy, setBusy] = useState(false);
  const [exporting, setExporting] = useState(false);
  // feat207cal: once a cancel has gone through, "What stopped you?" under Plan and usage (optional, one tap, Skip closes it)
  const [why, setWhy] = useState(false);
  if (!me) return <div className="k-page"><PageHeader title="Account" /><Card label="Loading your account"><AccountWait label="Loading your account" /></Card></div>;
  const b = me.billing;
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

  const facts: [string, ReactNode][] = [
    ...(me.promo ? [["Launch offer", `Every Pro feature free until ${endsAt(me.promo.until)}`] as [string, string]] : []),
    ...(!me.promo && me.free_basic_until ? [["Free Basic from invites", `Until ${dateOnly(me.free_basic_until)}`] as [string, string]] : []),
    ...(!me.promo && me.pro_trial ? [["Pro trial", `${trialLeft(me.pro_trial).replace("Pro trial: ", "")}, until ${dateOnly(me.pro_trial.until)}`] as [string, string]] : []),
    // a plan given by the owner under the launch offer: one statement, so "ends 22 Oct" never sits beside "No end date"
    // a plan StratLab gave has nothing to renew or cancel: said, as there's no Cancel button for it (DP2-031)
    ...(row ? [me.promo && row[0] === "Given by StratLab" ? ["After the launch offer", `${planName}, given by StratLab. ${row[1]}`] as [string, string]
      : row] : []),
    ...(row && !me.promo && row[0] === "Given by StratLab" ? [["Renewal", "Nothing renews"], ["To cancel", "Nothing to cancel"]] as [string, string][] : []),
    ...(run === "once" ? [["Renewal", "Nothing renews: it was one payment"]] as [string, string][] : []),
    ...(run === "renews" && b.renews_or_ends ? [["If you cancel", `You keep ${planName} until ${dateOnly(b.renews_or_ends)}`] as [string, string]] : []),
  ];
  const email = me.email ?? session?.user.email ?? "–", google = method === "Google";

  return (
    <div className="k-page">
      <CalmHead title="Account" lede="Who you are, your plan and invoices, and your data."><Link to="/settings" className="btn outline sm">Settings</Link></CalmHead>
      <FreeChangeNotice />

      <div className="k-two acc-top">
        <Card id="profile" label="Profile">
          <CardHead title="Profile" />
          <div className="acc-box">
            <div className="acc-who"><span className="acc-face" aria-hidden="true">{(name || email).trim().charAt(0).toUpperCase()}</span><div className="set-words">{name && <b>{name}</b>}<span>{email}</span></div></div>
            <FactLines label="How you sign in" facts={[
              !!method && ["Signed in with", <>{method}{method === "Email link" && !emailSignInOn() && <span className="k-sub-line" data-testid="email-link-note">{EMAIL_LINK_NOTE}</span>}</>],
              google && ["Password and two-step", "Managed by Google"],
              ["On each device", "Signed in until you sign out"]]} />
            <div className="set-btns">
              <button type="button" className="btn quiet" onClick={() => void signOutHere(supabase.auth)}>Sign out</button>
              <button type="button" className="btn quiet" onClick={() => setAsk("everywhere")}>Sign out everywhere</button>
            </div>
          </div>
        </Card>

        <Card id="plan" label="Your plan">
          <CardHead title="Your plan" />
          <PaymentsPausedNotice />
          <div className="acc-box" data-on="">
            <BoxPlan name={<>{me.pro_trial && !me.promo ? trialLeft(me.pro_trial) : <>{planName}{me.promo ? " (launch offer)" : me.free_basic_until ? " (free from invites)" : ""}</>}</>} line={planLine(run, !!me.pro_trial, !!me.promo)}
              tag={run === "cancelled" ? <Tag tint="orange">Cancelled</Tag> : run === "viewing" ? <Tag>Viewing</Tag> : run === "free" && !me.free_basic_until && !me.pro_trial && !me.promo ? <Tag>Free</Tag> : <Tag tint="green">Active</Tag>} />
            {facts.length > 0 && <FactLines label="Your plan" facts={facts} />}
            {/* auto105: the trial's end said honestly, with the founding prices while they run, and the way to choose a plan */}
            {me.pro_trial && !me.promo && <Notice label="Pro trial" actions={<Link className="btn sm" to="/plans">See plans</Link>}><span data-testid="trial-prompt">{trialPrompt(me.pro_trial, foundingOf(me.offer)?.line)}</span></Notice>}
            {run === "viewing" && <p className="k-small k-muted" data-testid="viewas-billing">{viewingPlansNote(PLAN_NAME[me.view_as ?? ""] ?? planName)}</p>}
            {run === "cancelled" && <p className="k-small k-muted">Cancelled. You keep {planName} until {dateOnly(b.renews_or_ends)}.</p>}
            <div className="set-btns">
              {run === "free" ? <Link to="/plans" className="btn">See paid plans</Link>
                : run === "renews" ? <><Link to="/plans" className="btn quiet">Change plan</Link><button type="button" className="btn quiet danger" onClick={() => setAsk("cancel")}>Cancel subscription</button></>
                  : b.pay_again ? <Link to="/plans" className="btn">Add more time</Link> : <Link to="/plans" className="btn quiet">Compare plans</Link>}
            </div>
          </div>
          {why && <div className="xs-panel"><ExitSurvey send={(reason, text) => api("/me/exit-survey", { method: "POST", body: { reason, text, where: "cancel" } })}
            lede={`Cancelled: your plan stays until the end of the paid period${until}, and you won't be charged again. One tap, optional.`} onDone={() => setWhy(false)} /></div>}
        </Card>
      </div>

      <ClosestCard />

      <InvoicesCard />

      <ResearchSharesCard />

      {/* the invite page was reachable from the account menu only (DP2-035) */}
      <SlimRow icon="person" tint="purple" name="Invite a friend" actions={<Link to="/invite" className="btn quiet">Your invite link</Link>}>A friend who joins with your link and uses StratLab gets a month of Basic free, and you earn free time too.</SlimRow>

      <Card id="data" label="Your data">
        <CardHead title={<>Your data <TitleNote>it stays with your account and is never shared</TitleNote></>} info={<>Download everything StratLab keeps for you as one file (tokens and passwords are left out): your profile, holdings, tradebooks and funds, net worth, notebooks and tests, journal, drawings, alerts and preferences.
          Delete each kind of data on its own page, or delete all of it at once: that removes everything above, plus your chart drawings, connected accounts, alerts and preferences. Your sign-in account, plan, payment records and usage counts for your plan's limits stay.</>} />
        <h3 className="k-sub">Open one to delete only that kind</h3>
        <div className="set-boxes acc-data">{DATA.map((d) => <BoxRow key={d.to} to={d.to} icon={d.icon} tint={d.tint} name={d.title}>{d.what}</BoxRow>)}</div>
        <h3 className="k-sub">Or all of it at once</h3>
        <SetBoxes n={3}>
          <SetBox tall icon="download" tint="blue" name="Download everything" line="One JSON file with all StratLab keeps for you: your profile, holdings, tradebooks and funds, net worth, notebooks, journal, drawings, alerts and preferences. Tokens and passwords are left out.">
            <button type="button" className="btn quiet" disabled={exporting} onClick={() => void exportAll()}>{exporting ? "Preparing…" : "Download all my data"}</button></SetBox>
          <SetBox tall danger icon="trash" tint="orange" name="Delete everything" line="Everything you saved goes, with no way back. Your sign-in account, plan and payment records stay: payment records are kept as the law asks.">
            <button type="button" className="btn quiet danger" onClick={() => setAsk("erase")}>Delete all my data…</button></SetBox>
          {/* closing the account in the page, not by asking us (RC2B-031) */}
          <SetBox tall danger icon="person" tint="red" name="Delete my account" line="Your data, your usage counts and your sign-in account go, with no way back. Invoices and the payment records behind them are kept, as tax law asks. If you pay for a plan, cancel it first, so you aren't charged again.">
            <button type="button" className="btn quiet danger" onClick={() => setAsk("close")}>Delete my account…</button></SetBox>
        </SetBoxes>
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

/** What the plan opens, in a line under its name. */
const planLine = (run: ReturnType<typeof planRun>, trial: boolean, promo: boolean) => trial || promo ? "Every Pro feature is open" : run === "free" ? "No paid plan" : run === "once" ? "One payment" : run === "given" ? "Nothing to pay" : run === "viewing" ? "Only a preview" : "Paid plan";
const BoxPlan = ({ name, line, tag }: { name: ReactNode; line: string; tag: ReactNode }) => (
  <div className="acc-who"><IconSquare icon="wallet" tint="blue" size={44} /><div className="set-words"><b>{name}</b><span>{line}</span></div>{tag}</div>);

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
        <p className="k-small k-muted">Your holdings, tradebooks, funds, net worth, notebooks and tests, chart drawings, connected accounts, alerts and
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
        <p className="k-small k-muted">Everything you saved is deleted: holdings, tradebooks, funds, net worth, notebooks and tests, chart drawings, connected
          accounts, alerts and preferences. Then your sign-in account is deleted, with no way back. Invoices and the payment records behind them are kept, as tax law
          asks. A plan that is still billed has to be cancelled first, under Your plan.</p>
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
