import type { IconName, Tint } from "../components/kit/blocks";
/* The small drawing before a figure of the Invest pages, read from the figure's own name and sign, so the same figure has the same drawing on every page: what rose is an arrow
 * up in green, what fell one down in red, a day is a calendar, money a wallet. The first rule that fits; a figure none fits has no drawing. */
const RULES: [RegExp, IconName, Tint][] = [
  [/usual|average/i, "pulse", "blue"], [/\brose\b|\brisen\b|gained|gainers?|\bhighs?\b|best|\bled\b/i, "upload", "green"], [/\bfell\b|\blost\b|losers?|\blows?\b|worst|\blast over\b|withdrawn/i, "download", "red"],
  [/dividend/i, "coins", "green"], [/\bipos?\b|listing|listed|issue|bids?\b|subscri|allot|\blot\b/i, "gift", "purple"], [/\bdays?\b|\bdate|month|\byear|session|week|when|next|window/i, "calendar", "blue"],
  [/foreign|indian funds|\bfiis?\b|\bdiis?\b|value|worth|size|raised|₹|price|cost|fee|interest|borrow|lent|funded|margin|traded|assets|invested/i, "wallet", "gold"], [/yield|rate|premium|discount|gap|share of|percent|ratio|expense/i, "percent", "teal"],
  [/holder|people|promoter|investor|owner|manager/i, "people", "purple"], [/spike|volume|usual|average|index|nifty|sensex|s&p|nasdaq|dow|russell|vix|market/i, "pulse", "blue"], [/compan|stock|group|sector|fund|theme|filing|call/i, "building", "blue"],
];
export function figIcon(label: string, tone?: "up" | "down" | "due" | "gold"): [IconName, Tint] | null {
  const r = RULES.find(([re]) => re.test(label));
  if (!r) return tone === "up" ? ["line", "green"] : tone === "down" ? ["line", "red"] : null;
  return [r[1], tone === "up" ? "green" : tone === "down" ? "red" : r[2]];
}
