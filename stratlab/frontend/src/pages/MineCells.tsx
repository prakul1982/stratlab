import { useMemo } from "react";
import { Link } from "react-router-dom";
import type { AlertsPage, AnyAlert } from "../lib/alerts";
import { levelText, lineOf, noneOn, scansOn, sortAlerts, whatShort, type AlertLine } from "../lib/alertPage";
import { useAlertReads } from "../lib/alertReads";
import { fmtDate, inr, pct, price } from "../lib/format";
import { rateOf } from "../lib/holdingsPicture";
import { gainedBy, movedBy, type Mover } from "../lib/mineBoard";
import type { LiveRow } from "../lib/types";
import { Card, CardHead, Skeleton, usePhone } from "../components/kit";
import { BoxRow, FigureTiles, GainBars, Rows, Tag } from "../components/kit/blocks";
import { CardFailed, isFresh, NothingYet, useCardRead, type Holdings } from "./MineHome";

/* My space's cards that came with Release 246: what moved the holdings on the day, the alerts closest to going off, the paper sessions' money, and the funds. */

const signedInr = (v: number) => (v > 0 ? "+" : "") + inr(v);

const total = (v: number | null | undefined) => (v == null ? null : <b className={v > 0 ? "k-up" : v < 0 ? "k-down" : undefined}>{signedInr(v)}</b>);
const bars = (rows: Mover[]) => rows.map((r) => ({ id: r.id, name: r.full, value: r.day, text: signedInr(r.day), pct: r.pct == null ? undefined : pct(r.pct, 1) }));

/** Each holding's part of the day's change and of what was gained since it was bought, the largest first, in rupees, each with its total. The page's own read of the holdings:
 * nothing is asked again. Four rows a box, the rest scroll in it. */
export function MovedCard({ h, tall }: { h: Holdings | null | "failed"; tall: boolean }) {
  const ok = h && h !== "failed" ? h : null;
  const all = useMemo(() => (ok ? movedBy(ok.rows, rateOf(ok.usd_inr), ok.totals.session) : []), [ok]), since = useMemo(() => (ok ? gainedBy(ok.rows, rateOf(ok.usd_inr)) : []), [ok]);
  if (h === null) return <Card testId="mine-moved"><Skeleton label="Reading what moved" lines={tall ? 8 : 4} /></Card>;
  if (ok && !ok.rows.length) return <NothingYet testId="mine-moved" icon="bars" tint="green" name="What moved your money">Each stock's part of the day's change shows here once your holdings are in.</NothingYet>;
  const when = ok && (isFresh(ok) || !ok.totals.session ? "Today" : `On ${fmtDate(ok.totals.session, { year: false })}`), MOST = 8, left = all.length - MOST, high = since.length > 0 ? 184 : undefined;
  return (
    <Card testId="mine-moved">
      <CardHead title="What moved your money" />
      {!ok ? <p className="k-note k-muted mine-say">Your holdings couldn't be read just now.</p> : <>
        <div className="mine-part"><p className="mine-part-h"><span>{when}</span>{all.length > 0 && total(ok.totals.day)}</p>
          {all.length ? <GainBars label="Each holding's part of the day's change, the largest first" testId="mine-moved-bars" rows={bars(all.slice(0, MOST))} scroll={high} /> : <p className="k-note k-muted mine-say">Shows once the day's prices are in.</p>}</div>
        {since.length > 0 && <div className="mine-part"><p className="mine-part-h"><span>Since you bought</span>{total(ok.totals.pnl)}</p>
          <GainBars label="What each holding has gained or lost since you bought it, the largest first" testId="mine-since-bars" rows={bars(since)} scroll={high} /></div>}
        {left > 0 && <p className="k-note">{left} more moved by less. <Link className="link" to="/holdings?show=list">See every holding</Link></p>}
      </>}
    </Card>
  );
}

/** The alerts whose price is closest to its level, as the Alerts page orders them. */
export function AlertsCard({ read: [page, , again] }: { read: ReturnType<typeof useCardRead<{ active: AnyAlert[]; count: number; scans?: AlertsPage["scans"]; ipos?: AlertsPage["ipos"] }>> }) {
  const active = page && page !== "failed" ? page.active : null, { levels, quotes, wait } = useAlertReads(active), phone = usePhone();
  if (page === null) return <Card testId="mine-alerts"><Skeleton label="Reading your alerts" lines={4} /></Card>;
  if (page === "failed") return <CardFailed testId="mine-alerts" title="Alerts closest to going off" what="Your alerts" retry={again} />;
  if (!page.count) return <NothingYet testId="mine-alerts" icon="bell" tint="orange" name={noneOn(page.scans, "No alert is on", page.ipos)} to="/alerts" action="Set an alert">{`${page.scans?.length ? `Your trend scan alerts are on: ${scansOn(page.scans)}. ` : ""}Set one and the ones closest to their level show here.`}</NothingYet>;
  const known = levels && levels !== "failed" ? levels : null;
  const near = sortAlerts((active ?? []).map((a) => lineOf(a, known, quotes?.[`${a.region}:${a.symbol}`])), "near").filter((r) => r.go != null && !r.past).slice(0, 4);
  const says = (r: AlertLine) => `${r.what ? `${phone ? whatShort(r.what) : r.what}, ` : r.a.kind === "price" ? (r.a.op === "above" ? "over " : "under ") : ""}${levelText(r)}`;
  return (
    <Card testId="mine-alerts">
      <CardHead title="Alerts closest to going off" actions={<><span className="k-note">{page.count} on</span><Link className="btn quiet sm" to="/alerts" aria-label="Open your stock alerts">Open</Link></>} />
      {wait ? <Skeleton label="Reading each price" lines={Math.min(4, page.count)} />
        : !near.length ? <p className="k-note k-muted mine-say">None of your alerts has a price level still ahead of it.</p>
        : <Rows label="Your alerts, the closest first" testId="mine-near">{near.map((r) => { const go = Math.abs(r.go!), close = go <= 2; return (
          <BoxRow key={r.id} icon="bell" tint={close ? "orange" : "blue"} name={phone || r.name.length > 28 ? r.a.symbol : r.name} to={`/research/${r.a.region}/${encodeURIComponent(r.a.symbol)}`} value={<span className="nowrap">{go.toFixed(1)}% {r.go! > 0 ? "up" : "down"}</span>}
            /* the bar fills as the price nears its level: empty ten percent away, full at it */
            actions={<span className="mine-bar" data-close={close ? "" : undefined} aria-hidden="true"><progress max={10} value={Math.max(0.4, 10 - go)} /></span>}>{says(r)}</BoxRow>); })}</Rows>}
    </Card>
  );
}

type Overview = { currencies: { currency: string; capital: number; equity: number; pnl: number }[]; sessions: { id: string; open_value: number }[] };
/** The running sessions' money together, as the Paper page adds it up, then a row a session saying whether it holds anything. */
export function PaperFigures({ running }: { running: LiveRow[] }) {
  const [v] = useCardRead<Overview>("/live/overview");
  const got = v && v !== "failed" ? v : null, c = got?.currencies[0], wait = v === null ? "…" : "–", since = running.map((r) => r.started_at).sort()[0], day = (d: string) => fmtDate(d, { year: false });
  const rest = got?.currencies.slice(1).map((x) => `${price(x.equity, x.currency)} in ${x.currency} (${pct((x.pnl / x.capital) * 100, 1)})`) ?? [];
  const holds = (id: string) => { const s = got?.sessions.find((x) => x.id === id); return s ? !!s.open_value : null; }, in_ = running.filter((r) => holds(r.id)).length;
  return <>
    <FigureTiles label="Your paper sessions together" cols={2} tiles={[
      { label: "Worth together", value: c ? price(Math.round(c.equity), c.currency).replace(/\.00$/, "") : wait, note: got ? `${in_} of ${running.length} holding a position` : "fake money, real prices" },
      { label: `Since ${day(since)}`, value: c?.capital ? pct((c.pnl / c.capital) * 100, 1) : wait, tone: c?.pnl ? (c.pnl > 0 ? "up" : "down") : undefined, note: running.length > 1 ? "all of them together" : "on fake money" }]} />
    <Rows label="Running now" testId="mine-paper-rows" scroll={running.length > 2 ? 178 : undefined}>{running.map((r) => { const h = holds(r.id); return (
      <BoxRow key={r.id} icon="candles" tint="purple" name={r.instrument?.symbol ?? r.name} to={`/paper/${encodeURIComponent(r.id)}`} tags={h == null ? undefined : <Tag tint={h ? "green" : "blue"}>{h ? (r.instrument?.type === "EQ" ? "Holding shares" : "Position open") : "Waiting for a signal"}</Tag>}>Running since {day(r.started_at)}</BoxRow>); })}</Rows>
    {rest.length > 0 && <p className="k-note">{rest.join(" · ")}</p>}
  </>;
}

type Funds = { total: { value: number; gain: number; invested_priced?: number; invested: number; held: number; schemes: number } };
/** Your mutual funds, off until switched on in Arrange. */
export function FundsCard() {
  const [v, , again] = useCardRead<Funds>("/money/mutual-funds");
  if (v === null) return <Card testId="mine-funds"><Skeleton label="Reading your funds" lines={4} /></Card>;
  if (v === "failed") return <CardFailed testId="mine-funds" title="Mutual funds" what="Your funds" retry={again} />;
  const t = v.total, base = t.invested_priced ?? t.invested;
  if (!t.schemes) return <NothingYet testId="mine-funds" icon="pie" tint="purple" name="No funds yet" to="/money/mutual-funds" action="Add your funds">What your schemes are worth shows here once you bring in your statement.</NothingYet>;
  return (
    <Card testId="mine-funds">
      <CardHead title="Mutual funds" actions={<Link className="btn quiet sm" to="/money/mutual-funds" aria-label="Open your mutual funds">Open</Link>} />
      <FigureTiles label="Mutual funds" cols={2} tiles={[{ label: "Worth now", value: inr(t.value), note: `${t.held} scheme${t.held === 1 ? "" : "s"}` }, { label: "Gain", value: signedInr(t.gain), tone: t.gain > 0 ? "up" : t.gain < 0 ? "down" : undefined, note: base ? pct((t.gain / base) * 100, 1) : undefined }]} />
    </Card>
  );
}
