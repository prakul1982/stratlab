import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { api, type ApiError } from "../lib/api";
import { alertsApi } from "../lib/alerts";
import { useApp } from "../lib/app";
import { HELP } from "../lib/help";
import { telegramState } from "../lib/telegramState";
import { Badge, Card, CardHead, Field, Notice, PlanNote, TitleNote } from "./kit";
import { Tag } from "./kit/blocks";
import { SetBox, SetBoxes } from "./SetBox";
import { SwitchBox } from "./Switch";
import { TipsSwitch } from "./TipsCard";
import { useKept } from "../lib/useKept";

/** Settings → Notifications: where messages go (email, Telegram; the phone is on the Get the app page), saved with Save, and what to send
 * (the report after each market closes, a message for every paper trade, tips), each kept as its switch is pressed. */
export function AlertSettingsCard() {
  const { me, fail, notify, refreshMe } = useApp();
  const feats = me?.plan_info.features;
  const canReport = feats ? !!feats.daily_report : true, canAlert = feats ? !!feats.alerts : true;
  const [alerts, setAlerts] = useState({ tg: "", email: "" });
  // where an alert can go right now (a phone, Telegram, a confirmed email): a test needs one of them
  const [routes, setRoutes] = useState<string[] | null>(null);
  const [code, setCode] = useState("");
  const [testNote, setTestNote] = useState<string | null>(null);
  useEffect(() => { alertsApi.list().then((p) => setRoutes(p.channels)).catch(() => setRoutes(null)); }, [me?.alerts.telegram_chat_id, me?.alerts.email]);

  // only when what is kept changes: a switch pressed below never empties a box half typed
  const kept = { tg: me?.alerts.telegram_chat_id || "", email: me?.alerts.email || "" };
  useEffect(() => { setAlerts({ tg: kept.tg, email: kept.email }); }, [kept.tg, kept.email]);
  // the two switches are saved together, so each press is made on the last one, and the saves take turns
  const mine = useMemo(() => ({ daily: me?.alerts.daily_report ?? true, every: !!me?.alerts.enabled }), [me?.alerts.daily_report, me?.alerts.enabled]), [{ daily, every }, setSends] = useState(mine);
  const change = useKept(mine, (s) => api("/me/alerts", { method: "PUT", body: { alerts_enabled: canAlert && s.every, telegram_chat_id: kept.tg || null, alert_email: kept.email || null, daily_report: s.daily } }).then(() => undefined), setSends);
  if (!me) return null;
  const ch = me.alerts.channels ?? { push: true, telegram: true, email: true };
  // why "Send a test" is off, in words that name only what this page has (the Telegram and email boxes show only where the
  // server can send by them; the phone is on the Get the app page)
  const edited = (ch.telegram && alerts.tg.trim() !== (me.alerts.telegram_chat_id || "")) || (ch.email && alerts.email.trim() !== (me.alerts.email || ""));
  // LIVE14B-014: an empty box means the sign-in address, which still needs confirming like any other (the hint said it simply worked)
  const ways = [ch.telegram && "save a Telegram chat ID", ch.email && "save an email address and confirm it",
    ch.push && "turn on phone notifications"].filter(Boolean) as string[];
  const testWhy: string | null = !canReport ? "Send a test is part of the Basic plan, with the reports and messages."
    : edited ? "Save your changes first; the test goes to what is saved."
    : routes != null && !routes.length ? `Send a test works once alerts have somewhere to go: ${ways.length > 1 ? `${ways.slice(0, -1).join(", ")} or ${ways[ways.length - 1]}` : ways[0] ?? "turn on phone notifications"}.`
    : null;

  const [emailErr, setEmailErr] = useState<string | null>(null);
  const save = async (emailsBackOn = false) => {
    // LIVE1B-066: a malformed address is said under its box in the app's words (the browser's own bubble pointed into the hint text)
    if (alerts.email.trim() && !/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(alerts.email.trim())) { setEmailErr("That email address doesn't look right. It needs an @ and a domain, like name@example.com."); return; }
    setEmailErr(null);
    try {
      await api("/me/alerts", { method: "PUT", body: { alerts_enabled: canAlert && every, telegram_chat_id: alerts.tg.trim() || null, alert_email: alerts.email.trim() || null, daily_report: daily, ...(emailsBackOn ? { alert_emails: true } : {}) } });
      await refreshMe(); setCode("");
      notify(emailsBackOn ? "Alert emails are on again." : "Alert settings saved.");
    } catch (e) { fail(e); }
  };
  // a switch keeps its own answer and leaves the two addresses as they are kept
  const turn = async (what: "daily" | "enabled", on: boolean) => {
    try {
      await change((s) => (what === "daily" ? { ...s, daily: on } : { ...s, every: on }));
      await refreshMe();
      notify(what === "daily" ? `The daily report is ${on ? "on" : "off"}.` : `Messages for paper trades are ${on ? "on" : "off"}.`);
    } catch (e) { fail(e); }
  };
  const sendCode = async () => {
    try { await api("/me/alerts/telegram/code", { method: "POST" }); notify("Code sent to your Telegram chat."); } catch (e) { fail(e); }
  };
  const confirmCode = async () => {
    try { await api("/me/alerts/telegram/verify", { method: "POST", body: { code: code.trim() } }); setCode(""); await refreshMe(); notify("Telegram chat confirmed."); } catch (e) { fail(e); }
  };
  const tgState = telegramState(me.alerts.telegram_chat_id, alerts.tg, !!me.alerts.telegram_verified);
  const test = async () => {
    const names: Record<string, string> = { push: "phone notification", telegram: "Telegram", email: "email" };
    try {
      const r = await api<{ sent: string[]; failed?: Record<string, string> }>("/me/alerts/test", { method: "POST" });
      const bad = Object.entries(r.failed ?? {});
      setTestNote(null);
      notify(`Test sent by ${r.sent.map((c) => names[c] ?? c).join(" and ")}.` + (bad.length ? ` Not sent by ${bad.map(([c, why]) => `${names[c] ?? c} (${why})`).join(", ")}.` : ""));
    } catch (e) {
      if ((e as ApiError).code === "no_channels" || (e as ApiError).code === "alert_failed") setTestNote((e as Error).message);
      else fail(e);
    }
  };

  const basic = <Badge tone="warn">Basic</Badge>;
  return (
    <>
      {/* named apart from Invest's stock alerts (/alerts): the places the paper trades' messages and the daily report go, and every other alert with them (DI-017) */}
      <Card id="alerts" label="Where messages go">
        <CardHead title={<>Where messages go <TitleNote>for your alerts and the daily report</TitleNote></>} info={HELP.alerts} actions={<>
          {!canReport && basic}
          <button type="button" className="btn quiet" disabled={!!testWhy} title={testWhy ?? undefined} aria-describedby={testWhy ? "alert-test-why" : undefined} onClick={() => void test()}>Send a test</button>
          {/* Save keeps the two addresses: with no box to type one in there is nothing to save */}
          {(ch.email || ch.telegram) && <button type="submit" form="alert-form" className="btn" disabled={!canReport || !edited} title={canReport && !edited ? "Nothing has changed" : undefined}>Save</button>}
        </>} />
        <form id="alert-form" className="set-bare" aria-label="Alerts" noValidate onSubmit={(e) => { e.preventDefault(); void save(); }}>
          <SetBoxes n={[ch.email, ch.telegram, ch.push].filter(Boolean).length}>
            {/* empty, alerts go to the address you sign in with: said in the box, so an empty box doesn't read as "no email" (DP2-030) */}
            {ch.email && <SetBox icon="mail" tint="blue" name="Email" line={alerts.email.trim() ? "Alerts go to this address" : "No address saved here"} tag={me.alerts.email_off ? <Tag tint="orange">Off</Tag> : undefined}>
              <Field label="Email" optional wide type="email" value={alerts.email} disabled={!canReport} maxLength={200} placeholder="name@example.com"
                hint={!alerts.email.trim() ? "Paper trade messages, the daily report, and scan, filing and holder alerts need an address here. Left empty, price alerts, reminders and newsletters go to your sign-in email." : undefined} error={emailErr}
                onChange={(e) => { setAlerts({ ...alerts, email: e.target.value }); setEmailErr(null); }} />
              {me.alerts.email_off && <p data-testid="alert-emails-off">Alert emails are off: you used the unsubscribe link in one.{" "}
                {me.alerts.email && <button type="button" className="link" disabled={!canReport} onClick={() => void save(true)}>Turn alert emails back on</button>}</p>}
              {alerts.email.trim() && <p>Newsletters go here too. Emails about companies you follow, tips and receipts go to your sign-in email.</p>}
            </SetBox>}
            {ch.telegram && <SetBox icon="bolt" tint="purple" name="Telegram" line={tgState === "verified" ? <span data-testid="telegram-verified">Verified</span> : tgState === "confirm" ? "Waiting for its code" : tgState === "unsaved" ? "Not saved yet" : "Not set up"} tag={tgState === "verified" ? <Tag tint="green">On</Tag> : undefined}>
              <Field label="Telegram chat ID" optional wide value={alerts.tg} disabled={!canReport} inputMode="numeric" maxLength={40} placeholder="Your chat ID" onChange={(e) => setAlerts({ ...alerts, tg: e.target.value })} />
              {tgState === "unsaved" && !!alerts.tg.trim() && <p>After you save, we'll send a code to this chat. Enter it here to turn on Telegram alerts.</p>}
              {tgState === "confirm" && <div className="k-stack" data-testid="telegram-confirm">
                <p className="k-small k-muted k-hint-line">Confirm this chat to keep Telegram alerts: we'll send a code. Until then nothing is sent to it.</p>
                <Field label="Code from Telegram" placeholder="The six figures we sent" value={code} inputMode="numeric" maxLength={6} onChange={(e) => setCode(e.target.value)} />
                <div className="set-btns">
                  <button type="button" className="btn" disabled={!/^\d{6}$/.test(code.trim())} onClick={() => void confirmCode()}>Confirm</button>
                  <button type="button" className="btn quiet" onClick={() => void sendCode()}>Send code again</button>
                </div>
              </div>}
              {tgState !== "confirm" && <p>Open the StratLab bot and press Start, then message @userinfobot to find your chat ID.</p>}
            </SetBox>}
            {ch.push && <SetBox icon="download" tint="green" name="Phone" line="The simplest way">
              <Link className="btn quiet" to="/app">Get the app</Link>
              <p>Then allow notifications on your phone.</p>
            </SetBox>}
          </SetBoxes>
        </form>
        {/* a disabled test says why, right under the boxes, and only names what is on this page */}
        {testWhy && !testNote && <p id="alert-test-why" className="k-small k-muted k-hint-line" role="status">{testWhy}</p>}
        {testNote && <Notice tone="warn" role="status">{testNote}</Notice>}
        {!canReport && <PlanNote plan="basic">The report after each close, a message for every paper trade and sending them by Telegram or email are on the Basic plan.</PlanNote>}
      </Card>
      <Card id="emails" label="What to send">
        <CardHead title={<>What to send <TitleNote>press a switch to change it</TitleNote></>} info="The daily report is a short report on your paper trades after each market closes. Tips and reminders are a welcome, a nudge to test your first strategy, a reminder before your trial or the launch offer ends, and what's new if you've been away: each comes once. Payment receipts always come." />
        <SetBoxes n={3}>
          {/* off and marked Basic on a plan without it, never on-and-grey as if it were sent (DP2-030) */}
          <SwitchBox name="Daily report" line={canReport ? "A short report after each market closes" : "After each close. On the Basic plan"} icon="list" tint="blue" on={canReport && daily} disabled={!canReport} onChange={(on) => void turn("daily", on)} />
          <SwitchBox name="Every paper trade" line={canAlert ? "A message as each one happens" : "As each one happens. On the Basic plan"} icon="candles" tint="orange" on={canAlert && every} disabled={!canAlert} onChange={(on) => void turn("enabled", on)} />
          <TipsSwitch />
        </SetBoxes>
        {/* which alerts are chosen elsewhere: an alert email's "Manage emails" opens the page its alerts were set on, and the rest land here (R69-002) */}
        <p className="k-small k-muted k-hint-line" data-testid="alert-where">Price alerts, scan and filing alerts, event and money reminders and screen emails are each turned on or off on their own page.{ch.email ? " Their emails go to the address above when one is saved." : ""}</p>
      </Card>
    </>
  );
}
