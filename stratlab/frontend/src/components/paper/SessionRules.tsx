import { money } from "../../lib/format";
import { rulesLines } from "../../lib/paperText";
import { addedStop, opSay, refName, stopWords } from "../../lib/rules";
import type { Strategy } from "../../lib/types";

/** What a paper session trades by, a line each: when it buys, when it sells, its stop, its target and its money. */
export function SessionRules({ s, cur, stopDefault }: { s: Strategy; cur: string; /** the stop is one the test put there, not the reader's own */ stopDefault?: boolean }) {
  const cond = (c: Strategy["entry"][number]) => `${refName(c.l)} ${opSay(c.op)} ${refName(c.r)}`;
  return (
    <div className="ses-rules" data-testid="sess-rules-card"><p>Your rules</p>
      <ul data-testid="sess-rules">
        {rulesLines(s, cond).map((x) => <li key={x}>{x}</li>)}
        <li>{s.risk.sl ? `A ${stopWords(s.risk.sl, s.risk.stopType)}` : "No stop"}{s.risk.tgt ? `, a ${s.risk.tgt}${s.risk.tgtType === "points" ? "-point" : s.risk.tgtType === "r" ? "R" : "%"} target` : ", no target"}; {money(s.risk.capital, cur, 0)} of fake money.</li>
        {stopDefault && s.risk.sl > 0 && <li data-testid="sess-default-stop">{addedStop(s.risk)}</li>}
      </ul></div>);
}
