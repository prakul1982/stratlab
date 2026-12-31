/* feat111: family portfolios on the client. Which person a page shows (kept on this device), the members of the account, and the words.
 * Loaded only by the pages that use it (the member switcher and Settings → Family), never by the landing page. */
import { useEffect, useState } from "react";
import { api } from "./api";

export const MEMBER_KEY = "stratlab.member.v1";
export type Member = { id: string; name: string; relation: string; pan: string | null; consent: { given: boolean; date: string; text: string } | null; created_at: string; locked: boolean };
export type Family = { members: Member[]; limit: number; consent_text: string; relations: string[] };

export function storedMember(): string {
  try { return localStorage.getItem(MEMBER_KEY) || "me"; } catch { return "me"; }
}
export function keepMember(id: string) {
  try { id === "me" ? localStorage.removeItem(MEMBER_KEY) : localStorage.setItem(MEMBER_KEY, id); } catch { /* storage off: the choice lasts until the page closes */ }
}

/** Which of "me", a member's id or "family" a page shows, given the members it can reach and whether it may add everyone up. */
export function effectiveMember(stored: string, family: Pick<Family, "members"> | null, allowFamily: boolean): string {
  if (stored === "me" || !family) return "me";
  if (stored === "family") return allowFamily && family.members.some((m) => !m.locked) ? "family" : "me";
  return family.members.some((m) => m.id === stored && !m.locked) ? stored : "me";
}

/** "Asha (Spouse)" for a switcher's option. */
export function memberLabel(m: Pick<Member, "name" | "relation">): string { return `${m.name} (${m.relation})`; }

let cache: { at: number; got: Promise<Family> } | null = null;
/** The account's family, read once and shared for a few seconds between the pages that ask. */
export function loadFamily(fresh = false): Promise<Family> {
  if (!fresh && cache && Date.now() - cache.at < 15_000) return cache.got;
  const got = api<Family>("/family");
  cache = { at: Date.now(), got };
  got.catch(() => { if (cache?.got === got) cache = null; });
  return got;
}
/** Read again after a member is added or deleted, by every part of the page that shows the family (the tile's "1 of 4 added" stayed after a delete). */
const seers = new Set<() => void>();
export function forgetFamily() { cache = null; seers.forEach((again) => again()); }

export function useFamily(): { family: Family | null; failed: boolean; reload: () => void } {
  const [family, setFamily] = useState<Family | null>(null);
  const [failed, setFailed] = useState(false);
  const [n, setN] = useState(0);
  useEffect(() => {
    let live = true;
    loadFamily().then((f) => { if (live) { setFamily(f); setFailed(false); } }).catch(() => { if (live) setFailed(true); });
    return () => { live = false; };
  }, [n]);
  useEffect(() => { const again = () => setN((x) => x + 1); seers.add(again); return () => { seers.delete(again); }; }, []);
  return { family, failed, reload: forgetFamily };
}
