import { useState } from "react";
import { EmptyState } from "../../components/kit";
import { BoxRow, FigureLine, Rows, Tag, Turn, type Tint } from "../../components/kit/blocks";
import { SpanBar } from "../../components/money/SpanBar";
import { dateOnly, inr, inrCompact, price, qty as qtyText, signTone } from "../../lib/format";
import { fundName } from "../../lib/myFunds";
import { rateText } from "../../lib/taxReport";
import { daysHeld, longFrom, yearScale, type TaxLook, type TaxSale } from "../../lib/taxPicture";
import "../../components/money/rows.css";
import "./tax.css";

/* Your sales (30 Dec 2026): one list in place of a picture and a table of the same sales. A row is the stock, its term, the bar from the day bought to the day sold and the gain;
 * opened, the rest of what the table had: the shares, both prices and totals, the days held, the rate and the broker. Every sale is in it, and a long list scrolls in its card. */

const signed = (v: number) => (Math.abs(v) >= 1e7 ? `${v > 0 ? "+" : ""}${inrCompact(v)}` : `${v > 0 ? "+" : ""}${inr(v)}`);
/** The colour of a sale: its term, or its gain; a loss is red either way. */
export const saleTint = (r: TaxSale, by: string): Tint => (r.gain < 0 ? "red" : by === "gain" || r.term === "LT" ? "green" : "blue");

export function TaxSales({ label, fy, rows, all, view: f, shown, name, kind, clear }: { label: string; fy: number; /** the sales the filters leave, in order */ rows: TaxSale[]; /** the year's sales in all */ all: number; view: TaxLook; /** the columns picked */ shown: Set<string>;
  name: (key: string) => string; /** a unit with a rule of its own for when it is long-term: what it is called */ kind: (key: string) => string | undefined; clear: () => void }) {
  const [open, setOpen] = useState<string | null>(null), scale = yearScale(rows, fy), sum = rows.reduce((x, r) => x + r.gain, 0);
  const groupOf = (r: TaxSale) => (f.group === "stock" ? name(r.key) : f.group === "term" ? (r.term === "LT" ? "Long-term" : "Short-term") : f.group === "broker" ? r.broker ?? "Broker not known" : "");
  const groups = [...new Set(rows.map(groupOf))].map((g) => ({ g, list: rows.map((r, i) => ({ r, id: `${i}` })).filter((x) => groupOf(x.r) === g) }));
  if (!rows.length) return <EmptyState title="No sale matches these filters" action={{ label: "Clear filters", onClick: clear }}>Try another term, or another word.</EmptyState>;
  const row = (r: TaxSale, id: string) => {
    const on = open === id, lt = r.term === "LT", turned = longFrom(r, !!kind(r.key)), n = r.qty || 1, days = daysHeld(r), who = fundName(name(r.key));
    return (
      <BoxRow key={id} testId="tax-sale" name={who} open={on} onOpen={() => setOpen(on ? null : id)}
        tags={<>{shown.has("term") && <Tag tint={lt ? "green" : "blue"}>{lt ? "Long-term" : "Short-term"}</Tag>}{kind(r.key) && <Tag tint="gold">{kind(r.key)}</Tag>}{r.bonus && <Tag>bonus</Tag>}{r.gf === "applied" && <Tag>grandfathered</Tag>}{r.gf === "missing" && <Tag tint="orange">31 Jan 2018 price missing</Tag>}</>}
        actions={<><SpanBar from={r.bought} to={r.sold} start={scale.from} end={scale.to} mark={turned} tint={saleTint(r, f.tone)} left={shown.has("bought")} right={shown.has("sold")} />
          {shown.has("gain") && <b className="tx-gain" data-tone={signTone(r.gain) || undefined}>{signed(r.gain)}</b>}<Turn /></>}
        below={on ? <div className="tx-open">
          {who !== name(r.key) && <p className="k-note">{name(r.key)}</p>}
          <FigureLine label={`${who}, sold ${dateOnly(r.sold)}`} figures={[
            shown.has("qty") && { label: r.mf ? "Units" : "Shares", value: qtyText(r.qty) },
            shown.has("each") && { label: "Bought at", value: price(r.cost / n, "INR"), note: `${inr(r.cost)} in all` },
            shown.has("price") && { label: "Sold at", value: price(r.sale / n, "INR"), note: `${inr(r.sale)} in all` },
            shown.has("days") && { label: "Held", value: `${days.toLocaleString("en-IN")} day${days === 1 ? "" : "s"}`, note: turned ? `long-term from ${dateOnly(turned)}` : lt ? "long-term" : "short-term" },
            shown.has("term") && { label: "Taxed at", value: r.rate == null ? "Your slab rate" : rateText(r.rate), note: lt ? "long-term" : "short-term" },
            shown.has("broker") && { label: "Broker", value: r.broker ?? "–" },
          ]} /></div> : undefined} />);
  };
  return (
    <div className="tx-sales">
      {rows.length < all && <p className="k-note" role="status">These sales: <b data-tone={signTone(sum) || undefined}>{signed(sum)}</b> in all</p>}
      <Rows label={`Sales in ${label}`} testId="tax-lanes" scroll={rows.length > 12 ? 780 : undefined}>
        {groups.map(({ g, list }) => (g ? <section key={g} className="tx-group" aria-label={g}><h3>{g}</h3>{list.map((x) => row(x.r, x.id))}</section> : list.map((x) => row(x.r, x.id))))}
      </Rows>
    </div>);
}
