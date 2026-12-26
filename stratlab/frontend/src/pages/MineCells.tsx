import { useMemo } from "react";
import { Link } from "react-router-dom";
import type { AnyAlert } from "../lib/alerts";
import { goText, levelText, lineOf, sortAlerts, whatShort } from "../lib/alertPage";
import { useAlertReads } from "../lib/alertReads";
import { fmtDate, inr, pct, price } from "../lib/format";
import { rateOf } from "../lib/holdingsPicture";
import { gainedBy, movedBy } from "../lib/mineBoard";
import type { LiveRow } from "../lib/types";
import { Card, CardHead, Skeleton, Stat, usePhone } from "../components/kit";
import { AxisBars } from "../components/viz";
import { CardFailed, isFresh, useCardRead, type Holdings } from "./MineHome";

/* My space's cards that came with Release 246: what moved the holdings on the day, the alerts closest to going off, the paper sessions' money, and the funds. */

const signedInr = (v: number) => (v > 0 ? "+" : "") + inr(v);

/** Each holding's part of the day's change, the largest first, in rupees. The page's own read of the holdings: nothing is asked again. */
export function MovedCard({ h, tall }: { h: Holdings | null | "failed"; tall: boolean }) {
  const all = useMemo(() => (h && h !== "failed" ? movedBy(h.rows, rateOf(h.usd_inr), h.totals.session) : []), [h]);
  // a few movers leave most of the card beside the chart empty: what each has done since it was bought stands under them (on a phone the card is as tall as its rows)
  const phone = usePhone(), since = useMemo(() => (!phone && all.length > 0 && all.length <= 5 && h && h !== "failed" ? gainedBy(h.rows, rateOf(h.usd_inr)).slice(0, Math.min(4, 8 - all.length)) : []), [phone, all, h]);
  if (h === null) return <Card testId="mine-moved"><Skeleton label="Reading what moved" lines={tall ? 8 : 4} /></Card>;
  const title = "What moved your money on the day", when = h !== "failed" && all.length ? (isFresh(h) || !h.totals.session ? "Today" : fmtDate(h.totals.session, { year: false })) : "", rows = all.slice(0, 8);
  return (
    <Card testId="mine-moved">
      <CardHead title={title} actions={when ? <span className="k-note">{when}</span> : undefined} />
      {rows.length ? <>
        <AxisBars label="Each holding's part of the day's change, the largest first" testId="mine-moved-bars" rows={rows.map((r) => ({ id: r.id, name: r.name, value: r.day, text: signedInr(r.day) }))}
          tip={(id) => { const r = rows.find((x) => x.id === id)!; return <><b>{r.full}</b><span>{r.pct == null ? "" : `${pct(r.pct, 2)} on the day, `}{signedInr(r.day)} for you</span></>; }} />
        {since.length > 0 && <><p className="k-note mine-since">Since you bought</p><AxisBars label="What each holding has gained or lost since you bought it, the largest first" testId="mine-since-bars" rows={since.map((r) => ({ id: r.id, name: r.name, value: r.day, text: signedInr(r.day) }))}
          tip={(id) => { const r = since.find((x) => x.id === id)!; return <><b>{r.full}</b><span>{signedInr(r.day)}{r.pct == null ? "" : ` (${pct(r.pct, 1)})`} since you bought</span></>; }} /></>}
        {all.length > rows.length && <p className="k-note">{all.length - rows.length} more moved by less. <Link className="link" to="/holdings?show=list">See every holding</Link></p>}
      </> : <p className="k-note k-muted mine-say">{h === "failed" ? "Your holdings couldn't be read just now." : h.rows.length ? "Shows once the day's prices are in." : "Each stock's part of the day's change shows here once your holdings are in."}</p>}
    </Card>
  );
}

/** The alerts whose price is closest to its level, as the Alerts page orders them. */
export function AlertsCard({ later }: { later: boolean }) {
  const [page, , again] = useCardRead<{ active: AnyAlert[]; count: number }>(later ? "/alerts" : null);
  const active = page && page !== "failed" ? page.active : null, { levels, quotes, wait } = useAlertReads(active), phone = usePhone();
  if (page === null) return <Card testId="mine-alerts"><Skeleton label="Reading your alerts" lines={4} /></Card>;
  if (page === "failed") return <CardFailed testId="mine-alerts" title="Alerts closest to going off" what="Your alerts" retry={again} />;
  const known = levels && levels !== "failed" ? levels : null;
  const near = sortAlerts((active ?? []).map((a) => lineOf(a, known, quotes?.[`${a.region}:${a.symbol}`])), "near").filter((r) => r.go != null && !r.past).slice(0, 4);
  return (
    <Card testId="mine-alerts">
      <CardHead title="Alerts closest to going off" actions={<>{page.count > 0 && <span className="k-note">{page.count} on</span>}<Link className="btn quiet sm" to="/alerts" aria-label="Open your stock alerts">Open</Link></>} />
      {!page.count ? <p className="k-note k-muted mine-say">No alert is on. <Link className="link" to="/alerts">Set an alert</Link> and the ones closest to their level show here.</p>
        : wait ? <Skeleton label="Reading each price" lines={Math.min(4, page.count)} />
        : !near.length ? <p className="k-note k-muted mine-say">None of your alerts has a price level still ahead of it.</p>
        : <ul className="mine-near">{near.map((r) => <li key={r.id}><Link to={`/research/${r.a.region}/${encodeURIComponent(r.a.symbol)}`}><b>{phone || r.name.length > 28 ? r.a.symbol : r.name}</b></Link><span className="k-note">{r.what ? `${phone ? whatShort(r.what) : r.what} ` : r.a.kind === "price" ? (r.a.op === "above" ? "over " : "under ") : ""}{levelText(r)}</span><b>{goText(r)}</b></li>)}</ul>}
    </Card>
  );
}

type Overview = { currencies: { currency: string; capital: number; equity: number; pnl: number }[]; sessions: { id: string; open_value: number }[] };
/** The running sessions' money together, as the Paper page adds it up. */
export function PaperFigures({ running, note }: { running: LiveRow[]; note: string }) {
  const [v] = useCardRead<Overview>("/live/overview");
  const got = v && v !== "failed" ? v : null, c = got?.currencies[0], wait = v === null ? "…" : "–", since = running.map((r) => r.started_at).sort()[0];
  const rest = got?.currencies.slice(1).map((x) => `${price(x.equity, x.currency)} in ${x.currency} (${pct((x.pnl / x.capital) * 100, 1)})`) ?? [];
  return <>
    <div className="mine-figs">
      <Stat label="Running now" value={running.length} />
      <Stat label="Together" value={c ? price(Math.round(c.equity), c.currency).replace(/\.00$/, "") : wait} />
      <Stat label={`Since ${fmtDate(since, { year: false })}`} value={c?.capital ? pct((c.pnl / c.capital) * 100, 1) : wait} tone={c?.pnl ? (c.pnl > 0 ? "up" : "down") : undefined} />
      <Stat label="Holding a position" value={got ? `${got.sessions.filter((s) => s.open_value).length} of ${running.length}` : wait} />
    </div>
    <p className="k-note">{[note, ...rest].filter(Boolean).join(" · ")}</p>
  </>;
}

type Funds = { total: { value: number; gain: number; invested_priced?: number; invested: number; held: number; schemes: number } };
/** Your mutual funds, off until switched on in Arrange. */
export function FundsCard() {
  const [v, , again] = useCardRead<Funds>("/money/mutual-funds");
  if (v === null) return <Card testId="mine-funds"><Skeleton label="Reading your funds" lines={4} /></Card>;
  if (v === "failed") return <CardFailed testId="mine-funds" title="Mutual funds" what="Your funds" retry={again} />;
  const t = v.total, base = t.invested_priced ?? t.invested;
  if (!t.schemes) return <Card testId="mine-funds"><CardHead title="Mutual funds" /><Stat label="Worth now" value="No funds yet" note="What your schemes are worth shows here once you bring in your statement." /><div><Link className="btn sm" to="/money/mutual-funds">Add your funds</Link></div></Card>;
  return (
    <Card testId="mine-funds">
      <CardHead title="Mutual funds" actions={<Link className="btn quiet sm" to="/money/mutual-funds" aria-label="Open your mutual funds">Open</Link>} />
      <Stat label={`Worth now · ${t.held} scheme${t.held === 1 ? "" : "s"}`} value={inr(t.value)} note={<b className={t.gain > 0 ? "k-up" : t.gain < 0 ? "k-down" : undefined}>{signedInr(t.gain)}{base ? ` (${pct((t.gain / base) * 100, 1)})` : ""}</b>} />
    </Card>
  );
}
