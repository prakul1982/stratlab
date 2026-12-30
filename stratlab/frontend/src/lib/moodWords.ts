import type { IconName, Tint } from "../components/kit/blocks";
import type { MoodQuoteRow, PulseMood } from "./research";
/* The mood's lines as boxes: the server writes each line from one of the page's tables (intel/mood.py, lines_of); a short title in plain words, read from the same figures, goes
 * over it, so a beginner takes the day in from the titles alone. A line no rule knows keeps its words and has no title. */
export interface MoodWord { icon: IconName; tint: Tint; title: string | null; line: string }
const share = (part: number, of: number, one: string): string => { const x = of ? part / of : 0; return x >= 0.9 ? `Almost every ${one} ` : x > 0.55 ? `Most ${one}s ` : ""; };
/** "Most stocks fell", "Almost every sector rose", "About as many stocks rose as fell". */
export function wayOf(up: number, down: number, one: string): string {
  const of = up + down, rose = share(up, of, one), fell = share(down, of, one);
  return rose ? `${rose}rose` : fell ? `${fell}fell` : `About as many ${one}s rose as fell`;
}
export function moodWords(m: Pick<PulseMood, "lines" | "compare" | "breadth" | "sectors" | "movers" | "flows">): MoodWord[] {
  const way = (up: number, down: number): Tint => (up > down * 1.25 ? "green" : down > up * 1.25 ? "red" : "orange");
  return m.lines.map((line): MoodWord => {
    if (/average daily move/i.test(line) && m.compare) { const r = m.compare.ratio; return { icon: "pulse", tint: r >= 1.25 ? "red" : "blue", line, title: r >= 1.25 ? "A bigger move than usual" : r <= 0.75 ? "A smaller move than usual" : "A move of the usual size" }; }
    if (/sector indices/i.test(line) && m.sectors) return { icon: "layers", tint: way(m.sectors.up, m.sectors.down), line, title: wayOf(m.sectors.up, m.sectors.down, "sector") };
    if (/stocks rose/i.test(line) && m.breadth?.adv != null && m.breadth.dec != null) return { icon: "people", tint: way(m.breadth.adv, m.breadth.dec), line, title: wayOf(m.breadth.adv, m.breadth.dec, "stock") };
    if (/ (added|took) about /i.test(line) && m.movers?.[0]) {
      const a = m.movers[0].adding[0], t = m.movers[0].taking[0], big = !a ? t : !t ? a : Math.abs(t.points ?? 0) > Math.abs(a.points ?? 0) ? t : a;
      return { icon: "building", tint: "blue", line, title: big ? `${big.name ?? big.symbol} ${big === t ? "pulled" : "lifted"} most` : null };
    }
    if (/\bFIIs\b/.test(line) && m.flows?.rows.length) { const v = m.flows.rows[m.flows.rows.length - 1].fii; return { icon: "wallet", tint: v < 0 ? "red" : "green", line, title: v ? `Foreign funds ${v < 0 ? "sold" : "bought"} ₹${Math.abs(Math.round(v)).toLocaleString("en-IN")} cr` : "Foreign funds bought as much as they sold" }; }
    if (/ on the day\.$/.test(line)) return { icon: "warn", tint: "orange", line, title: "How nervous the market is" };
    return { icon: "line", tint: "grey", title: null, line };
  });
}
/** "Mildly negative: …" → the mood in its own two words, and the rest of the headline. */
export function moodTone(headline: string): { tone: string; tint: Tint; rest: string } | null {
  const m = headline.match(/^(Mixed|Flat|(?:Mildly |Sharply )?(?:positive|negative))\s*:\s*(.+)$/i);
  return m ? { tone: m[1], tint: /positive/i.test(m[1]) ? "green" : /sharply negative/i.test(m[1]) ? "red" : /flat/i.test(m[1]) ? "grey" : "orange", rest: m[2][0].toUpperCase() + m[2].slice(1) } : null;
}
/** A world market's or a rate's drawing: a market a pulse, how nervous it is a warning, money (a currency, oil, gold, a yield) a wallet. */
export const worldIcon = (r: Pick<MoodQuoteRow, "label" | "tag">, risk: boolean): [IconName, Tint] => (!risk ? ["globe", "blue"] : /vix/i.test(r.label) || r.tag === "vol" ? ["warn", "orange"] : ["wallet", "gold"]);
