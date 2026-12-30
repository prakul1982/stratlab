import type { IconName, Tint } from "./icons";
/* A box's drawing and colour when its page names none: read from the box's own name, so the same thing has the same icon on every page. The first rule that fits. */
const RULES: [RegExp, IconName, Tint][] = [
  [/red flag|warning|below cost|failed|weaken|risk|deepest|fall/i, "warn", "orange"], [/dividend/i, "coins", "green"], [/ipo|offer document|subscription/i, "gift", "purple"], [/fund|nav\b|sip\b|etf/i, "pie", "purple"],
  [/tax|exempt|instalment|\bdue\b|itr|return\b.*file|\baudit/i, "receipt", "orange"], [/insurance|policy|policies/i, "shield", "teal"], [/loan|rate|deposit|bond|yield|cost|charge|fee|money|value|worth|payment|refund|keep/i, "coins", "gold"],
  [/sector|industr/i, "layers", "teal"], [/calendar|date|month|year|session|when|days?\b|history/i, "calendar", "blue"], [/headline|news|brief|notes?\b/i, "news", "blue"], [/filing|document|report|record|statement|deck/i, "doc", "blue"],
  [/holds?|holder|owner|owns|promoter|member|people|insider|investor/i, "people", "purple"], [/option|open interest|put-call|participant|fii|buy|trade|order|position|leg\b|legs/i, "swap", "teal"], [/breadth|took part|volatil|vix|index|level|leading|lagging|improving|chart|price|time/i, "line", "blue"],
  [/compare|side by side|peer|similar|overlap|nearby|against/i, "scale", "teal"], [/compan|stock|share|group/i, "building", "blue"], [/theme|structure|part/i, "layers", "green"], [/setting|filter|rule|plan/i, "sliders", "grey"], [/check|test/i, "check", "green"], [/figure|number|reading|every/i, "bars", "blue"],
];
export function iconFor(name: string): [IconName, Tint] { const r = RULES.find(([re]) => re.test(name)); return r ? [r[1], r[2]] : ["list", "grey"]; }
