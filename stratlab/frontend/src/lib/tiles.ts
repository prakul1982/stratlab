import { useEffect, useState } from "react";
import { api } from "./api";
import type { HeatView, Tile } from "./heatmap";

/* Every company of a group with its moves over six periods, as the Heatmap reads them (GET /invest/heatmap, on every plan): the source of the
 * pictures that draw one mark a company (Release 241: Breadth, Sector rotation, Invest home). Kept two minutes, so going from one of these
 * pages to the next doesn't read it again; the server keeps the answer too. */

const KEEP_MS = 120_000, MOST = 6;
const kept = new Map<string, { at: number; v: Promise<HeatView> }>();

export function readTiles(market: "IN" | "US", universe: string): Promise<HeatView> {
  const key = `${market}:${universe}`, had = kept.get(key);
  if (had && Date.now() - had.at < KEEP_MS) return had.v;
  const v = api<HeatView>(`/invest/heatmap?market=${market}${universe ? `&universe=${universe}` : ""}`);
  kept.delete(key);
  kept.set(key, { at: Date.now(), v });
  if (kept.size > MOST) kept.delete(kept.keys().next().value!);
  v.catch(() => { if (kept.get(key)?.v === v) kept.delete(key); });
  return v;
}

/** The group's tiles: null while they are read, "error" when they couldn't be (the page then draws what it has without them). */
export function useTiles(market: "IN" | "US", universe: string, /** one more asks again after a read that failed */ tries = 0): HeatView | null | "error" {
  const [got, setGot] = useState<{ key: string; v: HeatView | "error" } | null>(null);
  const key = `${market}:${universe}`;
  useEffect(() => {
    let on = true;
    if (tries) setGot(null);
    readTiles(market, universe).then((v) => { if (on) setGot({ key, v }); }).catch(() => { if (on) setGot({ key, v: "error" }); });
    return () => { on = false; };
  }, [key, tries]); // eslint-disable-line react-hooks/exhaustive-deps
  return got?.key === key ? got.v : null;
}

export const tileSector = (t: Pick<Tile, "sec">): string => t.sec ?? "Other";
export const sectorsOf = (tiles: Tile[]): string[] => [...new Set(tiles.map(tileSector))].sort();
