import { useMemo } from "react";
import { Link } from "react-router-dom";
import { useApp } from "../../lib/app";
import { pct } from "../../lib/format";
import type { Region } from "../../lib/research";
import { themeReady, themeSnap } from "../../lib/savedSnap";
import type { SectorAI } from "../../lib/research";
import type { Dive, Prices } from "../../lib/theme";
import { isReturn, PLACES, SIZES, type Place } from "../../lib/themeCard";
import { amount, filerName } from "../../lib/themeFormat";
import { isLate, mostYear, openPlace, PART_CAPS, PART_COLOURS, PART_GROUPS, PART_MARGINS, PART_RESULTS, PART_YEARS, PARTS_FILTERS, PARTS_VIEW, partLanes, partRows, partsLeft, toneOf, valueOf, viewWords, type PartRow } from "../../lib/themeParts";
import { TYPED, useViewState } from "../../lib/viewState";
import { moveScale } from "../../lib/viz";
import { Card, DataTable, EmptyState, Signed, usePhone, type Column } from "../kit";
import { SaveButton } from "../SavedSearches";
import { Behind, BehindPart, ColumnPick, FilterBar, filterChips, FindBox, holdsOf, HowMade, Key, Pick, shownColumns, Spread, swarmHint, ViewControls, type SpreadItem } from "../viz";
import { CAP, SAY, TICK } from "./says";
import "./parts.css";

/* The theme "part by part" (web246, the owner's pick 46): under the theme's card, every company the theme counts as a circle in its part's row, with the filters that act
 * on the picture and on its table, and the view saved with the theme. What the page had below its card stays below this. */

const EXTRA = ["growth", "debt", "pb", "ev", "high", "m1", "m3", "y3", "year"];
const vals = (xs: readonly { value: string }[]) => xs.map((x) => x.value), any = (xs: { value: string; label: string }[]) => [{ value: "", label: "Any" }, ...xs];

export function PartByPart({ r, dive, prices, region, theme }: { r: SectorAI; dive: Dive; prices: Prices | null; region: Region; theme: string }) {
  const phone = usePhone(), { me } = useApp();
  const caps = PART_CAPS[region], unit = region === "US" ? "$ million" : "₹ cr", names = useMemo(() => dive.layers.map((l) => l.layer), [dive]);
  const { view: v, set, reset } = useViewState("theme-parts", PARTS_VIEW, { ppart: ["", ...names], pcap: ["", ...vals(caps), TYPED], pmargin: ["", ...vals(PART_MARGINS), TYPED], pyear: ["", ...vals(PART_YEARS), TYPED], pres: ["", ...vals(PART_RESULTS)],
    pby: ["", ...vals(PLACES)], psize: vals(SIZES), pcolour: vals(PART_COLOURS), pgroup: vals(PART_GROUPS) }, ["pfind", "ppart"]);
  const all = useMemo(() => partRows(dive, prices), [dive, prices]), first = openPlace(all), by = (v.pby || first) as Place, place = PLACES.find((p) => p.value === by)!;
  const rows = useMemo(() => partsLeft(all, v, region).sort((a, b) => (b.revenue ?? 0) - (a.revenue ?? 0)), [all, v, region]);
  const lanes = useMemo(() => partLanes(dive, rows, by, v.pgroup), [dive, rows, by, v.pgroup]);
  const index = prices?.benchmark === "SPY" ? "S&P 500" : prices?.benchmark || "index", year = mostYear(all);
  const items: SpreadItem[] = useMemo(() => lanes.flatMap((l) => l.rows.flatMap((c): SpreadItem[] => {
    const at = valueOf(c, by), size = v.psize === "same" ? 1 : v.psize === "revenue" ? c.revenue : c.cap, y = c.ret?.["1Y"];
    return at == null || !size || size <= 0 ? [] : [{ id: c.symbol, at, size, name: filerName(c.name), short: c.symbol, tag: c.symbol, row: l.id, tone: toneOf(c, v.pcolour), href: `/research/${region}/${encodeURIComponent(c.symbol)}`,
      facts: [`${place.label}: ${SAY[by](at)}`, ...(c.revenue ? [`Revenue ${amount(c.revenue, region)}`] : []), ...(c.cap ? [`Worth ${amount(c.cap, region)}`] : []), ...(y != null && by !== "1Y" ? [`${pct(y)} in a year`] : [])] }];
  })), [lanes, by, v.psize, v.pcolour, region]); // eslint-disable-line react-hooks/exhaustive-deps
  const scale = useMemo(() => moveScale(items.map((d) => d.at), { cap: CAP[by] ?? 150 }), [items, by]);
  if (all.length < 3) return null;

  const off = (k: (typeof PARTS_FILTERS)[number]) => () => set({ [k]: "" }), clear = () => reset([...PARTS_FILTERS]);
  const parts = [{ value: "", label: `All ${names.length}` }, ...names.map((n) => ({ value: n, label: n }))];
  const chips = filterChips([{ label: "Part", value: v.ppart, onRemove: off("ppart") }, { label: "Company size", value: v.pcap, options: caps, unit, onRemove: off("pcap") }, { label: "EBITDA margin", value: v.pmargin, options: PART_MARGINS, unit: "%", onRemove: off("pmargin") },
    { label: "1-year price", value: v.pyear, options: PART_YEARS, unit: "%", onRemove: off("pyear") }, { label: "Results", value: v.pres, options: PART_RESULTS, onRemove: off("pres") }, { label: "Find", value: v.pfind, onRemove: off("pfind") }]);
  const words = viewWords(v), missing = rows.length - items.length;
  const tick = scale.ticks.map((t, i) => ({ at: t, keep: t === 0, text: `${TICK[by](t)}${i === scale.ticks.length - 1 && scale.over ? " or more" : i === 0 && scale.under ? " or less" : ""}` }));
  const times = (x: number) => `${x.toFixed(1)}x`;
  const num = (x: number | null | undefined, say: (n: number) => string) => (x == null ? "–" : say(x));
  const co = (key: string, header: string, get: (c: PartRow) => number | null | undefined, cell: Column<PartRow>["cell"], more: Partial<Column<PartRow>> = {}): Column<PartRow> => ({ key, header, numeric: true, sortable: true, cell, sortValue: (c) => get(c) ?? null, csv: (c) => get(c) ?? null, ...more });
  const move = (key: string, header: string, p: "1M" | "3M" | "1Y" | "3Y", brief = false) => co(key, header, (c) => c.ret?.[p], (c) => <Signed value={c.ret?.[p] ?? null} fmt={(x) => pct(x, 1)} />, { csvHeader: `${header} price change (%)`, brief });
  const columns: Column<PartRow>[] = [
    { key: "name", header: "Company", rowHeader: true, wrap: true, sortable: true, sortValue: (c) => filerName(c.name), csv: (c) => filerName(c.name), cell: (c) => <Link className="link" to={`/research/${region}/${encodeURIComponent(c.symbol)}`}><b>{filerName(c.name)}</b></Link> },
    { key: "sym", header: "Symbol", csvOnly: true, cell: (c) => c.symbol, csv: (c) => c.symbol },
    { key: "part", header: "Part", line: true, wrap: true, sortable: true, sortValue: (c) => c.part, cell: (c) => c.part },
    co("rev", "Revenue", (c) => c.revenue, (c) => num(c.revenue, (x) => amount(x, region)), { csvHeader: `Revenue (${unit})`, brief: true }),
    co("ebitda", "EBITDA margin", (c) => valueOf(c, "margin"), (c) => (c.nm?.includes("ebitda") ? "n.m." : num(c.ebitda, (x) => `${x.toFixed(c.ebitda_dp ?? 1)}%`)), { csvHeader: "EBITDA margin (%)" }),
    co("net", "Net margin", (c) => (c.nm?.includes("net") ? null : c.net), (c) => (c.nm?.includes("net") ? "n.m." : num(c.net, (x) => `${x.toFixed(1)}%`)), { csvHeader: "Net margin (%)" }),
    co("roce", "ROCE", (c) => c.roce, (c) => num(c.roce, (x) => `${x.toFixed(1)}%`), { csvHeader: "ROCE (%)" }),
    co("pe", "P/E", (c) => c.pe, (c) => num(c.pe, times)),
    co("cap", "Market value", (c) => c.cap, (c) => num(c.cap, (x) => amount(x, region)), { line: true, csvHeader: `Market value (${unit})` }),
    move("y1", "1 year", "1Y", true),
    co("growth", "Revenue growth", (c) => c.sales_1y, (c) => <Signed value={c.sales_1y} fmt={(x) => pct(x, 1)} />, { csvHeader: "Revenue growth (%)" }),
    co("debt", "Debt to equity", (c) => c.debt_equity, (c) => num(c.debt_equity, SAY.debt)),
    co("pb", "P/B", (c) => c.pb, (c) => num(c.pb, times)),
    co("ev", "EV/EBITDA", (c) => c.ev_ebitda, (c) => num(c.ev_ebitda, times)),
    co("high", "Under its 1-year high", (c) => c.from_high, (c) => num(c.from_high, SAY.high), { csvHeader: "From its 1-year high (%)" }),
    move("m1", "1 month", "1M"), move("m3", "3 months", "3M"), move("y3", "3 years", "3Y"),
    { key: "year", header: "Figures for", sortable: true, cell: (c) => (c.year ? `Year to ${c.year}` : "–"), sortValue: (c) => c.year, csv: (c) => c.year },
  ];
  const shown = shownColumns(columns, v.pcols, EXTRA), listName = chips.length ? "The companies these filters leave" : "Every company, with its figures";
  const file = (me?.plan_info.features as Record<string, boolean> | undefined)?.theme_workbook !== false;       // the theme's company list as a file is the plan's (the card above says so)
  const key = v.pcolour === "index" ? [`Beat the ${index} over a year`, "Trailed it", "No price a year back"] : v.pcolour === "growth" ? ["Revenue grew", "Revenue fell", "No figure"] : v.pcolour === "above200" ? ["Above its 200-day average", "Below it", "No figure"] : ["A profit", "A loss", "No figure"];
  const tones = (["up", "down", "sand"] as const).map((tone, i) => ({ tone, text: key[i] })).filter((k) => items.some((d) => d.tone === k.tone));

  return (
    <section className="theme-parts" id="theme-parts" aria-labelledby="theme-parts-h" data-testid="theme-parts">
      <div className="theme-parts-head"><h2 id="theme-parts-h">{r.sector}, part by part</h2>
        <p className="k-small k-muted">{chips.length ? `${rows.length} of ${all.length}` : all.length} companies{year ? `, figures for the year to ${year}` : ""}</p></div>
      <FilterBar label="Filter the companies" onReset={clear} chips={chips}
        end={words ? <SaveButton kind="theme" label="Save this view" name={`${r.sector || theme}, my view`} params={{ q: theme, region, view: words }} snap={() => (themeReady(r) ? themeSnap(r) : null)} /> : undefined}>
        <Pick label="Part" value={v.ppart} fallback="" onChange={(ppart) => set({ ppart })} options={parts} />
        <Pick label="Company size" value={v.pcap} fallback="" onChange={(pcap) => set({ pcap })} options={any(caps)} custom={{ kind: "range", unit, ...holdsOf(all.map((c) => c.cap)) }} />
        <Pick label="EBITDA margin" value={v.pmargin} fallback="" onChange={(pmargin) => set({ pmargin })} options={any(PART_MARGINS)} custom={{ kind: "range", unit: "%", ...holdsOf(all.map((c) => valueOf(c, "margin"))) }} />
        <Pick label="1-year price" value={v.pyear} fallback="" onChange={(pyear) => set({ pyear })} options={any(PART_YEARS)} custom={{ kind: "range", unit: "%", ...holdsOf(all.map((c) => c.ret?.["1Y"])) }} />
        <Pick label="Results" value={v.pres} fallback="" onChange={(pres) => set({ pres })} options={any(PART_RESULTS)} />
        <FindBox label="Find a company" value={v.pfind} onChange={(pfind) => set({ pfind })} />
      </FilterBar>
      <Card className="viz-card" label="Every company in its part" testId="theme-parts-picture">
        <div className="viz-part">
          <div className="viz-headline"><h3>Each company by its {isReturn(by) ? `price change, ${place.label.replace("Return, ", "")}` : /^[A-Z]{2}|^P\//.test(place.label) ? place.label : place.label.toLowerCase()}</h3>
            <ViewControls label="How the companies are drawn">
              <Pick label="Place by" value={by} fallback={first} options={PLACES} onChange={(x) => set({ pby: x === first ? "" : x })} />
              <Pick label="Size by" value={v.psize} fallback="cap" options={SIZES} onChange={(psize) => set({ psize })} />
              <Pick label="Colour by" value={v.pcolour} fallback="index" options={PART_COLOURS} onChange={(pcolour) => set({ pcolour })} />
              <Pick label="Group by" value={v.pgroup} fallback="part" options={PART_GROUPS} onChange={(pgroup) => set({ pgroup })} />
            </ViewControls></div>
          {!rows.length ? <EmptyState title="No company matches these filters" action={{ label: "Clear filters", onClick: clear }}>Try a wider range, or another word.</EmptyState> : <>
            <Spread testId="theme-parts-spread" items={items} min={scale.min} max={scale.max} ticks={tick} gutter={236} big={phone ? 26 : 30} small={3.4}
              rows={lanes.map((l) => ({ id: l.id, name: l.name, mid: l.mid, note: `${l.rows.length} ${l.rows.length === 1 ? "company" : "companies"}${l.revenue > 0 ? `, ${amount(l.revenue, region)}` : ""}`, height: l.drawn > 40 ? 150 : l.drawn > 14 ? 108 : l.drawn > 5 ? 84 : 66 }))}
              label={`${items.length} companies by ${place.label}, ${v.pgroup === "part" ? "a row for each part" : v.pgroup === "cap" ? "a row for each size" : "in one row"}. The table below has every one.`} />
            <Key items={tones}>{lanes.some((l) => l.mid != null) ? "White line: the middle company of its row. " : ""}{v.psize === "same" ? "" : v.psize === "revenue" ? "A bigger circle sells more. " : "A bigger circle is worth more. "}{swarmHint()}</Key>
            {missing > 0 && <p className="k-note" data-testid="theme-parts-missing">{missing} of {rows.length} {missing === 1 ? "isn't" : "aren't"} drawn: no {isReturn(by) ? "price that far back" : place.label.replace(/^(?![A-Z]{2}|P\/)./, (x) => x.toLowerCase())}{v.psize === "same" ? "" : v.psize === "revenue" ? " or revenue" : " or market value"}. {missing === 1 ? "It is" : "They are"} in the table.</p>}
          </>}
        </div>
      </Card>
      <Behind page="theme" rows={[
        rows.length > 0 && { id: "theme-companies", testId: "theme-companies", name: listName, count: rows.length, what: "part, revenue, margins, ROCE, P/E, market value, 1 year", csv: file ? { name: `theme ${theme} ${region} companies in this view`, label: "The theme's companies in this view", columns: shown, rows } : null,
          body: () => (<BehindPart label={listName} tools={<ColumnPick all={columns} value={v.pcols} extra={EXTRA} onChange={(pcols) => set({ pcols })} />}>
            <DataTable label="The theme's companies and their figures" rows={rows} rowKey={(c) => c.symbol} stack tap empty="No company matches these filters." columns={shown} /></BehindPart>) },
        { id: "theme-parts-made", name: "How these figures are made", what: "which companies are counted, the year, and what the colours hold them against", body: () => (<HowMade>
          <p className="k-note">Every company the theme counts is drawn once, in the part most of its business is in. Margins, growth, ROCE and debt are from its latest full year filed{year ? `, for most the year to ${year}` : ""}{all.some((c) => c.year !== year) ? "; the Figures for column has each one's own" : ""}. Market value and P/E are at the last close.</p>
          <p className="k-note">The year's price change is held against the {index}. "The latest year only" leaves out a company whose last filed year is a year or more behind the newest here{all.some((c) => isLate(c.year, null)) ? ", or that has no year" : ""}.</p>
          <p className="k-note">The middle company is the one with as many above it as below, shown for a row of three companies or more.</p></HowMade>) }]} />
    </section>
  );
}
