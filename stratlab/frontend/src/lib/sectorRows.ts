import type { Tile } from "./heatmap";
import { median } from "./vizMarks";

/* The Sectors page's rows (Release 241): a sector's companies, its middle company over each period, how many rose, its best and its last. */

export interface SectorRow { name: string; tiles: Tile[]; /** the middle company's change over PERIODS */ mid: (number | null)[]; /** companies with a change over the period, and those that rose */ with: number; rose: number;
  cap: number; first: Tile | null; last: Tile | null }

/** `p`: the period (a place in PERIODS). `least`: fewer companies than this make no row. `index`: its moves, taken off every figure. */
export function sectorRows(tiles: Tile[], o: { by: "sector" | "industry"; p: number; least: number; index?: (number | null)[] | null }): { rows: SectorRow[]; small: { name: string; n: number }[] } {
  const groups = new Map<string, Tile[]>();
  for (const t of tiles) { const k = (o.by === "industry" ? t.ind : t.sec) ?? "Other", g = groups.get(k); if (g) g.push(t); else groups.set(k, [t]); }
  const rows: SectorRow[] = [], small: { name: string; n: number }[] = [];
  for (const [name, of] of groups) {
    if (of.length < o.least) { small.push({ name, n: of.length }); continue; }
    const off = (i: number) => (o.index ? o.index[i] ?? null : 0);
    const mid = of[0].r.map((_, i) => { const m = median(of.map((t) => t.r[i])), x = off(i); return m == null || x == null ? null : m - x; });
    const moved = of.filter((t) => t.r[o.p] != null).sort((a, b) => b.r[o.p]! - a.r[o.p]!);
    rows.push({ name, tiles: of, mid, with: moved.length, rose: moved.filter((t) => t.r[o.p]! > 0).length, cap: of.reduce((n, t) => n + (t.cap ?? 0), 0), first: moved[0] ?? null, last: moved.length > 1 ? moved[moved.length - 1] : null });
  }
  return { rows, small: small.sort((a, b) => b.n - a.n || (a.name < b.name ? -1 : 1)) };
}

export type SectorOrder = "mid" | "last" | "rose" | "n" | "cap" | "name";
export function orderSectors(rows: SectorRow[], by: SectorOrder, p: number): SectorRow[] {
  const nil = (x: number | null, end: number) => (x == null ? end : x), name = (a: SectorRow, b: SectorRow) => a.name.localeCompare(b.name);
  const f: Record<SectorOrder, (a: SectorRow, b: SectorRow) => number> = {
    mid: (a, b) => nil(b.mid[p], -1e9) - nil(a.mid[p], -1e9), last: (a, b) => nil(a.mid[p], 1e9) - nil(b.mid[p], 1e9), rose: (a, b) => b.rose / (b.with || 1) - a.rose / (a.with || 1),
    n: (a, b) => b.tiles.length - a.tiles.length, cap: (a, b) => b.cap - a.cap, name };
  return [...rows].sort((a, b) => f[by](a, b) || name(a, b));
}
