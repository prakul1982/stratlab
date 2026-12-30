import type { ReactNode } from "react";
import { Meter } from "../kit/BarList";
import type { Tint } from "../kit/blocks";
import "./invest.css";

/** A figure in a table with its bar before it, on the scale of the whole list. */
export function BarCell({ pct, tint = "blue", children }: { pct: number | null; tint?: Tint; children: ReactNode }) {
  return <span className="inv-barcell" data-tint={tint}>{pct != null && <Meter pct={pct} />}<b>{children}</b></span>;
}
