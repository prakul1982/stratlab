import "./watchlist.css";
import { trendBadge } from "../lib/glance";
import { checkCountsLine } from "../lib/checklistText";
import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../lib/api";
import { useApp } from "../lib/app";
import { inr, marketTz, money, pct, quoteAt, dateOnceIn } from "../lib/format";
import { eyebrowOf } from "../lib/eyebrow";
import { RegionSwitch } from "../components/Research";
import { RouteSeg, WATCH_VIEWS } from "../components/RouteSeg";
import { researchApi, useRegion, type Quote } from "../lib/research";
import { quotesInBatches } from "../lib/investUi";
import { useMarketRefresh } from "../lib/marketLive";
import { CalmHead, FilterBar, Pick } from "../components/viz";
import { Badge, Card, CardHead, Delta, EmptyState, ErrorState, PlanNote, Skeleton, Stat, StatRow } from "../components/kit";

type Row = {
  symbol: string; name: string; problem: string | null; price: number | null; chg: number | null; price_at: string | null; stage: number | null;
  st_up: boolean | null; signal: "fresh" | "st_s2" | "stage2" | null; sector: { symbol: string; name: string; quadrant: string | null } | null;
  red: number | null; amber: number | null; fund_raise: boolean; checks: { pass: number; watch: number; fail: number; na: number } | null;
  fails: string[]; card: { met: number; missed: number; score: number | null } | null; has_read: boolean;
  /** saved before the watchlist checked symbols, and not a listed company or fund (DD-070) */ unknown?: boolean;
};

const QUAD: Record<string, string> = { leading: "Leading", improving: "Improving", weakening: "Weakening", lagging: "Lagging" };   // one neutral style: a quadrant is a fact, not good or bad
const attention = (r: Row) => (r.red ?? 0) * 3 + (r.checks?.fail ?? 0) + (r.fund_raise ? 1 : 0) + (r.card?.score != null && r.card.score < 40 ? 1 : 0);

function Cell({ label, children }: { label: string; children: React.ReactNode }) {
  return <div className="inv-cell"><span className="k-note">{label}</span><div className="k-small">{children}</div></div>;
}

export function InvestorHomePage() {
  const { me } = useApp();
  const pro = !!me?.plan_info?.features?.investor_home;
  const [rows, setRows] = useState<Row[] | null>(null);
  const [at, setAt] = useState<string | null>(null);
  const [total, setTotal] = useState<number | null>(null);
  const [order, setOrder] = useState<"list" | "attention">("attention");
  // ?region= first (the Invest home's "At a glance" link carries the market it shows), else the last one picked
  const [region, pick] = useRegion();
  const [error, setError] = useState<string | null>(null);
  const [tries, setTries] = useState(0);
  const us = region === "US";
  const place = us ? "US" : "India";

  useEffect(() => {
    if (!pro) return;
    let live = true;          // a late answer for the market left behind never lands under this one's tab
    setRows(null); setError(null); setTotal(null);
    api<{ rows: Row[]; as_of?: string | null; total?: number }>(`/research/investor?region=${region}`)
      .then((x) => { if (!live) return; setRows(x.rows); setAt(x.as_of ?? null); setTotal(x.total ?? x.rows.length); })
      .catch((e) => { if (live) setError((e as Error).message); });       // the error card says it; no toast as well
    return () => { live = false; };
  }, [pro, region, tries]);

  // each company's price and day move again each minute while its market trades; the checks, trend and filings beside them are as
  // read (the whole page is a heavy read), and a company whose price does not come keeps its last (LIVE-1)
  useMarketRefresh([region], () => {
    const syms = (rows ?? []).filter((r) => !r.unknown).map((r) => r.symbol);
    void quotesInBatches((s) => researchApi.quotes(region, s), syms, () => undefined).then((got) => {
      setRows((cur) => cur && cur.map((r) => { const q: Quote | null | undefined = got[r.symbol]; return q?.price != null && !q.kept ? { ...r, price: q.price, chg: q.change_pct ?? r.chg, price_at: q.at ?? r.price_at } : r; }));
    });
  }, !!rows?.length && pro);

  const shown = useMemo(() => (rows && order === "attention" ? [...rows].sort((a, b) => attention(b) - attention(a)) : rows), [rows, order]);
  const s2 = rows?.filter((r) => r.stage === 2).length ?? 0;
  const flagged = rows?.filter((r) => (r.red ?? 0) > 0).length ?? 0;
  const leading = rows?.filter((r) => r.sector?.quadrant === "leading").length ?? 0;

  return (
    <div className="k-page">
      <CalmHead eyebrow={eyebrowOf("/research/watchlist")} title="Your watchlist, all in one place" asOf={dateOnceIn(rows ?? error, at)} asOfLabel="Checked" asOfTz={marketTz(region)}
        lede="Trend, sector, checks and promises kept, a card for each company." infoLabel="About this view"
        info={`For each ${place} watchlist company: the price trend, where its sector sits in the rotation, ${us ? "" : "red-flag filings, "}the investor checklist and how well management delivered on past targets. Facts to read, not advice.`}>
        <RegionSwitch region={region} setRegion={pick} short /><RouteSeg label="Watchlist view" views={WATCH_VIEWS} />
      </CalmHead>
      {!pro && me && <PlanNote>Watchlist at a glance is on the Basic plan.</PlanNote>}
      {pro && error && <ErrorState title="The watchlist couldn't be checked" action={{ label: "Try again", onClick: () => setTries((n) => n + 1) }}>{error}</ErrorState>}
      {(pro || !me) && !rows && !error && <Card><Skeleton label="Checking each watchlist company" lines={4} /></Card>}
      {rows && rows.length === 0 && (
        <Card>
          <EmptyState title={`Your watchlist has no ${place} stocks yet`} action={{ label: "Find a company", to: `/research?region=${region}` }}>
            Open a company and press Watch: it shows up here with its trend, sector and checklist.
          </EmptyState>
        </Card>
      )}
      {rows && rows.length > 0 && (
        <>
          <Card>
            <StatRow label="Your watchlist in numbers">
              {/* a saved symbol that is no listed company isn't one of them (DD-070) */}
              <Stat item label="Companies" value={total != null && total > rows.length ? `${rows.filter((r) => !r.unknown).length} of ${total}` : String(rows.filter((r) => !r.unknown).length)} />
              <Stat item label="In Stage 2" value={String(s2)} />
              <Stat item label="Sector leading the market" value={String(leading)} />
              {!us && <Stat item label="With red-flag filings" value={String(flagged)} />}
            </StatRow>
          </Card>
          <FilterBar>
            <Pick label="Order" value={order} fallback="attention" onChange={(v) => setOrder(v as "list" | "attention")} options={[{ value: "attention", label: "Most flags first" }, { value: "list", label: "Watchlist order" }]} />
          </FilterBar>
          {total != null && total > rows.length && (
            <p className="k-small k-muted" data-testid="glance-showing">Showing {rows.length} of {total} {place} watchlist companies, in watchlist order.{" "}
              <Link className="link" to={`/research/watchlist?region=${region}`}>See all {total} on your watchlist</Link></p>
          )}
          <h2 className="sr-only">Each company</h2>
          <div className="glance-cards">{shown!.map((r) => (
            <Card key={r.symbol}>
              {/* the name opens the company page; the deep dive (it counts against the plan) is its own link */}
              <CardHead level={3} title={<Link className="link" to={`/research/${region}/${encodeURIComponent(r.symbol)}`}>{r.name}</Link>}
                actions={<>{r.price != null && <><span className="k-small">{us ? money(r.price, "USD", 2) : inr(r.price, 2)}</span>{r.chg != null && <Delta value={r.chg}>{pct(r.chg, 2)}</Delta>}
                  {r.price_at && <span className="k-note">{quoteAt(r.price_at, marketTz(region))}</span>}</>}
                  {!r.unknown && <Link className="btn quiet sm" to={`/research/${region}/${encodeURIComponent(r.symbol)}?view=analysis`} aria-label={`Full analysis of ${r.name}`}>Full analysis →</Link>}</>} />
              <span className="k-note">{r.symbol}</span>
              {r.problem && <p className="k-note">{r.unknown ? `${r.symbol} is ${r.problem}` : `Company numbers unavailable: ${r.problem}`}</p>}
              <div className="inv-stat-cells">
                <Cell label="Trend">{r.stage == null ? "–" : <>Stage {r.stage} · Supertrend {r.st_up ? "up" : "down"}{trendBadge(r.stage, r.signal) && <> · <Badge tone="plain" dot={false}>{trendBadge(r.stage, r.signal)}</Badge></>}</>}</Cell>
                <Cell label="Sector">{r.sector ? <>{r.sector.name}{r.sector.quadrant && <> · <Badge tone="plain" dot={false}>{QUAD[r.sector.quadrant]}</Badge></>}</> : "–"}</Cell>
                {!us && <Cell label="Filings, last 3 months">{r.red == null ? "–" : r.red ? <span>{r.red} red flag{r.red === 1 ? "" : "s"}</span> : "No red flags"}{r.fund_raise ? " · share issue to raise money filed" : ""}</Cell>}
                <Cell label="Checklist">{r.checks ? checkCountsLine(r.checks) : "–"}</Cell>
                <Cell label="Management report card">{r.card ? `${r.card.met} of ${r.card.met + r.card.missed} targets met` : "Not checked yet"}</Cell>
              </div>
              {r.fails.length > 0 && <p className="k-note">Outside the stated threshold: {r.fails.join(" · ")}</p>}
            </Card>
          ))}</div>
          <p className="k-note inv-text">Checks use fixed rules shown on each company's full analysis. The report card appears once someone has checked that company's past calls. Nothing here is investment advice.</p>
        </>
      )}
    </div>
  );
}
