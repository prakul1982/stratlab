import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { api } from "../lib/api";
import { arrowOf, dateOnly, inr, inrCompact, money, pct, pctPlain, signCls, signTone } from "../lib/format";
import type { HoldRow } from "../lib/holdingsPicture";
import { marketOf } from "../lib/holdingsPicture";
import { offeredRanges } from "../lib/range";
import { inrWithUsd, usdRate } from "../lib/usdAbout";
import { useViewState } from "../lib/viewState";
import { accountsOf, aheadOf, bestAndWorst, drawn, lineQuery, XRAY_ALLOWED, XRAY_LINES, XRAY_VIEW, XRAY_VS, type XrayBlock, type XrayLine } from "../lib/xrayPage";
import { Card, DataTable, EmptyState, ErrorState, Notes, PlanNote, Seg, Stat, StatRow, type Column } from "../components/kit";
import { Behind, BehindPart, cutSpan, FigureStrip, FilterBar, filterChips, HowMade, isSpan, Key, Lines, parseCustom, Pick, PictureWait, RunColumns, ShareBars, spanName, ViewControls, type BehindRow, type LineOf } from "../components/viz";
import { themeRows, type FlagsThemes } from "./XrayThemes";
import "./xray.css";

// Portfolio X-ray (feat110; Release 246, the calm rule): facts about the user's own stored holdings, trades and funds: no scores and no advice. The picture is what the
// shares were worth day by day beside the same money in the index (GET /holdings/xray/line, asked again for each choice in the filter row), how much the largest few
// carry, and the sizes. Everything the tab said before is under it. Your XIRR beside the index's, the line and the concentration of what you hold are on every plan; the
// look-through into funds is Basic's; how far under its best, fund overlap and the drawdown history are Pro's.
type Line = { key: string; name: string; value: number; direct: number; via: { fund: string; value: number }[]; kind: string; pct: number | null; rank: number };
type Share = { name: string; value: number; pct: number | null };
type Pair = { a: string; b: string; overlap_pct: number | null; as_of: string | null };
type Episode = { fall_pct: number; peak: string; trough: string; recovered: string | null; peak_value: number; trough_value: number };
type FundLine = { name: string; value: number; equity: boolean; stored: boolean; as_of: string | null };
type Fall = { episodes?: Episode[]; fall_pct: number; peak: string; trough: string; peak_value: number; trough_value: number; recovered: string | null; from: string; to: string; days: number };
export type Xray = {
  as_of: string; full: boolean; level: "free" | "basic" | "pro"; plan: string; plan_pro: string; method: string; usd_inr: number | null;
  xirr: { india: XrayBlock | null; us: XrayBlock | null; empty: boolean };
  concentration?: { total: number; top5: { n: number; pct: number | null; value: number }; top10: { n: number; pct: number | null; value: number }; holdings: Line[];
    note: string | null; look_through: boolean; largest: { name: string; pct: number | null; value: number } | null; funds: FundLine[]; funds_single: number; funds_looked_through: number; us_left_out: string[] };
  mix?: { sector: Share[]; size: Share[]; size_known: boolean; size_basis: string; funds: Share[]; funds_basis: string };
  overlap?: { pairs: Pair[]; funds: number; note: string | null };
  fall?: { result: Fall | null; stocks: number; left_out: string[]; funds_left_out: string[]; since: string; note: string };
  flags_themes?: FlagsThemes | null;      // cdeck4a: themes, checks of the filings (their audience only) and what changed
};


const share = (v: number | null | undefined, dp = 1) => (v == null ? "–" : pctPlain(v, dp));
const rate = (v: number | null | undefined) => (v == null ? "–" : pctPlain(v * 100, 1));
const tone = (v: number | null | undefined) => (v ? (v > 0 ? "k-up" as const : "k-down" as const) : undefined);
/** A change in points or percent in the house colours: ▲ green, ▼ red, with the sign in the words. */
function Move({ v, text }: { v: number | null | undefined; text: string }) {
  if (v == null) return <>–</>;
  const a = arrowOf(v, text);
  return <span className={signCls(v, text)}>{a ? `${a} ` : ""}{text}</span>;
}

/** The table a part holds, for the report: its name, its columns and its rows. */
export type ReportPart = { name: string; columns: Column<never>[]; rows: never[] };

const ALL = "all";
export function XrayTab({ rows, onReport }: { /** the page's own holdings */ rows: HoldRow[]; /** the tables the title row's Report button saves */ onReport: (parts: ReportPart[], day: string) => void }) {
  const [x, setX] = useState<Xray | null>(null), [failed, setFailed] = useState(false), [tick, setTick] = useState(0);
  const { view: f, set } = useViewState("xray", XRAY_VIEW, XRAY_ALLOWED);
  const [whole, setWhole] = useState<XrayLine | null>(null), [line, setLine] = useState<XrayLine | null | "failed">(null), [asking, setAsking] = useState(false);
  useEffect(() => {
    let live = true;
    setFailed(false);
    api<Xray>("/holdings/xray").then((r) => live && setX(r)).catch(() => live && setFailed(true));
    return () => { live = false; };
  }, [tick]);

  const both = rows.some((r) => marketOf(r) === "US") && rows.some((r) => marketOf(r) === "IN"), market = both ? f.xm as "IN" | "US" : rows.length && rows.every((r) => marketOf(r) === "US") ? "US" : "IN";
  const accounts = useMemo(() => accountsOf(rows, market), [rows, market]), acct = accounts.some((a) => a.value === f.xa) ? f.xa : ALL;
  const vs = XRAY_VS[market].some((o) => o.value === f.xv) ? f.xv : XRAY_VS[market][0].value;
  // the days a period is cut from are the whole line's, so they are read first (one read when nothing is picked)
  const base = lineQuery({ ...f, xa: acct }, market, null), times = whole?.days ?? [], span = whole && isSpan(f.xp, times) ? f.xp : ALL;
  const cut = useMemo(() => {
    if (span === ALL || !times.length) return null;
    const c = parseCustom(span), p = cutSpan(times.map((day) => ({ day })), span);
    return c?.kind === "dates" ? { from: c.from, to: c.to } : p.length > 1 ? { from: p[0].day, to: "" } : null;
  }, [span, times]);
  const seq = useRef(0);
  useEffect(() => {
    const n = ++seq.current;
    setAsking(true);
    api<XrayLine>(base).then((r) => { if (n !== seq.current) return; setWhole(r); setLine(r); setAsking(false); }).catch(() => { if (n !== seq.current) return; setLine("failed"); setAsking(false); });
  }, [base, tick]);
  const asked = cut ? lineQuery({ ...f, xa: acct }, market, cut) : null;
  useEffect(() => {
    if (!whole) return;
    if (!asked) { setLine(whole); return; }
    const n = ++seq.current;
    setAsking(true);
    api<XrayLine>(asked).then((r) => { if (n !== seq.current) return; setLine(r); setAsking(false); }).catch(() => { if (n !== seq.current) return; setLine("failed"); setAsking(false); });
  }, [asked, whole]);

  const fx = usdRate(x?.usd_inr ? { usd_inr: { rate: x.usd_inr } } : null);
  const parts = useMemo(() => (x ? partsOf(x, (v) => inrWithUsd(Math.round(v), fx)) : []), [x, fx]);
  useEffect(() => { if (x) onReport(parts.flatMap((p) => (p.csv?.rows.length ? [{ name: p.name, columns: p.csv.columns as Column<never>[], rows: p.csv.rows as never[] }] : [])), x.as_of); }, [x, parts, onReport]);
  if (failed) return <ErrorState title="The X-ray couldn't be read" action={{ label: "Try again", onClick: () => setTick((n) => n + 1) }}>Your holdings are fine; the prices and index history it needs didn't arrive.</ErrorState>;

  const off = (k: keyof typeof XRAY_VIEW) => () => set({ [k]: XRAY_VIEW[k] }), periods = [...offeredRanges(times).filter((o) => o.value !== ALL), { value: ALL, label: "" }].map((o) => ({ value: o.value, label: o.value === ALL ? "Since the first buy" : spanName(o.value) }));
  const yes = [{ value: "yes", label: "In" }, { value: "no", label: "Left out" }];
  const changed = acct !== ALL || span !== ALL || (market === "IN" && (f.xf !== "yes" || f.xd !== "yes"));
  const filters = (
    <FilterBar label="What the picture is worked from" onReset={changed ? () => set({ xa: ALL, xp: ALL, xf: "yes", xd: "yes" }) : undefined}
      end={both ? <Seg label="Market" value={market} onChange={(xm) => set({ xm, xa: ALL, xp: ALL })} options={[{ value: "IN", label: "India" }, { value: "US", label: "US" }]} /> : undefined}
      chips={filterChips([{ label: "Account", value: acct === ALL ? "" : acct, options: accounts, onRemove: off("xa") }, { label: "Period", value: span === ALL ? "" : span, options: periods, onRemove: off("xp") },
        ...(market === "IN" ? [{ label: "Funds", value: f.xf === "no" ? "no" : "", options: yes, onRemove: off("xf") }, { label: "Dividends", value: f.xd === "no" ? "no" : "", options: yes, onRemove: off("xd") }] : [])])}>
      <Pick label="Account" value={acct} fallback={ALL} options={accounts} onChange={(xa) => set({ xa })} disabled={accounts.length < 3} />
      <Pick label="Compare with" value={vs} fallback={XRAY_VS[market][0].value} options={XRAY_VS[market]} onChange={(xv) => set({ xv })} disabled={XRAY_VS[market].length < 2} />
      <Pick label="Period" value={span} fallback={ALL} options={periods} onChange={(xp) => set({ xp })} disabled={times.length < 3} testId="xray-period" custom={times.length > 2 ? { kind: "dates", min: times[0], max: times[times.length - 1] } : undefined} />
      {market === "IN" && <Pick label="Funds" value={f.xf} fallback="yes" options={yes} onChange={(xf) => set({ xf })} />}
      {market === "IN" && <Pick label="Dividends" value={f.xd} fallback="yes" options={yes} onChange={(xd) => set({ xd })} />}
    </FilterBar>
  );
  return (
    <div className="k-stack" data-testid="xray">
      {filters}
      {!x || !line ? <Card className="viz-card"><div className="viz-part"><PictureWait high={1010} label="Reading your portfolio" /></div></Card>
        : <Picture x={x} d={line} stale={asking} rows={rows.filter((r) => marketOf(r) === market)} vs={vs} f={f} set={set} us={market === "US"} span={span} />}
      {x && <Behind page="xray" rows={parts} />}
    </div>
  );
}

function Picture({ x, d, stale, rows, vs, f, set, us, span }: { x: Xray; d: XrayLine | "failed"; stale: boolean; rows: HoldRow[]; vs: string; f: typeof XRAY_VIEW; set: (v: Partial<typeof XRAY_VIEW>) => void; us: boolean; span: string }) {
  const pro = x.level === "pro", c = x.concentration!, line = d === "failed" ? null : d, idx = line?.block?.index.find((i) => i.key === vs), name = XRAY_VS[us ? "US" : "IN"].find((o) => o.value === vs)!.label;
  const mine = line?.block?.xirr, fall = line?.deepest, strip = pro ? f.xu : f.xu === "best" ? "ahead" : f.xu;
  const cash = (v: number) => (us ? money(v, "USD") : inr(v)), mark = (v: number) => (us ? money(v, "USD") : inrCompact(v)), signed = (v: number) => `${v > 0 ? "+" : ""}${cash(v)}`;
  const got = useMemo(() => (line && line.days.length > 1 ? drawn(line, f.xl, vs) : null), [line, f.xl, vs]);
  const lines = useMemo((): LineOf[] => (!got ? [] : [{ id: "mine", name: "Your shares", text: "Your shares", values: got.mine, tone: "s1" }, ...(got.other ? [{ id: "index", name: `Same money in the ${name}`, text: `Same money in the ${name}`, values: got.other, tone: "ink" }] : [])]), [got, name]);
  const under = useMemo(() => {
    if (!line || strip === "none") return null;
    if (strip === "best") return line.under && { name: "How far under its best", values: line.under, fmt: (v: number) => pct(v, 1), tone: "down" };
    const a = aheadOf(line, vs);
    return a && { name: `Ahead of the ${name}`, values: a, fmt: signed, tone: "s1" };
  }, [line, strip, vs, name]); // eslint-disable-line react-hooks/exhaustive-deps
  const short = line?.block?.short ? `after ${30 - line.block.days} more day${30 - line.block.days === 1 ? "" : "s"}` : null;
  const ends = bestAndWorst(rows), sizes = x.mix?.size ?? [], made = line && madeOf(line);
  return (
    <Card label="Your shares against the index" className="viz-card" testId="xray-picture">
      <FigureStrip label="Your holdings against the index, in figures" figures={[
        { label: "Your return a year", value: mine == null ? "–" : pct(mine * 100, 1), tone: signTone(mine), note: short ?? "by the day each rupee went in", testId: "xray-mine" },
        { label: `Same money in the ${name}`, value: idx?.xirr == null ? "–" : pct(idx.xirr * 100, 1), tone: signTone(idx?.xirr), note: short ?? (idx && !idx.available ? "no index prices could be read" : "on the same days") },
        { label: "Difference", value: idx?.gap_pp == null ? "–" : `${idx.gap_pp > 0 ? "+" : idx.gap_pp < 0 ? "−" : ""}${Math.abs(idx.gap_pp).toFixed(1)} points`, tone: signTone(idx?.gap_pp), note: "a year" },
        { label: "Largest stock", value: c.largest ? share(c.largest.pct, 1) : "–", note: c.largest?.name ?? "No stocks held directly" },
        pro ? { label: "Deepest fall", value: fall ? pct(fall.pct, 1) : "–", tone: signTone(fall?.pct), note: fall && fall.pct < 0 ? `from its best, on ${dateOnly(fall.low)}` : "from its best" } : { label: "The five largest", value: share(c.top5.pct, 1), note: "of everything you hold" }]} />
      <section className="viz-part" aria-label="Your shares against the same money in the index">
        <div className="viz-headline"><h2>{f.xl === "value" ? "Your shares against the same money in the index" : f.xl === "gain" ? "Your gain against the index's, on the same money" : "Your gain against the index's, in % of the money put in"}</h2>
          <ViewControls>
            <Pick label="Show" value={f.xl} fallback="value" options={XRAY_LINES} onChange={(xl) => set({ xl })} />
            <Pick label="Below it" value={strip} fallback={pro ? "best" : "ahead"} options={[...(pro ? [{ value: "best", label: "Fall from the best" }] : []), { value: "ahead", label: "Ahead of the index" }, { value: "none", label: "Nothing" }]} onChange={(xu) => set({ xu })} />
          </ViewControls></div>
        <div className={`xr-lines${stale ? " is-stale" : ""}`}>
          {line && got ? <Lines days={line.days} lines={lines} under={under} fmt={f.xl === "value" ? cash : f.xl === "gain" ? signed : (v) => pct(v, 1)} mark={f.xl === "pct" ? (v) => pctPlain(v, 0) : mark} base={f.xl === "value" ? undefined : { value: 0 }} testId="xray-lines"
            label="Your shares and the same money in the index" facts={(i) => <span>Money put in <strong>{cash(line.put_in[i])}</strong></span>} />
            : d === "failed" ? <EmptyState title="The days couldn't be read just now">Everything else here is as usual.</EmptyState>
              : line?.first ? <EmptyState title="The line starts once there is a day to compare">What you hold here was saved on {dateOnly(line.first)}. Upload your tradebook under <Link className="link" to="/tax-report">Capital gains tax</Link> and it starts on the day you first bought.</EmptyState>
                : <EmptyState title="No dated cash flows to work from yet">Upload your broker's tradebook (Tax report) or a mutual fund statement, or save your holdings, and your XIRR appears here beside the index's.</EmptyState>}
        </div>
        {got && <Key items={[{ tone: "blue", text: "Your shares" }, { tone: "ink", text: `Same money in the ${name}` }, ...(under ? [{ tone: strip === "best" ? "down" as const : "blue" as const, text: under.name }] : [])]} />}
        {got && <p className="k-note" data-testid="xray-made">{made}{span === ALL ? "" : " A part of the time starts from what was held on its first day."}</p>}
        {!pro && <PlanNote>{x.level === "free" ? `The stocks inside your funds added to yours are on the ${x.plan} plan; ` : ""}how much your funds overlap and your drawdown history are on the {x.plan_pro} plan.</PlanNote>}
      </section>
      <div className="xr-two">
        <section className="viz-part" aria-label="How much a few holdings carry">
          <div className="viz-headline"><h2>How much a few holdings carry</h2><span className="k-note">Running share of the value</span></div>
          {c.holdings.length ? <RunColumns testId="xray-run" label="Your largest holdings, one on another" fmt={(v) => pctPlain(v, 0)} parts={c.holdings.map((h) => ({ id: h.key, name: h.name, share: h.pct ?? 0, text: share(h.pct, 1) }))} /> : <p className="k-note">No holdings with a value yet.</p>}
          {c.holdings.length > 0 && <p className="k-note">{c.top5.n < 5 ? `${c.top5.n === 1 ? "One holding makes" : `${c.top5.n} holdings make`} up ${share(c.top5.pct, 0)}.` : `The top five hold ${share(c.top5.pct, 0)}${c.top10.n === 10 ? ` and the top ten ${share(c.top10.pct, 0)}` : ""}.`}</p>}
        </section>
        <section className="viz-part" aria-label="By size, and the best and worst">
          <div className="viz-headline"><h2>By size of company</h2><span className="k-note">Share of your Indian stocks</span></div>
          {sizes.length ? <ShareBars one label="Your Indian stocks by size" testId="xray-sizes" rows={sizes.map((s) => ({ id: s.name, name: SIZE[s.name] ?? s.name, share: s.pct, text: share(s.pct, 0), facts: `${SIZE[s.name] ?? s.name}: ${inr(s.value)}` }))} />
            : <p className="k-note">{x.mix && !x.mix.size_known ? "The index lists that size is read from aren't stored yet, so the size mix isn't shown." : "No Indian stocks held directly."}</p>}
          <div className="viz-headline"><h2>{ends.length > 3 ? "Best and worst since you bought" : "Since you bought"}</h2></div>
          {ends.length ? <ul className="xr-ends" data-testid="xray-ends">{ends.map((r) => <li key={r.symbol}><Link to={`/research/${marketOf(r)}/${encodeURIComponent(r.symbol)}`}>{r.name || r.symbol}</Link><b className={tone(r.pnl_pct)}>{pct(r.pnl_pct, 1)}</b></li>)}</ul> : <p className="k-note">No holding has both a buy price and a price now.</p>}
        </section>
      </div>
    </Card>
  );
}
const SIZE: Record<string, string> = { Large: "Large (NIFTY 50)", Mid: "Mid (Midcap 150)", Small: "Small (Smallcap 250)" };

/** Whose days the line follows, in a sentence or two. */
function madeOf(d: XrayLine): string {
  const c = d.covers, n = (k: number, one: string, many = `${one}s`) => `${k} ${k === 1 ? one : many}`;
  const bits = [c.stocks_trades ? `${n(c.stocks_trades, "stock")} from the days your tradebooks bought and sold on` : "", c.stocks_saved ? `${n(c.stocks_saved, "stock")} from the day saved, at cost` : "", c.funds ? `${n(c.funds, "mutual fund")} from your statement` : ""].filter(Boolean);
  const left = [...c.stocks_left_out, ...c.funds_left_out];
  return `Drawn from ${bits.join(", ") || "nothing dated"}.${left.length ? ` Left out: ${left.join(", ")}.` : ""}${d.flat.length ? ` No past prices for ${d.flat.join(", ")}: drawn at what was paid.` : ""}`;
}

type XRow = { id: string; market: string; name: string; rate: number | null; gap: number | null; basis: string; isYou: boolean };
const blockRows = (b: XrayBlock, market: string): XRow[] => [{ id: "you", market, name: "Your cash flows", rate: b.xirr, gap: null, basis: `${b.flows} dated cash flows`, isYou: true },
  ...b.index.map((i) => ({ id: i.key, market, name: `Same flows in the ${i.name}`, rate: i.xirr, gap: i.gap_pp, basis: i.available ? i.label : "No index prices could be read", isYou: false }))];
const X_COLS: Column<XRow>[] = [
  { key: "m", header: "Market", csvOnly: true, cell: (r) => r.market },
  { key: "n", header: "What", rowHeader: true, wrap: true, cell: (r) => r.name, sortValue: (r) => r.name },
  { key: "r", header: "XIRR a year", numeric: true, cell: (r) => rate(r.rate), sortValue: (r) => r.rate, csv: (r) => (r.rate == null ? null : Math.round(r.rate * 1000) / 10) },
  { key: "g", header: "You vs it", numeric: true, info: "Your XIRR minus the index's, in percentage points. ▲ means you earned more on the same dates.",
    cell: (r) => (r.isYou ? "" : <Move v={r.gap} text={r.gap == null ? "–" : `${Math.abs(r.gap).toFixed(1)} pts`} />), sortValue: (r) => r.gap, csv: (r) => r.gap },
  { key: "b", header: "Basis", wrap: true, cell: (r) => <span className="k-note">{r.basis}</span>, sortValue: (r) => r.basis, csv: (r) => r.basis },
];

function ReturnPart({ x }: { x: Xray }) {
  const { india, us, empty } = x.xirr;
  return (
    <BehindPart label="Your XIRR against the index">
      <p className="k-note">{x.method} As of {dateOnly(x.as_of)}.</p>
      {empty && <EmptyState title="No dated cash flows to work from yet">Upload your broker's tradebook (Tax report) or a mutual fund statement, or save your holdings, and your XIRR appears here beside the index's.</EmptyState>}
      {india && <section className="xr-block" aria-label="India" data-testid="xirr-india">
        <h3 className="k-sub">India, in rupees</h3>
        {india.short ? <p className="k-note">Your cash flows span {india.days} days; a yearly rate over under 30 days isn't worked out.</p> : <DataTable label="XIRR, India" columns={X_COLS} rows={blockRows(india, "India")} rowKey={(r) => r.id} />}
        <p className="k-note">From {dateOnly(india.from)} to {dateOnly(india.to)} ({india.days.toLocaleString("en-IN")} days), {india.flows} dated cash flows.{india.covers && ` Counted: ${india.covers.stocks_trades} stock${india.covers.stocks_trades === 1 ? "" : "s"} from your tradebooks, ${india.covers.stocks_saved} at their cost on the day saved, ${india.covers.funds} mutual fund${india.covers.funds === 1 ? "" : "s"}, ${india.covers.dividends ?? 0} stock${india.covers.dividends === 1 ? "" : "s"} with stored dividends.`}{india.covers && india.covers.stocks_left_out.length > 0 && ` Left out (the files don't add up): ${india.covers.stocks_left_out.join(", ")}.`}{india.covers && india.covers.funds_left_out.length > 0 && ` Funds left out (no cost or NAV): ${india.covers.funds_left_out.join(", ")}.`}</p>
      </section>}
      {us && <section className="xr-block" aria-label="US" data-testid="xirr-us">
        <h3 className="k-sub">US, in dollars</h3>
        {us.short ? <p className="k-note">Your US holdings were saved {us.days} days ago; a yearly rate over under 30 days isn't worked out.</p> : <DataTable label="XIRR, US" columns={X_COLS} rows={blockRows(us, "US")} rowKey={(r) => r.id} />}
        <p className="k-note">From {dateOnly(us.from)} to {dateOnly(us.to)}. {us.note}</p>
      </section>}
    </BehindPart>
  );
}

const lineCols = (rs: (v: number) => string): Column<Line>[] => [
  { key: "k", header: "#", numeric: true, cell: (r) => r.rank, sortValue: (r) => r.rank },
  { key: "n", header: "Holding", rowHeader: true, wrap: true, cell: (r) => <>{r.name}{r.kind === "fund" && <span className="k-note"> · fund, one line</span>}{r.via.length > 0 && <span className="k-note"> · incl. via {r.via.map((v) => v.fund).join(", ")}</span>}</>, sortValue: (r) => r.name, csv: (r) => r.name },
  { key: "v", header: "Value", numeric: true, cell: (r) => rs(r.value), sortValue: (r) => r.value, csv: (r) => r.value, csvHeader: "Value (₹)" },
  { key: "p", header: "Share", numeric: true, cell: (r) => share(r.pct, 1), sortValue: (r) => r.pct, csv: (r) => r.pct, csvHeader: "Share (%)" },
];
const fundCols = (rs: (v: number) => string, through: boolean): Column<FundLine>[] => [
  { key: "n", header: "Fund", rowHeader: true, wrap: true, cell: (r) => r.name, sortValue: (r) => r.name },
  { key: "v", header: "Value", numeric: true, cell: (r) => rs(r.value), sortValue: (r) => r.value, csv: (r) => r.value, csvHeader: "Value (₹)" },
  { key: "s", header: "Its holdings", wrap: true, sortValue: (r) => (r.stored ? 1 : 0),
    cell: (r) => (!r.equity ? "Not an equity fund: kept as one line" : !through ? "Look-through is on Basic" : r.stored ? `Stored${r.as_of ? `, as of ${dateOnly(r.as_of)}` : ""}` : "Not stored: kept as one line") },
];
const shareCols = (head: string): Column<Share>[] => [
  { key: "n", header: head, rowHeader: true, wrap: true, cell: (r) => r.name, sortValue: (r) => r.name },
  { key: "v", header: "Value (₹)", csvOnly: true, cell: (r) => r.value, csv: (r) => r.value },
  { key: "p", header: "Share", numeric: true, cell: (r) => share(r.pct, 1), sortValue: (r) => r.pct, csv: (r) => r.pct, csvHeader: "Share (%)" },
];
const pairCols: Column<Pair>[] = [
  { key: "a", header: "Fund", rowHeader: true, wrap: true, cell: (r) => r.a, sortValue: (r) => r.a },
  { key: "b", header: "and fund", wrap: true, cell: (r) => r.b, sortValue: (r) => r.b },
  { key: "o", header: "Overlap", numeric: true, cell: (r) => (r.overlap_pct == null ? "not available" : share(r.overlap_pct, 1)), sortValue: (r) => r.overlap_pct, csv: (r) => r.overlap_pct, csvHeader: "Overlap (%)" },
  { key: "d", header: "Disclosures of", cell: (r) => (r.as_of ? dateOnly(r.as_of) : "–"), sortValue: (r) => r.as_of, csv: (r) => r.as_of },
];
const epCols: Column<Episode>[] = [
  { key: "f", header: "Fall", numeric: true, cell: (e) => <Move v={e.fall_pct} text={`${Math.abs(e.fall_pct).toFixed(1)}%`} />, sortValue: (e) => e.fall_pct, csv: (e) => e.fall_pct, csvHeader: "Fall (%)" },
  { key: "p", header: "Peak", cell: (e) => dateOnly(e.peak), sortValue: (e) => e.peak, csv: (e) => e.peak },
  { key: "t", header: "Low", cell: (e) => dateOnly(e.trough), sortValue: (e) => e.trough, csv: (e) => e.trough },
  { key: "r", header: "Back above the peak", cell: (e) => (e.recovered ? dateOnly(e.recovered) : "Not yet"), sortValue: (e) => e.recovered ?? "9999", csv: (e) => e.recovered ?? "Not yet" },
];

function FallPart({ f, rs }: { f: NonNullable<Xray["fall"]>; rs: (v: number) => string }) {
  const r = f.result;
  return (
    <BehindPart label="Deepest fall, last 3 years">
      <p className="k-note">From {dateOnly(f.since)}, at the shares you hold today. The strip under the line above follows the shares you held on each day instead, so the two can differ.</p>
      {r ? (
        <StatRow>
          <Stat label="Deepest fall" value={<Move v={r.fall_pct} text={`${Math.abs(r.fall_pct).toFixed(1)}%`} />} note={r.fall_pct === 0 ? "No fall in this period" : `${rs(r.peak_value)} to ${rs(r.trough_value)}`} />
          <Stat label="Peak" value={dateOnly(r.peak)} />
          <Stat label="Low" value={dateOnly(r.trough)} note={r.recovered ? `Back above the peak on ${dateOnly(r.recovered)}` : "Not back above the peak yet"} />
        </StatRow>
      ) : <p className="k-note">Not enough price history for your holdings to work out a fall.</p>}
      {r?.episodes && r.episodes.length > 0 && <DataTable label="Drawdown history" columns={epCols} rows={r.episodes} rowKey={(e) => e.peak} />}
      <Notes items={[f.note, `${f.stocks} stock${f.stocks === 1 ? "" : "s"} counted.${f.left_out.length ? ` No price history for ${f.left_out.join(", ")}.` : ""}${f.funds_left_out.length ? ` Funds left out: ${f.funds_left_out.join(", ")}.` : ""}`]} />
    </BehindPart>
  );
}

/** Everything under the picture: the return, and the largest holdings stand open; the sectors and the rest share one card of tabs. */
function partsOf(x: Xray, rs: (v: number) => string): BehindRow[] {
  const c = x.concentration, m = x.mix, o = x.overlap, f = x.fall, blocks = [...(x.xirr.india && !x.xirr.india.short ? blockRows(x.xirr.india, "India") : []), ...(x.xirr.us && !x.xirr.us.short ? blockRows(x.xirr.us, "US") : [])];
  const list = (id: string, name: string, tab: string | undefined, head: string, rows: Share[], label: string, note?: ReactNode, none?: string): BehindRow => ({ id, name, tab, count: rows.length, what: note, csv: { name: `holdings ${label.toLowerCase()}`, columns: shareCols(head), rows },
    body: () => <BehindPart label={name}>{none ? <p className="k-note">{none}</p> : <DataTable label={label} columns={shareCols(head)} rows={rows} rowKey={(r) => r.name} empty="Nothing to show." />}{note && <p className="k-note">{note}</p>}</BehindPart> });
  return [
    { id: "x-return", open: "wide", name: "Your XIRR against the index", what: "your yearly return beside the same money in each index", csv: { name: "holdings XIRR", columns: X_COLS, rows: blocks }, body: () => <ReturnPart x={x} /> },
    ...(c ? [{ id: "x-largest", open: "wide", name: "Your largest holdings", count: c.holdings.length, what: "the top five, the top ten and each one's share", csv: { name: "largest holdings", columns: lineCols(rs), rows: c.holdings },
      body: () => (<BehindPart label="Your largest holdings">
        <p className="k-note">Your portfolio is {rs(c.total)}.</p>
        <StatRow>
          <Stat label="Top 5 holdings" value={share(c.top5.pct, 1)} note={`${c.top5.n} holding${c.top5.n === 1 ? "" : "s"}, ${rs(c.top5.value)}`} />
          <Stat label="Top 10 holdings" value={share(c.top10.pct, 1)} note={`${c.top10.n} holding${c.top10.n === 1 ? "" : "s"}, ${rs(c.top10.value)}`} />
          <Stat label="Largest stock" value={c.largest ? share(c.largest.pct, 1) : "–"} note={c.largest ? `${c.largest.name}, ${rs(c.largest.value)}` : "No stocks held directly"} />
        </StatRow>
        <DataTable label="Your largest holdings" columns={lineCols(rs)} rows={c.holdings} rowKey={(r) => r.key} empty="No holdings with a value yet." />
        <Notes items={[
          c.note ?? (c.funds_looked_through ? `The stocks inside ${c.funds_looked_through} equity fund${c.funds_looked_through === 1 ? "" : "s"} are added to the same company's line, from each fund's latest monthly portfolio disclosure.` : "No mutual funds in this portfolio."),
          ...(c.us_left_out.length ? [`US stocks (${c.us_left_out.join(", ")}) are left out: there is no dollar rate to convert them to rupees right now.`] : []),
          "A share is of everything held that has a value, stocks and funds together; US stocks are in rupees at today's rate.",
        ]} />
      </BehindPart>) } satisfies BehindRow] : []),
    ...(m ? [list("x-sectors", "Sector mix", undefined, "Sector", m.sector, "Sector mix", "Stocks and ETFs, by value."),
      list("x-size", "Size of your Indian stocks", "By size", "Size", m.size, "Size mix", m.size_basis, m.size_known ? undefined : "The index lists that size is read from aren't stored yet, so the size mix isn't shown.")] : []),
    ...(c && c.funds.length ? [{ id: "x-funds", name: "Your funds and their stored holdings", tab: "Your funds", count: c.funds.length, what: "which funds' own shares are added to yours", csv: { name: "holdings funds", columns: fundCols(rs, c.look_through), rows: c.funds },
      body: () => <BehindPart label="Your funds and their stored holdings"><DataTable label="Your funds and their stored holdings" columns={fundCols(rs, c.look_through)} rows={c.funds} rowKey={(r) => r.name} /></BehindPart> } satisfies BehindRow] : []),
    ...(m ? [list("x-kinds", "Your mutual funds by SEBI category", "Funds by category", "Category", m.funds, "Funds by category", m.funds_basis, m.funds.length ? undefined : "No mutual funds in your statement.")] : []),
    ...(o ? [{ id: "x-overlap", name: "Fund overlap", count: o.pairs.length, what: "each pair of your equity funds", csv: { name: "fund overlap", columns: pairCols, rows: o.pairs },
      body: () => (<BehindPart label="Fund overlap">
        <p className="k-note">Each pair of your equity funds.</p>
        {o.pairs.length === 0 ? <p className="k-note">{o.funds < 2 ? "Overlap needs two or more equity funds in your mutual fund statement." : "No pairs to compare."}</p>
          : <DataTable label="Overlap of each pair of equity funds" columns={pairCols} rows={o.pairs} rowKey={(r) => `${r.a}|${r.b}`} />}
        <Notes items={[o.note ?? "Overlap is, for each stock both funds hold, the smaller of its two weights, added up.", "Not available means a fund's monthly portfolio disclosure isn't stored."]} />
      </BehindPart>) } satisfies BehindRow] : []),
    ...(f ? [{ id: "x-falls", name: "Deepest fall, last 3 years", tab: "Past falls", count: f.result?.episodes?.length ?? 0, what: "each fall of 5% or more, its low and when it was made up", csv: { name: "holdings falls", columns: epCols, rows: f.result?.episodes ?? [] }, body: () => <FallPart f={f} rs={rs} /> } satisfies BehindRow] : []),
    ...(x.flags_themes ? themeRows(x.flags_themes) : []),
    { id: "x-made", name: "How these figures are made", what: "the line, the index beside it and the falls", body: () => (
      <HowMade>
        <p>{x.method}</p>
        <p>The line follows what you held on each day at that day's closing price, and ends at the value My Holdings shows now. A stock whose uploaded trades add up to what you hold follows those trades; any other stands from the day you saved it, at its cost. A fund follows its statement, at its daily NAVs where they are kept and otherwise at the NAV of its last transaction. The index line buys and sells the index with the same money on the same days, dividends you stored included.</p>
        <p>With an account picked, only what you still hold there is counted, since a sold stock belongs to no account any more. A part of the time starts from what was held on its first day and ends at what was held on its last.</p>
        <p>"How far under its best" sets aside money you put in or took out, so a sale is never drawn as a fall.</p>
        <p>Facts from your own stored holdings, trades and funds. Nothing here is investment advice, and only you can see it.</p>
      </HowMade>) },
  ];
}

export default XrayTab;
