import { useEffect, useState } from "react";
import { api } from "../../lib/api";
import { fmtDate, money } from "../../lib/format";
import { around, bookAround, bookOpening, bookValue, dcf, full, fullAround, fullOpening, GROWTH, opening, startSales, type BookFacts, type BookInputs, type DcfAnswer, type DcfFacts, type DcfInputs, type FullInputs, type FullRow } from "../../lib/dcf";
import { Card, CardHead, DataTable, Disclosure, ErrorState, Seg, Working } from "../kit";
import { CompanyWorkbookButton } from "../CompanyWorkbookButton";
import { InputRow } from "./InputRow";
import "../theme/docspec.css";

/* R211 (the owner, 24 Dec: "can we give a basic editable dcf calc"): value the company yourself. The figures it starts from are the filed ones;
 * every assumption is the reader's. Education, not advice: the page never calls a price high or low.
 * rel217 (the owner, 24 Dec: "make a option of basic dcf and complex dcf"): a Basic and a Full view, the same two sheets as the Excel model's. */
export function DcfCard({ region, symbol, name }: { region: "IN" | "US"; symbol: string; name: string }) {
  const [got, setGot] = useState<DcfAnswer | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [tries, setTries] = useState(0);
  useEffect(() => {
    let live = true;
    setGot(null); setError(null);
    api<DcfAnswer>(`/research/deep/${encodeURIComponent(symbol)}/dcf${region === "US" ? "?region=US" : ""}`)
      .then((d) => { if (live) setGot(d); }).catch((e) => { if (live) setError((e as Error).message); });
    return () => { live = false; };
  }, [symbol, region, tries]);
  if (error) return <ErrorState title="Its filed figures couldn't be read just now" action={{ label: "Try again", onClick: () => setTries((n) => n + 1) }}>{error}</ErrorState>;
  if (!got) return <Card><Working label={`Reading ${name}'s filed figures`} /></Card>;
  if (!got.ok) return <Card><CardHead title="Value it yourself" /><p className="k-small" data-testid="dcf-none">{got.why}</p></Card>;
  return "basis" in got ? <Book f={got} name={name} /> : <Dcf f={got} name={name} />;
}

const pct = (v: number) => `${v.toFixed(1)}%`;
const amounts = (f: Pick<DcfFacts, "region">) => (v: number) => Math.round(v).toLocaleString(f.region === "US" ? "en-US" : "en-IN");
const prices = (f: Pick<DcfFacts, "currency" | "price">) => (v: number) => money(v, f.currency, f.price < 1000 ? 2 : 0);

/** Both views keep what was set in them while the other is open. */
function Dcf({ f, name }: { f: DcfFacts; name: string }) {
  const [view, setView] = useState("basic");
  const [open] = useState(() => opening(f));
  const [x, setX] = useState<DcfInputs>(open.inputs);
  const [wide] = useState(() => fullOpening(f));
  const [y, setY] = useState<FullInputs>(wide.inputs);
  const [held, setHeld] = useState(false);
  const own = f.other_investments ?? 0;
  const count = (yes: boolean) => {
    if (yes === held) return;
    setHeld(yes);
    setX((o) => ({ ...o, netDebt: o.netDebt + (yes ? -own : own) }));
    setY((o) => ({ ...o, cash: Math.max(0, o.cash + (yes ? own : -own)) }));
  };
  const isFull = view === "full";
  const changed = isFull ? (Object.keys(y) as (keyof FullInputs)[]).some((k) => y[k] !== wide.inputs[k]) : (Object.keys(x) as (keyof DcfInputs)[]).some((k) => x[k] !== open.inputs[k]);
  return (
    <Card id="co-dcf" testId="dcf">
      <CardHead title="Value it yourself" info={`A discounted cash flow sum on ${name}'s filed figures: ten years of free cash flow, then the years after them, brought back to today at the rate you choose. Every assumption is yours. Basic takes free cash flow as one share of sales. Full builds it from margin, tax, capital spending and working capital, and the rate from its parts.`}
        actions={<><Seg label="How detailed" value={view} onChange={setView} options={[{ value: "basic", label: "Basic" }, { value: "full", label: "Full" }]} />
          <button type="button" className="btn quiet sm" disabled={!changed} onClick={() => { if (held) { setHeld(false); setX(open.inputs); setY(wide.inputs); } else if (isFull) setY(wide.inputs); else setX(open.inputs); }}>Reset</button></>} />
      <InExcel f={f} name={name} what="Both sums, Basic and Full, are" />
      {own > 0 && <div className="k-row" data-testid="dcf-investments">
        <span className="k-small k-muted">{held ? "Counted as cash in the sum" : "Not in the sum"}: {amounts(f)(own)} ({f.unit}) of {f.investments ? "long-term " : ""}investments on its balance sheet of {f.balance_at}. Part of them may not be easy to turn into cash.</span>
        <Seg label="Count its investments as cash" value={held ? "yes" : "no"} onChange={(v) => count(v === "yes")} options={[{ value: "no", label: "Leave out" }, { value: "yes", label: "Count as cash" }]} />
      </div>}
      {isFull ? <Full f={f} open={wide} x={y} setX={setY} changed={changed} /> : <Basic f={f} open={open} x={x} setX={setX} changed={changed} />}
      <p className="k-note">Your assumptions, your answer: StratLab doesn't put a value on any share. Free cash flow is cash from operations less capital spending, both as filed.{f.capex_note ? ` ${f.capex_note}` : ""} A small change in the rates moves the result a lot. Not investment advice.</p>
    </Card>
  );
}

/** Release 229 (the owner, 25 Dec: "put this above where its visible properly as people want to do their dcf on excel"): the model in Excel, first thing
 * under the calculator's heading; it was a quiet line below the last table. */
function InExcel({ f, name, what }: { f: Pick<DcfFacts, "region" | "symbol">; name: string; what: string }) {
  return (
    <div className="dcf-excel" data-testid="dcf-excel">
      <span className="k-stack tight"><b>Prefer Excel?</b>
        <span className="k-small k-muted">{what} in the file, filled in with {name}'s figures. Every formula is live, so change anything.</span></span>
      <CompanyWorkbookButton region={f.region} symbol={f.symbol} name={name} lead />
    </div>
  );
}

/** Release 226: a bank, a lender or an insurer, on its book value: the Excel model's basic sheet for one (its full one is in the file). */
function Book({ f, name }: { f: BookFacts; name: string }) {
  const [open] = useState(() => bookOpening(f));
  const [x, setX] = useState<BookInputs>(open.inputs);
  const set = (k: keyof BookInputs) => (v: number) => setX((o) => ({ ...o, [k]: v }));
  const changed = (Object.keys(x) as (keyof BookInputs)[]).some((k) => x[k] !== open.inputs[k]);
  const out = bookValue(x), amount = amounts(f), show = open.priced || changed;
  const last = f.years[f.years.length - 1].year;
  return (
    <Card id="co-dcf" testId="dcf">
      <CardHead title="Value it yourself" info={`${name} is a bank, a lender or an insurer, so it isn't valued on free cash flow: its cash moves with its loans, deposits and policies. This sum starts from its book value (what shareholders own on its balance sheet) and adds what the book earns above the return you want, for ten years and after them, brought back to today. Every assumption is yours.`}
        actions={<button type="button" className="btn quiet sm" disabled={!changed} onClick={() => setX(open.inputs)}>Reset</button>} />
      <InExcel f={f} name={name} what="This sum and a fuller one are" />
      <p className="k-small k-muted">{opensAt(open.priced, open.inputs.g1, "growth and return on equity")}</p>
    {f.growth_note && <p className="k-note" data-testid="dcf-growth-note">{f.growth_note}</p>}
      <div className="cw-tool">
        <div className="cw-tool-inputs">
          <InputRow name="Return on equity" unit="%" value={x.roe} min={-10} max={60} step={0.1} onChange={set("roe")} hint={open.roeFrom} />
          <InputRow name="Book value growth a year, years 1 to 5" unit="%" value={x.g1} min={GROWTH.min} max={GROWTH.max} step={0.1} onChange={set("g1")} />
          <InputRow name="Book value growth a year, years 6 to 10" unit="%" value={x.g2} min={GROWTH.min} max={GROWTH.max} step={0.1} onChange={set("g2")} />
          <InputRow name="Cost of equity" unit="%" value={x.rate} min={4} max={25} step={0.1} onChange={set("rate")} hint="The return you want a year" />
          <InputRow name="Growth forever after" unit="%" value={x.forever} min={0} max={10} step={0.1} onChange={set("forever")} hint="Below the cost of equity" />
          <Disclosure summary="Change the filed figure too">
            <InputRow name={`Book value, ${last}`} unit={f.unit} value={x.book} min={open.inputs.book * 0.5} max={open.inputs.book * 2} step={1} free onChange={set("book")} />
          </Disclosure>
        </div>
        <Answer f={f} share={out?.share ?? null} tailPct={out?.tailPct ?? 0} waiting={!show} bad="The cost of equity must be above the growth forever." />
      </div>
      {show && out && <>
        <Around f={f} near={bookAround(x)} label="Value a share by cost of equity and growth forever" rate="cost of equity" />
        <Disclosure summary="Year by year">
          <DataTable label="The ten years of the sum" stack={false} rows={out.rows} rowKey={(r) => String(r.n)} columns={[
            { key: "n", header: "Year", rowHeader: true, cell: (r) => r.n }, { key: "b", header: `Book value at its start (${f.unit})`, numeric: true, cell: (r) => amount(r.book) },
            { key: "p", header: "Profit", numeric: true, cell: (r) => amount(r.profit) }, { key: "a", header: "Above the cost of equity", numeric: true, cell: (r) => amount(r.above) },
            { key: "t", header: "Worth today", numeric: true, cell: (r) => amount(r.today) }]} />
        </Disclosure>
      </>}
      <p className="k-note">Your assumptions, your answer: StratLab doesn't put a value on any share. A small change in the return on equity or the cost of equity moves the answer a lot. Not investment advice.</p>
    </Card>
  );
}

/** The answer at the reader's inputs, beside the price. */
type Priced = Pick<DcfFacts, "region" | "currency" | "price" | "price_at" | "shares">;
function Answer({ f, share, tailPct, waiting, bad, more = [] }: { f: Priced; share: number | null; tailPct: number; waiting: boolean; bad: string; more?: [string, string][] }) {
  const px = prices(f), gap = share == null ? 0 : (share / f.price - 1) * 100;
  return (
    <div className="cw-pick" role="status" data-testid="dcf-out">
      {waiting ? <span className="cw-pick-k">Set your own growth to see a value a share.</span> : share != null ? <>
        <span className="cw-pick-k">Value a share at your inputs</span>
        <strong className="te-num cw-pick-v" data-testid="dcf-share">{px(share)}</strong>
        <dl className="cw-tool-was">
          <div><dt>Price{f.price_at ? `, ${fmtDate(f.price_at)}` : ""}</dt><dd className="te-num">{px(f.price)}</dd></div>
          <div><dt>Your value against it</dt><dd className="te-num">{Math.abs(gap) < 0.05 ? "the same" : `${Math.abs(gap).toFixed(1)}% ${gap > 0 ? "above" : "below"}`}</dd></div>
          <div><dt>Of it, from after year ten</dt><dd className="te-num">{tailPct.toFixed(0)}%</dd></div>
          <div><dt>Shares ({f.region === "US" ? "million" : "crore"}): market value over price</dt><dd className="te-num">{f.shares.toLocaleString(f.region === "US" ? "en-US" : "en-IN", { maximumFractionDigits: 1 })}</dd></div>
          {more.map(([k, v]) => <div key={k}><dt>{k}</dt><dd className="te-num">{v}</dd></div>)}
        </dl>
      </> : <span className="cw-pick-k">{bad}</span>}
    </div>
  );
}

function Around({ f, near, label, rate = "discount rate" }: { f: Priced; near: ReturnType<typeof around>; label: string; rate?: string }) {
  const px = prices(f);
  return <>
    <h3 className="k-sub">Your value a share at rates around yours: {rate} down, growth forever across</h3>
    {/* rel217: the four columns whole on a phone, never the last one behind a sideways swipe */}
    <div className="dd-fit"><DataTable label={label} stack={false} rows={near.rates.map((r, i) => ({ r, cells: near.cells[i] }))} rowKey={(r) => String(r.r)}
      columns={[{ key: "r", header: "Rate", rowHeader: true, cell: (r) => pct(r.r) },
        ...near.forever.map((g, j) => ({ key: `g${j}`, header: pct(g), numeric: true, cell: (r: { r: number; cells: (number | null)[] }) => (r.cells[j] == null ? "–" : px(r.cells[j] as number)) }))]} /></div>
  </>;
}

/** rel225: which balance sheet the borrowings and cash are of, and that short-term investments are counted as cash. */
const cashWords = (f: DcfFacts) => (f.balance_at ? `Balance sheet of ${f.balance_at}${f.investments ? `; ${amounts(f)(f.investments)} of short-term investments counted as cash` : ""}` : undefined);

const opensAt = (priced: boolean, g: number, own: string) => (priced
  ? <>It opens at the growth that makes the sum equal today's price: {pct(g)} a year for ten years. Change anything to your own view.</>
  : `No growth up to 60% a year gives today's price at these rates. Set your own ${own} to see a value.`);

function Basic({ f, open, x, setX, changed }: { f: DcfFacts; open: ReturnType<typeof opening>; x: DcfInputs; setX: (u: (o: DcfInputs) => DcfInputs) => void; changed: boolean }) {
  const set = (k: keyof DcfInputs) => (v: number) => setX((o) => ({ ...o, [k]: v }));
  const out = dcf(x), amount = amounts(f);
  const show = open.priced || changed;            // no growth gives today's price: nothing is valued until the reader sets the growth
  return <>
    <p className="k-small k-muted">{opensAt(open.priced, open.inputs.g1, "growth and margin")}</p>
    {f.growth_note && <p className="k-note" data-testid="dcf-growth-note">{f.growth_note}</p>}
    <div className="cw-tool">
      <div className="cw-tool-inputs">
        <InputRow name="Sales growth a year, years 1 to 5" unit="%" value={x.g1} min={GROWTH.min} max={GROWTH.max} step={0.1} onChange={set("g1")} />
        <InputRow name="Sales growth a year, years 6 to 10" unit="%" value={x.g2} min={GROWTH.min} max={GROWTH.max} step={0.1} onChange={set("g2")} />
        <InputRow name="Free cash flow, share of sales" unit="%" value={x.margin} min={-10} max={60} step={0.1} onChange={set("margin")} hint={/^a round/.test(open.marginFrom) ? open.marginFrom.replace(/^a/, "A") : `Filed: ${open.marginFrom}`} />
        <InputRow name="Discount rate" unit="%" value={x.rate} min={4} max={25} step={0.1} onChange={set("rate")} hint="The return you want a year" />
        <InputRow name="Growth forever after" unit="%" value={x.forever} min={0} max={10} step={0.1} onChange={set("forever")} hint="Below the discount rate" />
        <Disclosure summary="Change the filed figures too">
          <InputRow name={`Sales, ${startSales(f).of}`} unit={f.unit} value={x.sales} min={x.sales > 0 ? open.inputs.sales * 0.5 : 0} max={open.inputs.sales * 2} step={1} free onChange={set("sales")} />
          <InputRow name="Borrowings less cash" unit={f.unit} value={x.netDebt} min={-Math.abs(open.inputs.sales)} max={Math.abs(open.inputs.sales)} step={1} free onChange={set("netDebt")}
            hint={f.cash == null ? "Its cash isn't stored: borrowings alone" : f.debt == null ? "Its borrowings aren't stored: cash alone" : cashWords(f)} />
        </Disclosure>
      </div>
      <Answer f={f} share={out?.share ?? null} tailPct={out?.tailPct ?? 0} waiting={!show} bad="The discount rate must be above the growth forever." />
    </div>
    {show && out && <>
      <Around f={f} near={around(x)} label="Value a share by discount rate and growth forever" />
      <Disclosure summary="Year by year">
        <DataTable label="The ten years of the sum" stack={false} rows={out.rows} rowKey={(r) => String(r.n)} columns={[
          { key: "n", header: "Year", rowHeader: true, cell: (r) => r.n }, { key: "s", header: `Sales (${f.unit})`, numeric: true, cell: (r) => amount(r.sales) },
          { key: "f", header: "Free cash flow", numeric: true, cell: (r) => amount(r.fcf) }, { key: "t", header: "Worth today", numeric: true, cell: (r) => amount(r.today) }]} />
      </Disclosure>
    </>}
  </>;
}

function Full({ f, open, x, setX, changed }: { f: DcfFacts; open: ReturnType<typeof fullOpening>; x: FullInputs; setX: (u: (o: FullInputs) => FullInputs) => void; changed: boolean }) {
  type Num = { [K in keyof FullInputs]: FullInputs[K] extends number ? K : never }[keyof FullInputs];
  const set = (k: Num) => (v: number) => setX((o) => ({ ...o, [k]: v }));
  const out = full(x), amount = amounts(f), show = open.priced || changed, from = open.from;
  const row = (k: Num, name: string, min: number, max: number, hint?: string) => <InputRow name={name} unit="%" value={x[k]} min={min} max={max} step={0.1} onChange={set(k)} hint={hint} />;
  const s0 = open.inputs.sales;
  const col = (key: keyof FullRow, header: string) => ({ key, header, numeric: true, cell: (r: FullRow) => amount(r[key]) });
  return <>
    <p className="k-small k-muted">{opensAt(open.priced, open.inputs.g1, "growth and margin")}</p>
    {f.growth_note && <p className="k-note" data-testid="dcf-growth-note">{f.growth_note}</p>}
    <div className="cw-tool">
      <div className="cw-tool-inputs">
        <h3 className="k-sub">Sales and what is left of them</h3>
        {row("g1", "Sales growth a year, years 1 to 5", GROWTH.min, GROWTH.max)}
        {row("g2", "Sales growth a year, years 6 to 10", GROWTH.min, GROWTH.max)}
        {row("margin", "EBITDA margin", -20, 90, from.margin)}
        {row("tax", "Tax rate", 0, 60, from.tax)}
        <Disclosure summary="Depreciation, capital spending and working capital">
          {row("dep", "Depreciation, share of sales", 0, 60, from.dep)}
          {row("capex", "Capital spending, share of sales, year 1", 0, 80, from.capex)}
          {row("capexEnd", "Capital spending by year ten", 0, 80, "Starts at depreciation and a fifth more")}
          {row("wc", "Working capital, share of each year's new sales", -40, 60, from.wc)}
        </Disclosure>
        <h3 className="k-sub">The discount rate: {out ? pct(out.rate) : "–"}</h3>
        {row("rf", "Risk-free rate", 0, 15, "A round number: government bonds")}
        <InputRow name="Beta" unit="x" value={x.beta} min={0} max={3} step={0.1} onChange={set("beta")} hint="1 moves with the market" />
        {row("erp", "Extra return asked of shares", 0, 15, `A round number. Cost of equity: ${out ? pct(out.coe) : "–"}`)}
        {row("kd", "Cost of borrowing, before tax", 0, 25, from.kd)}
        <h3 className="k-sub">The years after year ten</h3>
        <Seg label="The years after year ten" value={x.after} onChange={(v) => setX((o) => ({ ...o, after: v as FullInputs["after"] }))} options={[{ value: "growth", label: "Growth forever" }, { value: "exit", label: "Exit multiple" }]} />
        {x.after === "growth" ? row("forever", "Growth forever after", 0, 10, "Below the discount rate")
          : <InputRow name="EV/EBITDA at year ten" unit="x" value={x.multiple} min={0} max={Math.max(60, open.inputs.multiple)} step={0.1} onChange={set("multiple")} hint="Starts at today's, on its filed figures" />}
        <Disclosure summary="Change the filed figures and the timing too">
          <InputRow name={`Sales, ${startSales(f).of}`} unit={f.unit} value={x.sales} min={s0 * 0.5} max={s0 * 2} step={1} free onChange={set("sales")} />
          <InputRow name="Borrowings" unit={f.unit} value={x.debt} min={0} max={Math.max(open.inputs.debt * 2, s0)} step={1} free onChange={set("debt")} hint={f.debt == null ? "Not stored: nil" : undefined} />
          <InputRow name="Cash" unit={f.unit} value={x.cash} min={0} max={Math.max(open.inputs.cash * 2, s0)} step={1} free onChange={set("cash")} hint={f.cash == null ? "Not stored: nil" : cashWords(f)} />
          <Seg label="Each year's cash counted at" value={x.timing} onChange={(v) => setX((o) => ({ ...o, timing: v as FullInputs["timing"] }))} options={[{ value: "end", label: "Year end" }, { value: "mid", label: "Mid-year" }]} />
        </Disclosure>
      </div>
      <Answer f={f} share={out?.share ?? null} tailPct={out?.tailPct ?? 0} waiting={!show} bad="The discount rate must be above the growth forever."
        more={out ? [["Discount rate", pct(out.rate)], [`The business (${f.unit})`, amount(out.business)], ["Less borrowings, plus cash", amount(x.cash - x.debt)]] : []} />
    </div>
    {show && out && <>
      {x.after === "growth" && <Around f={f} near={fullAround(x)} label="Value a share by discount rate and growth forever" />}
      <Disclosure summary="Year by year, from sales to free cash flow">
        <DataTable label={`The ten years of the full sum, ${f.unit}`} stack={false} rows={out.rows} rowKey={(r) => String(r.n)} columns={[
          { key: "n", header: "Year", rowHeader: true, cell: (r) => r.n }, col("sales", "Sales"), col("ebitda", "EBITDA"), col("ebit", "After depreciation"), col("tax", "Tax"),
          col("capex", "Capital spending"), col("wc", "Working capital"), col("fcf", "Free cash flow"), col("today", "Worth today")]} />
      </Disclosure>
    </>}
  </>;
}
