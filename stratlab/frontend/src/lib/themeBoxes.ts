import type { IconName } from "../components/kit/blocks/icons";
import type { LibraryTheme, ThemeYears } from "./theme";
import { shortTheme } from "./themeFormat.ts";

/* The ready themes as boxes (the redesign, 30 Dec 2026): each with its companies, its middle company's year and a drawing read from its name. */
export interface ThemeRow { q: string; /** its whole name, which opens it */ full: string; name: string; companies: number | null; year: number | null; /** companies with a price that far back */ of: number }

export const themeRows = (items: LibraryTheme[], years: ThemeYears | null): ThemeRow[] => items.map((i) => {
  const y = years?.items[i.q];
  return { q: i.q, full: i.name, name: shortTheme(i.name), companies: y?.listed ?? i.members, year: y?.year ?? null, of: y?.of ?? 0 };
});

export const THEME_SORTS = [{ value: "name", label: "Name" }, { value: "best", label: "Best year first" }, { value: "worst", label: "Weakest year first" }, { value: "most", label: "Most companies" }];
const byName = (a: ThemeRow, b: ThemeRow) => a.name.localeCompare(b.name);
/** A theme with no figure to sort by stands last, whichever way the list runs. */
const by = (f: (r: ThemeRow) => number | null) => (a: ThemeRow, b: ThemeRow) => { const x = f(a), y = f(b); return x == null && y == null ? byName(a, b) : x == null ? 1 : y == null ? -1 : x - y || byName(a, b); };
export const sortThemes = (rows: ThemeRow[], sort: string): ThemeRow[] =>
  [...rows].sort(sort === "best" ? by((r) => (r.year == null ? null : -r.year)) : sort === "worst" ? by((r) => r.year) : sort === "most" ? by((r) => (r.companies == null ? null : -r.companies)) : byName);
export const showThemes = (rows: ThemeRow[], show: string): ThemeRow[] => (show === "up" ? rows.filter((r) => (r.year ?? 0) > 0) : show === "down" ? rows.filter((r) => (r.year ?? 0) < 0) : rows);
export const showPicks = (rows: ThemeRow[]) => [{ value: "all", label: `All ${rows.length}` }, { value: "up", label: `Rose in the year, ${showThemes(rows, "up").length}` }, { value: "down", label: `Fell in the year, ${showThemes(rows, "down").length}` }];
/** Both ends of the bars' one scale: the largest move on the page, never past 100%, so one theme that doubled doesn't flatten the rest. */
export const yearScale = (rows: ThemeRow[]): number => Math.min(100, Math.max(1, ...rows.map((r) => Math.abs(r.year ?? 0))));

const ICONS: [RegExp, IconName][] = [
  [/bank|lender|nbfc/i, "bank"], [/insur|cyber|secur/i, "shield"], [/capital market|exchange|broker|asset manag|wealth/i, "candles"], [/payment|fintech|financ/i, "card"],
  [/defen[cs]e|aerospace|drone/i, "lock"], [/pharma|biotech|health|hospital|diagnost|medic|glp/i, "heart"], [/power|utilit|electri|grid|nuclear|batter|\bev\b|renew|solar|wind\b/i, "bolt"], [/oil|gas|petro|fuel/i, "oil"],
  [/telecom|mobile/i, "pulse"], [/airline|travel|hotel|tourism|shipping|port|space/i, "globe"], [/logistic|rail|auto|vehicle|tyre|tire|truck/i, "swap"], [/real estate|housing|reit|home/i, "home"], [/retail|fmcg|consumer|food|drink|beverage|restaurant|apparel|textile|jewel/i, "bag"],
  [/cement|construct|building|infra/i, "building"], [/gold|silver|metal|mining|steel|copper|uranium/i, "coins"], [/media|entertain|gam(e|ing)|stream/i, "play"], [/software|it services|cloud|data cent|semicond|chip|\bai\b|internet|technology/i, "chip"],
  [/chemical|fertili|agro|paper|plastic|capital good|engineer|machin|industrial|fans|condition|appliance|durable|cable|manufactur/i, "factory"],
];
export const themeIcon = (name: string): IconName => ICONS.find(([re]) => re.test(name))?.[1] ?? "layers";
