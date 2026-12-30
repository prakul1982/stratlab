/* The Invest home's days ahead, a line a day (Release 241): the market's events by name, then how many results, calls, IPOs and ex-dates fall on it. Each source is
 * an answer another page of the site reads (the results, corporate actions, calls, IPO and events calendars); one that can't be read is left out. */

export type PartKind = "result" | "call" | "ipo" | "dividend";
export interface DayPart { kind: PartKind; text: string; /** the names behind a count */ names: string; to: string }
export interface DayLine { date: string; /** the market's own events; `title`: the full words when they are shortened */ events: { text: string; title?: string }[]; parts: DayPart[] }
export interface DaySources {
  events?: { date: string; title: string }[];
  results?: { date: string; symbol: string }[];
  calls?: { date: string; symbol: string }[];
  ipos?: { id: string; name: string; open?: string | null; close?: string | null; listing?: string | null }[];
  actions?: { ex_date?: string | null; symbol: string; kind: string }[];
}

const KIND: Record<string, string> = { dividend: "dividend", bonus: "bonus", split: "split", buyback: "buyback", rights: "rights issue", demerger: "demerger" };

export function homeDays(s: DaySources, o: { today: string; most: number; region: "IN" | "US" }): DayLine[] {
  const days = new Map<string, DayLine>();
  const at = (d: string) => { let x = days.get(d); if (!x) days.set(d, (x = { date: d, events: [], parts: [] })); return x; };
  for (const e of s.events ?? []) if (e.date >= o.today) {
    const x = at(e.date), ix = /^Index changes take effect: (.+)$/.exec(e.title), text = ix ? "Index changes" : e.title, had = x.events.find((q) => q.text === text);
    // several notices of index changes on one day are one entry, every index named in its title
    if (!had) x.events.push(ix ? { text, title: ix[1] } : { text }); else if (ix) had.title += `, ${ix[1]}`;
  }
  const group = <T,>(rows: T[] | undefined, day: (r: T) => string | null | undefined, name: (r: T) => string, say: (n: number, rows: T[]) => string, to: string, kind: PartKind) => {
    const by = new Map<string, T[]>();
    for (const r of rows ?? []) { const d = day(r)?.slice(0, 10); if (d && d >= o.today) { const g = by.get(d); if (g) g.push(r); else by.set(d, [r]); } }
    for (const [d, g] of by) at(d).parts.push({ kind, text: say(g.length, g), names: [...new Set(g.map(name))].join(", "), to });
  };
  const n = (one: string, many: string) => (k: number) => `${k} ${k === 1 ? one : many}`, q = `region=${o.region}`;
  group(s.results, (r) => r.date, (r) => r.symbol, n("company's results", "companies' results"), `/research/results?${q}`, "result");
  group(s.calls, (r) => r.date, (r) => r.symbol, n("call or meet", "calls and meets"), `/research/earnings-calls?${q}`, "call");
  const ipos = [...new Map((s.ipos ?? []).map((i) => [i.id, i])).values()], ip = `/invest/ipos?m=${o.region}`;
  group(ipos, (i) => i.open, (i) => i.name, n("IPO opens", "IPOs open"), ip, "ipo");
  group(ipos, (i) => i.close, (i) => i.name, n("IPO closes", "IPOs close"), ip, "ipo");
  group(ipos, (i) => i.listing, (i) => i.name, n("IPO lists", "IPOs list"), ip, "ipo");
  group(s.actions, (a) => a.ex_date, (a) => a.symbol, (k, g) => (k <= 2 ? g.map((a) => `${a.symbol} ${KIND[a.kind] ?? a.kind}`).join(", ") : `${k} ex-dates`), `/research/corporate-actions?${q}`, "dividend");
  return [...days.values()].sort((a, b) => (a.date < b.date ? -1 : 1)).slice(0, o.most);
}

/** One day as a box: what leads it (the market's own events, else its IPOs, its results, its dividends, its calls), the kind that gives its tile its colour, and the rest under it. */
export function dayBox(d: DayLine): { kind: PartKind | "market"; lead: DayPart[]; rest: DayPart[] } {
  if (d.events.length) return { kind: "market", lead: [], rest: d.parts };
  const kind = (["ipo", "result", "dividend", "call"] as const).find((k) => d.parts.some((p) => p.kind === k)) ?? "call";
  return { kind, lead: d.parts.filter((p) => p.kind === kind), rest: d.parts.filter((p) => p.kind !== kind) };
}

/** The day in a sentence, under the home's title. `counts`: the risers and fallers of that same day (countsOn), else none are said. */
export function homeLead(o: { when: string; index: string | null; move: number | null; usual: number | null; counts: { adv: number; dec: number; group: string } | null }): string | null {
  const parts: string[] = [];
  if (o.index && o.move != null) {
    const r = o.usual ? Math.abs(o.move) / o.usual : null;
    parts.push(`${o.when}, the ${o.index} ${o.move < 0 ? "lost" : o.move > 0 ? "gained" : "didn't move"}${o.move ? ` ${Math.abs(o.move).toFixed(2)}%` : ""}${r == null || !o.move ? "" : `, ${r >= 1.2 ? "a bigger move than" : r <= 0.8 ? "a smaller move than" : "about"} its usual ${o.usual!.toFixed(2)}%`}.`);
  }
  const c = o.counts;
  if (c) parts.push(`${parts.length ? "" : `${o.when}, `}${c.dec >= c.adv ? `${c.dec} of the ${c.group}'s companies fell and ${c.adv} rose` : `${c.adv} of the ${c.group}'s companies rose and ${c.dec} fell`}.`);
  return parts.length ? parts.join(" ") : null;
}
