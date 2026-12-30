/* The theme page's "part by part" picture (web246, the owner's pick 46): every company the theme counts as a circle in its part's own row, placed, sized and coloured
 * by what the reader chooses, and the filters over it. Sums only, so each is checked by its own test. */
import { fits, inCustom, parseCustom } from "../components/viz/chips";
import type { Region } from "./research";
import type { Dive, PriceRow, Prices } from "./theme";
import { members, middle, placeOf, type Member, type Place } from "./themeCard";

/** A company with what the filters and the colours read beside its own figures. */
export interface PartRow extends Member { ret: PriceRow["ret"] | null; above200: boolean | null; /** its year's change less the index's, in points */ ahead: number | null }

export const PARTS_VIEW = { ppart: "", pcap: "", pmargin: "", pyear: "", pres: "", pfind: "", pby: "", psize: "same", pcolour: "part", pgroup: "part", pcols: "" };
export const PARTS_FILTERS = ["ppart", "pcap", "pmargin", "pyear", "pres", "pfind"] as const;
type View = typeof PARTS_VIEW;

/** Company size in the market's own steps: ₹ crore, or $ million. */
export const PART_CAPS: Record<Region, { value: string; label: string; from: number; to: number }[]> = {
  IN: [{ value: "a", label: "₹1 lakh cr or more", from: 100000, to: Infinity }, { value: "b", label: "₹20,000 cr to ₹1 lakh cr", from: 20000, to: 100000 }, { value: "c", label: "₹5,000 to 20,000 cr", from: 5000, to: 20000 }, { value: "d", label: "Under ₹5,000 cr", from: 0, to: 5000 }],
  US: [{ value: "a", label: "$200B or more", from: 200000, to: Infinity }, { value: "b", label: "$10B to $200B", from: 10000, to: 200000 }, { value: "c", label: "$2B to $10B", from: 2000, to: 10000 }, { value: "d", label: "Under $2B", from: 0, to: 2000 }],
};
export const PART_MARGINS = [{ value: "20", label: "20% or more", from: 20, to: Infinity }, { value: "10", label: "10% to 20%", from: 10, to: 20 }, { value: "0", label: "0% to 10%", from: 0, to: 10 }, { value: "loss", label: "A loss", from: -Infinity, to: 0 }];
export const PART_YEARS = [{ value: "beat", label: "Beat the index" }, { value: "trail", label: "Trailed the index" }, { value: "up", label: "Up" }, { value: "down", label: "Down" }];
export const PART_RESULTS = [{ value: "new", label: "The latest year only" }, { value: "old", label: "An older year" }];
export const PART_COLOURS = [{ value: "part", label: "Part" }, { value: "index", label: "1 year against the index" }, { value: "growth", label: "Revenue growth" }, { value: "above200", label: "200-day average" }, { value: "profit", label: "Profit or loss" }];
export const PART_GROUPS = [{ value: "part", label: "Part" }, { value: "cap", label: "Company size" }, { value: "none", label: "Nothing" }];

/** Every company the theme's figures count, with its price figures beside them. */
export function partRows(dive: Dive, prices: Prices | null): PartRow[] {
  const px = new Map((prices?.companies ?? []).map((r) => [r.symbol, r])), bench = prices?.returns?.["1Y"]?.bench ?? null;
  return members(dive).map((c) => { const r = px.get(c.symbol), y = r?.ret["1Y"] ?? null; return { ...c, ret: r?.ret ?? null, above200: r?.above200 ?? null, ahead: y == null || bench == null ? null : Math.round((y - bench) * 10) / 10 }; });
}

/** The year most of the companies' figures are for, said once over the picture ("Mar 2026"). */
export function mostYear(rows: { year: string | null }[]): string | null {
  const n = new Map<string, number>();
  for (const r of rows) if (r.year) n.set(r.year, (n.get(r.year) ?? 0) + 1);
  return [...n].sort((a, b) => b[1] - a[1])[0]?.[0] ?? null;
}
const MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const at = (y: string | null) => { const m = y?.match(/^([A-Z][a-z]{2}) (\d{4})$/); return m ? Number(m[2]) * 12 + MON.indexOf(m[1]) : null; };
/** A company whose last filed year is over a year behind the theme's newest hasn't filed its latest one; a year that ends in another month is not late. */
export function isLate(year: string | null, newest: number | null): boolean { const a = at(year); return a == null || (newest != null && newest - a >= 12); }

const band = (bands: { value: string; from: number; to: number }[], v: string, x: number | null | undefined): boolean => {
  if (!v) return true;
  const b = bands.find((s) => s.value === v);
  return b ? x != null && x >= b.from && x < b.to : parseCustom(v) ? fits(v, x) : true;
};
const margin = (c: PartRow) => placeOf(c, undefined, "margin");
/** The companies the filters leave. */
export function partsLeft(rows: PartRow[], v: View, region: Region): PartRow[] {
  const q = v.pfind.trim().toLowerCase(), newest = Math.max(...rows.map((r) => at(r.year) ?? -Infinity)), last = Number.isFinite(newest) ? newest : null;
  return rows.filter((c) => {
    const y = c.ret?.["1Y"] ?? null;
    return (!v.ppart || c.part === v.ppart) && band(PART_CAPS[region], v.pcap, c.cap) && band(PART_MARGINS, v.pmargin, margin(c))
      && (!v.pyear || (v.pyear === "beat" ? (c.ahead ?? 0) > 0 : v.pyear === "trail" ? (c.ahead ?? 0) < 0 : v.pyear === "up" ? (y ?? 0) > 0 : v.pyear === "down" ? (y ?? 0) < 0 : inCustom(parseCustom(v.pyear), y)))
      && (!v.pres || isLate(c.year, last) === (v.pres === "old")) && (!q || c.symbol.toLowerCase().includes(q) || c.name.toLowerCase().includes(q));
  });
}

/** What places the companies when the reader hasn't chosen: their year, when at least half have a price that far back, else the first figure half do have (a bank files no EBITDA). */
export function openPlace(rows: PartRow[]): Place {
  for (const by of ["1Y", "margin", "roce", "growth"] as const) if (rows.filter((c) => valueOf(c, by) != null).length * 2 >= rows.length) return by;
  return "1Y";
}

export interface PartLane { id: string; name: string; rows: PartRow[]; revenue: number; /** the middle company's figure, for three companies or more */ mid: number | null; drawn: number }
/** The rows of the picture: the theme's parts in the order goods move, or the companies' sizes, or all together. A row with nobody left is left out. */
export function partLanes(dive: Dive, rows: PartRow[], by: Place, group: string): PartLane[] {
  const cuts = group === "cap" ? PART_CAPS[dive.region].map((b) => ({ id: b.value, name: b.label, has: (c: PartRow) => c.cap != null && c.cap >= b.from && c.cap < b.to }))
    : group === "none" ? [{ id: "all", name: "Every company", has: () => true }] : dive.layers.map((l) => ({ id: l.layer, name: l.layer, has: (c: PartRow) => c.part === l.layer }));
  return cuts.map(({ id, name, has }) => {
    const own = rows.filter(has), vals = own.map((c) => valueOf(c, by)).filter((x): x is number => x != null);
    return { id, name, rows: own, revenue: own.reduce((s, c) => s + (c.revenue ?? 0), 0), mid: vals.length > 2 ? middle(vals) : null, drawn: vals.length };
  }).filter((l) => l.rows.length > 0);
}
export const valueOf = (c: PartRow, by: Place): number | null => placeOf(c, c.ret ? { ret: c.ret } as PriceRow : undefined, by);
export function toneOf(c: PartRow, colour: string): "up" | "down" | "sand" {
  const t = colour === "above200" ? c.above200 : colour === "growth" ? (c.sales_1y == null ? null : c.sales_1y > 0) : colour === "profit" ? (c.profit == null ? null : c.profit > 0) : c.ahead == null ? null : c.ahead > 0;
  return t == null ? "sand" : t ? "up" : "down";
}

/** The view as one string, for "Save this view": the choices that aren't the page's own, as the address writes them. */
export function viewWords(v: View): string {
  const q = new URLSearchParams();
  for (const [k, x] of Object.entries(v)) if (x !== PARTS_VIEW[k as keyof View]) q.set(k, x);
  return q.toString();
}

/** The columns of a theme's table that start switched off: as they were before the page was drawn anew, so a view kept or a link sent then still means what it meant. */
export const EXTRA_COLUMNS = ["part", "g3", "growth", "debt", "pb", "ev", "high", "m1", "m3", "m6", "y3", "year"];
/** Of those, the ones the approved page shows, the first to be shown first, while there is room for them. */
const WHILE_ROOM = ["g3", "y3", "m1", "m3", "pb"];
/** How many columns the table holds with none past its edge in a window this wide; a phone's cards hold them all. */
export const roomFor = (width: number): number => (width <= 640 ? 99 : width < 1250 ? 8 : width < 1340 ? 10 : width < 1440 ? 11 : width < 1560 ? 12 : 99);
/** What the table shows until the reader picks: `keys`, every column it could show (its name's too); as the changes from the page's own set, the form a pick is kept in. */
export function openColumns(keys: readonly string[], room: number): string {
  const free = room - keys.filter((k) => !EXTRA_COLUMNS.includes(k)).length;
  return WHILE_ROOM.filter((k) => keys.includes(k)).slice(0, Math.max(0, free)).join(",");
}
