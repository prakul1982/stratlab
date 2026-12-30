/* A verdict's checks in words, on their own (30 Dec 2026): the landing page says these four lines and downloads nothing else of lib/tradeUi.ts, which hands them on. */

/** Every verdict runs the same four checks (unseen data, nearby settings, bad-luck drawdown, enough trades). */
export const CHECKS = 4;

/** "3 of 4 checks run · all 3 passed", "4 of 4 checks run · 2 passed": counted out of the same four everywhere (a check can be
 * skipped, say nearby settings on a group of stocks, but it is still one of the four), in the library's words (R60-002: a
 * card read "3 of 4 checks run · all 3 passed" over "3 of 4 checks passed · 1 not run"). `run` is how many weren't skipped. */
export function checksLine(passed: number, run: number, notRun?: string[]): string {
  if (run <= 0) return "No checks could be run";
  const skipped = Math.max(0, CHECKS - run);
  // with the names of the checks that didn't run, say which (R5O-014: "1 not run" alone left people guessing)
  const which = notRun?.length === skipped && skipped ? ` · ${notRun.join(" and ")} not run` : "";
  return `${run} of ${CHECKS} checks run · ${passed >= run ? `all ${run} passed` : `${passed} passed`}${which}`;
}

/** The checks line under a headline, or "" when the headline already says it (R61-007: "…; 3 of 4 checks run · all 3 passed."
 * over "3 of 4 checks run · all 3 passed" on the landing page's cards). */
export function underHeadline(line: string, headline: string | null | undefined): string {
  const lead = line.split(" · ")[0].toLowerCase();
  return headline && headline.toLowerCase().includes(lead) ? "" : line;
}

/** A strategy that lost money after costs: no pass count is headlined for it (R16-006); its checks are shown for reference. */
export const LOST_CHECKS = "Lost money after costs · its checks are shown for reference";   // the same words as the share card (R58-009): the checks did run
export const lostMoney = (verdict?: string, ret?: number | null) => verdict === "no_edge" && ret != null && ret <= 0;
