import type { CSSProperties } from "react";
import type { Step } from "../../lib/dcfPicture";
import { climbUnit, type ClimbStep } from "../../lib/moneyHome";
import { inr } from "../../lib/format";
import { usePhone } from "../kit";
import { Steps } from "../viz";
import "./climb.css";

/** the same colours as the bars that stand: a part, the tax, what was paid, what came late, what is left to pay */
const TONE = { part: "part", whole: "blue", late: "late", pay: "pay", less: "less" } as const;
const css = (o: Record<string, string | number>) => o as CSSProperties;
/** Bars that climb to a sum: each part starts where the one before it ended, a whole stands on the ground. A phone has them one under the other, so no name is cut. */
export function Climb({ steps, label, testId }: { steps: ClimbStep[]; label: string; testId?: string }) {
  const phone = usePhone(), { say } = climbUnit(steps), top = Math.max(1, ...steps.flatMap((s) => [s.from, s.to]));
  const words = (s: ClimbStep) => `${s.whole ? "" : s.value < 0 ? "−" : s.from > 0 ? "+" : ""}${say(s.value)}`, exact = (s: ClimbStep) => `${s.name}: ${s.value < 0 ? "−" : ""}${inr(Math.abs(s.value))}`;
  if (!steps.length) return null;
  if (phone) return <div data-testid={testId}><Steps label={label} rows={steps.map((s): Step => ({ name: s.name, value: s.value, tone: TONE[s.tone], whole: s.whole, from: s.from, to: s.to }))} say={(r) => `${r.whole ? "" : r.value < 0 ? "−" : r.from > 0 ? "+" : ""}${inr(Math.abs(r.value))}`} /></div>;
  return (
    <ul className="climb" aria-label={label} data-testid={testId} style={css({ "--n": steps.length })}>
      {steps.map((s, i) => { const low = Math.min(s.from, s.to) / top, high = Math.max(s.from, s.to) / top; return (
        <li key={s.id} data-id={s.id} data-tone={s.tone} data-whole={s.whole ? "" : undefined} title={exact(s)}>
          <span className="climb-plot" aria-hidden="true"><i style={css({ bottom: `${low * 100}%`, height: `${(high - low) * 100}%`, "--i": i })} /><b style={css({ bottom: `${high * 100}%` })}>{words(s)}</b>{i < steps.length - 1 && <u style={css({ bottom: `${(s.to / top) * 100}%` })} />}</span>
          <span className="climb-name" aria-hidden="true">{s.name}</span><span className="sr-only">{exact(s)}</span></li>); })}
    </ul>);
}
