import type { ReactNode } from "react";
import type { Figure as Plain } from "../../lib/viz";
import { Stat } from "../kit";

/** A figure of the strip: its note may hold a link. */
export type StripFigure = Omit<Plain, "note"> & { note?: ReactNode; testId?: string };

/** A row of figures under a picture: a label, the figure, and what it is counted over. Six across a computer, two across a phone. */
export function FigureStrip({ figures, label, wait = 0 }: { figures: StripFigure[]; label: string;
  /** while any read the strip draws from is still on its way: how many figures it will have. It stands at that size, blank, until all are in, so
   * no figure is drawn in one column and moved to another when the next read lands (Market mood, 26 Dec) */
  wait?: number }) {
  if (wait) return <div className="viz-figures wait" aria-hidden="true" data-n={wait}>{Array.from({ length: wait }, (_, i) => <Stat key={i} label={"\u00a0"} value={"\u00a0"} note={<>{"\u00a0"}<br />{"\u00a0"}</>} />)}</div>;
  if (!figures.length) return null;
  return (
    <div className="viz-figures" role="list" aria-label={label} data-testid="figure-strip" data-n={figures.length}>
      {figures.map((f) => <Stat key={f.label} item label={f.label} value={f.value} tone={f.tone} note={f.note} testId={f.testId} />)}
    </div>
  );
}
