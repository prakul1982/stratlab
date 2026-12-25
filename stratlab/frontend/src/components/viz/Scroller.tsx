import { useEffect, useRef, type ReactNode } from "react";
import { watchSize } from "../../lib/resize";
import "./spread.css";

/** A part of a picture with more in it than it has room for: it scrolls inside its own height and fades at the foot while there is more below (the owner: no "show
 * more"). `onNear`: asked as the reader nears its end, for a list whose server sends it a page at a time. */
export function Scroller({ high, label, testId, className = "", onNear, children }: { high: number; label: string; testId?: string; className?: string; onNear?: () => void; children: ReactNode }) {
  const box = useRef<HTMLDivElement>(null);
  const near = useRef(onNear);
  near.current = onNear;
  const look = () => {
    const b = box.current;
    if (!b) return;
    const left = b.scrollHeight - b.scrollTop - b.clientHeight;
    b.toggleAttribute("data-cut", left > 6);
    b.tabIndex = b.scrollHeight > b.clientHeight + 6 ? 0 : -1;
    if (left < 160 && b.scrollTop > 0) near.current?.();
  };
  useEffect(() => { look(); const b = box.current; return b ? watchSize(b, look) : undefined; });
  return <div className={`viz-scroll ${className}`.trim()} ref={box} role="group" aria-label={label} data-testid={testId} style={{ maxHeight: high }} onScroll={look}>{children}</div>;
}
