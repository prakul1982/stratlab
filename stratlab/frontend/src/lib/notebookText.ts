import type { Experiment, Group, Instrument, Notebook, Strategy } from "./types";

/* Words on the notebook page that depend on what is being run. */

/** "45 s" or "1 min 05 s": how long a run has taken so far. */
export const runTime = (s: number) => (s < 60 ? `${s} s` : `${Math.floor(s / 60)} min ${String(s % 60).padStart(2, "0")} s`);

/** What a run will take, said honestly (R11C-018): one instrument takes seconds; a group's first run reads every member's
 * prices first, so it can take a minute or two, and the runs after it take seconds. While a long run goes, it says so. */
export function runCopy(members: number, running: boolean, elapsed: number): string {
  if (!members) return running && elapsed >= 20 ? "Still running: longer periods and intraday candles take longer." : "Takes a few seconds.";
  if (running && elapsed >= 20) return `Still running: reading the prices of ${members} instruments. A group's first run can take a minute or two.`;
  return `A group of ${members}: the first run reads every one's prices and can take a minute or two; runs after that take a few seconds.`;
}

/** An experiment's trade count in its row: closed trades, and the one still open at the end beside it, so "0 trades" never
 * sits next to a +5.4% that the open trade made (DP1-010). */
export function tradesCount(n: number, open: number): string {
  const closed = `${n} ${open ? "closed " : ""}trade${n === 1 ? "" : "s"}`;
  return open ? `${closed}, ${open} still open` : closed;
}

/** What a notebook tests: its rules and what it runs them on, as one edit of the notebook. */
export type Setup = { strategy: Strategy; group?: Group | null; instrument?: Instrument | null; instrumentId?: string | null };

const onInstrument = (i: Instrument | null): Pick<Setup, "instrument" | "instrumentId"> =>
  ({ instrument: i, instrumentId: i ? (i.market === "CSV" ? `CSV:${i.symbol}` : i.id ?? null) : null });

/** The notebook's rules and market now, to put back later. */
export function setupOf(nb: Notebook): Setup {
  return nb.group?.members?.length ? { strategy: nb.strategy, group: nb.group } : { strategy: nb.strategy, group: null, ...onInstrument(nb.instrument) };
}

/** A run's own rules and market, as an edit of its notebook: "Use these rules again", and what a button on an older run acts on. The strategy
 * keeps the notebook's own name for it, so a name the person typed stays theirs and a name it was given follows the rules. */
export function setupOfRun(e: Experiment, nb: Notebook): Setup {
  const strategy = { ...e.strategy, name: nb.strategy.name };
  if (!e.group) return { strategy, group: null, ...onInstrument(e.instrument) };
  const id = String(e.instrument.id ?? "").replace(/^GROUP:/, "") || "custom";
  const kept = nb.group?.id === id && id !== "custom" ? nb.group.members : null;      // a ready-made list keeps the members it was picked with
  return { strategy, group: { id, name: e.group.name, market: e.instrument.market ?? "IN", maxOpen: e.group.max_open,
    members: kept ?? e.group.members.map((m) => ({ id: m.id, symbol: m.symbol })) } };
}
