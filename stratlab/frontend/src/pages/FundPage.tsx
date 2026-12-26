import { useEffect, useMemo, useState, type ReactNode } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { api } from "../lib/api";
import { bigMoney, fmtDate, inrCompact, pct, price, safeHref } from "../lib/format";
import { homeRegion } from "../lib/homeMarket";
import { TYPED, useViewState } from "../lib/viewState";
import { aboutUsdBig, changeSign, changeWords, fromCrore, fromLakh, leadPlan, monthName, periodName, type FundFile, type FundPage as Fund, type FundPlan,
  type Holding, type ReturnRow } from "../lib/funds";
import { DEBT, EQUITY, SHARES, below, factWords, held, ladder, leadFacts, narrow, ratingOf, sizeOf, periodDays, sumBy, type Held, type HeldFilter, type SizeBy } from "../lib/fundBook";
import { Card, DataTable, ErrorState, PlanNote, Seg, Signed, Skeleton, type Column } from "../components/kit";
import { Behind, CalmHead, FigureStrip, FilterBar, MadeOf, Pick, filterChips, holdsOf, type BehindRow } from "../components/viz";
import { ReturnLine } from "../components/fund/ReturnLine";
import { Bars, HoldMap, ReturnBars, type ColourBy } from "../components/fund/HoldMap";

/* One mutual fund (feat207mf; Release 241, picture 53): its size, cost, NAV and risk; everything it held at a month's end as tiles, from the listed shares to bonds and
 * cash, coloured by what the month did; its returns beside its benchmark and its category; and every figure behind them in closed tables. The holdings are the fund house's
 * own monthly file, linked. Every line on Basic and Pro; the largest five shares and each group's share on Free. Facts as filed; never a view on the fund. */

const pts = (v: number | null | undefined) => (v == null ? "–" : `${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v).toFixed(2)} pts`);
const per = (v: number | null | undefined, d = 2) => (v == null ? "–" : `${v < 0 ? "−" : ""}${Math.abs(v).toFixed(d)}%`);
const whole = (v: number) => `${v < 0 ? "−" : ""}${Math.abs(Math.round(v)).toLocaleString("en-IN")}`;
const lakhs = (v: number | null | undefined) => (v == null ? "–" : `${v < 0 ? "−" : ""}${inrCompact(Math.abs(fromLakh(v) as number))}`);

const DEFAULTS = { show: "all", moved: "any", colour: "moved", group: "none", size: "share", industry: "all", share: "any", period: "each" };
const FILTERS: (keyof typeof DEFAULTS)[] = ["show", "moved", "industry", "share"];
const ALLOWED = { moved: ["any", "new", "added", "cut", "same"], colour: ["moved", "kind", "share"], group: ["none", "kind", "note"], size: ["share", "trade", "equal"], share: [...SHARES.map((s) => s.value), TYPED], period: ["each", "1y", "3y", "5y", "10y", "since", TYPED] } as const;
const MOVED = [{ value: "any", label: "Any" }, { value: "new", label: "New" }, { value: "added", label: "Added to" }, { value: "cut", label: "Cut" }, { value: "same", label: "Same" }];
const COLOUR = [{ value: "moved", label: "Bought or sold" }, { value: "share", label: "Share, up or down" }, { value: "kind", label: "Kind of holding" }];
const GROUP = [{ value: "none", label: "None" }, { value: "kind", label: "Kind of holding" }, { value: "note", label: "Industry or rating" }];
const SIZE = [{ value: "share", label: "Share of the fund" }, { value: "trade", label: "Bought or sold, in rupees" }, { value: "equal", label: "All the same" }];

export function FundPage() {
  const { id = "" } = useParams();
  const [params, setParams] = useSearchParams();
  const month = params.get("month") ?? "";
  const [v, setV] = useState<Fund | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [tries, setTries] = useState(0);
  const [picked, setSide] = useState<"direct" | "regular">("direct");

  useEffect(() => { setV(null); }, [id, tries]);
  useEffect(() => {
    let live = true;
    setError(null);
    api<Fund>(`/invest/funds/${encodeURIComponent(id)}${/^\d{4}-\d\d-\d\d$/.test(month) ? `?month=${month}` : ""}`)
      .then((x) => { if (live) setV(x); })
      .catch((e) => { if (live) setError(e instanceof Error ? e.message : "This fund couldn't be read."); });
    return () => { live = false; };
  }, [id, month, tries]);

  const back = <Link className="btn quiet" to="/invest/funds">All funds</Link>;
  if (error) return <div className="k-page fund-page"><p className="k-small">{back}</p><ErrorState title="This fund couldn't be opened" action={{ label: "Try again", onClick: () => setTries((n) => n + 1) }}>{error}</ErrorState></div>;
  if (!v) return <div className="k-page fund-page"><p className="k-small">{back}</p><Card><Skeleton label="Reading the fund" lines={12} /></Card></div>;

  const side = v.one_plan ? "regular" : picked;          // a fund with no direct plan (every ETF) has one set of figures, listed under "regular"
  const rate = v.usd_inr?.rate ?? null, aum = fromCrore(v.aum_cr), h = v.holdings, b = v.book ?? null, ter = v.ter;
  const lead = leadPlan(v.plans, side) ?? leadPlan(v.plans, side === "direct" ? "regular" : "direct");
  const launch = v.plans.map((p) => p.launch).filter(Boolean).sort()[0] ?? null;
  const file = h?.url ?? b?.url ?? null, house = h?.house ?? b?.house ?? "";
  const setMonth = (m: string) => setParams((p) => { const q = new URLSearchParams(p); if (m === v.months?.[0]) q.delete("month"); else q.set("month", m); return q; }, { replace: true, preventScrollReset: true });
  const figures = [
    { label: "Size", value: aum == null ? "–" : bigMoney(aum, "INR"), note: aum != null && rate ? `${aboutUsdBig(aum, rate)}, on ${fmtDate(v.perf_date)}` : v.perf_date ? `on ${fmtDate(v.perf_date)}` : "not in AMFI's table" },
    v.one_plan ? { label: "Yearly cost", value: per(ter?.regular), note: ter ? "its one plan" : "not matched in the TER disclosure" }
      : { label: "Yearly cost, direct", value: per(ter?.direct), note: ter ? `regular ${per(ter.regular)}` : "not matched in the TER disclosure" },
    { label: v.one_plan ? "NAV" : `NAV, ${lead?.plan || side}${lead && /growth/i.test(lead.option) ? " growth" : lead?.option ? ` ${lead.option.toLowerCase()}` : ""}`, value: lead ? price(lead.nav, "INR") : "–", note: lead?.date ? `on ${fmtDate(lead.date)}` : undefined },
    { label: "Risk", value: v.risk || "–", note: v.risk_benchmark ? `benchmark: ${v.risk_benchmark}` : undefined },
    ...(h ? [{ label: "Listed Indian shares", value: per(h.equity_pct), note: `${h.total_rows} ${h.total_rows === 1 ? "company" : "companies"}, ${fmtDate(h.as_of)}` }]
      : b?.groups[0] ? [{ label: "Its largest part", value: per([...b.groups].sort((x, y) => y.pct - x.pct)[0].pct), note: [...b.groups].sort((x, y) => y.pct - x.pct)[0].label.toLowerCase() }] : []),
  ];

  return (
    <div className="k-page fund-page">
      <CalmHead title={v.name} info={<>{v.method} {v.disclaimer}</>} infoLabel="Where the figures come from"
        lede={<>{v.amc || "Mutual fund"}, {v.category || "Open-ended fund"}{v.benchmark ? <>, measured against the <b>{v.benchmark}</b></> : null}.{v.report ? ` Returns to ${fmtDate(v.report)}.` : ""}</>}>
        {file && <a className="btn quiet" href={safeHref(file)} target="_blank" rel="noopener noreferrer">{house}'s own file</a>}
        {back}
      </CalmHead>

      <Holdings v={v} figures={<FigureStrip label="The fund at a glance" figures={figures} />} onMonth={setMonth} side={side} setSide={setSide} launch={launch} rate={homeRegion() === "US" ? rate : null} />
      <p className="k-small k-muted">Past returns are as published; they don't say what comes next. Not investment advice.</p>
    </div>
  );
}

function Holdings({ v, figures, onMonth, side, setSide, launch, rate }: { v: Fund; figures: ReactNode; onMonth: (m: string) => void; side: "direct" | "regular"; setSide: (s: "direct" | "regular") => void; launch: string | null; rate: number | null }) {
  const h = v.holdings, b = v.book ?? null;
  const { view, set, reset } = useViewState<typeof DEFAULTS>("fund", DEFAULTS, ALLOWED);
  const all = useMemo(() => held(h, b, v.full), [h, b, v.full]);
  const kinds = useMemo(() => [...new Map(all.map((x) => [x.group, b?.groups.find((g) => g.key === x.group)?.label ?? x.kind]))], [all, b]);
  const notes = useMemo(() => [...new Set(all.map((x) => x.note).filter(Boolean))].sort((x, y) => x.localeCompare(y)), [all]);
  // a choice another fund had (its industry, a kind this one doesn't hold) shows everything here, not nothing
  const f: HeldFilter = { show: kinds.some(([k]) => k === view.show) ? view.show : "all", moved: view.moved, industry: notes.includes(view.industry) ? view.industry : "all", share: view.share };
  const list = useMemo(() => narrow(all, f), [all, f.show, f.moved, f.industry, f.share]); // eslint-disable-line react-hooks/exhaustive-deps
  const step = (g: string) => Math.max(0, kinds.findIndex(([k]) => k === g));
  const size = view.size as SizeBy, colour = view.colour as ColourBy;
  const lead = leadPlan(v.plans, side);
  const drawn = list.filter((x) => sizeOf(x, size)), as_of = h?.as_of ?? b?.as_of ?? "", now = h?.month ?? b?.month ?? "", before = h?.prev_month ?? b?.prev_month ?? null;
  const chips = filterChips([
    { label: "Show", value: f.show, fallback: "all", options: kinds.map(([value, label]) => ({ value, label })), onRemove: () => set({ show: "all" }) },
    { label: "In the month", value: f.moved, fallback: "any", options: MOVED, onRemove: () => set({ moved: "any" }) },
    { label: "Industry or rating", value: f.industry, fallback: "all", options: notes.map((n) => ({ value: n, label: n })), onRemove: () => set({ industry: "all" }) },
    { label: "Share of the fund", value: f.share, fallback: "any", options: SHARES, unit: "%", onRemove: () => set({ share: "any" }) },
  ]);
  const extra = Number(f.industry !== "all") + Number(f.share !== "any") + Number(size !== "share");
  const more = v.full ? list.length : list.reduce((n, x) => n + (x.rest ?? 1), 0), total = all.reduce((n, x) => n + (x.rest ?? 1), 0);
  const some = more !== total;

  const tip = (x: Held) => (
    <><b>{x.name}</b><span>{x.kind}{x.note ? `, ${x.note}` : ""}</span><span>{per(x.pct)} of the fund{x.prevPct != null ? `, was ${per(x.prevPct)}` : ""}</span>
      {x.value != null && <span>{lakhs(x.value)}{x.qty != null ? `, ${whole(x.qty)} ${x.group === EQUITY ? "shares" : "held"}` : ""}</span>}
      {!x.rest && x.moved !== "unknown" && <span>{x.group === EQUITY ? changeWords(x.moved, x.qtyChange) : x.moved === "new" ? "New this month" : x.moved === "same" ? "Same as the month before" : `${x.moved === "added" ? "Up" : "Down"} ${whole(Math.abs(x.qtyChange ?? 0))}`}{x.restated ? ", after a bonus or split" : ""}</span>}
      {(x.ytm != null || x.maturity) && <span>{[x.ytm != null ? `yields ${per(x.ytm)}` : "", x.maturity ? `due ${fmtDate(x.maturity)}` : ""].filter(Boolean).join(", ")}</span>}
      {x.rest && !v.full && <span>{x.rest} {x.rest === 1 ? "line" : "lines"} in the file, each on the {v.plan_name} plan</span>}</>
  );
  const count = (m: Held["moved"][]) => list.filter((x) => m.includes(x.moved)).length;
  const debt = b && v.full ? narrow(all, { show: "all", moved: "any", industry: "all", share: "any" }).filter((x) => DEBT.has(x.group)) : [];
  const lent = debt.reduce((n, x) => n + x.pct, 0);
  const industries = sumBy(all.filter((x) => x.group === EQUITY && x.note), (x) => x.note);
  const owed = b ? below(b) : [], facts = b ? leadFacts(b.facts) : [];

  return (
    <>
      <Card className="fund-card">
        {figures}
        {all.length > 0 ? (
          <section className="fund-part" id="fund-map" aria-label="What it holds">
            <header>
              <h2>{h && !b ? "Stocks it held" : "What it held"} at the end of {monthName(now)}{some ? `: ${more} of ${total}` : ""}</h2>
              <FilterBar chips={chips} onReset={() => reset(FILTERS)} moreSet={extra} more={[
                { name: "Narrow it", children: <>
                  {notes.length > 1 && <Pick label="Industry or rating" value={f.industry} fallback="all" onChange={(x) => set({ industry: x })} options={[{ value: "all", label: "All" }, ...notes.map((n) => ({ value: n, label: n }))]} />}
                  <Pick label="Share of the fund" value={f.share} fallback="any" onChange={(x) => set({ share: x })} options={SHARES} custom={{ kind: "range", unit: "%", ...holdsOf(all.map((x) => Math.abs(x.pct))) }} /></> },
                { name: "Draw it", children: <Pick label="Size by" value={size} fallback="share" onChange={(x) => set({ size: x })} options={v.full ? SIZE : SIZE.filter((s) => s.value !== "trade")} /> }]}>
                {kinds.length > 1 && <Pick label="Show" value={f.show} fallback="all" onChange={(x) => set({ show: x })} options={[{ value: "all", label: "Everything" }, ...kinds.map(([value, label]) => ({ value, label }))]} />}
                {v.full && <Pick label="In the month" value={f.moved} fallback="any" onChange={(x) => set({ moved: x })} options={MOVED} />}
                {v.full && <Pick label="Colour" value={colour} fallback="moved" onChange={(x) => set({ colour: x })} options={COLOUR} />}
                <Pick label="Group by" value={view.group} fallback="none" onChange={(x) => set({ group: x })} options={GROUP} />
                {(v.months?.length ?? 0) > 1 && <Pick label="Month" value={now} fallback={v.months?.[0]} onChange={onMonth} options={v.months!.map((m) => ({ value: m, label: monthName(m) }))} />}
              </FilterBar>
            </header>
            {drawn.length ? <HoldMap items={drawn} size={size} colour={v.full ? colour : "kind"} group={view.group as "none" | "kind" | "note"} step={step} figure={(x) => per(x.pct)} tip={tip}
              label={`What the fund held at the end of ${monthName(now)}: ${drawn.length} tiles sized by ${SIZE.find((s) => s.value === size)?.label.toLowerCase()}. The tables below list them all.`} />
              : <p className="k-muted">{size === "trade" && list.length ? `Nothing picked was bought or sold in the month${before ? "" : ": the month before isn't read"}.` : "Nothing it held fits these filters."}</p>}
            <div className="fund-foot">
              <p className="hold-key">
                {colour === "kind" || !v.full ? kinds.filter(([k]) => drawn.some((x) => x.group === k)).map(([k, name]) => <span key={k} data-k={`k${Math.min(7, step(k))}`}>{name}</span>)
                  : colour === "share" ? <><span data-k="up">Larger share than the month before</span><span data-k="down">Smaller</span><span data-k="flat">Same</span><span data-k="none">Month before not known</span></>
                  : <><span data-k="up">Added or new, {count(["added", "new"])}</span><span data-k="down">Cut, {count(["cut"])}</span><span data-k="flat">Same, {count(["same"])}</span>{count(["unknown"]) > 0 && <span data-k="none">No count to compare, {count(["unknown"])}</span>}</>}
              </p>
              {owed.length > 0 ? <p className="k-small k-muted">Below nothing, so not drawn: {owed.map((g) => `${g.label.toLowerCase()} ${per(g.pct)}`).join(", ")}.</p>
                : !b && h && <p className="k-small k-muted">The rest of the fund is in other assets: cash, bonds, shares listed abroad.</p>}
            </div>
            {b?.off.map((g) => <p key={g.key} className="k-small k-muted" data-testid="book-off">{g.label}: not shown, because in the house's file {g.why}.</p>)}
            {!v.full && <PlanNote plan="basic">The largest {v.free_rows} shares are named{h ? ` of ${h.total_rows}` : ""}. Every holding, with the change since the month before, is on the {v.plan_name} plan.</PlanNote>}
          </section>
        ) : (
          <section className="fund-part" id="fund-map"><h2>What it holds</h2>
            <p className="k-small k-muted" id="fund-holdings">This fund house's monthly portfolio isn't read by StratLab yet. Portfolios are read for {v.coverage.houses.map((x) => x.name).join(", ")} funds so far: each fund house publishes its own, in its own layout.</p></section>
        )}
        {b && b.groups.length > 1 && <MadeOf title="Where the money is" note={`on ${fmtDate(as_of)}, share of the fund`}
          parts={b.groups.filter((g) => g.pct > 0).map((g) => ({ id: g.key, name: g.label, value: g.pct, lead: `${g.lines.toLocaleString("en-IN")} ${g.lines === 1 ? "line" : "lines"}${g.prev_pct != null ? `, ${per(g.prev_pct)} the month before` : ""}` }))} />}
        {(v.returns.length > 0 || industries.length > 1) && (
          <div className="fund-two">
            {v.returns.length > 0 && (
              <section className="fund-part" id="fund-returns-picture" aria-label="Return a year">
                <header><h2>{view.period === "each" ? "Return a year" : "Return between two days"}</h2>
                  <div className="fund-tools">{lead && <Pick label="Period" value={view.period} fallback="each" onChange={(x) => set({ period: x })} custom={{ kind: "dates", min: lead.launch ?? undefined, max: lead.date ?? undefined }}
                    options={[{ value: "each", label: "Each one" }, ...["1y", "3y", "5y", "10y"].filter((p) => !lead.launch || !lead.date || (periodDays(p, lead.date, null)?.start ?? "") >= lead.launch).map((p) => ({ value: p, label: periodName(p) })), ...(lead.launch ? [{ value: "since", label: "Since launch" }] : [])]} />}
                  {!v.one_plan && <Seg label="Plan" value={side} onChange={(x) => setSide(x as "direct" | "regular")} options={[{ value: "direct", label: "Direct plan" }, { value: "regular", label: "Regular plan" }]} />}</div></header>
                {view.period !== "each" && lead ? <ReturnLine fund={v.id} plan={lead} period={view.period} /> : <ReturnBars names={{ bench: v.benchmark || "Its benchmark", cat: v.sub ? `Other ${v.sub.name.toLowerCase()} funds` : "Its category" }}
                  rows={v.returns.map((r) => ({ period: periodName(r.period), fund: side === "direct" ? r.direct : r.regular, bench: bench(r, side), cat: (side === "direct" ? r.cat_direct : r.cat_regular) ?? null, n: (side === "direct" ? r.cat_direct_n : r.cat_regular_n) ?? null }))} />}
              </section>
            )}
            {industries.length > 1 && v.full && (
              <section className="fund-part" aria-label="By industry"><header><h2>Its shares by industry</h2><span className="k-note">Share of the fund</span></header>
                <Bars label="Shares by industry" rows={industries} tall={industries.length > 10} /></section>
            )}
          </div>
        )}
        {v.returns.length === 0 && <section className="fund-part"><h2>Returns</h2><p className="k-small k-muted">This fund isn't in AMFI's fund performance table{v.reading ? " yet (it is being read for the first time)" : ""}, so its returns aren't shown.</p></section>}
        {lent >= 5 && (
          <div className="fund-two">
            <section className="fund-part" aria-label="How what it lends is rated"><header><h2>How what it lends is rated</h2><span className="k-note">{per(lent, 1)} of the fund</span></header>
              <Bars label="By rating" rows={sumBy(debt, (x) => (x.isin ? ratingOf(x.note) : "Overnight, no rating"))} /></section>
            <section className="fund-part" aria-label="When it is paid back"><header><h2>When it is paid back</h2><span className="k-note">from {fmtDate(as_of)}</span></header>
              <Bars label="By time left" rows={ladder(debt, as_of)} /></section>
          </div>
        )}
        {facts.length > 1 && <FigureStrip label="What the house's file says of the whole fund" figures={facts.map((x) => ({ label: x[0] === "turnover_ex" ? "Turnover, no arbitrage" : x[1], value: factWords(x, inrCompact), note: `${b!.house}'s file, ${monthName(b!.month)}` }))} />}
      </Card>
      <Behind page="fund" rows={tables(v, list, side, launch, rate)} />
    </>
  );
}

const bench = (r: ReturnRow, side: "direct" | "regular") => (r.period === "since" ? (side === "direct" ? r.benchmark_direct : r.benchmark_regular) : r.benchmark) ?? null;

/** Every figure behind the pictures, a closed table each. */
function tables(v: Fund, list: Held[], side: "direct" | "regular", launch: string | null, rate: number | null): (BehindRow | null | false)[] {
  const h = v.holdings, b = v.book ?? null, seen = new Set(list.map((x) => x.id)), shares = (h?.rows ?? []).filter((r) => seen.has(r.isin)), rest = v.full ? list.filter((x) => x.group !== EQUITY && !x.rest) : [];
  const hc = h ? holdingColumns(v, rate) : [], oc = otherColumns(b?.prev_month ?? null, rate), rc = returnColumns(side), hist = v.ter?.history ?? [];
  const facts = b?.facts ?? [], factCols: Column<(typeof facts)[number]>[] = [
    { key: "k", header: "What", rowHeader: true, wrap: true, cell: (x) => x[1] }, { key: "v", header: "Figure", numeric: true, cell: (x) => factWords(x, inrCompact) }];
  const navCols: Column<NonNullable<typeof b>["navs"][number]>[] = [
    { key: "p", header: "Plan and option", rowHeader: true, wrap: true, cell: (x) => x[0] },
    { key: "s", header: "At the start", numeric: true, cell: (x) => (x[1] == null ? "–" : price(x[1], "INR")) }, { key: "e", header: "At the end", numeric: true, cell: (x) => (x[2] == null ? "–" : price(x[2], "INR")) },
    { key: "c", header: "Change", numeric: true, sortValue: (x) => (x[1] && x[2] ? x[2] / x[1] : null), cell: (x) => { const c = x[1] && x[2] ? ((x[2] + (x[3] ?? 0)) / x[1] - 1) * 100 : null; return <Signed value={c} fmt={(y) => pct(y, 2)} />; } },
    { key: "d", header: "Paid out a unit", numeric: true, cell: (x) => (x[3] == null ? "–" : price(x[3], "INR")) }];
  const posCols: Column<NonNullable<typeof b>["positions"][number]>[] = [
    { key: "n", header: "Underlying", rowHeader: true, wrap: true, cell: (x) => <>{x[1]}{(x[2] || x[0]) && <span className="k-sub-line">{[x[2], x[0]].filter(Boolean).join(", ")}</span>}</> }, { key: "s", header: "Side", cell: (x) => x[3] || "–" },
    { key: "o", header: "Price when opened", numeric: true, cell: (x) => price(x[4], "INR") }, { key: "w", header: "Price now", numeric: true, cell: (x) => price(x[5], "INR") }, { key: "m", header: "Margin", numeric: true, csvHeader: "Margin (₹ lakh)", csv: (x) => x[6], cell: (x) => lakhs(x[6]) }];
  const terCols: Column<(typeof hist)[number]>[] = [
    { key: "d", header: "In force from", rowHeader: true, sortValue: (x) => x.date, csv: (x) => x.date, cell: (x) => fmtDate(x.date) }, ...(v.one_plan ? [] : [{ key: "x", header: "Direct plan", numeric: true, cell: (x: (typeof hist)[number]) => per(x.direct) }]), { key: "r", header: v.one_plan ? "Its one plan" : "Regular plan", numeric: true, cell: (x) => per(x.regular) }];
  const left = h?.exited ?? [], leftCols: Column<(typeof left)[number]>[] = [
    { key: "n", header: "Company", rowHeader: true, wrap: true, cell: (x) => <>{x.symbol ? <Link className="link" to={`/research/IN/${encodeURIComponent(x.symbol)}`}>{x.name}</Link> : x.name}</> }, { key: "i", header: "Industry", wrap: true, cell: (x) => x.industry || "–" },
    { key: "p", header: "Share of the fund then", numeric: true, cell: (x) => per(x.prev_pct) }, { key: "q", header: "Shares then", numeric: true, cell: (x) => whole(x.prev_qty) }];
  const pc = planColumns();
  const house = h?.house ?? b?.house ?? "", fileCols: Column<FundFile>[] = [
    { key: "m", header: "Month's end", rowHeader: true, sortValue: (x) => x.month, csv: (x) => x.month, cell: (x) => fmtDate(x.month) },
    { key: "f", header: `${house}'s file`, sortValue: (x) => (x.url ? 1 : 0), csv: (x) => x.url ?? v.page ?? "", cell: (x) => <a className="link" href={safeHref(x.url ?? v.page ?? "")} target="_blank" rel="noopener noreferrer">{x.url ? "Open the file" : `One of ${x.files} on the house's page`}</a> },
    { key: "h", header: "On this page", sortValue: (x) => (x.held ? 1 : 0), csv: (x) => (x.held ? "yes" : "no"), cell: (x) => (x.held ? <Link className="link" to={`?month=${x.month}`} preventScrollReset>See it drawn</Link> : <span className="k-muted">The file only</span>) }];
  return [
    h && { id: "fund-holdings", open: "wide", testId: "row-holdings", name: "Listed Indian shares", count: v.full ? shares.length : h.total_rows, what: v.full ? `share of the fund, value, shares, change since ${monthName(h.prev_month)}` : `the largest ${v.free_rows} on this plan`,
      csv: v.full ? { name: `${v.name} holdings`, columns: hc, rows: shares } : null,
      body: () => <>
        {v.full && h.counts && h.prev_month && <p className="k-small k-muted">Since {monthName(h.prev_month)}: {h.counts.added ?? 0} added shares, {h.counts.cut ?? 0} cut, {h.counts.new ?? 0} new, {h.counts.exited ?? 0} no longer held, {h.counts.same ?? 0} unchanged.</p>}
        <DataTable label="Holdings" rows={shares} rowKey={(r) => r.isin} columns={hc} stack empty="No listed share fits the filters over the picture." /></> },
    left.length > 0 && { id: "fund-left", tab: "No longer held", name: `No longer held since ${monthName(h!.prev_month)}`, count: left.length, what: "what each was a month before", csv: { name: `${v.name} no longer held`, columns: leftCols, rows: left },
      body: () => <DataTable label="No longer held" rows={left} rowKey={(x) => x.isin} columns={leftCols} /> },
    b && v.full && b.total_lines > 0 && { id: "fund-other", tab: "Bonds and cash", name: "Bonds, cash and everything else", count: rest.length, what: "kind, rating, value, yield, the day it is paid back", csv: { name: `${v.name} other holdings`, columns: oc, rows: rest },
      body: () => <DataTable label="Everything else it holds" rows={rest} rowKey={(x) => x.id} columns={oc} stack empty="Nothing else fits the filters over the picture." /> },
    facts.length > 0 && { id: "fund-facts", tab: "The house's figures", name: "What the house's file says of the fund", count: facts.length, what: "turnover, maturity, yield, derivatives, income paid out", csv: { name: `${v.name} facts`, columns: factCols, rows: facts },
      body: () => <DataTable label="What the file says" rows={facts} rowKey={(x) => x[0]} columns={factCols} sort={false} /> },
    b && b.navs.length > 0 && { id: "fund-navs", tab: "NAVs", name: `NAVs over ${monthName(b.month)}`, count: b.navs.length, what: "each plan at the month's start and end", csv: { name: `${v.name} NAVs`, columns: navCols, rows: b.navs },
      body: () => <DataTable label="NAVs over the month" rows={b.navs} rowKey={(x) => x[0]} columns={navCols} /> },
    b && b.positions.length > 0 && { id: "fund-positions", tab: "Futures and options", name: "Futures and options, contract by contract", count: b.positions.length, what: "price when opened, price now, margin", csv: { name: `${v.name} futures and options`, columns: posCols, rows: b.positions },
      body: () => <DataTable label="Futures and options" rows={b.positions} rowKey={(x, i) => `${i}-${x[1]}`} columns={posCols} stack /> },
    v.returns.length > 0 && { id: "fund-returns", open: "wide", name: "Returns by period", count: v.returns.length, what: `${v.one_plan ? "its one plan" : `${side} plan`}, beside the benchmark and the category's average`, csv: { name: `${v.name} returns`, columns: rc, rows: v.returns },
      body: () => <DataTable label="Returns by period" rows={v.returns} rowKey={(r) => r.period} columns={rc} sort={false} grid /> },
    { id: "fund-plans", tab: "Plans", name: "Plans and options", count: v.plans.length, what: "NAV, scheme code, launch day", csv: { name: `${v.name} plans`, columns: pc, rows: v.plans },
      body: () => <DataTable label="Plans and options" rows={v.plans} rowKey={(p) => p.code} columns={pc} stack /> },
    hist.length > 0 && { id: "fund-cost", tab: "Yearly cost", name: "Yearly cost over time", count: hist.length, what: `each expense ratio in force, the last from ${fmtDate(v.ter!.date)}`, csv: { name: `${v.name} expense ratios`, columns: terCols, rows: [...hist].reverse() },
      body: () => <DataTable label="Expense ratios" rows={[...hist].reverse()} rowKey={(x) => x.date} columns={terCols} /> },
    (v.files?.length ?? 0) > 0 && { id: "fund-files", tab: "Monthly files", name: "Every monthly file the house lists", count: v.files!.length, what: "each month's own file, and the ones drawn on this page", csv: { name: `${v.name} monthly files`, columns: fileCols, rows: v.files! },
      body: () => <DataTable label="Monthly files" rows={v.files!} rowKey={(x) => x.month} columns={fileCols} /> },
    { id: "fund-how", name: "How these figures are made", what: "where each comes from, and what isn't read",
      body: () => <div className="k-small fund-how">
        <p>{v.method}</p>
        {h && <p>Holdings are from the fund house's monthly portfolio, each as a share of the fund's net assets. A change is in shares, not in share of the fund, since that moves with the price.</p>}
        {b && <p>Everything beside the listed shares is from the same file, put in groups by each line's own security code. The lines are held to the file's own totals; a group that doesn't add up is named and not shown.{b.deriv_in ? "" : " This house counts its futures outside the 100%."}</p>}
        <p>The category average is the plain average of the {v.sub?.funds ?? ""} {v.sub?.name ?? ""} funds in AMFI's table with a figure for that period. {v.one_plan ? "It has one plan and no direct plan, as every ETF does." : "The regular plan's return is lower than the direct plan's by about the gap in their expense ratios."}</p>
        {v.ter && <p>Expense ratios are from the TER disclosure, listed there as “{v.ter.matched}”, in force from {fmtDate(v.ter.date)}.</p>}
        <p>{launch ? `The oldest plan was launched on ${fmtDate(launch)}. ` : ""}{v.nav_read ? `NAVs read ${fmtDate(v.nav_read)}. ` : ""}<a className="link" href={safeHref(v.source)} target="_blank" rel="noopener noreferrer">AMFI fund performance</a></p>
        <p>{v.coverage.note}</p><p>{v.disclaimer}</p>
      </div> },
  ];
}

function returnColumns(side: "direct" | "regular"): Column<ReturnRow>[] {
  const mine = (r: ReturnRow) => (side === "direct" ? r.direct : r.regular), cat = (r: ReturnRow) => (side === "direct" ? r.cat_direct : r.cat_regular), catN = (r: ReturnRow) => (side === "direct" ? r.cat_direct_n : r.cat_regular_n);
  const vsBm = (r: ReturnRow) => (r.period === "since" ? null : side === "direct" ? r.vs_bench_direct : r.vs_bench_regular), vsCat = (r: ReturnRow) => (side === "direct" ? r.vs_cat_direct : r.vs_cat_regular);
  return [
    { key: "p", header: "Period", rowHeader: true, cell: (r) => periodName(r.period) },
    { key: "f", header: "This fund", numeric: true, csv: mine, cell: (r) => <Signed value={mine(r)} fmt={(x) => pct(x, 2)} /> },
    { key: "b", header: "Benchmark", numeric: true, csv: (r) => bench(r, side), cell: (r) => <><Signed value={bench(r, side)} fmt={(x) => pct(x, 2)} />{vsBm(r) != null && <span className="k-sub-line"><Signed value={vsBm(r)}>{pts(vsBm(r))}</Signed> to it</span>}</> },
    { key: "c", header: "Category average", numeric: true, csv: (r) => cat(r) ?? null, cell: (r) => (r.period === "since" ? "–" : <><Signed value={cat(r) ?? null} fmt={(x) => pct(x, 2)} />
      {vsCat(r) != null && <span className="k-sub-line"><Signed value={vsCat(r)}>{pts(vsCat(r))}</Signed> to it · {catN(r)} funds</span>}</>) },
  ];
}

const planColumns = (): Column<FundPlan>[] => [
  { key: "o", header: "Plan and option", rowHeader: true, wrap: true, csv: (p) => `${p.plan} ${p.option}`, cell: (p) => <>{p.plan ? `${p.plan[0].toUpperCase()}${p.plan.slice(1)}` : "–"}<span className="k-sub-line">{p.option || "–"}</span></> },
  { key: "n", header: "NAV", numeric: true, sortValue: (p) => p.nav, csv: (p) => p.nav, cell: (p) => <>{price(p.nav, "INR")}{p.date && <span className="k-sub-line">{fmtDate(p.date)}</span>}</> },
  { key: "c", header: "Scheme code", numeric: true, cell: (p) => p.code },
  { key: "l", header: "Launched", numeric: true, sortValue: (p) => p.launch, csv: (p) => p.launch, cell: (p) => (p.launch ? fmtDate(p.launch) : "–") },
];

function holdingColumns(v: Fund, rate: number | null): Column<Holding>[] {
  return [
    { key: "n", header: "Company", rowHeader: true, wrap: true, sortValue: (r) => r.name, csv: (r) => r.name, cell: (r) => <>{r.symbol ? <Link className="link" to={`/research/IN/${encodeURIComponent(r.symbol)}`}>{r.name}</Link> : r.name}</> },
    { key: "i", header: "Industry", wrap: true, sortValue: (r) => r.industry, cell: (r) => <span className="k-muted">{r.industry || "–"}</span> },
    { key: "p", header: "Share of fund", numeric: true, sortValue: (r) => r.pct, csv: (r) => r.pct, csvHeader: "% of net assets", cell: (r) => per(r.pct) },
    ...(v.full ? [
      { key: "w", header: "Month before", numeric: true, sortValue: (r: Holding) => r.prev_pct ?? null, csv: (r: Holding) => r.prev_pct ?? null, csvHeader: "% of net assets, month before", cell: (r: Holding) => per(r.prev_pct) },
      { key: "v", header: "Market value", numeric: true, sortValue: (r: Holding) => r.value_lakh ?? null, csv: (r: Holding) => r.value_lakh ?? null, csvHeader: "Market value (₹ lakh)",
        cell: (r: Holding) => (r.value_lakh == null ? "–" : <>{inrCompact(fromLakh(r.value_lakh))}{rate ? <span className="k-sub-line">{aboutUsdBig(fromLakh(r.value_lakh), rate)}</span> : null}</>) },
      { key: "q", header: "Shares", numeric: true, sortValue: (r: Holding) => r.qty ?? null, csv: (r: Holding) => r.qty ?? null, cell: (r: Holding) => (r.qty == null ? "–" : whole(r.qty)) },
      { key: "c", header: "In the month", numeric: true, sortValue: (r: Holding) => r.qty_change ?? null, csv: (r: Holding) => r.qty_change ?? null, csvHeader: "Change in shares",
        cell: (r: Holding) => <><Signed value={changeSign(r.change)}>{changeWords(r.change, r.qty_change)}</Signed>{r.restated && <span className="k-sub-line">after a bonus or split</span>}</> },
    ] : []),
  ];
}

function otherColumns(before: string | null, rate: number | null): Column<Held>[] {
  return [
    { key: "n", header: "Holding", rowHeader: true, wrap: true, cell: (x) => x.name },
    { key: "g", header: "Kind", wrap: true, sortValue: (x) => x.kind, csv: (x) => x.kind, cell: (x) => <><span className="k-muted">{x.kind}</span>{x.note && <span className="k-sub-line">{x.note}</span>}</> },
    { key: "r", header: "Rating or industry", csvOnly: true, csv: (x) => x.note, cell: () => null }, { key: "k", header: "ISIN", csvOnly: true, csv: (x) => x.isin ?? "", cell: () => null },
    { key: "p", header: "Share of fund", numeric: true, sortValue: (x) => x.pct, csv: (x) => x.pct, csvHeader: "% of net assets", cell: (x) => per(x.pct) },
    ...(before ? [{ key: "w", header: "Month before", numeric: true, sortValue: (x: Held) => x.prevPct, csv: (x: Held) => x.prevPct, csvHeader: "% of net assets, month before", cell: (x: Held) => (x.moved === "new" ? "New" : per(x.prevPct)) }] : []),
    { key: "v", header: "Market value", numeric: true, sortValue: (x) => x.value, csv: (x) => x.value, csvHeader: "Market value (₹ lakh)", cell: (x) => <>{lakhs(x.value)}{rate && x.value != null && x.value > 0 ? <span className="k-sub-line">{aboutUsdBig(fromLakh(x.value), rate)}</span> : null}</> },
    { key: "q", header: "Quantity", numeric: true, sortValue: (x) => x.qty, csv: (x) => x.qty, cell: (x) => (x.qty == null ? "–" : <>{whole(x.qty)}{x.qtyChange && x.moved !== "same" ? <span className="k-sub-line"><Signed value={x.qtyChange}>{`${x.qtyChange > 0 ? "+" : ""}${whole(x.qtyChange)}`}</Signed></span> : null}</>) },
    { key: "y", header: "Yield", numeric: true, sortValue: (x) => x.ytm ?? null, csv: (x) => x.ytm ?? null, csvHeader: "Yield to maturity (%)", cell: (x) => <>{per(x.ytm)}{x.ytc != null && <span className="k-sub-line">{per(x.ytc)} to call</span>}</> },
    { key: "m", header: "Paid back", numeric: true, sortValue: (x) => x.maturity ?? null, csv: (x) => x.maturity ?? null, cell: (x) => (x.maturity ? fmtDate(x.maturity) : "–") },
  ];
}

export default FundPage;
