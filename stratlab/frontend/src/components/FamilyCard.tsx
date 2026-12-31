import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api } from "../lib/api";
import { useApp } from "../lib/app";
import { confirmMatches } from "../lib/account";
import { limitLine, planIdOf } from "../lib/lockText";
import { LIMITS } from "../lib/plans";
import { keepMember, useFamily, type Family, type Member } from "../lib/member";
import { Card, CardHead, Field, FormActions, FormGrid, Notice, TitleNote } from "./kit";
import { Tag } from "./kit/blocks";
import { FactLines, SetBox, SetBoxes } from "./SetBox";
import { Lock } from "./Icons";
import { Modal } from "./ui";
import { fmtDate } from "../lib/format";

/* Settings → Family (feat111): the people whose investments this account keeps beside its own. A member is a name, a relation, a PAN
 * (optional, shown masked) and the account owner's consent, with its date. Basic keeps 1, Pro 4. Each member's holdings, funds, net
 * worth, money calendar and tax are their own (a switcher on those pages); deleting a member deletes all of it, after their name is typed.
 * Downloaded only when Settings opens this section. */
export function FamilyCard() {
  const { me, fail, notify } = useApp();
  const { family, failed, reload } = useFamily();
  const [asking, setAsking] = useState<Member | null>(null);
  const [adding, setAdding] = useState(false);
  const limit = family?.limit ?? me?.plan_info?.family_members ?? 0;
  const full = !!family && family.members.length >= limit;
  return (
    <Card id="family" label="Family">
      <CardHead title={<>Your family {family && limit > 0 && <TitleNote>{full ? limitLine(planIdOf(me?.plan), "family_members", `${family.members.length} of ${limit} on your plan. Delete one to add another`, "family members").text : `${family.members.length} of ${limit} on your plan`}</TitleNote>}</>} info="Keep a family member's holdings, mutual funds, net worth, money calendar and tax next to your own, each person's figures apart. Tax is always one person at a time, by PAN: it is never added up. Pick whose figures a page shows with the switcher at the top of it."
        actions={family && limit > 0 ? <button type="button" className="btn" disabled={full} aria-expanded={adding} onClick={() => setAdding(!adding)} data-testid="family-add">Add a family member</button> : undefined} />
      {limit <= 0 && (
        <Notice className="plan-note" label="Basic feature" actions={<Link className="btn sm" to="/plans">See plans</Link>}>
          <b><Lock />Family portfolios are on Basic and Pro.</b> Basic keeps {LIMITS.basic.family_members} family member, Pro keeps {LIMITS.pro.family_members}.
        </Notice>
      )}
      {failed && <p className="k-small k-muted">Couldn't read your family members. Try again in a moment.</p>}
      {adding && family && <AddMember family={family} onClose={() => setAdding(false)} onDone={() => { reload(); setAdding(false); notify("Family member added."); }} fail={fail} />}
      {family && (limit > 0 || family.members.length > 0) && (
        <SetBoxes n={family.members.length ? 2 : 1} label="Family members">
          <You />
          {family.members.map((m) => <MemberBox key={m.id} member={m} onDelete={() => setAsking(m)} />)}
        </SetBoxes>
      )}
      <p className="k-small k-muted k-hint-line">Each person's holdings, funds, net worth, money dates and tax stay apart. Tax is always one person at a time and never added up.</p>
      {asking && <RemoveMember member={asking} onClose={() => setAsking(null)} onDone={() => { reload(); setAsking(null); notify(`${asking.name} and their data are deleted.`); }} fail={fail} />}
    </Card>
  );
}

/** Opens My Holdings on one person's figures: the page's own switcher then says whose they are. */
function useOpenAs() { const nav = useNavigate(); return (id: string) => { keepMember(id); nav("/holdings"); }; }

/** The account's own box: what it holds and whether its statement inbox is on. */
function You() {
  const open = useOpenAs();
  const [got, setGot] = useState<{ stocks?: number; funds?: number; inbox?: string }>({});
  useEffect(() => {
    let live = true;
    const read = <T,>(path: string, pick: (x: T) => Partial<typeof got>) => void api<T>(path).then((x) => { if (live) setGot((g) => ({ ...g, ...pick(x) })); }).catch(() => undefined);
    read<{ totals?: { count?: number } }>("/holdings", (x) => ({ stocks: x.totals?.count }));
    read<{ total?: { schemes?: number } }>("/money/mutual-funds", (x) => ({ funds: x.total?.schemes ?? 0 }));
    read<Inbox>("/connect", (x) => ({ inbox: !x.inbox.ready ? "Not set up yet" : x.inbox.address ? "On" : "Off" }));
    return () => { live = false; };
  }, []);
  const n = (x: number | undefined) => (x == null ? "–" : x.toLocaleString("en-IN"));
  return (
    <SetBox icon="person" tint="blue" name="You" line="Your own account" testId="family-you">
      <FactLines label="You" facts={[["Stocks", n(got.stocks)], ["Mutual fund schemes", n(got.funds)], ["Statement inbox", got.inbox ? <Link to="/settings#inbox">{got.inbox}</Link> : "–"]]} />
      <button type="button" className="btn quiet" onClick={() => open("me")}>Open my figures</button>
    </SetBox>);
}

function MemberBox({ member: m, onDelete }: { member: Member; onDelete: () => void }) {
  const open = useOpenAs(), box = useMemberInbox(m);
  return (
    <SetBox icon="person" tint="purple" name={m.name} line={m.relation} testId="family-member" tag={m.locked ? <Tag tint="orange">Not covered by your plan</Tag> : undefined}>
      <FactLines label={m.name} facts={[["PAN", m.pan ?? "No PAN saved"], !!m.consent?.date && ["Permission recorded", fmtDate(m.consent.date, { tz: "Asia/Kolkata" })],
        !m.locked && ["Statement inbox", box.address ? <code className="k-small" data-testid="member-inbox-address">{box.address}</code> : box.missing ? "Not set up on this site yet" : "Not set up"]]} />
      <div className="set-btns">
        {!m.locked && <button type="button" className="btn quiet" onClick={() => open(m.id)} aria-label={`Open ${m.name}'s figures`}>Open their figures</button>}
        {!m.locked && (box.address ? <button type="button" className="btn quiet" aria-label={`Copy ${m.name}'s inbox address`} onClick={() => void box.copy()}>Copy address</button>
          : <button type="button" className="btn quiet" disabled={box.busy || box.missing} aria-label={`${m.name}'s statement inbox`} onClick={() => void box.open()}>{box.busy ? "Opening…" : "Statement inbox"}</button>)}
        <button type="button" className="btn quiet danger" aria-label={`Delete ${m.name}…`} onClick={onDelete}>Delete</button>
      </div>
    </SetBox>);
}

function AddMember({ family, onClose, onDone, fail }: { family: Family; onClose: () => void; onDone: () => void; fail: (e: unknown) => void }) {
  const [name, setName] = useState("");
  const [relation, setRelation] = useState(family.relations[0] ?? "Spouse");
  const [pan, setPan] = useState("");
  const [consent, setConsent] = useState(false);
  const [busy, setBusy] = useState(false);
  const today = fmtDate(new Date().toISOString(), { tz: "Asia/Kolkata" });
  const submit = async () => {
    if (!name.trim() || !consent) return;
    setBusy(true);
    try { await api("/family/members", { method: "POST", body: { name: name.trim(), relation, pan: pan.trim() || null, consent } }); onDone(); }
    catch (e) { fail(e); } finally { setBusy(false); }
  };
  return (
    <SetBox name="Add a family member" on testId="family-form">
      <form className="fam-form" aria-label="Add a family member" onSubmit={(e) => { e.preventDefault(); void submit(); }}>
        <div className="fam-line">
          <Field label="Name" value={name} maxLength={60} onChange={(e) => setName(e.target.value)} placeholder="Their name" autoComplete="off" />
          <Field label="Relation">{(id) => <select id={id} className="k-input" value={relation} onChange={(e) => setRelation(e.target.value)}>{family.relations.map((r) => <option key={r}>{r}</option>)}</select>}</Field>
          <Field label="PAN" optional value={pan} maxLength={10} onChange={(e) => setPan(e.target.value.toUpperCase())} placeholder="ABCDE1234F" autoComplete="off" spellCheck={false}
            info="Kept sealed and shown masked. StratLab doesn't need it to track their investments." />
          <button type="submit" className="btn" disabled={busy || !name.trim() || !consent}>{busy ? "Adding…" : "Add member"}</button>
          <button type="button" className="btn quiet" onClick={onClose}>Cancel</button>
        </div>
        <label className="k-row k-tight fam-consent" data-testid="family-consent">
          <input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} />
          <span>{family.consent_text} <span className="k-muted">(recorded with today's date, {today})</span></span>
        </label>
      </form>
    </SetBox>
  );
}

function RemoveMember({ member, onClose, onDone, fail }: { member: Member; onClose: () => void; onDone: () => void; fail: (e: unknown) => void }) {
  const [typed, setTyped] = useState("");
  const [busy, setBusy] = useState(false);
  const ok = confirmMatches(typed, member.name);
  const go = async () => {
    if (!ok) return;
    setBusy(true);
    try { await api(`/family/members/${member.id}/delete`, { method: "POST", body: { name: typed } }); onDone(); } catch (e) { fail(e); } finally { setBusy(false); }
  };
  return (
    <Modal title={`Delete ${member.name} and their data?`} onClose={onClose}>
      <div className="k-stack">
        <p className="k-small k-muted">Their holdings, mutual funds, net worth, money calendar, tax figures and statement inbox are removed, with no way back. Your own data is not touched.</p>
        <FormGrid label="Delete a family member" onSubmit={(e) => { e.preventDefault(); void go(); }}>
          <Field label="Type their name to confirm" wide value={typed} onChange={(e) => setTyped(e.target.value)} placeholder={member.name} autoComplete="off" spellCheck={false} />
          <FormActions>
            <button type="submit" className="btn danger" disabled={!ok || busy}>{busy ? "Deleting…" : `Delete ${member.name}`}</button>
            <button type="button" className="btn quiet" onClick={onClose}>Cancel</button>
          </FormActions>
        </FormGrid>
      </div>
    </Modal>
  );
}

type Inbox = { inbox: { ready: boolean; address: string | null } };
/** A member's own statement-inbox address: forward their CAS mail here and it is read into their figures, not yours. */
function useMemberInbox(member: Member) {
  const { fail, notify } = useApp();
  const [box, setBox] = useState<Inbox["inbox"] | null>(null);
  const [busy, setBusy] = useState(false);
  // whether they have one already is read with the box; asking for it never makes one
  useEffect(() => { let live = true; if (!member.locked) api<Inbox>("/connect", { member: member.id }).then((r) => { if (live) setBox(r.inbox); }).catch(() => undefined); return () => { live = false; }; }, [member.id, member.locked]);
  const open = async () => {
    setBusy(true);
    try {
      const r = await api<Inbox>("/connect", { member: member.id });
      setBox(r.inbox);
      if (!r.inbox.address && r.inbox.ready) setBox((await api<Inbox>("/connect/inbox", { method: "POST", member: member.id })).inbox);
    } catch (e) { fail(e); } finally { setBusy(false); }
  };
  const copy = async () => { try { await navigator.clipboard.writeText(box?.address ?? ""); notify("Address copied."); } catch { notify("Select the address and copy it."); } };
  return { address: box?.address ?? null, missing: !!box && !box.ready, busy, open, copy };
}
