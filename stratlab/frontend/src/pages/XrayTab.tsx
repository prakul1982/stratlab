import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../lib/api";
import { useApp } from "../lib/app";
import { dateOnly, inr, inrCompact, money, pct, pctPlain, signTone } from "../lib/format";
import type { HoldRow } from "../lib/holdingsPicture";
import { marketOf } from "../lib/holdingsPicture";
import { offeredRanges } from "../lib/range";
import { download as saveFile } from "../lib/share";
import { inrWithUsd, usdRate } from "../lib/usdAbout";
import { useEvenPairs } from "../lib/evenPairs";
import { useViewState } from "../lib/viewState";
import { accountsOf, aheadOf, bestAndWorst, drawn, LINES_MOST, lineQuery, pdfQuery, pickedOf, sameMoney, vsName, XRAY_ALLOWED, XRAY_LINES, XRAY_VIEW, XRAY_VS, xrayQuery, type XrayLine } from "../lib/xrayPage";
import { Card, EmptyState, ErrorState, PlanNote, Seg } from "../components/kit";
import { BoxRow } from "../components/kit/blocks";
import { Behind, cutSpan, FigureStrip, FilterBar, filterChips, isSpan, Key, Lines, parseCustom, Pick, PictureWait, RunColumns, ShareBars, spanName, ViewControls, type LineOf } from "../components/viz";
import { SIZE, tablesOf, useParts, type ReportPart, type Xray } from "./XrayParts";
import "./xray.css";

// Portfolio X-ray (feat110; Release 246, the calm rule): facts about the user's own stored holdings, trades and funds: no scores and no advice. The picture is what the
// shares were worth day by day beside the same money in the index (GET /holdings/xray/line, asked again for each choice in the filter row), how much the largest few
// carry, and the sizes. Everything the tab said before is under it. Your XIRR beside the index's, the line and the concentration of what you hold are on every plan; the
// look-through into funds is Basic's; how far under its best, fund overlap and the drawdown history are Pro's.
const share = (v: number | null | undefined, dp = 1) => (v == null ? "–" : pctPlain(v, dp));
const tone = (v: number | null | undefined) => (v ? (v > 0 ? "k-up" as const : "k-down" as const) : undefined);
const ALL = "all";
export function XrayTab({ rows, onReport }: { /** the page's own holdings */ rows: HoldRow[]; /** saves the CSV of every table (its names, columns and rows) */ onReport: (parts: ReportPart[], day: string) => void }) {
  const [x, setX] = useState<Xray | null>(null), [failed, setFailed] = useState(false), [tick, setTick] = useState(0);
  useEvenPairs();
  const { view: f, set } = useViewState("xray", XRAY_VIEW, XRAY_ALLOWED);
  const words = xrayQuery(f), [reading, setReading] = useState(false), { notify } = useApp(), [making, setMaking] = useState(false);
  const [whole, setWhole] = useState<XrayLine | null>(null), [line, setLine] = useState<XrayLine | null | "failed">(null), [asking, setAsking] = useState(false);
  useEffect(() => {
    let live = true;
    setFailed(false);
    setReading(true);
    api<Xray>(words).then((r) => { if (live) { setX(r); setReading(false); } }).catch(() => { if (live) { setFailed(true); setReading(false); } });
    return () => { live = false; };
  }, [tick, words]);

  const both = rows.some((r) => marketOf(r) === "US") && rows.some((r) => marketOf(r) === "IN"), market = both ? f.xm as "IN" | "US" : rows.length && rows.every((r) => marketOf(r) === "US") ? "US" : "IN";
  const accounts = useMemo(() => accountsOf(rows, market), [rows, market]), acct = accounts.some((a) => a.value === f.xa) ? f.xa : ALL;
  const list = pickedOf(f, market), vs = list.includes(f.xv) ? f.xv : list[0];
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
  const rs = useCallback((v: number) => inrWithUsd(Math.round(v), fx), [fx]), parts = useParts(x, rs, f, set, rows, reading);
  const pdf = async () => {
    setMaking(true);
    try { saveFile(await (await api<Response>(pdfQuery({ ...f, xa: acct }, market, cut, vs), { raw: true })).blob(), `stratlab-x-ray-${x!.as_of}.pdf`); } catch (e) { notify(e instanceof Error ? e.message : "The report couldn't be made just now."); } finally { setMaking(false); }
  };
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
      <Pick label="Compare with" value={vs} fallback={XRAY_VS[market][0].value} options={XRAY_VS[market].map((o) => (o.value === "fd" ? { ...o, label: vsName("fd", f.xr) } : o))} onChange={(xv) => set({ xv })} />
      <Pick label="Period" value={span} fallback={ALL} options={periods} onChange={(xp) => set({ xp })} disabled={times.length < 3} testId="xray-period" custom={times.length > 2 ? { kind: "dates", min: times[0], max: times[times.length - 1] } : undefined} />
      {market === "IN" && <Pick label="Funds" value={f.xf} fallback="yes" options={yes} onChange={(xf) => set({ xf })} />}
      {market === "IN" && <Pick label="Dividends" value={f.xd} fallback="yes" options={yes} onChange={(xd) => set({ xd })} />}
    </FilterBar>
  );
  return (
    <div className="k-stack" data-testid="xray">
      {filters}
      {!x || !line ? <Card className="viz-card"><div className="viz-part"><PictureWait high={1010} label="Reading your portfolio" /></div></Card>
        : <Picture x={x} d={line} stale={asking} rows={rows.filter((r) => marketOf(r) === market)} vs={vs} list={list} f={f} set={set} us={market === "US"} span={span} />}
      {x && <div className="xr-report"><BoxRow on icon="doc" tint="blue" name="Your X-ray report" testId="xray-report" actions={<>
        <button type="button" className="btn" disabled={making} onClick={() => void pdf()}>{making ? "Making the PDF…" : "Download PDF"}</button>
        <button type="button" className="btn quiet" title="Every table of the X-ray in one file, to open in a spreadsheet" onClick={() => onReport(tablesOf(x), x.as_of)}>CSV</button></>}>Every picture and table on this page in one clean report, for the filters picked, with the date on it.</BoxRow></div>}
      {x && <Behind page="xray" rows={parts} />}
    </div>
  );
}

function Picture({ x, d, stale, rows, vs, list, f, set, us, span }: { x: Xray; d: XrayLine | "failed"; stale: boolean; rows: HoldRow[]; vs: string; /** every index picked */ list: string[]; f: typeof XRAY_VIEW; set: (v: Partial<typeof XRAY_VIEW>) => void; us: boolean; span: string }) {
  const pro = x.level === "pro", c = x.concentration!, line = d === "failed" ? null : d, idx = line?.block?.index.find((i) => i.key === vs), name = vsName(vs, f.xr), same = sameMoney(vs, f.xr);
  const mine = line?.block?.xirr, fall = line?.deepest, strip = pro ? f.xu : f.xu === "best" ? "ahead" : f.xu;
  const cash = (v: number) => (us ? money(v, "USD") : inr(v)), mark = (v: number) => (us ? money(v, "USD") : inrCompact(v)), signed = (v: number) => `${v > 0 ? "+" : ""}${cash(v)}`;
  const got = useMemo(() => (line && line.days.length > 1 ? drawn(line, f.xl, vs) : null), [line, f.xl, vs]);
  // your own line, the index compared with, and the next two picked: every other one is in the list under the picture
  const others = [vs, ...list.filter((k) => k !== vs)].slice(0, LINES_MOST).filter((k) => line?.index.some((i) => i.key === k)), drawnIn = others.join();
  const lines = useMemo((): LineOf[] => (!got || !line ? [] : [{ id: "mine", name: "Your shares", text: "Your shares", values: got.mine, tone: "s1" },
    ...drawnIn.split(",").filter(Boolean).map((k): LineOf => { const words = sameMoney(k, f.xr); return { id: k, name: words, text: k === vs ? words : vsName(k, f.xr), values: drawn(line, f.xl, k).other!, tone: k === vs ? "ink" : TONES[drawnIn.split(",").filter((q) => q !== vs).indexOf(k)] }; })]), [got, line, drawnIn, vs, f.xl, f.xr]);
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
        { label: same, value: idx?.xirr == null ? "–" : pct(idx.xirr * 100, 1), tone: signTone(idx?.xirr), note: short ?? (idx?.starts ? `its closes begin on ${dateOnly(idx.starts)}, after your first buy` : idx && !idx.available ? "no index prices could be read" : idx && idx.xirr == null && mine != null ? "not worked out: you took out more than it would hold" : "on the same days") },
        { label: "Difference", value: idx?.gap_pp == null ? "–" : `${idx.gap_pp > 0 ? "+" : idx.gap_pp < 0 ? "−" : ""}${Math.abs(idx.gap_pp).toFixed(1)} points`, tone: signTone(idx?.gap_pp), note: "a year" },
        { label: "Largest stock", value: c.largest ? share(c.largest.pct, 1) : "–", note: c.largest?.name ?? "No stocks held directly" },
        pro ? { label: "Deepest fall as held", value: fall ? pct(fall.pct, 1) : "–", tone: signTone(fall?.pct), note: fall && fall.pct < 0 ? `from its best, on ${dateOnly(fall.low)}` : "from its best" } : { label: "The five largest", value: share(c.top5.pct, 1), note: "of everything you hold" }]} />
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
        {got && <Key items={[{ tone: "blue", text: "Your shares" }, ...(others.includes(vs) ? [{ tone: "ink" as const, text: same }] : []), ...others.filter((k) => k !== vs).map((k, i) => ({ tone: i ? "muted" as const : "orange" as const, text: vsName(k, f.xr) })), ...(under ? [{ tone: strip === "best" ? "down" as const : "blue" as const, text: under.name }] : [])]} />}
        {got && <p className="k-note" data-testid="xray-made">{made}{span === ALL ? "" : " A part of the time starts from what was held on its first day."}</p>}
        {!pro && <PlanNote>{x.level === "free" ? `The stocks inside your funds added to yours are on the ${x.plan} plan; how` : "How"} much your funds overlap and your drawdown history are on the {x.plan_pro} plan.</PlanNote>}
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
const TONES = ["s2", "muted"];

/** Whose days the line follows, in a sentence or two. */
function madeOf(d: XrayLine): string {
  const c = d.covers, n = (k: number, one: string, many = `${one}s`) => `${k} ${k === 1 ? one : many}`;
  const bits = [c.stocks_trades ? `${n(c.stocks_trades, "stock")} from the days your tradebooks bought and sold on` : "", c.stocks_saved ? `${n(c.stocks_saved, "stock")} from the day saved, at cost` : "", c.funds ? `${n(c.funds, "mutual fund")} from your statement` : ""].filter(Boolean);
  const left = [...c.stocks_left_out, ...c.funds_left_out];
  return `Drawn from ${bits.join(", ") || "nothing dated"}.${left.length ? ` Left out: ${left.join(", ")}.` : ""}${d.flat.length ? ` No past prices for ${d.flat.join(", ")}: drawn at what was paid.` : ""}`;
}

export default XrayTab;
