import { useEffect, useState, type ReactNode } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api } from "../../lib/api";
import { useApp } from "../../lib/app";
import { asOf as asOfText, dateOnly, inr, pctPlain, dateOnceIn, fmtDate } from "../../lib/format";
import { boxOf, openIds, picked } from "../../lib/behind";
import { usePersisted } from "../../lib/persist";
import type { Figure } from "../../lib/viz";
import { rateBars, rateFact, rateFits, rowName, taxTaken, tenYear, KINDS, LEAST, ORDERS, RATES_VIEW, TREATS, type RateBar, type RateKind, type RateLine, type Tax } from "../../lib/ratesPicture";
import { TYPED, useViewState } from "../../lib/viewState";
import { RatesPicture } from "../../components/RatesPicture";
import { CalmHead, filterChips, FilterBar, holdsOf, parseCustom, Pick } from "../../components/viz";
import { Card, CardHead, CsvButton, DataTable, EmptyState, ErrorState, PlanNote, Skeleton, TitleNote, type Column } from "../../components/kit";
import { BoxRow, DateTile, EmptyBox, FactBoxes, FigureLine, OpenBoxes, OWNED } from "../../components/kit/blocks";
import { Door } from "../../components/money/Door";
import "./rates.css";

/* /money/rates: fixed-income rates and the yield after your tax: T-bill cut-offs, G-sec yields and the repo rate from the
 * Reserve Bank, this quarter's small savings rates with their tax treatment, the RBI floating rate bond, and your own
 * deposits from Net worth. Rates and arithmetic with their dates: never a ranking or a "best" deposit.
 * As approved on 29 Dec 2026: the menus, the chart and its figures lead; under them your deposits, a box each, and three doors: bonds and bills, small savings, how it is worked out.
 * Built from the kit (components/kit), amounts from lib/format. */

type Row = RateLine;
type Deposit = { id: string; kind: "fd" | "rd"; name: string; rate: number; after_tax: number | null; maturity: string; matured: boolean; principal?: number;
  monthly?: number; interest: number; interest_after_tax: number; compounding?: string };
type Rates = {
  full: boolean; plan: string; tax_rate: number; basis: "slab" | "estimate" | "typed"; slab: number | null; slabs: number[]; fy: number; inputs_saved?: boolean;
  mine: { rate: number; regime: string; income: number; age: string; fy: number; rules_fy?: number; business?: number; gains?: number; from_report?: boolean } | null;
  market: Row[]; market_read_at: string | null; market_available: boolean; tbill_note?: string | null;
  small_savings: { quarter: string; from: string; to: string; notified: string; source: string; rows: Row[] };
  bonds: Row[]; deposits: Deposit[]; tax_text: Record<Tax, string>; notes: string[]; disclaimer: string; as_of: string; rbi_source: string;
};

const pctText = (v: number | null | undefined) => pctPlain(v, 2);
const fyLabel = (fy: number) => `FY ${fy}-${String(fy + 1).slice(2)}`;

const keys = (o: [string, string][]) => o.map(([v]) => v);
const RATES_ALLOWED = { tax: ["mine", "0", "5", "10", "15", "20", "25", "30", TYPED], kind: keys(KINDS), treat: keys(TREATS), least: [...keys(LEAST), TYPED], order: keys(ORDERS) };
const DOORS = ["market", "small", "how"];
const NONE = "No rate here matches the filters.";

export function RatesPage() {
  const { fail } = useApp();
  const { view, set, reset, changed } = useViewState("rates", RATES_VIEW, RATES_ALLOWED);
  // a slab, any whole rate typed under "Custom…" (cess already in it), or the person's own estimate
  const own100 = parseCustom(view.tax), typed = own100?.kind === "number" ? own100.n : null;
  const pick: number | "mine" = view.tax === "mine" || typed != null ? "mine" : Number(view.tax);
  // the open door is in the address, and kept on this device, as it was
  const [params, setParams] = useSearchParams(), [keptOpen, setKeptOpen] = usePersisted<string>("stratlab.open.rates", ""), opened = openIds(params.get("open"), keptOpen);
  const setDoor = (id: string | null) => { const next = picked(opened, id, DOORS); setKeptOpen(next); setParams((p) => { const q = new URLSearchParams(p); q.set("open", next); return q; }, { replace: true, preventScrollReset: true }); };
  const [d, setD] = useState<Rates | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [tries, setTries] = useState(0);

  useEffect(() => {
    let live = true;
    setError(null);
    api<Rates>(typed != null ? `/money/rates?rate=${typed}` : pick === "mine" ? "/money/rates" : `/money/rates?slab=${pick}`).then((r) => { if (live) setD(r); })
      .catch((e) => { if (!live) return; setD(null); setError((e as Error).message); fail(e); });     // not the last slab's figures under this slab's chip
    return () => { live = false; };
  }, [pick, typed, fail, tries]);

  // one line a name and a value: what a name leaves out (its short form, "doubles in 115 months"), the day a rate is of and what compounding comes to stand on the line under it
  const colsOf = (extra: (r: Row) => string | null): Column<Row>[] => [
    { key: "what", header: "What", rowHeader: true, wrap: true, cell: (r) => { const n = rowName(r.name), under = [...n.more, extra(r)].filter(Boolean).join(" · "); return <><b>{n.name}</b>{under && sub(under)}</>; }, sortValue: (r) => r.name, csv: (r) => r.name },
    { key: "rate", header: "Rate", numeric: true, sortValue: (r) => r.rate, csvHeader: "Rate (%)", csv: (r) => r.rate, cell: (r) => pctText(r.rate) },
    { key: "eff", header: "A year, compounded (%)", csvOnly: true, cell: () => null, csv: (r) => r.effective ?? r.rate },
    { key: "after", header: "You keep", numeric: true, sortValue: (r) => r.after_tax, csvHeader: "After tax (%)", csv: (r) => r.after_tax, cell: (r) => (r.after_tax == null ? "–" : pctText(r.after_tax)) },
    { key: "gone", header: "Goes in tax", numeric: true, sortValue: taxTaken, csvHeader: "Goes in tax (%)", csv: taxTaken, cell: (r) => (r.after_tax == null ? "–" : r.tax === "eee" ? <span className="k-up">No tax</span> : pctText(taxTaken(r))) },
    // DG-042: a rate that compounds within the year with what it comes to over a year, so different compounding compares
    { key: "how", header: "How it is paid", wrap: true, cell: (r) => <>{r.how}{r.effective != null && sub(`${pctText(r.effective)} a year compounded`)}</>, sortValue: (r) => r.how, csv: (r) => r.how },
    { key: "tax", header: "Tax", csvOnly: true, cell: () => null, csv: taxOn },
    { key: "day", header: "As of or for", csvOnly: true, cell: () => null, csv: (r) => r.as_of ?? (r.from && r.to ? `${r.from} to ${r.to}` : null) },
  ];
  const taxOn = (r: Row) => `${d!.tax_text[r.tax]}${r.c80 && r.tax !== "eee" ? "; the deposit counts under 80C" : ""}`;
  const rowOf = (r: { key: string }) => ({ "data-rate": r.key });
  const sub = (text: ReactNode) => <span className="k-sub-line">{text}</span>;

  const pickValue = typed != null ? view.tax : pick === "mine" ? (d && !d.full ? "30" : "mine") : String(pick);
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
  const opts = (o: [string, string][]) => o.map(([value, label]) => ({ value, label }));
  const all = d ? d.market.length + d.small_savings.rows.length + d.bonds.length + d.deposits.length : 0;
  const dayTag = (r: Row) => (r.as_of ? (r.key.startsWith("tbill") ? `cut-off at the last weekly auction, read ${dateOnly(r.as_of)}` : `as on ${dateOnly(r.as_of)}`) : null);
  /* DG-041: each market row says the day its figure is of (the G-secs are a day before the page's own date). LIVE9B-019: a T-bill's figure is the cut-off of the
     Reserve Bank's last weekly auction, read on that day: never "as on" the read day, which made an auction of 11 Nov read as a rate of 16 Nov */
  const marketCols = colsOf(dayTag), smallCols = colsOf((r) => (r.from ? `${dateOnly(r.from)} to ${dateOnly(r.to)}` : r.c80 ? "80C on the deposit (old regime)" : null));
  const span = (rows: { rate: number }[]) => { const v = rows.map((r) => r.rate), a = Math.min(...v), b = Math.max(...v); return a === b ? pctText(a) : `${pctText(a)} to ${pctText(b)}`; };
  const go = (r: RateBar) => {
    if (r.kind !== "mine") setDoor(r.kind === "gov" ? "market" : "small");
    window.setTimeout(() => document.querySelector<HTMLElement>(`main :is(tr, .rates-dep)[data-rate="${CSS.escape(r.key)}"]`)?.scrollIntoView({ block: "center" }), 320);      // once the door stands open
  };
  // how what is in a table is taxed, once each: the same sentence stood on every row
  const TAXED: Record<Tax, [string, "check" | "receipt" | "percent" | "bank", "green" | "orange" | "gold" | "grey"]> = { eee: ["No tax", "check", "green"], taxable: ["Taxed", "receipt", "orange"], discount: ["Treasury bills", "percent", "gold"], reference: ["The repo rate", "bank", "grey"] };
  const taxed = (rows: Row[]) => (Object.keys(TAXED) as Tax[]).filter((t) => rows.some((r) => r.tax === t)).map((t) => ({ icon: TAXED[t][1], tint: TAXED[t][2], name: TAXED[t][0], text: `${d!.tax_text[t]}.` }));
  const chips = d ? filterChips([
    { label: "Your tax rate", value: pickValue, fallback: d.full ? "mine" : "30", options: rateOptions, unit: "%", onRemove: () => set({ tax: "mine" }) },
    { label: "Kind", value: view.kind, fallback: "all", options: opts(KINDS), onRemove: () => set({ kind: "all" }) },
    { label: "Tax on it", value: view.treat, fallback: "any", options: opts(TREATS), onRemove: () => set({ treat: "any" }) },
    { label: "Quoted", value: view.least, fallback: "0", options: opts(LEAST), unit: "%", onRemove: () => set({ least: "0" }) },
  ]) : [];
  const holds = holdsOf([...(d?.market ?? []), ...(d?.small_savings.rows ?? []), ...(d?.bonds ?? []), ...(d?.deposits ?? [])].map((x) => x.rate));
  const bill = d?.market.find((r) => r.key === "tbill91"), repo = d?.market.find((r) => r.tax === "reference"), ten = d ? tenYear(d.market, Number(d.as_of.slice(0, 4))) : null, frb = d?.bonds[0];
  const figures: Figure[] = d ? [
    { label: "Your tax rate", value: pctPlain(d.tax_rate, 1), note: d.basis === "estimate" ? "on the next ₹10,000 of interest" : d.basis === "typed" ? "the rate you typed" : `the ${d.slab ?? 30}% slab with cess` },
    ...(repo ? [{ label: "Repo rate", value: pctText(repo.rate), note: "set by the Reserve Bank" }] : []),
    ...(bill ? [{ label: "91-day Treasury bill", value: pctText(bill.rate), note: "last weekly auction" }] : []),
    ...(ten ? [{ label: "10-year govt bond", value: pctText(ten.rate), note: ten.name.replace(/^Government bond, /, "") }] : []),
    { label: "Small savings rates", value: `Until ${fmtDate(d.small_savings.to, { year: false })}`, note: "then the new quarter's" },
    ...(frb ? [{ label: "RBI floating rate bond", value: pctText(frb.rate), note: frb.to ? `until ${fmtDate(frb.to, { year: false })}` : undefined }] : []),
  ] : [];

  const depText = (x: Deposit) => (x.kind === "fd" ? `${inr(x.principal)}, ${x.compounding === "simple" ? "simple interest" : `compounded ${x.compounding}`}` : `${inr(x.monthly)} a month`);
  const none = () => null, depCols: Column<Deposit & { key: string }>[] = [
    { key: "dep", header: "Deposit", cell: none, csv: (x) => `${x.name}, ${depText(x)}` }, { key: "end", header: "Matures", cell: none, csv: (x) => x.maturity }, { key: "rate", header: "Rate (%)", cell: none, csv: (x) => x.rate },
    { key: "after", header: "After tax (%)", cell: none, csv: (x) => x.after_tax }, { key: "int", header: "Interest to maturity", cell: none, csv: (x) => x.interest }, { key: "intat", header: "Interest after tax", cell: none, csv: (x) => x.interest_after_tax },
  ];

  return (
    <div className="k-page rates-page">
      <CalmHead eyebrow="Money · Plan" title="Rates and your yield after tax"
        asOf={dateOnceIn(d ?? error, d?.as_of)} info={<>Treasury bills, government bonds, the repo rate, small savings and your own deposits, each beside what it comes to after your tax. Published rates with their dates, and arithmetic: not a ranking of where to put money.{d ? ` Market rates: ${d.rbi_source}.` : ""}</>} infoLabel="Where the rates come from" />

      {!d ? (error ? <ErrorState title="The rates couldn't be read" action={{ label: "Try again", onClick: () => setTries((n) => n + 1) }}>{error}</ErrorState>
        : <Card><Skeleton label="Reading the rates" /></Card>) : <>
        <FilterBar label="Which rates, and at what tax" changed={changed} onReset={reset} chips={chips} count={lines.length < all ? `${lines.length} of ${all} rates` : `${all} rates`}>
          <Pick label="Your tax rate" value={pickValue} fallback={d.full ? "mine" : "30"} onChange={setTax} options={rateOptions} custom={{ kind: "number", unit: "%", min: 0, max: 60 }} />
          <Pick label="Kind" value={view.kind} fallback="all" onChange={(v) => set({ kind: v })} options={opts(KINDS)} />
          <Pick label="Tax on it" value={view.treat} fallback="any" onChange={(v) => set({ treat: v })} options={opts(TREATS)} />
          <Pick label="Quoted" value={view.least} fallback="0" onChange={(v) => set({ least: v })} options={opts(LEAST)} custom={{ kind: "range", unit: "%", ...holds }} />
          <Pick label="Order" value={view.order} fallback="keep" onChange={(v) => set({ order: v })} options={opts(ORDERS)} />
        </FilterBar>
        <RatesPicture bars={rateBars(lines, view.order)} taxRate={d.tax_rate} taxText={d.tax_text} figures={figures} onPick={go} basis={<>
          <p className="k-small" role="status">
            {d.basis === "typed" ? <>After-tax figures use <b>{d.tax_rate}%</b>: the rate you typed, taken whole, with no cess or surcharge added.</> : d.basis === "estimate" && d.mine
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
          {!d.full && <PlanNote>After-tax yields at the rate from your own tax estimate (rebate, surcharge and cess included) are on the {d.plan} plan.</PlanNote>}</>} />

        <Card id="deposits" testId="rates-deposits">
          <CardHead title={<>Your deposits{" "}<TitleNote>{d.deposits.length ? `${own.length < d.deposits.length ? `${own.length} of ${d.deposits.length}` : d.deposits.length}, from Net worth; interest is to maturity` : "none yet"}</TitleNote></>}
            actions={d.deposits.length > 0 && <>{own.length > 0 && <CsvButton name="your-deposits" label="Your deposits" columns={depCols} rows={own} />}<Link className="btn ghost sm" to="/money/net-worth">Add a deposit</Link></>} />
          {d.deposits.length === 0
            ? <EmptyBox icon="bank" tint="gold" name="No deposits yet" action={<Link className="btn sm" to="/money/net-worth">Add one in Net worth</Link>}>Fixed and recurring deposits you add in Net worth show here with their rate and interest after tax.</EmptyBox>
            : own.length === 0 ? <p className="k-note">{NONE}</p>
            : <div className="rates-deps" role="group" aria-label="Your deposits">{own.map((x) => (
              <div key={x.id} className="rates-dep" data-rate={x.id}><BoxRow lead={<DateTile date={x.maturity} tint={OWNED.deposits} />} name={x.name} below={<FigureLine label={`${x.name}, in figures`} figures={[
                { label: "Rate", value: pctText(x.rate) }, { label: "You keep", value: pctText(x.after_tax), tone: "up" }, { label: "Interest", value: inr(x.interest) }, { label: "After tax", value: inr(x.interest_after_tax), tone: "up" }]} />}>
                {depText(x)}, {x.matured ? "matured" : "matures"} {dateOnly(x.maturity)}</BoxRow></div>))}</div>}
        </Card>

        <Card id="rates-tables" testId="rates-tables">
          <CardHead title={<>The full tables, and how it works{" "}<TitleNote>press one to open it here</TitleNote></>} />
          <OpenBoxes label="The full tables, and how it works" open={boxOf(opened, DOORS) ?? null} onOpen={setDoor} boxes={[
            { id: "market", icon: "doc", tint: "blue", name: "Bonds, bills and the repo rate", short: "Bonds, bills, repo", what: d.market_available ? (market.length ? `${market.length} rate${market.length === 1 ? "" : "s"}` : NONE) : "couldn't be read just now", body: () => (
              <Door title="Treasury bills, government bonds and the repo rate" note={market.length ? span(market) : undefined} tools={market.length > 0 && <CsvButton name="market-rates" label="Market rates" columns={marketCols} rows={market} />}>
                {d.market_available ? <DataTable label="Market rates" columns={marketCols} rows={market} rowKey={(r) => r.key} rowAttrs={rowOf} empty={NONE} />
                  : <EmptyState title="The Reserve Bank's rates couldn't be read just now">They are read again every few hours. Come back later.</EmptyState>}
                {d.market_available && d.tbill_note && <p className="k-note" data-testid="tbill-note">{d.tbill_note}</p>}
                <FactBoxes label="About these rates" facts={[...taxed(market), !!d.market_read_at && { icon: "clock", tint: "blue", name: "When", text: `Read from the Reserve Bank on ${asOfText(d.market_read_at)}.` }]} />
              </Door>) },
            // RC2B-024: the floating rate bond is a row of this table, under a heading that names it, not a second table with its own header
            { id: "small", icon: "wallet", tint: "green", name: "Small savings", what: `${small.length} rate${small.length === 1 ? "" : "s"}, until ${fmtDate(d.small_savings.to, { year: false })}`, body: () => (
              <Door title={`Small savings, ${d.small_savings.quarter}, and the RBI floating rate bond`} note={small.length ? span(small) : undefined} tools={small.length > 0 && <CsvButton name="small-savings-rates" label="Small savings rates" columns={smallCols} rows={small} />}>
                <DataTable label="Small savings rates" columns={smallCols} rows={small} rowKey={(r) => r.key} rowAttrs={rowOf} empty={NONE} />
                <FactBoxes label="About these rates" facts={[...taxed(small), { icon: "calendar", tint: "blue", name: "Until when", text: `Small savings rates for ${dateOnly(d.small_savings.from)} to ${dateOnly(d.small_savings.to)}, reset every quarter. The floating rate bond's rate is reset every six months.` },
                  { icon: "doc", tint: "grey", name: "Source", text: `Notified on ${dateOnly(d.small_savings.notified)}. ${d.small_savings.source}.` }]} />
              </Door>) },
            { id: "how", icon: "receipt", tint: "gold", name: "How the after-tax figures are worked out, and TDS", short: "How it works, TDS", what: "your rate and sources", body: () => (
              <FactBoxes label="How the after-tax figures are worked out" facts={[{ icon: "sliders", tint: "purple", name: `Your tax rate: ${pctPlain(d.tax_rate, 1)}`, text: "Pick a slab or type a rate at the top, or save your income in the tax report to use your own." },
                ...d.notes.map((text) => ({ ...rateFact(text), text }))]} />) },
          ]} />
        </Card>
        <p className="k-note">{d.disclaimer}</p>
      </>}
    </div>
  );
}
