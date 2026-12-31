import { useEffect, useLayoutEffect, useRef, type RefObject } from "react";
import { firstFocus } from "../../lib/focusTrap";
import { showWhole } from "../../lib/popPlace";

/** A popover's focus: into `panel` when it opens (its first `[role=menuitem]`, field or button, else the panel), Esc
 * and a click outside close it, and focus goes back to `trigger` when it closes with focus inside it or lost. */
export function usePopover(open: boolean, setOpen: (v: boolean) => void, trigger: RefObject<HTMLElement | null>, panel: RefObject<HTMLElement | null>,
  { focusInto = true, outside, keepIn = true }: { focusInto?: boolean; outside?: RefObject<HTMLElement | null>; /** false: the menu picks its own side */ keepIn?: boolean } = {}) {
  const close = useRef(setOpen);
  close.current = setOpen;
  const was = useRef(false);
  // it stays on the screen, whatever its button stands beside: past the right edge it moves back by what is over, never past the left one (31 Dec 2026: "+ Add exit
  // rule", a link at the end of its row, opened an editor a third of which was outside the page)
  useLayoutEffect(() => {
    const p = open ? panel.current : null;
    if (!p || getComputedStyle(p).position !== "absolute") return;
    if (!p.closest("[aria-modal='true']")) showWhole(p, trigger.current);
    if (!keepIn) return;
    const r = p.getBoundingClientRect(), wide = document.documentElement.clientWidth;
    const by = r.right > wide - 8 ? Math.max(8 - r.left, wide - 8 - r.right) : r.left < 8 ? 8 - r.left : 0;
    if (Math.abs(by) >= 1) p.style.translate = `${Math.round(by)}px 0`;
    return () => { p.style.translate = ""; };
  }, [open, panel, trigger, keepIn]);
  useEffect(() => {
    if (open) {
      was.current = true;
      const p = panel.current;
      if (focusInto && p) {
        // a field before a button, as a dialog does: the first stop in a number's editor was its (i), so what was typed went nowhere (Release 226)
        const el = p.querySelector<HTMLElement>("[role=menuitem]") ?? firstFocus(p);
        if (el) el.focus();
        else { if (!p.hasAttribute("tabindex")) p.setAttribute("tabindex", "-1"); p.focus(); }
      }
      const key = (e: KeyboardEvent) => {
        if (e.key !== "Escape" || e.defaultPrevented) return;
        e.preventDefault();          // handled: a dialog behind this stays open
        close.current(false);
        trigger.current?.focus();
      };
      const down = (e: PointerEvent) => {
        const t = e.target as Node;
        const wrap = outside?.current;
        // a press elsewhere closes it and leaves the focus to what was pressed: putting it back on the button scrolled the page under the
        // pointer, so the press never became a click (owner, 7 Nov: "i still have to click multiple times")
        if (wrap ? !wrap.contains(t) : !panel.current?.contains(t) && !trigger.current?.contains(t)) { was.current = false; close.current(false); }
      };
      document.addEventListener("keydown", key, true);
      document.addEventListener("pointerdown", down);
      return () => { document.removeEventListener("keydown", key, true); document.removeEventListener("pointerdown", down); };
    }
    if (was.current) {
      was.current = false;
      // closed: focus was inside the panel (now gone) or nowhere, so it goes back to the button
      const now = document.activeElement;
      if (!now || now === document.body || !now.isConnected) trigger.current?.focus();
    }
  }, [open, focusInto, panel, trigger, outside]);
}
