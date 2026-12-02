import { SEPARATE_TOOLS, rangeText, separateTotal } from "../content/separateTools";
import { Card, CardHead } from "./kit";
import { DataTable, type Column } from "./kit/DataTable";
import type { ToolPrice } from "../content/separateTools";

/** auto105: what the same coverage costs from separate tools, beside Pro's yearly price (the founding price while it runs). Public list
 *  prices with their sources and dates (content/separateTools.ts); neutral words, no claim that one tool is better. */
export function SeparateTools({ proYear, founding }: { proYear: number; founding: boolean }) {
  const total = separateTotal();
  const cols: Column<ToolPrice>[] = [
    { key: "part", header: "Coverage", rowHeader: true, wrap: true, sortValue: (r) => r.part, cell: (r) => <span className="k-stack"><b>{r.part}</b><span className="k-note k-muted">StratLab Pro: {r.pro}</span></span> },
    { key: "tool", header: "Separate tool", wrap: true, sortValue: (r) => r.tool, cell: (r) => r.tool },
    { key: "price", header: "Its list price", wrap: true, sortValue: (r) => r.high, cell: (r) => <span className="k-stack"><span>{r.price}</span>{r.note && <span className="k-note k-muted">{r.note}</span>}</span> },
    { key: "src", header: "Source", wrap: true, sortValue: (r) => r.sourceName, cell: (r) => <span className="k-stack"><a className="link" href={r.source} target="_blank" rel="noopener noreferrer nofollow">{r.sourceName}<span className="sr-only"> (opens in a new tab)</span></a><span className="k-note k-muted">as of {r.asOf}</span></span> },
  ];
  return (
    <Card label="What the same coverage costs from separate tools" testId="separate-tools">
      <CardHead title="What the same coverage costs from separate tools" />
      <p className="k-small">Bought separately at their public list prices, these come to <b data-testid="separate-total">{rangeText(total.low, total.high)}</b>. StratLab Pro is <b>₹{proYear.toLocaleString("en-IN")} a year</b>{founding ? " at the founding-member price" : ""}.</p>
      <DataTable label="Separate tools and their list prices" rows={SEPARATE_TOOLS} rowKey={(r) => r.tool} columns={cols} stack />
      <p className="k-note k-muted">Each tool does more than the part named here, and StratLab doesn't do everything each one does; this compares list prices only. Prices change: each is as its source showed it on the date given.</p>
    </Card>
  );
}
