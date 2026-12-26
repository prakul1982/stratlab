import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../lib/api";
import { inrCompact } from "../lib/format";
import { aboutUsdBig, byRuleLine, ruleSummary, changeSign, changeWords, fromLakh, monthName, housesLine, movesLine, type FundMove, type FundMoves } from "../lib/funds";
import { homeRegion } from "../lib/homeMarket";
import { CardNote, DataTable, Disclosure, EmptyState, ErrorState, PlanNote, Signed, Skeleton, type Column } from "./kit";

/* A company page's "Mutual funds that added or cut it" (feat207mf): the funds StratLab reads the monthly portfolios of that held
 * the company at their last month-end, each with its stake and the change in shares since the month before, and those that held
 * it the month before and no longer do. The counts and the largest five for everyone; every fund on Basic and Pro. */

export function FundMovesPanel({ symbol, wrap }: { symbol: string; wrap: (body: React.ReactNode, right?: React.ReactNode) => React.ReactNode }) {
  const [v, setV] = useState<FundMoves | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let live = true;
    setV(null); setError(null);
    api<FundMoves>(`/research/fund-moves/${encodeURIComponent(symbol)}`)
      .then((x) => { if (live) setV(x); })
      .catch((e) => { if (live) setError(e instanceof Error ? e.message : "The fund portfolios couldn't be read."); });
    return () => { live = false; };
  }, [symbol]);

  if (v && !v.available) return wrap(<EmptyState title="No fund's holding to show">None of the mutual funds StratLab reads holds it.</EmptyState>);
  if (error) return wrap(<ErrorState title="The fund portfolios couldn't be read">{error}</ErrorState>);
  if (!v) return wrap(<Skeleton label="Reading the funds' portfolios" lines={3} />);
  // Release 227 (the investor review): dollars under every rupee figure doubled each row for a reader in India; a US reader keeps them
  const rate = homeRegion() === "US" ? v.usd_inr?.rate ?? null : null;
  const month = v.rows[0]?.month ?? v.coverage.houses.find((h) => h.month)?.month ?? null;
  const prev = v.rows.find((r) => r.prev_month)?.prev_month ?? null;
  const cols: Column<FundMove>[] = [
    { key: "f", header: "Fund", rowHeader: true, wrap: true, sortValue: (r) => r.fund,
      cell: (r) => <>{r.id ? <Link className="link" to={`/invest/funds/${r.id}`}>{r.fund}</Link> : r.fund}<span className="k-sub-line">{r.house}{r.category ? ` · ${r.category.replace(/^.*? - /, "")}` : ""}</span></> },
    { key: "p", header: "% of the fund", numeric: true, sortValue: (r) => r.pct, csv: (r) => r.pct, csvHeader: "% of the fund's net assets",
      cell: (r) => <>{r.pct == null ? "–" : `${r.pct.toFixed(2)}%`}{r.prev_pct != null && v.full && <span className="k-sub-line">was {r.prev_pct.toFixed(2)}%</span>}</> },
    ...(v.full ? [{ key: "v", header: "Market value", numeric: true, sortValue: (r: FundMove) => r.value_lakh, csv: (r: FundMove) => r.value_lakh, csvHeader: "Market value (₹ lakh)",
      cell: (r: FundMove) => (r.value_lakh == null ? "–" : <>{inrCompact(fromLakh(r.value_lakh))}{rate ? <span className="k-sub-line">{aboutUsdBig(fromLakh(r.value_lakh), rate)}</span> : null}</>) }] : []),
    { key: "c", header: `Since ${monthName(prev)}`, numeric: true, sortValue: (r) => r.qty_change, csv: (r) => r.qty_change, csvHeader: "Change in shares",
      cell: (r) => <><Signed value={changeSign(r.change)}>{changeWords(r.change, r.qty_change)}</Signed>{r.restated && <span className="k-sub-line">after a bonus or split</span>}</> },
  ];
  const byRule = v.rows.filter((r) => r.by_rule);
  const table = (rows: FundMove[], label: string) => (
    <DataTable csv={v.full ? { name: label } : undefined} label={label} rows={rows} rowKey={(r) => `${r.house}-${r.fund}`} columns={cols} stack
      rowAttrs={(r) => ({ "data-fund-move": r.change })} empty="None of the funds read here holds it by choice." />);
  const right = <Link className="btn quiet sm" to="/invest/funds">All funds</Link>;
  return wrap(
    <div className="k-stack fund-moves">
      <p className="k-small">{movesLine(v.counts, v.held, month)} {housesLine(v.coverage.houses)}</p>
      {table(v.rows.filter((r) => !r.by_rule), `${symbol} in mutual funds`)}
      {!v.full && (v.total_rows ?? 0) > v.rows.length && <PlanNote plan="basic">The {v.rows.length} largest stakes are shown. Every fund of these houses that holds it, added to it, cut it or left it is on the {v.plan_name} plan.</PlanNote>}
      {!!v.by_rule_held && <p className="k-small">{byRuleLine(v.by_rule_held)}</p>}
      {/* Release 225: "48 hold it too" over "(50)": the two that sold out are in the list and said so */}
      {byRule.length > 0 && <Disclosure summary={ruleSummary(byRule.length, v.by_rule_held)}>{table(byRule, `${symbol} in index and arbitrage funds`)}</Disclosure>}
      <CardNote><p>A change is in shares, not in %, since a % moves with the price. {v.coverage.note}</p></CardNote>
    </div>, right);
}
