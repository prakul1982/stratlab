import { useState } from "react";
import { Range } from "../kit/Range";

/** R211: one input of a calculator on the company page: its name, its number to type and its slider. What is typed counts when it is left or Enter
 *  is pressed, kept inside the slider's range (or, with `free`, taken as typed). */
export function InputRow({ name, unit, value, min, max, step, onChange, free = false, hint }: { name: string; unit: string; value: number; min: number;
  max: number; step: number; onChange: (v: number) => void; free?: boolean; hint?: string }) {
  const show = (v: number) => (step >= 1 ? Math.round(v).toLocaleString("en-US", { useGrouping: false }) : v.toFixed(1));
  const [typed, setTyped] = useState<string | null>(null);
  const commit = () => {
    const v = parseFloat((typed ?? "").replace(/,/g, ""));
    if (typed != null && Number.isFinite(v)) onChange(free ? v : Math.min(max, Math.max(min, v)));
    setTyped(null);
  };
  // the box is as wide as its number: a company's sales of 976534 crore read "9765"
  const wide = Math.max((typed ?? show(value)).length, show(value).length);
  return (
    <div className="cw-input">
      <span className="cw-input-k">{name}{hint && <span className="cw-input-hint">{hint}</span>}</span>
      <span className="cw-input-box">
        <input className="k-input te-num" inputMode="decimal" aria-label={`${name}, ${unit}`} style={wide > 4 ? { width: `calc(${wide}ch + 36px)` } : undefined} value={typed ?? show(value)} onChange={(e) => setTyped(e.target.value)}
          onFocus={(e) => e.currentTarget.select()} onBlur={commit} onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); commit(); } }} />
        <span aria-hidden="true">{unit}</span>
      </span>
      <Range label={name} value={Math.min(max, Math.max(min, value))} min={min} max={max} step={step} onChange={(v) => { setTyped(null); onChange(v); }} />
    </div>
  );
}
