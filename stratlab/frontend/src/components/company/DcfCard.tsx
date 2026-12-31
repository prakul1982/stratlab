import { useEffect, useState, type CSSProperties, type ReactNode } from "react";
import { api } from "../../lib/api";
import { unread, type Unread } from "../../lib/http";
import { cashYears, debtParts, plainYears, shade, steps, type CashYear, type Step } from "../../lib/dcfPicture";
import { bigMoney, fmtDate, money } from "../../lib/format";
import { TYPED, useInputs, useViewState, writeInputs } from "../../lib/viewState";
import { around, bookAround, bookOpening, bookValue, dcf, full, fullAround, fullOpening, LIMITS, opening, startSales, type BookFacts, type BookInputs, type DcfAnswer, type DcfFacts, type DcfInputs, type FullInputs, type FullRow } from "../../lib/dcf";
import { Card, CardHead, DataTable, Disclosure, ReadFailed, Seg, Working, type Column } from "../kit";
import { CompanyWorkbookButton } from "../CompanyWorkbookButton";
import { InputRow } from "./InputRow";
import { Behind, BehindPart, CashAhead, FilterBar, HowMade, Key, Pick, shownColumns, ColumnPick, Steps } from "../viz";
import "../theme/docspec.css";
import "./dcf.css";

/* R211 (the owner, 24 Dec: "can we give a basic editable dcf calc"): value the company yourself. The figures it starts from are the filed ones;
 * every assumption is the reader's. Education, not advice: the page never calls a price high or low.
 * rel217 (the owner, 24 Dec: "make a option of basic dcf and complex dcf"): a Basic and a Full view, the same two sheets as the Excel model's.
 * web246 (the owner's pick 45): the value and its inputs down one side, the cash behind it a bar a year beside them, the value at rates near the reader's as a shaded grid, and
 * how the sum adds up; the ten years line by line in a closed row. */
export function DcfCard({ region, symbol, name }: { region: "IN" | "US"; symbol: string; name: string }) {
  const [got, setGot] = useState<DcfAnswer | null>(null);
  const [error, setError] = useState<Unread | null>(null);
  const [tries, setTries] = useState(0);
  useEffect(() => {
    let live = true;
    setGot(null); setError(null);
    api<DcfAnswer>(`/research/deep/${encodeURIComponent(symbol)}/dcf${region === "US" ? "?region=US" : ""}`)
      .then((d) => { if (live) setGot(d); }).catch((e) => { if (live) setError(unread(e, "It couldn't be read.")); });
    return () => { live = false; };
  }, [symbol, region, tries]);
  if (error) return <ReadFailed title="Its filed figures couldn't be read just now" none="No filed figures to value it from" why={error} again={() => setTries((n) => n + 1)} />;
  if (!got) return <Card><Working label={`Reading ${name}'s filed figures`} /></Card>;
  if (!got.ok) return <Card><CardHead title="Value it yourself" /><p className="k-small" data-testid="dcf-none">{got.why}</p></Card>;
  return "basis" in got ? <Book f={got} name={name} /> : <Dcf f={got} name={name} />;
}

const pct = (v: number) => `${v.toFixed(1)}%`;
type Of = Pick<DcfFacts, "region" | "currency" | "price" | "price_at" | "shares" | "unit" | "symbol">;
const amounts = (f: Pick<DcfFacts, "region">) => (v: number) => Math.round(v).toLocaleString(f.region === "US" ? "en-US" : "en-IN").replace("-", "−");
const prices = (f: Pick<DcfFacts, "currency" | "price">) => (v: number) => money(v, f.currency, f.price < 1000 ? 2 : 0);
/** An amount of the filing's unit (crore, million) as people say it: "₹1.16 lakh cr", "$98.8B". */
const big = (f: Of) => (v: number) => bigMoney(v * (f.region === "US" ? 1e6 : 1e7), f.currency).replace("-", "−");
const count = (f: Of) => `${f.shares.toLocaleString(f.region === "US" ? "en-US" : "en-IN", { maximumFractionDigits: 1 })} ${f.region === "US" ? "million" : "crore"}`;

const VIEW = { dsum: "basic", dyears: "15", dcols: "" }, ALLOWED = { dsum: ["basic", "full"], dyears: ["10", "13", "15", TYPED] };

/** The words a sum takes beside its figures, and its two switches: investments counted as cash, and the filed figures open to change. All of it is in the address. */
const FULL_WORDS = { after: ["growth", "exit"], timing: ["end", "mid"] } as const, SWITCHES = { held: "no", filed: "no" }, SWITCH_WORDS = { held: ["no", "yes"], filed: ["no", "yes"] };
const useSwitches = () => {
  const [s, set] = useInputs("dcfset", SWITCHES, SWITCH_WORDS);
  return [{ held: s.held === "yes", filed: s.filed === "yes" }, set] as const;
};

/** The multiple's box goes up to today's own where that is over the usual most. */
const mostTimes = (open: ReturnType<typeof fullOpening>) => Math.max(LIMITS.full.multiple[1], open.inputs.multiple);
const upTo = ([min, max]: readonly [number, number]) => ({ min, max });

/** Both views keep what was set in them while the other is open. */
function Dcf({ f, name }: { f: DcfFacts; name: string }) {
  const { view, set: look, reset: unlook } = useViewState("company-dcf", VIEW, ALLOWED);
  const [open] = useState(() => opening(f));
  const [x, setX] = useInputs<DcfInputs>("dcf", open.inputs, undefined, LIMITS.basic);
  const [wide] = useState(() => fullOpening(f));
  const [y, setY] = useInputs<FullInputs>("dcffull", wide.inputs, FULL_WORDS, { ...LIMITS.full, multiple: [0, mostTimes(wide)] });
  const [{ held, filed }, flip] = useSwitches(), setHeld = (v: boolean) => flip((o) => ({ ...o, held: v ? "yes" : "no" })), setFiled = (v: boolean) => flip((o) => ({ ...o, filed: v ? "yes" : "no" }));
  const own = f.other_investments ?? 0;
  const count = (yes: boolean) => {
    if (yes === held) return;
    setHeld(yes);
    setX((o) => ({ ...o, netDebt: o.netDebt + (yes ? -own : own) }));
    setY((o) => ({ ...o, cash: Math.max(0, o.cash + (yes ? own : -own)) }));
  };
  const isFull = view.dsum === "full";
  const changed = isFull ? (Object.keys(y) as (keyof FullInputs)[]).some((k) => y[k] !== wide.inputs[k]) : (Object.keys(x) as (keyof DcfInputs)[]).some((k) => x[k] !== open.inputs[k]);
  const out = isFull ? null : dcf(x), all = isFull ? full(y) : null, sum = out ?? all, show = (isFull ? wide.priced : open.priced) || changed;
  const past = f.years.filter((q) => q.fcf != null).length, typed = Number(view.dyears.replace(/^c:/, "")) || 15, most = Math.max(10, Math.min(typed, past + 10));
  const near = isFull ? (y.after === "growth" ? fullAround(y) : null) : around(x), say = big(f), netDebt = isFull ? y.debt - y.cash : x.netDebt;
  const reset = () => { if (held) { setHeld(false); setX(open.inputs); setY(wide.inputs); } else if (isFull) setY(wide.inputs); else setX(open.inputs); };
  const parts = sum && steps([{ name: "First ten years", value: sum.business - sum.tail, tone: "blue" }, { name: "Every year after", value: sum.tail, tone: "ink" }, ...debtParts(netDebt, f, held ? own : 0)], "All the shares");
  const amount = amounts(f), col = (k: keyof FullRow, header: string): Column<FullRow> => ({ key: k, header, numeric: true, cell: (r) => amount(r[k]), csv: (r) => Math.round(r[k]) });
  const year = <T extends { n: number }>(): Column<T> => ({ key: "n", header: "Year", rowHeader: true, cell: (r) => r.n, csv: (r) => r.n });
  const fullCols: Column<FullRow>[] = [year(), col("sales", "Sales"), col("ebitda", "EBITDA"), col("ebit", "After depreciation"), col("tax", "Tax"), col("capex", "Capital spending"), col("wc", "Working capital"), col("fcf", "Free cash flow"), col("today", "Worth today")];
  type R = NonNullable<typeof out>["rows"][number];
  const basicCols: Column<R>[] = [year(), { key: "s", header: `Sales (${f.unit})`, numeric: true, cell: (r) => amount(r.sales), csv: (r) => Math.round(r.sales) },
    { key: "f", header: "Free cash flow", numeric: true, cell: (r) => amount(r.fcf), csv: (r) => Math.round(r.fcf) }, { key: "t", header: "Worth today", numeric: true, cell: (r) => amount(r.today), csv: (r) => Math.round(r.today) }];
  return (
    <section className="dcf" id="co-dcf" data-testid="dcf" aria-label="Value it yourself">
      <FilterBar label="The sum" end={<><CompanyWorkbookButton region={f.region} symbol={f.symbol} name={name} lead typed={{ dcf: writeInputs(open.inputs, x), dcffull: writeInputs(wide.inputs, y) }} />
        <button type="button" className="btn quiet sm" disabled={!changed} onClick={reset}>Reset</button></>}>
        <Pick label="Sum" value={view.dsum} fallback="basic" onChange={(v) => look({ dsum: v })} options={[{ value: "basic", label: "Basic" }, { value: "full", label: "Full" }]} />
        {own > 0 && <Pick label={`Investments of ${say(own)}`} value={held ? "yes" : "no"} fallback="no" onChange={(v) => count(v === "yes")} options={[{ value: "no", label: "Leave out" }, { value: "yes", label: "Count as cash" }]} />}
        <Pick label="Filed figures" value={filed ? "own" : "filed"} fallback="filed" onChange={(v) => setFiled(v === "own")} options={[{ value: "filed", label: "As filed" }, { value: "own", label: "Change them" }]} />
        {past > 0 && <Pick label="Years drawn" value={view.dyears === "15" || typed >= past + 10 ? String(past + 10) : view.dyears} fallback={String(past + 10)} onChange={(v) => (Number(v) === past + 10 ? unlook(["dyears"]) : look({ dyears: v }))}
          options={[10, 13, past + 10].filter((n, i, l) => n <= past + 10 && l.indexOf(n) === i).sort((a, b) => b - a).map((n) => ({ value: String(n), label: String(n) }))} custom={{ kind: "number", min: 10, max: past + 10, step: 1 }} />}
      </FilterBar>
      <Card className="viz-card" label="Your value a share">
        <div className="dcf-top">
          <div className="viz-part dcf-side">
            {isFull ? <Answer f={f} share={all?.share ?? null} tailPct={all?.tailPct ?? 0} waiting={!show} bad="The discount rate must be above the growth forever." opens={opensAt(wide.priced, wide.inputs.g1, "growth and margin")}
              more={all ? [["Discount rate", pct(all.rate)], [`The business (${f.unit})`, amount(all.business)], ["Less borrowings, plus cash", amount(y.cash - y.debt)]] : []} />
              : <Answer f={f} share={out?.share ?? null} tailPct={out?.tailPct ?? 0} waiting={!show} bad="The discount rate must be above the growth forever." opens={opensAt(open.priced, open.inputs.g1, "growth and margin")} />}
            {isFull ? <FullIn part="sales" f={f} open={wide} x={y} setX={setY} out={all} filed={filed} /> : <BasicIn f={f} open={open} x={x} setX={setX} filed={filed} />}
          </div>
          <div className="viz-part dcf-main">
            <CashPart years={sum ? cashYears(f, sum.rows, most) : []} later={sum?.tail ?? 0} waiting={!show || !sum} say={say} name="Free cash flow" title="Free cash flow, then and ahead" />
            {show && sum && near && <Around f={f} near={near} label="Value a share by discount rate and growth forever" />}
          </div>
        </div>
        {isFull && <FullIn part="rates" f={f} open={wide} x={y} setX={setY} out={all} filed={filed} />}
        {show && sum && parts && <AddsUp f={f} rows={parts} />}
      </Card>
      <Behind page="company-dcf" rows={[
        isFull && all && show && { id: "dcf-years", name: "Year by year", count: all.rows.length, what: `From sales to free cash flow, and what it is worth today, ${f.unit}`, csv: { name: `${f.symbol}-dcf-full`, label: "Year by year", columns: fullCols, rows: all.rows }, body: () => (
          <BehindPart label="Year by year" info={`In ${f.unit}.`} tools={<ColumnPick all={fullCols} value={view.dcols} onChange={(v) => look({ dcols: v })} />}>
            <DataTable label={`The ten years of the full sum, ${f.unit}`} stack={false} rows={all.rows} rowKey={(r) => String(r.n)} columns={shownColumns(fullCols, view.dcols)} /></BehindPart>) },
        !isFull && out && show && { id: "dcf-years", name: "Year by year", count: out.rows.length, what: `Sales, free cash flow and what it is worth today, ${f.unit}`, csv: { name: `${f.symbol}-dcf`, label: "Year by year", columns: basicCols, rows: out.rows }, body: () => (
          <BehindPart label="Year by year" info={`In ${f.unit}.`}><DataTable label="The ten years of the sum" stack={false} rows={out.rows} rowKey={(r) => String(r.n)} columns={basicCols} /></BehindPart>) },
        { id: "dcf-made", name: "How these figures are made", what: "The sum, what it opens at and what the filed figures are", body: () => (
          <HowMade>
            <p><b>The sum.</b> A discounted cash flow sum on {name}'s filed figures: ten years of free cash flow, then the years after them, brought back to today at the rate you choose. Every assumption is yours. Basic takes free cash flow as one share of sales. Full builds it from margin, tax, capital spending and working capital, and the rate from its parts.</p>
            {f.growth_note && <p data-testid="dcf-growth-note"><b>The growth it opens at.</b> {f.growth_note}</p>}
            {own > 0 && <p data-testid="dcf-investments"><b>Its investments.</b> {held ? "Counted as cash in the sum" : "Not in the sum"}: {amount(own)} ({f.unit}) of {f.investments ? "long-term " : ""}investments on its balance sheet of {f.balance_at}. Part of them may not be easy to turn into cash.</p>}
            {cashWords(f) && <p><b>Borrowings and cash.</b> {cashWords(f)}.</p>}
            <p><b>Free cash flow.</b> Cash from operations less capital spending, both as filed.{f.capex_note ? ` ${f.capex_note}` : ""}</p>
            <p><b>The Excel model.</b> Both sums, Basic and Full, are in the file, filled in with {name}'s figures, and with yours where you changed one here: its first sheet lists them. Every formula is live, so change anything.</p>
          </HowMade>) },
      ]} />
      <p className="k-note">Your assumptions, your answer: StratLab doesn't put a value on any share. A small change in the rates moves the result a lot. Not investment advice.</p>
    </section>
  );
}

/** Release 226: a bank, a lender or an insurer, on its book value: the Excel model's basic sheet for one (its full one is in the file). */
function Book({ f, name }: { f: BookFacts; name: string }) {
  const [open] = useState(() => bookOpening(f));
  const [x, setX] = useInputs<BookInputs>("dcf", open.inputs, undefined, LIMITS.book), [{ filed }, flip] = useSwitches(), setFiled = (v: boolean) => flip((o) => ({ ...o, filed: v ? "yes" : "no" }));
  const set = (k: keyof BookInputs) => (v: number) => setX((o) => ({ ...o, [k]: v }));
  const changed = (Object.keys(x) as (keyof BookInputs)[]).some((k) => x[k] !== open.inputs[k]);
  const out = bookValue(x), amount = amounts(f), show = open.priced || changed, say = big(f);
  const last = f.years[f.years.length - 1].year;
  type R = NonNullable<typeof out>["rows"][number];
  const c = (k: keyof R, header: string): Column<R> => ({ key: k, header, numeric: true, cell: (r) => amount(r[k]), csv: (r) => Math.round(r[k]) });
  const cols: Column<R>[] = [{ key: "n", header: "Year", rowHeader: true, cell: (r) => r.n, csv: (r) => r.n }, c("book", `Book value at its start (${f.unit})`), c("profit", "Profit"), c("above", "Above the cost of equity"), c("today", "Worth today")];
  const first = out ? out.equity - x.book - out.tail : 0;
  return (
    <section className="dcf" id="co-dcf" data-testid="dcf" aria-label="Value it yourself">
      <FilterBar label="The sum" end={<><CompanyWorkbookButton region={f.region} symbol={f.symbol} name={name} lead typed={{ dcf: writeInputs(open.inputs, x), dcffull: "" }} />
        <button type="button" className="btn quiet sm" disabled={!changed} onClick={() => setX(open.inputs)}>Reset</button></>}>
        <Pick label="Filed figures" value={filed ? "own" : "filed"} fallback="filed" onChange={(v) => setFiled(v === "own")} options={[{ value: "filed", label: "As filed" }, { value: "own", label: "Change them" }]} />
      </FilterBar>
      <Card className="viz-card" label="Your value a share">
        <div className="dcf-top">
          <div className="viz-part dcf-side">
            <Answer f={f} share={out?.share ?? null} tailPct={out?.tailPct ?? 0} waiting={!show} bad="The cost of equity must be above the growth forever." opens={opensAt(open.priced, open.inputs.g1, "growth and return on equity")} />
            <div className="cw-tool-inputs">
              <InputRow name="Return on equity" unit="%" value={x.roe} {...upTo(LIMITS.book.roe)} step={0.1} onChange={set("roe")} hint={open.roeFrom} />
              <InputRow name="Book value growth a year, years 1 to 5" unit="%" value={x.g1} {...upTo(LIMITS.book.g1)} step={0.1} onChange={set("g1")} />
              <InputRow name="Book value growth a year, years 6 to 10" unit="%" value={x.g2} {...upTo(LIMITS.book.g2)} step={0.1} onChange={set("g2")} />
              <InputRow name="Cost of equity" unit="%" value={x.rate} {...upTo(LIMITS.book.rate)} step={0.1} onChange={set("rate")} hint="The return you want a year" />
              <InputRow name="Growth forever after" unit="%" value={x.forever} {...upTo(LIMITS.book.forever)} step={0.1} onChange={set("forever")} hint="Below the cost of equity" />
              {filed && <InputRow name={`Book value, ${last}`} unit={f.unit} value={x.book} min={open.inputs.book * 0.5} max={open.inputs.book * 2} step={1} free onChange={set("book")} />}
            </div>
          </div>
          <div className="viz-part dcf-main">
            <CashPart years={out ? plainYears(last, out.rows) : []} later={out?.tail ?? 0} waiting={!show || !out} say={say} name="Above the cost of equity" title="Profit above the return you want, ahead" />
            {show && out && <Around f={f} near={bookAround(x)} label="Value a share by cost of equity and growth forever" rate="Cost of equity" />}
          </div>
        </div>
        {show && out && <AddsUp f={f} rows={steps([{ name: `Book value, ${last}`, value: x.book, tone: "up" }, { name: "First ten years", value: first, tone: first < 0 ? "down" : "blue" }, { name: "Every year after", value: out.tail, tone: out.tail < 0 ? "down" : "ink" }], "All the shares")} />}
      </Card>
      <Behind page="company-dcf" rows={[
        out && show && { id: "dcf-years", name: "Year by year", count: out.rows.length, what: `Book value, profit and what it earns above the return you want, ${f.unit}`, csv: { name: `${f.symbol}-book-value`, label: "Year by year", columns: cols, rows: out.rows }, body: () => (
          <BehindPart label="Year by year" info={`In ${f.unit}.`}><DataTable label="The ten years of the sum" stack={false} rows={out.rows} rowKey={(r) => String(r.n)} columns={cols} /></BehindPart>) },
        { id: "dcf-made", name: "How these figures are made", what: "The sum and what it opens at", body: () => (
          <HowMade>
            <p><b>The sum.</b> {name} is a bank, a lender or an insurer, so it isn't valued on free cash flow: its cash moves with its loans, deposits and policies. This sum starts from its book value (what shareholders own on its balance sheet) and adds what the book earns above the return you want, for ten years and after them, brought back to today. Every assumption is yours.</p>
            {f.growth_note && <p data-testid="dcf-growth-note"><b>The growth it opens at.</b> {f.growth_note}</p>}
            <p><b>The Excel model.</b> This sum and a fuller one are in the file, filled in with {name}'s figures, and with yours where you changed one here: its first sheet lists them. Every formula is live, so change anything.</p>
          </HowMade>) },
      ]} />
      <p className="k-note">Your assumptions, your answer: StratLab doesn't put a value on any share. A small change in the return on equity or the cost of equity moves the answer a lot. Not investment advice.</p>
    </section>
  );
}

/** The answer at the reader's inputs, beside the price. */
function Answer({ f, share, tailPct, waiting, bad, opens, more = [] }: { f: Of; share: number | null; tailPct: number; waiting: boolean; bad: string; opens: ReactNode; more?: [string, string][] }) {
  const px = prices(f), gap = share == null ? 0 : (share / f.price - 1) * 100;
  return (
    <div className="dcf-out" role="status" data-testid="dcf-out">
      {waiting ? <span className="cw-pick-k">Set your own growth to see a value a share.</span> : share != null ? <>
        <span className="cw-pick-k">Value a share at your inputs</span>
        <strong className="te-num" data-testid="dcf-share">{px(share)}</strong>
      </> : <span className="cw-pick-k">{bad}</span>}
      <p className="k-note">{opens}</p>
      {!waiting && share != null && <dl className="cw-tool-was">
        <div><dt>Price{f.price_at ? `, ${fmtDate(f.price_at)}` : ""}</dt><dd className="te-num">{px(f.price)}</dd></div>
        <div><dt>Your value against it</dt><dd className="te-num">{Math.abs(gap) < 0.05 ? "the same" : `${Math.abs(gap).toFixed(1)}% ${gap > 0 ? "above" : "below"}`}</dd></div>
        <div><dt>Of it, from after year ten</dt><dd className="te-num">{tailPct.toFixed(0)}%</dd></div>
        <div><dt>Shares: market value over price</dt><dd className="te-num">{count(f)}</dd></div>
        {more.map(([k, v]) => <div key={k}><dt>{k}</dt><dd className="te-num">{v}</dd></div>)}
      </dl>}
    </div>
  );
}

/** The cash behind the value, a bar a year. */
function CashPart({ years, later, waiting, say, name, title }: { years: CashYear[]; later: number; waiting: boolean; say: (v: number) => string; name: string; title: string }) {
  const filed = years.filter((y) => !y.ahead), ahead = years.filter((y) => y.ahead);
  if (waiting) return <><div className="viz-headline"><h2>{title}</h2></div><p className="k-small k-muted dcf-wait">The bars are drawn once your inputs give a value.</p></>;
  return (
    <div className="dcf-cash">
      <div className="viz-headline"><h2>{filed.length ? title : `${name}, ahead`}</h2><span className="k-note">Dashed is the cash, solid is its worth today</span></div>
      <CashAhead years={years} later={later} laterName="Every year after year ten" say={say} cashName={name}
        label={`${title}. ${filed.length ? `Filed: ${filed.map((y) => `${y.short} ${say(y.cash)}`).join(", ")}. ` : ""}Ahead, worth today: ${ahead.map((y) => `${y.short} ${say(y.today ?? 0)}`).join(", ")}. Every year after year ten: ${say(later)}.`} />
      <Key items={[...(filed.length ? [{ tone: "flat" as const, shape: "bar" as const, text: "Filed" }] : []), { tone: "blue", shape: "bar", text: "Worth today" }, { tone: "ink", shape: "bar", text: "Every year after year ten" }]} />
    </div>
  );
}

/** How the sum adds up, from the first ten years to all the shares; one share's part is the page's large figure. */
function AddsUp({ f, rows }: { f: Of; rows: Step[] }) {
  const say = big(f);
  return (
    <div className="viz-part">
      <div className="viz-headline"><h2>How it adds up</h2></div>
      <Steps rows={rows} label="How the sum adds up" say={(r) => (r.whole ? `${say(r.value)}, over ${count(f)} shares` : say(r.value))} />
    </div>
  );
}

const tint = (v: number, price: number): CSSProperties => ({ "--k": `${shade(v, price)}%` }) as CSSProperties;
/** The value at rates near the reader's, each cell shaded by how far it stands above or below the price. */
function Around({ f, near, label, rate = "Discount rate" }: { f: Of; near: ReturnType<typeof around>; label: string; rate?: string }) {
  const px = prices(f), at = Math.floor(near.rates.length / 2), mid = Math.floor(near.forever.length / 2);
  return (
    <div className="dcf-near">
      <div className="viz-headline"><h2>Value a share at rates near yours</h2><span className="k-note">Growth forever across</span></div>
      {/* rel217: the four columns whole on a phone, never the last one behind a sideways swipe */}
      <table className="dcf-grid" aria-label={label}>
        <thead><tr><th scope="col">{rate}</th>{near.forever.map((g) => <th scope="col" key={g}>{pct(g)}</th>)}</tr></thead>
        <tbody>{near.rates.map((r, i) => <tr key={r}><th scope="row">{pct(r)}</th>{near.forever.map((g, j) => { const v = near.cells[i][j]; return v == null ? <td key={g}>–</td>
          : <td key={g} data-way={v >= f.price ? "up" : "down"} data-yours={i === at && j === mid ? "" : undefined} style={tint(v, f.price)}>{px(v)}</td>; })}</tr>)}</tbody>
      </table>
      <p className="k-note">Green is above the price today, red below it. The outlined one is yours.</p>
    </div>
  );
}

/** rel225: which balance sheet the borrowings and cash are of, and that short-term investments are counted as cash. */
const cashWords = (f: DcfFacts) => (f.balance_at ? `Balance sheet of ${f.balance_at}${f.investments ? `; ${amounts(f)(f.investments)} of short-term investments counted as cash` : ""}` : undefined);

const opensAt = (priced: boolean, g: number, own: string) => (priced
  ? <>It opens at the growth that makes the sum equal today's price: {pct(g)} a year for ten years. Change anything to your own view.</>
  : `No growth up to 60% a year gives today's price at these rates. Set your own ${own} to see a value.`);

function BasicIn({ f, open, x, setX, filed }: { f: DcfFacts; open: ReturnType<typeof opening>; x: DcfInputs; setX: (u: (o: DcfInputs) => DcfInputs) => void; filed: boolean }) {
  const set = (k: keyof DcfInputs) => (v: number) => setX((o) => ({ ...o, [k]: v }));
  return (
      <div className="cw-tool-inputs">
        <InputRow name="Sales growth a year, years 1 to 5" unit="%" value={x.g1} {...upTo(LIMITS.basic.g1)} step={0.1} onChange={set("g1")} />
        <InputRow name="Sales growth a year, years 6 to 10" unit="%" value={x.g2} {...upTo(LIMITS.basic.g2)} step={0.1} onChange={set("g2")} />
        <InputRow name="Free cash flow, share of sales" unit="%" value={x.margin} {...upTo(LIMITS.basic.margin)} step={0.1} onChange={set("margin")} hint={/^a round/.test(open.marginFrom) ? open.marginFrom.replace(/^a/, "A") : `Filed: ${open.marginFrom}`} />
        <InputRow name="Discount rate" unit="%" value={x.rate} {...upTo(LIMITS.basic.rate)} step={0.1} onChange={set("rate")} hint="The return you want a year" />
        <InputRow name="Growth forever after" unit="%" value={x.forever} {...upTo(LIMITS.basic.forever)} step={0.1} onChange={set("forever")} hint="Below the discount rate" />
        {filed && <>
          <InputRow name={`Sales, ${startSales(f).of}`} unit={f.unit} value={x.sales} min={x.sales > 0 ? open.inputs.sales * 0.5 : 0} max={open.inputs.sales * 2} step={1} free onChange={set("sales")} />
          <InputRow name="Borrowings less cash" unit={f.unit} value={x.netDebt} min={-Math.abs(open.inputs.sales)} max={Math.abs(open.inputs.sales)} step={1} free onChange={set("netDebt")}
            hint={f.cash == null ? "Its cash isn't stored: borrowings alone" : f.debt == null ? "Its borrowings aren't stored: cash alone" : cashWords(f)} />
        </>}
      </div>
  );
}

/** The full sum's inputs in two places: the sales beside the answer, the rates and the years after under both (all of them down one side left the picture
 * beside them with half a screen of nothing). */
function FullIn({ part, f, open, x, setX, out, filed }: { part: "sales" | "rates"; f: DcfFacts; open: ReturnType<typeof fullOpening>; x: FullInputs; setX: (u: (o: FullInputs) => FullInputs) => void; out: ReturnType<typeof full>; filed: boolean }) {
  type Num = { [K in keyof FullInputs]: FullInputs[K] extends number ? K : never }[keyof FullInputs];
  const set = (k: Num) => (v: number) => setX((o) => ({ ...o, [k]: v }));
  const from = open.from, s0 = open.inputs.sales;
  const row = (k: Exclude<Num, "cap" | "shares">, name: string, hint?: string) => <InputRow name={name} unit="%" value={x[k]} {...upTo(LIMITS.full[k])} step={0.1} onChange={set(k)} hint={hint} />;
  if (part === "sales") return (
      <div className="cw-tool-inputs">
        <h3 className="k-sub">Sales and what is left of them</h3>
        {row("g1", "Sales growth a year, years 1 to 5")}
        {row("g2", "Sales growth a year, years 6 to 10")}
        {row("margin", "EBITDA margin", from.margin)}
        {row("tax", "Tax rate", from.tax)}
        <Disclosure summary="Depreciation, capital spending and working capital">
          {row("dep", "Depreciation, share of sales", from.dep)}
          {row("capex", "Capital spending, share of sales, year 1", from.capex)}
          {row("capexEnd", "Capital spending by year ten", "Starts at depreciation and a fifth more")}
          {row("wc", "Working capital, share of each year's new sales", from.wc)}
        </Disclosure>
      </div>
  );
  return (
    <div className="viz-part dcf-rates" data-testid="dcf-rates">
      <div className="cw-tool-inputs wide">
        <h3 className="k-sub">The discount rate: {out ? pct(out.rate) : "–"}</h3>
        {row("rf", "Risk-free rate", "A round number: government bonds")}
        <InputRow name="Beta" unit="x" value={x.beta} {...upTo(LIMITS.full.beta)} step={0.1} onChange={set("beta")} hint="1 moves with the market" />
        {row("erp", "Extra return asked of shares", `A round number. Cost of equity: ${out ? pct(out.coe) : "–"}`)}
        {row("kd", "Cost of borrowing, before tax", from.kd)}
      </div>
      <div className="cw-tool-inputs">
        <h3 className="k-sub">The years after year ten</h3>
        <Seg label="The years after year ten" value={x.after} onChange={(v) => setX((o) => ({ ...o, after: v as FullInputs["after"] }))} options={[{ value: "growth", label: "Growth forever" }, { value: "exit", label: "Exit multiple" }]} />
        {x.after === "growth" ? row("forever", "Growth forever after", "Below the discount rate")
          : <InputRow name="EV/EBITDA at year ten" unit="x" value={x.multiple} min={0} max={mostTimes(open)} step={0.1} onChange={set("multiple")} hint="Starts at today's, on its filed figures" />}
        <Seg label="Each year's cash counted at" value={x.timing} onChange={(v) => setX((o) => ({ ...o, timing: v as FullInputs["timing"] }))} options={[{ value: "end", label: "Cash at year end" }, { value: "mid", label: "Mid-year" }]} />
      </div>
        {filed && <div className="cw-tool-inputs all">
          <h3 className="k-sub">The filed figures</h3>
          <InputRow name={`Sales, ${startSales(f).of}`} unit={f.unit} value={x.sales} min={s0 * 0.5} max={s0 * 2} step={1} free onChange={set("sales")} />
          <InputRow name="Borrowings" unit={f.unit} value={x.debt} min={0} max={Math.max(open.inputs.debt * 2, s0)} step={1} free onChange={set("debt")} hint={f.debt == null ? "Not stored: nil" : undefined} />
          <InputRow name="Cash" unit={f.unit} value={x.cash} min={0} max={Math.max(open.inputs.cash * 2, s0)} step={1} free onChange={set("cash")} hint={f.cash == null ? "Not stored: nil" : cashWords(f)} />
        </div>}
    </div>
  );
}
