import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { ApiError } from "../../lib/api";
import { useApp } from "../../lib/app";
import { inrCompact } from "../../lib/format";
import { BAN, banned, BUILDUPS, COLOURS, DID, FUT_ALLOWED, FUT_FILTERS, FUT_VIEW, futLine, futName, futParams, futSnap, inMonth, keptFut, keysOf, LATER, LIMIT, LOGS, measureOf, MEASURES, monthsOf, MOVED, ROW, SIZES, tally, toneOf, YEARLY, type Measure } from "../../lib/futView";
import { useSaved } from "../../lib/saved";
import { dayShort, dayText, desksApi, plainPct, sharesShort, signedPct, statusText, type Buildup, type FutDetail, type FutRow, type FutTable } from "../../lib/stockDesks";
import { useViewState } from "../../lib/viewState";
import { ChartEmpty, LineChart } from "../../components/Charts";
import { AlertButton } from "../../components/AlertForm";
import { SavedList, SaveButton } from "../../components/SavedSearches";
import { POSITIONING_VIEWS, RouteSeg } from "../../components/RouteSeg";
import { Behind, BehindPart, CalmHead, ColumnPick, FigureStrip, filterChips, FilterBar, FindBox, holdsOf, HowMade, Pick, PictureWait, Scatter, shownColumns, ViewControls, type Axis, type Dot } from "../../components/viz";
import { Card, CardHead, DataTable, EmptyState, ErrorState, FactTable, RangeChips, Signed, Skeleton, usePhone, useRange, type Column } from "../../components/kit";
import "./trade.css";
import "./positioning.css";

/* /trade/positioning/stocks: the stock futures desk, a view of Positioning. One row per F&O stock from the exchange's
 * evening files, drawn by its price and open-interest change (web249, page 67): the buildup words for them, OI by expiry, the share in later
 * expiries (rollover), the futures' basis (annualised) and MWPL use. Sorted and filtered by the reader; nothing is
 * ranked. Today on every plan; each stock's stored history and the MWPL alert on Basic. Facts, not advice. Built from the kit. */

/** The two Positioning views: the index view and the stock futures desk, as one switch on each page. */
export function PosTabs() {
  return <RouteSeg label="Positioning view" views={POSITIONING_VIEWS} />;
}

/** A stock's open interest in contracts (lots), as the participant table and the option chain count them (DC-009: shares
 * with the lot beside them); null without a lot. */
export const oiLots = (r: Pick<FutRow, "oi" | "lot">) => (r.oi != null && r.lot ? Math.round(r.oi / r.lot) : null);

/** The days to the near expiry, once for the table when every row shares them, else null (each row then says its own). */
export function commonDays(rows: Pick<FutRow, "td" | "e">[]): { td: number; e: string | null } | null {
  const tds = new Set(rows.map((r) => r.td));
  return rows.length && tds.size === 1 && rows[0].td != null ? { td: rows[0].td, e: rows[0].e } : null;
}

const BUILD_WORD: Record<Buildup, string> = { LB: "Long buildup", SB: "Short buildup", SC: "Short covering", LU: "Long unwinding" };
const banText = (r: FutRow) => (r.ban_now && !r.ban_next ? "In the ban today" : r.ban_next ? "From the next day" : "No");

function Mwpl({ r, ban, watch }: { r: FutRow; ban: number; watch: number }) {
  if (r.m == null) return <span className="k-muted">–</span>;
  return (
    <span className="sf-mwpl" data-at={r.m >= ban ? "ban" : r.m >= watch ? "near" : undefined}>
      <svg className="sf-meter" viewBox="0 0 100 8" preserveAspectRatio="none" aria-hidden="true">
        <rect className="bg" width="100" height="8" rx="4" /><rect className="fg" width={Math.min(100, r.m)} height="8" rx="4" />
      </svg>
      <span>{plainPct(r.m)}</span>
      {banned(r) && <span className="sf-ban" title="No new F&O positions until open interest is back under 80% of the limit">F&amp;O ban</span>}
    </span>
  );
}

function Detail({ symbol, t, onClose }: { symbol: string; t: FutTable; onClose: () => void }) {
  const [d, setD] = useState<FutDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    let live = true;
    setError(null);
    // everything stored (about a year of days): the range is cut here, by the app's one range control (O4)
    desksApi.future(symbol, "1y").then((x) => live && setD(x)).catch((e) => live && setError(e instanceof ApiError ? e.message : "That stock couldn't be read."));
    return () => { live = false; };
  }, [symbol]);
  const r = d?.row;
  const everyDay = useMemo(() => (d?.history ?? []).map((p) => p.day.slice(0, 10)), [d]);
  const rng = useRange("stock-futures", everyDay, "6m");
  const h = (d?.history ?? []).slice(rng.from);
  const labels = h.map((p) => dayText(p.day)), times = h.map((p) => p.day);
  return (
    <Card id="sf-detail" label={`${symbol} futures`}>
      <CardHead title={`${symbol} futures`} actions={<>
        {d?.full && <AlertButton region="IN" symbol={symbol} condition="mwpl" label="Alert on MWPL use" />}
        <button type="button" className="btn quiet sm" onClick={onClose}>Close</button>
      </>} />
      {error ? <ErrorState title="That stock couldn't be read" action={{ label: "Close", onClick: onClose }}>{error}</ErrorState> : !r ? <Skeleton label={`Reading ${symbol}`} /> : (
        <>
          <p className="k-small">
            On {dayText(r.as_of)} the near futures closed at ₹{r.px?.toLocaleString("en-IN")} (<Signed value={r.pc}>{signedPct(r.pc)}</Signed>) and open interest
            {r.oc == null ? " was unchanged" : <> {r.oc >= 0 ? "rose" : "fell"} <Signed value={r.oc}>{Math.abs(r.oc).toFixed(2)}%</Signed></>}
            {r.b ? `: ${t.labels[r.b].toLowerCase()}${r.streak && r.streak > 1 ? `, ${r.streak} days in a row` : ""}` : ""}.
          </p>
          <FactTable label={`${symbol} figures`} itemHead="Figure" figureHead="Now" noteHead="What it is" rows={[
            { id: "oi", k: "Open interest", v: sharesShort(r.oi), n: `near ${sharesShort(r.n)} · next ${sharesShort(r.x)} · far ${sharesShort(r.f)}` },
            { id: "roll", k: "In later expiries", v: plainPct(r.r), n: `${r.td} trading day${r.td === 1 ? "" : "s"} to ${dayText(r.e)}` },
            { id: "basis", k: "Basis", v: signedPct(r.bp), n: `${signedPct(r.ba)} a year · share ₹${r.s?.toLocaleString("en-IN")}` },
            { id: "mwpl", k: "MWPL use", v: plainPct(r.m), n: r.ban_next ? "No fresh positions the next day" : `ban from ${t.ban_at}%` },
          ]} />
          {!d.full ? (
            <div className="k-stack" data-testid="sf-locked">
              <p className="k-small k-muted">Each day's open interest, buildup, rollover, basis and MWPL use for {symbol}, and an alert when MWPL use crosses 80%, are on the {d.plan_needed} plan.</p>
              <Link to="/plans" className="btn sm k-btn-end">See the {d.plan_needed} plan</Link>
            </div>
          ) : (
            <div className="k-stack">
              <RangeChips chart="stock-futures" times={everyDay} options={rng.options} value={rng.value} onChange={rng.pick} label="History range" />
              {h.length < 2 ? <ChartEmpty height={180}>Not enough days yet to draw.</ChartEmpty> : (
                <div className="k-two">
                  <div className="k-stack">
                    <h3 className="k-sub">Open interest (shares)</h3>
                    <LineChart lines={[{ values: h.map((p) => p.oi), color: "var(--pos-call)", width: 2, label: "Open interest" }]} labels={labels} times={times}
                      sync="sf" ranges={false} format={(v) => sharesShort(v)} axisFormat={(v) => sharesShort(v)} height={180} ariaLabel={`${symbol} futures open interest by day`} />
                  </div>
                  <div className="k-stack">
                    <h3 className="k-sub">MWPL use (%)</h3>
                    <LineChart lines={[{ values: h.map((p) => p.m), color: "var(--pos-put)", width: 2, label: "MWPL use" }]} labels={labels} times={times}
                      sync="sf" ranges={false} format={(v) => `${v.toFixed(1)}%`} height={180} levels={[{ v: t.ban_at, color: "var(--muted)", label: `${t.ban_at}%` }]}
                      ariaLabel={`${symbol} MWPL use by day`} />
                  </div>
                  <div className="k-stack">
                    <h3 className="k-sub">Basis, annualised (%)</h3>
                    <LineChart lines={[{ values: h.map((p) => p.ba), color: "var(--pos-call)", width: 2, label: "Basis a year" }]} labels={labels} times={times}
                      sync="sf" ranges={false} format={(v) => signedPct(v)} baseline={0} height={180} ariaLabel={`${symbol} annualised basis by day`} />
                  </div>
                  <div className="k-stack">
                    <h3 className="k-sub">Open interest in later expiries (%)</h3>
                    <LineChart lines={[{ values: h.map((p) => p.r), color: "var(--pos-put)", width: 2, label: "Later expiries" }]} labels={labels} times={times}
                      sync="sf" ranges={false} format={(v) => `${v.toFixed(1)}%`} height={180} ariaLabel={`${symbol} share of open interest in later expiries by day`} />
                  </div>
                </div>
              )}
              {h.length > 0 && (
                <div className="sf-days" aria-label={`${symbol}'s buildup by day`}>
                  {h.slice(-20).map((p) => <span key={p.day} className="sf-day" data-buildup={p.b ?? ""} title={`${dayText(p.day)}: ${p.b ? t.labels[p.b] : "no change"}`}>{dayShort(p.day)}<b>{p.b ?? "–"}</b></span>)}
                </div>
              )}
            </div>
          )}
        </>
      )}
    </Card>
  );
}

const AXIS: Record<Measure, Axis> = {
  pc: { label: "price change", fmt: (v) => signedPct(v, v % 1 ? 1 : 0), zero: true }, oc: { label: "open interest change", fmt: (v) => signedPct(v, v % 1 ? 1 : 0), zero: true }, m: { label: "limit used", fmt: (v) => plainPct(v, 0) },
  r: { label: "open interest in later months", fmt: (v) => plainPct(v, 0) }, bp: { label: "futures over the share price", fmt: (v) => signedPct(v, 1), zero: true }, ba: { label: "futures over the share price, a year", fmt: (v) => signedPct(v, 0), zero: true },
  streak: { label: "days in a row", fmt: (v) => String(v) }, value: { label: "value of open interest", fmt: (v) => inrCompact(v), log: true }, vol: { label: "contracts traded", fmt: (v) => sharesShort(v), log: true } };
const CORNERS: [string, string, string, string] = ["Sold and added to", "Bought and added to", "Sold off", "Bought back"];
const EXTRA = ["shares", "value", "vol", "lot", "spot", "limit", "ban", "sector", "near", "next", "far", "expiry"];

export function StockFuturesPage() {
  const [params, setParams] = useSearchParams(), phone = usePhone(), { me } = useApp();
  const { view: f, set, reset } = useViewState("stock-futures", FUT_VIEW, FUT_ALLOWED, ["s", "q"]);
  const pick = f.s.toUpperCase();
  const [t, setT] = useState<FutTable | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [again, setAgain] = useState(0);
  const saved = useSaved("futures", !!me);
  useEffect(() => {
    setError(null);
    desksApi.futures().then(setT).catch((e) => setError(e instanceof ApiError ? e.message : "The stock futures couldn't be read."));
  }, [again]);
  const all = useMemo(() => inMonth(t?.rows ?? [], f.month), [t, f.month]), rows = useMemo(() => keptFut(all, f), [all, f]);
  const open = (s: string | null) => { const p = new URLSearchParams(params); if (s) p.set("s", s); else p.delete("s"); setParams(p); if (s) window.scrollTo({ top: 0 }); };
  const href = (s: string) => { const p = new URLSearchParams(params); p.set("s", s); return `/trade/positioning/stocks?${p}`; };
  // the days to expiry once, under the picture, when every stock shares them (DC-009: "2d to expiry" on all 213 rows)
  const same = commonDays(t?.rows ?? []), counts = tally(rows), near = (r: FutRow) => (t ? (r.m ?? 0) >= t.watch_at : false);
  const months = useMemo(() => monthsOf(t?.rows ?? [], dayShort), [t]), sectors = useMemo(() => [...new Set((t?.rows ?? []).map((r) => r.sector).filter((x): x is string => !!x))].sort(), [t]);
  const sectorOptions = [{ value: "", label: "Any" }, ...sectors.map((x) => ({ value: x, label: x }))], builds = [{ value: "", label: t ? `All ${all.length}` : "All" }, ...BUILDUPS.map((b) => ({ value: b as string, label: t ? `${t.labels[b]} (${all.filter((r) => r.b === b).length})` : BUILD_WORD[b] }))];
  const off = (k: (typeof FUT_FILTERS)[number]) => () => set({ [k]: "" }), clear = () => reset([...FUT_FILTERS]);
  const chips = filterChips([{ label: "Buildup", value: f.b, options: BUILDUPS.map((b) => ({ value: b, label: BUILD_WORD[b] })), onRemove: off("b") }, { label: "Limit used", value: f.m, options: LIMIT, unit: "%", onRemove: off("m") }, { label: "Sector", value: f.sector, onRemove: off("sector") },
    { label: "Expiry", value: f.month, options: months, onRemove: off("month") }, { label: "Ban", value: f.ban, options: BAN, onRemove: off("ban") }, { label: "Find", value: f.q, onRemove: off("q") }, { label: "Price change", value: f.pc, options: MOVED, unit: "%", onRemove: off("pc") },
    { label: "Open interest change", value: f.oc, options: MOVED, unit: "%", onRemove: off("oc") }, { label: "Later months", value: f.r, options: LATER, unit: "%", onRemove: off("r") }, { label: "Over spot, a year", value: f.ba, options: YEARLY, unit: "%", onRemove: off("ba") }, { label: "Days in a row", value: f.days, options: ROW, unit: "days", onRemove: off("days") }]);

  const across = f.across as Measure, up = f.up as Measure, facts = useCallback((r: FutRow) => [{ k: "Price", v: signedPct(r.pc) }, { k: "Open interest", v: signedPct(r.oc) }, { k: "Limit used", v: plainPct(r.m) }, { k: "Buildup", v: r.b && t ? t.labels[r.b] : "No change" }], [t]);
  const dots = useMemo((): Dot[] => (t ? rows : []).flatMap((r) => {
    const x = measureOf(r, across), y = measureOf(r, up);
    if (x == null || y == null || (LOGS.includes(across) && x <= 0) || (LOGS.includes(up) && y <= 0)) return [];
    const own = [...new Set([across, up, f.size as Measure])].filter((k) => k && !["pc", "oc", "m"].includes(k)).map((k) => ({ k: MEASURES.find((q) => q.value === k)!.label, v: measureOf(r, k) == null ? "–" : AXIS[k].fmt(measureOf(r, k)!) }));
    return [{ id: r.symbol, name: r.symbol, x, y, size: f.size ? measureOf(r, f.size) ?? 0 : undefined, tone: toneOf(r, f.colour, t!.ban_at, t!.watch_at), strong: r.symbol === pick, href: href(r.symbol), facts: [...facts(r), ...own] }];
  }), [t, rows, across, up, f.size, f.colour, pick, params]);   // eslint-disable-line react-hooks/exhaustive-deps

  const lots = (r: FutRow) => (oiLots(r) != null ? `${oiLots(r)!.toLocaleString("en-IN")} lots` : sharesShort(r.oi));
  const some = f.month && f.month !== "week" ? `${months.find((m) => m.value === f.month)!.label.replace(/, near$/, "")} only. ` : "";
  const cols: Column<FutRow>[] = t ? [
    { key: "stock", header: "Stock", rowHeader: true, sortValue: (r) => r.symbol, csv: (r) => r.symbol, cell: (r) => <a className="link" href={href(r.symbol)} onClick={(e) => { e.preventDefault(); open(r.symbol); }}><b>{r.symbol}</b></a> },
    { key: "b", header: "Buildup", line: true, info: BUILDUPS.map((b) => `${t.labels[b]}: ${t.about[b]}`).join(" "), sortValue: (r) => (r.b ? t.labels[r.b] : null), csv: (r) => (r.b ? t.labels[r.b] : "No change"), cell: (r) => (r.b ? <span className="sf-buildup" data-buildup={r.b}><i className={`sf-dot ${toneOf(r, "", 0, 0)}`} aria-hidden="true" />{t.labels[r.b]}</span> : <span className="k-muted">No change</span>) },
    { key: "px", header: "Futures", numeric: true, brief: true, sortValue: (r) => r.px, csv: (r) => r.px, csvHeader: "Futures price (₹)", cell: (r) => r.px?.toLocaleString("en-IN", { maximumFractionDigits: 2 }) ?? "–" },
    { key: "pc", header: "Day", numeric: true, brief: true, sortValue: (r) => r.pc, csv: (r) => r.pc, csvHeader: "Price change (%)", cell: (r) => <Signed value={r.pc}>{signedPct(r.pc)}</Signed> },
    { key: "oi", header: "Open interest", info: `${some}${t.about.oi} Shown in contracts (lots); the shares are a column of their own.`, numeric: true, sortValue: (r) => r.oi, csv: (r) => oiLots(r), csvHeader: "Open interest (lots)", cell: lots },
    { key: "oc", header: "Change", numeric: true, sortValue: (r) => r.oc, csv: (r) => r.oc, csvHeader: "Open interest change (%)", cell: (r) => <Signed value={r.oc}>{signedPct(r.oc)}</Signed> },
    { key: "m", header: "Limit used", line: true, info: t.about.mwpl, sortValue: (r) => r.m, csv: (r) => r.m, csvHeader: "Limit used (%)", cell: (r) => <Mwpl r={r} ban={t.ban_at} watch={t.watch_at} /> },
    { key: "r", header: "Later months", info: t.about.rollover, numeric: true, sortValue: (r) => r.r, csv: (r) => r.r, csvHeader: "In later months (%)", cell: (r) => <>{plainPct(r.r)}{r.td != null && !same && <span className="k-sub-line">{r.td} days to expiry</span>}</> },
    { key: "bp", header: "Over spot", info: t.about.basis, numeric: true, sortValue: (r) => r.bp, csv: (r) => r.bp, csvHeader: "Over spot (%)", cell: (r) => <Signed value={r.bp}>{signedPct(r.bp)}</Signed> },
    { key: "ba", header: "A year", numeric: true, sortValue: (r) => r.ba, csv: (r) => r.ba, csvHeader: "Over spot, a year (%)", cell: (r) => <Signed value={r.ba}>{signedPct(r.ba, 1)}</Signed> },
    { key: "streak", header: "Days in a row", numeric: true, sortValue: (r) => r.streak, csv: (r) => r.streak, cell: (r) => r.streak ?? "–" },
    { key: "shares", header: "Shares", numeric: true, info: "The open interest in shares.", sortValue: (r) => r.oi, csv: (r) => r.oi, csvHeader: "Open interest (shares)", cell: (r) => sharesShort(r.oi) },
    { key: "value", header: "Worth", numeric: true, info: "The open interest at the futures price.", sortValue: (r) => measureOf(r, "value"), csv: (r) => measureOf(r, "value"), csvHeader: "Open interest (₹)", cell: (r) => { const v = measureOf(r, "value"); return v == null ? "–" : inrCompact(v); } },
    { key: "vol", header: "Volume", numeric: true, info: "Contracts traded on the day.", sortValue: (r) => r.vol, csv: (r) => r.vol, csvHeader: "Contracts traded", cell: (r) => r.vol?.toLocaleString("en-IN") ?? "–" },
    { key: "lot", header: "Lot size", numeric: true, sortValue: (r) => r.lot, csv: (r) => r.lot, cell: (r) => r.lot?.toLocaleString("en-IN") ?? "–" },
    { key: "spot", header: "Share price", numeric: true, sortValue: (r) => r.s, csv: (r) => r.s, csvHeader: "Share price (₹)", cell: (r) => r.s?.toLocaleString("en-IN", { maximumFractionDigits: 2 }) ?? "–" },
    { key: "limit", header: "Limit", numeric: true, info: "The market-wide position limit, in shares.", sortValue: (r) => r.mwpl ?? null, csv: (r) => r.mwpl ?? null, csvHeader: "Limit (shares)", cell: (r) => sharesShort(r.mwpl) },
    { key: "ban", header: "F&O ban", info: "No new F&O positions until open interest is back under 80% of the limit.", sortValue: (r) => Number(banned(r)), csv: (r) => banText(r), cell: banText },
    { key: "sector", header: "Sector", sortValue: (r) => r.sector ?? null, csv: (r) => r.sector ?? null, cell: (r) => r.sector ?? "–" },
    ...([["near", "Near month", "n"], ["next", "Next month", "x"], ["far", "Later month", "f"]] as const).map(([key, header, k]): Column<FutRow> => ({ key, header, numeric: true, info: "Open interest in that month's contract, in shares.", sortValue: (r) => r[k], csv: (r) => r[k], csvHeader: `${header} (shares)`, cell: (r) => sharesShort(r[k]) })),
    { key: "expiry", header: "Expires", sortValue: (r) => r.e, csv: (r) => r.e, csvHeader: "Near month expires", cell: (r) => (r.e ? dayShort(r.e) : "–") },
  ] : [];

  const day = t?.as_of ? dayText(t.as_of).replace(/ \d{4}$/, "") : "", axis = (k: Measure) => AXIS[k], crossed = across === "pc" && up === "oc";
  const hard = t ? rows.filter(near).length : 0, title = up === "oc" && across === "pc" ? "Price against open positions" : `${MEASURES.find((x) => x.value === across)!.label} against ${MEASURES.find((x) => x.value === up)!.label.toLowerCase()}`;
  const saveParams = futParams(f);
  return (
    <div className="k-page sf-page">
      <CalmHead eyebrow="Trade · F&O desk" title="Stock futures" lede={<span data-testid="sf-line">{t?.rows.length ? futLine(rows, day) : "Every F&O stock's futures after the close, price and open positions together."}</span>}
        info={<>Every F&O stock's futures after the close: price and open interest together, open interest by expiry, the share in later expiries, the futures' premium over the share and how much of the market-wide position limit is used. The exchange's numbers as published: facts, not advice.</>} infoLabel="What this shows">
        <PosTabs />
      </CalmHead>
      <FilterBar onReset={clear} chips={chips} moreSet={[f.pc, f.oc, f.r, f.ba, f.days].filter(Boolean).length} more={[{ name: "On the day", children: <>
          <Pick label="Price change" value={f.pc} fallback="" onChange={(x) => set({ pc: x })} options={MOVED} custom={{ kind: "range", unit: "%", step: 0.01, ...holdsOf(all.map((r) => r.pc)) }} testId="sf-pc" />
          <Pick label="Open interest change" value={f.oc} fallback="" onChange={(x) => set({ oc: x })} options={MOVED} custom={{ kind: "range", unit: "%", step: 0.01, ...holdsOf(all.map((r) => r.oc)) }} />
          <Pick label="Days in a row" value={f.days} fallback="" onChange={(x) => set({ days: x })} options={ROW} custom={{ kind: "range", unit: "days", step: 1, ...holdsOf(all.map((r) => r.streak)) }} /></> },
          { name: "Its contracts", children: <>
          <Pick label="Later months" value={f.r} fallback="" onChange={(x) => set({ r: x })} options={LATER} custom={{ kind: "range", unit: "%", step: 0.1, ...holdsOf(all.map((r) => r.r), 5) }} />
          <Pick label="Over spot, a year" value={f.ba} fallback="" onChange={(x) => set({ ba: x })} options={YEARLY} custom={{ kind: "range", unit: "%", step: 0.1, ...holdsOf(all.map((r) => r.ba)) }} /></> }]}
        end={<SaveButton kind="futures" name={futName(chips)} params={saveParams} snap={() => futSnap(rows)} />}>
        <Pick label="Buildup" value={f.b} fallback="" onChange={(x) => set({ b: x })} options={builds} testId="sf-b" />
        <Pick label="Limit used" value={f.m} fallback="" onChange={(x) => set({ m: x })} options={LIMIT} custom={{ kind: "range", unit: "%", step: 0.1, ...holdsOf(all.map((r) => r.m), 5) }} testId="sf-m" />
        <Pick label="Sector" value={f.sector} fallback="" onChange={(x) => set({ sector: x })} options={sectorOptions} testId="sf-sector" />
        <Pick label="Expiry" value={f.month} fallback="" onChange={(x) => set({ month: x })} options={months} testId="sf-month" />
        <Pick label="Ban" value={f.ban} fallback="" onChange={(x) => set({ ban: x })} options={BAN} testId="sf-ban" />
        <FindBox label="Find a stock" value={f.q} onChange={(q) => set({ q })} testId="sf-find" />
      </FilterBar>
      {pick && t && <Detail key={pick} symbol={pick} t={t} onClose={() => open(null)} />}
      {error ? <ErrorState title="The stock futures couldn't be read" action={{ label: "Try again", onClick: () => setAgain((x) => x + 1) }}>{error}</ErrorState>
        : !t ? <Card className="viz-card"><div className="viz-part"><PictureWait high={phone ? 720 : 560} label="Reading the stock futures" /></div></Card>
        : !t.rows.length ? <Card><EmptyState title="Nothing yet">{t.status.reason ?? "The exchange's evening files appear here once they are read."}</EmptyState></Card>
        : !rows.length ? <Card><EmptyState title="No stock matches these filters" action={{ label: "Clear filters", onClick: clear }}>{`${t.rows.length} stocks have futures.`}</EmptyState></Card> : <>
        <Card className="viz-card" label={title} testId="sf-picture">
          <div className="viz-part"><div className="viz-headline"><h2>{title}</h2>
            <ViewControls label="How the stocks are drawn"><Pick label="Across" value={across} fallback="pc" onChange={(x) => set({ across: x })} options={MEASURES} testId="sf-across" /><Pick label="Up" value={up} fallback="oc" onChange={(x) => set({ up: x })} options={MEASURES} testId="sf-up" />
              <Pick label="Size by" value={f.size} fallback="m" onChange={(x) => set({ size: x })} options={SIZES} testId="sf-size" /><Pick label="Colour by" value={f.colour} fallback="" onChange={(x) => set({ colour: x })} options={COLOURS} testId="sf-colour" /></ViewControls></div>
            {dots.length ? <div className="sf-dots"><Scatter dots={dots} x={axis(across)} y={axis(up)} label={title} names={phone ? 8 : 16} far corners={crossed ? CORNERS : undefined} testId="sf-scatter" /></div> : <p className="k-note sf-none">None of these stocks has both figures for the day.</p>}
            <div className="sf-foot"><ul className="viz-keys">{keysOf(rows, f.colour, t.labels, t.ban_at, t.watch_at).map((k) => <li key={k.name}><i className={k.tone} />{k.name}</li>)}</ul>
              <p className="k-note">{[f.size === "m" ? "A bigger circle has used more of its market-wide limit." : f.size === "value" ? "A bigger circle has more money in open positions." : f.size === "vol" ? "A bigger circle traded more contracts." : "", some ? `Open interest in the ${some.toLowerCase().includes("month") ? some.toLowerCase().replace(" only. ", "") : some.replace(" only. ", " contracts")}.` : "", dots.length < rows.length ? `${rows.length - dots.length} without both figures ${rows.length - dots.length === 1 ? "is" : "are"} in the list below.` : ""].filter(Boolean).join(" ")}</p></div>
          </div>
          <FigureStrip label="How many of each" figures={[...BUILDUPS.map((b) => ({ label: t.labels[b], value: String(counts[b]), tone: b === "LB" ? "up" as const : b === "SB" ? "down" as const : undefined, note: DID[b] })), { label: `Limit used, over ${t.watch_at}%`, value: String(hard), note: "near a ban" }]} />
          <p className="viz-part k-note"><span data-testid="sf-status">{statusText(t.status, "the F&O files")}</span>
            {same && <span data-testid="sf-expiry"> Every stock's near futures expire {same.e ? dayText(same.e) : "on the same day"}: {same.td} trading day{same.td === 1 ? "" : "s"} to go{same.td <= t.roll_window ? ", so the share in later months is read as the rollover" : ""}.</span>}</p>
        </Card>
        <Behind page="stock-futures" rows={[
          { id: "list", open: "wide", testId: "behind-sf-list", name: chips.length ? "The stocks these filters leave" : "Every stock", count: rows.length, what: "each stock's futures on the day", csv: { name: "stock futures", label: "Stock futures by stock", columns: shownColumns(cols, f.cols, EXTRA), rows }, body: () => (
            <BehindPart label="Every stock's figures" tools={<ColumnPick all={cols} value={f.cols} extra={EXTRA} onChange={(x) => set({ cols: x })} />}>
              <DataTable stack compact tap label="Stock futures by stock" columns={shownColumns(cols, f.cols, EXTRA)} rows={rows} rowKey={(r) => r.symbol} rowAttrs={(r): Record<string, string> => ({ "data-stock": r.symbol, ...(pick === r.symbol ? { "data-on": "1" } : {}) })} />
              <p className="k-note">{t.full ? <>Pick a stock for its history and an alert when it has used 80% of its limit.</> : <>Each stock's history and alerts on its limit are on the <Link className="link" to="/plans">{t.plan_needed} plan</Link>.</>}</p>
            </BehindPart>) },
          !!saved.items?.length && { id: "saved", name: "Your saved filters", tab: "Saved", count: saved.items.length, what: "open one, or read it again and see what changed", body: () => <SavedList kind="futures" id="saved-futures" title="Your saved filters" bare /> },
          { id: "made", name: "Where the numbers come from", what: "the exchange's files, and what each word means", body: () => (
            <HowMade><p className="k-note">{t.note} Source: {t.source}.</p>{BUILDUPS.map((b) => <p key={b} className="k-note"><b>{t.labels[b]}.</b> {t.about[b]}</p>)}
              <p className="k-note"><b>Limit used.</b> {t.about.mwpl}</p><p className="k-note"><b>Later months.</b> {t.about.rollover}</p><p className="k-note"><b>Over spot.</b> {t.about.basis}</p>
              <p className="k-note">With one month picked under Expiry, the open interest, its change and the buildup are that month's contracts alone, against the day before. The price is always the near month's. Days in a row are the trading days with the same buildup, counted over every month together.</p></HowMade>) }]} />
      </>}
    </div>
  );
}

export default StockFuturesPage;
