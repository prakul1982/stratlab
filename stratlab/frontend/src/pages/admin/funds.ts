/* Admin → Data → Fund houses (admin209): GET /admin/funds as the panel's rows. No React here, so the unit tests read it. */
import { monthLong } from "../../lib/format";

export type FundsStatus = {
  schemes: { running?: boolean; report?: string | null; funds_in_table?: number; schemes_in_list?: number; perf_error?: string | null; master_error?: string | null };
  portfolios: { running: boolean; sources: Record<string, { name: string; page: string; months: string[]; schemes: Record<string, number>; skipped: Record<string, [string, string][]>;
    try?: number; ok?: number; error?: string | null }> };
};
export type HouseRow = { id: string; name: string; page: string; months: { month: string; funds: number; unused: number }[]; looked: string | null; error: string | null;
  state: "ok" | "warn" | "bad"; word: string };
export type UnusedSheet = { house: string; month: string; sheet: string; why: string };

/** A house's error in words: the program's own names left out, a site's refusal said as one, a month's date as a month. */
export function plainFundError(text: string): string {
  return text.split("; ").map((part) => {
    const m = /^(\d{4}-\d{2})-\d{2}: (.*)$/s.exec(part);
    const raw = (m ? m[2] : part).replace(/^[A-Za-z_.]*(?:Error|Exception|Timeout)\b:?\s*/, "").trim();
    const code = /\b([45]\d\d) [A-Z]/.exec(raw)?.[1];
    const said = code ? `the house's site answered with an error (${code})` : /Timeout|ConnectError|ReadError|timed out/i.test(part) ? "the house's site didn't answer"
      : raw || "the file couldn't be read";
    return m ? `${monthLong(m[1])}: ${said}` : /^https?:/i.test(said) ? said : `${said[0].toUpperCase()}${said.slice(1)}`;
  }).join("; ");
}

const RANK = { bad: 0, warn: 1, ok: 2 };

/** One row a house, those with a problem first: its months newest first, and its light: an error with nothing kept is a Problem, one with
 * months kept a Check (the kept months are still shown), no month yet a Check. */
export function houseRows(v: FundsStatus): HouseRow[] {
  return Object.entries(v.portfolios.sources).map(([id, s]): HouseRow => {
    const months = [...s.months].sort().reverse().map((m) => ({ month: m, funds: s.schemes[m] ?? 0, unused: (s.skipped[m] ?? []).length }));
    const state = s.error ? (months.length ? "warn" : "bad") : months.length ? "ok" : "warn";
    return { id, name: s.name, page: s.page, months, looked: s.try ? new Date(s.try * 1000).toISOString() : null, error: s.error ? plainFundError(s.error) : null, state,
      word: state === "ok" ? "OK" : s.error ? (state === "bad" ? "Problem" : "Check") : "Not read yet" };
  }).sort((a, b) => RANK[a.state] - RANK[b.state] || a.name.localeCompare(b.name));
}

/** Every sheet left out of the months kept, newest month first, with why. */
export function unusedSheets(v: FundsStatus): UnusedSheet[] {
  return Object.values(v.portfolios.sources).flatMap((s) => Object.entries(s.skipped).flatMap(([month, xs]) => xs.map(([sheet, why]) => ({ house: s.name, month, sheet, why }))))
    .sort((a, b) => b.month.localeCompare(a.month) || a.house.localeCompare(b.house));
}
