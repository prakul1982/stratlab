import { Fragment, useCallback, useEffect, useMemo, useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { api } from "../lib/api";
import { useApp } from "../lib/app";
import { fyLabel, fyLink, movedYearNote, openFy, taxHasData, yearHasTrades } from "../lib/fy";
import { fmtDate, inr, inrCompact, istToday, money, pct, signCls } from "../lib/format";
import { pnlLabel, priceNote, type Closes } from "../lib/holdingsEdit";
import { daysOf, drawnOf, HOLD_LINES, rateOf, type HoldHistory, type HoldRow } from "../lib/holdingsPicture";
import { uploadedLine } from "../lib/journalTax";
import { usTodayNote } from "../lib/marketHours";
import { useMarketRefresh } from "../lib/marketLive";
import { addDaysIso } from "../lib/mine";
import { AHEAD, AHEAD_MOST, aheadDays, cardRows, CARDS, cardsText, keptCards, lotsSaid, MONEY_VIEW, firstLine, moveCard, REGIME, taxBars, taxFigure, type CardId, type TaxYear } from "../lib/moneyHome";
import { usePersisted } from "../lib/persist";
import { offeredRanges } from "../lib/range";
import { TYPED, useViewState } from "../lib/viewState";
import { Calendar, Layers, Plus, Receipt, Upload, Wallet } from "../components/Icons";
import { NoBreak } from "../components/NoBreak";
import { PromoCountdown } from "../components/PromoCountdown";
import { AsOf } from "../components/ui";
import { Card, DataTable, Disclosure, EmptyState, FigureTable, Signed, type Column } from "../components/kit";
import { Behind, BehindPart, CalmHead, cutSpan, DateLine, HowMade, isSpan, Lines, Pick, PictureWait, PopButton, ShareBars, SpanPick, Tiles, ViewControls, type LineOf, type Tile } from "../components/viz";
import { SeeCalendar } from "./SpaceHomes";
import "./moneyhome.css";

/* /money, "Your money" (Release 246, the calm rule): what you own day by day, the year's tax and what it comes from, the dates ahead on one line, and the rest of
 * your money as four figures. Every figure is another Money page's own; the tables the page had are closed rows under the picture. */

type Totals = { value: number; invested: number; pnl: number | null; pnl_pct: number | null; day: number | null; day_pct: number | null; count: number; priced?: number;
  pnl_partial?: { priced: number; lines: number } | null;
  no_cost?: { count: number; symbols: string[]; value: number } | null; other_session?: string[]; session?: string | null };
type Holdings = { rows: HoldRow[]; totals: Totals; prices?: boolean; closes?: Closes; us?: (Totals & { in_total: boolean }) | null; usd_inr?: number | null; updated_at: string | null; prices_at?: string | null };
type Tax = { years: TaxYear[]; current_fy: number; updated_at: string | null; last_trade?: string | null; prices_at: string | null; trades: number; business_lines?: number; mf?: { count: number } | null; us_trades?: number };
type MoneyDate = { id: string; date: string; title: string; cat: string; detail: string };
type NetWorth = { totals: { assets: number; liabilities: number; net: number }; assets: unknown[]; liabilities: unknown[] };
type Funds = { total: { value: number; held: number } };
type Income = { received_total: number; received: unknown[]; ahead_total: number };
/** A read on its way (null), its answer, or that it couldn't be had. */
type Read<T> = T | null | "error";
const got = <T,>(v: Read<T>): T | null => (v && v !== "error" ? v : null);
function useRead<T>(path: string | null): Read<T> {
  const [v, setV] = useState<Read<T>>(null);
  useEffect(() => { if (!path) return; let live = true; setV(null); api<T>(path).then((x) => live && setV(x)).catch(() => live && setV("error")); return () => { live = false; }; }, [path]);
  return v;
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
  const { view: f, set } = useViewState("money", MONEY_VIEW, { line: HOLD_LINES.map((o) => o.value), regime: ["", "new", "old"], ahead: [...AHEAD.map((a) => a.value), TYPED] });
  const [h, setH] = useState<Read<Holdings>>(null), [history, setHistory] = useState<HoldHistory | null>(null), [noDays, setNoDays] = useState(false);
  const read = useCallback(() => api<Holdings>("/holdings"), []);
  useEffect(() => { read().then((v) => { setH(v); if (v.rows.length) api<HoldHistory>("/holdings/history").then(setHistory).catch(() => setNoDays(true)); }).catch(() => setH("error")); }, [read]);
  // value, gain or loss and Today again each minute while the stocks' markets trade; the tax beside it is not read again (LIVE-1)
  useMarketRefresh(["IN", "US"], () => { read().then(setH).catch(() => undefined); }, h !== null && h !== "error" && h.rows.length > 0);
  const t = useRead<Tax>("/tax"), worth = useRead<NetWorth>("/money/net-worth"), funds = useRead<Funds>("/money/mutual-funds");
  const held = got(h), income = useRead<Income>(held && held.rows.length ? "/holdings/corp-actions" : null);
  const today = istToday(), ahead = aheadDays(f.ahead), end = addDaysIso(today, ahead);
  const dates = useRead<{ events: MoneyDate[] }>(`/money/calendar?start=${today}&end=${end}&cats=tax,money,custom`);
  const next = useMemo(() => (got(dates)?.events ?? []).filter((e) => e.date >= today).sort((a, b) => a.date.localeCompare(b.date)), [dates, today]);

  // the Money pages' one rule for the year (lib/fy openFy): the one being filed now, or the latest year with sales when that has none (said in one line)
  const ok = got(t), years = ok?.years ?? [], full = years.filter(yearHasTrades);
  const has = (fy: number) => years.some((x) => x.fy === fy && yearHasTrades(x)), all = years.map((x) => x.fy);
  const own = ok ? openFy(all, ok.current_fy, has) : null, open = ok ? openFy(all, ok.current_fy, has, null, f.fy ? Number(f.fy) : null) : null;
  const year = open ? years.find((y) => y.fy === open.fy) ?? null : null, due = taxFigure(year, f.regime);

  const [kept, setKept] = usePersisted<string>("stratlab.money.cards", ""), cards = keptCards(kept), rowsOf = cardRows(cards);
  const put = (c: typeof cards) => setKept(cardsText(c));

  const owned = () => <Owned h={h} history={history} failed={noDays} f={f} set={set} />;
  const taxes = () => (
    <section className="viz-part money-side" aria-labelledby="money-tax">
      <div className="viz-headline"><h2 id="money-tax">{taxTitle(year ? year.fy : thisFy())}</h2>
        <ViewControls>
          <Pick label="Year" value={year ? String(year.fy) : ""} fallback={own ? String(own.fy) : ""} disabled={!full.length} onChange={(fy) => set({ fy: fy === String(own?.fy) ? "" : fy })} options={full.length ? full.map((y) => ({ value: String(y.fy), label: y.label.replace("FY ", "") })) : [{ value: "", label: fyLabel(year?.fy ?? thisFy()).replace("FY ", "") }]} testId="money-year" />
          <Pick label="Regime" value={due.regime ?? ""} disabled={!due.both} onChange={(regime) => set({ regime })} options={due.regime ? Object.entries(REGIME).map(([value, label]) => ({ value, label })) : [{ value: "", label: "New" }]} testId="money-regime" />
        </ViewControls></div>
      {t === null ? <PictureWait high={230} label="Working out this year's gains" />
        : t === "error" ? <p className="small muted">The tax report couldn't be opened just now. <Link className="link" to="/tax-report">Try the page</Link>.</p>
        : !taxHasData(t) ? (
          <div className="money-none"><p>Upload your broker's tradebooks to see each financial year's capital gains and the tax on them.</p><Link to="/tax-report" className="btn quiet sm">Add your tradebooks</Link></div>
        ) : (<>
          <div><p className="viz-big" data-testid="money-tax-total">{inr(due.value)}</p>
            <p className="k-note">An estimate{year?.count ? `, on ${year.count} sale${year.count === 1 ? "" : "s"}` : ""}, with 4% cess{due.regime ? `, under the ${due.regime} regime` : ""}.{open?.from != null ? ` ${fyLabel(year!.fy)} is the latest year with sales.` : ""}</p></div>
          <ShareBars one label="What the year's tax comes from" testId="money-tax-bars" rows={taxBars(year).map((b) => ({ id: b.id, name: b.name, share: Math.abs(b.value), text: b.value < 0 ? signed(b.value) : inr(b.value), tone: b.tone }))} />
        </>)}
      <p className="viz-hero-foot money-foot"><Link to={year ? fyLink("/tax-report", year.fy) : "/tax-report"} className="link" data-money="/tax-report">Tax report →</Link></p>
    </section>);
  const coming = () => (
    <section className="viz-part money-coming" aria-label="Coming up" data-testid="money-coming">
      <div className="viz-headline"><h2>Coming up</h2>
        <ViewControls><Pick label="Ahead" value={f.ahead} fallback="180" onChange={(a) => set({ ahead: a })} options={AHEAD} custom={{ kind: "days", unit: "days", min: 1, max: AHEAD_MOST }} testId="money-ahead" /><SeeCalendar to="/money/calendar" /></ViewControls></div>
      {dates === null ? <PictureWait high={236} label="Reading your money dates" />
        : dates === "error" ? <p className="small muted">Your money dates couldn't be read just now. <Link className="link" to="/money/calendar">Try the Calendar</Link>.</p>
        : !next.length ? <EmptyState title="Nothing dated yet" action={{ label: "Open the calendar", to: "/money/calendar" }}>Nothing in the days ahead asked for. Tax due dates show here, and the dates you add: an FD maturing, an EMI, a premium.</EmptyState>
        : (<>
          <DateLine today={today} end={end} label="The dates ahead" testId="money-line" dots={next.map((e, i) => ({ id: e.id, date: e.date, name: e.title, tone: i === 0 ? "orange" : e.cat === "tax" ? "blue" : "gold" }))} />
          <ul className="money-next">{next.slice(0, 4).map((e) => <li key={e.id}><b>{fmtDate(e.date, { year: false })}</b><span>{e.title}</span><span className="k-note">{firstLine(e.detail)}</span></li>)}</ul>
        </>)}
    </section>);
  const wait = " ";
  const nw = got(worth), mf = got(funds), inc = got(income), off = (v: Read<unknown>) => (v === "error" ? { sub: "couldn't be read just now", figure: "Open it" } : { sub: wait, figure: wait });
  const tiles: Tile[] = [
    { id: "net", name: "Net worth", to: "/money/net-worth", ...(!nw ? off(worth) : nw.assets.length + nw.liabilities.length ? { sub: nw.liabilities.length ? "what you own less what you owe" : "what you own, with nothing owed added", figure: inr(nw.totals.net) } : { sub: "shares, funds, deposits, loans", figure: "Add your accounts" }) },
    { id: "funds", name: "Mutual funds", to: "/money/mutual-funds", ...(!mf ? off(funds) : mf.total.held ? { sub: `${mf.total.held} scheme${mf.total.held === 1 ? "" : "s"} held`, figure: inr(mf.total.value) } : { sub: "the CAS from CAMS or KFintech", figure: "Add a statement" }) },
    { id: "income", name: "Dividends, 12 months", to: "/holdings#holdings-dividends", ...(h === "error" || (held && !held.rows.length) ? { sub: "worked out from what you hold", figure: "Add your holdings" } : !inc ? off(income) : { sub: "estimated, by record date", figure: inr(inc.received_total) }) },
    { id: "sold", name: year?.count ? `Sold in ${year.label}` : "Sold in the year", to: year ? fyLink("/tax-report", year.fy) : "/tax-report", ...(!ok ? off(t) : year?.count ? { sub: lotsSaid(year) || "lots sold", figure: `${year.count} lot${year.count === 1 ? "" : "s"}` } : { sub: "from your broker's tradebooks", figure: "Nothing sold yet" }) },
  ];
  const more = () => <section className="viz-part" aria-label="The rest of your money"><Tiles tiles={tiles} testId="money-more" /></section>;
  const part: Record<CardId, () => ReactNode> = { holdings: owned, tax: taxes, coming, more };

  const dateCols: Column<MoneyDate>[] = [{ key: "d", header: "Date", cell: (e) => <span className="nowrap">{fmtDate(e.date, { weekday: true, year: false })}</span>, csv: (e) => e.date },
    { key: "e", header: "What", rowHeader: true, wrap: true, cell: (e) => e.title }, { key: "x", header: "Detail", wrap: true, cell: (e) => e.detail || <span className="k-muted">–</span>, csv: (e) => e.detail }];
  const figCols: Column<{ k: string; v: number | null }>[] = [{ key: "k", header: "Figure", cell: (r) => r.k }, { key: "v", header: "Amount", cell: (r) => r.v }];
  const total = held?.totals;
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
        { id: "holdings", name: "My Holdings", count: held?.rows.length ?? null, what: "the totals, what is left out of them, and how old the prices are", csv: total && held.rows.length ? { name: "money-holdings", columns: figCols, rows: [{ k: "Current value (₹)", v: total.value }, { k: "Invested (₹)", v: total.invested }, { k: "Gain or loss (₹)", v: total.pnl }, { k: "Gain or loss (%)", v: total.pnl_pct }, { k: "Last session (₹)", v: total.day }] } : null,
          body: () => <BehindPart label="My Holdings"><HoldingsSummary h={h} markets={markets} /></BehindPart> },
        { id: "tax", name: "Tax", count: null, what: "the year's estimate, line by line, and the tax audit where one is due", csv: year ? { name: `money-tax-${year.fy}`, columns: figCols, rows: [{ k: "Total tax estimate", v: due.value }, { k: "Short-term gains", v: year.stcg.net }, { k: "Long-term gains", v: year.ltcg.net }, { k: "F&O and other business income", v: year.total?.income?.business ?? 0 }, { k: "Intraday income", v: year.total?.income?.intraday ?? 0 }] } : null,
          body: () => <BehindPart label="Tax"><TaxSummary t={t} year={year} from={open?.from ?? null} /></BehindPart> },
        { id: "dates", name: "Dates ahead", count: dates && dates !== "error" ? next.length : null, what: "your tax, EMI, maturity and premium dates", csv: next.length ? { name: "money-dates", columns: dateCols, rows: next } : null,
          body: () => <BehindPart label="Dates ahead">{next.length ? <DataTable label="Coming up" rows={next} rowKey={(e) => e.id} stack columns={dateCols} /> : <p className="k-note">{dates === null ? "Reading your money dates." : "Nothing dated in the days asked for."}</p>}</BehindPart> },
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
function Owned({ h, history, failed, f, set }: { h: Read<Holdings>; history: HoldHistory | null; failed: boolean; f: typeof MONEY_VIEW; set: (v: Partial<typeof MONEY_VIEW>) => void }) {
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
  return (
    <section className="viz-part money-side" aria-labelledby="money-own">
      <div className="viz-headline"><h2 id="money-own">My Holdings</h2>
        <ViewControls><SpanPick label="Period" times={times} options={offeredRanges(times)} value={span === "all" && !all ? f.p : span} fallback="1y" onChange={(p) => set({ p })} disabled={!all} testId="money-period" />
          <Pick label="Show" value={f.line} fallback="value" onChange={(line) => set({ line })} options={HOLD_LINES} disabled={!all} /></ViewControls></div>
      {h === null ? <PictureWait high={230} label="Adding up your holdings" />
        : h === "error" ? <p className="small muted">Your holdings couldn't be opened just now. <Link className="link" to="/holdings">Try the page</Link>.</p>
        : !some || !t ? (
          <div className="money-none"><p>No holdings yet. Bring the holdings file your broker gives you, or add stocks by hand.</p><Link to="/holdings" className="btn quiet sm">Add your holdings</Link></div>
        ) : (<>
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
function HoldingsSummary({ h, markets }: { h: Read<Holdings>; markets: Parameters<typeof usTodayNote>[0] }) {
  if (h === null) return <p className="k-note">Adding up your holdings.</p>;
  if (h === "error") return <p className="small muted">Your holdings couldn't be opened just now. <Link className="link" to="/holdings">Try the page</Link>.</p>;
  if (!h.rows.length) return <p className="small muted">No holdings yet. Bring the holdings file your broker gives you, or add stocks by hand.</p>;
  const usNote = usTodayNote(markets, h.us, h.usd_inr);
  return (
    <div className="k-stack" data-testid="holdings-summary">
      {(() => {
        const n = h.totals.count - (h.totals.no_cost?.count ?? 0);   // the lines the value is of
        const gone = h.totals.pnl == null;
        return (
          <FigureTable label="My Holdings totals" header="Holdings" valueHeader="Now" noteHeader="Change" rows={[
            { key: "value", label: `Value · ${n} stock${n === 1 ? "" : "s"}`, value: money(h.totals.value, "INR") },
            // DG-050: of the lines with a price only, said so, as My Holdings says it (DG-001)
            { key: "pnl", label: pnlLabel("Gain or loss", h.totals.pnl_partial), tone: signCls(h.totals.pnl), value: gone ? <span className="k-muted">{gainMissing(h.totals)}</span> : money(h.totals.pnl!, "INR"),
              note: h.totals.pnl_pct != null ? <Signed value={h.totals.pnl_pct}>{pct(h.totals.pnl_pct)}</Signed> : undefined },
            // "Today" only of today's session: the session the change belongs to is named when it is an earlier day (R41A)
            ...(h.totals.day != null ? [{ key: "day", label: h.totals.session && h.totals.session < istToday() ? "Last session" : "Today", tone: signCls(h.totals.day), value: money(h.totals.day, "INR") }] : []),
            ...(h.us && h.us.count > 0 ? [{ key: "us", label: "US stocks", value: money(h.us.value, "USD"),
              note: h.us.in_total && h.usd_inr ? `at ₹${h.usd_inr.toFixed(2)} a dollar` : undefined }] : []),
          ]} />);
      })()}
      {/* the same lines as My Holdings: one with a price but no buy price is named, not half counted (R5O-004) */}
      {h.totals.no_cost && <p className="small muted">Not in these totals: {h.totals.no_cost.symbols.join(", ")} ({h.totals.no_cost.count === 1 ? "no buy price" : "no buy prices"}), except Today, which includes {h.totals.no_cost.count === 1 ? "its" : "their"} change.</p>}
      {(() => { const n = priceNote(h.prices ?? true, h.closes, h.rows, (d) => fmtDate(d, { weekday: true, year: false })); return n && <p className="small muted" data-testid="holdings-prices">{n}{h.totals.pnl_partial ? " The gain or loss is of the lines with a price." : ""}</p>; })()}
      {usNote && <p className="small muted" data-testid="us-today"><NoBreak text={usNote} /></p>}
      {(h.totals.other_session?.length ?? 0) > 0 && <p className="small muted">Today leaves out {h.totals.other_session!.join(", ")}: {h.totals.other_session!.length === 1 ? "its" : "their"} last change is from an earlier session.</p>}
      <AsOf parts={[["Prices", h.prices_at], ["Holdings", h.updated_at]]} />
    </div>
  );
}

/** The year's estimate as the lines the page had, with the audit and what the year is. `from`: the year it was moved from. */
function TaxSummary({ t, year, from }: { t: Read<Tax>; year: TaxYear | null; from: number | null }) {
  if (t === null) return <p className="k-note">Working out this year's gains.</p>;
  if (t === "error") return <p className="small muted">The tax report couldn't be opened just now. <Link className="link" to="/tax-report">Try the page</Link>.</p>;
  if (!taxHasData(t)) return <p className="small muted">Upload your broker's tradebooks to see each financial year's capital gains and the tax on them.</p>;
  return (
    <div className="k-stack" data-testid="tax-summary">
      <FigureTable label="Tax estimate" header="Tax" valueHeader="Amount" noteHeader={null} rows={[
        // the tax report's own total (capital gains, F&O and intraday business income, slab, surcharge and cess), so the
        // two pages agree; the capital gains part alone said ₹0 beside a report of ₹77,61,298
        { key: "total", label: "Total tax estimate", value: money(year?.total?.available ? year.total.total ?? 0 : year?.tax_with_cess ?? 0, "INR") },
        // where the tax comes from: the F&O and intraday income beside the gains (R6O-014: ₹77,61,298 beside −₹59 and ₹0)
        ...(year?.total?.income?.business ? [{ key: "biz", label: "F&O and other business income", tone: signCls(year.total.income.business), value: money(year.total.income.business, "INR") }] : []),
        ...(year?.total?.income?.intraday ? [{ key: "intra", label: "Intraday income", tone: signCls(year.total.income.intraday), value: money(year.total.income.intraday, "INR") }] : []),
        { key: "stcg", label: "Short-term gains", tone: signCls(year?.stcg.net), value: money(year?.stcg.net ?? 0, "INR") },
        { key: "ltcg", label: "Long-term gains", tone: signCls(year?.ltcg.net), value: money(year?.ltcg.net ?? 0, "INR") },
      ]} />
      {/* the tax audit fact (turnover, the report's date, the penalty) is seven lines: behind a fold, so this card is not twice My Holdings' height (LIVE1C-051) */}
      {year?.audit && <Disclosure summary="Tax audit (section 44AB)" testId="tax-audit"><p className="small">{year.audit}</p></Disclosure>}
      <p className="tiny muted">{year?.count ? `${year.count} sale${year.count === 1 ? "" : "s"} in ${year.label}.` : `No sales in ${year?.label ?? "this year"}.`}{year && from != null ? ` ${movedYearNote(from, year.fy, t.current_fy, "sales")}` : ""}{year && from == null && year.fy === t.current_fy - 1 ? ` ${year.label} is the year being filed.` : ""} An estimate to check with your CA.</p>
      {(t.updated_at || t.last_trade) && <p className="tiny muted" data-testid="tax-uploaded">{uploadedLine(t.updated_at, t.last_trade, (iso) => fmtDate(iso, { tz: "Asia/Kolkata" }))}</p>}
      {/* no "Prices as of": nothing on this card is at today's price, only sales already made (R66-008) */}
    </div>
  );
}
