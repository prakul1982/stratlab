import { NoBreak } from "../components/NoBreak";
import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { api } from "../lib/api";
import { useApp } from "../lib/app";
import { asOf, dayIn, firstName, inr, inrCompact, inrCompactSteady, pct, price, signCls, signedInrCompact } from "../lib/format";
import { mergeLiveNetWorth, netWorthDelta, pricedMarkets, restatedNote, sinceNote } from "../lib/networth";
import { inWords, marketState } from "../lib/marketHours";
import { usTodayNote } from "../lib/marketStamps";
import { useMinute } from "../lib/clock";
import { useLiveRefresh } from "../lib/liveRefresh";
import { useMarketsLive } from "../lib/marketLive";
import { moverDay, useComingUpAll, type Up } from "../lib/mine";
import { homeRegion } from "../lib/homeMarket";
import { cleanTiles, tilesFor } from "../lib/mineTiles";
import type { AnyAlert } from "../lib/alerts";
import { ownedParts } from "../lib/owned";
import { fmtDate } from "../lib/format";
import { CARDS, DEFAULT_LAYOUT, cleanLayout, slotSpans, type CardId, type Layout } from "../lib/mineLayout";
import { usePersisted } from "../lib/persist";
import { keepMovers, readKeptMovers } from "../lib/mineMovers";
import { useAfterPaint } from "../lib/defer";
import { researchApi, useWatchlist, type Quote, type Region } from "../lib/research";
import { greetingAt, greetingZone, hourIn } from "../lib/greeting";
import type { LiveRow } from "../lib/types";
import { Card, CardHead, Delta, EmptyState, ErrorState, ScrollList, Skeleton, Spark, usePhone } from "../components/kit";
import { EmptyBox, FigureTiles, ShareBoxes, SplitBar, type IconName, type Tint } from "../components/kit/blocks";
import { DayList } from "../components/DayList";
import { CalmHead, cutSpan, isSpan, Lines, PictureWait, PopButton, SpanPick } from "../components/viz";
import { Lens } from "../components/Icons";
import { between, daysOf, rateOf, type HoldHistory, type HoldRow } from "../lib/holdingsPicture";
import { offeredRanges } from "../lib/range";
import { moveOf, rowOf, type WatchFacts } from "../lib/watchPage";
import { AlertsCard, FundsCard, MovedCard, PaperFigures } from "./MineCells";
import { MarketsCard } from "./MineMarkets";
import "./minehome.css";
import { FirstSteps } from "../components/FirstSteps";
import { PromoCountdown } from "../components/PromoCountdown";
import { FreeChangeNotice } from "../components/FreeChangeNotice";
import { PlanInline } from "../components/PlanInterest";
import { notRunning } from "../lib/tradeUi";
import { SavedList } from "../components/SavedSearches";
import { useSaved } from "../lib/saved";


/* /mine: "My space", the person's own home. Every figure is read from what the app already has (net worth, holdings, paper
 * sessions, the markets, the calendars, the watchlist); a card with nothing to show says so and offers the next step.
 * 29 Dec 2026 (approved): each card stands on its own with outlined boxes in it, and one with nothing yet is a slim dashed box with its button.
 * Cards can be hidden, reordered and given a whole row with "Arrange"; the choice is kept on the account, so a phone and a laptop show the
 * same My space (DI-006), and the cards are drawn in that order (DI-005). */

const LAYOUT_KEY = "stratlab.mine.cards";

// in India's time for someone who follows the Indian market, else their own (lib/greeting) (R5O-031)
const zone = () => { let z: string | undefined; try { z = Intl.DateTimeFormat().resolvedOptions().timeZone; } catch { /* old browser */ } return greetingZone(homeRegion(), z); };
const greeting = () => greetingAt(hourIn(zone()));
const ownZone = () => { try { return Intl.DateTimeFormat().resolvedOptions().timeZone; } catch { return undefined; } };
// the day in India for someone who follows the Indian market says so when their own clock is elsewhere, beside the banner's
// "your time" (DI-011: "Sunday, 25 October" over "Sat 21:00 your time")
const dateLine = () => new Date().toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long", timeZone: zone() }).replace(",", "");
const abroad = () => (zone() === "Asia/Kolkata" && ownZone() && ownZone() !== "Asia/Kolkata" && ownZone() !== "Asia/Calcutta" ? " in India" : "");
/** A long explanation shows its first sentence whole (the rest is in the tooltip and the calendar), not cut mid-sentence with "…" (VR1-003). */
const firstSentence = (t: string) => { const m = t.length > 110 ? t.match(/^.{20,}?[.!?](?=\s)/) : null; return m ? m[0] : t; };

const PENDING_KEY = `${LAYOUT_KEY}:pending`;
const pendingStamp = () => { try { return localStorage.getItem(PENDING_KEY); } catch { return null; } };

export function MineHome() {
  const { setSpace, session, markets, me, savePrefs } = useApp();
  useEffect(() => { setSpace("mine", false); }, []);   // eslint-disable-line react-hooks/exhaustive-deps
  // the account's layout; this browser's copy (kept from before, and while the account loads) until one is saved there
  const [raw, setRaw] = usePersisted<Layout>(LAYOUT_KEY, DEFAULT_LAYOUT);
  const saved = me?.prefs?.mine;
  const home = me?.prefs?.market ?? homeRegion();      // the market picked in Settings leads here too
  // a change not yet confirmed by the account (the page closed or reloaded while it was being sent) is this browser's to keep: it
  // wins over the account's older copy and is sent again, instead of the older layout coming back (e2e mine-home: four quick moves,
  // then a reload, showed the third)
  const [pending, setPending] = useState(() => pendingStamp() != null);
  const layout = useMemo(() => cleanLayout(pending ? raw : (saved ?? raw)), [pending, saved, raw]);
  const sendLayout = (next: Layout) => {
    const stamp = String(Date.now());
    try { localStorage.setItem(PENDING_KEY, stamp); } catch { /* private mode: the account's copy decides */ }
    setPending(true);
    void savePrefs({ mine: next }, true).then((ok) => {
      if (ok && pendingStamp() === stamp) { try { localStorage.removeItem(PENDING_KEY); } catch { /* private mode */ } setPending(false); }
    });
  };
  const resent = useRef(false);
  useEffect(() => {
    if (pending && me && !resent.current) { resent.current = true; sendLayout(cleanLayout(raw)); }
  }, [pending, me]);   // eslint-disable-line react-hooks/exhaustive-deps
  const [customise, setCustomise] = useState(false), phone = usePhone();
  // the calendars (the money calendar, market events, results) are below the first screen: they are read once the page has
  // painted, so the net worth, holdings and prices at the top get the connections first (R9R-010)
  const later = useAfterPaint();
  // SCROLL (owner, 21 Nov): every dated row, scrolling inside the card (kit ScrollList), not the first six and a count of the rest
  const [coming, comingAgain] = useComingUpAll(later);
  const first = firstName(session?.user?.user_metadata as Record<string, unknown> | undefined);
  let shown = layout.order.filter((id) => !layout.hidden.includes(id));

  // the holdings are read once for the card, for what moved them and for the line under the date
  const holds = useHoldings(shown.includes("pnl") || shown.includes("moved"), me?.id), h = holds.h !== "failed" ? holds.h : null;

  // the other cards that can be empty are read here too: an empty one is a slim box, and the board gives it its place from the start
  const nw = useCardRead<NwView>(shown.includes("networth") ? "/money/net-worth" : null), alerts = useCardRead<{ active: AnyAlert[]; count: number }>(shown.includes("alerts") && later ? "/alerts" : null), paper = useCardRead<LiveRow[]>(shown.includes("paper") ? "/live/sessions" : null);

  const now = useMinute();
  const [slow, setSlow] = useState(false);
  useEffect(() => { const t = window.setTimeout(() => setSlow(true), 4000); return () => window.clearTimeout(t); }, []);       // a watchlist or the markets that can't be read don't hold the page back
  // one line: when the market opens or closes. The next dates are the first rows of "Coming up" right below, so they are not said twice
  // (VR1-003: the heading line repeated the first two rows)
  const lede = useMemo(() => {
    const m = markets.find((x) => x.id === home), who = home === "US" ? "US" : "Indian";
    const st = m && m.status !== "soon" ? marketState(m, new Date(now)) : null;     // the same minute the line counts from
    if (st && !st.offline) {
      const mins = st.change ? (st.change.getTime() - now) / 60000 : null;
      if (st.open && mins !== null) return `${who} markets close in ${inWords(mins)}.`;
      if (st.closedFor) return `${who} markets are closed ${st.closedFor === "weekend" ? "for the weekend" : "today for a holiday"}${mins !== null ? `, and open in ${inWords(mins)}` : ""}.`;
      if (mins !== null) return `${who} markets open in ${inWords(mins)}.`;
    }
    return markets.length || slow ? "Your money, the markets and what is coming up, in one place." : "Reading the markets…";       // one line, as what follows
  }, [markets, now, slow, home]);

  const change = (next: Layout) => { setRaw(next); sendLayout(next); }, tiles = useMemo(() => (layout.tiles ? cleanTiles(layout.tiles) : tilesFor(home)), [layout, home]);
  const cardFor = (id: CardId) => ({
    networth: <NetWorthCard read={nw} />, pnl: <PnlCard {...holds} later={later} />, moved: <MovedCard h={holds.h} tall={!!holds.tall} />, alerts: <AlertsCard read={alerts} />, funds: <FundsCard />, paper: <PaperCard read={paper} />, markets: <MarketsCard later={later} tiles={tiles} onTiles={(t) => change({ ...layout, tiles: t })} />, coming: <ComingCard rows={coming} retry={comingAgain} />, watch: <WatchCard later={later} />,
    saved: <SavedList id="mine-saved" title="Saved searches and reads" />,
  })[id];
  // each card's width from its place in the chosen order, so the grid keeps that order with no gaps (DI-005)
  // VR6-010: an empty watchlist is one short message: it takes its own row (Coming up widens to fill the one before), instead of standing
  // beside six dated rows with 230px of nothing under it. Until the list is read the two keep sharing the row.
  const { items: watchItems } = useWatchlist();
  // whether it was empty when last seen here, so the board opens in its own shape while the list is read; the first visit in a browser waits for it
  const uid = me?.id, noWatch = watchItems ? !watchItems.length : watchBefore(uid);
  useEffect(() => { if (watchItems && uid) try { localStorage.setItem(WATCH_KEY, `${uid}:${watchItems.length ? 1 : 0}`); } catch { /* private mode: asked again next time */ } }, [watchItems, uid]);
  // SCROLL (owner, 21 Nov): Coming up and the watchlist side by side are the same height whatever their lengths: each list scrolls inside its
  // card, and a long one gives way to a neighbour that fits (kit ScrollList). This replaces LIVE1C-091 / LIVE21B-003's "as many dated rows as
  // watchlist rows".
  // R19: the saved searches and reads take their place only once there is one (no empty card for everyone else)
  const { items: savedItems } = useSaved();
  if (!savedItems?.length) shown = shown.filter((id) => id !== "saved");
  // the cards with nothing in them: as read, else as this browser last knew them
  const was = emptyBefore(uid), none = (id: CardId, v: unknown, empty: () => boolean): CardId[] => ((v === null || v === "failed" ? !!was?.includes(id) : empty()) ? [id] : []);
  const short: CardId[] = [...(holds.tall === false && holds.h !== "failed" ? ["pnl", "moved"] as CardId[] : []), ...(noWatch ? ["watch"] as CardId[] : []), ...none("alerts", alerts[0], () => !(alerts[0] as { count: number }).count),
    ...none("paper", paper[0], () => !(paper[0] as LiveRow[]).length), ...none("networth", nw[0], () => !(nw[0] as NwView).assets.length && !(nw[0] as NwView).liabilities.length)];
  const allRead = nw[0] !== null && alerts[0] !== null && paper[0] !== null, shortText = short.join();
  useEffect(() => { if (allRead && uid) try { localStorage.setItem(EMPTY_KEY, `${uid}:${shortText}`); } catch { /* private mode: asked again next time */ } }, [allRead, uid, shortText]);
  const waits = (["alerts", "paper", "networth"] as const).some((id) => shown.includes(id) && { alerts, paper, networth: nw }[id][0] === null) && was === null && !slow;
  const spans = slotSpans(shown, noWatch ? ["coming", ...(layout.wide ?? [])] : layout.wide, short);
  const day = h?.rows.length ? h.totals.day : null;

  return (
    <div className="space-home mine" data-testid="mine-home">
      <CalmHead eyebrow={`${greeting()}${first ? `, ${first}` : ""}${abroad() && ` · the date${abroad()}`}`} title={dateLine()} lede={`${lede}${!phone && day && markets.length ? ` Your shares ${day > 0 ? "rose" : "fell"} ${inr(Math.abs(day))} ${isFresh(h!) ? "today" : "in the last session"}.` : ""}`}>
        <PopButton label="Arrange My space" text="Arrange" wide testId="mine-arrange" at={[customise, setCustomise]}><CustomisePanel layout={layout} onChange={change} onDone={() => {
          // closed with Done: focus goes back to the Arrange button, not to the top of the page
          setCustomise(false);
          requestAnimationFrame(() => document.querySelector<HTMLButtonElement>('[data-testid="mine-arrange"]')?.focus());
        }} /></PopButton>
        <Link className="viz-pick pop-btn" data-filled="" to="/research"><Lens size={16} />Look up a company</Link>
      </CalmHead>
      {/* one line with the next step, so the first screen holds the person's own numbers (LIVE1B-086: a 375px checklist came first); the whole list is on each space's home */}
      <FreeChangeNotice line /><PromoCountdown /><FirstSteps compact />
      {shown.length === 0 ? (
        <EmptyState title="Every card is hidden" action={{ label: "Show the cards", onClick: () => { change({ ...DEFAULT_LAYOUT, tiles: layout.tiles }); } }}>Use Arrange to choose what My space shows.</EmptyState>
      ) : holds.tall === null || waits || (noWatch === null && shown.includes("watch") && !slow) ? (
        // the first visit in this browser: the board waits for the holdings, so nothing under them moves when they turn out to be many or none
        <Card className="mine-first"><Skeleton label="Opening My space" lines={6} /></Card>
      ) : (
        <div className="mine-grid mine-card" data-arrange="off">
          {shown.map((id) => <div key={id} className="mine-slot" data-card={id} data-span={spans[id]}>{cardFor(id)}</div>)}
        </div>
      )}
    </div>
  );
}

/* ---------- customise ---------- */
function CustomisePanel({ layout, onChange, onDone }: { layout: Layout; onChange: (l: Layout) => void; onDone: () => void }) {
  const label = (id: CardId) => CARDS.find((c) => c.id === id)!.label;
  const move = (id: CardId, by: -1 | 1) => {
    const i = layout.order.indexOf(id), j = i + by;
    if (j < 0 || j >= layout.order.length) return;
    const order = [...layout.order];
    [order[i], order[j]] = [order[j], order[i]];
    onChange({ ...layout, order });
  };
  const toggle = (id: CardId) => onChange({ ...layout, hidden: layout.hidden.includes(id) ? layout.hidden.filter((x) => x !== id) : [...layout.hidden, id] });
  const larger = (id: CardId) => onChange({ ...layout, wide: layout.wide?.includes(id) ? layout.wide.filter((x) => x !== id) : [...(layout.wide ?? []), id] });
  return (
    <div id="mine-customise">
      <p className="k-note">Choose which cards show, in your order, and which take a whole row on a wide screen. It is kept with your account, so your phone and laptop show the same My space.</p>
      <ul className="mine-custom">
        {layout.order.map((id, i) => (
          <li key={id}>
            <label className="k-check"><input type="checkbox" checked={!layout.hidden.includes(id)} onChange={() => toggle(id)} /> {label(id)}</label>
            <span className="mine-move">
              {id !== "markets" && id !== "saved" && <button type="button" className="btn quiet sm mine-larger" aria-pressed={!!layout.wide?.includes(id)} aria-label={`${label(id)} on a whole row`} onClick={() => larger(id)}>Whole row</button>}
              <button type="button" className="btn quiet sm" aria-label={`Move ${label(id)} up`} disabled={i === 0} onClick={() => move(id, -1)}>↑</button>
              <button type="button" className="btn quiet sm" aria-label={`Move ${label(id)} down`} disabled={i === layout.order.length - 1} onClick={() => move(id, 1)}>↓</button>
            </span>
          </li>
        ))}
      </ul>
      <div className="mine-custom-end"><button type="button" className="btn quiet sm" onClick={() => onChange({ ...DEFAULT_LAYOUT, tiles: layout.tiles })}>Reset</button><button type="button" className="btn sm" onClick={onDone}>Done</button></div>
    </div>
  );
}

/** Release 225: a card whose read failed says so and offers it again. It said "Nothing added yet", "No holdings yet" or "None running" to people
 * who had them, for the seconds a release or a busy source answered with an error. */
export function CardFailed({ testId, title, what, retry }: { testId: string; title: string; what: string; retry: () => void }) {
  return (
    <Card testId={testId}>
      <CardHead title={title} />
      <ErrorState title={`${what} couldn't be opened`} action={{ label: "Try again", onClick: retry }}>Nothing was changed.</ErrorState>
    </Card>
  );
}

/** One read for a card: null while it is on its way, "failed" when it didn't come back, with a way to ask again. */
export function useCardRead<T>(path: string | null): [T | null | "failed", (f: (cur: T | null | "failed") => T | null | "failed") => void, () => void] {
  const [v, setV] = useState<T | null | "failed">(null);
  const [tries, setTries] = useState(0);
  useEffect(() => {
    if (!path) return;
    let live = true;
    api<T>(path).then((x) => { if (live) setV(x as never); }).catch(() => { if (live) setV("failed"); });
    return () => { live = false; };
  }, [path, tries]);
  return [v, setV as never, () => { setV(null); setTries((n) => n + 1); }];
}

/* ---------- net worth ---------- */
type NwView = {
  as_of: string; totals: { assets: number; liabilities: number; net: number; partial?: string[] | null }; assets: unknown[]; liabilities: unknown[];
  history: { d: string; net: number; partial?: string[]; added?: number; m?: number }[] | null; history_allowed: boolean; valuation?: number;
  allocation?: { class: string; value: number }[];
};

/** A card with nothing in it yet: one slim dashed box with the button that brings it (the owner's approval, 29 Dec 2026). */
export function NothingYet({ testId, icon, tint, name, children, to, action, also }: { testId: string; icon: IconName; tint: Tint; name: string; children: string; to?: string; action?: string; /** the page the card is of, when the button goes elsewhere */ also?: ReactNode }) {
  return <div className="mine-none" data-testid={testId}><EmptyBox icon={icon} tint={tint} name={<span role="heading" aria-level={2}>{name}</span>} action={to ? <>{also}<Link className="btn sm" to={to}>{action}</Link></> : undefined}>{children}</EmptyBox></div>;
}

function NetWorthCard({ read: [v, setV, again] }: { read: ReturnType<typeof useCardRead<NwView>> }) {
  // the values again each minute while a market trades: only what moves with prices (the server leaves out the history and the
  // deposits' tax), merged into the page as it is; a read that fails changes nothing (LIVE-1)
  const live = useMarketsLive(v !== null && v !== "failed" ? pricedMarkets(v.assets as { kind: string; basis?: string }[]) : []);
  useLiveRefresh(live, () => {
    api<Partial<NwView>>("/money/net-worth?live=true").then((x) => setV((cur) => (cur && cur !== "failed" ? mergeLiveNetWorth(cur, x) : cur))).catch(() => undefined);
  });
  if (v === null) return <Card testId="mine-networth"><Skeleton label="Adding up what you own" lines={5} /></Card>;
  if (v === "failed") return <CardFailed testId="mine-networth" title="Net worth" what="Your net worth" retry={again} />;
  if (v.assets.length + v.liabilities.length === 0) return <NothingYet testId="mine-networth" icon="wallet" tint="green" name="Net worth, nothing added yet" to="/money/net-worth" action="Add what you own">What you own minus what you owe shows here once you add your stocks, funds, deposits and loans.</NothingYet>;
  const hist = v.history ?? [];
  // as on the Net worth page: the change is against the latest complete snapshot from before today, none while the live
  // total is partial; the chart leaves out partial snapshots, which read as falls
  const whole = hist.filter((h) => !h.partial?.length);
  // RC2B-001: the page's rule exactly: a snapshot valued another way is no start for the change, and the note says why
  const move = netWorthDelta(v.totals.net, v.totals.partial, hist, undefined, v.valuation);
  const diff = move ? move.change : null;
  const restated = move ? null : restatedNote(hist, v.valuation, (d) => asOf(d) ?? d);
  const parts = ownedParts(v.allocation ?? [], 4), owes = v.totals.liabilities > 0, day = (d: string) => asOf(d) ?? d;
  return (
    <Card testId="mine-networth">
      <CardHead title="Net worth" actions={<><Link className="btn quiet sm" to="/money/net-worth" aria-label="Open net worth">Open</Link></>} />
      <div className="mine-nw">
        <FigureTiles label="Net worth" cols={1} tiles={[{ label: `Worth on ${asOf(v.as_of) ?? "today"}`, value: inrCompactSteady(v.totals.net), on: true, note: diff !== null ? <><Delta value={diff}>{signedInrCompact(diff)}</Delta> {move && sinceNote(move, day, inrCompact)}</> : restated ?? "What you own minus what you owe" }]} />
        {parts.length > 0 && <div className="mine-part"><p className="k-note">{owes ? <>What you own, {inrCompact(v.totals.assets)}. You owe {inrCompact(v.totals.liabilities)}.</> : "What it is made of"}</p>
          <SplitBar parts={parts} label="What you own" thin /><ShareBoxes parts={parts.map((p) => ({ ...p, text: inrCompact(p.value) }))} label="What you own" cols={parts.length > 3 ? 2 : 1} /></div>}
        {/* two snapshots joined by a line read as a trend: the chart waits for a third (DI-012); until then the card shows the number alone, not a
            boxed dashed line that reads as a broken chart (VR1-005) */}
        {/* the line's colour follows the line itself, first point to last (LIVE10B-010: a rising line was red from the day's fall beside it) */}
        {whole.length >= 3 ? <div className="mine-part mine-over"><p className="k-note">Over time, from {fmtDate(whole[0].d, { year: false })}</p><Spark values={whole.map((h) => h.net)} tone={whole[whole.length - 1].net < whole[0].net ? "down" : "up"} area height={64} label="Net worth over time" /></div>
          : !v.history_allowed && <HistoryPlaceholder />}
      </div>
    </Card>
  );
}

/** What stands in for the chart on a plan without the history: one line, no boxed baseline (VR1-005). */
function HistoryPlaceholder() {
  return <div className="mine-part"><p className="k-note k-muted" data-testid="mine-nw-placeholder">The history chart is on the Basic plan. <PlanInline /></p></div>;
}

/* ---------- your holdings ---------- */
const HELD_KEY = "stratlab.mine.held";       // whether this account had holdings when last seen here, for the room the card takes while they are read
const kept = (key: string, uid: string | undefined): boolean | null => { try { const v = localStorage.getItem(key); return uid && v?.startsWith(`${uid}:`) ? v.endsWith(":1") : null; } catch { return null; } };
const heldBefore = (uid: string | undefined) => kept(HELD_KEY, uid);
const WATCH_KEY = "stratlab.mine.watched";       // the same of the watchlist: an empty one takes a whole row
const watchBefore = (uid: string | undefined) => { const had = kept(WATCH_KEY, uid); return had === null ? null : !had; };
const EMPTY_KEY = "stratlab.mine.empty";       // the other cards that had nothing in them: slim from the start
const emptyBefore = (uid: string | undefined): string[] | null => { try { const v = localStorage.getItem(EMPTY_KEY); return uid && v?.startsWith(`${uid}:`) ? v.slice(uid.length + 1).split(",") : null; } catch { return null; } };
export type Holdings = { rows: HoldRow[]; totals: { value: number; invested?: number | null; pnl?: number | null; pnl_pct?: number | null; day: number | null; day_pct: number | null; count: number; session?: string | null; no_cost?: { count: number; symbols: string[] } | null }; prices_at?: string | null; updated_at: string | null;
  us?: { day: number | null; in_total?: boolean } | null; usd_inr?: number | null };

/** Data from an earlier day is never said as today's: out of hours the change is the last session's. */
export const isFresh = (h: Holdings) => !h.prices_at || dayIn(h.prices_at) === dayIn(new Date());

/** The holdings, read once for the page. `tall`: the card needs room for its chart (null: not known yet). */
function useHoldings(on: boolean, uid: string | undefined) {
  const [h, setH, again] = useCardRead<Holdings>(on ? "/holdings" : null);
  // the day's change and the prices' time again each minute while the stocks' markets trade; a read that fails keeps the last (LIVE-1)
  const live = useMarketsLive(["IN", "US"]);
  useLiveRefresh(live && h !== null && h !== "failed" && h.rows.length > 0, () => { api<Holdings>("/holdings").then((x) => setH(() => x)).catch(() => undefined); });
  useEffect(() => { if (h && h !== "failed" && uid) try { localStorage.setItem(HELD_KEY, `${uid}:${h.rows.length ? 1 : 0}`); } catch { /* private mode: asked again next time */ } }, [h, uid]);
  const tall = !on ? false : h === null ? heldBefore(uid) : h !== "failed" && h.rows.length > 0;
  return { h, again, tall };
}

const way = (v: number | null | undefined) => (v ? (v > 0 ? "up" as const : "down" as const) : undefined);
const signedInr = (v: number) => (v > 0 ? "+" : "") + inr(v);

function PnlCard({ h, again, tall, later }: ReturnType<typeof useHoldings> & { later: boolean }) {
  const { markets } = useApp();
  const [history, setHistory] = useState<HoldHistory | null>(null), [noDays, setNoDays] = useState(false), [p, setP] = usePersisted("stratlab.mine.span", "ytd");
  const some = !!h && h !== "failed" && h.rows.length > 0;
  useEffect(() => { if (later && some) api<HoldHistory>("/holdings/history").then(setHistory).catch(() => setNoDays(true)); }, [later, some]);
  const all = useMemo(() => (some ? daysOf(history, h.rows, rateOf(h.usd_inr), h.totals.session) : null), [history, h, some]);
  const times = all?.days ?? [], span = !times.length || isSpan(p, times) ? p : "all";       // until the days are read the pick says the one kept
  const d = useMemo(() => { if (!all) return null; const c = cutSpan(all.days.map((day) => ({ day })), span); return c.length > 1 ? between(all, c[0].day, c[c.length - 1].day) : all; }, [all, span]);
  if (h === null) return <Card testId="mine-pnl" className={tall ? undefined : "mine-wait"}><Skeleton label="Reading your holdings" lines={5} />{tall && <div className="mine-chart" />}</Card>;
  if (h === "failed") return <CardFailed testId="mine-pnl" title="Your holdings" what="Your holdings" retry={again} />;
  if (!h.rows.length) return <NothingYet testId="mine-pnl" icon="line" tint="blue" name="No holdings yet" to="/holdings" action="Add your holdings">What your stocks are worth and how they moved today show here once you bring in your holdings file.</NothingYet>;
  const day = h.totals.day, gain = h.totals.pnl, put = h.totals.invested ?? (gain != null ? h.totals.value - gain : null);
  return (
    <Card testId="mine-pnl">
      <CardHead title="Your holdings" actions={<><span className="k-note mine-n">{h.totals.count} stock{h.totals.count === 1 ? "" : "s"}</span><SpanPick label="Period" times={times} options={offeredRanges(times)} value={span} fallback="ytd" onChange={setP} testId="mine-period" /><Link className="btn quiet sm" to="/holdings" aria-label="Open holdings">Open</Link></>} />
      <FigureTiles label="Your holdings" cols={3} tiles={[
        { label: "Worth now", value: inr(h.totals.value), on: true, note: put != null ? `${inr(put)} put in` : undefined },
        gain != null && { label: "Since you bought", value: signedInr(gain), tone: way(gain), note: h.totals.pnl_pct != null ? pct(h.totals.pnl_pct, 1) : undefined },
        { label: day == null || isFresh(h) ? "Today" : "Last session", value: day == null ? "–" : signedInr(day), tone: way(day), note: day == null ? "Needs prices, which are not in yet" : h.totals.day_pct != null ? pct(h.totals.day_pct, 2) : undefined }]} />
      <div className="mine-part">
        <div className="mine-chart">
          {d ? <Lines days={d.days} fmt={(v) => inr(v)} mark={(v) => inrCompact(v)} testId="mine-lines" label="What your holdings are worth, day by day, against the money put in"
            lines={[{ id: "value", name: "Worth", text: "Worth", values: d.value, tone: "s1", fill: true }, { id: "cost", name: "Money put in", text: "Put in", values: d.cost, tone: "muted", dash: true }]} />
            : history || noDays ? <p className="k-note k-muted">{noDays ? "The past days couldn't be read just now." : "No past days to draw yet: daily closes are stored after each session."}</p> : <PictureWait high={180} label="Reading the past days" />}
        </div>
        {h.prices_at && <p className="k-note">Prices as of {asOf(h.prices_at)}</p>}
      </div>
      {/* the US part of the day named, live or at its close, as Holdings and Money say it (R7O-012) */}
      {(() => { const note = usTodayNote(markets, h.us, h.usd_inr); return note && <p className="k-note" data-testid="mine-us-today"><NoBreak text={note} /></p>; })()}
      {/* a stock with a price but no buy price is in the day's change, not in the value and gain or loss (R3D) */}
      {h.totals.no_cost && <p className="k-note" data-testid="mine-no-cost">Not in these totals: {h.totals.no_cost.symbols.join(", ")} ({h.totals.no_cost.count === 1 ? "no buy price" : "no buy prices"}), except Today, which includes {h.totals.no_cost.count === 1 ? "its" : "their"} change.</p>}
    </Card>
  );
}

/* ---------- paper sessions ---------- */
function PaperCard({ read: [rows, , again] }: { read: ReturnType<typeof useCardRead<LiveRow[]>> }) {
  if (rows === null) return <Card testId="mine-paper"><Skeleton label="Opening your paper sessions" lines={5} /></Card>;
  if (rows === "failed") return <CardFailed testId="mine-paper" title="Paper sessions" what="Your paper sessions" retry={again} />;
  if (!rows.length) return <NothingYet testId="mine-paper" icon="candles" tint="purple" name="No paper sessions" to="/paper" action="Start paper trading">Rules running live on real prices with fake money show here.</NothingYet>;
  const running = rows.filter((r) => r.status === "running");
  return (
    <Card testId="mine-paper">
      <CardHead title="Paper sessions" actions={<><span className="k-note">{running.length ? `${running.length} running` : "None running"}</span><Link className="btn quiet sm" to="/paper" aria-label="Open paper sessions">Open</Link></>} />
      {running.length > 0 && <PaperFigures running={running} />}
      {notRunning(rows).length > 0 && <p className="k-note">{notRunning(rows).join(" · ")}</p>}
    </Card>
  );
}

/* ---------- coming up ---------- */
function ComingCard({ rows, retry }: { rows: Up[] | null | "failed"; retry: () => void }) {
  if (rows === "failed") return <CardFailed testId="mine-coming" title="Coming up" what="Your calendars" retry={retry} />;
  if (rows && !rows.length) return <NothingYet testId="mine-coming" icon="calendar" tint="orange" name="Nothing dated yet" to="/calendar" action="Open the calendar">Tax dates, results and dividends for your stocks and market events show here.</NothingYet>;
  return (
    <Card testId="mine-coming">
      {/* cal94: "Calendar" opens the one Calendar on My space's own filter (your stocks' dates, else every date) */}
      <CardHead title="Coming up" actions={<><span className="k-note mine-wide">your stocks, money and the markets</span><Link className="btn quiet sm" to="/calendar" aria-label="Open the calendar" data-testid="see-calendar">Calendar</Link></>} />
      {rows === null ? <Skeleton label="Reading your calendars" lines={3} />
        : <ScrollList label="Coming up, every date" testId="mine-coming-list"><DayList label="Coming up, a day at a time" rowId="mine-coming-row" rows={rows.map((u) => ({ id: u.key, date: u.date, kind: u.kind, title: u.title, line: u.detail && firstSentence(u.detail), full: u.detail, to: u.to, due: u.tone === "warn", tag: u.held ? "You hold it" : undefined }))} /></ScrollList>}
    </Card>
  );
}

/* ---------- the watchlist today ---------- */
type Mover = { region: Region; symbol: string; name: string | null; q: Quote | null };

function WatchCard({ later }: { later: boolean }) {
  const { items, failed, retry } = useWatchlist();
  const { markets, me } = useApp();
  // the last rows this card showed for this account: painted at once, said as the earlier read, until today's arrive (LIVE9B-010)
  const kept = useMemo(() => readKeptMovers<Mover>(me?.id), [me?.id]);
  const day = (m: Mover) => { if (!m.q) return null; const mk = markets.find((x) => x.id === m.region); return moverDay(m.region, m.q, new Date(), !!mk && mk.status !== "soon" && !marketState(mk).open); };
  const [movers, setMovers] = useState<Mover[] | null>(null);
  // the prices of every stock on the watchlist, in the list's order (24 to a read, the server's limit): read when the list arrives and again
  // each minute while a market trades, the rows shown kept when a read fails or finds no price (LIVE-1). SCROLL (owner, 21 Nov: "it doesn't show
  // all the stocks"): every stock is a row, the list scrolling inside the card; one with no price yet says so with a dash
  const read = useCallback((items: NonNullable<ReturnType<typeof useWatchlist>["items"]>) =>
    Promise.all((["IN", "US"] as Region[]).map(async (r) => {
      const mine = items.filter((w) => w.region === r);
      if (!mine.length) return [] as Mover[];
      const q = await researchApi.quotesAll(r, mine.map((w) => w.symbol));
      if (!mine.some((w) => q[w.symbol]?.price != null)) return [] as Mover[];
      return mine.map((w): Mover => ({ region: r, symbol: w.symbol, name: w.name, q: q[w.symbol]?.price != null ? q[w.symbol]! : null }));
    // LIVE21B-003: in the watchlist's own order, as /invest and /research/watchlist list it (it was the biggest movers first: ABB, RELIANCE,
    // ADANIPORTS here against RELIANCE, ADANIPORTS, ABB there)
    })).then((parts) => { const at = (m: Mover) => items.findIndex((w) => w.region === m.region && w.symbol === m.symbol);
      return parts.flat().sort((a, b) => at(a) - at(b)); }), []);
  useEffect(() => {
    if (items === null) return;
    if (!items.length) { setMovers([]); return; }
    let live = true;
    read(items).then((m) => { if (live) { setMovers(m); keepMovers(me?.id, m); } });
    return () => { live = false; };
  }, [items, read]);
  // the past year of each, from the stored daily closes, after the page has painted
  const [facts, setFacts] = useState<Partial<Record<Region, WatchFacts | null>>>({});
  useEffect(() => {
    if (!later || !items?.length) return;
    let live = true;
    for (const r of ["IN", "US"] as Region[]) {
      const syms = items.filter((w) => w.region === r).map((w) => w.symbol);
      if (syms.length) api<WatchFacts>(`/research/watchlist/facts?region=${r}&symbols=${encodeURIComponent(syms.join(","))}`).then((x) => { if (live) setFacts((f) => ({ ...f, [r]: x })); }).catch(() => { if (live) setFacts((f) => ({ ...f, [r]: null })); });
    }
    return () => { live = false; };
  }, [items, later]);
  const past = (m: Mover) => { const f = facts[m.region]; if (f === undefined) return undefined; const r = f ? rowOf(m, f, m.q) : null; return r && r.line.length > 20 ? { name: r.name, line: r.line, year: moveOf(r, "y1", f!.days) } : null; };
  const on = useRef(true);
  useEffect(() => { on.current = true; return () => { on.current = false; }; }, []);
  const trading = useMarketsLive(["IN", "US"]);
  useLiveRefresh(trading && !!items?.length && movers !== null, () => { void read(items!).then((m) => { if (on.current && m.some((x) => x.q)) { setMovers(m); keepMovers(me?.id, m); } }); });
  // VR2-004: six rows each said "Mon 26 Oct" under the name: when every row is from the same earlier day it is said once, under the list
  const earlier = movers === null && !failed && kept && items !== null && items.length > 0 ? kept : null;
  const rows = movers ?? earlier?.rows ?? null;
  const days = (rows ?? []).filter((m) => m.q).map((m) => day(m));
  const sameDay = days.length > 1 && days[0] && days.every((d) => d === days[0]) ? days[0] : null;
  if (!failed && items && !items.length) return <NothingYet testId="mine-watch" icon="eye" tint="blue" name="Your watchlist is empty" to="/research" action="Find a company" also={<Link className="btn quiet sm" to="/research/watchlist" aria-label="Open the watchlist">Open</Link>}>Press Watch on any company to follow it here, with its price today.</NothingYet>;
  return (
    <Card testId="mine-watch">
      <CardHead title={movers?.length && movers.every((m) => !m.q || day(m)) ? "Your watchlist" : "Your watchlist today"} actions={<>{items && items.length > 0 && <span className="k-note mine-n">{items.length} stock{items.length === 1 ? "" : "s"}</span>}<Link className="btn quiet sm" to="/research/watchlist" aria-label="Open the watchlist">Open</Link></>} />
      {failed ? <ErrorState title="Your watchlist couldn't be opened" action={{ label: "Try again", onClick: retry }}>Nothing was changed.</ErrorState>
        // the placeholder as tall as the rows it waits for (up to six, the list's height before it scrolls), so their arrival doesn't move the page (LIVE9B-010)
        : rows === null ? <Skeleton label="Reading your watchlist prices" lines={Math.max(3, Math.min(6, items?.length ?? 3))} />
        : !rows.length ? (
          items && items.length
            ? <EmptyState title="No prices yet" action={{ label: "Open the watchlist", to: "/research/watchlist" }}>Today's prices for your watchlist are not available right now.</EmptyState>
            : null
        ) : (
          <>
          {earlier && <p className="k-note k-muted" role="status" data-testid="mine-movers-earlier">As read {asOf(earlier.at, { year: false })}; today's prices are on their way.</p>}
          <div className="mine-table"><p className="mine-mv-head" aria-hidden="true"><span>Stock</span><span className="sp">Past year</span><span>Price</span><span>Day</span><span>Year</span></p>
          <ScrollList label="Your watchlist, every stock" testId="mine-watch-list"><ul className={`mine-movers${earlier ? " k-muted" : ""}`}>
            {rows.map((m) => (
              <li key={`${m.region}-${m.symbol}`}>
                <Link to={`/research/${m.region}/${encodeURIComponent(m.symbol)}`}><b>{m.symbol}</b>{(() => { const name = m.name || past(m)?.name, d = sameDay ? null : day(m); return (name || d) && <span className="k-stat-d">{name}{d && <span data-testid="mine-mover-day">{name ? ", " : ""}{fmtDate(d, { year: false })}</span>}</span>; })()}</Link>
                {(() => { const y = past(m); return <>
                <span className="sp">{y && <Spark values={y.line} height={24} tone={(y.year ?? 0) < 0 ? "down" : "up"} label={`${m.symbol}, the past year`} />}</span>
                <span className="px">{m.q ? price(m.q.price, m.region === "US" ? "USD" : "INR") : <span className="k-muted" title="No price yet">–</span>}</span>
                {m.q ? <span className={`mv ${signCls(m.q.change_pct, pct(m.q.change_pct, 2))}`}><span className="sr-only">On the day </span>{pct(m.q.change_pct, 2)}</span> : <span className="k-note k-muted">No price yet</span>}
                <span className={`mv ${signCls(y?.year, pct(y?.year, 1))}`}>{y === undefined ? "…" : y?.year == null ? "–" : <><span className="sr-only">Over a year </span>{pct(y.year, 1)}</>}</span></>; })()}
              </li>
            ))}
          </ul></ScrollList></div>
          {sameDay && <p className="k-note" data-testid="mine-mover-day">Prices from {fmtDate(sameDay, { weekday: true, year: false })}</p>}
          </>
        )}
    </Card>
  );
}
