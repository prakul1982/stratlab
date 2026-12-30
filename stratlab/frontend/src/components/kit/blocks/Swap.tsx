import { useLayoutEffect, useRef, type ReactNode } from "react";
import { swap } from "../../../lib/move";
/** The contents under tabs, a switch or a menu: when `at` changes they cross over from the side the new choice stands on and the height follows, so nothing jumps.
 * `order` is the choices as they stand on screen. */
export function Swap({ at, order, children, className }: { at: string; order: readonly string[]; children: ReactNode; className?: string }) {
  const box = useRef<HTMLDivElement>(null), pane = useRef<HTMLDivElement>(null), was = useRef({ at, h: 0 });
  useLayoutEffect(() => {
    const prev = was.current;
    if (prev.at !== at) swap(box.current, pane.current, prev.h, order.indexOf(at) >= order.indexOf(prev.at) ? 1 : -1);
    was.current = { at, h: box.current?.offsetHeight ?? 0 };
  }, [at]); // eslint-disable-line react-hooks/exhaustive-deps
  useLayoutEffect(() => {
    if (!box.current || typeof ResizeObserver === "undefined") return;
    const ro = new ResizeObserver(() => { if (box.current) was.current.h = box.current.offsetHeight; });
    ro.observe(box.current);
    return () => ro.disconnect();
  }, []);
  return <div ref={box} className={className}><div ref={pane}>{children}</div></div>;
}
