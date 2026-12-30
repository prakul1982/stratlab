import { useState } from "react";
import { Link } from "react-router-dom";
import { DataTable, EmptyState, Field, FormActions, FormGrid, PlanNote, type Column } from "../../components/kit";
import { BoxRow, EmptyBox, FactBoxes, FigureLine, FigureTiles, Rows, SlimRow, Turn } from "../../components/kit/blocks";
import { UnitsCard } from "../../components/TaxUnits";
import { UsTaxCard } from "../../components/UsTaxCard";
import { dateOnly, inr, price, qty as qtyText, signTone } from "../../lib/format";
import { fyLink } from "../../lib/fy";
import { actSections, lossLines, rateText, type Bucket, type Lot, type Report, type Segment, type Year } from "../../lib/taxReport";
import "./tax.css";

/* What the boxes of "More about this year" hold on the tax report (30 Dec 2026): tiles, rows and tables with an icon beside each note, never loose text. */

const tone = (v: number | null | undefined) => { const t = signTone(v); return t ? `k-${t}` : undefined; };
const ITR3_URL = "https://www.incometax.gov.in/iec/foportal/help/individual-business-profession";
const lots = (n: number) => `${n.toLocaleString("en-IN")} lot${n === 1 ? "" : "s"}`;

/** The total worked out line by line, the same in words behind one button, and what each part of the tax is. */
export function StepByStep({ y }: { y: Year }) {
  const t = y.total, [words, setWords] = useState(false), notes = (t.notes ?? []).filter((n) => /not yet confirmed|Income-tax Act, 2025/.test(n));
  const lineCols: Column<{ i: number; label: string; amount: number; kind: string }>[] = [
    { key: "what", header: "Step", rowHeader: true, wrap: true, cell: (l) => (l.kind === "total" || l.kind === "subtotal" ? <span><b>{actSections(l.label, t.sections)}</b></span> : <span className={l.kind === "note" ? "k-muted" : undefined}>{actSections(l.label, t.sections)}</span>) },
    { key: "amount", header: "Amount", numeric: true, cell: (l) => (l.kind === "total" || l.kind === "subtotal" || l.kind === "rounded" ? <b>{inr(l.amount)}</b> : <span className={l.kind === "amount" ? tone(l.amount) : undefined}>{inr(l.amount)}</span>) },
  ];
  const chips: [string, number, string][] = [
    ["Tax on capital gains", t.parts?.capital_gains ?? 0, actSections("Tax on short- and long-term gains on listed shares and mutual funds, at the special rates (sections 111A, 112A and 112) or, for debt-fund gains, your slab rate, with its share of surcharge and cess.", t.sections)],
    ["Tax on intraday", t.parts?.intraday ?? 0, "Intraday results are speculative business income, taxed at your slab rate. Slab tax is split between your incomes in proportion to each."],
    ["Tax on F&O", t.parts?.fno ?? 0, "F&O, commodity and currency results, after the charges in your files, are non-speculative business income, taxed at your slab rate."],
    ["Tax on other income", t.parts?.other ?? 0, "Your salary, interest and other income as you entered it, after the standard deduction on salary."],
  ];
  return (
    <div className="tx-part">
      <DataTable label="Total tax breakdown" columns={lineCols} rows={t.lines.map((l, i) => ({ ...l, i }))} rowKey={(l) => String(l.i)} />
      {/* the steps in words say what the table's lines say in figures: one press away, not the same working twice in full (LIVE1C-056) */}
      <div className="tx-do"><button type="button" className="btn quiet" aria-expanded={words} onClick={() => setWords(!words)}>Read it in words</button></div>
      {words && <FactBoxes label="The same working in words" facts={t.steps.map((s) => ({ icon: "list", tint: "blue", text: actSections(s, t.sections) }))} />}
      <h3 className="k-sub">Where the tax comes from</h3>
      <FactBoxes label="Where the tax comes from" facts={chips.map(([name, v, text], i) => ({ icon: (["line", "bolt", "candles", "wallet"] as const)[i], tint: (["green", "orange", "purple", "gold"] as const)[i], name: <>{name}: {inr(v)}</>, text }))} />
      <h3 className="k-sub">What the total covers</h3>
      <FactBoxes label="What the total covers" facts={[
        { icon: "pie", tint: "blue", text: <>Covers only the income you enter or import here: the trades in your files and the other income you type under Your income, for an individual of the age band and residency you choose.</> },
        { icon: "warn", tint: "orange", text: <>House property, foreign income, other capital assets and anything else left out aren't counted, and advance tax and TDS already paid aren't included. <a className="link" href="#tax-paid">Taxes paid</a> takes them off.</> },
        { icon: "scale", tint: "purple", text: <>Slab tax on your other income, intraday and F&amp;O results, plus tax on share gains at the special rates, less the section 87A rebate where it applies, plus surcharge and 4% cess.</> },
        { icon: "sliders", tint: "gold", text: <>Dividends with their TDS, the advance tax due by each date and the long-term exemption used are in <Link className="link" to={fyLink("/money/tax-tools", y.fy)}>Tax tools</Link>.</> },
        ...notes.map((n) => ({ icon: "book" as const, tint: "grey" as const, text: n })),
      ]} />
    </div>);
}

/** The same lines as a file: a row a rate, and one for each loss. */
export const RATE_COLS: Column<Bucket>[] = [
  { key: "kind", header: "Kind", rowHeader: true, cell: (b) => b.label }, { key: "rate", header: "Rate", numeric: true, cell: (b) => (/^(loss_|bf_)/.test(b.key) ? "–" : rateText(b.rate, b.slab)) }, { key: "gains", header: "Gains", numeric: true, cell: (b) => inr(b.gains) },
  { key: "after", header: "After set-off", numeric: true, cell: (b) => inr(b.after_setoff) }, { key: "ex", header: "Exempt", numeric: true, cell: (b) => inr(b.exempt) }, { key: "taxable", header: "Taxable", numeric: true, cell: (b) => inr(b.taxable) }, { key: "tax", header: "Tax", numeric: true, cell: (b) => inr(b.tax) },
];
/** Each rate with what its gains came to, then the losses, and the net of the columns; under it the set-off step by step. */
export function ByRate({ y }: { y: Year }) {
  const losses = lossLines(y), sum = (k: "gains" | "after_setoff") => inr([...y.buckets, ...losses].reduce((n, b) => n + b[k], 0));
  const strip = (b: Bucket, lost: boolean) => (
    <section key={b.key} className="tx-rate" aria-label={b.label}><h3>{b.label}</h3>
      <FigureLine label={b.label} figures={lost ? [{ label: "Loss", value: inr(b.gains), tone: "down" }, { label: "Set off", value: inr(b.after_setoff - b.gains) }, { label: "Left after set-off", value: inr(b.after_setoff), note: b.after_setoff ? "carried forward" : "all of it used" }]
        : [{ label: "Rate", value: rateText(b.rate, b.slab) }, { label: "Gains", value: inr(b.gains) }, { label: "After set-off", value: inr(b.after_setoff) }, { label: "Exempt", value: inr(b.exempt), tone: b.exempt > 0 ? "up" : undefined }, { label: "Taxable", value: inr(b.taxable) }, { label: "Tax", value: inr(b.tax) }]} /></section>);
  if (!y.buckets.length && !losses.length) return <EmptyState title={`No gains or losses in ${y.label}`}>No capital gains or losses were realised in {y.label}.</EmptyState>;
  return (
    <div className="tx-part" data-testid="tax-by-rate">
      {y.buckets.map((b) => strip(b, false))}{losses.map((b) => strip(b, true))}
      {losses.length > 0 && <section className="tx-rate" aria-label="Net"><h3>Net</h3><FigureLine label="Net" figures={[{ label: "Gains less losses", value: sum("gains") }, { label: "After set-off", value: sum("after_setoff") }]} /></section>}
      <h3 className="k-sub">How {y.label} adds up</h3>
      <FactBoxes label={`How ${y.label} adds up`} facts={[
        ...y.steps.map((s) => ({ icon: "list" as const, tint: "blue" as const, text: s })),
        // LIVE1B-009: the tax at the special rates is a step toward the total, said as that under the table, not a second headline figure
        y.buckets.length > 0 && { icon: "percent", tint: "blue", text: <>Tax at these rates: {inr(y.tax)} ({inr(y.tax_with_cess)} with 4% cess), before the unused basic exemption, the 87A rebate and surcharge. The total tax estimate above applies them.</> },
        !!y.filed_return && { icon: "doc", tint: "orange", text: <span data-testid="tax-filed-used">Losses brought forward into {y.label} come from your filed return for {y.filed_return.label} (under Past losses), in place of those your files would carry from that year and before.</span> },
        y.exempt_old != null && { icon: "check", tint: "green", text: <>Long-term results on sales before 1 April 2018 ({inr(y.exempt_old)}) were exempt under the old section 10(38), so they aren't counted.</> },
        y.gf_missing > 0 && { icon: "warn", tint: "orange", text: <><b>{y.gf_missing} sale{y.gf_missing === 1 ? "" : "s"}</b> of shares held on 31 Jan 2018 used the actual cost, because their 31 Jan 2018 price isn't known. Grandfathering could lower that gain; enter the price under <a className="link" href="#tax-check">To check</a>.</> },
        y.gf_applied > 0 && { icon: "clock", tint: "grey", text: <>{y.gf_applied} sale{y.gf_applied === 1 ? " was" : "s were"} grandfathered: the cost is the higher of the actual cost and the 31 Jan 2018 price (but not above the sale value).</> },
        { icon: "question", tint: "grey", text: "Short-term gains on listed shares are taxed at 15% for sales before 23 July 2024 and 20% from that day; long-term gains (held more than 12 months) at 10% and 12.5%, above the yearly exemption." },
      ]} />
    </div>);
}

/** The losses brought into the year from earlier ones: each with what was used and what is left. */
export function LossesUsed({ y }: { y: Year }) {
  const rows = y.brought_forward ?? [];
  if (!rows.length) return null;
  return <div className="tx-part">{rows.map((p) => <section key={`${p.fy}-${p.kind}`} className="tx-rate"><h3>{p.kind === "st" ? "Short" : "Long"}-term loss, {p.label}</h3>
    <FigureLine label={`${p.kind === "st" ? "Short" : "Long"}-term loss of ${p.label}`} figures={[{ label: "Brought forward", value: inr(p.amt) }, { label: `Used in ${y.label}`, value: inr(p.used), tone: p.used > 0 ? "up" : undefined }, { label: "Left to carry forward", value: inr(p.left) }]} /></section>)}</div>;
}

/** The lots still open that are worth less than they cost. */
export function BelowCost({ rep, columns, rows }: { rep: Report; columns: Column<Lot & { i: number }>[]; rows: (Lot & { i: number })[] }) {
  const b = rep.below_cost;
  return (
    <div className="tx-part">
      {rows.length === 0 ? <EmptyBox icon="check" tint="green" name="No open lot below its cost">{b.open ? "No open lot is below its cost at today's price." : "Your files leave no shares open."}</EmptyBox> : <>
        <FigureTiles label="Below cost now" tiles={[{ label: "Short-term lots", value: inr(b.st), tone: b.st ? "down" : undefined, note: `below cost, ${lots(rows.filter((r) => r.term === "ST").length)}` }, { label: "Long-term lots", value: inr(b.lt), tone: b.lt ? "down" : undefined, note: `below cost, ${lots(rows.filter((r) => r.term === "LT").length)}` },
          { label: "Lots still open", value: b.open.toLocaleString("en-IN"), note: `${rows.length.toLocaleString("en-IN")} of them below cost` }]} />
        <DataTable stack label="Open lots below cost" columns={columns} rows={rows} rowKey={(r) => String(r.i)} /></>}
      {b.unpriced > 0 && <SlimRow icon="warn" tint="orange" name={`${b.unpriced} open lot${b.unpriced === 1 ? " has" : "s have"} no price today`}>{rep.prices ? "Not a listed company we could match." : "Live prices are offline right now."}</SlimRow>}
      <FactBoxes label="About lots below cost" facts={[
        { icon: "question", tint: "grey", text: "Lots still open in your files that are worth less than they cost at today's price, and how long each has been held. Facts only: this is not a suggestion to do anything." },
        { icon: "book", tint: "blue", name: "What is tax-loss harvesting?", text: "A name for realising a loss on shares that are below their cost, so the loss can be set off against gains in the same financial year. India has no specific wash-sale rule today; shares bought again start a new holding period at the new price. Whether it suits anyone depends on their whole tax position, so check with a CA." },
      ]} />
    </div>);
}

/** Intraday and F&O for the year: the results, charges, turnover, each segment and underlying, and which return they need. */
export function IntradayFno({ y }: { y: Year }) {
  const b = y.business, d = y.intraday, top = b.segments.flatMap((s) => s.by.map((u) => ({ ...u, seg: s.label }))).map((u, i) => ({ ...u, i }));
  const segCols: Column<Segment>[] = [
    { key: "seg", header: "Segment", rowHeader: true, cell: (s) => <><b>{s.label}</b><span className="k-sub-line">{dateOnly(s.first)} to {dateOnly(s.last)}</span></> },
    // DH-007: each line of the broker's tradewise file is one exit, so it is said as that, not "trades"
    { key: "trades", header: "Exit lines", numeric: true, cell: (s) => s.trades.toLocaleString("en-IN") },
    { key: "pnl", header: "Result", numeric: true, cell: (s) => <span className={tone(s.pnl)}>{inr(s.pnl)}</span> },
    { key: "charges", header: "Charges", numeric: true, cell: (s) => inr(s.charges) },
    { key: "net", header: "After charges", numeric: true, cell: (s) => <span className={tone(s.net)}>{inr(s.net)}</span> },
    { key: "turnover", header: "Turnover", numeric: true, cell: (s) => inr(s.turnover) },
  ];
  const underCols: Column<(typeof top)[number]>[] = [
    { key: "u", header: "Underlying", rowHeader: true, cell: (u) => u.u },
    { key: "seg", header: "Segment", cell: (u) => u.seg },
    { key: "trades", header: "Exit lines", numeric: true, cell: (u) => u.trades.toLocaleString("en-IN") },
    { key: "pnl", header: "Result", numeric: true, cell: (u) => <span className={tone(u.pnl)}>{inr(u.pnl)}</span> },
  ];
  return (
    <div className="tx-part">
      {y.filing.length > 0 && <section id="tax-filing" className="tx-rate"><h3>Returns and tax audit</h3>
        <FactBoxes label="Returns and tax audit" facts={[...y.filing.map((f, i) => ({ icon: i ? "scale" as const : "doc" as const, tint: "purple" as const, text: f })),
          { icon: "globe", tint: "blue", text: <>The Income Tax Department's own page on returns for business income (ITR-3) and audit: <a className="link" href={ITR3_URL} target="_blank" rel="noopener noreferrer">incometax.gov.in</a>.</> }]} /></section>}
      <section className="tx-rate"><h3>Intraday trades, kept apart</h3>
        {d.count ? <FigureLine label="Intraday trades" figures={[{ label: "Same-day round trips", value: d.count.toLocaleString("en-IN") }, { label: "Purchases", value: inr(d.buy) }, { label: "Sales", value: inr(d.sell) }, { label: "Result", value: inr(d.pnl), tone: signTone(d.pnl), note: "after charges" },
          { label: "STT", value: inr(d.stt ?? 0), note: d.stt_estimated ? "estimated at 0.025% of sales where your file has none" : "from your file" }, { label: "Turnover", value: inr(d.turnover) }]} />
          : <EmptyBox icon="bolt" tint="grey" name={`No intraday trades in ${y.label}`}>Shares bought and sold on the same day show here.</EmptyBox>}</section>
      <section className="tx-rate"><h3>F&amp;O, commodity and currency</h3>
        {b.segments.length ? <><DataTable stack label="F&O by segment" columns={segCols} rows={b.segments} rowKey={(s) => s.seg}
          foot={b.segments.length > 1 ? { seg: "Total", trades: b.trades.toLocaleString("en-IN"), pnl: inr(b.pnl), charges: inr(b.charges), net: inr(b.net), turnover: inr(b.turnover) } : undefined} />
          {top.length > 0 && <DataTable stack label="F&O by underlying" columns={underCols} rows={top} rowKey={(u) => String(u.i)} />}</>
          : <EmptyBox icon="candles" tint="grey" name={`None in ${y.label}`}>None in your files for {y.label}. Upload the tax P&amp;L ZIP from Zerodha (or its F&amp;O, commodity and currency files) to include them in the total.</EmptyBox>}</section>
      <FactBoxes label="How they are taxed" facts={[
        { icon: "bolt", tint: "orange", text: <>Shares bought and sold on the same day are speculative business income, taxed at your slab rate, not capital gains. They aren't in the capital gains above; they are in the total tax estimate.</> },
        { icon: "candles", tint: "purple", text: <>Futures and options on shares and indices, and exchange-traded commodity and currency derivatives, are non-speculative business income, taxed at your slab rate. The charges in your files (brokerage, exchange charges, GST, stamp duty, STT and CTT) are business expenses and come off the result.</> },
        d.count > 0 && { icon: "bars", tint: "blue", text: <>The result is after charges. Intraday turnover is {inr(y.intraday.turnover)}: each round trip's sale less purchase before charges, every one counted as a positive amount.</> },
        b.segments.length > 0 && { icon: "bars", tint: "blue", text: <>Turnover is the total of profits and losses, trade by trade ({inr(b.turnover)}). Netted per contract first, as broker summaries often show it, it is {inr(b.turnover_contract)}. Your files' lines aren't kept, only these totals.</> },
      ]} />
    </div>);
}

/** Sales under rules of their own: mutual funds, ETFs and gold bonds, and US shares. */
export function FundsAndUs({ y, rep, name }: { y: Year; rep: Report; name: (k: string) => string }) {
  const m = y.mutual_funds, mf = rep.mf;
  return (
    <div className="tx-part">
      <section className="tx-rate" role="region" aria-label="Mutual funds"><h3>Mutual funds</h3>
        {mf && !mf.allowed ? <PlanNote>Mutual fund capital gains are on the {mf.plan} plan.</PlanNote>
          : !m ? <EmptyBox icon="pie" tint="purple" name={`No mutual fund redemptions or switches in ${y.label}`} action={<Link className="btn quiet sm" to="/money/mutual-funds">Open Mutual funds</Link>}>Upload your CAS on the Mutual funds page to include them.</EmptyBox>
          : <><FigureLine label="Mutual funds sold" figures={[{ label: "Redemptions", value: m.count.toLocaleString("en-IN"), note: `matched to purchase${m.count === 1 ? "" : "s"}` }, { label: "Net gain", value: inr(m.gain), tone: signTone(m.gain) }, { label: "Equity-oriented funds", value: inr(m.equity) }, { label: "At your slab rate", value: inr(m.slab) }, { label: "Other long-term", value: inr(m.other_lt) }]} />
            <SlimRow icon="pie" tint="purple" name="They're in the gains, set-off and total tax estimate above" actions={<Link className="btn quiet sm" to="/money/mutual-funds">See each scheme</Link>}>{m.dividends > 0 ? `Dividends paid out by your funds this year: ${inr(m.dividends)}. They're income at your slab rate, not capital gains: include them in your other income.` : "Each scheme's own figures are on the Mutual funds page."}</SlimRow></>}
      </section>
      <UnitsCard units={y.units} name={name} label={y.label} />
      <UsTaxCard us={y.us} label={y.label} trades={rep.us_trades} />
    </div>);
}

/** What needs the reader's eye: a sale with no purchase, shares that don't match My Holdings, and the 31 Jan 2018 price of what was held then. */
export function ToCheck({ rep, name, onSave }: { rep: Report; name: (k: string) => string; onSave: (symbol: string, value: number | null) => void }) {
  const n = rep.unmatched_sales.length + rep.holdings_check.length + rep.pre_2018.length;
  if (!n) return <EmptyBox icon="check" tint="green" name="Nothing left to check">Sales with no purchase, shares that don't match My Holdings and 31 January 2018 prices show here when there are any.</EmptyBox>;
  return (
    <div className="tx-part rows-long">
      <Rows label="Worth checking">
        {rep.unmatched_sales.map((u) => <BoxRow key={`s-${u.key}`} icon="warn" tint="orange" name={`${name(u.key)}: ${qtyText(u.qty)} shares sold with no purchase`}>First sold on {dateOnly(u.first)}, with no matching purchase in your files. They may have been bought before your earliest file, moved in from another account, or come from a bonus or split older than our data. Their gain isn't counted; upload the older tradebook to include it.</BoxRow>)}
        {rep.holdings_check.map((h) => <BoxRow key={`h-${h.key}`} icon="layers" tint="orange" name={`${name(h.key)}: ${qtyText(h.files)} open here, ${qtyText(h.holdings)} in My Holdings`} actions={<Link className="btn quiet sm" to="/holdings">My Holdings</Link>}>Your files leave {qtyText(h.files)} shares open; My Holdings has {qtyText(h.holdings)}.</BoxRow>)}
        {rep.pre_2018.map((k) => <FmvRow key={k} symbol={name(k)} id={k} fmv={rep.fmv[k]} onSave={onSave} />)}
      </Rows>
      {rep.pre_2018.length > 0 && <FactBoxes label="Shares held on 31 Jan 2018" facts={[
        { icon: "question", tint: "blue", name: "What is grandfathering?", text: "For listed shares bought before 1 February 2018, the cost used for long-term gains is the higher of the actual cost and the share's highest price on 31 January 2018, but not more than the sale value. Gains made up to that day stay untaxed." },
        { icon: "search", tint: "grey", name: "Looked-up prices", text: "They come from stored price history and are adjusted for later bonuses and splits we know of. Check them against the exchange's 31 Jan 2018 price list, and enter your own if they differ." }]} />}
    </div>);
}

function FmvRow({ symbol, id, fmv, onSave }: { symbol: string; id: string; fmv?: { value: number | null; source: string | null }; onSave: (symbol: string, value: number | null) => void }) {
  const known = fmv?.value != null, [open, setOpen] = useState(!known && fmv?.source !== "your file"), [v, setV] = useState("");
  const n = Number(v.replace(/,/g, "")), where = fmv?.source === "yours" ? "your price" : fmv?.source === "your file" ? "from your broker's file" : fmv?.source === "looked up" ? "looked up" : "not known";
  return (
    <BoxRow icon="clock" tint={known || fmv?.source === "your file" ? "grey" : "orange"} testId="tax-fmv" name={`${symbol}: price on 31 January 2018`} open={open} onOpen={() => setOpen(!open)} value={known ? price(fmv!.value, "INR") : undefined} actions={<Turn />}
      below={open ? <FormGrid onSubmit={(e) => { e.preventDefault(); if (n > 0) { onSave(id, n); setV(""); } }}>
        <Field label="Your 31 Jan 2018 price" unit="₹" inputMode="decimal" placeholder="e.g. 310.50" value={v} onChange={(e) => setV(e.target.value)} />
        <FormActions>
          <button type="submit" className="btn" disabled={!(n > 0)} aria-label={`Save the 31 Jan 2018 price for ${symbol}`}>Save</button>
          {fmv?.source === "yours" && <button type="button" className="btn quiet" onClick={() => onSave(id, null)} aria-label={`Clear my price for ${symbol}`}>Clear</button>}
        </FormActions>
      </FormGrid> : undefined}>{known ? `A share, ${where}. Press to use your own.` : where === "from your broker's file" ? "The cost already has it, from your broker's file" : "31 Jan 2018 price not known: enter it to lower the gain"}</BoxRow>);
}
