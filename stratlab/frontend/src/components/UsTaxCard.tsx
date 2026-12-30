import { Link } from "react-router-dom";
import { inr, signTone } from "../lib/format";
import { bothForms } from "../lib/taxForms";
import { PlanNote } from "./kit";
import { EmptyBox, FactBoxes, FigureLine, SlimRow } from "./kit/blocks";

/** A year's US share sales in the tax report (worked out in Money · US stocks; their lines are already in the sales
 * and buckets above on plans with the US tax workings). */
export type UsYear = { count: number; st: number; lt: number; unpriced: number; fallback: boolean; allowed: boolean; plan?: string; warning?: string | null } | null | undefined;

export function UsTaxCard({ us, label, trades }: { us: UsYear; label: string; trades?: number }) {
  if (!us && !trades) return null;
  return (
    <section className="tx-rate" role="region" aria-label="US stocks">
      <h3>US stocks, in Indian tax</h3>
      {!us ? <EmptyBox icon="globe" tint="teal" name={`No US share sales in ${label}`} action={<Link className="btn quiet sm" to="/money/us-tax">Open US stocks tax</Link>}>Its dividends and foreign assets are on the US stocks tax page.</EmptyBox> : (
        <>
          <FigureLine label={`US share sales in ${label}`} figures={[{ label: "Sales", value: us.count.toLocaleString("en-IN"), note: `in ${label}` }, { label: "Short-term", value: inr(us.st), tone: signTone(us.st), note: "held 24 months or less, at your slab rate" }, { label: "Long-term", value: inr(us.lt), tone: signTone(us.lt), note: "12.5% under section 112, no ₹1.25 lakh exemption" }]} />
          {!us.allowed && <PlanNote>They aren't in the estimate above: the US tax workings are on the {us.plan ?? "Pro"} plan.</PlanNote>}
          {us.unpriced > 0 && <SlimRow icon="warn" tint="orange" name={`${us.unpriced} sale${us.unpriced === 1 ? " has" : "s have"} no rupee rate yet`}>{us.unpriced === 1 ? "It isn't" : "They aren't"} counted until the rate is in.</SlimRow>}
          {us.warning && <SlimRow icon="warn" tint="red" name="Something to check">{us.warning}</SlimRow>}
        </>
      )}
      <FactBoxes label="How US stocks are taxed" facts={[
        { icon: "coins", tint: "teal", text: <>In rupees at SBI's TT buying rate on the last day of the month before each purchase and sale (Rule 115).{us?.allowed ? ' They are in the sales and the set-off above, under "foreign shares".' : ""}</> },
        { icon: "doc", tint: "blue", text: <>US dividends, the foreign tax credit ({bothForms("ftc")}, due by the end of the assessment year) and Schedule FA (the calendar year's foreign assets, filed with the return) are in <Link className="link" to="/money/us-tax">US stocks</Link>; every schedule for the return is in the <Link className="link" to="/money/itr">ITR-ready export</Link>.</> },
      ]} />
    </section>
  );
}
