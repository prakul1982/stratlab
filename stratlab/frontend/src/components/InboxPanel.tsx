import { useEffect, useState, type ReactNode } from "react";
import { api } from "../lib/api";
import { useApp } from "../lib/app";
import { dateOnly } from "../lib/format";
import { STATEMENT_SENDERS } from "../lib/brokerGuide";
import { Card, ConfirmDialog, Field, Notice } from "./kit";
import { BoxIcon, SlimRow, Tag } from "./kit/blocks";
import "./inboxpanel.css";

/* The statement inbox: a private address a statement is forwarded to, read as it arrives. One part for every page that offers it (Mutual funds, Holdings, Settings): what it
 * does, what it says about the last one, and the steps in Gmail and Outlook are written here once. */

export type Inbox = { ready: boolean; address: string | null; has_password: boolean; last: { at: string; status: string; kind: string | null; via: string; detail: string } | null; forwarding_code: { code: string; at: string } | null; created_at: string | null };
type HasInbox = { inbox: Inbox };

/** What became of the last statement, in words. */
export const INBOX_SAID: Record<string, string> = {
  ok: "Read and saved", wrong_password: "Couldn't open it: check your statement password", no_password: "It is locked: set your statement password",
  not_a_statement: "That PDF isn't a statement", summary_only: "That was the summary statement: ask for the detailed one", unreadable: "Couldn't be read",
  too_big: "The PDF was too large", no_pdf: "An email came with no PDF attached", empty: "No holdings were found in it", unknown: "Account not found",
};
/** The official pages where a detailed statement is asked for, as the funds' own association lists them (amfiindia.com, Download CAS, read 30 Dec 2026). */
export const STATEMENT_PAGES = [{ name: "CAMS", url: "https://www.camsonline.com/Investors/Statements/Consolidated-Account-Statement" }, { name: "KFintech", url: "https://mfs.kfintech.com/investor/General/ConsolidatedAccountStatement" }] as const;

/** Everything the inbox can be asked to do; `set` takes the server's answer. */
export function useInboxDo<C extends HasInbox>(set: (c: C) => void) {
  const { fail, notify } = useApp(), [busy, setBusy] = useState(false);
  const run = async (fn: () => Promise<C>, done?: string): Promise<boolean> => {
    setBusy(true);
    try { set(await fn()); if (done) notify(done); return true; } catch (e) { fail(e); return false; } finally { setBusy(false); }
  };
  return {
    busy,
    turnOn: () => run(() => api<C>("/connect/inbox", { method: "POST" })),
    savePassword: (password: string) => run(() => api<C>("/connect/inbox/password", { method: "PUT", body: { password } }), "Password saved."),
    dropPassword: () => run(() => api<C>("/connect/inbox/password", { method: "DELETE" }), "Password removed."),
    turnOff: () => run(() => api<C>("/connect/inbox", { method: "DELETE" }), "The inbox is off and your password is deleted."),
    copy: async (address: string | null) => { try { await navigator.clipboard.writeText(address ?? ""); notify("Address copied."); return true; } catch { notify("Select the address and copy it."); return false; } },
  };
}
/** The inbox as the server knows it: undefined while it is read, null when it can't be, or this server has none. */
export function useInbox(on = true): [Inbox | null | undefined, (c: HasInbox) => void] {
  const [box, setBox] = useState<Inbox | null | undefined>(undefined);
  useEffect(() => { if (!on) return; let live = true; api<HasInbox>("/connect").then((c) => { if (live) setBox(c.inbox.ready ? c.inbox : null); }).catch(() => { if (live) setBox(null); }); return () => { live = false; }; }, [on]);
  return [box, (c) => setBox(c.inbox)];
}

export const GmailSteps = () => (
  <ol className="k-steps">
    <li>Copy your address above. In Gmail, open Settings (the gear), then <i>See all settings</i>, then <i>Forwarding and POP/IMAP</i>.</li>
    <li>Press <i>Add a forwarding address</i> and paste it. Gmail sends a confirmation code to it. The code appears here; type it into Gmail and confirm. Don't turn on "Forward a copy of incoming mail".</li>
    <li>Open the <i>Filters and Blocked Addresses</i> tab and press <i>Create a new filter</i>. In the From box, type <code>{STATEMENT_SENDERS}</code>. If a statement still gets missed, search your inbox for "Consolidated Account Statement" and use the From address you see on it.</li>
    <li>Press <i>Create filter</i>, tick <i>Forward it to</i>, choose your StratLab address, and press <i>Create filter</i>.</li>
  </ol>);
export const OutlookSteps = () => (
  <ol className="k-steps">
    <li>Open Settings (the gear), then <i>Mail</i>, then <i>Rules</i>, then <i>Add new rule</i>.</li>
    <li>Name it "StratLab statements". For the condition, choose <i>Sender address includes</i> and add {STATEMENT_SENDERS.split(" OR ").join(", ").replace(/, ([^,]*)$/, " and $1")}.</li>
    <li>For the action, choose <i>Forward to</i> and paste your StratLab address. Save. Some work accounts don't allow forwarding outside the company; use a personal address for your statements then.</li>
  </ol>);
export const InboxCode = ({ box }: { box: Inbox }) => (box.forwarding_code ? <Notice role="status" label="Forwarding code">Gmail sent a confirmation code to this address: <b>{box.forwarding_code.code}</b>. Type it into Gmail's forwarding page to finish.</Notice> : null);
export const InboxOff = ({ busy, onYes, onClose }: { busy: boolean; onYes: () => void; onClose: () => void }) => (
  <ConfirmDialog title="Turn off the statement inbox?" confirmLabel="Turn it off" busy={busy} onClose={onClose} onConfirm={onYes}>Your address stops working and your saved statement password is deleted. Holdings and funds already read stay.</ConfirmDialog>);

const InboxAsk = () => <span><span className="pop-rest">Connect by </span><span className="pop-word">email</span></span>;
/** The title row's button: it opens the panel under the title; blue once an address is there. Nothing where this server has no inbox. While that is
 *  being read it stands there, not yet pressable, so the title row doesn't move when the answer comes. */
export function InboxButton({ box, open, onOpen }: { box: Inbox | null | undefined; open: boolean; onOpen: (open: boolean) => void }) {
  if (box === null) return null;
  if (!box) return <button type="button" className="viz-pick pop-btn" disabled><BoxIcon name="mail" size={16} /><InboxAsk /></button>;
  return <button type="button" className="viz-pick pop-btn" data-on={box.address ? "" : undefined} aria-expanded={open} aria-controls="inbox-panel" data-testid="inbox-open" onClick={() => onOpen(!open)}><BoxIcon name="mail" size={16} />{box.address ? <span>Email<span className="pop-rest"> is connected</span></span> : <InboxAsk />}</button>;
}

const Step = ({ n, name, text, children }: { n: number; name: string; text: ReactNode; children: ReactNode }) => (
  <li className="ibx-step"><div className="ibx-name"><i aria-hidden="true">{n}</i><b>{name}</b></div><p>{text}</p><div className="ibx-do">{children}</div></li>);

/** Under the title: three steps until it is on, then one row that says what came last. `what`: the statements this page is about. */
export function InboxPanel({ box, set, what }: { box: Inbox; set: (c: HasInbox) => void; what: "funds" | "holdings" }) {
  const go = useInboxDo<HasInbox>(set), [steps, setSteps] = useState(!box.address), [pw, setPw] = useState(""), [mail, setMail] = useState<"" | "gmail" | "outlook">(""), [change, setChange] = useState(false), [asking, setAsking] = useState(false);
  const funds = what === "funds", last = box.last;
  // the private address is made the first time the panel is really used: with the password, or on its own button
  const save = async () => { if (!pw.trim()) return; const made = box.address ? true : await go.turnOn(); if (made && await go.savePassword(pw.trim())) { setPw(""); setChange(false); } };
  const password = (
    <form className="ibx-line" aria-label="Statement password" onSubmit={(e) => { e.preventDefault(); void save(); }}>
      <Field label="Statement password" type="password" autoComplete="off" value={pw} maxLength={64} onChange={(e) => setPw(e.target.value)} placeholder={box.has_password ? "Saved. Type to replace it" : funds ? "Your password" : "Your PAN"} />
      <button type="submit" className="btn quiet" disabled={go.busy || !pw.trim()}>Save</button>
    </form>);
  const said = !last ? "Nothing has come yet. Forward your statement to your address." : last.status === "ok" ? `Last statement read on ${dateOnly(last.at)}${last.detail ? `: ${last.detail}` : ""}` : `Last one came on ${dateOnly(last.at)}. ${INBOX_SAID[last.status] ?? "Couldn't be read"}${last.detail ? `: ${last.detail}` : ""}`;
  return (
    <Card id="inbox-panel" className="ibx" label={funds ? "Connect your funds by email" : "Connect your holdings by email"} testId="inbox-panel">
      {steps ? <>
        <h2 className="ibx-h">{funds ? "Connect your funds by email" : "Connect your holdings by email"} <small>set up once</small></h2>
        <ol className="ibx-steps">
          <Step n={1} name={funds ? "Pick a password" : "Save its password"} text={funds ? "Your statement comes as a locked PDF. Choose one password, and use the same one in step 2. We keep it encrypted. Forwarding NSDL or CDSL statements too? Choose your PAN in capital letters: theirs always open with it."
            : "NSDL and CDSL lock the statement with your PAN in capital letters. Type it here once. We keep it encrypted and use it only to open your statements."}>{password}{box.has_password && <Tag tint="green">Password saved</Tag>}</Step>
          <Step n={2} name={funds ? "Ask for your statement" : "Find your statement"} text={funds ? <>Pick <b>Detailed</b>, from your first investment, and type the same password. It goes to the email your funds know.</>
            : <>NSDL and CDSL email you one each month you trade, every six months otherwise. Search your mail for <b>Consolidated Account Statement</b>.</>}>
            {funds ? STATEMENT_PAGES.map((p) => <a key={p.name} className="btn quiet" href={p.url} target="_blank" rel="noreferrer">Open {p.name}</a>) : <span className="k-note">It comes to the email your demat account knows.</span>}</Step>
          <Step n={3} name="Forward that email to us" text={`This address is only yours. Your ${what} show here once the email is read.`}>
            {box.address ? <div className="ibx-line"><code className="k-address" data-testid="inbox-address">{box.address}</code><button type="button" className="btn" onClick={() => void go.copy(box.address)}>Copy</button></div>
              : <button type="button" className="btn" disabled={go.busy} onClick={() => void go.turnOn()}>Make my address</button>}</Step>
        </ol>
        <InboxCode box={box} />
        <SlimRow icon="swap" tint="green" dashed name="Want it to happen by itself?" testId="inbox-itself" actions={<>
          <button type="button" className="btn quiet" aria-expanded={mail === "gmail"} onClick={() => setMail(mail === "gmail" ? "" : "gmail")}>Gmail steps</button>
          <button type="button" className="btn quiet" aria-expanded={mail === "outlook"} onClick={() => setMail(mail === "outlook" ? "" : "outlook")}>Outlook steps</button></>}>Add one forwarding rule in your mail, and every new statement comes here on its own.</SlimRow>
        {mail && <div className="ibx-mail" data-testid="inbox-steps">{!box.address && <p className="k-note">Make your address in step 3 first.</p>}{mail === "gmail" ? <GmailSteps /> : <OutlookSteps />}</div>}
        <p className="k-note">The PDF is read once and thrown away. Only your {funds ? "funds and transactions" : "holdings and transactions"} are kept.</p>
      </> : <>
        <SlimRow icon="mail" tint={last && last.status !== "ok" ? "orange" : "green"} testId="inbox-on" name={<>Email is connected <Tag tint="green">On</Tag></>} actions={<>
          <button type="button" className="btn quiet" onClick={() => void go.copy(box.address).then((ok) => { if (!ok) setSteps(true); })}>Copy address</button>
          <button type="button" className="btn quiet" aria-expanded={change} onClick={() => setChange(!change)}>{box.has_password ? "Change password" : "Set the password"}</button>
          <button type="button" className="btn quiet" onClick={() => setSteps(true)}>See the steps</button>
          <button type="button" className="btn quiet" onClick={() => setAsking(true)}>Turn off</button></>}><span data-testid="inbox-last">{said}</span></SlimRow>
        <InboxCode box={box} />
        {change && <>{password}{box.has_password && <p className="k-note">A password is saved. It is never shown again. <button type="button" className="btn quiet sm" disabled={go.busy} onClick={() => void go.dropPassword()}>Remove it</button></p>}</>}
      </>}
      {asking && <InboxOff busy={go.busy} onClose={() => setAsking(false)} onYes={() => { void go.turnOff().then((ok) => { if (ok) setSteps(true); }); setAsking(false); }} />}
    </Card>);
}
