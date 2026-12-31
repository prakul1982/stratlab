import { useMemo } from "react";
import { fmtDate, money, price, qtyShort, when } from "../../lib/format";
import { filledAt } from "../../lib/orderTime";
import { gainText } from "../../lib/paperView";
import { closedTrades, whyTint, type ClosedTrade, type PaperEvent } from "../../lib/paperTrades";
import { upDown } from "../../lib/tradeUi";
import { CsvButton, DataTable, type Column } from "../kit";
import { Box, Tag } from "../kit/blocks";

/** Every trade a session finished, one row each, the newest first: when it was bought and sold, at what, why it closed, what it paid and what it made. `total` counts
 * the older ones too, whose orders are no longer kept. */
export function ClosedTrades({ events, total, cur, tz, intraday, tf, close, market, many, name }: { events: PaperEvent[]; total: number; cur: string; tz: string; intraday: boolean; /** the session's candles and its market's close: a rule's order filled at its candle's end */ tf: string; close?: string | null; market?: string | null; /** several shares: a column names each */ many?: boolean; name: string }) {
  const rows = useMemo(() => closedTrades(events), [events]), shorts = rows.some((r) => r.side === "short"), year = String(new Date().getFullYear()), at = (t: string, why: string | null) => (intraday ? when(filledAt(t, why, tf, tz, close), tz, true) : fmtDate(t, { tz, year: !t.startsWith(year) }));
  if (!rows.length) return null;
  const cols: Column<ClosedTrade>[] = [
    many && { key: "sym", header: "Symbol", rowHeader: true, cell: (r: ClosedTrade) => <b>{r.sym}</b> },
    { key: "opened", header: shorts ? "Opened" : "Bought", rowHeader: !many, sortValue: (r: ClosedTrade) => r.openedAt, cell: (r: ClosedTrade) => <>{r.openedAt ? at(r.openedAt, r.openedBy) : "–"}{r.corp && <span className="k-sub-line">{r.corp}</span>}</> },
    { key: "closed", header: shorts ? "Closed" : "Sold", sortValue: (r: ClosedTrade) => r.closedAt, line: true, cell: (r: ClosedTrade) => at(r.closedAt, r.why) },
    shorts && { key: "side", header: "Side", cell: (r: ClosedTrade) => (r.side === "short" ? "Sold short" : "Bought") },
    { key: "qty", header: market === "CRYPTO" || market === "FX" ? "Quantity" : "Shares", numeric: true, cell: (r: ClosedTrade) => qtyShort(r.qty, market) },
    { key: "in", header: "In", numeric: true, sortValue: (r: ClosedTrade) => r.entry, cell: (r: ClosedTrade) => (r.entry == null ? "–" : price(r.entry, cur)) },
    { key: "out", header: "Out", numeric: true, sortValue: (r: ClosedTrade) => r.exit, cell: (r: ClosedTrade) => price(r.exit, cur) },
    { key: "why", header: "Why it closed", line: true, cell: (r: ClosedTrade) => <Tag tint={whyTint(r.why)}>{r.why}</Tag> },
    { key: "paid", header: "Charges", info: "What both orders paid: brokerage, taxes and fees. Slippage is in the prices.", numeric: true, sortValue: (r: ClosedTrade) => r.charges, cell: (r: ClosedTrade) => (r.charges == null ? "–" : money(r.charges, cur, 2)) },
    { key: "pnl", header: "Made or lost", numeric: true, brief: true, sortValue: (r: ClosedTrade) => r.pnl, cell: (r: ClosedTrade) => <span className={upDown(r.pnl)}>{gainText(r.pnl, cur, 2)}</span> },
  ].filter(Boolean) as Column<ClosedTrade>[];
  return (
    <Box title="Closed trades" note={total.toLocaleString("en-IN")} testId="sess-closed" tools={<CsvButton name={name} label="Closed trades" text="CSV" columns={cols} rows={rows} />}>
      <DataTable label="Closed trades" columns={cols} rows={rows} rowKey={(r) => `${r.sym}:${r.closedAt}:${r.exit}`} stack tap />
      {total > rows.length && <p className="k-note">The page keeps the newest orders: {(total - rows.length).toLocaleString("en-IN")} older {total - rows.length === 1 ? "trade is" : "trades are"} in the totals above, not in this table.</p>}
    </Box>);
}
