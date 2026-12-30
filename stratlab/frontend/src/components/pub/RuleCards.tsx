import { Link } from "react-router-dom";
import { pct } from "../../lib/format";
import { checksBeyond, checksOf, headTone, libMeta, pricesStop, shownStats, strategyName, type LibEntry } from "../LibraryBits";
import { labelParts } from "../../lib/tradeUi";
import { IndexBars } from "../kit/blocks";
import { useScrolls } from "../kit/blocks/parts";
import { VerdictBadge } from "../ui";
import "./rules.css";

/** After costs beside holding the same thing over the same dates, two bars from one line at nothing. */
export function BesideHolding({ e, label }: { e: LibEntry; label: string }) {
  const s = shownStats(e);
  return <IndexBars label={label} rows={[{ id: "ret", name: "After costs", own: true, value: s.ret, text: s.ret == null ? "not run" : pct(s.ret) }, { id: "hold", name: "Holding", value: s.buy_hold, text: s.buy_hold == null ? "not known" : pct(s.buy_hold) }]} />;
}

/** StratLab's rules as cards, three to a row (30 Dec 2026, the approved picture 114): what it is, where it was tested, what it made after costs beside holding, and the result in the
 * checks' own words. A long list scrolls inside its card on a computer and moves with the page on a phone (lib/scrollRows.ts). */
export function RuleCards({ rows, label = "Strategies" }: { rows: LibEntry[]; label?: string }) {
  const at = useScrolls<HTMLUListElement>(760);
  return (
    <ul ref={at} className="rc-grid" aria-label={label} data-testid="rule-cards" data-shared="">
      {rows.map((e) => { const { pill, rest } = labelParts(e.verdict.label), more = !shownStats(e).ran ? "Not run" : checksBeyond(checksOf(e), e.verdict.label), stops = pricesStop(e.range, e.ran_at ?? e.published_at); return (
        <li key={e.id} className="rc" data-lib={e.id}>
          <div className="rc-name"><Link to={`/library/${encodeURIComponent(e.id)}`} aria-label={`Open the verdict and rules of ${strategyName(e)}, ${libMeta(e)}`}>{strategyName(e)}</Link><span>{libMeta(e)}</span></div>
          <BesideHolding e={e} label={`${strategyName(e)}: after costs and holding`} />
          <div className="rc-says"><VerdictBadge v={e.verdict.verdict} facts label={pill} tone={headTone(e)} />{(rest || more) && <span>{[rest, more].filter(Boolean).join(" · ")}</span>}{stops && <span className="k-warn-text">{stops}</span>}</div>
        </li>); })}
    </ul>);
}
