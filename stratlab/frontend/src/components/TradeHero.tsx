import { useEffect, useMemo, useState, type CSSProperties, type ReactNode } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api } from "../lib/api";
import { useApp } from "../lib/app";
import { num, pct } from "../lib/format";
import { marketName } from "../lib/libraryList";
import { axisScale, placeOn } from "../lib/scatter";
import { packBubbles, type Bubble } from "../lib/viz";
import { IDEA_STARTS, rulesFate, rulesTitle } from "../lib/tradeHome";
import { useViewState } from "../lib/viewState";
import { examplesFor } from "./IdeaComposer";
import type { Column } from "./kit";
import { KeptBox } from "./kit/blocks";
import { Pick, ViewControls, useSize } from "./viz";
import "./viz/scatter.css";
import "./tradehero.css";

export interface Dot { id: string; name: string; market: string; ret: number; hold: number | null; gap: number | null; mdd: number | null; trades: number | null; label: string | null }
const LAST_MARKET = "stratlab.lastMarket";      // the market of the last notebook made here (pages/Home.tsx)
const FOOT = 26;

/** The idea box: the words go to New notebook, which turns them into rules to read before anything is run. */
export function IdeaBox() {
  const nav = useNavigate();
  const { me, allIndicators } = useApp();
  const [text, setText] = useState("");
  const [market, setMarket] = useState(() => { try { return localStorage.getItem(LAST_MARKET) || "IN"; } catch { return "IN"; } });
  const ex = useMemo(() => examplesFor(market), [market]);
  const go = () => { if (text.trim()) nav("/new", { state: { prefill: { market, text: text.trim() } } }); };
  return (
    <form className="th-idea" aria-label="Your idea" onSubmit={(e) => { e.preventDefault(); go(); }}>
      <textarea aria-label="Describe your idea" rows={2} maxLength={2000} value={text} placeholder={ex.placeholder} onChange={(e) => setText(e.target.value)}
        onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); go(); } }} />
      <div className="th-idea-foot">
        <div className="th-chips" role="group" aria-label="Ideas to start from">
          {IDEA_STARTS.map((s) => <button key={s.say} type="button" onClick={() => { setText(s.text); setMarket("IN"); }}>{s.say}{s.basic && me && !allIndicators && <span className="k-muted"> · Basic</span>}</button>)}
          <Link to="/options?structure=bull_call_spread">Bull call spread every week</Link>
        </div>
        <button type="submit" className="btn" disabled={!text.trim()}>Test it</button>
      </div>
    </form>
  );
}

const beside = (x: number, r: number, w: number, y: number): CSSProperties => ({ ...(x > w / 2 ? { right: w - x + r + 8 } : { left: x + r + 8 }), top: Math.max(0, y - 40) });

/** The rules StratLab tested itself, read once for the picture and the table behind it. "none": the library couldn't be read. */
export interface RuleDots { rules: Dot[]; /** how many never traded, by market */ never?: Record<string, number> }
export function useRuleDots(): RuleDots | null | "none" {
  const [got, setGot] = useState<RuleDots | null | "none">(null);
  useEffect(() => { let live = true; api<RuleDots>("/library/dots").then((r) => live && setGot(r), () => live && setGot("none")); return () => { live = false; }; }, []);
  return got;
}
const per = (v: number | null) => (v == null ? "–" : pct(v)), byName = (d: Dot, text = d.name) => <Link className="link" to={`/library?show=list&q=${encodeURIComponent(d.name)}`}>{text}</Link>;
/** "MACD signal cross · 20 of the largest US companies" is the rule and what it was tested on: the second goes on the line under it, or the name took four lines. */
const ruleParts = (name: string): [string, string] => { const i = name.indexOf(" · "); return i < 0 ? [name, ""] : [name.slice(0, i), `${name.slice(i + 3)}, `]; };
/** Every figure the dots are drawn from. */
export const DOT_COLS: Column<Dot>[] = [
  { key: "name", header: "Rule", rowHeader: true, wrap: true, cell: (d) => { const [rule, on] = ruleParts(d.name); return <>{byName(d, rule)}<div className="k-note">{on}{marketName(d.market)}</div></>; }, sortValue: (d) => d.name, csv: (d) => d.name },
  { key: "market", header: "Market", cell: () => null, csvOnly: true, csv: (d) => marketName(d.market) },
  { key: "ret", header: "After costs", numeric: true, brief: true, cell: (d) => per(d.ret), sortValue: (d) => d.ret, csv: (d) => d.ret },
  { key: "hold", header: "Holding", numeric: true, cell: (d) => per(d.hold), sortValue: (d) => d.hold, csv: (d) => d.hold },
  { key: "gap", header: "Against holding", numeric: true, line: true, cell: (d) => (d.gap == null ? "–" : `${num(Math.abs(d.gap), 1)} ${d.gap < 0 ? "behind" : "ahead"}`), sortValue: (d) => d.gap, csv: (d) => d.gap },
  { key: "mdd", header: "Worst fall", numeric: true, cell: (d) => per(d.mdd), sortValue: (d) => d.mdd, csv: (d) => d.mdd },
  { key: "trades", header: "Trades", numeric: true, cell: (d) => d.trades?.toLocaleString("en-IN") ?? "–", sortValue: (d) => d.trades, csv: (d) => d.trades },
  { key: "label", header: "Its result", wrap: true, line: true, cell: (d) => d.label ?? "–", sortValue: (d) => d.label, csv: (d) => d.label },
];

/** StratLab's own tested rules, a dot each, by how far each ended from simply holding; beside them what went wrong with the others, and under them (`children`) every rule's figures. */
export function RulesPicture({ got, children }: { got: RuleDots | null | "none"; children?: ReactNode }) {
  const all = got && got !== "none" ? got.rules : [], markets = [...new Set(all.map((d) => d.market))];
  const { view, set } = useViewState("trade-home", { rules: "all", place: "gap" }, { place: ["gap", "ret"] });
  const market = markets.includes(view.rules) ? view.rules : "all", byGap = view.place === "gap";
  const [box, { w, h }] = useSize<HTMLDivElement>();
  const [on, setOn] = useState<string | null>(null);
  const nav = useNavigate();
  const rows = useMemo(() => all.filter((d) => (market === "all" || d.market === market) && d.gap != null), [got, market]); // eslint-disable-line react-hooks/exhaustive-deps
  const beat = rows.filter((d) => d.gap! >= 0.05).length, not = got && got !== "none" ? Object.entries(got.never ?? {}).reduce((n, [m, k]) => n + (market === "all" || m === market ? k : 0), 0) : 0, fate = useMemo(() => rulesFate(rows, not), [rows, not]);
  const words = (t: number) => (byGap ? (t === 0 ? "Same as holding" : `${Math.abs(t)} ${t < 0 ? "behind" : "ahead"}`) : t === 0 ? "0%" : pct(t, 0));
  const pic = useMemo(() => {
    if (w < 80 || h < 60 || !rows.length) return null;
    const v = (d: Dot) => (byGap ? d.gap! : d.ret), scale = axisScale(rows.map(v), { n: w > 640 ? 7 : 4, zero: true, whole: true }), side = 14;
    const X = (n: number) => side + Math.max(0, Math.min(1, placeOn(scale, n))) * (w - 2 * side);
    const put = packBubbles(rows.map((d): Bubble => ({ id: d.id, name: d.name, value: X(v(d)), size: 1 })), w, h - FOOT, { min: 0, max: w, big: w > 640 ? 8.5 : 7, small: 4 });
    // the marks that are named: "same as holding" first, the two ends, then the others where there is room for the words (a phone)
    const half = (t: number) => words(t).length * 3.4 + 2, at = (t: number) => Math.max(half(t), Math.min(w - half(t), X(t))), said: number[] = [];
    for (const t of [0, scale.ticks[0], scale.ticks[scale.ticks.length - 1], ...scale.ticks]) if (scale.ticks.includes(t) && said.every((q) => Math.abs(at(q) - at(t)) >= 92)) said.push(t);
    return { X, at, said, ticks: scale.ticks, put };
  }, [rows, byGap, w, h]);
  const hit = pic?.put.find((p) => p.id === on), dot = rows.find((d) => d.id === on);
  if (got === "none") return null;                       // the library couldn't be read: the rest of the page stands without it
  return (
    <KeptBox id="rules" name="The rules StratLab tested" title={got === null ? "Rules StratLab tested itself" : rulesTitle(rows.length + not, beat, fate.passed)} testId="trade-rules" tools={
        <ViewControls label="Which rules are drawn">
          <Pick label="Market" value={market} fallback="all" onChange={(v) => set({ rules: v })} options={[{ value: "all", label: "All markets" }, ...markets.map((m) => ({ value: m, label: marketName(m) }))]} />
          <Pick label="Placed by" value={view.place} fallback="gap" onChange={(v) => set({ place: v })} options={[{ value: "gap", label: "Points against holding" }, { value: "ret", label: "Return after costs" }]} />
        </ViewControls>}>
      <div className="th-two">
      <div className="th-dots" ref={box} data-testid="rule-dots" data-n={pic?.put.length ?? 0} onPointerLeave={() => setOn(null)}>
        {pic && (
          <svg width={w} height={h} role="img" aria-label={`${rows.length} tested rules by ${byGap ? "points ahead of or behind simply holding" : "return after costs"}: ${beat} ended ahead of holding. The strategy library lists each one.`}>
            {pic.ticks.map((t) => <g key={t}><line className={t === 0 ? "viz-mark" : "viz-grid"} x1={pic.X(t)} x2={pic.X(t)} y1={0} y2={h - FOOT} />{pic.said.includes(t) && <text x={pic.at(t)} y={h - 5} textAnchor="middle">{words(t)}</text>}</g>)}
            {pic.put.map((p) => { const good = rows.find((d) => d.id === p.id)!.gap! >= 0.05; return (
              <circle key={p.id} className={`${good ? "up" : "down"}${on === p.id ? " on" : ""}`} cx={p.x} cy={p.y} r={p.r} onPointerEnter={() => setOn(p.id)} onPointerDown={() => setOn(p.id)} onClick={() => on === p.id && nav(`/library?q=${encodeURIComponent(p.name)}`)} />); })}
          </svg>)}
        {hit && dot && (
          <div className="viz-tip" style={beside(hit.x, hit.r, w, hit.y)}>
            <b>{dot.name}</b><span>After costs <strong>{pct(dot.ret)}</strong></span>{dot.hold != null && <span>Simply holding <strong>{pct(dot.hold)}</strong></span>}
            <span>{num(Math.abs(dot.gap!), 1)} points {dot.gap! < 0 ? "behind" : "ahead"}</span>{dot.mdd != null && <span>Worst fall {pct(dot.mdd)}</span>}{dot.trades != null && <span>{dot.trades.toLocaleString("en-IN")} trades</span>}{dot.label && <span>{dot.label}</span>}
          </div>)}
      </div>
        <div className="th-wrong" role="group" aria-label="What went wrong">
          <h3>What went wrong</h3>
          <dl>{fate.rows.map((f) => <div key={f.name}><dt>{f.name}{f.sub && <small>{f.sub}</small>}</dt><dd className="num">{f.n}</dd></div>)}</dl>
          <p className="k-note">After costs. Press a dot to read its rule, its trades and its checks, or open the <Link className="link" to="/library">strategy library</Link>.</p>
        </div>
      </div>
      {children}
    </KeptBox>
  );
}
