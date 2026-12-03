import { useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../lib/api";
import { useApp } from "../lib/app";
import { confirmMatches } from "../lib/account";
import { LIMITS } from "../lib/plans";
import { forgetFamily, memberLabel, useFamily, type Family, type Member } from "../lib/member";
import { Badge, Card, CardHead, Field, FormActions, FormGrid, Notice } from "./kit";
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
  const changed = () => { forgetFamily(); reload(); };
  return (
    <Card id="family" label="Family">
      <CardHead title="Family" info="Keep a family member's holdings, mutual funds, net worth, money calendar and tax next to your own, each person's figures apart. Tax is always one person at a time, by PAN: it is never added up. Pick whose figures a page shows with the switcher at the top of it." />
      {limit <= 0 && (
        <Notice className="plan-note" label="Basic feature" actions={<Link className="btn sm" to="/plans">See plans</Link>}>
          <b><Lock />Family portfolios are on Basic and Pro.</b> Basic keeps {LIMITS.basic.family_members} family member, Pro keeps {LIMITS.pro.family_members}.
        </Notice>
      )}
      {failed && <p className="k-small k-muted">Couldn't read your family members. Try again in a moment.</p>}
      {family && family.members.length > 0 && (
        <ul className="k-list" aria-label="Family members">
          {family.members.map((m) => (
            <li key={m.id} className="k-line-row" data-testid="family-member">
              <span className="k-line-text">
                <b>{memberLabel(m)}</b>
                <span className="k-sub-line">{m.pan ? `PAN ${m.pan}` : "No PAN saved"}{m.consent?.date ? ` · permission recorded on ${fmtDate(m.consent.date, { tz: "Asia/Kolkata" })}` : ""}</span>
              </span>
              {m.locked && <Badge tone="warn">Not covered by your plan</Badge>}
              <MemberInbox member={m} />
              <button type="button" className="btn quiet danger sm" onClick={() => setAsking(m)}>Delete {m.name}…</button>
            </li>
          ))}
        </ul>
      )}
      {family && limit > 0 && (
        <div className="k-row">
          <button type="button" className="btn" disabled={full} onClick={() => setAdding(true)} data-testid="family-add">Add a family member</button>
          <span className="k-small k-muted">{family.members.length} of {limit} on your plan{full ? ". Delete one to add another." : "."}</span>
        </div>
      )}
      {adding && family && <AddMember family={family} onClose={() => setAdding(false)} onDone={() => { changed(); setAdding(false); notify("Family member added."); }} fail={fail} />}
      {asking && <RemoveMember member={asking} onClose={() => setAsking(null)} onDone={() => { changed(); setAsking(null); notify(`${asking.name} and their data are deleted.`); }} fail={fail} />}
    </Card>
  );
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
    <Modal title="Add a family member" onClose={onClose}>
      <FormGrid label="Add a family member" onSubmit={(e) => { e.preventDefault(); void submit(); }}>
        <Field label="Name" wide value={name} maxLength={60} onChange={(e) => setName(e.target.value)} autoComplete="off" />
        <Field label="Relation">{(id) => <select id={id} className="k-input" value={relation} onChange={(e) => setRelation(e.target.value)}>{family.relations.map((r) => <option key={r}>{r}</option>)}</select>}</Field>
        <Field label="PAN" optional wide value={pan} maxLength={10} onChange={(e) => setPan(e.target.value.toUpperCase())} placeholder="ABCDE1234F" autoComplete="off" spellCheck={false}
          hint="Kept sealed and shown masked. StratLab doesn't need it to track their investments." />
        <label className="k-row k-tight" data-testid="family-consent">
          <input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} />
          <span>{family.consent_text} <span className="k-muted">(recorded with today's date, {today})</span></span>
        </label>
        <FormActions>
          <button type="submit" className="btn" disabled={busy || !name.trim() || !consent}>{busy ? "Adding…" : "Add member"}</button>
          <button type="button" className="btn quiet" onClick={onClose}>Cancel</button>
        </FormActions>
      </FormGrid>
    </Modal>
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
function MemberInbox({ member }: { member: Member }) {
  const { fail, notify } = useApp();
  const [box, setBox] = useState<Inbox["inbox"] | null | undefined>(undefined);
  const [busy, setBusy] = useState(false);
  const open = async () => {
    setBusy(true);
    try {
      const r = box === undefined ? await api<Inbox>("/connect", { member: member.id }) : null;
      if (r) setBox(r.inbox);
      if (r && !r.inbox.address && r.inbox.ready) setBox((await api<Inbox>("/connect/inbox", { method: "POST", member: member.id })).inbox);
    } catch (e) { fail(e); } finally { setBusy(false); }
  };
  const copy = async () => { try { await navigator.clipboard.writeText(box?.address ?? ""); notify("Address copied."); } catch { notify("Select the address and copy it."); } };
  if (member.locked) return null;
  if (!box) return <button type="button" className="btn quiet sm" disabled={busy} onClick={() => void open()}>{busy ? "Opening…" : `${member.name}'s statement inbox`}</button>;
  if (!box.ready) return <span className="k-small k-muted">The statement inbox isn't set up yet.</span>;
  return (
    <span className="k-row k-tight">
      <code className="k-small" data-testid="member-inbox-address">{box.address}</code>
      <button type="button" className="btn quiet sm" onClick={() => void copy()}>Copy</button>
    </span>
  );
}
