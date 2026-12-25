import { useMemo, useState, type CSSProperties } from "react";
import { num, pct } from "../lib/format";
import { libFacts, ruleMarks, ruleScale, type RuleMark } from "../lib/libraryPicture";
import { testedRange } from "../lib/libraryText";
import { placeOn } from "../lib/scatter";
import type { Figure } from "../lib/viz";
import { marketName } from "../lib/libraryList";
import { headTone, libMeta, shownStats, strategyName, unseenLabel, type LibEntry } from "./LibraryBits";
import { Card } from "./kit";
import { FigureStrip, useSize } from "./viz";
import "./viz/scatter.css";
import "./librarypic.css";

const left = (x: number): CSSProperties => ({ left: `${(x * 100).toFixed(2)}%` });
const span = (a: number, b: number): CSSProperties => ({ left: `${(Math.min(a, b) * 100).toFixed(2)}%`, width: `${(Math.abs(b - a) * 100).toFixed(2)}%` });
const whole = (v: number) => `${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v).toLocaleString("en-IN")}%`;
const points = (g: number) => `${num(Math.abs(g), 1)} points ${g < 0 ? "behind" : "ahead of"} holding`;

function said({ e, ret, hold, gap }: RuleMark) {
  return `${strategyName(e)}, ${libMeta(e)}: ${pct(ret)} after costs${hold == null ? "" : `, buy and hold ${pct(hold)}`}${gap == null ? "" : `, ${points(gap)}`}${e.stats.mdd == null ? "" : `, worst fall ${pct(e.stats.mdd)}`}. ${e.verdict.label ?? ""}`;
}

function RuleFacts({ m: { e, ret, hold, gap }, at }: { m: RuleMark; at: CSSProperties }) {
  const st = shownStats(e);
  return (
    <div className="viz-tip lib-tip" style={at}>
      <b>{strategyName(e)}</b><span>{libMeta(e)}</span>
      <span>After costs <strong>{pct(ret)}</strong></span>
      {hold != null && <span>Buy and hold <strong>{pct(hold)}</strong></span>}
      {gap != null && <span>{points(gap)}</span>}
      {st.mdd != null && <span>Worst fall <strong>{pct(st.mdd)}</strong>{e.stats.hold_mdd != null && <> (holding {pct(e.stats.hold_mdd)})</>}</span>}
      {st.unseen != null && <span>{unseenLabel(e)} <strong>{pct(st.unseen)}</strong></span>}
      {e.stats.trades != null && <span>{e.stats.trades.toLocaleString("en-IN")} trades</span>}
      {e.range && <span>{testedRange(e.range)}</span>}
    </div>
  );
}

/** The library's first card: every rule's return after costs against holding, as a dot, a ring and the gap between them. Press a row for its place in the table. */
export function LibraryPicture({ rows, own }: { rows: LibEntry[]; /** StratLab's own rules, or the ones people published */ own: boolean }) {
  const [on, setOn] = useState<{ m: RuleMark; top: number; left: number } | null>(null);
  const [root, { w }] = useSize<HTMLElement>();
  const wide = w > 640;
  const marks = useMemo(() => ruleMarks(rows), [rows]), scale = useMemo(() => ruleScale(marks, wide ? 6 : 3), [marks, wide]), f = useMemo(() => libFacts(rows), [rows]);
  const X = (v: number) => Math.max(0, Math.min(1, placeOn(scale, v))), undrawn = rows.length - marks.length;
  const go = (id: string) => {
    const row = document.querySelector<HTMLElement>(`[data-lib="${CSS.escape(id)}"]`);
    row?.scrollIntoView({ block: "center" });
    row?.querySelector<HTMLElement>("button")?.focus({ preventScroll: true });
  };
  /** the figures of the row pointed at, beside it but outside the scrolling block, which would cut them off */
  const point = (m: RuleMark, el: HTMLElement) => {
    const a = el.getBoundingClientRect(), b = root.current?.getBoundingClientRect(), track = el.querySelector(".lib-track")?.getBoundingClientRect();
    if (!b || !track) return;
    const x = track.left - b.left + X(m.ret) * track.width, right = x < b.width / 2;
    setOn({ m, top: Math.min(a.bottom - b.top - 4, Math.max(0, b.height - 210)), left: Math.max(8, Math.min(b.width - 268, right ? x + 14 : x - 274)) });
  };
  const figures: Figure[] = [
    { label: "Ahead of holding", value: `${f.ahead} of ${f.compared}`, note: "after costs, over the same dates" },
    ...(f.middle == null ? [] : [{ label: "The middle rule", value: `${num(Math.abs(f.middle), 1)} points`, note: f.middle < 0 ? "behind holding" : "ahead of holding", tone: f.middle < 0 ? "down" as const : "up" as const }]),
    { label: "Lost money", value: `${f.lost} of ${marks.length}`, note: "after costs" },
    { label: "Failed a check", value: `${f.failed} of ${f.n}`, note: "for luck, costs or unseen years" },
    ...(f.fallsKnown ? [{ label: "Fell less than holding", value: `${f.calmer} of ${f.fallsKnown}`, note: "by the worst fall on the way" }] : []),
  ];
  const what = own ? "rules" : "published rules";
  return (
    <Card label="Every rule against holding" className="viz-hero" testId="lib-picture">
      <section className="lib-pic" ref={root}>
        <div className="lib-pic-head">
          <h2>{f.compared ? (f.ahead ? `${f.ahead} of ${f.compared} ${what} beat simply holding` : f.compared === 1 ? "This rule didn't beat simply holding" : `None of the ${f.compared} ${what} beat simply holding`) : "No results to draw"}</h2>
          <p>Each rule after costs, against buying the same things on day one and doing nothing. Copy any of them and change it.</p>
        </div>
        <p className="viz-key lib-key"><span><i className="lib-dot up" /><i className="lib-dot down" /> The rule</span><span><i className="lib-ring" /> Buy and hold</span><span>The bar is the gap between them</span></p>
        {marks.length > 0 && (
          <div className="lib-rows" role="list" aria-label="Each rule against buy and hold" data-testid="lib-rows" data-n={marks.length} onPointerLeave={() => setOn(null)} onScroll={() => setOn(null)}>
            <div className="lib-axis" aria-hidden="true"><span className="lib-track">{scale.ticks.map((t) => <i key={t} style={left(X(t))}>{whole(t)}</i>)}</span></div>
            {marks.map((m) => { const { e, ret, hold, gap } = m, good = gap != null && gap > 0, st = shownStats(e); return (
              <div key={e.id} role="listitem" className="lib-row">
                <button type="button" aria-label={said(m)} onClick={() => go(e.id)} onPointerEnter={(ev) => point(m, ev.currentTarget)} onFocus={(ev) => point(m, ev.currentTarget)} onBlur={() => setOn(null)} data-id={e.id}>
                  <span className="lib-who"><b>{strategyName(e)}</b><span>{marketName(e.market)}{e.side === "both" ? ", long and short" : ""}</span></span>
                  <span className="lib-track" aria-hidden="true">
                    {scale.ticks.map((t) => <i key={t} className={t === 0 ? "lib-line zero" : "lib-line"} style={left(X(t))} />)}
                    {hold != null && <i className={`lib-gap ${good ? "up" : "down"}`} style={span(X(ret), X(hold))} />}
                    {hold != null && <i className="lib-ring" style={left(X(hold))} />}
                    <i className={`lib-dot ${good ? "up" : "down"}`} style={left(X(ret))} />
                  </span>
                  <span className="lib-fall">{st.mdd == null ? "" : `worst fall ${pct(st.mdd, 0)}`}</span>
                  <span className={`lib-says ${headTone(e)}`}>{e.verdict.label ?? ""}</span>
                </button>
              </div>); })}
          </div>)}
        {on && <RuleFacts m={on.m} at={{ top: on.top, left: on.left }} />}
        <p className="k-note">Press a rule for its row in the table, with its rules and the Copy button.{scale.over || scale.under ? " A result past the edge is drawn at it." : ""}{undrawn ? ` ${undrawn} that never traded ${undrawn === 1 ? "isn't" : "aren't"} drawn.` : ""}</p>
      </section>
      {marks.length > 0 && <FigureStrip figures={figures} label="What the rules add up to" />}
    </Card>
  );
}
