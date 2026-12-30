import { SEPARATE_TOOLS, rangeText, separateTotal } from "../content/separateTools";
import { Card, CardHead, TitleNote } from "./kit";
import { IndexBars, type IconName, type Tint } from "./kit/blocks";
import { SetBox, SetBoxes } from "./SetBox";
import "./separatetools.css";

const LOOK: [IconName, Tint][] = [["building", "green"], ["search", "gold"], ["candles", "orange"], ["doc", "purple"]];

/** auto105: what the same coverage costs from separate tools, beside Pro's yearly price (the founding price while it runs). Public list
 *  prices with their sources and dates (content/separateTools.ts); neutral words, no claim that one tool is better. */
export function SeparateTools({ proYear, founding }: { proYear: number; founding: boolean }) {
  const total = separateTotal();
  return (
    <Card label="The same coverage from separate tools" testId="separate-tools">
      <CardHead title={<>The same coverage from separate tools<TitleNote>their public list prices</TitleNote></>} />
      <SetBoxes n={4} label="Separate tools and their list prices">
        {SEPARATE_TOOLS.map((r, i) => (
          <SetBox key={r.tool} icon={LOOK[i % LOOK.length][0]} tint={LOOK[i % LOOK.length][1]} name={r.part} line={r.tool}>
            <div className="st-price"><b>{r.price}</b>{r.note && <span>{r.note}</span>}</div>
            <p className="st-pro">StratLab Pro: {r.pro}</p>
            <p className="st-src"><a className="link" href={r.source} target="_blank" rel="noopener noreferrer nofollow">{r.sourceName}<span className="sr-only"> (opens in a new tab)</span></a> as of {r.asOf}</p>
          </SetBox>))}
      </SetBoxes>
      <IndexBars label="A year of the separate tools beside StratLab Pro" rows={[
        { id: "apart", name: "Bought apart", value: total.high, tint: "orange", own: true, text: <span data-testid="separate-total">{rangeText(total.low, total.high)}</span> },
        { id: "pro", name: "StratLab Pro", sub: founding ? "at the founding-member price" : undefined, value: proYear, tint: "blue", own: true, text: `₹${proYear.toLocaleString("en-IN")} a year` }]} />
      <p className="k-note k-muted">Each tool does more than the part named here, and StratLab doesn't do everything each one does; this compares list prices only. Prices change: each is as its source showed it on the date given.</p>
    </Card>
  );
}
