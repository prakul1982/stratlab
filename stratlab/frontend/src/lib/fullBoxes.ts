/* The boxes of a company's full analysis (the owner's approved page, 30 Dec 2026): the deck's own sections, the page's tables and what is read from the company's documents,
 * put together by what they are about. One rule for every company: a section is placed by its id, one that is new to this list has a box of its own under its own title, so
 * none is ever left out. */
import type { IconName, Tint } from "../components/kit/blocks";

export interface FullBox { id: string; name: string; icon: IconName; tint: Tint; /** the deck's sections in it, in the deck's order */ of: RegExp }
/** Open on the page: what the filings show. */
export const FOUND = "co-found";
export const HOW = "co-years-made";
export const FULL_BOXES: FullBox[] = [
  { id: "co-checks", name: "Quality checks", icon: "check", tint: "purple", of: /^positives$/ },
  { id: "co-growth", name: "Sales, margins and quarters", icon: "line", tint: "green", of: /^(face|size|financials|margins|returns|quarters|seasons)$/ },
  { id: "co-worth", name: "Value against its range", icon: "wallet", tint: "gold", of: /^(valuation|assumes)$/ },
  { id: "co-peers", name: "Against its peers", icon: "bars", tint: "blue", of: /^(peers|industry)$/ },
  { id: "co-holding-history", name: "Who owns it", icon: "person", tint: "orange", of: /^(ownership|stakes|trades)$/ },
  { id: "co-promises", name: "Promises and what happened", icon: "list", tint: "green", of: /^management$/ },
  { id: "co-risks", name: "Risks and red flags", icon: "warn", tint: "red", of: /^(flags|risks)$/ },
  { id: "co-business", name: "What it sells", icon: "factory", tint: "teal", of: /^(business|segments)$/ },
  { id: "co-dividends", name: "Dividends", icon: "coins", tint: "green", of: /^returned$/ },
  { id: "co-cash", name: "Cash and what it builds", icon: "pulse", tint: "blue", of: /^(cash|balance|working_capital)$/ },
  { id: "co-measures", name: "Its industry's measures", icon: "compass", tint: "purple", of: /^(lens|lenders?(_.*)?)$/ },
  { id: "co-plans", name: "Plans in its own words", icon: "news", tint: "orange", of: /^plans$/ },
  { id: "co-documents", name: "Documents", icon: "doc", tint: "blue", of: /^events$/ },
];
/** The deck's first page says over what the page's own card already shows, and how the deck is made: it stands with the method, at the foot. */
const OPEN = /^findings$/, FOOT = /^(cover|glance|method|appendix)$/;

/** The box a section of the deck stands in. */
export function boxOfSection(id: string): string {
  return OPEN.test(id) ? FOUND : FOOT.test(id) ? HOW : FULL_BOXES.find((b) => b.of.test(id))?.id ?? `co-part-${id}`;
}
/** The deck's sections by box, each in the deck's own order. */
export function bySection<S extends { id: string }>(sections: readonly S[]): Map<string, S[]> {
  const out = new Map<string, S[]>();
  for (const s of sections) { const b = boxOfSection(s.id); out.set(b, [...(out.get(b) ?? []), s]); }
  return out;
}
/** The box a link names: "#te-peers" is a section, "#co-promises" a box itself. */
export const boxOfLink = (part: string): string | null => (part.startsWith("te-") ? boxOfSection(part.slice(3)) : part === FOUND || part === HOW || part === "co-statements" || part === "co-years" || FULL_BOXES.some((b) => b.id === part) ? part : null);

/** What a box says it holds, from the titles of the sections in it; `names`: they are companies' names, which keep their capitals. */
export function heldLine(titles: (string | null | undefined)[], most = 3, names = false): string | null {
  const t = titles.filter((x): x is string => !!x).map((x, i) => (i && !names && !/^[A-Z]{2}|^[A-Z][a-z]+ [A-Z]/.test(x) ? x[0].toLowerCase() + x.slice(1) : x));
  return t.length ? t.slice(0, most).join(", ") + (t.length > most ? ` and ${t.length - most} more` : "") : null;
}
