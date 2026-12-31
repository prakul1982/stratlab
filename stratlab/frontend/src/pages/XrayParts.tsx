import { useMemo, useState, type CSSProperties, type FormEvent, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { arrowOf, dateOnly, inr, money, pctPlain, signCls } from "../lib/format";
import type { HoldRow } from "../lib/holdingsPicture";
import { marketOf } from "../lib/holdingsPicture";
import { apartFor, barOf, fdRate, pickedOf, toggledVs, XRAY_VIEW, XRAY_VS, type Apart, type Moved, type XrayBlock } from "../lib/xrayPage";
import { CsvButton, DataTable, EmptyState, Notes, type Column } from "../components/kit";
import { BoxRow, FallBars, FigureTiles, IndexBars, Rows, SplitBar, Tag, Turn, PARTS, type Tint } from "../components/kit/blocks";
import { BehindPart, HowMade, type BehindRow } from "../components/viz";
import { themeRows, themeShares, THEME_COLS, FLAG_COLS, CHANGE_COLS, changeLines, type FlagsThemes } from "./XrayThemes";

/* Everything under the X-ray's picture, as approved on 29 Dec 2026: the return beside each index, the largest holdings, what it is made of, past falls, the funds, the filings and
 * what changed stand open; each one's full table is a box. Every figure is the server's (backend/app/xray.py). */
type Line = { key: string; name: string; value: number; direct: number; via: { fund: string; value: number }[]; kind: string; pct: number | null; rank: number };
type Share = { name: string; value: number; pct: number | null; holdings?: string[] };
type Pair = { a: string; b: string; overlap_pct: number | null; as_of: string | null };
type Episode = { fall_pct: number; peak: string; trough: string; recovered: string | null; peak_value: number; trough_value: number };
type FundLine = { name: string; value: number; equity: boolean; stored: boolean; as_of: string | null };
type Fall = { episodes?: Episode[]; fall_pct: number; peak: string; trough: string; peak_value: number; trough_value: number; recovered: string | null; from: string; to: string; days: number };
export type Xray = {
  as_of: string; full: boolean; level: "free" | "basic" | "pro"; plan: string; plan_pro: string; method: string; how: string[]; usd_inr: number | null;
  xirr: { india: XrayBlock | null; us: XrayBlock | null; empty: boolean };
  concentration?: { total: number; top5: { n: number; pct: number | null; value: number }; top10: { n: number; pct: number | null; value: number }; holdings: Line[];
    note: string | null; look_through: boolean; largest: { name: string; pct: number | null; value: number } | null; funds: FundLine[]; funds_single: number; funds_looked_through: number; us_left_out: string[] };
  mix?: { sector: Share[]; size: Share[]; size_known: boolean; size_basis: string; funds: Share[]; funds_basis: string };
  overlap?: { pairs: Pair[]; funds: number; note: string | null };
  fall?: { result: Fall | null; stocks: number; left_out: string[]; funds_left_out: string[]; since: string; note: string };
  flags_themes?: FlagsThemes | null;      // cdeck4a: themes, checks of the filings (their audience only) and what changed
};
type View = typeof XRAY_VIEW;

export const SIZE: Record<string, string> = { Large: "Large (NIFTY 50)", Mid: "Mid (Midcap 150)", Small: "Small (Smallcap 250)" };
const css = (o: Record<string, string | number>) => o as CSSProperties;
const share = (v: number | null | undefined, dp = 1) => (v == null ? "–" : pctPlain(v, dp)), rate = (v: number | null | undefined) => (v == null ? "–" : pctPlain(v * 100, 1));
const n = (k: number, one: string) => `${k} ${one}${k === 1 ? "" : "s"}`;
/** A change in points or percent in the house colours: ▲ green, ▼ red, with the sign in the words. */
function Move({ v, text }: { v: number | null | undefined; text: string }) {
  if (v == null) return <>–</>;
  const a = arrowOf(v, text);
  return <span className={signCls(v, text)}>{a ? `${a} ` : ""}{text}</span>;
}

// ---------- the return beside each index ----------
type XRow = { id: string; market: string; name: string; rate: number | null; gap: number | null; basis: string; isYou: boolean };
const blockRows = (b: XrayBlock, market: string): XRow[] => [{ id: "you", market, name: "Your cash flows", rate: b.xirr, gap: null, basis: `${b.flows} dated cash flows`, isYou: true },
  ...b.index.map((i) => ({ id: i.key, market, name: `Same flows in the ${i.name}`, rate: i.xirr, gap: i.gap_pp, basis: i.starts ? `Its closes begin on ${dateOnly(i.starts)}, after your first buy` : i.available ? i.label : "No index prices could be read", isYou: false }))];
const X_COLS: Column<XRow>[] = [
  { key: "m", header: "Market", csvOnly: true, cell: (r) => r.market },
  { key: "n", header: "What", rowHeader: true, wrap: true, cell: (r) => r.name, sortValue: (r) => r.name },
  { key: "r", header: "XIRR a year", numeric: true, cell: (r) => rate(r.rate), sortValue: (r) => r.rate, csv: (r) => (r.rate == null ? null : Math.round(r.rate * 1000) / 10) },
  { key: "g", header: "You vs it", numeric: true, info: "Your XIRR minus the index's, in percentage points. ▲ means you earned more on the same dates.",
    cell: (r) => (r.isYou ? "" : <Move v={r.gap} text={r.gap == null ? "–" : `${Math.abs(r.gap).toFixed(1)} pts`} />), sortValue: (r) => r.gap, csv: (r) => r.gap },
  { key: "b", header: "Basis", wrap: true, cell: (r) => <span className="k-note">{r.basis}</span>, sortValue: (r) => r.basis, csv: (r) => r.basis },
];
const APART_COLS: Column<Apart>[] = [
  { key: "n", header: "What", rowHeader: true, cell: (r) => r.name },
  { key: "r", header: "Return a year", numeric: true, cell: (r) => rate(r.xirr), csv: (r) => (r.xirr == null ? null : Math.round(r.xirr * 1000) / 10) },
  { key: "i", header: "Same money in", cell: (r) => r.index.name },
  { key: "x", header: "It earned a year", numeric: true, cell: (r) => (r.index.starts ? `closes from ${dateOnly(r.index.starts)}` : rate(r.index.xirr)), csv: (r) => (r.index.xirr == null ? null : Math.round(r.index.xirr * 1000) / 10) },
  { key: "g", header: "You vs it", numeric: true, cell: (r) => <Move v={r.index.gap_pp} text={r.index.gap_pp == null ? "–" : `${Math.abs(r.index.gap_pp).toFixed(1)} pts`} />, csv: (r) => r.index.gap_pp },
];
const MOVE_COLS: Column<Moved>[] = [
  { key: "d", header: "Date", rowHeader: true, cell: (r) => dateOnly(r.day), sortValue: (r) => r.day, csv: (r) => r.day },
  { key: "w", header: "What", cell: (r) => r.what, sortValue: (r) => r.what },
  { key: "n", header: "Which", wrap: true, cell: (r) => r.name, sortValue: (r) => r.name },
  { key: "a", header: "Amount", numeric: true, cell: (r) => <Move v={r.amount} text={`${r.amount > 0 ? "+" : r.amount < 0 ? "−" : ""}${r.currency === "USD" ? money(Math.abs(r.amount), "USD") : inr(Math.abs(r.amount))}`} />, sortValue: (r) => r.amount, csv: (r) => r.amount },
  { key: "c", header: "Currency", csvOnly: true, cell: (r) => r.currency },
];

/** What a return is held against: the indices by group, each a tick; a fixed deposit with the reader's own rate. */
function Against({ f, set, us }: { f: View; set: (v: Partial<View>) => void; us: boolean }) {
  const all = [...XRAY_VS.IN, ...(us ? XRAY_VS.US : [])], on = new Set([...pickedOf(f, "IN"), ...pickedOf(f, "US")]), groups = [...new Set(all.map((o) => o.group))];
  const [typed, setTyped] = useState(String(fdRate(f.xr))), bad = !(Number(typed) > 0 && Number(typed) <= 20);
  const keep = (e?: FormEvent) => { e?.preventDefault(); if (!bad) set({ xr: String(fdRate(typed)) }); };
  return (
    <div className="xr-against" role="group" aria-label="Compare with" id="xr-against" data-testid="xray-against">
      <p className="xr-against-top"><b>Compare with</b><span className="k-note">{pickedOf(f, "IN").length + (us ? pickedOf(f, "US").length : 0)} picked</span></p>
      <div className="xr-groups">{groups.map((g) => (
        <fieldset key={g}><legend>{g}</legend>{all.filter((o) => o.group === g).map((o) => (o.value === "fd" ? (
          <form key="fd" className="xr-fd" onSubmit={keep}><label className="k-check"><input type="checkbox" checked={on.has("fd")} onChange={() => set(toggledVs(f, "fd"))} />{o.label}</label>
            <input className="k-input" inputMode="decimal" aria-label="The deposit's rate a year, percent" aria-invalid={bad || undefined} value={typed} onChange={(e) => setTyped(e.target.value)} onBlur={() => keep()} /><span aria-hidden="true">%</span></form>)
          : <label key={o.value} className="k-check"><input type="checkbox" checked={on.has(o.value)} onChange={() => set(toggledVs(f, o.value))} />{o.label}</label>))}
          {g === "Outside shares" && bad && <p className="k-note k-down" role="alert">A rate above 0 and up to 20.</p>}</fieldset>))}</div>
    </div>);
}

function ReturnPart({ x, f, set, stale }: { x: Xray; f: View; set: (v: Partial<View>) => void; stale: boolean }) {
  const { india, us, empty } = x.xirr, [open, setOpen] = useState(false), many = pickedOf(f, "IN").length + (us ? pickedOf(f, "US").length : 0);
  const bars = (b: XrayBlock) => [{ id: "you", name: "Your money", value: b.xirr == null ? null : b.xirr * 100, text: rate(b.xirr), own: true, tag: <span className="xr-year">a year</span> },
    ...[...b.index].sort((p, q) => (q.xirr ?? -9) - (p.xirr ?? -9)).map((i) => ({ id: i.key, name: i.name, value: i.xirr == null ? null : i.xirr * 100, text: rate(i.xirr),
      tag: i.starts ? <Tag>closes from {dateOnly(i.starts)}</Tag> : !i.available ? <Tag>no prices could be read</Tag> : i.gap_pp == null ? <Tag>not worked out</Tag> : <Tag tint={i.gap_pp > 0 ? "green" : i.gap_pp < 0 ? "red" : "grey"}>{`you: ${i.gap_pp > 0 ? "+" : i.gap_pp < 0 ? "−" : ""}${Math.abs(i.gap_pp).toFixed(1)} points`}</Tag> }))];
  const labels = [...new Set([...(india?.index ?? []), ...(us?.index ?? [])].filter((i) => i.available).map((i) => i.label))], late = [...(india?.index ?? []), ...(us?.index ?? [])].filter((i) => i.starts);
  return (
    <BehindPart label="Your yearly return against each index" stale={stale} tools={<button type="button" className="viz-pick" aria-expanded={open} aria-controls="xr-against" onClick={() => setOpen(!open)} data-testid="xray-vs"><span className="viz-pick-k">Compare with</span><span className="viz-pick-v">{many}</span><Turn /></button>}>
      <div className="xr-return" data-open={open ? "" : undefined}>
        <div className="xr-return-list">
          {empty && <EmptyState title="No dated cash flows to work from yet">Upload your broker's tradebook (Tax report) or a mutual fund statement, or save your holdings, and your XIRR appears here beside the index's.</EmptyState>}
          {india && <section className="xr-block" aria-label="India" data-testid="xirr-india">
            {us && <h3 className="k-sub">India, in rupees</h3>}
            {india.short ? <p className="k-note">Your cash flows span {india.days} days; a yearly rate over under 30 days isn't worked out.</p> : <IndexBars label="Your return a year beside each index, India" rows={bars(india)} testId="xray-bars-in" />}
            <p className="k-note">From {dateOnly(india.from)} to {dateOnly(india.to)} ({india.days.toLocaleString("en-IN")} days), {india.flows} dated cash flows.{india.covers && ` Counted: ${n(india.covers.stocks_trades, "stock")} from your tradebooks, ${india.covers.stocks_saved} at their cost on the day saved, ${n(india.covers.funds, "mutual fund")}, ${n(india.covers.dividends ?? 0, "stock")} with stored dividends.`}{india.covers && india.covers.stocks_left_out.length > 0 && ` Left out (the files don't add up): ${india.covers.stocks_left_out.join(", ")}.`}{(india.covers?.stocks_no_cost ?? []).length > 0 && ` Left out (no average price saved; add it under Positions, Edit): ${india.covers!.stocks_no_cost!.join(", ")}.`}{india.covers && india.covers.funds_left_out.length > 0 && ` Funds left out (no cost or NAV): ${india.covers.funds_left_out.join(", ")}.`}</p>
          </section>}
          {us && <section className="xr-block" aria-label="US" data-testid="xirr-us">
            <h3 className="k-sub">US, in dollars</h3>
            {us.short ? <p className="k-note">Your US holdings were saved {us.days} days ago; a yearly rate over under 30 days isn't worked out.</p> : <IndexBars label="Your return a year beside each index, US" rows={bars(us)} testId="xray-bars-us" />}
            <p className="k-note">From {dateOnly(us.from)} to {dateOnly(us.to)}. {us.note}</p>
          </section>}
          <Notes items={[`${x.method} As of ${dateOnly(x.as_of)}.`, ...(late.length ? [`${late.map((i) => i.name).join(", ")}: the stored closes begin after your first buy, so no figure is given. A period that starts later compares ${late.length === 1 ? "it" : "them"}.`] : []), ...labels]} />
        </div>
        {open && <Against f={f} set={set} us={!!us} />}
      </div>
    </BehindPart>);
}

const shortFund = (s: string) => s.replace(/\s*-\s*(Direct|Regular).*$/i, "").replace(/\s+Fund$/i, "");
/** Fund names without their plan, for the bars and the grid; two plans of one fund keep their whole names. The full tables always hold the whole name. */
function shortNames(names: string[]): (s: string) => string {
  const seen = new Map<string, number>(); for (const s of new Set(names)) seen.set(shortFund(s), (seen.get(shortFund(s)) ?? 0) + 1);
  return (s) => (seen.get(shortFund(s)) === 1 ? shortFund(s) : s);
}

// ---------- the largest holdings ----------
const lineCols = (rs: (v: number) => string): Column<Line>[] => [
  { key: "k", header: "#", numeric: true, cell: (r) => r.rank, sortValue: (r) => r.rank },
  { key: "n", header: "Holding", rowHeader: true, wrap: true, cell: (r) => <>{r.name}{r.kind === "fund" && <span className="k-note"> · fund, one line</span>}{r.via.length > 0 && <span className="k-note"> · incl. via {r.via.map((v) => v.fund).join(", ")}</span>}</>, sortValue: (r) => r.name, csv: (r) => r.name },
  { key: "v", header: "Value", numeric: true, cell: (r) => rs(r.value), sortValue: (r) => r.value, csv: (r) => r.value, csvHeader: "Value (₹)" },
  { key: "d", header: "Direct", numeric: true, cell: (r) => (r.kind === "fund" ? "–" : inr(Math.round(r.direct))), sortValue: (r) => r.direct, csv: (r) => (r.kind === "fund" ? null : r.direct), csvHeader: "Held directly (₹)" },
  { key: "t", header: "Through funds", numeric: true, cell: (r) => (r.kind === "fund" ? "–" : inr(Math.round(r.via.reduce((a, v) => a + v.value, 0)))), sortValue: (r) => r.via.reduce((a, v) => a + v.value, 0), csv: (r) => r.via.reduce((a, v) => a + v.value, 0), csvHeader: "Through funds (₹)" },
  { key: "p", header: "Share", numeric: true, cell: (r) => share(r.pct, 1), sortValue: (r) => r.pct, csv: (r) => r.pct, csvHeader: "Share (%)" },
];

function LargestPart({ c, usOnes }: { c: NonNullable<Xray["concentration"]>; usOnes: Set<string> }) {
  const short = shortNames(c.holdings.filter((h) => h.kind === "fund").map((h) => h.name));
  return (
    <BehindPart label="Your largest holdings">
      <FigureTiles label="How much the largest hold" cols={3} tiles={[
        { label: "Top 5 holdings", value: share(c.top5.pct, 1), note: `${n(c.top5.n, "holding")}, ${inr(Math.round(c.top5.value))}` },
        { label: "Top 10 holdings", value: share(c.top10.pct, 1), note: `${n(c.top10.n, "holding")}, ${inr(Math.round(c.top10.value))}` },
        { label: "Largest stock", value: c.largest ? share(c.largest.pct, 1) : "–", note: c.largest ? `${c.largest.name}, ${inr(Math.round(c.largest.value))}` : "No stocks held directly" }]} />
      {c.holdings.length ? <div className="xr-ranked"><IndexBars label="Your largest holdings, largest first" testId="xray-largest" scroll={c.holdings.length > 10 ? 480 : undefined} rows={c.holdings.map((h) => ({ id: h.key, name: <><i className="xr-rank">{h.rank}</i>{h.kind === "fund" ? <span title={h.name}>{short(h.name)}</span> : h.name}</>,
        sub: h.kind === "fund" ? "fund, one line" : h.via.length ? <span title={`via ${h.via.map((v) => v.fund).join(", ")}`}>{`${inr(Math.round(h.via.reduce((a, v) => a + v.value, 0)))} of it through ${n(h.via.length, "fund")}`}</span> : undefined,
        value: h.value, text: share(h.pct, 1), tag: <span className="xr-year">{inr(Math.round(h.value))}</span>, tint: h.kind === "fund" ? "purple" as const : usOnes.has(h.key) ? "teal" as const : "blue" as const }))} /></div> : <p className="k-note">No holdings with a value yet.</p>}
      <Notes items={[
        c.note ?? (c.funds_looked_through ? `The stocks inside ${n(c.funds_looked_through, "equity fund")} are added to the same company's line, from each fund's latest monthly portfolio disclosure.` : "No mutual funds in this portfolio."),
        ...(c.us_left_out.length ? [`US stocks (${c.us_left_out.join(", ")}) are left out: there is no dollar rate to convert them to rupees right now.`] : []),
        "A share is of everything held that has a value, stocks and funds together; US stocks are in rupees at today's rate.",
      ]} />
    </BehindPart>);
}

// ---------- what it is made of ----------
const shareCols = (head: string): Column<Share>[] => [
  { key: "n", header: head, rowHeader: true, wrap: true, cell: (r) => r.name, sortValue: (r) => r.name },
  { key: "v", header: "Value (₹)", csvOnly: true, cell: (r) => r.value, csv: (r) => r.value },
  { key: "p", header: "Share", numeric: true, cell: (r) => share(r.pct, 1), sortValue: (r) => r.pct, csv: (r) => r.pct, csvHeader: "Share (%)" },
  { key: "h", header: "Your holdings in it", csvOnly: true, cell: (r) => (r.holdings ?? []).join(", "), csv: (r) => (r.holdings ?? []).join(", ") },
];
const APART = /^(Not in these|In no theme|Not classified|\d+ others)/;
/** One mix: its bar with the largest five and the others; a press lists every part with what is held in it. */
function Mix({ id, name, rows, note, none, csvName, head, line }: { id: string; name: string; rows: Share[]; note?: string; none?: string; csvName: string; head: string; line?: (r: Share) => ReactNode }) {
  const [open, setOpen] = useState(false), bar = barOf(rows), tint = new Map(bar.map((b, i) => [b.name, (APART.test(b.name) ? "grey" : PARTS[i % PARTS.length]) as Tint]));
  if (none || !bar.length) return <BoxRow id={id} testId={id} name={name} below={note ? <p className="k-note xr-flat">{note}</p> : undefined}>{none ?? "Nothing to show."}</BoxRow>;
  return (
    <BoxRow id={id} testId={id} name={name} onOpen={() => setOpen(!open)} open={open} on={open} value="" under={<Turn />} below={<div className="xr-mix">
      <div className="xr-mix-bar"><SplitBar label={name} parts={bar.map((b) => ({ id: b.name, name: SIZE[b.name] ?? b.name, value: b.pct, tint: tint.get(b.name) }))} />
        <ul className="xr-key" aria-label={`${name}, the largest`}>{bar.map((b) => <li key={b.name}><i className="kb-dot" data-tint={tint.get(b.name)} aria-hidden="true" />{SIZE[b.name] ?? b.name} <b>{share(b.pct, 1)}</b></li>)}</ul></div>
      {open && <>
        <Rows label={`${name}, every one`} scroll={rows.length > 6 ? 420 : undefined}>{rows.map((r) => (
          <BoxRow key={r.name} lead={<i className="kb-dot" data-tint={tint.get(r.name) ?? "grey"} aria-hidden="true" />} name={SIZE[r.name] ?? r.name} value={share(r.pct, 1)} under={inr(Math.round(r.value))}>{line ? line(r) : (r.holdings ?? []).join(", ") || undefined}</BoxRow>))}</Rows>
        {note && <p className="k-note xr-flat">{note}</p>}
        <span><CsvButton name={csvName} label={name} columns={shareCols(head)} rows={rows} /></span></>}
    </div>} />);
}

function MadeOfPart({ x }: { x: Xray }) {
  const m = x.mix!, t = x.flags_themes?.themes, themes = t ? themeShares(t) : null;
  return (
    <BehindPart label="What it is made of">
      <div className="xr-mixes">
        <Mix id="x-sectors" name="Sectors" rows={m.sector} note="Stocks and ETFs, by value." csvName="holdings sector mix" head="Sector" />
        <Mix id="x-size" name="Size of your Indian stocks" rows={m.size} note={m.size_basis} none={m.size_known ? m.size.length ? undefined : "No Indian stocks held directly." : "The index lists that size is read from aren't stored yet, so the size mix isn't shown."} csvName="holdings size mix" head="Size" />
        <Mix id="x-kinds" name="Funds, by category" rows={m.funds} note={m.funds_basis} none={m.funds.length ? undefined : "No mutual funds in your statement."} csvName="holdings funds by category" head="Category" />
        {t && <Mix id="x-theme-bar" name="Themes" rows={themes!} note={[t.note, ...(t.more ? [`${n(t.more, "more theme")} not listed.`] : [])].join(" ")} none={themes!.length ? undefined : "No stocks to place in themes."} csvName="holdings by theme" head="Theme"
          line={(r) => { const got = t.themes.find((q) => q.theme === r.name); return got ? got.holdings.map((h, i) => <span key={h.symbol}>{i ? ", " : ""}<Link to={h.url}>{h.name}</Link></span>) : undefined; }} />}
      </div>
    </BehindPart>);
}

// ---------- past falls ----------
const epCols: Column<Episode>[] = [
  { key: "f", header: "Fall", numeric: true, rowHeader: true, cell: (e) => <Move v={e.fall_pct} text={`${Math.abs(e.fall_pct).toFixed(1)}%`} />, sortValue: (e) => e.fall_pct, csv: (e) => e.fall_pct, csvHeader: "Fall (%)" },
  { key: "p", header: "Peak", cell: (e) => dateOnly(e.peak), sortValue: (e) => e.peak, csv: (e) => e.peak },
  { key: "t", header: "Low", cell: (e) => dateOnly(e.trough), sortValue: (e) => e.trough, csv: (e) => e.trough },
  { key: "r", header: "Back above the peak", cell: (e) => (e.recovered ? dateOnly(e.recovered) : "Not yet"), sortValue: (e) => e.recovered ?? "9999", csv: (e) => e.recovered ?? "Not yet" },
  { key: "a", header: "Worth at the peak", numeric: true, cell: (e) => inr(Math.round(e.peak_value)), sortValue: (e) => e.peak_value, csv: (e) => e.peak_value, csvHeader: "Worth at the peak (₹)" },
  { key: "z", header: "Worth at the low", numeric: true, cell: (e) => inr(Math.round(e.trough_value)), sortValue: (e) => e.trough_value, csv: (e) => e.trough_value, csvHeader: "Worth at the low (₹)" },
];
const monthOf = (d: string) => dateOnly(d).split(" ").slice(1).join(" ");
const between = (a: string, b: string) => (monthOf(a) === monthOf(b) ? monthOf(b) : a.slice(0, 4) === b.slice(0, 4) ? `${monthOf(a).split(" ")[0]} to ${monthOf(b)}` : `${monthOf(a)} to ${monthOf(b)}`);

/** The falls at the shares held today: another sum than the strip under the line, so it has another name (both were "Worst fall"; since 30 Dec 2026 each says what it covers: the shares as you held them, and today's shares all along). */
function FallPart({ f, rs }: { f: NonNullable<Xray["fall"]>; rs: (v: number) => string }) {
  const r = f.result, eps = r?.episodes ?? [];
  return (
    <BehindPart label="Past falls">
      <p className="k-note">5% or more since {dateOnly(f.since)}, at the shares you hold today. The strip under the line above follows the shares you held on each day instead, so the two can differ.</p>
      {eps.length > 0 && <FallBars label="Your holdings' past falls" testId="xray-falls" falls={eps.map((e, i) => ({ id: e.peak, name: "", depth: Math.abs(e.fall_pct), text: `−${Math.abs(e.fall_pct).toFixed(1)}%`, from: between(e.peak, e.trough), back: e.recovered ? `back by ${monthOf(e.recovered)}` : "not made up yet", key: i }))} />}
      {!r ? <p className="k-note">Not enough price history for your holdings to work out a fall.</p>
        : r.fall_pct === 0 ? <p className="k-note">No fall in this period.</p>
          : <FigureTiles label="The largest of them" cols={3} tiles={[{ label: "Largest fall at today's shares", value: `−${Math.abs(r.fall_pct).toFixed(1)}%`, tone: "down", note: `${rs(r.peak_value)} to ${rs(r.trough_value)}` }, { label: "From its peak on", value: dateOnly(r.peak) },
            { label: "To its low on", value: dateOnly(r.trough), note: r.recovered ? `Back above the peak on ${dateOnly(r.recovered)}` : "Not back above the peak yet" }]} />}
      <Notes items={[f.note, `${n(f.stocks, "stock")} counted.${f.left_out.length ? ` No price history for ${f.left_out.join(", ")}.` : ""}${f.funds_left_out.length ? ` Funds left out: ${f.funds_left_out.join(", ")}.` : ""}`]} />
    </BehindPart>);
}

// ---------- the funds and how much they repeat ----------
const fundCols = (rs: (v: number) => string, through: boolean, plan: string): Column<FundLine>[] => [
  { key: "n", header: "Fund", rowHeader: true, wrap: true, cell: (r) => r.name, sortValue: (r) => r.name },
  { key: "v", header: "Value", numeric: true, cell: (r) => rs(r.value), sortValue: (r) => r.value, csv: (r) => r.value, csvHeader: "Value (₹)" },
  { key: "s", header: "Its holdings", wrap: true, sortValue: (r) => (r.stored ? 1 : 0), cell: (r) => fundSaid(r, through, plan), csv: (r) => fundSaid(r, through, plan) },
];
const fundSaid = (r: FundLine, through: boolean, plan: string) => (!r.equity ? "Not an equity fund: kept as one line" : !through ? `Look-through is on ${plan}` : r.stored ? `Its own shares are added to yours${r.as_of ? `, list of ${dateOnly(r.as_of)}` : ""}` : "Its list isn't stored: kept as one line");
const pairCols: Column<Pair>[] = [
  { key: "a", header: "Fund", rowHeader: true, wrap: true, cell: (r) => r.a, sortValue: (r) => r.a },
  { key: "b", header: "and fund", wrap: true, cell: (r) => r.b, sortValue: (r) => r.b },
  { key: "o", header: "Overlap", numeric: true, cell: (r) => (r.overlap_pct == null ? "not available" : share(r.overlap_pct, 1)), sortValue: (r) => r.overlap_pct, csv: (r) => r.overlap_pct, csvHeader: "Overlap (%)" },
  { key: "d", header: "Disclosures of", cell: (r) => (r.as_of ? dateOnly(r.as_of) : "–"), sortValue: (r) => r.as_of, csv: (r) => r.as_of },
];

/** Two funds as two circles that share as much as the funds do. */
function Twins({ p }: { p: Pair }) {
  const v = p.overlap_pct ?? 0, d = apartFor(v) * 70, w = 140 + d + 8, a = 74, b = 74 + d;
  return (
    <figure className="xr-twins" data-testid="xray-twins" role="img" aria-label={p.overlap_pct == null ? `${p.a} and ${p.b}: how much they share is not available` : `${p.a} and ${p.b}: ${share(v, 1)} of what they hold is the same`}>
      {p.overlap_pct == null ? null : <svg viewBox={`0 0 ${w} 148`} aria-hidden="true"><circle cx={a} cy="74" r="70" className="a" /><circle cx={b} cy="74" r="70" className="b" />{v >= 12 && <text x={(a + b) / 2} y="80" textAnchor="middle">{share(v, 0)}</text>}</svg>}
      <figcaption><b>{p.overlap_pct == null ? "Not available" : `${share(v, 1)} the same`}</b>{p.as_of && <span className="k-note"> lists of {dateOnly(p.as_of)}</span>}</figcaption>
    </figure>);
}
/** Three funds or more: every pair in a grid, the darker the more it repeats. */
function PairGrid({ pairs }: { pairs: Pair[] }) {
  const names = [...new Set(pairs.flatMap((p) => [p.a, p.b]))], short = shortNames(names), at = (a: string, b: string) => pairs.find((p) => (p.a === a && p.b === b) || (p.a === b && p.b === a));
  return (
    <div className="xr-grid-box" tabIndex={0} role="group" aria-label="How much each pair of funds repeats"><table className="xr-grid" data-testid="xray-pairs">
      <thead><tr><td />{names.slice(1).map((b, i) => <th key={b} scope="col" title={b}>{i + 2}</th>)}</tr></thead>
      <tbody>{names.slice(0, -1).map((a, i) => <tr key={a}><th scope="row" title={a}><i>{i + 1}</i>{short(a)}</th>{names.slice(1).map((b, j) => { const p = j >= i ? at(a, b) : undefined; return <td key={b} title={p ? `${a} and ${b}` : undefined} data-none={p && p.overlap_pct == null ? "" : undefined} data-off={p ? undefined : ""} style={p?.overlap_pct != null ? css({ "--o": `${Math.min(85, p.overlap_pct * 1.2)}%` }) : undefined}>{!p ? "" : p.overlap_pct == null ? <span title="not available">n/a</span> : share(p.overlap_pct, 0)}</td>; })}</tr>)}
        <tr><th scope="row" title={names[names.length - 1]}><i>{names.length}</i>{short(names[names.length - 1])}</th>{names.slice(1).map((b) => <td key={b} data-off="" />)}</tr></tbody>
    </table></div>);
}

function FundsPart({ x, rs }: { x: Xray; rs: (v: number) => string }) {
  const c = x.concentration!, o = x.overlap, short = shortNames(c.funds.map((q) => q.name)), two = o?.pairs.length === 1 ? o.pairs[0] : null, tintOf = (name: string): Tint => (two ? (name === two.a ? "blue" : name === two.b ? "purple" : "grey") : "purple");
  return (
    <BehindPart label="Your funds and how much they repeat">
      {o && (o.pairs.length === 0 ? <p className="k-note">{o.funds < 2 ? "Overlap needs two or more equity funds in your mutual fund statement." : "No pairs to compare."}</p> : two ? <Twins p={two} /> : <PairGrid pairs={o.pairs} />)}
      {c.funds.length ? <Rows label="Your funds and whose own shares are counted" scroll={c.funds.length > 5 ? 400 : undefined} testId="xray-funds">{c.funds.map((r) => (
        <BoxRow key={r.name} lead={<i className="kb-dot" data-tint={tintOf(r.name)} aria-hidden="true" />} name={<span title={r.name}>{short(r.name)}</span>} value={inr(Math.round(r.value))} under={rs(r.value).match(/about [^)]*/)?.[0]}>{fundSaid(r, c.look_through, x.plan)}</BoxRow>))}</Rows> : <p className="k-note">No mutual funds in your statement.</p>}
      {o && <Notes items={[o.note ?? "Overlap is, for each stock both funds hold, the smaller of its two weights, added up.", "Not available (n/a) means a fund's monthly portfolio disclosure isn't stored."]} />}
      {!o && <Notes items={[`How much each pair of your funds repeats is on the ${x.plan_pro} plan.`]} />}
    </BehindPart>);
}

/** The tables the page holds, for its CSV report: the parts' own, whether their box is open or not. */
export type ReportPart = { name: string; columns: Column<never>[]; rows: never[] };
export function tablesOf(x: Xray): ReportPart[] {
  const c = x.concentration, m = x.mix, t = x.flags_themes, plain = (v: number) => inr(v), part = <R,>(name: string, columns: Column<R>[], rows: R[]) => (rows.length ? [{ name, columns: columns as unknown as Column<never>[], rows: rows as never[] }] : []);
  const blocks = [...(x.xirr.india && !x.xirr.india.short ? blockRows(x.xirr.india, "India") : []), ...(x.xirr.us && !x.xirr.us.short ? blockRows(x.xirr.us, "US") : [])];
  return [...part("Your XIRR against the index", X_COLS, blocks), ...part("Shares and funds apart", APART_COLS, x.xirr.india?.apart ?? []), ...(c ? part("Your largest holdings", lineCols(plain), c.holdings) : []),
    ...(m ? [...part("Sector mix", shareCols("Sector"), m.sector), ...part("Size of your Indian stocks", shareCols("Size"), m.size), ...part("Your mutual funds by SEBI category", shareCols("Category"), m.funds)] : []),
    ...(c ? part("Your funds and their stored holdings", fundCols(plain, c.look_through, x.plan), c.funds) : []), ...(x.overlap ? part("Fund overlap", pairCols, x.overlap.pairs) : []), ...part("Past falls", epCols, x.fall?.result?.episodes ?? []),
    ...(t ? [...part("Your stocks by theme", THEME_COLS, t.themes.themes), ...part("What the filings show", FLAG_COLS, t.flags?.holdings ?? []), ...part("What changed since the last deck", CHANGE_COLS, changeLines(t.changes.cards))] : []),
    ...part("Your cash flows", MOVE_COLS, [...(x.xirr.india?.moves ?? []), ...(x.xirr.us?.moves ?? [])])];
}

/** Everything under the picture: what the page is for stands open, each part's full table is a box. */
export function useParts(x: Xray | null, rs: (v: number) => string, f: View, set: (v: Partial<View>) => void, rows: HoldRow[], stale: boolean): BehindRow[] {
  const usOnes = useMemo(() => new Set(rows.filter((r) => marketOf(r) === "US").map((r) => r.symbol.toUpperCase())), [rows]);
  return useMemo(() => (x ? partsOf(x, rs, f, set, usOnes, stale) : []), [x, rs, f, set, usOnes, stale]);
}
function partsOf(x: Xray, rs: (v: number) => string, f: View, set: (v: Partial<View>) => void, usOnes: Set<string>, stale: boolean): BehindRow[] {
  const c = x.concentration, m = x.mix, o = x.overlap, fall = x.fall, ft = x.flags_themes, eps = fall?.result?.episodes ?? [], moves = [...(x.xirr.india?.moves ?? []), ...(x.xirr.us?.moves ?? [])], apart = x.xirr.india?.apart ?? [];
  const blocks = [...(x.xirr.india && !x.xirr.india.short ? blockRows(x.xirr.india, "India") : []), ...(x.xirr.us && !x.xirr.us.short ? blockRows(x.xirr.us, "US") : [])];
  const table = <R,>(id: string, name: string, what: string, icon: BehindRow["icon"], tint: Tint, columns: Column<R>[], list: R[], key: (r: R, i: number) => string, csvName: string, more?: ReactNode): BehindRow => ({ id, name, what, icon, tint, count: list.length, csv: { name: csvName, columns, rows: list },
    body: () => <BehindPart label={name}><DataTable label={name} columns={columns} rows={list} rowKey={(r) => key(r, list.indexOf(r))} />{more}</BehindPart> });
  return [
    { id: "x-return", open: "wide", name: "Your yearly return against each index", what: "the same money, on the same days", csv: { name: "holdings XIRR", columns: X_COLS, rows: blocks }, body: () => <ReturnPart x={x} f={f} set={set} stale={stale} /> },
    ...(c ? [{ id: "x-largest", open: "main", name: "Your largest holdings", count: c.holdings.length, now: c.holdings.length ? `Everything you hold is worth ${rs(c.total)}.` : undefined, what: "the top five, the top ten and each one's share", csv: { name: "largest holdings", columns: lineCols(rs), rows: c.holdings }, body: () => <LargestPart c={c} usOnes={usOnes} /> } satisfies BehindRow] : []),
    ...(m ? [{ id: "x-mix", open: "side", name: "What it is made of", what: "sectors, sizes, kinds of fund and themes; press one for all of it", body: () => <MadeOfPart x={x} /> } satisfies BehindRow] : []),
    ...(fall ? [{ id: "x-falls", open: "main", name: "Past falls", what: "each fall of 5% or more, its low and when it was made up", csv: { name: "holdings falls", columns: epCols, rows: eps }, body: () => <FallPart f={fall} rs={rs} /> } satisfies BehindRow] : []),
    ...(c ? [{ id: "x-funds", open: "side", name: "Your funds and how much they repeat", count: c.funds.length || null, what: "which funds' own shares are added to yours, and what each pair shares", csv: { name: "holdings funds", columns: fundCols(rs, c.look_through, x.plan), rows: c.funds }, body: () => <FundsPart x={x} rs={rs} /> } satisfies BehindRow] : []),
    ...(ft ? themeRows(ft) : []),
    ...(moves.length ? [table("x-flows", "Your cash flows", "the days money went in and out", "wallet", "blue", MOVE_COLS, moves, (r, i) => `${r.day}${r.what}${r.name}${i}`, "holdings cash flows", <p className="k-note">Your yearly return is worked out from these: money in with a minus, money out and today's worth with a plus.{x.xirr.india?.covers?.stocks_saved ? <> A stock with no uploaded trades stands at its cost on the day it was saved; <Link className="link" to="/tax-report">upload your tradebook</Link> and it follows the days you bought.</> : null}</p>)] : []),
    ...(blocks.length ? [{ id: "x-rates", name: "Yearly return, the full table", what: "each index with its basis; shares and funds apart", icon: "percent", tint: "blue", count: blocks.length, csv: { name: "holdings return table", columns: X_COLS, rows: blocks },
      body: () => (<BehindPart label="Yearly return, the full table">
        {(["India", "US"] as const).map((k) => { const list = blocks.filter((r) => r.market === k); return list.length > 0 && <DataTable key={k} label={`XIRR, ${k}`} columns={X_COLS} rows={list} rowKey={(r) => r.id} />; })}
        {apart.length > 0 && <><h3 className="k-sub">Shares and funds apart</h3><DataTable label="Shares and funds apart" columns={APART_COLS} rows={apart} rowKey={(r) => r.key} /></>}
      </BehindPart>) } satisfies BehindRow] : []),
    ...(c?.holdings.length ? [table("x-lines", "Largest holdings, the full table", "how much is held directly and how much through funds", "bars", "blue", lineCols(rs), c.holdings, (r) => r.key, "largest holdings")] : []),
    ...(eps.length ? [table("x-fall-rows", "Past falls, the full table", "peak, low, when it was made up, and the worth at each", "warn", "red", epCols, eps, (e) => e.peak, "holdings falls")] : []),
    ...(o?.pairs.length ? [table("x-overlap", "Fund overlap, every pair", "each pair of your equity funds, with whose lists were read", "scale", "purple", pairCols, o.pairs, (r) => `${r.a}|${r.b}`, "fund overlap", <Notes items={[o.note ?? "Overlap is, for each stock both funds hold, the smaller of its two weights, added up."]} />)] : []),
    ...(ft?.themes.themes.length ? [table("x-themes", "Themes, the full table", "and which of yours are in each", "layers", "gold", THEME_COLS, ft.themes.themes, (r) => r.theme, "holdings by theme", <Notes items={[ft.themes.note, ...(ft.themes.more ? [`${n(ft.themes.more, "more theme")} not listed.`] : [])]} />)] : []),
    { id: "x-made", name: "How these figures are made", what: "the line, the index beside it and the falls", body: () => <HowMade>{x.how.map((p) => <p key={p}>{p}</p>)}</HowMade> },
  ];
}
