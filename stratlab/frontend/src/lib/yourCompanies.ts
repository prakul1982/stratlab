/* Look up a company's own boxes (the owner's approval, 30 Dec 2026): the companies the reader opened lately, watches or holds, the same company once. Pure, so node tests it. */
export interface YourCo { region: "IN" | "US"; symbol: string; name: string | null }
export type YourKind = "opened" | "watching" | "held";
export const YOUR_KINDS: { value: YourKind; label: string }[] = [{ value: "opened", label: "Opened lately" }, { value: "watching", label: "Watching" }, { value: "held", label: "Held" }];
/** Boxes shown before "Show all": two rows of three. */
export const YOUR_SHOWN = 6;
/** As many as one read of prices answers. */
export const YOUR_MOST = 24;

export const coId = (c: YourCo) => `${c.region}:${c.symbol}`;

/** The list, each company once, its place kept. */
export function eachOnce(list: YourCo[]): YourCo[] {
  const seen = new Set<string>();
  return list.filter((c) => !!c.symbol && !seen.has(coId(c)) && !!seen.add(coId(c)));
}

/** What the page opens on: the first of the three that holds a company; null while one before it is still being read. */
export function firstKind(got: Record<YourKind, YourCo[] | null>): YourKind | null {
  for (const k of YOUR_KINDS) { const list = got[k.value]; if (list === null) return null; if (list.length) return k.value; }
  return "opened";
}

/** The past year's line and its colour: up when it ends above where it starts, whatever today did. */
export const yearTone = (line: number[] | undefined): "up" | "down" | "neutral" => {
  if (!line || line.length < 2) return "neutral";
  const a = line[0], b = line[line.length - 1];
  return b > a ? "up" : b < a ? "down" : "neutral";
};
