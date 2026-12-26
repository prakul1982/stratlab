import { useEffect, useId, useLayoutEffect, useRef, useState, type FormEvent } from "react";
import { DateInput } from "../kit/DateInput";
import { customHolds, parseCustom, readCustom, type CustomSpec } from "./chips";

/** The small boxes under a drop-down when "Custom…" is chosen (FilterBar's Pick): from and to, one number, or two days, and Apply. Enter applies, Esc or a press
 * outside closes and changes nothing; a value the data doesn't hold is explained under the boxes and left as typed. */
export function CustomBox({ label, spec, value, onApply, onClose }: { label: string; spec: CustomSpec; /** what the choice stands at now, shown when it was typed */ value: string; onApply: (v: string) => void; onClose: (back: boolean) => void }) {
  const was = parseCustom(value), two = spec.kind === "range" || spec.kind === "dates", id = useId();
  const [a, setA] = useState(!was ? "" : was.kind === "number" ? (two ? "" : String(was.n)) : was.kind === spec.kind ? String(was.from ?? "") : "");
  const [b, setB] = useState(was && was.kind !== "number" && was.kind === spec.kind ? String(was.to ?? "") : "");
  const [bad, setBad] = useState<string | null>(null), [side, setSide] = useState<"right" | undefined>();
  const days = useRef<(string | null)[]>([null, null]), box = useRef<HTMLFormElement>(null);
  useLayoutEffect(() => { const r = box.current?.getBoundingClientRect(); if (r && r.right > document.documentElement.clientWidth - 8) setSide("right"); }, []);
  useEffect(() => {
    box.current?.querySelector("input")?.focus();
    const out = (e: PointerEvent) => { if (!box.current?.parentElement?.contains(e.target as Node)) onClose(false); };
    document.addEventListener("pointerdown", out);
    return () => document.removeEventListener("pointerdown", out);
  }, []); // eslint-disable-line react-hooks/exhaustive-deps
  const apply = (e: FormEvent) => {
    e.preventDefault(); e.stopPropagation();
    const wrong = spec.kind === "dates" ? days.current.find(Boolean) : null, got = wrong ? { problem: wrong } : readCustom(spec, a, b);
    if ("problem" in got) setBad(got.problem); else onApply(got.value);
  };
  const unit = spec.unit ?? (spec.kind === "days" ? "days" : ""), holds = customHolds(spec);
  const input = (n: 0 | 1, name: string) => {
    const v = n ? b : a, put = n ? setB : setA, say = `${label}, ${name.toLowerCase()}`;
    return (
      <div className="viz-custom-in"><label htmlFor={`${id}-${n}`}>{name}{spec.kind === "range" || spec.kind === "number" ? unit && <span className="k-muted"> ({unit})</span> : null}</label>
        {spec.kind === "dates" ? <DateInput id={`${id}-${n}`} value={v} onChange={(x) => { put(x); setBad(null); }} onProblem={(p) => { days.current[n] = p; }} min={spec.min as string | undefined} max={spec.max as string | undefined} placeholder="14 Aug 2025" ariaLabel={say} bad={!!bad} describedBy={`${id}-say`} />
          : <input id={`${id}-${n}`} className="k-input" inputMode="decimal" autoComplete="off" aria-label={unit ? `${say} (${unit})` : say} aria-invalid={bad ? true : undefined} aria-describedby={`${id}-say`} value={v} onChange={(e) => { put(e.target.value); setBad(null); }} />}</div>);
  };
  return (
    <form ref={box} className="viz-custom" data-side={side} data-kind={spec.kind} aria-label={`${label}, custom`} noValidate onSubmit={apply}
      onKeyDown={(e) => { if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); onClose(true); } }}>
      {two ? <>{input(0, "From")}{input(1, "To")}</> : input(0, spec.kind === "days" ? "Days" : "Number")}
      <button className="btn sm">Apply</button>
      <p id={`${id}-say`} className={bad ? "k-note k-down" : "k-note"} role={bad ? "alert" : undefined}>{bad ?? holds}</p>
    </form>
  );
}
