/* A theme's page (the owner's approved page, 30 Dec 2026): the parts it is made of, each a box that opens on the deck's own section about it, and the boxes under them: the deck's other
 * sections and the page's own reads, put together by what they are about. One rule for every theme: a section is placed by its id; one that is new to this list has a box of its own
 * under its own title, so none is ever left out. */
import type { IconName, Tint } from "../components/kit/blocks/icons";
import type { Layer } from "./theme";

export interface ThemeBox { id: string; name: string; icon: IconName; tint: Tint; /** what is in it, for a reader who has not opened it */ what: string; /** the deck's sections in it, in the deck's order */ of: RegExp }
export const THEME_HOW = "theme-made";
export const THEME_BOXES: ThemeBox[] = [
  { id: "theme-found", name: "What the figures show", icon: "search", tint: "blue", what: "The theme in figures, and what stands out in them", of: /^(cover|about|summary)$/ },
  { id: "theme-years", name: "Five years", icon: "line", tint: "blue", what: "Revenue and margin of each part", of: /^trend_/ },
  { id: "theme-earn", name: "How the parts earn", icon: "bars", tint: "green", what: "Returns, margins and costs, part by part", of: /^(scorecard|economics|bridge|costs)$/ },
  { id: "theme-quarters", name: "Latest quarters", icon: "calendar", tint: "orange", what: "The same companies, each quarter", of: /^(quarter|lens_season)$/ },
  { id: "theme-measures", name: "Measures that matter", icon: "compass", tint: "purple", what: "What this industry is judged by", of: /^(sector_lens|lens_|family_)/ },
  { id: "theme-value", name: "Size and valuation", icon: "wallet", tint: "gold", what: "P/E of every company, and what they owe", of: /^(size_|balance|industry_)/ },
  { id: "theme-growth", name: "Who grows and who earns", icon: "scale", tint: "teal", what: "Growth against return, the largest companies", of: /^growth_margin$/ },
  { id: "theme-largest", name: "The largest, up close", icon: "building", tint: "blue", what: "Five years of each", of: /^(profile|carriers|member_)/ },
  { id: "theme-money", name: "How the money moves", icon: "swap", tint: "green", what: "Who pays whom, and the parts in order", of: /^(money|value_chain)$/ },
  { id: "theme-risks", name: "Tailwinds and risks", icon: "warn", tint: "red", what: "And the questions the figures raise", of: /^claims$/ },
  { id: "theme-latest", name: "News and dated events", icon: "news", tint: "blue", what: "Headlines, results and new listings", of: /^events$/ },
  { id: "theme-prices", name: "Share prices", icon: "candles", tint: "teal", what: "Against the index, and how many are near a high", of: /^price$/ },
  { id: "theme-owners", name: "Who owns them", icon: "people", tint: "purple", what: "Each company's owners", of: /^ownership$/ },
  { id: "theme-funds", name: "Funds that track it", icon: "person", tint: "grey", what: "Funds that hold these companies", of: /^funds$/ },
  { id: "theme-left", name: "Left out, and what words mean", icon: "doc", tint: "gold", what: "Every company, and who isn't counted", of: /^appendix$/ },
];
const PART = /^layer[:_-]/;

const slug = (t: string) => t.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
export const partBoxId = (layer: string) => `part-${slug(layer)}`;
type Titled = { id: string; title?: string | null };
/** Each part of the theme with the deck's section about it; null when the deck has none (one company alone), and the page's own card stands there. */
export function partSections<S extends Titled>(layers: readonly Pick<Layer, "layer">[], sections: readonly S[]): Map<string, S | null> {
  const left = sections.filter((s) => PART.test(s.id)), out = new Map<string, S | null>();
  for (const { layer } of layers) {
    const at = left.findIndex((s) => slug(s.title ?? "") === slug(layer) || slug(s.id.replace(PART, "")) === slug(layer));
    out.set(layer, at < 0 ? null : left.splice(at, 1)[0]);
  }
  return out;
}
export const boxOfThemeSection = (id: string): string => THEME_BOXES.find((b) => b.of.test(id))?.id ?? `theme-part-${slug(id)}`;
/** The deck's sections by box, each in the deck's own order: all of them but those that stand in a part's box. */
export function byThemeBox<S extends Titled>(sections: readonly S[], parts: ReadonlyMap<string, S | null>): Map<string, S[]> {
  const inPart = new Set([...parts.values()].filter((s): s is S => !!s).map((s) => s.id)), out = new Map<string, S[]>();
  for (const s of sections) if (!inPart.has(s.id)) { const b = boxOfThemeSection(s.id); out.set(b, [...(out.get(b) ?? []), s]); }
  return out;
}
/** What the older links on the page's own cards name ("#theme-news"), and the box each stands in now. */
const WAS: Record<string, string> = { "theme-news": "theme-latest", "numbers-listings": "theme-latest", "numbers-price": "theme-prices", "theme-links": "theme-money", "theme-members": "theme-who", "theme-chain": "theme-money", "theme-subs": "theme-kinds", "theme-claims": "theme-risks" };
/** The box a link names: "#te-claims" is a section of the deck, "#theme-risks" a box itself, "#theme-news" a card of the page before. */
export function boxOfThemeLink(part: string, parts: ReadonlyMap<string, Titled | null>): string | null {
  if (part.startsWith("te-")) {
    const id = part.slice(3), layer = [...parts].find(([, s]) => s?.id === id);
    return layer ? partBoxId(layer[0]) : boxOfThemeSection(id);
  }
  if (/^layer-\d+$/.test(part)) { const l = [...parts.keys()][Number(part.slice(6))]; return l ? partBoxId(l) : null; }
  if (part.startsWith("numbers-") && !WAS[part]) return "theme-numbers";
  return WAS[part] ?? (part.startsWith("part-") || part === THEME_HOW || /^theme-(who|kinds|numbers|more)$/.test(part) || THEME_BOXES.some((b) => b.id === part) ? part : null);
}
