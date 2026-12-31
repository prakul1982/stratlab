/* The Trade home's ideas to start from (Release 241). */
/** Ideas to start from, said short; a press writes the whole of it in the box. `basic`: it needs an indicator Free doesn't have, tagged so there (DP1-003). */
export const IDEA_STARTS: { say: string; text: string; basic?: boolean }[] = [
  { say: "A stock breaks its 52-week high", text: "Buy RELIANCE when the price closes above the highest high of the last 252 days, with a 10% trailing stop", basic: true },
  { say: "Golden cross on NIFTY 50", text: "Buy NIFTY 50 when the 50-day average crosses above the 200-day average, sell when it crosses back below" },
  { say: "RELIANCE falls too fast", text: "Buy RELIANCE when RSI drops below 30, sell when it goes back above 55" },
];

/** What became of the rules StratLab tested, each counted once (`never`: the ones that never traded, so the counts add up to the library's own): a rule that lost money after costs is one that lost, also where holding lost more. */
export function rulesFate(rules: readonly { ret: number; gap: number | null; label: string | null }[], never = 0): { rows: { name: string; sub?: string; n: number }[]; passed: number } {
  const lost = rules.filter((r) => r.ret < 0), made = rules.filter((r) => r.ret >= 0), ahead = made.filter((r) => (r.gap ?? 0) >= 0.05), all = ahead.filter((r) => /^Passed all four/.test(r.label ?? "")).length;
  const better = lost.filter((r) => (r.gap ?? 0) >= 0.05).length;
  return { passed: rules.filter((r) => (r.gap ?? 0) >= 0.05 && /^Passed all four/.test(r.label ?? "")).length, rows: [
    { name: "Lost money after costs", n: lost.length, ...(better ? { sub: `holding lost more beside ${better} of them` } : {}) }, { name: "Made less than holding", n: made.length - ahead.length },
    { name: "Beat holding, not every check passed", n: ahead.length - all }, ...(all ? [{ name: "Beat holding and passed every check", n: all }] : []), ...(never ? [{ name: "Never traded, so no dot", n: never }] : [])] };
}
/** The picture's finding, in its title. */
export const rulesTitle = (n: number, beat: number, passed: number): string =>
  `${n} well-known rule${n === 1 ? "" : "s"}: ${beat || "none"} beat holding${beat ? `, ${passed || "none"} passed every check` : ""}`;
