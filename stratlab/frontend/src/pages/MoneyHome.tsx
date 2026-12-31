import { Fragment, useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { api } from "../lib/api";
import { useApp } from "../lib/app";
import { fyLabel, fyLink, movedYearNote, openFy, taxHasData, yearHasTrades } from "../lib/fy";
import { fmtDate, inr, inrCompact, istToday, money, pct, signCls } from "../lib/format";
import { pnlLabel, priceNote, type Closes } from "../lib/holdingsEdit";
import { daysOf, drawnOf, HOLD_LINES, rateOf, type HoldHistory, type HoldRow } from "../lib/holdingsPicture";
import { uploadedLine } from "../lib/journalTax";
import { usTodayNote } from "../lib/marketStamps";
import { useMarketRefresh } from "../lib/marketLive";
import { addDaysIso } from "../lib/mine";
import { AHEAD, AHEAD_MOST, aheadDays, cardRows, CARDS, cardsText, climbUnit, dueOf, keepOf, keptCards, lateOf, lotsSaid, MONEY_VIEW, firstLine, monthsPaid, moveCard, REGIME, regimesSaid, soldSides, stockBars, taxClimb, taxFigure, taxLines, titleOnly, type CardId, type TaxDue, type TaxYear } from "../lib/moneyHome";
import { fundName } from "../lib/myFunds";
import { ownedParts } from "../lib/owned";
import { usePersisted } from "../lib/persist";
import { offeredRanges } from "../lib/range";
import { useEvenPairs } from "../lib/evenPairs";
import { TYPED, useViewState } from "../lib/viewState";
import { Calendar, Layers, Plus, Receipt, Upload, Wallet } from "../components/Icons";
import { NoBreak } from "../components/NoBreak";
import { PromoCountdown } from "../components/PromoCountdown";
import { AsOf } from "../components/ui";
import { Card, EmptyState, ErrorState, type Column } from "../components/kit";
import { BoxRow, DateList, FigureLine, FigureTiles, MonthBars, NoteBoxes, Rows, ShareBoxes, SplitBar, PARTS, topAndOthers, type FigureTile, type SharePart } from "../components/kit/blocks";
import { Climb } from "../components/money/Climb";
import { Behind, BehindPart, CalmHead, cutSpan, DateLine, HowMade, isSpan, Lines, Pick, PictureWait, PopButton, SpanPick, ViewControls, type LineOf } from "../components/viz";
import { SeeCalendar } from "./SpaceHomes";
import "./moneyhome.css";

/* /money, "Your money" (Release 246, the calm rule): what you own day by day, the year's tax and what it comes from, the dates ahead on one line, and the rest of
 * your money as four figures. Every figure is another Money page's own; the tables the page had are closed rows under the picture. */

type Totals = { value: number; invested: number; pnl: number | null; pnl_pct: number | null; day: number | null; day_pct: number | null; count: number; priced?: number;
  pnl_partial?: { priced: number; lines: number } | null;
  no_cost?: { count: number; symbols: string[]; value: number } | null; other_session?: string[]; session?: string | null };
type Holdings = { rows: HoldRow[]; totals: Totals; prices?: boolean; closes?: Closes; us?: (Totals & { in_total: boolean }) | null; usd_inr?: number | null; updated_at: string | null; prices_at?: string | null };
type Tax = { years: TaxYear[]; current_fy: number; updated_at: string | null; last_trade?: string | null; prices_at: string | null; trades: number; business_lines?: number; mf?: { count: number } | null; us_trades?: number; payable?: TaxDue | null };
type MoneyDate = { id: string; date: string; title: string; cat: string; detail: string; amount?: number | null; url?: string | null };
type NetWorth = { totals: { assets: number; liabilities: number; net: number }; assets: unknown[]; liabilities: unknown[]; allocation?: { class: string; value: number }[] };
type Funds = { total: { value: number; held: number }; schemes?: { key: string; name: string; value: number | null }[] };
type Income = { received_total: number; received: { ex_date: string; record_date?: string | null; total: number }[]; ahead_total: number };
/** A read on its way (null), its answer, or that it couldn't be had. */
type Read<T> = T | null | "error";
const got = <T,>(v: Read<T>): T | null => (v && v !== "error" ? v : null);
function useRead<T>(path: string | null, /** one more asks again for what failed, and only for that */ tries = 0): Read<T> {
  const [v, setV] = useState<Read<T>>(null), read = useRef(path);
  useEffect(() => { if (!path || (tries && read.current === path && v && v !== "error")) return; let live = true; read.current = path; setV(null); api<T>(path).then((x) => live && setV(x)).catch(() => live && setV("error")); return () => { live = false; }; }, [path, tries]);   // eslint-disable-line react-hooks/exhaustive-deps
  return v;
}
/** A part that couldn't be read: said in the middle of its place, with the button that reads it again (30 Dec 2026: a loose line in an empty half). */
const Missed = ({ what, again }: { what: string; again: () => void }) => <ErrorState title={`${what} couldn't be read`} action={{ label: "Try again", onClick: again }}>Nothing was changed.</ErrorState>;
/** A half with nothing in it yet. On a later visit its words' place is kept while the figures are read (`wait`), so the cards under it don't move (30 Dec 2026). */
function NoneYet({ to, add, wait, children }: { to: string; add: string; wait?: string; children: string }) {
  return <div className={`money-none${wait ? " is-wait" : ""}`} role={wait ? "status" : undefined}>{wait && <span className="money-wait">{wait}…</span>}<p>{children}</p><Link to={to} className="btn quiet sm" tabIndex={wait ? -1 : undefined}>{add}</Link></div>;
}

/** Why the gain or loss is missing: the prices not in yet (the feed off at a weekend), or no buy prices in the file. The
 * buy prices were there and the tile sent people to fix their file (DI-007). */
export function gainMissing(t: { count: number; priced?: number; no_cost?: { count: number } | null }): string {
  const noCost = t.no_cost?.count ?? 0;
  if (t.priced === 0 && noCost < t.count) return "Needs today's prices, not in yet";
  return "Needs the buy prices";
}

/** This financial year in India (April to March), as the tax part's title before its years have loaded: the same width as the year it then shows, so the title
 * never re-wraps (LIVE16B-004: "Tax this year" turned into "Tax, FY 2026-" / "27"). */
const thisFy = (): number => { const d = istToday(); const y = Number(d.slice(0, 4)), m = Number(d.slice(5, 7)); return m >= 4 ? y : y - 1; };
const taxTitle = (fy: number) => <>Tax, <span className="nowrap">{fyLabel(fy)}</span></>;
const signed = (v: number) => `${v > 0 ? "+" : v < 0 ? "−" : ""}${inr(Math.abs(v))}`;
const ADD: { to: string; name: string; what: string; icon: ReactNode }[] = [
  { to: "/holdings?do=import", name: "Your broker's holdings file", what: "every share and ETF you hold", icon: <Upload size={17} /> },
  { to: "/holdings?do=add", name: "A stock by hand", what: "in India or the United States", icon: <Plus size={17} /> },
  { to: "/money/mutual-funds", name: "A mutual fund statement", what: "the CAS from CAMS or KFintech", icon: <Layers size={17} /> },
  { to: "/money/net-worth", name: "A deposit, gold, a loan or a policy", what: "for your net worth", icon: <Wallet size={17} /> },
  { to: "/tax-report", name: "Your broker's tradebooks", what: "for the year's capital gains and the tax on them", icon: <Receipt size={17} /> },
  { to: "/money/calendar", name: "A date of your own", what: "an EMI, a premium, a deposit maturing", icon: <Calendar size={17} /> },
];

export function MoneyHome() {
  const { markets } = useApp();
  useEvenPairs();
  const { view: f, set } = useViewState("money", MONEY_VIEW, { line: HOLD_LINES.map((o) => o.value), regime: ["", "new", "old"], ahead: [...AHEAD.map((a) => a.value), TYPED] });
  const [h, setH] = useState<Read<Holdings>>(null), [history, setHistory] = useState<HoldHistory | null>(null), [noDays, setNoDays] = useState(false);
  const read = useCallback(() => api<Holdings>("/holdings"), []);
  const [tries, setTries] = useState(0), again = () => { if (h === "error") setH(null); setTries((n) => n + 1); };
  useEffect(() => { if (tries && h && h !== "error") return; read().then((v) => { setH(v); if (v.rows.length) api<HoldHistory>("/holdings/history").then(setHistory).catch(() => setNoDays(true)); }).catch(() => setH("error")); }, [read, tries]);   // eslint-disable-line react-hooks/exhaustive-deps
  // value, gain or loss and Today again each minute while the stocks' markets trade; the tax beside it is not read again (LIVE-1)
  useMarketRefresh(["IN", "US"], () => { read().then(setH).catch(() => undefined); }, h !== null && h !== "error" && h.rows.length > 0);
  const t = useRead<Tax>("/tax", tries), worth = useRead<NetWorth>("/money/net-worth", tries), funds = useRead<Funds>("/money/mutual-funds", tries);
  const held = got(h), income = useRead<Income>(held && held.rows.length ? "/holdings/corp-actions" : null, tries);
  const today = istToday(), ahead = aheadDays(f.ahead), end = addDaysIso(today, ahead);
  const dates = useRead<{ events: MoneyDate[] }>(`/money/calendar?start=${today}&end=${end}&cats=tax,money,custom`, tries);
  const next = useMemo(() => (got(dates)?.events ?? []).filter((e) => e.date >= today).sort((a, b) => a.date.localeCompare(b.date)), [dates, today]);

  // the Money pages' one rule for the year (lib/fy openFy): the one being filed now, or the latest year with sales when that has none (said in one line)
  const ok = got(t), years = ok?.years ?? [], full = years.filter(yearHasTrades);
  const has = (fy: number) => years.some((x) => x.fy === fy && yearHasTrades(x)), all = years.map((x) => x.fy);
  const own = ok ? openFy(all, ok.current_fy, has) : null, open = ok ? openFy(all, ok.current_fy, has, null, f.fy ? Number(f.fy) : null) : null;
  const year = open ? years.find((y) => y.fy === open.fy) ?? null : null, due = taxFigure(year, f.regime);
  const unpaid = dueOf(year, ok?.payable, f.regime), kept3 = keepOf(year, due.value, unpaid);

  const [kept, setKept] = usePersisted<string>("stratlab.money.cards", ""), cards = keptCards(kept), rowsOf = cardRows(cards);
  const put = (c: typeof cards) => setKept(cardsText(c));

  // which halves had nothing in them the last time ("h" the holdings, "t" the tax): only the height kept while reading, never a figure or a word
  const [none, setNone] = usePersisted<string>("stratlab.money.none", "");
  useEffect(() => {
    const now = `${h && h !== "error" ? (h.rows.length ? "" : "h") : none.includes("h") ? "h" : ""}${ok ? (taxHasData(ok) ? "" : "t") : none.includes("t") ? "t" : ""}`;
    if (now !== none) setNone(now);
  }, [h, ok, none, setNone]);
  const noTax = (wait?: string) => <NoneYet to="/tax-report" add="Add your tradebooks" wait={wait}>Upload your broker's tradebooks to see each financial year's capital gains and the tax on them.</NoneYet>;

  const owned = () => <Owned wasNone={none.includes("h")} h={h} history={history} failed={noDays} f={f} set={set} again={again} />;
  const taxes = () => (
    <section className="viz-part money-side" aria-labelledby="money-tax">
      <div className="viz-headline"><h2 id="money-tax">{taxTitle(year ? year.fy : thisFy())}</h2>
        <ViewControls>
          <Pick label="Year" value={year ? String(year.fy) : ""} fallback={own ? String(own.fy) : ""} disabled={!full.length} onChange={(fy) => set({ fy: fy === String(own?.fy) ? "" : fy })} options={full.length ? full.map((y) => ({ value: String(y.fy), label: y.label.replace("FY ", "") })) : [{ value: "", label: fyLabel(year?.fy ?? thisFy()).replace("FY ", "") }]} testId="money-year" />
          <Pick label="Regime" value={due.regime ?? ""} disabled={!due.both} onChange={(regime) => set({ regime })} options={due.regime ? Object.entries(REGIME).map(([value, label]) => ({ value, label })) : [{ value: "", label: "New" }]} testId="money-regime" />
        </ViewControls></div>
      {t === null ? none.includes("t") ? noTax("Working out this year's gains") : <PictureWait high={230} label="Working out this year's gains" />
        : t === "error" ? <Missed what="The tax report" again={again} />
        : !taxHasData(t) ? noTax() : (<>
          <div><p className="viz-big" data-testid="money-tax-total">{inr(due.value)}</p>
            <p className="k-note">An estimate{year?.count ? `, on ${year.count} sale${year.count === 1 ? "" : "s"}` : ""}{due.regime ? `, under the ${due.regime} regime` : ""}.{open?.from != null ? ` ${fyLabel(year!.fy)} is the latest year with sales.` : ""}
              {unpaid && (unpaid.total ?? 0) > 0.5 && <> <b className="money-due" data-testid="money-unpaid">{inr(unpaid.total)} to pay now{lateOf(unpaid).interest > 0.5 ? ", with interest" : ""}</b></>}</p></div>
          {typeof kept3 === "string" ? <p className="k-note" data-testid="money-no-bar">{kept3}</p> : (
            <div className="money-keep" data-testid="money-keep"><p className="k-note">Out of the {inr(kept3.made)} made in the year</p>
              <SplitBar label="What was made in the year" parts={keepParts(kept3)} /><ShareBoxes label="What you keep and what goes" parts={keepParts(kept3)} cols={3} /></div>)}
          <div className="money-lines4" data-testid="money-tax-bars">{inLines(taxLines(year)).map((row) => <FigureLine key={row[0].id} label="What the year's tax comes from" figures={row.map((b) => ({ label: b.name, value: b.value < 0 ? signed(b.value) : inr(b.value), tone: b.tone === "down" ? "down" as const : undefined }))} />)}</div>
        </>)}
      <p className="viz-hero-foot money-foot"><Link to={year ? fyLink("/tax-report", year.fy) : "/tax-report"} className="link" data-money="/tax-report">Tax report →</Link></p>
    </section>);
  const coming = () => (
    <section className="viz-part money-coming" aria-label="Coming up" data-testid="money-coming">
      <div className="viz-headline"><h2>Coming up</h2>
        <ViewControls><Pick label="Ahead" value={f.ahead} fallback="180" onChange={(a) => set({ ahead: a })} options={AHEAD} custom={{ kind: "days", unit: "days", min: 1, max: AHEAD_MOST }} testId="money-ahead" /><SeeCalendar to="/money/calendar" /></ViewControls></div>
      {dates === null ? <PictureWait high={236} label="Reading your money dates" />
        : dates === "error" ? <Missed what="Your money dates" again={again} />
        : !next.length ? <EmptyState title="Nothing dated yet" action={{ label: "Open the calendar", to: "/money/calendar" }}>Nothing in the days ahead asked for. Tax due dates show here, and the dates you add: an FD maturing, an EMI, a premium.</EmptyState>
        : (<>
          <DateLine today={today} end={end} label="The dates ahead" testId="money-line" dots={next.map((e, i) => ({ id: e.id, date: e.date, name: e.title, tone: i === 0 ? "orange" : e.cat === "tax" ? "blue" : "gold" }))} />
          <ul className="money-next">{next.slice(0, 4).map((e) => <li key={e.id}><b>{fmtDate(e.date, { year: false })}</b><span>{e.title}</span><span className="k-note">{firstLine(e.detail)}</span></li>)}</ul>
        </>)}
    </section>);
  const wait = " ";
  const nw = got(worth), mf = got(funds), inc = got(income), off = (v: Read<unknown>) => (v === "error" ? { note: "couldn't be read just now", value: "Open it" } : { note: wait, value: wait });
  const small = (label: string, parts: SharePart[]) => <SmallSplit label={label} parts={parts} />;
  const own4 = ownedParts(nw?.allocation ?? []), fundParts = largestFunds(mf?.schemes ?? []), sold = soldSides(year), months = inc ? monthsPaid(inc.received, today) : [];
  const tiles: FigureTile[] = [
    { label: "Net worth", to: "/money/net-worth", ...(!nw ? off(worth) : nw.assets.length + nw.liabilities.length ? { note: nw.liabilities.length ? "what you own less what you owe" : "what you own, with nothing owed added", value: inr(nw.totals.net), under: own4.length > 0 && <>{small("What you own", own4)}{nw.totals.liabilities > 0 && <div className="money-owe"><SplitBar thin label="What you owe" of={nw.totals.assets} parts={[{ id: "owe", name: "Owed", value: nw.totals.liabilities, tint: "red" }]} /><span className="k-note">{inrCompact(nw.totals.liabilities)} owed</span></div>}</> } : { note: "shares, funds, deposits, loans", value: "Add your accounts" }) },
    { label: "Mutual funds", to: "/money/mutual-funds", ...(!mf ? off(funds) : mf.total.held ? { note: `${mf.total.held} scheme${mf.total.held === 1 ? "" : "s"} held`, value: inr(mf.total.value), under: small("Mutual funds by scheme", fundParts) } : { note: "the CAS from CAMS or KFintech", value: "Add a statement" }) },
    { label: "Dividends, 12 months", to: "/holdings#holdings-dividends", ...(h === "error" || (held && !held.rows.length) ? { note: "worked out from what you hold", value: "Add your holdings" } : !inc ? off(income) : { note: "estimated, by record date", value: inr(inc.received_total), under: <MonthBars label="Dividends by month" months={months.map((m) => ({ ...m, text: inr(m.value) }))} /> }) },
    { label: year?.count ? `Sold in ${year.label}` : "Sold in the year", to: year ? fyLink("/tax-report", year.fy) : "/tax-report", ...(!ok ? off(t) : year?.count ? { note: lotsSaid(year) || "lots sold", value: `${year.count} lot${year.count === 1 ? "" : "s"}`, under: sold.gain + sold.loss > 0 && <>{small("Lots sold", [{ id: "gain", name: `${sold.gain} at a gain`, value: sold.gain, tint: "green" }, { id: "loss", name: `${sold.loss} at a loss`, value: sold.loss, tint: "red" }])}<span className="k-note money-sum">{inr(Math.abs(sold.sum))} {sold.sum < 0 ? "lost" : "gained"} on them in all</span></> } : { note: "from your broker's tradebooks", value: "Nothing sold yet" }) },
  ];
  const more = () => <section className="viz-part money-rest" aria-label="The rest of your money"><FigureTiles tiles={tiles} cols={4} label="The rest of your money" testId="money-more" /></section>;
  const part: Record<CardId, () => ReactNode> = { holdings: owned, tax: taxes, coming, more };

  const dateCols: Column<MoneyDate>[] = [{ key: "d", header: "Date", cell: (e) => e.date }, { key: "e", header: "What", cell: (e) => e.title }, { key: "x", header: "Detail", cell: (e) => e.detail }];
  const figCols: Column<{ k: string; v: number | null }>[] = [{ key: "k", header: "Figure", cell: (r) => r.k }, { key: "v", header: "Amount", cell: (r) => r.v }];
  const total = held?.totals, steps = taxClimb(year, f.regime, unpaid), [day, setDay] = useState<string | null>(null), both = regimesSaid(year);
  return (
    <div className="space-home">
      <CalmHead eyebrow="Money · seen only by you" title="Your money" lede="What you own, what it means at tax time, and the next dates.">
        <PopButton label="Arrange the cards" text="Arrange cards" on={!!kept} testId="money-arrange">
          <ul className="money-cards">{cards.map((c, i) => { const name = CARDS.find((x) => x.id === c.id)!.name; return (
            <li key={c.id}><label className="k-check"><input type="checkbox" checked={c.on} onChange={() => put(cards.map((x) => (x.id === c.id ? { ...x, on: !x.on } : x)))} />{name}</label>
              <button type="button" className="btn quiet sm" disabled={i === 0} aria-label={`Move ${name} up`} onClick={() => put(moveCard(cards, c.id, -1))}>Up</button>
              <button type="button" className="btn quiet sm" disabled={i === cards.length - 1} aria-label={`Move ${name} down`} onClick={() => put(moveCard(cards, c.id, 1))}>Down</button></li>); })}</ul>
          <p className="k-note">Kept on this device. {kept && <button type="button" className="viz-reset" onClick={() => setKept("")}>As it was</button>}</p>
        </PopButton>
        <PopButton label="Add what you own" text="Add what you own" icon={<Plus size={16} />} filled testId="money-add">
          <ul className="money-adds">{ADD.map((a) => <li key={a.name}><Link to={a.to}>{a.icon}<b>{a.name}</b><span>{a.what}</span></Link></li>)}</ul>
        </PopButton>
      </CalmHead>
      {/* DG-051: the first-steps list is about trading (a backtest, paper trading, a deep dive), so Money home leaves it to Home */}
      <PromoCountdown />
      {rowsOf.length ? (
        <Card label="Your money in a picture" className="viz-card" testId="money-picture">
          {rowsOf.map((r) => (r.length === 2 ? <div key={r.join()} className="viz-sides even">{r.map((id) => <Fragment key={id}>{part[id]()}</Fragment>)}</div> : <Fragment key={r[0]}>{part[r[0]]()}</Fragment>))}
        </Card>
      ) : <Card label="Your money in a picture"><EmptyState title="Every card is hidden" action={{ label: "Show them again", onClick: () => setKept("") }}>Arrange cards, at the top, brings any of them back.</EmptyState></Card>}
      <Behind page="money" rows={[
        !(held && !held.rows.length) && { id: "holdings", open: "side", name: "My Holdings", count: held?.rows.length ?? null, what: "the totals, what is left out of them, and how old the prices are", csv: total && held.rows.length ? { name: "money-holdings", columns: figCols, rows: [{ k: "Current value (₹)", v: total.value }, { k: "Invested (₹)", v: total.invested }, { k: "Gain or loss (₹)", v: total.pnl }, { k: "Gain or loss (%)", v: total.pnl_pct }, { k: "Last session (₹)", v: total.day }] } : null,
          body: () => <BehindPart label="My Holdings"><HoldingsSummary h={h} again={again} markets={markets} /></BehindPart> },
        !(ok && !taxHasData(ok)) && { id: "tax", open: "main", name: `How your tax adds up${year ? `, ${year.label}` : ""}`, count: null, what: "the year's estimate, step by step, and the tax audit where one is due", csv: year ? { name: `money-tax-${year.fy}`, columns: figCols, rows: [{ k: "Total tax estimate", v: due.value }, ...steps.filter((x) => !x.whole).map((x) => ({ k: x.name, v: x.value })), ...(unpaid ? [{ k: "To pay now", v: unpaid.total ?? 0 }] : []), { k: "Short-term gains", v: year.stcg.net }, { k: "Long-term gains", v: year.ltcg.net }, { k: "F&O and other business income", v: year.total?.income?.business ?? 0 }, { k: "Intraday income", v: year.total?.income?.intraday ?? 0 }] } : null,
          body: () => <BehindPart label="Tax"><TaxSummary t={t} again={again} year={year} steps={steps} regimes={both} from={open?.from ?? null} /></BehindPart> },
        { id: "dates", open: "wide", scrolls: true, name: "Dates ahead", count: dates && dates !== "error" ? next.length : null, what: "your tax, EMI, maturity and premium dates", csv: next.length ? { name: "money-dates", columns: dateCols, rows: next } : null,
          body: () => <BehindPart label="Dates ahead">{next.length ? <div className="rows-long"><DateList label="Coming up" today={today} scroll={620} rows={next.map((e) => ({ id: e.id, date: e.date, kind: e.cat === "tax" ? "tax" : "own", title: titleOnly(e.title, e.amount), amount: e.amount ? inr(e.amount) : undefined, open: day === e.id, onOpen: () => setDay(day === e.id ? null : e.id), line: day === e.id ? undefined : firstLine(e.detail),
            detail: <div className="money-day"><p>{e.detail || "A date you added."}</p><p className="k-note">{fmtDate(e.date, { weekday: true })}{e.amount ? `, ${inr(e.amount)}` : ""}</p><div className="k-row">{e.url?.startsWith("/") && <Link className="btn quiet sm" to={e.url}>{e.cat === "tax" ? "Open Tax tools" : "Open its page"}</Link>}<Link className="btn quiet sm" to="/money/calendar">Open the calendar</Link></div></div> }))} /></div> : <p className="k-note">{dates === null ? "Reading your money dates." : "Nothing dated in the days asked for."}</p>}</BehindPart> },
        { id: "made", name: "How these figures are made", what: "the year shown, the tax, and the days drawn", body: () => (
          <HowMade>
            <p>What you own and what it means at tax time, from your own files. Facts and arithmetic.</p>
            <p>{year?.total?.available ? "The tax is as the tax report works it out: the trades and other income in your files, at that year's slab and special rates, with surcharge and 4% cess." : "The tax assumes only the sales in the tradebooks you uploaded, matched first in, first out, at that year's rates after set-off and the yearly long-term exemption, with 4% cess and before any surcharge."} An estimate to check with your CA.</p>
            <p>The year shown is the one being filed now, or the latest with sales when that has none; Year picks another, and Regime shows the same income under the other rules where the report works them out.</p>
            <p>The line is what your holdings of today were worth on each day, against the money put in: a holdings file has no buy dates, so a stock follows its own buys and sales only where its trades are uploaded. <Link className="link" to="/holdings">My Holdings</Link> has the whole of it.</p>
          </HowMade>) },
      ]} />
    </div>
  );
}

/** What the person holds, day by day, against the money put in. */
function Owned({ wasNone, h, history, failed, f, set, again }: { again: () => void; wasNone: boolean; h: Read<Holdings>; history: HoldHistory | null; failed: boolean; f: typeof MONEY_VIEW; set: (v: Partial<typeof MONEY_VIEW>) => void }) {
  const v = got(h), some = !!v?.rows.length, t = v?.totals;
  const all = useMemo(() => (v && some ? daysOf(history, v.rows, rateOf(v.usd_inr), v.totals.session) : null), [history, v, some]);
  const times = all?.days ?? [], span = all && isSpan(f.p, times) ? f.p : "all";
  const d = useMemo(() => {
    if (!all) return null;
    const p = cutSpan(all.days.map((day) => ({ day })), span), a = p.length > 1 ? all.days.indexOf(p[0].day) : 0, z = p.length > 1 ? all.days.indexOf(p[p.length - 1].day) + 1 : all.days.length;
    return { ...all, days: all.days.slice(a, z), value: all.value.slice(a, z), cost: all.cost.slice(a, z), flow: all.flow.slice(a, z) };
  }, [all, span]);
  const drawn = useMemo(() => (d ? drawnOf(d, f.line, f.line === "value" ? d.cost : null) : null), [d, f.line]);
  const lines = useMemo((): LineOf[] => (!drawn ? [] : [{ id: "value", name: f.line === "value" ? "Worth" : "Gain", text: f.line === "value" ? "Value" : "Gain", values: drawn.mine, tone: "s1", fill: true }, ...(drawn.other ? [{ id: "cost", name: "Money put in", text: "Money put in", values: drawn.other, tone: "muted", dash: true }] : [])]), [drawn, f.line]);
  const nothing = (wait?: string) => <NoneYet to="/holdings" add="Add your holdings" wait={wait}>No holdings yet. Bring the holdings file your broker gives you, or add stocks by hand.</NoneYet>;
  return (
    <section className="viz-part money-side" aria-label="What your holdings are worth">
      <div className="viz-headline"><h2>My Holdings</h2>
        <ViewControls><SpanPick label="Period" times={times} options={offeredRanges(times)} value={span === "all" && !all ? f.p : span} fallback="1y" onChange={(p) => set({ p })} disabled={!all} testId="money-period" />
          <Pick label="Show" value={f.line} fallback="value" onChange={(line) => set({ line })} options={HOLD_LINES} disabled={!all} /></ViewControls></div>
      {h === null ? wasNone ? nothing("Adding up your holdings") : <PictureWait high={230} label="Adding up your holdings" />
        : h === "error" ? <Missed what="Your holdings" again={again} />
        : !some || !t ? nothing() : (<>
          <div><p className="viz-big" data-testid="money-value">{inr(t.value)}</p>
            <p className="k-note">{t.pnl == null ? gainMissing(t) : <><b className={signCls(t.pnl)}>{signed(t.pnl)} ({pct(t.pnl_pct)})</b> on {inr(t.invested)} put in{t.pnl_partial ? `, on the ${t.pnl_partial.priced} of ${t.pnl_partial.lines} with a price` : ""}</>}</p></div>
          <div className="money-lines">{d && drawn ? <Lines days={d.days} lines={lines} fmt={f.line === "pct" ? (x) => pct(x, 1) : f.line === "gain" ? signed : inr} mark={f.line === "pct" ? (x) => `${x}%` : inrCompact} base={f.line === "value" ? undefined : { value: 0 }} testId="money-days" label="Your holdings, day by day" />
            : history || failed ? <p className="money-none k-note">{failed ? "The daily closes couldn't be read just now." : "The daily closes of what you hold aren't in yet. They are stored after each session."}</p> : <PictureWait high={150} label="Reading the days" lines={2} />}</div>
        </>)}
      <p className="viz-hero-foot money-foot"><Link to="/holdings" className="link" data-money="/holdings">Open My Holdings →</Link></p>
    </section>
  );
}

/** The totals the page had as a table, with every word on what they leave out. */
function HoldingsSummary({ h, again, markets }: { again: () => void; h: Read<Holdings>; markets: Parameters<typeof usTodayNote>[0] }) {
  if (h === null) return <PictureWait high={260} label="Adding up the totals" />;
  if (h === "error") return <Missed what="Your holdings" again={again} />;
  const usNote = usTodayNote(markets, h.us, h.usd_inr), t = h.totals, n = t.count - (t.no_cost?.count ?? 0);      // the lines the value is of
  const bars = stockBars(h.rows, h.usd_inr), most = Math.max(...bars.map((b) => b.put + b.gain + b.lost), 0), anyLoss = bars.some((b) => b.lost > 0), anyBare = bars.some((b) => b.value != null && b.pnl == null);
  const said = priceNote(h.prices ?? true, h.closes, h.rows, (d) => fmtDate(d, { weekday: true, year: false }));
  return (
    <div className="k-stack" data-testid="holdings-summary">
      <FigureLine label="My Holdings totals" figures={[
        { label: `Value, ${n} stock${n === 1 ? "" : "s"}`, value: money(t.value, "INR") },
        // DG-050: of the lines with a price only, said so, as My Holdings says it (DG-001)
        { label: pnlLabel("Gain or loss", t.pnl_partial), value: t.pnl == null ? gainMissing(t) : `${signed(t.pnl)}${t.pnl_pct != null ? `, ${pct(t.pnl_pct)}` : ""}`, tone: (t.pnl ?? 0) > 0 ? "up" : (t.pnl ?? 0) < 0 ? "down" : undefined },
        // "Today" only of today's session: the session the change belongs to is named when it is an earlier day (R41A)
        ...(t.day != null ? [{ label: t.session && t.session < istToday() ? "Last session" : "Today", value: `${signed(t.day)}${t.day_pct != null ? `, ${pct(t.day_pct, 2)}` : ""}`, tone: t.day > 0 ? "up" as const : t.day < 0 ? "down" as const : undefined }] : []),
      ]} />
      <Rows label="Each stock you hold" scroll={bars.length > 6 ? 306 : undefined}><ul className="money-stocks" data-testid="money-stocks">{bars.map((b) => (
        <li key={b.id} title={b.full}><span className="nm">{b.name}</span>
          <span className="bar">{b.value != null && <SplitBar thin label={b.name} of={most} parts={[{ id: "put", name: b.pnl == null ? "Worth" : "Put in", value: b.put, tint: b.pnl == null ? "grey" : "blue" }, { id: "gain", name: "Gain", value: b.gain, tint: "green" }, { id: "lost", name: "Lost", value: b.lost, tint: "red" }]} />}</span>
          <b>{b.value == null ? "–" : inr(b.value)}</b><b className={signCls(b.pnl)}>{b.pnl == null ? <span className="k-muted" title="No buy price, so no gain">no cost</span> : signed(b.pnl)}</b></li>))}</ul></Rows>
      <ul className="money-key" aria-label="What the colours mean"><li><i className="kb-dot" data-tint="blue" />Put in</li><li><i className="kb-dot" data-tint="green" />Gain</li>{anyLoss && <li><i className="kb-dot" data-tint="red" />Loss</li>}{anyBare && <li><i className="kb-dot" data-tint="grey" />No buy price: what it is worth</li>}</ul>
      <NoteBoxes label="About these figures" notes={[
        h.us && h.us.count > 0 && <>US stocks: {money(h.us.value, "USD")}{h.us.in_total && h.usd_inr ? `, at ₹${h.usd_inr.toFixed(2)} a dollar` : ""}.</>,
        // the same lines as My Holdings: one with a price but no buy price is named, not half counted (R5O-004)
        h.totals.no_cost && <>Not in these totals: {h.totals.no_cost.symbols.join(", ")} ({h.totals.no_cost.count === 1 ? "no buy price" : "no buy prices"}), except Today, which includes {h.totals.no_cost.count === 1 ? "its" : "their"} change.</>,
        said && <span data-testid="holdings-prices">{said}{h.totals.pnl_partial ? " The gain or loss is of the lines with a price." : ""}</span>,
        usNote && <span data-testid="us-today"><NoBreak text={usNote} /></span>,
        (h.totals.other_session?.length ?? 0) > 0 && <>Today leaves out {h.totals.other_session!.join(", ")}: {h.totals.other_session!.length === 1 ? "its" : "their"} last change is from an earlier session.</>]} />
      <AsOf parts={[["Prices", h.prices_at], ["Holdings", h.updated_at]]} />
    </div>
  );
}

/** The year's estimate as bars that climb to it, what it comes from, the two regimes and the audit, and what the year is. `from`: the year it was moved from. */
function TaxSummary({ t, again, year, steps, regimes, from }: { again: () => void; t: Read<Tax>; year: TaxYear | null; steps: ReturnType<typeof taxClimb>; regimes: ReturnType<typeof regimesSaid>; from: number | null }) {
  const [audit, setAudit] = useState(false);
  if (t === null) return <PictureWait high={260} label="Working out the estimate" />;
  if (t === "error") return <Missed what="The tax report" again={again} />;
  const lines = taxLines(year).filter((b) => b.id !== "free").map((b) => ({ label: b.name, value: money(b.value, "INR"), tone: b.value > 0 ? "up" as const : b.value < 0 ? "down" as const : undefined }));
  return (
    <div className="k-stack" data-testid="tax-summary">
      {/* the tax report's own total (capital gains, F&O and intraday business income, slab, surcharge and cess), so the two pages agree */}
      {steps.length ? <><p className="k-note">Total tax estimate, {climbUnit(steps).words}</p><Climb steps={steps} label="How the tax adds up" testId="money-climb" /></> : <p className="k-note">Total tax estimate: {inr(0)}. No tax is due on this year's figures.</p>}
      {/* where the tax comes from: the F&O and intraday income beside the gains (R6O-014: ₹77,61,298 beside −₹59 and ₹0) */}
      {inLines([...lines, { label: "Sales", value: (year?.count ?? 0).toLocaleString("en-IN"), tone: undefined }]).map((row) => <FigureLine key={row[0].label} label="What the tax comes from" figures={row} />)}
      {regimes && <BoxRow icon="scale" tint="green" name={regimes.by < 0.5 ? "Both regimes come to the same" : `The ${regimes.less} regime comes to ${inr(regimes.by)} less`} testId="money-regimes">{`The ${regimes.other} regime comes to ${inr(regimes.otherTotal)}, on the same income`}</BoxRow>}
      {year?.audit && <BoxRow icon="receipt" tint="orange" name="Tax audit (section 44AB)" open={audit} onOpen={() => setAudit(!audit)} testId="tax-audit" below={audit ? <p className="small">{year.audit}</p> : undefined}>Whether your year needs one</BoxRow>}
      <p className="tiny muted">{year?.count ? `${year.count} sale${year.count === 1 ? "" : "s"} in ${year.label}.` : `No sales in ${year?.label ?? "this year"}.`}{year && from != null ? ` ${movedYearNote(from, year.fy, t.current_fy, "sales")}` : ""}{year && from == null && year.fy === t.current_fy - 1 ? ` ${year.label} is the year being filed.` : ""} An estimate to check with your CA.</p>
      {(t.updated_at || t.last_trade) && <p className="tiny muted" data-testid="tax-uploaded">{uploadedLine(t.updated_at, t.last_trade, (iso) => fmtDate(iso, { tz: "Asia/Kolkata" }))}</p>}
      {/* no "Prices as of": nothing on this card is at today's price, only sales already made (R66-008) */}
    </div>
  );
}

/** Figures in outlined strips of at most four: five and more take two strips. */
const inLines = <T,>(list: T[]): T[][] => (list.length <= 4 ? [list] : [list.slice(0, Math.ceil(list.length / 2)), list.slice(Math.ceil(list.length / 2))]).filter((x) => x.length);
const keepParts = (k: { keep: number; tax: number; late: number; lateName: string }): SharePart[] => [{ id: "keep", name: "You keep", value: k.keep, text: inr(k.keep), tint: "green" }, { id: "tax", name: "Tax", value: k.tax, text: inr(k.tax), tint: "blue" }, { id: "late", name: k.lateName, value: k.late, text: inr(k.late), tint: "orange" }];
/** The largest four schemes and the rest as one. */
const largestFunds = (list: { key: string; name: string; value: number | null }[]): SharePart[] => topAndOthers(list.filter((x) => (x.value ?? 0) > 0).map((x) => ({ id: x.key, name: fundName(x.name), value: x.value! })), 4, (value, n) => ({ id: "others", name: `${n} others`, value }));
/** A small bar and what each part of it is. */
function SmallSplit({ label, parts }: { label: string; parts: SharePart[] }) {
  const list = parts.filter((p) => p.value > 0).map((p, i) => ({ ...p, tint: p.tint ?? (p.id === "others" ? "grey" as const : PARTS[i % PARTS.length]) }));
  return <><SplitBar thin label={label} parts={list} /><ul className="money-key">{list.map((p) => <li key={p.id}><i className="kb-dot" data-tint={p.tint} />{p.name}</li>)}</ul></>;
}
