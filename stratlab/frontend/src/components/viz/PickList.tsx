import { useEffect, useLayoutEffect, useRef, useState, type RefObject } from "react";
import type { PickOption } from "./FilterBar";

/** A drop-down's open list, in the site's own look: a tick on the chosen one, "Custom…" last under a line. It is drawn for a mouse only: the browser's own drop-down under it keeps
 * its words, its keys and its touch list, so a keyboard, a screen reader and a phone have what they always had. */
export function PickList({ select, options, value, custom, onPick, onClose }: { select: RefObject<HTMLSelectElement | null>; options: PickOption[]; value?: string; custom?: string; onPick: (v: string) => void; onClose: () => void }) {
  const box = useRef<HTMLDivElement>(null), close = useRef(onClose), [side, setSide] = useState<"left" | "right">("left");
  close.current = onClose;
  useLayoutEffect(() => {
    const el = box.current;
    if (!el) return;
    if (el.getBoundingClientRect().right > document.documentElement.clientWidth - 8) setSide("right");
    // the chosen one in view, in the list alone: the page stays where it is
    const on = el.querySelector<HTMLElement>("[data-on]");
    if (on && on.offsetTop + on.offsetHeight > el.clientHeight) el.scrollTop = on.offsetTop - el.clientHeight / 2;
  }, []);
  useEffect(() => {
    const out = (e: Event) => { const t = e.target as Node; if (!box.current?.contains(t) && t !== select.current) close.current(); };
    const key = (e: KeyboardEvent) => { if (e.key === "Escape") e.preventDefault(); if (e.key === "Escape" || e.key === "Tab" || e.key === "Enter") close.current(); };
    const away = (e: Event) => { if (!(e.target instanceof Node && box.current?.contains(e.target))) close.current(); };
    document.addEventListener("pointerdown", out); document.addEventListener("keydown", key, true); window.addEventListener("resize", away);
    return () => { document.removeEventListener("pointerdown", out); document.removeEventListener("keydown", key, true); window.removeEventListener("resize", away); };
  }, [select]);
  const row = (o: PickOption, last?: boolean) => (
    <button key={o.value} type="button" tabIndex={-1} data-on={o.value === value ? "" : undefined} data-last={last ? "" : undefined} onMouseDown={(e) => e.preventDefault()} onClick={() => onPick(o.value)}><span>{o.label}</span>
      <svg width="14" height="11" viewBox="0 0 14 11" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M1.500 5.500l3.700 3.800L12.500 1.500" /></svg></button>);
  const groups = [...new Set(options.map((o) => o.group ?? ""))];
  return (
    <div ref={box} className="viz-list" data-side={side} aria-hidden="true">
      {groups.map((g) => <div key={g}>{g && <span className="viz-list-g">{g}</span>}{options.filter((o) => (o.group ?? "") === g).map((o) => row(o))}</div>)}
      {custom && row({ value: custom, label: "Custom…" }, true)}
    </div>);
}
/** Whether a press opens the site's own list: a mouse on a screen wide enough; a finger or a pen keeps the device's. */
export const ownList = (pointer: string) => pointer === "mouse" && window.matchMedia("(min-width: 641px)").matches;
