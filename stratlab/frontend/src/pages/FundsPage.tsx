import { useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../lib/api";
import { eyebrowOf } from "../lib/eyebrow";
import { bigMoney, fmtDate, pct } from "../lib/format";
import { homeRegion } from "../lib/homeMarket";
import { aboutUsdBig, fromCrore, type FundList, type FundRow } from "../lib/funds";
import { FUND_SIZES, FUND_SORTS, FUNDS_VIEW, YEARS, aheadBy, barScale, fundShort, gapTicks, reach, returnsOf } from "../lib/fundsView";
import { useViewState } from "../lib/viewState";
import { ColumnPick, FilterBar, Find, Key, Pick, PictureWait, shownColumns, Spread, ViewControls, VsBar, type SpreadItem } from "../components/viz";
import { Card, CardHead, DataTable, ErrorState, PageHeader, Signed, Skeleton, usePhone, type Column } from "../components/kit";

/* Mutual funds (feat207mf, Release 241): every open-ended fund in AMFI's fund performance table. The picture leads: each fund as a circle by how far its direct
 * plan stands from its own index over the period chosen, as large as the money it manages. Under it every fund as a line: its house, its size, its direct plan's
 * return over 1, 3 and 5 years with its benchmark's beside it, its riskometer. The filters act on both. A fund's own page has its plans, costs, returns against
 * the category and the stocks it holds. Facts only. */

/** Columns the table can add. */
const EXTRA = ["ahead", "house", "index", "nav", "plans"];
const NATURAL = (sort: string) => sort !== "name";      // figures highest first, names A to Z

export function FundsPage() {
  // rel219 (the owner, 24 Dec: "all category not working"): every category is said in the address (?sub=all); with nothing there the page opens on its first category
  const { view: f, set, reset, changed } = useViewState("funds", FUNDS_VIEW, { size: FUND_SIZES.map((o) => o.value), against: ["", "ahead", "behind"], years: YEARS.map((o) => o.value),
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

  const ask = useMemo(() => {
    const qs = new URLSearchParams();
    if (q) qs.set("q", q); else if (!all) qs.set("sub", f.sub);
    for (const k of ["house", "risk", "size"] as const) if (f[k]) qs.set(k, f[k]);
    if (f.against) { qs.set("against", f.against); qs.set("years", years); }
    if (f.sort !== "aum" || f.turn) { qs.set("sort", f.sort); if (f.turn) qs.set("desc", String(!NATURAL(f.sort))); }
    return qs.toString();
  }, [q, all, f, years]);
  const now = useRef(ask);
  now.current = ask;
  useEffect(() => {
    let live = true;
    setError(null);
    api<FundList>(`/invest/funds?${ask}`)
      .then((x) => { if (live) setData(x); })
      .catch((e) => { if (live) setError(e instanceof Error ? e.message : "The funds list couldn't be read."); });
    return () => { live = false; };
  }, [ask, tries]);
  /** The list's next page, as the reader nears the end of the lines drawn. */
  const more = () => {
    if (!data || busy) return;
    setBusy(true);
    api<FundList>(`/invest/funds?${ask}&offset=${data.rows.length}`)
      .then((x) => { if (now.current === ask) setData((d) => (d ? { ...d, rows: [...d.rows, ...x.rows.filter((r) => !d.rows.some((o) => o.id === r.id))] } : d)); })
      .catch(() => undefined).finally(() => setBusy(false));
  };

  const rate = homeRegion() === "US" ? data?.usd_inr?.rate ?? null : null;       // Release 227: dollars under each size for a US reader only
  const options = useMemo(() => [{ value: "all", label: "All categories" },
    ...(data?.subs ?? []).map((s) => ({ value: s.name, label: s.name, group: s.category })), ...(data?.subs.some((s) => s.name === f.sub) || all ? [] : [{ value: f.sub, label: f.sub }])], [data?.subs, f.sub, all]);
  const named = (xs: { name: string; funds: number }[] | undefined, v: string) => [{ value: "", label: "Any" }, ...(xs ?? []).map((x) => ({ value: x.name, label: `${x.name.replace(/ Mutual Fund$/, "")} (${x.funds})` })),
    ...(v && !xs?.some((x) => x.name === v) ? [{ value: v, label: v.replace(/ Mutual Fund$/, "") }] : [])];

  const rows = data?.rows ?? [];
  const scales = useMemo(() => Object.fromEntries(YEARS.map((y) => [y.value, barScale(rows, y.value)])), [data]); // eslint-disable-line react-hooks/exhaustive-deps
  const ret = (r: FundRow, y: string) => {
    const x = returnsOf(r, y);
    return <><Signed value={x.fund} fmt={(v) => pct(v, 1)} /><VsBar value={x.fund} against={x.index} {...scales[y]} />{x.index != null && <span className="k-sub-line">index {pct(x.index, 1)}</span>}</>;
  };
  const period = YEARS.find((y) => y.value === years)!.label;
  const allColumns: Column<FundRow>[] = [
    { key: "fund", sortable: true, header: "Fund", rowHeader: true, wrap: true, sortValue: (r) => r.name,
      cell: (r) => <><Link className="link" to={`/invest/funds/${r.id}`}><b>{r.name}</b></Link><span className="k-sub-line">{r.amc || "–"}{r.sub ? ` · ${r.sub}` : ""}</span></> },
    { key: "aum", sortable: true, header: "Size (AUM)", numeric: true, sortValue: (r) => r.aum_cr, csv: (r) => r.aum_cr, csvHeader: "AUM (₹ crore)",
      cell: (r) => (r.aum_cr == null ? "–" : <>{bigMoney(fromCrore(r.aum_cr), "INR")}{rate ? <span className="k-sub-line">{aboutUsdBig(fromCrore(r.aum_cr), rate)}</span> : null}</>) },
    { key: "r1", sortable: true, header: "1 year, direct plan", cardLabel: "1 year, direct", numeric: true, sortValue: (r) => r.r1y, csv: (r) => r.r1y, csvHeader: "1-year return, direct plan (%)",
      info: "The direct plan's return over the year, and the benchmark's (index) under it.", cell: (r) => ret(r, "1") },
    { key: "r3", sortable: true, header: "3 years, direct plan", cardLabel: "3 years, direct", numeric: true, sortValue: (r) => r.r3y, csv: (r) => r.r3y, csvHeader: "3-year return a year, direct plan (%)",
      info: "A year, compounded over three years: the direct plan's, and the benchmark's under it.", cell: (r) => ret(r, "3") },
    { key: "r5", sortable: true, header: "5 years, direct plan", cardLabel: "5 years, direct", numeric: true, sortValue: (r) => r.r5y, csv: (r) => r.r5y, csvHeader: "5-year return a year, direct plan (%)",
      info: "A year, compounded over five years: the direct plan's, and the benchmark's under it.", cell: (r) => ret(r, "5") },
    { key: "risk", header: "Riskometer", wrap: true, cell: (r) => r.risk || "–" },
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

  const what = all ? "" : `${f.sub.toLowerCase()} `;
  const gaps = useMemo(() => rows.flatMap((r) => { const g = aheadBy(r, years); return g == null ? [] : [{ r, g }]; }), [data, years]); // eslint-disable-line react-hooks/exhaustive-deps
  const lim = reach(gaps.map((x) => x.g));
  const items: SpreadItem[] = useMemo(() => gaps.map(({ r, g }) => {
    const x = returnsOf(r, years);
    return { id: r.id, at: g, size: Math.max(r.aum_cr ?? 0, 0.5), name: r.name, tone: g > 0 ? "up" : g < 0 ? "down" : "flat", short: fundShort(r.name, r.sub), href: `/invest/funds/${r.id}`,
      facts: [`${pct(x.fund, 1)}${years === "1" ? "" : " a year"}, its index ${pct(x.index, 1)}`, `${Math.abs(g).toFixed(1)} points${years === "1" ? "" : " a year"} ${g >= 0 ? "ahead" : "behind"}`,
        ...(r.aum_cr != null ? [`Manages ${bigMoney(fromCrore(r.aum_cr), "INR")}`] : []), ...(r.risk ? [`Riskometer: ${r.risk}`] : [])] };
  }), [gaps, years]);
  const tally = data?.against?.[years as "1" | "3" | "5"] ?? { ahead: gaps.filter((x) => x.g > 0).length, of: gaps.length };
  const without = data ? data.total - tally.of : 0;

  return (
    <div className="k-page funds-page">
      <PageHeader eyebrow={eyebrowOf("/invest/funds")} title="Mutual funds" asOf={data?.report ?? null} asOfLabel="Returns as of"
        lede="Every open-ended fund's size, and its return against its benchmark, from the industry body's fund performance table. Open a fund for its costs, its plans and the stocks it holds."
        info={<>Returns over a year are a year's rate, compounded, as AMFI's fund performance table gives them; the 1-year figure is the year's change. Figures are each fund's direct plan; the fund's page has the regular plan's too. {data?.disclaimer}</>}
        infoLabel="What the figures are" />

      <FilterBar changed={changed} onReset={() => { setTyped(""); reset(); }} count={data ? `${data.total.toLocaleString("en-IN")} fund${data.total === 1 ? "" : "s"}` : "Counting…"}>
        <Find label="Fund or fund house" placeholder="Like Parag Parikh, small cap" value={typed} onChange={setTyped} />
        <Pick label="Category" value={q ? "all" : f.sub} fallback={FUNDS_VIEW.sub} onChange={(v) => { setTyped(""); set({ sub: v, q: "", house: "", risk: "" }); }} options={options} />
        <Pick label="Fund house" value={f.house} fallback="" onChange={(v) => set({ house: v })} options={named(data?.houses, f.house)} />
        <Pick label="Riskometer" value={f.risk} fallback="" onChange={(v) => set({ risk: v })} options={named(data?.risks, f.risk)} />
        <Pick label="Fund size" value={f.size} fallback="" onChange={(v) => set({ size: v })} options={FUND_SIZES} />
        <Pick label="Against its index" value={f.against} fallback="" onChange={(v) => set({ against: v })} options={[{ value: "", label: "Any" }, { value: "ahead", label: `Ahead, ${period}` }, { value: "behind", label: `Behind, ${period}` }]} />
      </FilterBar>

      {!data && !error ? <Card className="viz-card"><PictureWait high={phone ? 480 : 420} label="Reading the funds list" /></Card>
        : !data ? <ErrorState title="The funds list couldn't be read" action={{ label: "Try again", onClick: () => setTries((n) => n + 1) }}>{error}</ErrorState> : (
          <>
          {rows.length > 0 && (
            <Card className="viz-card" label="Every fund against its own index" testId="funds-picture">
              <div className="viz-part">
                <div className="viz-headline">
                  <h2>{tally.of ? `${tally.ahead.toLocaleString("en-IN")} of ${tally.of.toLocaleString("en-IN")} ${q ? "" : what}funds ${tally.ahead === 1 ? "is" : "are"} ahead of their index` : `No ${q ? "" : what}fund has a figure over ${period}`}</h2>
                  <ViewControls><Pick label="Over" value={years} fallback="5" onChange={(v) => set({ years: v, ...(f.sort.startsWith("d") ? { sort: `d${v}` } : {}) })} options={YEARS} /></ViewControls>
                </div>
                <p className="k-note">{years === "1" ? "Returns over 1 year" : `Returns a year over ${period}`}, direct plans. A fund right of the line did better than the index it measures itself against. A bigger circle manages more money.
                  {without > 0 && ` The other ${without.toLocaleString("en-IN")} ${without === 1 ? "has" : "have"} no ${period.replace(/s$/, "").replace(" ", "-")} figure, so ${without === 1 ? "it is" : "they are"} in the table only.`}
                  {rows.length < data.total && ` Drawn: the first ${rows.length.toLocaleString("en-IN")} of ${data.total.toLocaleString("en-IN")}, in the table's order.`}</p>
                <Spread items={items} min={-lim} max={lim} ticks={gapTicks(lim, years, phone)} mark={{ at: 0 }} height={phone ? 260 : 230} big={phone ? 34 : 46} small={3}
                  label={`${items.length} funds by how far each stands from its own index over ${period}. The table below lists every one.`} />
                <Key items={[{ tone: "up", text: "Ahead of its index" }, { tone: "down", text: "Behind it" }]} />
              </div>
            </Card>)}
          <Card>
            <CardHead title={q ? `Funds matching “${q}”` : all ? `Every fund${f.sort === "aum" && !f.turn ? ", largest first" : ""}` : `${f.sub} funds${f.sort === "aum" && !f.turn ? ", largest first" : ""}`}
              info="Largest by assets under management on the day of the table. Tap a column's name to order the whole list by it."
              actions={<div className="viz-table-tools"><Pick label="Sort by" value={f.sort} fallback="aum" onChange={(v) => set({ sort: v, turn: "" })} options={FUND_SORTS} />
                <ColumnPick all={allColumns} value={f.cols} extra={EXTRA} onChange={(v) => set({ cols: v })} /></div>} />
            <p className="k-note">Returns are the direct plan's; a regular plan returns less by about its distributor's commission, and each fund's page has both. The mark on each bar is the fund's own index over the same time: green is ahead of it, red behind. {data.nav_read ? `NAVs read ${fmtDate(data.nav_read)}. ` : ""}Fund sizes are each fund's assets on the table's day, in rupees{rate ? " with the dollar figure at today's rate" : ""}.</p>
            {data.reading && !rows.length ? <Skeleton label="The fund lists are being read for the first time" lines={3} /> : (
              <DataTable csv={{ name: "Mutual funds", rows }} label="Mutual funds" rows={rows} rowKey={(r) => r.id} stack sort={{ key: sorted, desc: NATURAL(f.sort) !== !!f.turn, onSort }}
                more={rows.length < data.total ? { total: data.total, load: more, busy, noun: "funds" } : undefined}
                empty={q ? "No fund matches those words." : changed ? "No fund matches these filters." : "No fund in this category yet."} rowAttrs={(r) => ({ "data-fund": r.id })} columns={columns} />
            )}
          </Card>
          </>
        )}
    </div>
  );
}

export default FundsPage;
