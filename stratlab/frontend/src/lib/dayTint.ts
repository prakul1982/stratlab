import type { DatedKind, Tint } from "../components/kit/blocks";

/* The colour of a day's date tile when the day has more than one thing on it (components/DayList). Each thing's own colour is the shared one (kit/blocks: DATED, dateTint); orange, a
 * date of the reader's own within a week or tax due, wins, then the colour of what matters most to the reader. */
const FIRST: DatedKind[] = ["tax", "own", "result", "dividend", "split", "ipo", "market", "expiry", "call", "holiday"];
export function dayTint(rows: { kind: DatedKind; tint: Tint }[]): Tint {
  if (rows.some((r) => r.tint === "orange")) return "orange";
  return [...rows].sort((a, b) => FIRST.indexOf(a.kind) - FIRST.indexOf(b.kind))[0]?.tint ?? "blue";
}
