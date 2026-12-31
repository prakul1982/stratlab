import { HELP } from "../lib/help";

/** What "Stage 2" and "Supertrend up" mean, in a beginner's words, for the (i) of every page that filters or lists by them (31 Dec 2026: the watchlist's, the
 * holdings' and the trend scan's filters used both and said neither). `stage`: a page with no Supertrend. */
export const TrendWords = ({ only }: { only?: "stage" }) => <><p><b>Stage 1 to 4.</b> {HELP.trendStage}</p>{!only && <p><b>Supertrend.</b> {HELP.supertrend}</p>}</>;
