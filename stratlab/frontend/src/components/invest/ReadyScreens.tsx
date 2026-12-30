import type { ReactNode } from "react";
import type { Filters, ReadyScreen } from "../../lib/screens";
import { BoxRow, type IconName, type Tint } from "../kit/blocks";
import { EvenGrid } from "./EvenGrid";

/** The ready screens in plain words; their filters and counts are the server's (screens.READY). */
const WORDS: Record<string, { name: string; what: string; icon: IconName; tint: Tint }> = {
  growing: { name: "Growing, with little debt", what: "Sales up 15% a year or more, debt under half of equity", icon: "upload", tint: "green" },
  dividend: { name: "Pays a dividend", what: "Paid out 2% or more of its price in a year", icon: "wallet", tint: "gold" },
  returns: { name: "Earns well on its money", what: "ROCE of 20% or more in the last year", icon: "check", tint: "blue" },
  cheap: { name: "Low price for its earnings", what: "P/E of 15 or less, and in profit", icon: "download", tint: "orange" },
  high: { name: "Near its year high", what: "Within 5% of the 52-week high", icon: "pulse", tint: "purple" },
  clean: { name: "No red flag filed", what: "None in the last three months", icon: "shield", tint: "red" },
};
const same = (a: Filters, b: Filters): boolean => { const say = (f: Filters) => JSON.stringify([[...f.sector].sort(), [...f.cap].sort(), [...f.stage].sort(), f.red_flags ?? null, f.insider_buy ?? null, f.surveillance ?? null, Object.entries(f.ranges).filter(([, r]) => r && (r.min != null || r.max != null)).map(([k, r]) => [k, r!.min ?? null, r!.max ?? null]).sort()]); return say(a) === say(b); };

/** Six places to start, each with how many companies meet it now: a press loads its filters, a second press takes them off. */
export function ReadyScreens({ list, now, onPick }: { list: ReadyScreen[] | null; now: Filters; onPick: (f: Filters | null) => void }) {
  return (
    <EvenGrid cols={3} label="Start from a ready screen" testId="ready-screens">{Object.entries(WORDS).map(([id, w]): ReactNode => {
      const s = list?.find((x) => x.id === id), on = !!s && same(s.filters, now);
      return <BoxRow key={id} icon={w.icon} tint={w.tint} name={w.name} on={on} value={s ? s.count.toLocaleString("en-IN") : "…"} onOpen={() => { if (s) onPick(on ? null : s.filters); }} testId={`ready-${id}`}>{w.what}</BoxRow>; })}</EvenGrid>);
}
