import { Search } from "../IconsLite";
import type { ReactNode } from "react";
import type { SpreadTone } from "./Spread";
import "./spread.css";

/** The filter row's search box: what it finds is its name and its placeholder. */
export function Find({ label, value, onChange, placeholder, testId }: { label: string; value: string; onChange: (v: string) => void; placeholder?: string; testId?: string }) {
  return (
    <label className="viz-find"><Search size={16} />
      <input type="search" aria-label={label} placeholder={placeholder ?? label} value={value} onChange={(e) => onChange(e.target.value)} data-testid={testId} autoComplete="off" spellCheck={false} />
    </label>
  );
}

/** What a picture's colours mean, in words. */
export function Key({ items, children }: { items: { tone: SpreadTone | "ink" | "muted"; text: ReactNode; shape?: "bar" | "mark" | "ring" }[]; children?: ReactNode }) {
  return <ul className="viz-key" data-testid="viz-key">{items.map((k, i) => <li key={i} data-tone={k.tone}><i data-shape={k.shape} aria-hidden="true" />{k.text}</li>)}{children && <li>{children}</li>}</ul>;
}
