import { createContext, useContext, useLayoutEffect, useState, type ReactNode } from "react";
import { setMemberScope } from "../lib/api";
import { effectiveMember, keepMember, memberLabel, storedMember, useFamily } from "../lib/member";

const Active = createContext("me");
/** One person's figures are on the page, not the family's total: what is kept per person (a fund's cost and timing, dividends due, the statement inbox) is
 * read only then. The total showed "couldn't be loaded" with a "Try again" that could never work. */
export function useOnePerson(): boolean { return useContext(Active) !== "family"; }
/** Whose figures the page is showing: "me", a member's id or "family". What is set for the account owner alone (the calendar feed, reminders) hides for others. */
export function useActiveMember(): string { return useContext(Active); }

/* feat111: the member switcher at the top of a page that keeps one person's figures (holdings, funds, net worth, money calendar, tax).
 * "Me" is the account's own and the default; "Whole family" is offered only where adding up makes sense (`family`), and is read-only.
 * The page below is drawn again for the person picked, so it reads that person's figures from its first call. A Free account, or one
 * with no members, sees no switcher at all. */
export function MemberScope({ family: sum = false, children }: { family?: boolean; children: ReactNode }) {
  const { family } = useFamily();
  const [stored, setStored] = useState(storedMember);
  const waiting = stored !== "me" && !family;               // a saved choice of someone else waits for the member list before any figure is read
  const now = effectiveMember(stored, family, sum);
  setMemberScope(waiting ? "me" : now);                      // before the page below draws, so its first call carries the right person
  useLayoutEffect(() => () => setMemberScope("me"), []);
  const members = family?.members.filter((m) => !m.locked) ?? [];
  const pick = (id: string) => { keepMember(id); setStored(id); };
  return (
    <>
      {members.length > 0 && (
        <div className="k-row k-member-switch" data-testid="member-switch">
          <label className="k-small" htmlFor="member-pick"><b>Showing</b></label>
          <select id="member-pick" className="k-input sm" value={now} aria-label="Whose figures" onChange={(e) => pick(e.target.value)}>
            <option value="me">Me</option>
            {members.map((m) => <option key={m.id} value={m.id}>{memberLabel(m)}</option>)}
            {sum && <option value="family">Whole family</option>}
          </select>
          {now === "family" && <span className="k-small k-muted">A read-only total of you and your family members. Pick one person to change anything or to see their costs, timing and dividends.</span>}
          {now !== "me" && now !== "family" && <span className="k-small k-muted">These are {members.find((m) => m.id === now)?.name}'s own figures, kept apart from yours.</span>}
        </div>
      )}
      {waiting ? null : <Active.Provider value={now}><div key={now} className="k-member-body">{children}</div></Active.Provider>}
    </>
  );
}
