import { useEffect, useState } from "react";
import { api } from "../../lib/api";
import { fmtDate, money } from "../../lib/format";
import { around, dcf, GROWTH, opening, type DcfAnswer, type DcfFacts, type DcfInputs } from "../../lib/dcf";
import { Card, CardHead, DataTable, Disclosure, ErrorState, Working } from "../kit";
import { CompanyWorkbookButton } from "../CompanyWorkbookButton";
import { InputRow } from "./InputRow";
import "../theme/docspec.css";

/* R211 (the owner, 24 Dec: "can we give a basic editable dcf calc"): value the company yourself. The figures it starts from are the filed ones;
 * every assumption is the reader's. Education, not advice: the page never calls a price high or low. */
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
  return <Dcf f={got} name={name} />;
}

function Dcf({ f, name }: { f: DcfFacts; name: string }) {
  const [open] = useState(() => opening(f));
  const [x, setX] = useState<DcfInputs>(open.inputs);
  const set = (k: keyof DcfInputs) => (v: number) => setX((o) => ({ ...o, [k]: v }));
  const changed = (Object.keys(x) as (keyof DcfInputs)[]).some((k) => x[k] !== open.inputs[k]);
  const out = dcf(x);
  const show = open.priced || changed;            // no growth gives today's price: nothing is valued until the reader sets the growth
  const px = (v: number) => money(v, f.currency, f.price < 1000 ? 2 : 0);
  const amount = (v: number) => Math.round(v).toLocaleString(f.region === "US" ? "en-US" : "en-IN");
  const gap = out ? (out.share / f.price - 1) * 100 : 0;
  const near = around(x);
  const pct = (v: number) => `${v.toFixed(1)}%`;
  return (
    <Card id="co-dcf" testId="dcf">
      <CardHead title="Value it yourself" info={`A discounted cash flow sum on ${name}'s filed figures: ten years of free cash flow, then the years after them, brought back to today at the rate you choose. Every assumption is yours.`}
        actions={<button type="button" className="btn quiet sm" disabled={!changed} onClick={() => setX(open.inputs)}>Reset</button>} />
      <p className="k-small k-muted">{open.priced
        ? <>It opens at the growth that makes the sum equal today's price: {pct(open.inputs.g1)} a year for ten years. Change anything to your own view.</>
        : "No growth up to 60% a year gives today's price at these rates. Set your own growth and margin to see a value."}</p>
      <div className="cw-tool">
        <div className="cw-tool-inputs">
          <InputRow name="Sales growth a year, years 1 to 5" unit="%" value={x.g1} min={GROWTH.min} max={GROWTH.max} step={0.1} onChange={set("g1")} />
          <InputRow name="Sales growth a year, years 6 to 10" unit="%" value={x.g2} min={GROWTH.min} max={GROWTH.max} step={0.1} onChange={set("g2")} />
          <InputRow name="Free cash flow, share of sales" unit="%" value={x.margin} min={-10} max={60} step={0.1} onChange={set("margin")} hint={`Filed: ${open.marginFrom}`} />
          <InputRow name="Discount rate" unit="%" value={x.rate} min={4} max={25} step={0.1} onChange={set("rate")} hint="The return you want a year" />
          <InputRow name="Growth forever after" unit="%" value={x.forever} min={0} max={10} step={0.1} onChange={set("forever")} hint="Below the discount rate" />
          <Disclosure summary="Change the filed figures too">
            <InputRow name={`Sales, year to ${f.years[f.years.length - 1].year}`} unit={f.unit} value={x.sales} min={x.sales > 0 ? open.inputs.sales * 0.5 : 0} max={open.inputs.sales * 2} step={1} free onChange={set("sales")} />
            <InputRow name="Borrowings less cash" unit={f.unit} value={x.netDebt} min={-Math.abs(open.inputs.sales)} max={Math.abs(open.inputs.sales)} step={1} free onChange={set("netDebt")}
              hint={f.cash == null ? "Its cash isn't stored: borrowings alone" : f.debt == null ? "Its borrowings aren't stored: cash alone" : undefined} />
          </Disclosure>
        </div>
        <div className="cw-pick" role="status" data-testid="dcf-out">
          {!show ? <span className="cw-pick-k">Set your own growth to see a value a share.</span> : out ? <>
            <span className="cw-pick-k">Value a share at your inputs</span>
            <strong className="te-num cw-pick-v" data-testid="dcf-share">{px(out.share)}</strong>
            <dl className="cw-tool-was">
              <div><dt>Price{f.price_at ? `, ${fmtDate(f.price_at)}` : ""}</dt><dd className="te-num">{px(f.price)}</dd></div>
              <div><dt>Your value against it</dt><dd className="te-num">{Math.abs(gap) < 0.05 ? "the same" : `${Math.abs(gap).toFixed(1)}% ${gap > 0 ? "above" : "below"}`}</dd></div>
              <div><dt>Of it, from after year ten</dt><dd className="te-num">{out.tailPct.toFixed(0)}%</dd></div>
            </dl>
          </> : <span className="cw-pick-k">The discount rate must be above the growth forever.</span>}
        </div>
      </div>
      {show && out && <>
        <h3 className="k-sub">Your value a share at rates around yours: discount rate down, growth forever across</h3>
        <DataTable label="Value a share by discount rate and growth forever" stack={false} rows={near.rates.map((r, i) => ({ r, cells: near.cells[i] }))} rowKey={(r) => String(r.r)}
          columns={[{ key: "r", header: "Rate", rowHeader: true, cell: (r) => pct(r.r) },
            ...near.forever.map((g, j) => ({ key: `g${j}`, header: pct(g), numeric: true, cell: (r: { r: number; cells: (number | null)[] }) => (r.cells[j] == null ? "–" : px(r.cells[j] as number)) }))]} />
        <Disclosure summary="Year by year">
          <DataTable label="The ten years of the sum" stack={false} rows={out.rows} rowKey={(r) => String(r.n)} columns={[
            { key: "n", header: "Year", rowHeader: true, cell: (r) => r.n }, { key: "s", header: `Sales (${f.unit})`, numeric: true, cell: (r) => amount(r.sales) },
            { key: "f", header: "Free cash flow", numeric: true, cell: (r) => amount(r.fcf) }, { key: "t", header: "Worth today", numeric: true, cell: (r) => amount(r.today) }]} />
        </Disclosure>
      </>}
      <div className="k-row"><span className="k-small k-muted">The same sum in Excel, with every filed figure filled in and the assumptions left for you:</span>
        <CompanyWorkbookButton region={f.region} symbol={f.symbol} name={name} /></div>
      <p className="k-note">Your assumptions, your answer: StratLab doesn't put a value on any share. Free cash flow is cash from operations less capital spending{f.capex_estimated ? ", which is estimated from the balance sheet" : ""}, as filed. A small change in the rates moves the result a lot. Not investment advice.</p>
    </Card>
  );
}
