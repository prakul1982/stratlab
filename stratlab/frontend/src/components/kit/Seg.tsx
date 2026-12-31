import { useLayoutEffect, type KeyboardEvent } from "react";
import { useMarker } from "./blocks/useMarker";

/** `short`: the label a phone shows, so the choices fit on one line; the full label stays its name (DI-028). */
export type Choice = { value: string; label: string; disabled?: boolean; short?: string };

/** A switch for 2 to 4 choices, as wide as its choices and never stretched. A radio group for screen readers: one tab
 * stop, arrow keys move and choose. More than four choices belong in a ChipBar. `label` names the group ("Range"). */
export function Seg({ label, options, value, onChange }: { label: string; options: Choice[]; value: string; onChange: (v: string) => void }) {
  const box = useMarker<HTMLDivElement>(value, '[aria-checked="true"]');
  if (import.meta.env.DEV && (options.length < 2 || options.length > 4)) console.warn(`Seg "${label}" has ${options.length} choices; use 2 to 4 (a ChipBar for more).`);
  // Where the choices don't fit in a row, they stand closer (31 Dec 2026: Positioning's two choices stacked for the want of a few pixels), and where that isn't enough they stack: two by two when there are four, else one under another, every button the same
  // width and none wrapping its words (UI-FIX-1, R4/R5). Measured, because only the browser knows how wide the words are.
  const sig = options.map((o) => `${o.label}|${o.short ?? ""}`).join("/");
  useLayoutEffect(() => {
    const el = box.current;
    if (!el) return;
    const fit = () => {
      const over = () => el.scrollWidth > el.clientWidth + 1;
      el.removeAttribute("data-stack");
      if (!over()) return;
      el.setAttribute("data-stack", "0"); if (!over()) return;
      if (el.children.length === 4) { el.setAttribute("data-stack", "2"); if (!over()) return; }
      el.setAttribute("data-stack", "1");
    };
    fit();
    let w = el.parentElement?.clientWidth ?? 0;
    const ro = new ResizeObserver(() => { const now = el.parentElement?.clientWidth ?? 0; if (now !== w) { w = now; fit(); } });
    if (el.parentElement) ro.observe(el.parentElement);
    return () => ro.disconnect();
  }, [sig]);
  const enabled = options.filter((o) => !o.disabled);
  const stop = enabled.some((o) => o.value === value) ? value : enabled[0]?.value;
  const key = (e: KeyboardEvent) => {
    const step = e.key === "ArrowRight" || e.key === "ArrowDown" ? 1 : e.key === "ArrowLeft" || e.key === "ArrowUp" ? -1 : 0;
    if (!step || !enabled.length) return;
    e.preventDefault();
    const at = enabled.findIndex((o) => o.value === value);
    const next = enabled[(at + step + enabled.length) % enabled.length];
    onChange(next.value);
    window.requestAnimationFrame(() => box.current?.querySelector<HTMLElement>(`[data-v="${CSS.escape(next.value)}"]`)?.focus());
  };
  return (
    <div className="k-seg kb-slide" role="radiogroup" aria-label={label} ref={box} onKeyDown={key}>
      {options.map((o) => (
        <button key={o.value} type="button" role="radio" aria-checked={o.value === value} data-v={o.value} disabled={o.disabled}
          tabIndex={o.value === stop ? 0 : -1} onClick={() => onChange(o.value)}>
          {o.short ? <><span className="k-seg-long">{o.label}</span><span className="k-seg-short" aria-hidden="true">{o.short}</span></> : o.label}</button>
      ))}
    </div>
  );
}
