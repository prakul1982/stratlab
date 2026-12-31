import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { ApiError } from "../lib/api";
import { axisCrore, costProblems } from "../lib/mtfCost";
import { useApp } from "../lib/app";
import { eyebrowOf } from "../lib/eyebrow";
import { CRORE, inr, inrCompact, pct, pctPlain, signedInrCompact } from "../lib/format";
import { against, bookRows, CHANGES, filterOwn, LENTS, MARGIN_ALLOWED, MARGIN_FILTERS, MARGIN_VIEW, moneyAfter, MOVES, OWN, PARTS, SHOWS, STEPS, type BookKey, type BookRow, type BookStep } from "../lib/marginView";
import { dayText, desksApi, sharesShort, statusText, type CostIn, type CostOut, type MtfChange, type MtfOne, type MtfPage, type MtfRow } from "../lib/stockDesks";
import { useViewState } from "../lib/viewState";
import { LineChart } from "../components/Charts";
import { XYChart } from "../components/chart/XYChart";
import { AlertButton } from "../components/AlertForm";
import { Info } from "../components/ui";
import { Behind, BehindPart, CalmHead, ColumnPick, cutSpan, filterChips, FilterBar, holdsOf, HowMade, isSpan, parseCustom, Pick, PictureWait, shownColumns, spanName, SpanPick, ViewControls } from "../components/viz";
import { Card, CardHead, ChartFrame, DataTable, Delta, EmptyState, ErrorState, FactTable, Field, FormActions, FormGrid, PlanNote, Skeleton, StockPicker, usePhone, useRange, type Column } from "../components/kit";
import { BoxRow, GainBars, ShareBoxes, SplitBar, Tag } from "../components/kit/blocks";
import { EvenGrid } from "../components/invest/EvenGrid";
import "./margin.css";
import { Figures } from "../components/invest/Figures";

/* /invest/margin-funding (the picture leads since Release 241): the money brokers together had lent under the margin trading facility, day by day since it was
 * first kept; the reader's own holdings and watchlist under it; and what a position of their own costs and does to their money. Dated facts and arithmetic: no
 * "risky" labels, no ranking, and the book is drawn in one neutral colour (a bigger book is not good or bad news). Today's numbers and the calculator on every
 * plan; history and the alert on a funded level on Basic. */

/** A change as "+₹296 cr (+0.2%)". The figures arrive in crore. */
const chg = (c: MtfChange | undefined) => (c ? `${signedInrCompact(c.crore * CRORE)} (${pct(c.pct, 1)})` : "–");
/** An exact figure in crore for tooltips and tables: ₹1,51,134.12 cr. */
const exact = (crore: number | null | undefined) => (crore == null ? "–" : `${crore < 0 ? "−" : ""}${inr(Math.abs(crore), 2)} cr`);
const cr = (crore: number | null | undefined) => (crore == null ? "–" : inrCompact(crore * CRORE));
const noYear = (day: string | null | undefined) => dayText(day).replace(/ \d{4}$/, "");
const monthOf = (day: string) => new Date(`${day}T00:00:00Z`).toLocaleString("en-GB", { month: "long", year: "numeric", timeZone: "UTC" });

/** One stock's own view, under the filters; the cross on its chip closes it. */
function OneStock({ symbol }: { symbol: string }) {
  const [d, setD] = useState<MtfOne | null>(null);
  const [error, setError] = useState<string | null>(null), [tries, setTries] = useState(0);
  useEffect(() => {
    let live = true;
    desksApi.mtfOne(symbol).then((x) => live && setD(x)).catch((e) => live && setError(e instanceof ApiError ? e.message : "That stock couldn't be read."));
    return () => { live = false; };
  }, [symbol, tries]);
  const h = useMemo(() => d?.history ?? [], [d?.history]);
  const days = useMemo(() => h.map((x) => x.day), [h]);
  const rng = useRange("mtf-stock", days);
  const shown = h.slice(rng.from);
  const actions = d?.full && d.funded ? <AlertButton region="IN" symbol={symbol} condition="mtf_above" label="Alert on a level" /> : undefined;
  const title = `${symbol}: margin funded`;
  if (error || !d || !d.funded) {
    return (
      <Card id="mtf-one">
        <CardHead title={title} actions={actions} />
        {error ? <ErrorState title="That stock couldn't be read" action={{ label: "Try again", onClick: () => { setError(null); setTries((n) => n + 1); } }}>{error}</ErrorState>
          : !d ? <Skeleton label={`Reading ${symbol}`} lines={3} />
          : <EmptyState title={`No margin funding in ${d.as_of ? dayText(d.as_of) : "the newest disclosure"}`}>
              {d.as_of ? `${symbol} had no margin funding in the exchange's disclosure of ${dayText(d.as_of)}.` : "Nothing yet."}</EmptyState>}
      </Card>
    );
  }
  const canDraw = d.full && h.length >= 2;
  return (
    <ChartFrame id="mtf-one" title={title} actions={actions} ranges={canDraw ? rng.options : undefined} range={rng.value} onRange={rng.pick} rangeFor={{ chart: "mtf-stock", times: days }}
      stats={
        <FactTable label={`${symbol}'s margin funding`} figureHead="Amount" noteHead="What it is" rows={[
          { id: "funded", k: `Funded on ${dayText(d.as_of).replace(/ \d{4}$/, "")}`, v: cr(d.crore), n: d.pct_shares != null ? <>{pctPlain(d.pct_shares, 2)} of shares issued<Info label="Of shares issued">{d.about.pct_shares}</Info></> : undefined },
          { id: "shares", k: "Shares funded", v: sharesShort(d.shares) },
          { id: "mcap", k: "Of market value", v: pctPlain(d.pct_mcap, 2), n: <>at the close of {inr(d.close, 2)}<Info label="Of market value">{d.about.pct_mcap}</Info></> },
          { id: "day", k: "That day", v: <>{d.day ? signedInrCompact(d.day.crore * CRORE) : "–"}{d.day && <> <Delta value={d.day.crore}>{pct(d.day.pct, 1)}</Delta></>}</>, n: `30 days: ${chg(d.d30)}` },
          ...(d.d90 ? [{ id: "d90", k: "Over 90 days", v: chg(d.d90), n: `since ${dayText(d.d90.from)}` }] : []),
        ]} />
      }
      table={canDraw ? { label: `${symbol}'s margin funding by day`, rows: [...shown].reverse(), rowKey: (r) => r.day,
        columns: [{ key: "day", header: "Day", rowHeader: true, cell: (r) => <b>{dayText(r.day)}</b> }, { key: "crore", header: "Funded", numeric: true, cell: (r) => exact(r.crore) },
          { key: "shares", header: "Shares funded", numeric: true, cell: (r) => sharesShort(r.shares) }, { key: "pct", header: "Of shares issued", numeric: true, cell: (r) => pctPlain(r.pct_shares, 2) }] } : undefined}>
      {!d.full ? <p className="k-small" data-testid="mtf-locked">A year of {symbol}'s margin funding, and an alert when it crosses a level, are on the <Link className="link" to="/plans">{d.plan_needed} plan</Link>.</p>
        : h.length < 2 ? <EmptyState title="Not enough days to draw yet">The chart appears once two days of the exchange's disclosure are in.</EmptyState>
        : <LineChart lines={[{ values: shown.map((x) => x.crore), color: "var(--pos-call)", width: 2, label: "Funded" }]} labels={shown.map((x) => dayText(x.day))} times={shown.map((x) => x.day)}
            ranges={false} table={false} format={exact} axisFormat={axisCrore} height={180} ariaLabel={`${symbol}'s margin-funded amount by day, in rupees crore`} />}
    </ChartFrame>
  );
}

const START: Record<keyof CostIn, string> = { buy: "1000", qty: "100", margin_pct: "25", rate_pct: "15", days: "30", charges: "", price: "", maint_pct: "" };

/** The reader's own position: its boxes, what it costs, and what a move of the share's price does to their own money. */
function Calculator({ step, setStep }: { step: string; setStep: (v: string) => void }) {
  const [f, setF] = useState(START);
  // the answer with the days it was worked out for, so its words never read another day count than its figures
  const [out, setOut] = useState<(CostOut & { for_days: number }) | null>(null);
  const [busy, setBusy] = useState(false);
  const [touched, setTouched] = useState<Partial<Record<keyof CostIn, boolean>>>({});
  const [server, setServer] = useState<Record<string, string>>({});
  const [failed, setFailed] = useState<string | null>(null);
  const errs = costProblems(f);
  const bad = Object.keys(errs).length > 0;
  const shownErr = (k: keyof CostIn) => (touched[k] ? errs[k] : undefined) ?? server[k];
  const set = (k: keyof CostIn) => (e: React.ChangeEvent<HTMLInputElement>) => {
    const v = e.target.value;
    setF((x) => ({ ...x, [k]: v })); setTouched((t) => ({ ...t, [k]: true })); setServer({}); setFailed(null);
    setOut(null);                  // the old answer is for the old figures: it goes as soon as one changes
  };
  const run = async (e?: React.FormEvent) => {
    e?.preventDefault();
    if (bad) { setTouched(Object.fromEntries(Object.keys(START).map((k) => [k, true]))); setOut(null); return; }
    const n = (k: keyof CostIn) => (f[k].trim() === "" ? null : Number(f[k].replace(/,/g, "")));
    const body = { buy: n("buy"), qty: n("qty"), margin_pct: n("margin_pct"), rate_pct: n("rate_pct"), days: n("days"), charges: n("charges") ?? 0,
      price: n("price"), maint_pct: n("maint_pct") ?? 0 } as CostIn;
    setBusy(true);
    try { setOut({ ...(await desksApi.cost(body)), for_days: body.days }); }
    catch (err) {
      setOut(null);
      const fields = err instanceof ApiError ? (err as ApiError & { fields?: Record<string, string> }).fields : undefined;
      if (fields && Object.keys(fields).length) setServer(fields);
      else setFailed(err instanceof Error ? err.message : "That couldn't be worked out just now.");
    } finally { setBusy(false); }
  };
  // the example position is worked out on arrival, so the card opens with an answer rather than an empty form
  useEffect(() => { void run(); }, []);   // eslint-disable-line react-hooks/exhaustive-deps
  const days = out?.for_days ?? 0;
  const each = parseCustom(step), size = each?.kind === "number" ? each.n : Number(step) || 10;
  const after = out ? moneyAfter(out, size) : null;
  const halves = out ? [{ id: "own", name: "Your money", value: out.own, text: inr(out.own), tint: "blue" as const }, { id: "lent", name: "The broker’s money", value: out.funded, text: inr(out.funded), tint: "gold" as const }] : [];
  return (
    <Card id="mtf-cost" className="viz-card inv-board">
      <div className="mf-own">
        <div className="viz-part mf-form">
          <div className="viz-headline"><h2>What your position costs<Info label="Your MTF position">Enter your own position. Interest is worked out daily on the funded amount, as most brokers charge it. Check your broker's contract note for the exact figures.</Info></h2><span className="k-note">arithmetic on your numbers</span></div>
          <FormGrid onSubmit={run} label="Your MTF position">
            <Field label="Buy price" unit="₹" inputMode="decimal" placeholder="1000" value={f.buy} onChange={set("buy")} error={shownErr("buy")} info="The price you pay for each share." />
            <Field label="Shares" inputMode="numeric" placeholder="100" value={f.qty} onChange={set("qty")} error={shownErr("qty")} />
            <Field label="Your margin" unit="%" inputMode="decimal" value={f.margin_pct} onChange={set("margin_pct")} error={shownErr("margin_pct")} rule="More than 0, less than 100" info="The part of the buy value you pay yourself. The broker funds the rest." />
            <Field label="Interest" unit="% / yr" inputMode="decimal" value={f.rate_pct} onChange={set("rate_pct")} error={shownErr("rate_pct")} rule="0 to 60" info="The broker's yearly interest rate on the funded amount, charged daily." />
            <Field label="Days held" inputMode="numeric" value={f.days} onChange={set("days")} error={shownErr("days")} rule="0 to 3,650" info="How many days the funding stays open." />
            <Field label="Charges" unit="₹" inputMode="decimal" placeholder="None" value={f.charges} onChange={set("charges")} error={shownErr("charges")} info="Pledge charges, brokerage and anything else, all told for the whole holding period." />
            <Field label="Price now" unit="₹" inputMode="decimal" placeholder="Optional" value={f.price} onChange={set("price")} error={shownErr("price")} info="Add today's price to see the position's profit or loss after interest and charges, and the margin left." />
            <Field label="Margin to keep" unit="%" inputMode="decimal" placeholder="Optional" value={f.maint_pct} onChange={set("maint_pct")} error={shownErr("maint_pct")} info="The margin your broker asks you to keep, as a percent of the position's value. Add it to see the price where your margin falls under it." />
            <FormActions>
              <button className="btn" disabled={busy}>{busy ? "Working it out…" : "Work it out"}</button>
            </FormActions>
          </FormGrid>
          {out && after && <div className="mf-split"><SplitBar label="Who pays for the shares" parts={halves} /><ShareBoxes label="Who pays for the shares" cols={1} parts={halves} /></div>}
        </div>
        <div className="viz-part mf-money">
          <div className="viz-headline"><h2>What it does to your own money</h2><Pick label="Price steps" value={step} fallback="10" onChange={setStep} options={MOVES} custom={{ kind: "number", unit: "%", min: 1, max: 50, step: 0.5 }} /></div>
          {!out || !after ? (busy ? <Skeleton label="Working it out" lines={8} />
            : bad ? <p className="k-small" data-testid="mtf-cost-wait">Fix the figures marked beside this to see what the position costs.</p>
            : failed ? <ErrorState title="That couldn't be worked out" action={{ label: "Try again", onClick: () => { void run(); } }}>{failed}</ErrorState>
            : <p className="k-small" data-testid="mtf-cost-wait">Press Work it out for these figures.</p>) : (<>
            <Figures testId="mtf-cost-out" label={`Holding for ${days} day${days === 1 ? "" : "s"}`} cols={3} figures={[
              { label: "Your money", value: inr(out.own), note: `of ${inr(out.value)}` }, { label: "Borrowed", value: inr(out.funded), note: `${pctPlain(out.value ? out.funded / out.value * 100 : 0, 0)} of it, from the broker` },
              { label: `Interest, ${days} day${days === 1 ? "" : "s"}`, value: inr(out.interest, 2), note: `${inr(out.interest_day, 2)} a day`, tone: "down" },
              { label: "Costs in all", value: inr(out.costs, 2), note: `${out.cost_pct_own != null ? `${pctPlain(out.cost_pct_own, 2)} of your money` : "interest and charges"}${out.costs > out.interest ? `, ${inr(out.costs - out.interest, 2)} of it charges` : ""}` },
              { label: "Breaks even at", value: inr(out.breakeven, 2), note: `${pct(out.breakeven_pct, 2)} on the price`, icon: "scale", tint: "blue" },
              { label: "Broker asks for more under", value: out.breach_price != null ? inr(out.breach_price, 2) : "–", icon: "warn", tint: "orange", tone: out.breach_price != null ? "due" : undefined,
                note: out.breach_price == null ? "add the margin to keep" : (out.breach_fall_pct ?? 0) > 0 ? `${pctPlain(out.breach_fall_pct, 2)} under ${inr(out.breach_from, 2)}` : `already there at ${inr(out.breach_from, 2)}` },
              ...(out.pnl != null ? [{ label: `At ${inr(out.price, 2)}`, value: `${out.pnl < 0 ? "−" : "+"}${inr(Math.abs(out.pnl), 2)}`, note: `${pct(out.pnl_pct_own, 1)} of your money`, icon: "line" as const, tint: "blue" as const, tone: out.pnl < 0 ? "down" as const : "up" as const },
                { label: "Margin left then", value: pctPlain(out.margin_now_pct, 1), note: "of the position's value", icon: "percent" as const, tint: "blue" as const }] : [])]} />
            <GainBars testId="mtf-moves" label={`What moves of the share's price do to your ${inr(out.own)}, after interest and charges`} rows={after.map((m) => ({ id: String(m.move), value: m.pct, text: pct(m.pct, 1), pct: signedInrCompact(m.rupees),
              name: m.move ? `Price ${m.move > 0 ? "up" : "down"} ${Math.abs(m.move)}%` : "Price as bought" }))} />
            <p className="k-note">After {days} day{days === 1 ? "" : "s"} of interest and your charges.{after.some((m) => m.pct < -100) ? " Below −100% is a loss of more than you put in." : ""}</p>
          </>)}
        </div>
      </div>
    </Card>
  );
}

const BOOK_EXTRA = ["net", "opened", "share", "days"], MINE_EXTRA = ["shares", "mcap", "close", "d90", "issued"];
const SAID: Record<BookKey, string> = { end: "Money lent by brokers to buy shares", fresh: "New money lent by brokers to buy shares", liquidated: "Money paid back to brokers", net: "New lending less what was paid back" };

export function MarginFundingPage() {
  const { me } = useApp();
  const [, setParams] = useSearchParams(), phone = usePhone();
  const { view: f, set, reset } = useViewState("mtf", MARGIN_VIEW, MARGIN_ALLOWED, ["s"]);
  const pick = f.s.toUpperCase();
  const [p, setP] = useState<MtfPage | null>(null);
  const [error, setError] = useState<string | null>(null);
  const load = useCallback(() => {
    setError(null);
    desksApi.mtf().then(setP).catch((e) => setError(e instanceof ApiError ? e.message : "The margin funding numbers couldn't be read."));
  }, []);
  useEffect(load, [load]);
  const m = p?.market ?? null, all = useMemo(() => p?.market.history ?? [], [p]), times = useMemo(() => all.map((x) => x.day), [all]);
  const rng = useRange("mtf-market", times);           // O4: the one standard range, remembered for this chart
  const range = isSpan(f.range, times) ? f.range : rng.value, draws = !!p?.full && all.length >= 2;
  const setRange = (r: string) => { if (!r.startsWith("c:")) rng.pick(r); set({ range: r }); };
  const show = f.show as BookKey, by = f.by as BookStep, unit = by === "day" ? "Day" : by === "week" ? "Week" : "Month";
  const kept = useMemo(() => cutSpan(all, range), [all, range]), rows = useMemo(() => bookRows(kept, by), [kept, by]);
  const name = useCallback((r: BookRow) => (by === "month" ? monthOf(r.day) : by === "week" && r.from !== r.day ? `${noYear(r.from)} to ${dayText(r.day)}` : dayText(r.day)), [by]);
  const drawn = useMemo(() => rows.filter((r) => r[show] != null), [rows, show]);
  // an area stands on nothing; over days whose amounts are close together the line has its own scale instead, and the note says so
  const vals = drawn.map((r) => r[show]!), low = Math.min(...vals), high = Math.max(...vals), flat = show === "end" && low > high * 0.6, top = drawn.find((r) => r[show] === high);

  const mine = useMemo(() => filterOwn(p?.rows ?? [], f), [p, f]), funded = mine.filter((r) => r.funded);
  const open = (s: string) => { setParams((was) => { const x = new URLSearchParams(was); x.set("s", s); return x; }); window.scrollTo({ top: 0 }); };

  const book: Column<BookRow>[] = [
    { key: "day", header: unit, rowHeader: true, cell: (r) => <b>{name(r)}</b>, sortValue: (r) => r.day, csv: (r) => r.day, csvHeader: by === "day" ? "Day" : `${unit}'s last day` },
    { key: "end", header: "Funded", numeric: true, info: p?.about.book, cell: (r) => exact(r.end), sortValue: (r) => r.end, csv: (r) => r.end, csvHeader: "Funded (₹ cr)" },
    { key: "fresh", header: "New", numeric: true, info: "New lending in those days.", cell: (r) => exact(r.fresh), sortValue: (r) => r.fresh, csv: (r) => r.fresh, csvHeader: "New (₹ cr)" },
    { key: "liq", header: "Closed", numeric: true, info: "Lending paid back as positions were closed.", cell: (r) => exact(r.liquidated), sortValue: (r) => r.liquidated, csv: (r) => r.liquidated, csvHeader: "Closed (₹ cr)" },
    { key: "net", header: "New less closed", numeric: true, cell: (r) => exact(r.net), sortValue: (r) => r.net, csv: (r) => r.net, csvHeader: "New less closed (₹ cr)" },
    { key: "opened", header: "New, of the funded", numeric: true, info: "The new lending as a percent of the amount funded at the end.", cell: (r) => (r.fresh == null ? "–" : pctPlain(r.fresh / r.end * 100, 1)), sortValue: (r) => (r.fresh == null ? null : r.fresh / r.end), csv: (r) => (r.fresh == null ? null : Number((r.fresh / r.end * 100).toFixed(2))), csvHeader: "New, of the funded (%)" },
    { key: "share", header: "Since the first", numeric: true, info: "The amount funded against the first line shown.", cell: (r) => pct((r.end / (rows[0]?.end || 1) - 1) * 100, 1), sortValue: (r) => r.end, csv: (r) => Number(((r.end / (rows[0]?.end || 1) - 1) * 100).toFixed(2)), csvHeader: "Since the first (%)" },
    ...(by === "day" ? [] : [{ key: "days", header: "Days counted", numeric: true, cell: (r: BookRow) => r.days }]),
  ];
  const change = (k: "day" | "d30" | "d90", header: string, long: string): Column<MtfRow>[] => [
    { key: k, header, numeric: true, cell: (r) => chg(r[k]), sortValue: (r) => r[k]?.crore ?? null, csv: (r) => r[k]?.crore ?? null, csvHeader: `${long} (₹ cr)` },
    { key: `${k}pct`, header: `${long}, %`, csvOnly: true, cell: (r) => pct(r[k]?.pct, 1), csv: (r) => r[k]?.pct ?? null, csvHeader: `${long} (%)` }];
  const own: Column<MtfRow>[] = [
    { key: "stock", header: "Stock", rowHeader: true, sortValue: (r) => r.symbol, csv: (r) => r.symbol, cell: (r) => (
      <>
        <a className="link" href={`?s=${encodeURIComponent(r.symbol)}`} onClick={(e) => { e.preventDefault(); open(r.symbol); }}><b>{r.symbol}</b></a>
        <span className="k-sub-line">{r.held ? "You hold it" : "Watchlist"}</span>
      </>) },
    { key: "whose", header: "Yours by", csvOnly: true, cell: (r) => (r.held ? "Holding" : "Watchlist"), csv: (r) => (r.held ? "Holding" : "Watchlist") },
    { key: "funded", header: "Funded", numeric: true, info: p?.about.amount, cell: (r) => cr(r.crore), sortValue: (r) => r.crore ?? null, csv: (r) => r.crore ?? null, csvHeader: "Funded (₹ cr)" },
    { key: "pct", header: "Of shares issued", info: p?.about.pct_shares, numeric: true, cell: (r) => pctPlain(r.pct_shares, 2), sortValue: (r) => r.pct_shares ?? null, csv: (r) => r.pct_shares ?? null, csvHeader: "Of shares issued (%)" },
    ...change("day", "Day", "Change on the day"), ...change("d30", "30 days", "Change in 30 days"),
    { key: "shares", header: "Shares funded", numeric: true, cell: (r) => sharesShort(r.shares), sortValue: (r) => r.shares ?? null, csv: (r) => r.shares ?? null },
    { key: "mcap", header: "Of market value", numeric: true, info: p?.about.pct_mcap, cell: (r) => pctPlain(r.pct_mcap, 2), sortValue: (r) => r.pct_mcap ?? null, csv: (r) => r.pct_mcap ?? null, csvHeader: "Of market value (%)" },
    { key: "close", header: "Close", numeric: true, cell: (r) => (r.close == null ? "–" : inr(r.close, 2)), sortValue: (r) => r.close ?? null, csv: (r) => r.close ?? null, csvHeader: "Close (₹)" },
    ...change("d90", "90 days", "Change in 90 days"),
    { key: "issued", header: "Shares issued", numeric: true, cell: (r) => sharesShort(r.issued), sortValue: (r) => r.issued ?? null, csv: (r) => r.issued ?? null },
  ];

  const off = (k: (typeof MARGIN_FILTERS)[number]) => () => set({ [k]: MARGIN_VIEW[k] }), clear = () => { rng.pick("all"); reset([...MARGIN_FILTERS]); };
  const chips = filterChips([{ label: "Its own view", value: pick, onRemove: off("s") }, ...(draws ? [{ label: "Period", value: range, fallback: "all", options: [{ value: range, label: spanName(range) }], onRemove: () => setRange("all") }, { label: "Show", value: show, fallback: "end", options: SHOWS, onRemove: off("show") }, { label: "By", value: by, fallback: "day", options: STEPS, onRemove: off("by") }] : []),
    ...(p?.rows.length ? [{ label: "Whose", value: f.who, options: OWN, onRemove: off("who") }, { label: "Of shares issued", value: f.part, options: PARTS, unit: "%", onRemove: off("part") }, { label: "Funded", value: f.lent, options: LENTS, unit: "₹ cr", onRemove: off("lent") }, { label: "Change in 30 days", value: f.d30, options: CHANGES, unit: "%", onRemove: off("d30") }] : [])]);
  const reason = p && p.status.reason && p.status.status !== "ok" ? p.status.reason : null, day = noYear(m?.as_of), first = kept[0], grown = draws && kept.length > 1 ? against(first?.end, m?.end) : null;
  const moved = m?.end != null && m.start != null ? m.end - m.start : null, yours = p?.rows ?? [];
  return (
    <div className="k-page mf-page">
      <CalmHead eyebrow={eyebrowOf("/invest/margin-funding")} title={m?.end != null ? `${cr(m.end)} of borrowed money` : "Margin funding"} label="Margin funding"
        lede={`Shares bought with money lent by brokers${grown ? `: ${grown}${/was$/.test(grown) ? "" : " it was"} in ${monthOf(first!.day)}` : ""}.`}
        asOf={p?.status.as_of} asOfPending={!p && !error} info={<>How much of the market is bought with money brokers lend under the margin trading facility (MTF), and what your own position costs. The exchange publishes each trading day's figures on the next trading day, so before that day's figures come out, the newest day shown is two trading days back.{p ? <> {p.note} Source: {p.source}.</> : null}</>}   // the timing note is behind the (i) (VR1-116)
        infoLabel="Where the numbers come from" />
      {!error && (
        <FilterBar onReset={clear} chips={chips} moreSet={[f.who, f.part, f.lent, f.d30].filter(Boolean).length} more={yours.length ? [{ name: "Your holdings and watchlist", children: <>
          <Pick label="Whose" value={f.who} fallback="" onChange={(x) => set({ who: x })} options={OWN} />
          <Pick label="Of shares issued" value={f.part} fallback="" onChange={(x) => set({ part: x })} options={PARTS} custom={{ kind: "range", unit: "%", step: 0.01, ...holdsOf(yours.map((r) => r.pct_shares), 10) }} />
          <Pick label="Funded" value={f.lent} fallback="" onChange={(x) => set({ lent: x })} options={LENTS} custom={{ kind: "range", unit: "₹ cr", ...holdsOf(yours.map((r) => r.crore)) }} />
          <Pick label="Change in 30 days" value={f.d30} fallback="" onChange={(x) => set({ d30: x })} options={CHANGES} custom={{ kind: "range", unit: "%", ...holdsOf(yours.map((r) => r.d30?.pct)) }} /></> }] : undefined}>
          <Field label="Look up a stock">{(id) => <StockPicker id={id} value={pick} placeholder="Any stock's margin funding" onPick={(s) => open(s)} />}</Field>
          {(p ? draws : me?.plan_info?.features?.mtf !== false) && <SpanPick label="Period" times={times} options={rng.options} value={range} fallback="all" onChange={setRange} />}
        </FilterBar>)}
      {reason && <p className="k-note" data-testid="mtf-status" role="status">{reason}</p>}
      {pick && <OneStock key={pick} symbol={pick} />}
      {error ? <ErrorState title="The margin funding numbers couldn't be read" action={{ label: "Try again", onClick: load }}>{error}</ErrorState>
        : !p || !m ? <Card className="viz-card"><div className="viz-part"><PictureWait high={phone ? 330 : 400} label="Reading the margin trading disclosure" /></div></Card> : (
        <Card className="viz-card inv-board" label="The market's MTF book" testId="mtf-market">
          <div className="viz-part">
            {!m.as_of ? <EmptyState title="No margin funding data yet">{p.status.reason ?? "The exchange's first disclosure will show here once it is published."}</EmptyState>
              : !p.full ? <PlanNote>The book day by day is on the {p.plan_needed} plan.</PlanNote>
              : all.length < 2 ? <EmptyState title="Not enough days to draw yet">The chart appears once two days of the exchange's disclosure are in.</EmptyState> : (<>
                <div className="viz-headline"><h2>{SAID[show]}<Info label="The market's MTF book">{p.about.book}</Info></h2><span className="k-note">{show === "end" ? `at the end of each ${unit.toLowerCase()}` : `each ${unit.toLowerCase()}`}{flat ? "; the scale starts near the lowest" : ""}</span>
                  <ViewControls label="What is drawn"><Pick label="Show" value={show} fallback="end" onChange={(x) => set({ show: x })} options={SHOWS} /><Pick label="By" value={by} fallback="day" onChange={(x) => set({ by: x })} options={STEPS} /></ViewControls></div>
                {drawn.length < 2 ? <EmptyState title="Not enough to draw" action={{ label: "Every day held", onClick: () => { rng.pick("all"); set({ range: "all", by: "day" }); } }}>These days make a single {unit.toLowerCase()}. Try more days, or a shorter step.</EmptyState>
                  : <XYChart key={`${range}-${by}-${show}`} series={[{ values: vals, color: "var(--pos-call)", width: 2, label: SHOWS.find((o) => o.value === show)!.label, area: flat || show === "net" ? undefined : { base: 0, color: "var(--pos-call)" } }]} labels={drawn.map(name)} times={drawn.map((r) => r.day)}
                      refs={show === "net" ? [{ v: 0, strong: true }] : []} includeZero={!flat} ranges={false} table={false} format={exact} axisFormat={axisCrore} height={phone ? 220 : 280} ariaLabel={`${SAID[show]}, by ${unit.toLowerCase()}, in rupees crore`} />}
              </>)}
          {m.as_of && <Figures label="The market's margin funding" figures={[
            { label: `Lent on ${day}`, value: cr(m.end), note: m.stocks != null ? `${m.stocks.toLocaleString("en-IN")} stocks` : undefined },
            { label: "That day", value: moved != null ? signedInrCompact(moved * CRORE) : "–", tone: moved == null ? undefined : moved < 0 ? "down" : "up", note: m.start ? pct((moved ?? 0) / m.start * 100, 1) : undefined },
            { label: "New that day", value: cr(m.fresh), note: "lent" }, { label: "Closed that day", value: cr(m.liquidated), note: "paid back" },
            { label: "Over 30 days", tone: !m.d30 ? undefined : m.d30.crore < 0 ? "down" : "up", value: m.d30 ? signedInrCompact(m.d30.crore * CRORE) : "–", note: m.d30 ? `${pct(m.d30.pct, 1)} since ${noYear(m.d30.from)}` : "Needs 30 days of data" },
            ...(draws && top && drawn.length > 1 ? [{ label: show === "end" ? "Most in the period" : `Largest ${unit.toLowerCase()}`, value: cr(high), note: name(top) }] : [])]} />}
          </div>
          <div className="viz-part" data-testid="mtf-yours">
            <div className="viz-headline"><h2>Your shares</h2><span className="k-note">{funded.length > 0 ? `${funded.length} of ${mine.length} you hold or watch had money lent against them on ${day}` : "margin funding on what you hold or watch"}</span></div>
            {!yours.length ? <p className="k-small">Add Indian stocks to <Link className="link" to="/holdings">My Holdings</Link> or your <Link className="link" to="/research/watchlist">watchlist</Link>, or look one up above.</p>
              : !funded.length ? <p className="k-small">{mine.length ? "None of them had margin funding in the newest disclosure." : "None of them matches these filters."}</p>
              : <EvenGrid cols={2} label="Your shares with money lent against them">{[...funded.slice(0, 8).map((r) => <div className="gap-card" key={r.symbol} data-id={r.symbol}><BoxRow icon="bank" tint="blue" name={r.symbol} tags={<Tag tint={r.held ? "blue" : "grey"}>{r.held ? "Held" : "Watching"}</Tag>} onOpen={() => open(r.symbol)} value={cr(r.crore)} under={r.d30 ? `${pct(r.d30.pct, 1)} in 30 days` : "lent against it"}>
                {r.pct_shares != null ? `${pctPlain(r.pct_shares, 2)} of its shares` : null}</BoxRow></div>),
                <BoxRow key="add" icon="search" tint="grey" dashed name="Add a stock" to="/research/watchlist">to your watchlist, or look one up above</BoxRow>]}</EvenGrid>}
          </div>
        </Card>)}
      {(p || error) && <Calculator step={f.step} setStep={(x) => set({ step: x })} />}   {/* Release 236: drawn with the figures above it, which would push it off the screen */}
      {p && !error && <Behind page="mtf" rows={[
        mine.length > 0 && { id: "mine", icon: "people", tint: "blue", testId: "mtf-mine", name: "Your holdings and watchlist", count: mine.length, what: "the amount funded, of the shares issued, its change over a day and 30 days",
          csv: { name: "margin funding your stocks", label: "Margin funding for your stocks", columns: own, rows: mine }, body: () => (
            <BehindPart label="Your holdings and watchlist" tools={<ColumnPick all={own} value={f.mycols} extra={MINE_EXTRA} onChange={(x) => set({ mycols: x })} />}>
              <DataTable stack label="Margin funding for your stocks" rows={mine} rowKey={(r) => r.symbol} rowAttrs={(r) => ({ "data-stock": r.symbol })} columns={shownColumns(own, f.mycols, MINE_EXTRA)}
                rowNote={(r) => (r.funded ? undefined : "No margin funding in the newest disclosure")} />
              {!p.full && <p className="k-note">A year of each stock's funding and alerts on a funded level are on the {p.plan_needed} plan.</p>}
            </BehindPart>) },
        draws && { id: "book", open: "wide", testId: "mtf-book", name: `The market's book by ${unit.toLowerCase()}`, count: rows.length, what: "the amount funded, new lending, lending closed",
          csv: { name: `margin funding by ${unit.toLowerCase()} ${kept[0]?.day ?? ""} to ${kept[kept.length - 1]?.day ?? ""}`, label: "The market's margin-funded book", columns: book, rows: [...rows].reverse() }, body: () => (
            <BehindPart label="The market's book" tools={<ColumnPick all={book} value={f.cols} extra={BOOK_EXTRA} onChange={(x) => set({ cols: x })} />}>
              <DataTable label={`The market's margin-funded book by ${unit.toLowerCase()}`} rows={[...rows].reverse()} rowKey={(r) => r.day} columns={shownColumns(book, f.cols, BOOK_EXTRA)} />
            </BehindPart>) },
        { id: "made", name: "How these figures are made", what: "the file they come from, and what each percent is of", body: () => (
          <HowMade><p className="k-note">{statusText(p.status, "the exchange's margin trading disclosure")}</p><p className="k-note">{p.note} Source: {p.source}.</p>
            <p className="k-note">{p.about.amount}</p><p className="k-note">{p.about.pct_shares}{p.shares_as_of ? ` The shares issued are those of ${dayText(p.shares_as_of)}.` : ""}</p><p className="k-note">{p.about.pct_mcap}</p>
            <p className="k-note">A week's or a month's new lending and closed lending are its days added up; the amount funded is its last day's.</p></HowMade>) }]} />}
      {(p || error) && <p className="k-note">Dated facts and arithmetic, not advice.</p>}   {/* with the figures: drawn before them it was on the screen, and they threw it off (31 Dec 2026) */}
    </div>
  );
}

export default MarginFundingPage;
