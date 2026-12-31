import { useState, type ReactNode } from "react";
import { useViewState } from "../../lib/viewState";
import { Link } from "react-router-dom";
import { Card, CardHead, type Column, CsvButton, CsvIcon, DataTable, EmptyState, TitleNote } from "../../components/kit";
import { BoxRow, FactBoxes, FigureLine, FigureTiles, OpenBoxes, Rows, SlimRow, SplitBar, SumRow, Tag, Turn } from "../../components/kit/blocks";
import { Pick } from "../../components/viz";
import { dateOnly, inr, money, qty as qtyText, signTone } from "../../lib/format";
import { fyLink } from "../../lib/fy";
import { sortRows, type SortWay } from "../../lib/sortRows";
import { form as taxForm } from "../../lib/taxForms";
import { DIV_SORTS, type DivStock, type Fa, type FaRow, ftcDue, isRule, longWords, LOT_SORTS, lotWay, namedFacts, type OpenLot, type Rate, type Sale, SALE_SORTS, type UsView, type UsYear } from "../../lib/usTax";

/* What the US stocks tax page is made of (30 Dec 2026): the year in four boxes, a row a sale, the dividends as a sum beside the shares still held, the foreign shares list and the four
 * boxes that open. Each part is a section of the page, so it closes and moves as before (kit/Section.tsx). */

export const usd = (v: number | null | undefined, dp = 2) => money(v, "USD", dp);
const atRate = (r: Rate) => (r ? `at ₹${r.rate.toFixed(2)} a dollar${r.fallback ? ", RBI" : ""}` : "rate not known");
const tone = (v: number | null | undefined) => signTone(v) || undefined;
const signed = (v: number | null | undefined) => `${(v ?? 0) > 0 ? "+" : ""}${inr(v)}`;
const TermTag = ({ long, children }: { long: boolean; children: ReactNode }) => <Tag tint={long ? "green" : "blue"}>{children}</Tag>;
/** The way a list stands, picked in its title line; a list of one needs none. */
function useSort<R>(rows: readonly R[], ways: SortWay<R>[], first: string, label: string): [R[], ReactNode] {
  const { view, set } = useViewState(`us-tax.${label}`, { [label]: "" }, { [label]: ["", ...ways.map((w) => w.value)] }), by = view[label], setBy = (v: string) => set({ [label]: v });
  return [sortRows(rows, ways, by), rows.length > 1 && <Pick label="Sort" testId={`us-sort-${label}`} value={by} fallback="" onChange={setBy} options={[{ value: "", label: first }, ...ways.map(({ value, label }) => ({ value, label }))]} />];
}

// ---------- the year ----------
export function YearCard({ v, y }: { v: UsView; y: UsYear }) {
  const d = v.locked ? undefined : y.dividends;
  return (
    <Card id="us-year" testId="us-year">
      <CardHead title={`${y.label} at a glance`} />
      <FigureTiles label={`US shares in ${y.label}`} tiles={[
        { label: "Long-term gain", value: signed(y.lt), tone: tone(y.lt), note: longWords(y) },
        { label: "Short-term gain", value: signed(y.st), tone: tone(y.st), note: "at your slab rate, held 24 months or less" },
        !!d && { label: "US dividends", value: inr(d.inr), note: d.tax_inr > 0 ? `the US kept ${inr(d.tax_inr)} of it` : d.stocks.length ? "no US tax taken" : `none in ${y.label}` },
        !!d && { label: "Tax you can claim back", value: inr(d.ftc.credit), note: "credit for the US tax", on: true },
        !d && { label: "Sales", value: y.count, note: `${inr(y.sale)} sale value` },
      ]} />
      {y.unpriced > 0 && <p className="k-small">{y.unpriced} sale{y.unpriced === 1 ? " has" : "s have"} no rupee rate for its dates yet, so {y.unpriced === 1 ? "it isn't" : "they aren't"} counted.</p>}
      <p className="k-note">These sales are in your <Link className="link" to={fyLink("/tax-report", y.fy)}>tax report</Link> too, where losses are set off against your other gains, and in the <Link className="link" to={fyLink("/money/itr", y.fy)}>ITR export</Link>.</p>
    </Card>);
}

// ---------- each sale ----------
const saleCols: Column<Sale>[] = [
  { key: "stock", header: "Stock", cell: (r) => r.symbol, csv: (r) => r.symbol },
  { key: "bought", header: "Bought", cell: (r) => r.bought, csv: (r) => r.bought },
  { key: "sold", header: "Sold", cell: (r) => r.sold, csv: (r) => r.sold },
  { key: "qty", header: "Shares", cell: (r) => r.qty, csv: (r) => r.qty },
  { key: "costusd", header: "Cost ($)", cell: (r) => r.cost_usd, csv: (r) => r.cost_usd },
  { key: "costrate", header: "Rupees a dollar, cost", cell: (r) => r.rate_buy?.rate, csv: (r) => r.rate_buy?.rate ?? null },
  { key: "costday", header: "Rate of, cost", cell: (r) => r.rate_buy?.on, csv: (r) => r.rate_buy?.on ?? null },
  { key: "costinr", header: "Cost (₹)", cell: (r) => r.indexed_cost ?? r.cost, csv: (r) => r.indexed_cost ?? r.cost },
  { key: "saleusd", header: "Sale ($)", cell: (r) => r.sale_usd, csv: (r) => r.sale_usd },
  { key: "salerate", header: "Rupees a dollar, sale", cell: (r) => r.rate_sell?.rate, csv: (r) => r.rate_sell?.rate ?? null },
  { key: "saleday", header: "Rate of, sale", cell: (r) => r.rate_sell?.on, csv: (r) => r.rate_sell?.on ?? null },
  { key: "saleinr", header: "Sale (₹)", cell: (r) => r.sale, csv: (r) => r.sale },
  { key: "gain", header: "Gain (₹)", cell: (r) => r.gain, csv: (r) => r.gain },
  { key: "term", header: "Term", cell: (r) => taxed(r), csv: (r) => taxed(r) },
];
const taxed = (r: Sale) => (r.term === "LT" ? `Long, ${r.rate === 0.2 ? "20%" : "12.5%"}` : "Short, slab");

export function SalesCard({ y }: { y: UsYear }) {
  const all = y.rows ?? [], [rows, sort] = useSort(all, SALE_SORTS, "As matched", "sales"), [open, setOpen] = useState<string | null>(null);
  return (
    <Card id="each-sale-in-rupees" testId="us-sales">
      <CardHead title={<>Each sale, in rupees{all.length > 0 && <TitleNote>{all.length} worth {inr(y.sale)}</TitleNote>}</>} actions={all.length > 0 && <>{sort}<CsvButton name={`US sales ${y.label}`} label="US sales in rupees" columns={saleCols} rows={rows} /></>} />
      {!all.length ? <EmptyState title={`No US sales in ${y.label}`}>Sales you add or upload show here with the rate used for each.</EmptyState> : (
        <div className="ut-rows"><Rows label="US sales in rupees" scroll={rows.length > 9 ? 780 : undefined}>
          {rows.map((r, i) => {
            const id = `${r.symbol}${r.bought}${r.sold}${r.qty}${r.cost_usd}-${i}`, on = open === id, long = r.term === "LT";
            return (
              <BoxRow key={id} testId="us-sale" name={r.symbol} tags={<TermTag long={long}>{long ? "Long-term" : "Short-term"}</TermTag>} open={on} onOpen={() => setOpen(on ? null : id)}
                actions={<><FigureLine label={`${r.symbol}, sold ${dateOnly(r.sold)}`} figures={[
                  { label: "Shares", value: qtyText(r.qty) },
                  { label: "Cost", value: inr(r.indexed_cost ?? r.cost), note: `${atRate(r.rate_buy)}${r.indexed_cost != null ? ", indexed" : ""}` },
                  { label: "Sale", value: inr(r.sale), note: atRate(r.rate_sell) },
                  { label: "Gain", value: signed(r.gain), tone: tone(r.gain) },
                ]} /><Turn /></>}
                below={on ? <FigureTiles label={`More on ${r.symbol}, sold ${dateOnly(r.sold)}`} tiles={[
                  { label: "Bought", value: dateOnly(r.bought), note: r.rate_buy ? `rate of ${dateOnly(r.rate_buy.on)}` : "rate not known" },
                  { label: "Cost in dollars", value: usd(r.cost_usd), note: r.indexed_cost != null && r.cost != null ? `${inr(r.cost)} before indexation` : "with the fees" },
                  { label: "Sale in dollars", value: usd(r.sale_usd), note: r.rate_sell ? `rate of ${dateOnly(r.rate_sell.on)}` : "rate not known" },
                  { label: "Taxed at", value: long ? (r.rate === 0.2 ? "20%" : "12.5%") : "Your slab rate", note: long ? "held more than 24 months" : "held 24 months or less" },
                ]} /> : undefined}>sold {dateOnly(r.sold)}</BoxRow>);
          })}
        </Rows></div>)}
      <p className="k-note">Rule 115: the sale at SBI's TT buying rate on the last day of the month before the sale, the cost at the rate on the last day of the month before the purchase; the last rate SBI published when it has none that day. "RBI" marks the RBI reference rate, used where SBI's rate isn't known.</p>
    </Card>);
}

// ---------- dividends, and the shares still held ----------
const divCols: Column<DivStock>[] = [
  { key: "stock", header: "Stock", cell: (s) => s.symbol, csv: (s) => s.symbol },
  { key: "usd", header: "Dividends ($)", cell: (s) => s.usd, csv: (s) => s.usd },
  { key: "tax", header: "US tax ($)", cell: (s) => s.tax_usd, csv: (s) => s.tax_usd },
  { key: "inr", header: "Dividends (₹)", cell: (s) => s.inr, csv: (s) => s.inr },
  { key: "taxinr", header: "US tax (₹)", cell: (s) => s.tax_inr, csv: (s) => s.tax_inr },
  { key: "ind", header: "Indian tax on it (₹)", cell: (s) => s.ftc.indian_tax, csv: (s) => s.ftc.indian_tax },
  { key: "credit", header: "Credit (₹)", cell: (s) => s.ftc.credit, csv: (s) => s.ftc.credit },
];
export function DividendsCard({ y }: { y: UsYear }) {
  const d = y.dividends, [rows, sort] = useSort(d?.stocks ?? [], DIV_SORTS, "As given", "dividends"), [open, setOpen] = useState<string | null>(null), ftc = taxForm("ftc", y.fy);
  return (
    <Card id="us-dividends-and-the-foreign-tax-credit" testId="us-dividends">
      <CardHead title="Dividends and US tax" info={`The US withholds 25% of dividends paid to an Indian resident who gave the broker a W-8BEN (India-US treaty, Article 10). India taxes the dividend at your slab rate and gives credit for the US tax, but never more than the Indian tax on that dividend. You claim it by filing ${ftc} by the end of the assessment year.`} infoLabel="How the credit works"
        actions={rows.length > 0 && <><CsvButton name={`US dividends ${y.label}`} label="US dividends and credit" columns={divCols} rows={rows} /></>} />
      {!d || !rows.length ? <EmptyState title={`No US dividends in ${y.label}`}>Dividends from your US holdings show here with the US tax withheld.</EmptyState> : (
        <>
          {sort && <div className="ut-bar"><span>What each stock paid</span>{sort}</div>}
          <div className="ut-pay"><SumRow label="US dividends and credit" parts={[
            { label: "US tax kept", value: inr(d.tax_inr), note: `${d.inr > 0 ? `${Math.round((d.tax_inr / d.inr) * 100)}% ` : ""}of ${inr(d.inr)}` },
            { op: "−", label: "Can't claim", value: inr(d.ftc.not_credited), note: "over India's tax" },
            { op: "=", label: "You claim", value: inr(d.ftc.credit), tone: "up", note: `on ${ftc}` }]} /></div>
          <div className="ut-pays"><Rows label="Dividends by stock" scroll={rows.length > 6 ? 420 : undefined}>
            {rows.map((s) => { const on = open === s.symbol; return (
              <BoxRow key={s.symbol} icon="coins" tint="gold" name={s.symbol} value={inr(s.ftc.credit)} under="credit" open={on} onOpen={() => setOpen(on ? null : s.symbol)} actions={<Turn />}
                below={on ? <FigureTiles cols={2} label={`Dividends of ${s.symbol}`} tiles={[{ label: "Dividends", value: usd(s.usd), note: `${inr(s.inr)} in rupees` }, { label: "US tax", value: usd(s.tax_usd), note: `${inr(s.tax_inr)} in rupees` },
                  { label: "Indian tax on it", value: inr(s.ftc.indian_tax), note: "at your average rate" }, { label: "Can't claim", value: inr(s.ftc.not_credited), note: "over the Indian tax" }]} /> : undefined}>
                {s.count} dividend{s.count === 1 ? "" : "s"} in the year{s.fallback ? ", at the RBI rate" : ""}</BoxRow>); })}
          </Rows></div>
          {d.ftc.credit > 0 && <SlimRow icon="calendar" tint="orange" name={`File ${ftc} by ${dateOnly(ftcDue(y.fy))}`} testId="us-ftc-form">Needed to claim the credit. {y.fy >= 2026 ? "It was Form 67 for years before FY 2026-27." : "From FY 2026-27 it is Form 44."}</SlimRow>}
          <p className="k-note">Indian tax on the dividends is at your average rate of {(d.indian_rate * 100).toFixed(2)}% from the <Link className="link" to={fyLink("/tax-report", y.fy)}>total tax estimate</Link>.{d.estimated && <> Estimated: each dividend the company paid × the shares your trades held on its ex-date, dated by the ex-date. Upload your broker's dividend statement in <Link className="link" to={fyLink("/money/tax-tools", y.fy)}>Tax tools</Link> for the actual figures.</>}</p>
        </>)}
    </Card>);
}

const lotCols: Column<OpenLot>[] = [
  { key: "stock", header: "Stock", cell: (l) => l.symbol, csv: (l) => l.symbol },
  { key: "bought", header: "Bought", cell: (l) => l.bought, csv: (l) => l.bought },
  { key: "qty", header: "Shares", cell: (l) => l.qty, csv: (l) => l.qty },
  { key: "cost", header: "Cost ($)", cell: (l) => l.cost_usd, csv: (l) => l.cost_usd },
  { key: "term", header: "Term today", cell: (l) => (l.term === "LT" ? "Long-term" : "Short-term"), csv: (l) => (l.term === "LT" ? "Long-term" : "Short-term") },
  { key: "from", header: "Long-term from", cell: (l) => l.long_from, csv: (l) => (l.term === "LT" ? null : l.long_from) },
];
export function LotsCard({ v }: { v: UsView }) {
  const [rows, sort] = useSort(v.open_lots, LOT_SORTS, "As bought", "lots");
  return (
    <Card id="shares-you-still-hold" testId="us-lots">
      <CardHead title="Shares you still hold" actions={rows.length > 0 && <><CsvButton name="US shares held" label="Open US lots" columns={lotCols} rows={rows} /></>} />
      {!rows.length ? <EmptyState title="No US shares open">Your trades leave no US shares open.</EmptyState> : (
        <><div className="ut-bar"><span>Until each turns long-term</span>{sort}</div>
        <Rows label="Open US lots" scroll={rows.length > 6 ? 560 : undefined}>
          {rows.map((l, i) => { const w = lotWay(l, v.as_of), long = l.term === "LT"; return (
            <BoxRow key={`${l.symbol}${l.bought}${l.qty}-${i}`} name={l.symbol} tags={<TermTag long={long}>{long ? "Long-term" : `long-term in ${w.months} month${w.months === 1 ? "" : "s"}`}</TermTag>} value={usd(l.cost_usd)} under="cost"
              below={<div className="ut-way"><SplitBar thin label={`${l.symbol} on its way to long-term`} parts={[{ id: "held", name: "Held", value: w.part, tint: long ? "green" : "blue" }, { id: "others", name: "Left", value: 1 - w.part }]} /></div>}>
              {qtyText(l.qty)} share{l.qty === 1 ? "" : "s"}, bought {dateOnly(l.bought)}{!long && <>, turns {dateOnly(l.long_from)}</>}</BoxRow>); })}
        </Rows></>)}
      <p className="k-note">Facts only: when each lot turns long term under the 24-month rule.</p>
    </Card>);
}

// ---------- the foreign shares list ----------
const FA_INCOME_FROM = { file: "your dividend file", declared: "declared dividends", both: "file and declared" } as const;
const faCols: Column<FaRow>[] = [
  { key: "entity", header: "Entity", rowHeader: true, wrap: true, cell: (r) => <><b>{r.name}</b><span className="k-sub-line">{r.symbol} · lot {r.lot}</span></> },
  { key: "acq", header: "Acquired", numeric: true, cell: (r) => dateOnly(r.acquired) },
  { key: "init", header: "Initial value", numeric: true, cell: (r) => <>{inr(r.initial)}{r.initial_rate && <span className="k-sub-line">{atRate(r.initial_rate)}</span>}</> },
  { key: "peak", header: "Peak value", numeric: true, cell: (r) => <>{inr(r.peak)}{r.peak_day && <span className="k-sub-line">{dateOnly(r.peak_day)}</span>}</> },
  { key: "close", header: "Closing balance", numeric: true, cell: (r) => <>{inr(r.closing)}{!!r.closing_qty && <span className="k-sub-line">{qtyText(r.closing_qty)} share{r.closing_qty === 1 ? "" : "s"}</span>}{!!r.closing_qty && r.closing_rate && <span className="k-sub-line">{atRate(r.closing_rate)}</span>}</> },
  // MONEY-5: each line says where its dividends come from (Instinct: the FA dividend rows were unexplained)
  { key: "inc", header: "Income credited", numeric: true, cell: (r) => <>{inr(r.income)}{r.income_from && <span className="k-sub-line">{FA_INCOME_FROM[r.income_from]}</span>}</> },
  { key: "proc", header: "Sale proceeds", numeric: true, cell: (r) => (r.proceeds == null ? "–" : inr(r.proceeds)) },
];
export function ForeignList({ fa, years, onYear, getting, onCsv }: { fa: Fa; years: number[]; onYear: (cy: number) => void; getting: boolean; onCsv: () => void }) {
  const [open, setOpen] = useState(false), n = fa.rows.length;
  return (
    <Card id="schedule-fa" label="Schedule FA">
      <CardHead title="Foreign shares list for your return" info="Residents list every foreign asset held at any time in the calendar year (1 January to 31 December) in Schedule FA of ITR-2 or ITR-3. Table A3 takes one line per purchase lot of foreign shares, with the initial, peak and closing value and the income. The initial value is the lot's cost at SBI's TT buying rate on the day you bought it, so it can differ a little from the cost in the gains table, which takes the last day of the month before; the peak, closing value and income are at the rate on their own dates. The income is the dividends: from your dividend file where you uploaded one, else the company's declared payouts times the lot's shares on each payment's date, not the trades entered here." infoLabel="What Schedule FA is"
        actions={<>
          <Pick label="Year" testId="us-fa-year" value={String(fa.cy)} onChange={(c) => onYear(Number(c))} options={years.map((c) => ({ value: String(c), label: String(c) }))} />
          {n > 0 && <button type="button" className="btn quiet sm" aria-expanded={open} onClick={() => setOpen(!open)}>{open ? "Hide the lines" : n === 1 ? "See the line" : `See the ${n} lines`}</button>}
          <CsvIcon says="Download CSV: Schedule FA" title="Download the list as a CSV file, to open in a spreadsheet" busy={getting} onClick={onCsv} />
        </>} />
      <p className="k-small k-muted">Schedule FA, Table A3. {fa.label}: every US share you held in the calendar year, one line for each purchase{n ? `, ${n} in all` : ""}.</p>
      {!n ? <EmptyState title={`No US shares were held in ${fa.cy}`}>Pick another calendar year above.</EmptyState>
        : open && <DataTable stack label="Schedule FA" columns={faCols} rows={fa.rows} rowKey={(r) => `${r.symbol}-${r.lot}`} />}
      {fa.missing_prices.length > 0 && <p className="k-small">No daily prices for {fa.missing_prices.join(", ")}, so their peak value, and the closing value of shares still held on 31 December, are blank. Use your broker's year statement for them.</p>}
      <p className="k-note">Country: 2-UNITED STATES OF AMERICA; nature of entity: company. Fill each company's address and ZIP code from its annual report. The broker account's cash goes in Table A2, from your broker's statement.</p>
    </Card>);
}

// ---------- good to know ----------
const HOW_TAXED = "Shares listed abroad are taxed like unlisted shares in India: long term when held more than 24 months, at 12.5% without indexation for sales from 23 July 2024 (20% with indexation before), with no ₹1.25 lakh exemption. Short-term gains are added to your income at your slab rate.";
/** Release 236: shares from an employer: nothing said what to enter, and a cost of ₹0 taxes them twice. */
const EMPLOYER = [
  { icon: "plus", tint: "green", name: "Each vest is a purchase", text: "Add each vest as a purchase: the date the shares came to you, how many, and the market price that day. That price is what your employer counted as salary, so it is your cost, not $0." },
  { icon: "percent", tint: "orange", name: "Shares held back or sold for the tax", text: "If your employer held back some shares for the tax, add only the shares you received. If some were sold for you instead, add the whole vest as a purchase and the shares sold as a sale." },
  { icon: "tag", tint: "blue", name: "Bought at a discount (ESPP)", text: "For an ESPP, use the market price on the day you bought, not the discounted price you paid: the discount was taxed as salary." },
  { icon: "calendar", tint: "purple", name: "When they turn long-term", text: "The 24 months to long term start on that date. Shares still held go in Schedule FA too." },
] as const;
export function GoodToKnow({ v }: { v: UsView }) {
  const dues = v.facts.filter((f) => !isRule(f)), rules = v.facts.filter(isRule);
  return (
    <Card id="deadlines-and-rules" testId="us-know">
      <CardHead title={<>Good to know<TitleNote>press one to open it here</TitleNote></>} />
      <OpenBoxes label="Good to know" boxes={[
        { id: "us-deadlines", icon: "calendar", tint: "orange", name: "Deadlines", what: "the return, the credit form, the list", body: () => <FactBoxes label="Deadlines and rules" facts={namedFacts(dues)} /> },
        { id: "us-rules", icon: "book", tint: "blue", name: "The rules", what: "24 months, rates, no exemption", body: () => <FactBoxes label="How US sales are taxed" facts={[{ icon: "percent", tint: "orange", name: "How long, and at what rate", text: HOW_TAXED }, ...namedFacts(rules)]} /> },
        { id: "us-rsu", testId: "us-rsu", icon: "wallet", tint: "green", name: "Shares from your employer", what: "RSUs and ESPP: what to enter", body: () => <FactBoxes label="Shares from your employer" facts={[...EMPLOYER]} /> },
        { id: "us-working", icon: "globe", tint: "purple", name: "Rupee rates, and the working", what: "SBI's rates, and what is assumed", body: () => (
          <div className="ut-stack"><FactBoxes label="How these figures are worked out" facts={namedFacts(v.assumptions)} />
            {v.rates.sbi_to && <p className="k-note">Rupees a dollar: {v.rates.source}, from SBI's daily rate sheets ({dateOnly(v.rates.sbi_from)} to {dateOnly(v.rates.sbi_to)}); the RBI reference rate where SBI's isn't known, marked "RBI".</p>}</div>) },
      ]} />
    </Card>);
}
