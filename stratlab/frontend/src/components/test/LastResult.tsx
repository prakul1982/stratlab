import { useMemo } from "react";
import { Link } from "react-router-dom";
import { dateOnly, fall, fmtDate, pct } from "../../lib/format";
import { isLegacyEmptied, legacyNote } from "../../lib/legacyRun";
import { runLabel, runLines, RUN_VIEW } from "../../lib/runView";
import { badgeLabel } from "../../lib/tradeUi";
import type { Experiment, Notebook } from "../../lib/types";
import { Notice } from "../kit";
import { Box, FigureTiles } from "../kit/blocks";
import { STATUS_NAME, VerdictBadge } from "../ui";
import { Lines } from "../viz";
import { checkName } from "./FourChecks";
import "../../pages/notebooks.css";

/** A notebook's newest test at the top of its page: the rule's line against holding, four figures and the four checks. `changed`: the notebook has other rules or another market by now. */
export function LastResult({ nb, e, changed }: { nb: Notebook; e: Experiment; changed: boolean }) {
  const gone = isLegacyEmptied(e), lines = useMemo(() => (gone ? [] : runLines(e, { ...RUN_VIEW, scale: "pct" }, e.strategy.risk.capital)), [e, gone]), st = e.stats, to = `/n/${nb.id}/e/${e.v}`, won = Math.round(st.win * st.n / 100);
  return (
    <Box title="Last result" note={`${runLabel(e.label || `Test ${e.v}`)}, ${dateOnly(e.created_at)}`} testId="last-result" tools={<>{!gone && <VerdictBadge v={e.verdict.verdict} label={badgeLabel(e.verdict)} />}<Link className="btn outline sm" to={to}>Open the full result</Link></>}>
      {gone ? <Notice>{legacyNote(e)}</Notice> : <>
        <div className="nb-last">
          <div><Lines days={e.series.t} lines={lines} fmt={(v) => pct(v, 1)} mark={(v) => pct(v, 0)} zero base={{ value: 0 }} dayText={(d) => fmtDate(d.slice(0, 10))} testId="last-lines" label="The rule against buying and holding, in the last test"
            shade={e.series.split != null ? { from: e.series.split, label: "Kept unseen while the rule was built", short: "Unseen" } : undefined} />
          </div>
          <FigureTiles label="Figures of the last test" cols={2} tiles={[
            { label: "The rule", value: pct(st.ret), tone: st.ret > 0 ? "up" : st.ret < 0 ? "down" : undefined, note: "after costs" },
            { label: "Holding", value: pct(st.buy_hold_ret), note: "same years" },
            { label: "Won", value: st.n ? `${st.win.toFixed(0)}%` : "–", note: st.n ? `${won} of ${st.n}` : "no trade closed" },
            { label: "Worst fall", value: fall(st.mdd), note: "from a high" }]} />
        </div>
        <ul className="ib-checks" aria-label="The four checks">{e.verdict.checks.map((c) => <li key={c.id}><i data-status={c.status} aria-hidden="true" />{checkName(c)}: {STATUS_NAME[c.status].toLowerCase()}</li>)}</ul>
        {changed && <p className="k-note" data-testid="last-older">The rules or the market have changed since this test. Run them below to see the difference.</p>}
      </>}
    </Box>);
}
