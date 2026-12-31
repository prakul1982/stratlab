/* Saves that carry a whole list or a whole settings object. Two sent at once can arrive the other way round, and the older one, landing last, undoes the newer: a company
 * taken off the watchlist came back (31 Dec). So they go out one after another, the screen changes at once, and a refused one goes back to what the server last took.
 * No React, no request of its own; checked in unit/saves.test.mjs. */

export interface Turns {
  /** Asks once every ask before it is answered, taken or refused. */
  send: <T>(ask: () => Promise<T>) => Promise<T>;
  /** Asks not yet answered. An answer that comes while one is due is older than what is on the screen. */
  due: () => number;
  /** How many were ever made: a read that began before one of them is older than it. */
  made: () => number;
}
export function turns(): Turns {
  let last: Promise<unknown> = Promise.resolve(), due = 0, made = 0;
  return {
    send: (ask) => {
      due++; made++;
      const turn = last.then(ask).finally(() => { due--; });
      last = turn.catch(() => undefined);
      return turn;
    },
    due: () => due, made: () => made,
  };
}

export interface Keeper<T> {
  /** What is on the screen; null before it was read. */
  now: () => T | null;
  /** What the server has. Left alone while a save is on its way (that one is newer), unless nothing was read yet. */
  read: (v: T) => void;
  /** Changes it on the screen at once and saves it whole, in turn. Every change is made on the last one, saved or not. False: nothing to change. A refused save is thrown. */
  set: (change: (cur: T) => T) => Promise<boolean>;
}
/** `put` saves it whole and may answer with what was kept; `show` draws it. `line`: other saves of the same thing, which wait for each other. */
export function keeper<T>({ put, show, line = turns() }: { put: (v: T) => Promise<T | void>; show: (v: T | null) => void; line?: Turns }): Keeper<T> {
  let now: T | null = null, kept: T | null = null;
  const draw = (v: T | null) => { if (v !== now) { now = v; show(v); } };
  return {
    now: () => now,
    read: (v) => { if (now !== null && line.due()) return; kept = v; draw(v); },
    set: async (change) => {
      if (now === null) return false;
      const next = change(now);
      if (next === now) return false;
      draw(next);
      try {
        kept = (await line.send(() => put(next))) ?? next;
        if (now === next) draw(kept);
      } catch (e) {
        // a later change is made on this one and carries it: only the newest goes back
        if (now === next) draw(kept);
        throw e;
      }
      return true;
    },
  };
}
