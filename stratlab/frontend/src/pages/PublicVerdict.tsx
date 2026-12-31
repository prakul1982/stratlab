import { useEffect, useState } from "react";
import { withBrand } from "../content/seo";
import { publicGet, type ApiError } from "../lib/http";
import { asDate, money, monthShort, pct, TF_NAME } from "../lib/format";
import { upDown, checkTone, readablePoints } from "../lib/tradeUi";
import type { CheckStatus, Stats, VerdictKind } from "../lib/types";
import { XYChart } from "../components/Charts";
import { moneyCompact } from "../lib/chartFormat";
import { checksRun } from "../lib/shareText";
import { PublicFrame } from "../components/PublicFrame";
import { PublicAd } from "../components/AdUnit";
import { STATUS_NAME } from "../components/ui";
import { Card } from "../components/kit/Card";
import { Box, BoxRow, Rows, type IconName, type Tint } from "../components/kit/blocks";
import { PubBoxes } from "../components/pub/PubBoxes";
import "../components/pub/rules.css";
import { DataTable, type Column } from "../components/kit/DataTable";
import { FactTable } from "../components/kit/FactTable";
import { ErrorState, Skeleton } from "../components/kit/States";
import { DemergerNote, type DemergerSaid } from "../components/DemergerNote";
import "./trade/trade.css";

/* /verdict/:token: a verdict someone shared, readable without an account. Built from the kit (components/kit). */

interface Snapshot {
  name: string; question: string; instrument: { symbol: string; name?: string; market?: string; currency?: string; type?: string };
  tf: string; range: { from: string; to: string } | null; side: string; created_at: string;
  verdict: { verdict: VerdictKind; headline: string; summary: string; passed: number; total: number;
    checks: { id: string; title: string; status: CheckStatus; detail: string }[] };
  stats: Stats; series: { t: string[]; equity: (number | null)[]; buy_hold: (number | null)[]; split: number | null; indexed?: boolean };
  group: { name: string; max_open: number; members: { symbol: string; trades: number; win: number | null; buy_hold: number | null }[] } | null;
  /** the link keeps its own card picture (/v/<token>.png) */
  image?: boolean;
  demerger_note?: DemergerSaid | null;
}
type Member = NonNullable<Snapshot["group"]>["members"][number];

/** auto105 (loop 2): the way in from a shared verdict: /new, where a visitor tries one idea with no sign-in (Gate's guest try), and the visit
 *  is said to have come from a shared link (?from=share, kept for the sign-up). */
const TRY = "/new?from=share";

/** A check's drawing, by how it came out. */
const MARK: Record<string, [IconName, Tint]> = { ok: ["check", "green"], warn: ["warn", "orange"], bad: ["warn", "red"], plain: ["clock", "grey"] };

const d = (iso: string) => { const t = asDate(iso); return `${monthShort(t)} ${t.getFullYear()}`; };

/** True the first time this tab finds a link gone (then it is sent to the shared address's real 404), false after. */
function goneOnce(token: string): boolean {
  try {
    const k = `stratlab.gone.${token}`;
    if (sessionStorage.getItem(k)) return false;
    sessionStorage.setItem(k, "1");
    return true;
  } catch { return false; }       // no storage: say it here instead of risking a loop
}

/** A verdict someone shared: readable without an account, with no rules and no owner details. */
export function PublicVerdict({ token }: { token: string }) {
  const [snap, setSnap] = useState<Snapshot | null>(null);
  const [gone, setGone] = useState<string | null>(null);
  useEffect(() => {
    publicGet<Snapshot>(`/public/v/${encodeURIComponent(token)}`).then(setSnap).catch((e: ApiError) => {
      // a link turned off (or never made) goes to the shared address itself, which answers with a real 404 (DA-035: this page
      // said "isn't available" with a 200); once per link, so a stale copy of that address can never send it round in a loop
      if (e.status === 404 && goneOnce(token)) { location.replace(`/v/${encodeURIComponent(token)}`); return; }
      setGone(e.message); document.title = withBrand("Verdict not available");
    });
  }, [token]);

  const v = snap?.verdict;
  const cur = snap?.instrument.currency || (snap?.instrument.market === "IN" ? "INR" : "");
  useEffect(() => {
    if (!snap) return;
    document.title = withBrand(`${snap.verdict.headline} ${snap.name}`);
    // the address bar shows the shared address, whose preview is this verdict's own card: a copy of /verdict/… previewed as the
    // site's generic picture (DA-034). The page names the card as its picture too, for a reader that runs the page.
    const shared = `/v/${encodeURIComponent(token)}`;
    try { if (location.pathname !== shared) history.replaceState(history.state, "", shared + location.search + location.hash); } catch { /* not allowed here */ }
    if (snap.image) {
      const img = `${location.origin}${shared}.png`;
      for (const [attr, key] of [["property", "og:image"], ["name", "twitter:image"]] as const) document.head.querySelector(`meta[${attr}="${key}"]`)?.setAttribute("content", img);
    }
  }, [snap, token]);

  const cols: Column<Member>[] = [
    { key: "sym", header: "Symbol", rowHeader: true, cell: (m) => <b>{m.symbol}</b> },
    { key: "n", header: "Trades", numeric: true, cell: (m) => m.trades },
    { key: "win", header: "Win rate", numeric: true, cell: (m) => (m.win == null ? "–" : `${m.win}%`) },
    { key: "bh", header: "Buy and hold", numeric: true, cell: (m) => (m.buy_hold == null ? "–" : <span className={upDown(m.buy_hold)}>{pct(m.buy_hold)}</span>) },
  ];

  return (
    <PublicFrame action={<a className="btn outline sm" href={TRY}>Test your own idea free</a>}>
        {!snap && !gone && <Card><Skeleton label="Opening the verdict" /></Card>}
        {gone && (
          <ErrorState title="This verdict isn't available" action={{ label: "See what StratLab does", to: "/" }}>
            {/* the API's own words: "This link was turned off or never existed." (R11C-015) */}
            {gone || "This link was turned off or never existed."}
          </ErrorState>
        )}
        {snap && v && (
          <>
            <div className="k-stack">
              <span className="k-eyebrow">
                {/* a notebook is often named by its share already: said once */}{[snap.name, snap.group ? `${snap.group.name} (${snap.group.members.length})` : snap.name.includes(snap.instrument.symbol) ? "" : snap.instrument.symbol].filter(Boolean).join(" · ")} · {TF_NAME[snap.tf] ?? snap.tf} candles
                {snap.range ? ` · ${d(snap.range.from)} – ${d(snap.range.to)}` : ""}
              </span>
              <h1 className={`verdict-head pub-head ${v.verdict}`}>{readablePoints(v.headline)}</h1>
              <DemergerNote note={snap.demerger_note} />
              {snap.question && <p className="k-small k-muted">The question: {snap.question}</p>}
            </div>

            <Box title="Return after costs" note={`${checksRun(v)} honesty checks · ${v.passed} passed`}>
              <div className="pr-two">
              <div className="pr-main">
              {snap.series.t.length > 1 && (
                <XYChart ariaLabel="Strategy against buy and hold" height={240} split={snap.series.split} times={snap.series.t} compare
                  splitNotes={["built on these years", "kept unseen while it was built"]}
                  format={(x) => snap.series.indexed ? `${x.toFixed(1)} (from 100)` : money(x, cur)}
                  axisFormat={(x) => snap.series.indexed ? x.toFixed(0) : moneyCompact(x, cur ?? "USD")}
                  series={[{ id: "strategy", label: "Strategy", values: snap.series.equity, color: "var(--ink)", width: 2 },
                    { id: "hold", label: "Buy and hold", values: snap.series.buy_hold, color: "var(--muted)", width: 1.5, dash: "5 4" }]} />
              )}
              {/* LIVE3-013: the headline says the result, the chart shows it, the figures are one table, and the explanation is folded under it
                  (it came as a paragraph before the chart, and the figures as tiles) */}
              <FactTable label="Results after costs" itemHead="Measure" figureHead="Total" numeric rows={[
                { id: "ret", k: "This strategy, after costs", v: <span className={upDown(snap.stats.ret)}>{pct(snap.stats.ret)}</span> },
                { id: "hold", k: "Buy and hold, same dates", v: <span className={upDown(snap.stats.buy_hold_ret)}>{pct(snap.stats.buy_hold_ret)}</span> },
                ...(snap.stats.buy_hold_matched_ret != null ? [{ id: "hold-m", k: "Buy and hold, same capital in use", v: <span className={upDown(snap.stats.buy_hold_matched_ret)}>{pct(snap.stats.buy_hold_matched_ret)}</span> }] : []),
                { id: "mdd", k: "Worst fall", v: <span className="k-down">{pct(snap.stats.mdd)}</span> },
                ...(snap.stats.buy_hold_mdd != null ? [{ id: "hold-mdd", k: "Buy and hold's worst fall", v: <span className="k-down">{pct(snap.stats.buy_hold_mdd)}</span> }] : []),
                { id: "trades", k: "Trades", v: String(snap.stats.n) },
              ]} />
              </div>
              <section aria-label="The honesty checks"><Rows label="The honesty checks">
                {v.checks.map((c) => { const [icon, tint] = MARK[checkTone(c.status)] ?? MARK.plain; return <BoxRow key={c.id} icon={icon} tint={tint} name={c.title} value={STATUS_NAME[c.status]} tone={c.status === "pass" ? "up" : undefined}>{c.detail}</BoxRow>; })}
              </Rows></section>
              </div>
              {(v.summary || snap.group) && <PubBoxes cols={2} label="More on this result" boxes={[
                ...(v.summary ? [{ id: "result-means", icon: "info" as const, tint: "purple" as const, name: "What the result means", what: "The checks' own sentence", testId: "verdict-why", body: <p className="k-small">{readablePoints(v.summary)}</p> }] : []),
                ...(snap.group ? [{ id: "members", icon: "list" as const, tint: "blue" as const, name: `${snap.group.name}: member by member`, count: snap.group.members.length, what: "Trades, win rate and holding, for each", body: <DataTable label="Group members" columns={cols} rows={snap.group.members} rowKey={(m) => m.symbol} /> }] : []),
              ]} />}
            </Box>

            <Box title="Is your idea real, or just lucky?" label="Test your own idea">
              <p className="k-small k-muted">Try one of StratLab's well-known rule sets on a stock now, no sign-in needed, or describe your own in plain words with a free account. StratLab tests it on years of real prices, after real costs, and runs the same four honesty checks.</p>
              <div className="pr-acts"><a className="btn" href={TRY}>Test your own idea free</a></div>
            </Box>
            <p className="k-note">Shared from StratLab. Research and paper trading only: past results don't predict future returns, and this isn't investment advice. The strategy's rules are private to the person who shared it.</p>
            {/* ADS-1: after the closing note, clear of the "Test your own idea" button; nothing while ads are off */}
            <PublicAd />
          </>
        )}
    </PublicFrame>
  );
}
