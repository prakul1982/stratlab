/* The sums behind the shared line picture (components/viz/Lines): where each line's own words sit, and the days under it. Pure, with unit tests. */

export interface LabelAsk { id: string; ys: (number | null)[]; /** the words' width in pixels */ width: number }
export interface LabelSpot { id: string; x: number; y: number }

/** Where each line's words go: just over or under their own line, as far from the other lines and words as there is room, never outside the picture. The lines share one
 * width `w`; `keep` holds boxes already taken. A line with no place left sits out (its words stay in the picture's key). */
/** Whether a line runs through the words that stand from x0 to x1 between two heights, read along the line, not only at its days. */
export function runsThrough(rows: readonly (number | null)[][], w: number, x0: number, x1: number, top: number, bottom: number): boolean {
  return rows.some((ys) => {
    const n = ys.length - 1; if (n < 1) return false;
    for (let x = x0; x <= x1; x += 4) { const p = x / w * n, i = Math.min(n - 1, Math.floor(p)), a = ys[i], b = ys[i + 1]; if (a != null && b != null) { const y = a + (b - a) * (p - i); if (y > top && y < bottom) return true; } }
    return false;
  });
}
export function labelSpots(asks: LabelAsk[], w: number, h: number, keep: { x0: number; x1: number; y0: number; y1: number }[] = []): LabelSpot[] {
  const out: LabelSpot[] = [], taken = [...keep];
  const window = (ys: (number | null)[], x0: number, x1: number) => {
    const n = ys.length, a = Math.max(0, Math.floor(x0 / w * (n - 1))), b = Math.min(n - 1, Math.ceil(x1 / w * (n - 1)));
    const cut = ys.slice(a, b + 1).filter((v): v is number => v != null);
    return cut.length ? { top: Math.min(...cut), bottom: Math.max(...cut) } : null;
  };
  for (const ask of asks) {
    let best: LabelSpot | null = null, score = 0;
    const half = ask.width / 2;
    for (let c = half + 2; c <= w - half - 2; c += Math.max(6, w / 90)) {
      const own = window(ask.ys, c - half, c + half);
      if (!own) continue;
      for (const above of [true, false]) {
        const y = above ? own.top - 9 : own.bottom + 19, y0 = y - 12, y1 = y + 4;
        if (y0 < 0 || y1 > h) continue;
        if (taken.some((t) => c - half < t.x1 + 6 && c + half > t.x0 - 6 && y0 < t.y1 + 3 && y1 > t.y0 - 3)) continue;
        let room = 40;
        for (const o of asks) {
          if (o === ask) continue;
          const u = window(o.ys, c - half, c + half);
          if (u) room = Math.min(room, u.bottom < y0 ? y0 - u.bottom : u.top > y1 ? u.top - y1 : -1);
        }
        if (room < 2) continue;
        const s = 100 + room - (own.bottom - own.top) * 0.6 + (above ? 2 : 0);          // near its line, where the line is quiet
        if (s > score) { score = s; best = { id: ask.id, x: c, y }; }
      }
    }
    if (best) { out.push(best); taken.push({ x0: best.x - half, x1: best.x + half, y0: best.y - 12, y1: best.y + 4 }); }
  }
  return out;
}

/** The marks under a line of days: months ("Oct"), or years once it is longer than about two, as many as fit. A line of moments (candles) is marked at the first one of each
 * day, and one within a single day by the clock of `tz`. */
export function dayMarks(days: string[], w: number, wide?: number, tz?: string): { i: number; text: string }[] {
  const n = days.length;
  if (n < 2) return [];
  const span = (Date.parse(days[n - 1]) - Date.parse(days[0])) / 86400_000;
  const cut = span > 800 ? 4 : 7, gap = wide ?? (cut === 4 ? 56 : 84), all: { i: number; text: string }[] = [];
  if (days[0].length > 10 && span < 1) for (let i = 0; i < n; i++) all.push({ i, text: new Date(days[i]).toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit", timeZone: tz }) });
  else if (span < 45) { for (let i = 0; i < n; i++) if (!i || days[i].slice(0, 10) !== days[i - 1].slice(0, 10)) all.push({ i, text: new Date(`${days[i].slice(0, 10)}T00:00:00Z`).toLocaleString("en-GB", { day: "numeric", month: "short", timeZone: "UTC" }) }); }
  else for (let i = 1; i < n; i++) if (days[i].slice(0, cut) !== days[i - 1].slice(0, cut))
    all.push({ i, text: cut === 4 ? days[i].slice(0, 4) : new Date(`${days[i].slice(0, 10)}T00:00:00Z`).toLocaleString("en", { month: "short", timeZone: "UTC" }) + (span > 366 ? ` '${days[i].slice(2, 4)}` : "") });   // over a year a month's name comes round again: it says whose it is
  const every = Math.max(1, Math.ceil(all.length / Math.max(2, Math.floor(w / gap))));
  return all.filter((m, k) => { const x = m.i / (n - 1) * w; return k % every === 0 && x > 16 && x < w - 16; });
}
