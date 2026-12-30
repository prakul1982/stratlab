import { pct, price } from "../../lib/format";
import { BoxRow, IndexBars } from "../kit/blocks";
import { EvenGrid } from "./EvenGrid";

export interface GapCard { id: string; name: string; gap: number; /** the close paid for one unit, and what the unit holds; without both the card says the days' range */ pay: number | null; holds: number | null; range: string | null }
/** The ETFs furthest from what they hold, a card each: what is paid for a unit and what the unit holds, on one scale. A press opens that ETF's own view. */
export function GapCards({ cards, onOpen, testId }: { cards: GapCard[]; onOpen: (id: string) => void; testId?: string }) {
  return (
    <EvenGrid testId={testId} label="The ETFs furthest from what they hold">{cards.map((c) => (
      <div className="gap-card" key={c.id} data-id={c.id}><BoxRow name={c.id} onOpen={() => onOpen(c.id)} value={pct(c.gap, 1)} tone={Math.abs(c.gap) > 1 ? "down" : undefined}
        below={c.pay != null && c.holds != null ? <IndexBars label={`${c.id}: what is paid and what it holds`} rows={[{ id: "pay", name: "You pay", value: c.pay, text: price(c.pay, "INR"), tint: Math.abs(c.gap) > 1 ? "red" : "grey" }, { id: "holds", name: "It holds", value: c.holds, text: price(c.holds, "INR"), tint: "blue" }]} /> : c.range ? <span className="k-note">{c.range}</span> : undefined}>{c.name}</BoxRow></div>))}
    </EvenGrid>);
}
