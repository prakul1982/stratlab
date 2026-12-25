/** The words of an alert on a notebook's own rules (Release 240), apart from the page so they can be tested alone. */
export type RuleOn = "entry" | "exit" | "either";

export interface RuleLines { side: "buy" | "sell" | "short" | "cover"; rules: string[]; join: "all" | "any" | "score" }
export interface AlertRule { notebook: string | null; name: string | null; lines: RuleLines[] }

type Rules = { tf: string; side?: string; entry: unknown[]; exit: unknown[]; shortEntry?: unknown[]; shortExit?: unknown[] };
type On = { market?: string; fno?: boolean | null } | null;

/** Why these rules can't have an alert yet, in plain words; null when they can. `short` fits beside a button's name. */
export function ruleAlertBlock(s: Rules, inst: On, group: boolean): { short: string; long: string } | null {
  if (group) return { short: "one instrument", long: "An alert watches one share, ETF or index, and this notebook tests on a group." };
  if (!inst) return { short: "choose a market first", long: "Choose what this notebook tests on first." };
  if ((inst.market !== "IN" && inst.market !== "US") || inst.fno) return { short: "shares and indices", long: "Alerts on your rules cover Indian and US shares, ETFs and indices." };
  if (s.tf !== "1d") return { short: "needs daily candles", long: "Alerts on your rules are checked once a day, after the close, so they need daily candles." };
  if (!s.entry.length && !(s.shortEntry ?? []).length) return { short: "no rules yet", long: "Add at least one buy rule first." };
  return null;
}

/** The choices of what to watch, with the words of the side the rules trade; no "sell" where there are no sell rules. */
export function ruleAlertChoices(s: Rules): { value: RuleOn; label: string }[] {
  const both = s.side === "both", short = s.side === "short";
  const exits = s.exit.length > 0 || (both && (s.shortExit ?? []).length > 0);
  const [into, out] = both ? ["Entry", "exit"] : short ? ["Short", "cover"] : ["Buy", "sell"];
  const cap = (w: string) => w[0].toUpperCase() + w.slice(1);
  return exits
    ? [{ value: "either", label: `${into} and ${out} rules` }, { value: "entry", label: `${into} rules only` }, { value: "exit", label: `${cap(out)} rules only` }]
    : [{ value: "entry", label: `${into} rules` }];
}

const SIDE: Record<RuleLines["side"], string> = { buy: "Buy", sell: "Sell", short: "Short", cover: "Cover" };

/** "Buy when Price is above SMA 200 and RSI 14 is below 30": one watched list of rules as it reads. */
export function ruleLine(l: RuleLines): string {
  return `${SIDE[l.side]} when ${l.rules.join(l.join === "any" ? " or " : l.join === "score" ? " + " : " and ")}${l.join === "score" ? " (by score)" : ""}`;
}
