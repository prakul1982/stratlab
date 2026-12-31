import { useMemo, useState, type CSSProperties, type ReactNode } from "react";
import { num, pct } from "../lib/format";
import { libFacts, ruleMarks, ruleScale, type RuleMark } from "../lib/libraryPicture";
import { placeOn } from "../lib/scatter";
import { marketName } from "../lib/libraryList";
import { labelParts } from "../lib/tradeUi";
import { checksOf, headTone, libMeta, LibraryNotes, ruleLines, shownStats, stopLine, strategyName, unseenLabel, type LibEntry } from "./LibraryBits";
import { Box, FigureTiles, Turn, type FigureTile, type Tint } from "./kit/blocks";
import { useSize } from "./viz";
import "./librarypic.css";

const left = (x: number): CSSProperties => ({ left: `${(x * 100).toFixed(2)}%` });
const span = (a: number, b: number): CSSProperties => ({ left: `${(Math.min(a, b) * 100).toFixed(2)}%`, width: `${(Math.abs(b - a) * 100).toFixed(2)}%` });
const whole = (v: number) => `${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v).toLocaleString("en-IN")}%`;
const points = (g: number) => `${num(Math.abs(g), 1)} points ${g < 0 ? "behind" : "ahead of"} holding`;
const TINT: Record<string, Tint> = { edge: "blue", luck: "orange", no_edge: "red", thin: "grey" };

function said({ e, ret, hold, gap }: RuleMark) {
  return `${strategyName(e)}, ${libMeta(e)}: ${pct(ret)} after costs${hold == null ? "" : `, buy and hold ${pct(hold)}`}${gap == null ? "" : `, ${points(gap)}`}${e.stats.mdd == null ? "" : `, worst fall ${pct(e.stats.mdd)}`}. ${e.verdict.label ?? ""}`;
}

/** The five figures the rules add up to: how many beat holding, the middle one, how many lost money, failed a check or fell less. */
export function LibraryFigures({ rows }: { rows: LibEntry[] }) {
  const f = useMemo(() => libFacts(rows), [rows]), drawn = useMemo(() => ruleMarks(rows).length, [rows]);
  const tiles: (FigureTile | false)[] = [
    { label: "Ahead of holding", value: `${f.ahead} of ${f.compared}`, note: `after costs, same dates${f.n > f.compared ? ", of those that traded" : ""}`, tone: f.ahead ? "up" : undefined },
    f.middle != null && { label: "The middle rule", value: `${num(Math.abs(f.middle), 1)} points`, note: f.middle < 0 ? "behind holding" : "ahead of holding", tone: f.middle < 0 ? "down" : "up" },
    { label: "Lost money", value: `${f.lost} of ${drawn}`, note: "after costs" },
    { label: "Failed a check", value: `${f.failed} of ${f.n}`, note: "luck, costs or unseen years" },
    f.fallsKnown > 0 && { label: "Fell less than holding", value: `${f.calmer} of ${f.fallsKnown}`, note: "by the worst fall" }];
  return <FigureTiles label="What the rules add up to" tiles={tiles} cols={5} />;
}

/** A rule opened: what it waits for and what its checks said as boxes, every other figure of its test, and its buttons. */
function Opened({ m: { e, gap }, actions, extra }: { m: RuleMark; actions: ReactNode; extra?: ReactNode }) {
  const st = shownStats(e), stop = stopLine(e.strategy), rest = labelParts(e.verdict.label).rest;
  const boxes: [string, string][] = [...ruleLines(e.strategy).map(([k, v]): [string, string] => [k.replace(/^(\w+) when/, (_, w) => `${w}s when`), v]), ["The checks", e.reason || checksOf(e)]];
  const more: [string, string][] = [...(stop ? [["Stop loss", stop] as [string, string]] : []), ...(gap == null ? [] : [["Against holding", points(gap)] as [string, string]]), ...(st.unseen == null ? [] : [[unseenLabel(e), pct(st.unseen)] as [string, string]]), ...(e.stats.hold_mdd == null ? [] : [["Holding's worst fall", pct(e.stats.hold_mdd)] as [string, string]]),
    ["By", `${e.author}${e.copies ? `, copied ${e.copies} time${e.copies === 1 ? "" : "s"}` : ""}`]];
  return (
    <div className="lib-open" id={`lib-${e.id}`}>
      <div className="lib-open-top"><dl>{boxes.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl><div className="lib-open-acts">{actions}</div></div>
      <dl className="lib-open-more">{more.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>
      {rest && <p className="k-note lib-line">{rest}</p>}
      <LibraryNotes e={e} said />
      {extra}
    </div>);
}

/** The library's card: every rule's return after costs against holding, as a dot, a ring and the gap between them, its figures beside it. Press a row for its rules in words and the Copy button. The list
 * (`children`) takes the picture's place in the same box when it is picked. */
export function LibraryPicture({ rows, note, tools, actions, extra, children }: { rows: LibEntry[]; note: ReactNode; tools: ReactNode; actions: (e: LibEntry) => ReactNode; extra?: (e: LibEntry) => ReactNode; children?: ReactNode }) {
  const [on, setOn] = useState(""), [root, { w }] = useSize<HTMLDivElement>(), few = w > 640 && w < 940;   // beside the menu on a small computer screen the scale has room for three figures
  const marks = useMemo(() => ruleMarks(rows), [rows]), scale = useMemo(() => ruleScale(marks, few ? 2 : 4), [marks, few]);
  const X = (v: number) => Math.max(0, Math.min(1, placeOn(scale, v))), undrawn = rows.length - marks.length;
  const fig = (v: number | null, tone = false) => <span className="lib-fig" data-tone={tone && v ? (v > 0 ? "up" : "down") : undefined}>{v == null ? "–" : pct(v, Math.abs(v) < 1 ? 1 : 0)}</span>;
  return (
    <Box title="Every rule against simply holding" note={note} testId="lib-picture" tools={tools}>
      <div className="lib-pic" ref={root}>
        {children ?? <>{marks.length > 0 && (
          <div className="lib-rows" data-testid="lib-rows" data-n={marks.length} data-long={marks.length > 15 ? "" : undefined}>
            <header className="lib-axis" aria-hidden="true"><span>Rule</span><span className="lib-track">{scale.ticks.map((t) => <i key={t} style={left(X(t))}>{whole(t)}</i>)}</span><span className="lib-fig">The rule</span><span className="lib-fig">Holding</span><span className="lib-fig">Worst fall</span><span className="lib-fig">Result</span><span /></header>
            <ul aria-label="Each rule against buy and hold">{marks.map((m) => { const { e, ret, hold, gap } = m, good = gap != null && gap > 0, st = shownStats(e), open = on === e.id; return (
              <li key={e.id} className="lib-row" data-open={open ? "" : undefined}>
                <button type="button" aria-label={said(m)} aria-expanded={open} aria-controls={open ? `lib-${e.id}` : undefined} onClick={() => setOn(open ? "" : e.id)} data-id={e.id}>
                  <span className="lib-who"><b>{strategyName(e)}</b><span>{marketName(e.market)}{e.side === "both" ? ", long and short" : ""}</span></span>
                  <span className="lib-track" aria-hidden="true">
                    {scale.ticks.map((t) => <i key={t} className={t === 0 ? "lib-grid zero" : "lib-grid"} style={left(X(t))} />)}
                    {hold != null && <i className={`lib-gap ${good ? "up" : "down"}`} style={span(X(ret), X(hold))} />}
                    {hold != null && <i className="lib-ring" style={left(X(hold))} />}
                    <i className={`lib-dot ${good ? "up" : "down"}`} style={left(X(ret))} />
                  </span>
                  <span className="lib-figs"><span><i>The rule</i>{fig(ret, true)}</span><span><i>Holding</i>{fig(hold)}</span><span><i>Worst fall</i>{fig(st.mdd)}</span></span>
                  <span className="lib-says" data-tint={TINT[headTone(e)] ?? "grey"}>{labelParts(e.verdict.label).pill || "No result"}</span>
                  <Turn />
                </button>
                {open && <Opened m={m} actions={actions(e)} extra={extra?.(e)} />}
              </li>); })}</ul>
          </div>)}
        <ul className="viz-keys lib-key"><li><i className="lib-dot up" />The rule, ahead</li><li><i className="lib-dot down" />The rule, behind</li><li><i className="lib-ring" />Buying and holding</li></ul>
        <p className="k-note">Press a rule for what it waits for, its checks and the Copy button.{scale.over || scale.under ? " A result past the edge is drawn at it." : ""}{undrawn ? ` ${undrawn} that never traded ${undrawn === 1 ? "isn't" : "aren't"} drawn.` : ""}</p></>}
      </div>
    </Box>
  );
}
