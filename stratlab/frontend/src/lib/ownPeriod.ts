import { groupFor } from "./breadthPick";
import { useEffect, useMemo, useState } from "react";
import { api } from "./api";
import type { HeatView } from "./heatmap";
import { ownDates } from "./periods";
import { useTiles } from "./tiles";

export * from "./periods";

/* The moves over a period the reader typed (lib/periods.ts), read from the server and set beside the six fixed ones of each company. */

export type OwnMoves = { from: string; to: string; stocks: Record<string, number>; index: Record<string, number> };
const kept = new Map<string, Promise<OwnMoves>>();
function readMoves(market: string, from: string, to: string): Promise<OwnMoves> {
  const key = `${market}:${from}:${to}`, had = kept.get(key);
  if (had) return had;
  const v = api<OwnMoves>(`/invest/moves?market=${market}&start=${from}&end=${to}`);
  if (kept.size > 11) kept.delete(kept.keys().next().value!);
  kept.set(key, v);
  v.catch(() => kept.delete(key));
  return v;
}

/** The moves over the reader's own dates: null when the period is a fixed one or they are still read (`wait`), with the reason in words when they can't be had. */
export function useOwnMoves(market: "IN" | "US", p: string): { moves: OwnMoves | null; wait: boolean; why: string | null } {
  const d = ownDates(p), key = d ? `${market}:${d.from}:${d.to}` : "";
  const [got, setGot] = useState<{ key: string; moves: OwnMoves | null; why: string | null } | null>(null);
  useEffect(() => {
    if (!d) return;
    let on = true;
    readMoves(market, d.from, d.to).then((moves) => { if (on) setGot({ key, moves, why: null }); }).catch((e) => { if (on) setGot({ key, moves: null, why: (e as Error).message || "The moves over those days couldn't be read just now." }); });
    return () => { on = false; };
  }, [key]); // eslint-disable-line react-hooks/exhaustive-deps
  const mine = d && got?.key === key ? got : null;
  return { moves: mine?.moves ?? null, wait: !!d && !mine, why: mine?.why ?? null };
}

/** A group's tiles with the reader's own period in the seventh place of each row and of the index, when `p` is one. While its moves are read the tiles are
 * null, as while they are read themselves; `why`: those days can't be had, in words (the rows then have no move over them). */
export function useTilesOver(market: "IN" | "US", universe: string, p: string, tries = 0): { heat: HeatView | null | "error"; why: string | null } {
  const got = useTiles(market, groupFor(market, universe), tries), { moves, wait, why } = useOwnMoves(market, p), own = !!ownDates(p);
  const heat = useMemo(() => {
    if (!got || got === "error" || !own) return got;
    if (wait) return null;
    return { ...got, tiles: got.tiles.map((t) => ({ ...t, r: [...t.r, moves?.stocks[t.s] ?? null] })), index: { ...got.index, r: got.index.r && [...got.index.r, moves?.index[got.universe ?? ""] ?? null] } };
  }, [got, own, wait, moves]);
  return { heat, why };
}
