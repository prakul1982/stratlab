import { createContext, useContext, useRef } from "react";
/** The title line of a part under a page's picture (viz/Behind.tsx): the one card that stands in the part puts its (i) and its controls there, beside the part's own
 * name, instead of a second title line under the first. `info` and `tools` are null for the moment before the line is drawn. */
export interface Bar { info: HTMLElement | null; tools: HTMLElement | null; /** the heading already on that line, so the card's own isn't a second one of the same words */ head?: string }
export const PartBar = createContext<Bar | null>(null);
/** The same line, offered to the cards in the part. The first that asks has it; a part of several cards says so (BehindPart `titled`) and each keeps its own title. */
export const CardBar = createContext<(Bar & { owner: { current: string } }) | null>(null);
export function useCardBar(id: string, wanted: boolean): Bar | null {
  const bar = useContext(CardBar), mine = useRef(false);
  if (!bar || !wanted) return null;
  if (!bar.owner.current) bar.owner.current = id;
  mine.current = bar.owner.current === id;
  return mine.current ? bar : null;
}
