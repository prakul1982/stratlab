import { useCallback, useEffect, useState } from "react";
import { api } from "./api";
import { turns } from "./saves";

/* follow211: the companies a person follows by email (backend app/follow_mail.py). One answer kept for the page: the button on a company and
 * the list in Settings read and change the same copy. */

export type FollowPlan = "free" | "basic" | "pro";
export type FollowItem = { region: "IN" | "US"; symbol: string; name: string; since: string | null; mailed: boolean };
export type Follows = { items: FollowItem[]; used: number; limit: number; paused: boolean; last: string | null; email: string | null;
  available: boolean; limits: Record<FollowPlan, number> };

/** What a follow mails, as the sheet says it before anyone confirms (follow_mail.py's five kinds). */
export const FOLLOW_KINDS: [string, string][] = [
  ["Results", "the quarter as filed, against the same quarter a year before"],
  ["Dividends and corporate actions", "bonus, split, buyback, rights, with their dates"],
  ["Holdings", "promoters' trades, large-holder disclosures and the promoter share each quarter"],
  ["Credit ratings", "each rating action it files"],
  ["Its analysis", "a target of its management met or missed, or promoters' shares newly pledged or released"],
];
export const FOLLOW_KINDS_US: [string, string][] = [
  ["Results", "the quarter as filed, against the same quarter a year before"],
  ["Dividends and splits", "with their dates"],
  ["Holdings", "Schedule 13D and 13G filings by holders above 5%"],
  ["Its analysis", "a target of its management met or missed"],
];
export const FOLLOW_OFTEN = "One email a morning at most, with every company you follow in it. A morning with nothing new sends nothing.";

export function followLimitLine(l: Record<FollowPlan, number>): string {
  return `Free follows ${l.free} companies, Basic ${l.basic}, Pro ${l.pro}.`;
}

export const isFollowed = (f: Follows | null, region: string, symbol: string): FollowItem | undefined =>
  f?.items.find((i) => i.region === region && i.symbol === symbol);

let kept: Follows | null = null;
const listeners = new Set<(f: Follows | null) => void>();
const put = (f: Follows) => { kept = f; listeners.forEach((l) => l(f)); return f; };
/** Each change answers with the whole list: they go one after another, and only the newest one's answer is shown (lib/saves.ts). */
const line = turns();
const answer = async (ask: () => Promise<Follows>) => { const f = await line.send(ask); return line.due() ? f : put(f); };

export function useFollows() {
  const [follows, setFollows] = useState<Follows | null>(kept);
  const [failed, setFailed] = useState(false);
  const load = useCallback(async () => {
    setFailed(false);
    try { const f = await api<Follows>("/me/follows"); if (Array.isArray(f?.items) && !line.due()) put(f); } catch { setFailed(true); }
  }, []);
  useEffect(() => {
    listeners.add(setFollows);
    void load();
    return () => { listeners.delete(setFollows); };
  }, [load]);
  return {
    follows, failed, load,
    follow: async (region: string, symbol: string) => answer(() => api<Follows>("/me/follows", { method: "POST", body: { region, symbol } })),
    unfollow: async (region: string, symbol: string) => answer(() => api<Follows>(`/me/follows/${region}/${encodeURIComponent(symbol)}`, { method: "DELETE" })),
    pause: async (paused: boolean) => answer(() => api<Follows>("/me/follows", { method: "PUT", body: { paused } })),
  };
}
