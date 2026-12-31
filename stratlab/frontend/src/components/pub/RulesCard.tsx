import { useMemo, useState, type ReactNode, type CSSProperties } from "react";
import { useNavigate } from "react-router-dom";
import { stackDots, libFacts, ruleMarks, type RuleMark } from "../../lib/ruleMarks";
import { axisScale, placeOn } from "../../lib/scatter";
import { num } from "../../lib/format";
import { plainTerms } from "../../content/seo";
import type { LibEntry } from "../LibraryBits";
import { Box } from "../kit/blocks";

const css = (o: Record<string, string | number>) => o as CSSProperties;

const points = (g: number) => `${num(Math.abs(g), 1)} points ${g < 0 ? "behind" : "ahead of"} holding`;


/** The landing's proof (30 Dec 2026, the approved picture 61): StratLab's own rules, each a dot as far behind or ahead of simply holding as its test after costs ended, and beside
 * them how the rest fell short. The words count what is drawn; a rule with nothing to compare with is in neither. */
export function RulesCard({ rows, children }: { rows: LibEntry[]; children?: ReactNode }) {
  const go = useNavigate(), [on, setOn] = useState<number | null>(null), [small] = useState(() => matchMedia("(max-width: 640px)").matches);
  const marks = useMemo(() => ruleMarks(rows).filter((m): m is RuleMark & { gap: number } => m.gap != null).sort((a, b) => a.gap - b.gap), [rows]);
  const f = useMemo(() => libFacts(rows), [rows]), scale = useMemo(() => axisScale([...marks.map((m) => m.gap), Math.max(0, -Math.min(0, ...marks.map((m) => m.gap))) * (small ? 0.3 : 0.18)], { n: small ? 3 : 5, zero: true }), [marks, small]);
  const at = useMemo(() => marks.map((m) => Math.max(0, Math.min(1, placeOn(scale, m.gap)))), [marks, scale]), line = useMemo(() => stackDots(at, small ? 22 : 40), [at, small]);
  if (marks.length < 5) return <>{children}</>;
  const ahead = marks.filter((m) => m.gap >= 0.05), lost = marks.filter((m) => m.gap < 0.05 && m.ret < 0).length, all = ahead.filter((m) => m.e.verdict.passed === m.e.verdict.total).length;
  const ended: [string, number][] = [["Lost money after costs", lost], ["Made less than holding", marks.length - ahead.length - lost], ["Beat holding, every check passed", all], ["Beat holding, mixed checks", ahead.length - all]];
  const tall = Math.max(...line.map(Math.abs)) + 1, zero = placeOn(scale, 0);
  const near = (el: HTMLElement, x: number, y: number) => {
    const b = el.getBoundingClientRect(); let best = 0, d = Infinity;
    at.forEach((a, i) => { const q = Math.hypot(a * b.width - (x - b.left), line[i] * (small ? 15 : 19) - (y - b.top - b.height / 2)); if (q < d) { d = q; best = i; } });
    return best;
  };
  const shown = on == null ? null : marks[on];
  return (
    <Box title={`We tested ${marks.length} well-known rules. ${ahead.length ? `${ahead.length * 4 < marks.length ? "Only " : ""}${ahead.length}` : "None"} beat simply holding`} testId="rules-card">
      <div className="lp-proof">
        <div className="lp-dots-box">
          <div className="lp-dots" role="img" aria-label={`Each rule's return after costs against simply holding the same things over the same years: ${f.ahead} ahead, ${f.compared - f.ahead} level or behind, from ${points(marks[0].gap)} to ${points(marks[marks.length - 1].gap)}`}
            style={css({ height: tall * (small ? 30 : 38) + 40 })} onPointerMove={(e) => setOn(near(e.currentTarget, e.clientX, e.clientY))} onPointerLeave={() => setOn(null)}
            onClick={(e) => go(`/library/${encodeURIComponent(marks[near(e.currentTarget, e.clientX, e.clientY)].e.id)}`)}>
            <u style={css({ left: `${zero * 100}%` })} /><s data-side="under" style={css({ right: `${(1 - zero) * 100}%` })}>did worse</s><s data-side="over" style={css({ left: `${zero * 100}%` })}>did better</s>
            {marks.map((m, i) => <i key={m.e.id} data-up={m.gap >= 0.05 ? "" : undefined} data-on={i === on ? "" : undefined} style={css({ left: `${(at[i] * 100).toFixed(2)}%`, top: `calc(50% + ${line[i] * (small ? 15 : 19)}px)` })} />)}
          </div>
          <div className="lp-dots-scale" aria-hidden="true">{scale.ticks.map((t) => <span key={t} style={css({ left: `${placeOn(scale, t) * 100}%` })}>{t === 0 ? (small ? "Same" : "Same as holding") : `${num(Math.abs(t), 0)} ${t < 0 ? "behind" : "ahead"}`}</span>)}</div>
          <p className="small muted lp-dots-said" aria-hidden="true">{shown ? <><b>{plainTerms(shown.e.name)}</b>: {points(shown.gap)}</> : "In points of return, after costs, over the same years. Press a dot to read its rule, its trades and its checks."}{!shown && rows.length > marks.length ? ` ${rows.length - marks.length} more in the library have no such figure to draw.` : ""}</p>
        </div>
        <div className="lp-wrong"><h3>How they ended</h3><dl>{ended.filter(([, n]) => n).map(([k, n]) => <div key={k}><dt>{k}</dt><dd>{n}</dd></div>)}</dl></div>
      </div>
      {children}
    </Box>);
}
