import type { Figure } from "../../lib/viz";
import { Stat } from "../kit";

/** A row of figures under a picture: a label, the figure, and what it is counted over. Six across a computer, two across a phone. */
export function FigureStrip({ figures, label }: { figures: Figure[]; label: string }) {
  if (!figures.length) return null;
  return (
    <div className="viz-figures" role="list" aria-label={label} data-testid="figure-strip" data-n={figures.length}>
      {figures.map((f) => <Stat key={f.label} item label={f.label} value={f.value} tone={f.tone} note={f.note} />)}
    </div>
  );
}
