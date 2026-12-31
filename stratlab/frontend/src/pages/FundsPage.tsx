import { useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../lib/api";
import { eyebrowOf } from "../lib/eyebrow";
import { bigMoney, fmtDate, pct } from "../lib/format";
import { homeRegion } from "../lib/homeMarket";
import { aboutUsdBig, fromCrore, type FundList, type FundRow } from "../lib/funds";
import { FUND_FILTERS, FUND_RETURNS, FUND_SIZES, FUND_SORTS, FUNDS_VIEW, YEARS, aheadBy, barScale, fundShort, fundsAsk, fundsHeadline, gapTicks, reach, returnsOf, riskTint, subWords } from "../lib/fundsView";
import { TYPED, useViewState } from "../lib/viewState";
import { Behind, BehindPart, CalmHead, ColumnPick, FilterBar, FindBox, HowMade, Key, Pick, PictureWait, filterChips, holdsOf, shownColumns, Spread, VsCell, type SpreadItem } from "../components/viz";
import { Card, DataTable, EmptyState, ErrorState, Signed, Skeleton, usePhone, type Column } from "../components/kit";
import { Tag } from "../components/kit/blocks";
import "../components/invest/invest.css";

/* Mutual funds (feat207mf, Release 241): every open-ended fund in AMFI's fund performance table. The picture leads: each fund as a circle by how far its direct
 * plan stands from its own index over the period chosen, as large as the money it manages. Under it, closed until it is asked for (the calm rule), every fund as a line: its house, its size, its direct plan's
 * return over 1, 3 and 5 years with its benchmark's beside it, its riskometer. The filters act on both. A fund's own page has its plans, costs, returns against
 * the category and the stocks it holds. Facts only. */

/** Columns the table can add. */
const EXTRA = ["ahead", "house", "index", "nav", "plans"];
const NATURAL = (sort: string) => sort !== "name";      // figures highest first, names A to Z

export function FundsPage() {
  // rel219 (the owner, 24 Dec: "all category not working"): every category is said in the address (?sub=all); with nothing there the page opens on its first category
  const { view: f, set, reset } = useViewState("funds", FUNDS_VIEW, { size: [...FUND_SIZES.map((o) => o.value), TYPED], against: ["", "ahead", "behind", TYPED], ret: [...FUND_RETURNS.map((o) => o.value), TYPED], years: YEARS.map((o) => o.value),
    sort: FUND_SORTS.map((o) => o.value), turn: ["", "1"] }, ["q"]);
  const phone = usePhone();
  const [typed, setTyped] = useState(f.q);
  const [data, setData] = useState<FundList | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [tries, setTries] = useState(0);
  const [busy, setBusy] = useState(false);
  const { q, years } = f, all = f.sub === "all";

  // the words reach the server a moment after the last key, not on each one
  useEffect(() => { if (typed.trim() === q) return; const t = setTimeout(() => set({ q: typed.trim() }), 300); return () => clearTimeout(t); }, [typed]); // eslint-disable-line react-hooks/exhaustive-deps

  const ask = useMemo(() => fundsAsk(f), [f]);
  const now = useRef(ask);
  now.current = ask;
  useEffect(() => {
    let live = true;
    setError(null);
    api<FundList>(`/invest/funds?${ask}`)
      .then((x) => { if (live) { read.current = ask; setData(x); } })
      .catch((e) => { if (live) setError(e instanceof Error ? e.message : "The funds list couldn't be read."); });
    return () => { live = false; };
  }, [ask, tries]);
  /** The rest of a long list, a page at a time, so the picture holds every fund and not the first page's. */
  const page = (from: number) => api<FundList>(`/invest/funds?${ask}${ask ? "&" : ""}offset=${from}`);
  const more = () => {
    if (!data || busy || stuck.current === ask) return;
    setBusy(true);
    page(data.rows.length)
      .then((x) => { if (!x.rows.length) stuck.current = ask; if (now.current === ask) setData((d) => (d ? { ...d, rows: [...d.rows, ...x.rows.filter((r) => !d.rows.some((o) => o.id === r.id))] } : d)); })
      .catch(() => { stuck.current = ask; }).finally(() => setBusy(false));       // a page that couldn't be read isn't asked for again and again
  };
  const stuck = useRef<string | null>(null), read = useRef("");
  useEffect(() => { if (data && read.current === ask && data.rows.length < data.total && !busy) more(); }, [data, busy, ask]); // eslint-disable-line react-hooks/exhaustive-deps
  /** Every fund the filters leave, for the file. */
  const every = async () => { const out = [...(data?.rows ?? [])]; while (data && out.length < data.total) { const x = await page(out.length); if (!x.rows.length) break; out.push(...x.rows); } return out; };

  const rate = homeRegion() === "US" ? data?.usd_inr?.rate ?? null : null;       // Release 227: dollars under each size for a US reader only
  const options = useMemo(() => [{ value: "all", label: "All categories" },
    ...(data?.subs ?? []).map((s) => ({ value: s.name, label: s.name, group: s.category })), ...(data?.subs.some((s) => s.name === f.sub) || all ? [] : [{ value: f.sub, label: f.sub }])], [data?.subs, f.sub, all]);
  const named = (xs: { name: string; funds: number }[] | undefined, v: string) => [{ value: "", label: "Any" }, ...(xs ?? []).map((x) => ({ value: x.name, label: `${x.name.replace(/ Mutual Fund$/, "")} (${x.funds})` })),
    ...(v && !xs?.some((x) => x.name === v) ? [{ value: v, label: v.replace(/ Mutual Fund$/, "") }] : [])];

  const rows = data?.rows ?? [];
  const scales = useMemo(() => Object.fromEntries(YEARS.map((y) => [y.value, barScale(rows, y.value)])), [data]); // eslint-disable-line react-hooks/exhaustive-deps
  const ret = (r: FundRow, y: string) => {
    const x = returnsOf(r, y);
    return <VsCell value={x.fund} against={x.index} text={<Signed value={x.fund} fmt={(v) => pct(v, 1)} />} beside={x.index != null ? <>index {pct(x.index, 1)}</> : null} {...scales[y]} />;
  };
  const period = YEARS.find((y) => y.value === years)!.label;
  const allColumns: Column<FundRow>[] = [
    { key: "fund", sortable: true, header: "Fund", rowHeader: true, wrap: true, sortValue: (r) => r.name,
      cell: (r) => <><Link className="link" to={`/invest/funds/${r.id}`}><b>{r.name}</b></Link><span className="k-sub-line">{r.amc || "–"}{r.sub ? ` · ${r.sub}` : ""}</span></> },
    { key: "aum", sortable: true, header: "Size (AUM)", numeric: true, sortValue: (r) => r.aum_cr, csv: (r) => r.aum_cr, csvHeader: "AUM (₹ crore)",
      cell: (r) => (r.aum_cr == null ? "–" : <>{bigMoney(fromCrore(r.aum_cr), "INR")}{rate ? <span className="k-sub-line">{aboutUsdBig(fromCrore(r.aum_cr), rate)}</span> : null}</>) },
    { key: "r1", sortable: true, header: "1 year, direct plan", cardLabel: "1 year, direct", numeric: true, sortValue: (r) => r.r1y, csv: (r) => r.r1y, csvHeader: "1-year return, direct plan (%)",
      info: "The direct plan's return over the year, and the benchmark's (index) beside it. The bar is the fund, the mark on it the index.", cell: (r) => ret(r, "1") },
    { key: "r3", sortable: true, header: "3 years, direct plan", cardLabel: "3 years, direct", numeric: true, sortValue: (r) => r.r3y, csv: (r) => r.r3y, csvHeader: "3-year return a year, direct plan (%)",
      info: "A year, compounded over three years: the direct plan's, and the benchmark's beside it. The bar is the fund, the mark on it the index.", cell: (r) => ret(r, "3") },
    { key: "r5", sortable: true, header: "5 years, direct plan", cardLabel: "5 years, direct", numeric: true, sortValue: (r) => r.r5y, csv: (r) => r.r5y, csvHeader: "5-year return a year, direct plan (%)",
      info: "A year, compounded over five years: the direct plan's, and the benchmark's beside it. The bar is the fund, the mark on it the index.", cell: (r) => ret(r, "5") },
    { key: "risk", header: "Riskometer", wrap: true, sortable: false, cell: (r) => (r.risk ? <Tag tint={riskTint(r.risk)}>{r.risk}</Tag> : "–") },
    { key: "ahead", sortable: true, header: `Ahead of its index, ${period}`, numeric: true, info: "The direct plan's return less its own benchmark's, in points; past one year, points a year.",
      csv: (r) => { const g = aheadBy(r, years); return g == null ? null : Number(g.toFixed(2)); }, cell: (r) => { const g = aheadBy(r, years); return g == null ? "–" : <Signed value={g} fmt={(v) => `${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v).toFixed(1)}`} />; } },
    { key: "house", header: "Fund house", wrap: true, cell: (r) => r.amc || "–" },
    { key: "index", header: "Its index", wrap: true, cell: (r) => r.benchmark || "–" },
    { key: "nav", header: "NAV of", cell: (r) => (r.nav_date ? fmtDate(r.nav_date) : "–") },
    { key: "plans", header: "Plans", numeric: true, cell: (r) => r.plans },
  ];
  const columns = shownColumns(allColumns, f.cols, EXTRA);
  // a column's header sorts the whole list on the server, not only the lines read so far
  const keyOf: Record<string, string> = { fund: "name", aum: "aum", r1: "r1", r3: "r3", r5: "r5", ahead: `d${years}` };
  const sorted = Object.keys(keyOf).find((k) => keyOf[k] === f.sort) ?? "";
  const onSort = (k: string) => { const next = keyOf[k]; if (next) set(next === f.sort ? { turn: f.turn ? "" : "1" } : { sort: next, turn: "" }); };

  const gaps = useMemo(() => rows.flatMap((r) => { const g = aheadBy(r, years); return g == null ? [] : [{ r, g }]; }), [data, years]); // eslint-disable-line react-hooks/exhaustive-deps
  const lim = reach(gaps.map((x) => x.g));
  const items: SpreadItem[] = useMemo(() => gaps.map(({ r, g }) => {
    const x = returnsOf(r, years);
    return { id: r.id, at: g, size: Math.max(r.aum_cr ?? 0, 0.5), name: r.name, tone: g > 0 ? "up" : g < 0 ? "down" : "flat", short: fundShort(r.name, r.sub), href: `/invest/funds/${r.id}`,
      facts: [`${pct(x.fund, 1)}${years === "1" ? "" : " a year"}, its index ${pct(x.index, 1)}`, `${Math.abs(g).toFixed(1)} points${years === "1" ? "" : " a year"} ${g >= 0 ? "ahead" : "behind"}`,
        ...(r.aum_cr != null ? [`Manages ${bigMoney(fromCrore(r.aum_cr), "INR")}`] : []), ...(r.risk ? [`Riskometer: ${r.risk}`] : [])] };
  }), [gaps, years]);
  const tally = data?.against?.[years as "1" | "3" | "5"] ?? { ahead: gaps.filter((x) => x.g > 0).length, of: gaps.length };
  const without = data ? Math.max(0, data.total - tally.of) : 0;
  const what = all || q ? "" : subWords(f.sub), a = years === "1" ? "" : " a year";
  const lead = f.sort === "aum" && !f.turn ? ", largest first" : "";
  const listName = q ? `Funds matching “${q}”` : all ? `Every fund${lead}` : `${f.sub} funds${lead}`;
  const risks = named(data?.risks, f.risk), houses = named(data?.houses, f.house), against = [{ value: "", label: "Any" }, { value: "ahead", label: "Ahead" }, { value: "behind", label: "Behind" }];
  const holds = { aum: holdsOf(data?.holds?.aum ?? []), gap: holdsOf(data?.holds?.gap?.[years as "1"] ?? []), ret: holdsOf(data?.holds?.ret?.[years as "1"] ?? []) };
  const off = (k: (typeof FUND_FILTERS)[number]) => () => set({ [k]: "" });
  const clear = () => { setTyped(""); reset([...FUND_FILTERS]); };
  const chips = filterChips([{ label: "Fund or fund house", value: q, onRemove: () => { setTyped(""); set({ q: "" }); } }, !q && { label: "Category", value: f.sub, fallback: FUNDS_VIEW.sub, options, onRemove: () => set({ sub: FUNDS_VIEW.sub }) },
    { label: "Fund house", value: f.house, options: houses, onRemove: off("house") }, { label: "Riskometer", value: f.risk, options: risks, onRemove: off("risk") }, { label: "Fund size", value: f.size, options: FUND_SIZES, unit: "₹ cr", onRemove: off("size") },
    { label: `Against its index, ${period}`, value: f.against, options: against, unit: "points", onRemove: off("against") }, { label: `Return, ${period}`, value: f.ret, options: FUND_RETURNS, unit: "%", onRemove: off("ret") }]);
  const narrowed = chips.length > 0;
  const table = () => (
    <BehindPart label={listName} testId="funds-list" tools={<>
      <Pick label="Order by" value={f.sort} fallback="aum" onChange={(v) => set({ sort: v, turn: "" })} options={FUND_SORTS} />
      <ColumnPick all={allColumns} value={f.cols} extra={EXTRA} onChange={(v) => set({ cols: v })} /></>}>
      <DataTable label="Mutual funds" rows={rows} rowKey={(r) => r.id} stack sort={{ key: sorted, desc: NATURAL(f.sort) !== !!f.turn, onSort }}
        more={data && rows.length < data.total ? { total: data.total, load: more, busy, noun: "funds" } : undefined}
        empty="No fund matches these filters." rowAttrs={(r) => ({ "data-fund": r.id })} columns={columns} />
      <p className="k-note">The upright mark is the fund's own index over the same time: a green bar is ahead of it, a red one behind.</p>
    </BehindPart>);

  return (
    <div className="k-page funds-page">
      <CalmHead eyebrow={eyebrowOf("/invest/funds")} title={data && rows.length ? fundsHeadline(tally, what, period, f.against) : "Mutual funds"} label="Mutual funds" asOf={data?.report ?? null} asOfPending={!data && !error} asOfLabel="Returns as of"
        info={<>Every open-ended fund's size, and its return against its benchmark, from the industry body's fund performance table. Returns over a year are a year's rate, compounded, as AMFI's table gives them; the 1-year figure is the year's change. Figures are each fund's direct plan; the fund's page has the regular plan's too, with its costs and the stocks it holds. {data?.disclaimer}</>}
        infoLabel="What the figures are" />

      <FilterBar onReset={clear} chips={chips} moreSet={[f.house, f.risk, f.ret].filter(Boolean).length} more={[
        { name: "The fund", children: <>
          <Pick label="Fund house" value={f.house} fallback="" onChange={(v) => set({ house: v })} options={houses} />
          <Pick label="Riskometer" value={f.risk} fallback="" onChange={(v) => set({ risk: v })} options={risks} /></> },
        { name: "Its figures", children: <Pick label={`Return${a}, ${period}`} value={f.ret} fallback="" onChange={(v) => set({ ret: v })} options={FUND_RETURNS} custom={{ kind: "range", unit: "%", ...holds.ret }} /> }]}>
        <FindBox label="Fund or fund house" value={typed} onChange={setTyped} />
        <Pick label="Category" value={q ? "all" : f.sub} fallback={FUNDS_VIEW.sub} onChange={(v) => { setTyped(""); set({ sub: v, q: "", house: "", risk: "" }); }} options={options} />
        <Pick label="Over" value={years} fallback="5" onChange={(v) => set({ years: v, ...(f.sort.startsWith("d") ? { sort: `d${v}` } : {}) })} options={YEARS} />
        <Pick label="Against its index" value={f.against} fallback="" onChange={(v) => set({ against: v })} options={against} custom={{ kind: "range", unit: "points", ...holds.gap }} />
        <Pick label="Fund size" value={f.size} fallback="" onChange={(v) => set({ size: v })} options={FUND_SIZES} custom={{ kind: "range", unit: "₹ cr", ...holds.aum }} />
      </FilterBar>

      {!data && !error ? <Card className="viz-card"><PictureWait high={phone ? 400 : 360} label="Reading the funds list" /></Card>
        : !data ? <ErrorState title="The funds list couldn't be read" action={{ label: "Try again", onClick: () => setTries((n) => n + 1) }}>{error}</ErrorState>
        : data.reading && !rows.length ? <Card><Skeleton label="The fund lists are being read for the first time" lines={3} /></Card>
        : !rows.length ? (
          <Card><EmptyState title={q ? "No fund matches those words" : narrowed ? "No fund matches these filters" : "No fund in this category yet"} action={narrowed ? { label: "Clear filters", onClick: clear } : undefined}>
            {q ? "Try the fund house's name, or fewer words." : "The industry body's table has no fund that meets them all."}</EmptyState></Card>)
        : (
          <Card className="viz-card inv-board" label="Every fund against its own index" testId="funds-picture">
            <div className="viz-part">
              <header className="viz-headline"><h2>{f.against === "ahead" ? "Each stands ahead of its own index" : f.against === "behind" ? "Each stands behind its own index" : `${tally.ahead.toLocaleString("en-IN")} of ${tally.of.toLocaleString("en-IN")} beat the index they measure against`}</h2>
                <span className="k-note">{years === "1" ? "over 1 year" : `a year, over ${period}`}, direct plans</span></header>
              <Spread items={items} min={-lim} max={lim} ticks={gapTicks(lim, years, phone)} mark={{ at: 0 }} height={(items.length > 150 ? 360 : items.length > 12 ? 300 : 210) + (phone ? 30 : 0)} big={phone ? 40 : 66} small={phone ? 4 : 6}
                label={`${items.length} funds by how far each stands from its own index over ${period}. The list below has every one.`} />
              <Key items={[{ tone: "up", text: "Ahead of its index" }, { tone: "down", text: "Behind it" }]}>A bigger circle manages more money</Key>
              {(without > 0 || rows.length < data.total) && <p className="k-note">{without > 0 && `The other ${without.toLocaleString("en-IN")} ${without === 1 ? "has" : "have"} no ${period.replace(/s$/, "").replace(" ", "-")} figure yet, so ${without === 1 ? "it is" : "they are"} only in the list.`}
                {rows.length < data.total && (stuck.current === ask ? ` Drawn: the first ${rows.length.toLocaleString("en-IN")} of ${data.total.toLocaleString("en-IN")}; the rest couldn't be read just now.` : ` Reading the rest: ${rows.length.toLocaleString("en-IN")} of ${data.total.toLocaleString("en-IN")} so far.`)}</p>}
            </div>
          </Card>)}
      {data && rows.length > 0 && <Behind page="funds" rows={[
        { id: "funds", testId: "behind-funds", name: listName, count: data.total, what: "size, 1, 3 and 5 years beside its index, riskometer, NAV", csv: { name: "Mutual funds", label: "Mutual funds", columns: allColumns, rows, all: every }, body: table },
        { id: "made", name: "How these figures are made", what: "direct plans, a year's rate, sizes and dates", body: () => <HowMade>
          <p className="k-note">Returns are the direct plan's; a regular plan returns less by about its distributor's commission, and each fund's page has both. An ETF has one plan, so its figures are that plan's. {data.nav_read ? `NAVs read ${fmtDate(data.nav_read)}. ` : ""}Fund sizes are each fund's assets on the table's day, in rupees{rate ? " with the dollar figure at today's rate" : ""}.</p>
          <p className="k-note">The industry body's table gives each fund's return and its index's over 1, 3 and 5 years, so those are the periods here. Points ahead are the fund's return less its index's.</p>
          <p className="k-note">{data.disclaimer}</p></HowMade> },
      ]} />}
    </div>
  );
}

export default FundsPage;
