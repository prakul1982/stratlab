import { useEffect, useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { api } from "../../lib/api";
import { useApp } from "../../lib/app";
import { asOf as asOfText, dateOnly, inr, pctPlain, dateOnceIn, fmtDate } from "../../lib/format";
import type { Figure } from "../../lib/viz";
import { rateBars, rateFits, tenYear, KINDS, LEAST, ORDERS, RATES_VIEW, TREATS, type RateKind, type RateLine, type Tax } from "../../lib/ratesPicture";
import { useViewState } from "../../lib/viewState";
import { RatesPicture } from "../../components/RatesPicture";
import { FilterBar, Pick } from "../../components/viz";
import { Card, CardHead, ChipBar, DataTable, Disclosure, EmptyState, ErrorState, PageHeader, PlanNote, Skeleton, type Column } from "../../components/kit";

/* /money/rates: fixed-income rates and the yield after your tax: T-bill cut-offs, G-sec yields and the repo rate from the
 * Reserve Bank, this quarter's small savings rates with their tax treatment, the RBI floating rate bond, and your own
 * deposits from Net worth. Rates and arithmetic with their dates: never a ranking or a "best" deposit.
 * Built from the kit (components/kit), amounts from lib/format. */

type Row = RateLine;
type Deposit = { id: string; kind: "fd" | "rd"; name: string; rate: number; after_tax: number | null; maturity: string; matured: boolean; principal?: number;
  monthly?: number; interest: number; interest_after_tax: number; compounding?: string };
type Rates = {
  full: boolean; plan: string; tax_rate: number; basis: "slab" | "estimate"; slab: number | null; slabs: number[]; fy: number; inputs_saved?: boolean;
  mine: { rate: number; regime: string; income: number; age: string; fy: number; rules_fy?: number; business?: number; gains?: number; from_report?: boolean } | null;
  market: Row[]; market_read_at: string | null; market_available: boolean; tbill_note?: string | null;
  small_savings: { quarter: string; from: string; to: string; notified: string; source: string; rows: Row[] };
  bonds: Row[]; deposits: Deposit[]; tax_text: Record<Tax, string>; notes: string[]; disclaimer: string; as_of: string; rbi_source: string;
};

const pctText = (v: number | null | undefined) => pctPlain(v, 2);
const fyLabel = (fy: number) => `FY ${fy}-${String(fy + 1).slice(2)}`;

const keys = (o: [string, string][]) => o.map(([v]) => v);
const RATES_ALLOWED = { tax: ["mine", "0", "5", "10", "15", "20", "25", "30"], kind: keys(KINDS), treat: keys(TREATS), least: keys(LEAST), order: keys(ORDERS) };
const NONE = "No rate here matches the filters.";

export function RatesPage() {
  const { fail } = useApp();
  const { view, set, reset, changed } = useViewState("rates", RATES_VIEW, RATES_ALLOWED);
  const pick: number | "mine" = view.tax === "mine" ? "mine" : Number(view.tax);
  const [d, setD] = useState<Rates | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [tries, setTries] = useState(0);

  useEffect(() => {
    let live = true;
    setError(null);
    api<Rates>(pick === "mine" ? "/money/rates" : `/money/rates?slab=${pick}`).then((r) => { if (live) setD(r); })
      .catch((e) => { if (!live) return; setD(null); setError((e as Error).message); fail(e); });     // not the last slab's figures under this slab's chip
    return () => { live = false; };
  }, [pick, fail, tries]);

  const table = (rows: Row[], label: string, csv: string, extra?: (r: Row) => ReactNode) => {
    const cols: Column<Row>[] = [
      { key: "what", header: "What", rowHeader: true, wrap: true, cell: (r) => <><b>{r.name}</b>{extra?.(r)}</> },
      // DG-042: a rate that compounds within the year with what it comes to over a year, so different compounding compares
      { key: "rate", header: "Rate", numeric: true, sortValue: (r) => r.rate, csvHeader: "Rate (%)", csv: (r) => r.rate, cell: (r) => <>{pctText(r.rate)}{r.effective != null && <span className="k-sub-line">{pctText(r.effective)} a year compounded</span>}</> },
      { key: "after", header: "After tax", numeric: true, sortValue: (r) => r.after_tax, csvHeader: "After tax (%)", csv: (r) => r.after_tax, cell: (r) => (r.after_tax == null ? "–" : pctText(r.after_tax)) },
      { key: "how", header: "How it is paid", wrap: true, cell: (r) => r.how },
      { key: "tax", header: "Tax", wrap: true, cell: (r) => `${d!.tax_text[r.tax]}${r.c80 && r.tax !== "eee" ? "; the deposit counts under 80C" : ""}` },
    ];
    return <DataTable label={label} columns={cols} rows={rows} rowKey={(r) => r.key} rowAttrs={rowOf} csv={csv} empty={NONE} />;
  };
  const rowOf = (r: { key: string }) => ({ "data-rate": r.key });
  const sub = (text: ReactNode) => <span className="k-sub-line">{text}</span>;

  const pickValue = pick === "mine" ? (d && !d.full ? "30" : "mine") : String(pick);
  // on a plan without your own estimate the 30% slab is where it starts, so picking it is no change
  const setTax = (v: string) => set({ tax: d && !d.full && v === "30" ? "mine" : v });
  const rateOptions = d ? [...(d.full ? [{ value: "mine", label: "My estimate" }] : []), ...d.slabs.map((s) => ({ value: String(s), label: `${s}%` }))] : [];

  // the filters over the picture act on every table below it too (Release 241)
  const fits = <T extends { tax: Tax; rate: number; c80?: boolean }>(rows: T[], kind: RateKind) => rows.filter((x) => rateFits(x, kind, view));
  const mine = (d?.deposits ?? []).map((x) => ({ ...x, key: x.id, tax: "taxable" as Tax }));
  const market = d ? fits(d.market, "gov") : [], small = d ? [...fits(d.small_savings.rows, "small"), ...fits(d.bonds, "bond")] : [], own = fits(mine, "mine");
  const kindOf = new Set((d?.bonds ?? []).map((b) => b.key));
  const lines = [...market.map((r) => ({ ...r, kind: "gov" as RateKind })), ...small.map((r) => ({ ...r, kind: (kindOf.has(r.key) ? "bond" : "small") as RateKind })),
    ...own.map((x) => ({ key: x.key, name: x.name, rate: x.rate, tax: x.tax, after_tax: x.after_tax, how: `Yours, matures ${dateOnly(x.maturity)}`, kind: "mine" as RateKind }))];
  const all = d ? d.market.length + d.small_savings.rows.length + d.bonds.length + d.deposits.length : 0;
  const opts = (o: [string, string][]) => o.map(([value, label]) => ({ value, label }));
  const bill = d?.market.find((r) => r.key === "tbill91"), repo = d?.market.find((r) => r.tax === "reference"), ten = d ? tenYear(d.market, Number(d.as_of.slice(0, 4))) : null, frb = d?.bonds[0];
  const figures: Figure[] = d ? [
    { label: "Your tax rate", value: pctPlain(d.tax_rate, 1), note: d.basis === "estimate" ? "on the next ₹10,000 of interest" : `the ${d.slab ?? 30}% slab with cess` },
    ...(repo ? [{ label: "Repo rate", value: pctText(repo.rate), note: "set by the Reserve Bank" }] : []),
    ...(bill ? [{ label: "91-day Treasury bill", value: pctText(bill.rate), note: "last weekly auction" }] : []),
    ...(ten ? [{ label: "10-year government bond", value: pctText(ten.rate), note: ten.name.replace(/^Government bond, /, "") }] : []),
    { label: "Small savings rates", value: `Until ${fmtDate(d.small_savings.to, { year: false })}`, note: "then the new quarter's" },
    ...(frb ? [{ label: "RBI floating rate bond", value: pctText(frb.rate), note: frb.to ? `until ${fmtDate(frb.to, { year: false })}` : undefined }] : []),
  ] : [];

  const depCols: Column<Deposit & { key: string }>[] = [
    { key: "dep", header: "Deposit", rowHeader: true, wrap: true, cell: (x) => (
      <><b>{x.name}</b>{sub(<>{x.kind === "fd" ? `${inr(x.principal)}, ${x.compounding === "simple" ? "simple interest" : `compounded ${x.compounding}`}` : `${inr(x.monthly)} a month`} · {x.matured ? "matured" : "matures"} {dateOnly(x.maturity)}</>)}</>) },
    { key: "rate", header: "Rate", numeric: true, cell: (x) => pctText(x.rate) },
    { key: "after", header: "After tax", numeric: true, cell: (x) => pctText(x.after_tax) },
    { key: "int", header: "Interest to maturity", numeric: true, cell: (x) => inr(x.interest) },
    { key: "intat", header: "After tax", numeric: true, cell: (x) => inr(x.interest_after_tax) },
  ];

  return (
    <div className="k-page rates-page">
      <PageHeader eyebrow="Money · Plan" title="Rates and your yield after tax"
        lede="Treasury bills, government bonds, the repo rate, small savings and your own deposits, each beside what it comes to after your tax."
        asOf={dateOnceIn(d ?? error, d?.as_of)} info={d ? <>Published rates with their dates, and arithmetic: not a ranking of where to put money. Market rates: {d.rbi_source}.</> : undefined} infoLabel="Where the rates come from" />

      {!d ? (error ? <ErrorState title="The rates couldn't be read" action={{ label: "Try again", onClick: () => setTries((n) => n + 1) }}>{error}</ErrorState>
        : <Card><Skeleton label="Reading the rates" /></Card>) : <>
        <FilterBar label="Which rates, and at what tax" changed={changed} onReset={reset} count={lines.length < all ? `${lines.length} of ${all} rates` : `${all} rates`}>
          <Pick label="Your tax rate" value={pickValue} fallback={d.full ? "mine" : "30"} onChange={setTax} options={rateOptions} />
          <Pick label="Kind" value={view.kind} fallback="all" onChange={(v) => set({ kind: v })} options={opts(KINDS)} />
          <Pick label="Tax on it" value={view.treat} fallback="any" onChange={(v) => set({ treat: v })} options={opts(TREATS)} />
          <Pick label="Quoted" value={view.least} fallback="0" onChange={(v) => set({ least: v })} options={opts(LEAST)} />
          <Pick label="Order" value={view.order} fallback="keep" onChange={(v) => set({ order: v })} options={opts(ORDERS)} />
        </FilterBar>
        <RatesPicture bars={rateBars(lines, view.order)} taxRate={d.tax_rate} taxText={d.tax_text} figures={figures} />

        <Card label="Your tax rate">
          <CardHead title="Your tax rate" info="The tax rate that turns each rate into what you keep. Pick your own estimate from the tax report, or a slab." />
          {/* every slab in view on a phone too (DG-042: 20, 25 and 30% scrolled out of sight) */}
          <ChipBar label="Tax rate" options={rateOptions} value={pickValue} onChange={setTax} wrap />
          <p className="k-small" role="status">
            {d.basis === "estimate" && d.mine
              ? <>After-tax figures use <b>{d.tax_rate}%</b>: the tax on the next ₹10,000 of interest at your {fyLabel(d.mine.fy)} tax inputs ({d.mine.regime} regime, other income {inr(d.mine.income)}){d.mine.rules_fy != null && d.mine.rules_fy !== d.mine.fy ? `, under the ${fyLabel(d.mine.rules_fy)} rules` : ""}, with any rebate, surcharge and cess.
                {d.mine.from_report
                  // Release 225 (P0-5): the whole tax report run twice, with and without the ₹10,000, so nothing in the files is left out
                  ? <> It is the difference in your <Link className="link" to="/tax-report">tax report</Link>'s total: the gains, F&O and intraday results, dividends and losses in it are all counted.</>
                  : d.mine.business
                  ? <> The F&O, commodity and currency result in your files ({inr(d.mine.business)}) is counted with it; gains on shares in your files are not.</>
                  : d.tax_rate === 0 && !d.mine.income ? <> <span className="k-down" data-testid="rate-zero">That is 0% because no income is entered: add yours in the <Link className="link" to="/tax-report">tax report</Link>.</span></>
                  : <> Profits from imported trade files are not counted in it.</>}</>
              : d.full && pick === "mine"
                ? <>After-tax figures use <b>{d.tax_rate}%</b>: the {d.slab ?? 30}% slab with 4% cess and no surcharge, because no income is saved in your <Link className="link" to="/tax-report">tax report</Link> yet (this rate is worked out from that report). Save your income there to use your own rate.</>
                : <>After-tax figures use <b>{d.tax_rate}%</b>: the {d.slab ?? 30}% slab with 4% cess and no surcharge.{pick === "mine" ? " That is the highest slab, used until you pick yours above." : ""}</>}
          </p>
          {!d.full && <PlanNote>After-tax yields at the rate from your own tax estimate (rebate, surcharge and cess included) are on the {d.plan} plan.</PlanNote>}
        </Card>

        <Card label="Market rates">
          <CardHead title="Treasury bills, government bonds and the repo rate" info={d.market_read_at ? `Read from the Reserve Bank on ${asOfText(d.market_read_at)}.` : undefined} />
          {/* DG-041: each market row says the day its figure is of (the G-secs are a day before the page's own date) */}
          {/* LIVE9B-019: a T-bill's figure is the cut-off of the Reserve Bank's last weekly auction, read on that day: never "as on" the read day,
              which made an auction of 11 Nov read as a rate of 16 Nov */}
          {d.market_available ? table(market, "Market rates", "market-rates", (r) => (r.as_of ? sub(r.key.startsWith("tbill") ? `cut-off at the last weekly auction, read ${dateOnly(r.as_of)}` : `as on ${dateOnly(r.as_of)}`) : null))
            : <EmptyState title="The Reserve Bank's rates couldn't be read just now">They are read again every few hours. Come back later.</EmptyState>}
          {d.market_available && d.tbill_note && <p className="k-note" data-testid="tbill-note">{d.tbill_note}</p>}
        </Card>

        <Card label="Small savings">
          {/* RC2B-024: the floating rate bond is a row of this table, under a heading that names it, not a second table with its own header */}
          <CardHead title={`Small savings, ${d.small_savings.quarter}, and the RBI floating rate bond`} info={`Small savings rates for ${dateOnly(d.small_savings.from)} to ${dateOnly(d.small_savings.to)}, notified on ${dateOnly(d.small_savings.notified)}. Source: ${d.small_savings.source}. Reset every quarter. The floating rate bond's rate is reset every six months.`} />
          {table(small, "Small savings rates", "small-savings-rates", (r) => (r.from ? sub(`${dateOnly(r.from)} to ${dateOnly(r.to)}`) : r.c80 ? sub("80C on the deposit (old regime)") : null))}
        </Card>

        <Card label="Your deposits">
          <CardHead title="Your deposits" />
          {d.deposits.length === 0
            ? <EmptyState title="No deposits yet" action={{ label: "Add one in Net worth", to: "/money/net-worth" }}>Fixed and recurring deposits you add in Net worth show here with their rate and interest after tax.</EmptyState>
            : <DataTable label="Your deposits" columns={depCols} rows={own} rowKey={(x) => x.id} rowAttrs={rowOf} csv="your-deposits" empty={NONE} />}
        </Card>

        <Card>
          <Disclosure summary="How the after-tax figures are worked out, and TDS">
            <ul className="k-list muted">{d.notes.map((n, i) => <li key={i}>{n}</li>)}</ul>
            <p className="k-note">{d.disclaimer}</p>
          </Disclosure>
        </Card>
      </>}
    </div>
  );
}
