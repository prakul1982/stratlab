import type { ReactNode } from "react";
import type { SpreadTone } from "./Spread";
import type { Tint } from "../kit/blocks";
import "./spread.css";

/** What a picture's colours mean, in words. */
export function Key({ items, children }: { items: { tone?: SpreadTone | "ink" | "muted"; /** or a colour of the blocks, where the picture is drawn in them */ tint?: Tint; text: ReactNode; shape?: "bar" | "mark" | "ring" }[]; children?: ReactNode }) {
  return <ul className="viz-legend" data-testid="viz-key">{items.map((k, i) => <li key={i} data-tone={k.tone} data-tint={k.tint}><i data-shape={k.shape} aria-hidden="true" />{k.text}</li>)}{children && <li>{children}</li>}</ul>;
}
