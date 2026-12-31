import { useEffect, useLayoutEffect, useRef, useSyncExternalStore, type ReactNode, type RefObject } from "react";
import { showWhole } from "../../lib/keepInView";
import { createPortal } from "react-dom";
import { Close } from "../IconsLite";
import { firstFocus, trapTab } from "../../lib/focusTrap";
import { closestSafe } from "../../lib/closestSafe";

/* One behaviour for everything that floats over the page.
 *
 *  - A dialog (Dialog, or useDialogFocus on your own box: the command palette, the phone menu) is modal: focus moves
 *    into it, Tab and Shift+Tab go round inside it, Esc closes it, and when it closes focus goes back to whatever opened
 *    it (or, when that is gone, to `fallback`, else the page's heading). Dialogs stack: only the top one listens.
 *  - A popover (usePopover: a menu, an (i), a rule word's editor) is not modal: focus moves into it, Esc or a click
 *    outside closes it, and focus goes back to its button when it closes with focus inside it or lost.
 */

/** Where focus lands when the thing that opened a dialog has gone (a removed row's Edit button): the page's heading. */
function pageHeading(): HTMLElement | null {
  const h = document.querySelector<HTMLElement>("main h1") ?? document.querySelector<HTMLElement>("main");
  if (h && !h.hasAttribute("tabindex")) h.setAttribute("tabindex", "-1");
  return h;
}

/** Focus `el` without scrolling the page when it's already on screen; else bring it into view. */
function focusEl(el: HTMLElement | null | undefined) {
  if (!el || !el.isConnected) return false;
  el.focus({ preventScroll: true });
  if (document.activeElement !== el) return false;
  const r = el.getBoundingClientRect();
  if (r.bottom < 0 || r.top > window.innerHeight) el.scrollIntoView({ block: "center" });
  return true;
}

// the last element focused outside every dialog: what a dialog opened from a menu item that is now gone goes back to
let lastOutside: HTMLElement | null = null;
const stack: { coach?: boolean }[] = [];
const watchers = new Set<() => void>();
const changed = () => watchers.forEach((f) => f());
/** How many dialogs are open that aren't a coachmark (the tour's pointer): the palette, a confirm, the welcome question.
 * The tour waits while there is one, so only one layer is ever in front. */
export function useDialogsOpen(): number {
  return useSyncExternalStore((f) => { watchers.add(f); return () => { watchers.delete(f); }; }, () => stack.filter((d) => !d.coach).length, () => 0);
}
if (typeof document !== "undefined") {
  document.addEventListener("focusin", (e) => {
    const t = e.target;
    // (rel109) the target can be the document or window, which have no closest
    if (t instanceof HTMLElement && t !== document.body && !t.closest("[aria-modal=true]")) lastOutside = t;
  }, true);
}

export interface DialogFocusOptions {
  /** Esc, unless something inside (a suggestion list, an (i)) handled it first. */
  onEscape?: () => void;
  /** What gets focus first: an element, else the first `[data-autofocus]`, field, then button (not the close ×). */
  initial?: () => HTMLElement | null | undefined;
  /** Where focus goes on close when the opener has gone. */
  fallback?: () => HTMLElement | null | undefined;
  /** A coachmark (the tour's pointer), not a dialog: it doesn't count as one for `useDialogsOpen`. */
  coach?: boolean;
}

/** Makes `ref` a modal while `active`: focus in, Tab kept inside, Esc closes, focus back to the opener on close. */
export function useDialogFocus(ref: RefObject<HTMLElement | null>, active: boolean, opts: DialogFocusOptions = {}) {
  const o = useRef(opts);
  o.current = opts;
  useEffect(() => {
    if (!active) return;
    const box = ref.current;
    if (!box) return;
    const me = { coach: !!o.current.coach };
    stack.push(me);
    changed();
    const ae = document.activeElement as HTMLElement | null;
    const opener = ae && ae !== document.body && !box.contains(ae) ? ae : lastOutside;
    const first = () => {
      const pick = o.current.initial?.() ?? firstFocus(box);
      if (pick) pick.focus();
      else { if (!box.hasAttribute("tabindex")) box.setAttribute("tabindex", "-1"); box.focus(); }
    };
    first();
    const top = () => stack[stack.length - 1] === me;
    const key = (e: KeyboardEvent) => {
      if (!top()) return;
      if (e.key === "Escape") {
        if (e.defaultPrevented || !o.current.onEscape) return;
        e.preventDefault();
        o.current.onEscape();
      } else trapTab(e, box);
    };
    // focus that lands outside (a click on the page behind, a script) comes back in
    const into = (e: FocusEvent) => {
      if (!top() || box.contains(e.target as Node)) return;
      if (closestSafe(e.target, "[aria-modal=true]")) return;
      first();
    };
    document.addEventListener("keydown", key);
    document.addEventListener("focusin", into);
    return () => {
      document.removeEventListener("keydown", key);
      document.removeEventListener("focusin", into);
      const i = stack.indexOf(me);
      if (i >= 0) stack.splice(i, 1);
      changed();
      // back to the opener once this dialog has gone; if it went too (a removed row), to the fallback or the heading
      const back = () => {
        const now = document.activeElement;
        if (now && now !== document.body && now.isConnected && !box.contains(now)) return;   // something else took focus on purpose
        if (!focusEl(opener)) if (!focusEl(o.current.fallback?.())) focusEl(pageHeading());
      };
      queueMicrotask(back);
    };
  }, [active, ref]);
}

/** A modal dialog: a title row with a close button, the content, a dimmed page behind it. Esc, the × and a click on the
 * dimmed page close it; focus stays inside while it's open and goes back to what opened it. */
export function Dialog({ title, onClose, children, wide, sheet, fallback, label, startOnClose }: {
  title: string; onClose: () => void; children: ReactNode; wide?: boolean;
  /** A sheet from the bottom of the screen (a phone's filters), not a box in its middle. */
  sheet?: boolean;
  /** Focus starts on the close button, not on a choice inside (a question nobody should answer by accident with Enter). */
  startOnClose?: boolean;
  /** Where focus goes when the button that opened this is gone after it closes (a removed row's neighbour). */
  fallback?: () => HTMLElement | null | undefined;
  /** The dialog's name for screen readers, when it isn't the title. */
  label?: string;
}) {
  const box = useRef<HTMLDivElement>(null);
  useDialogFocus(box, true, { onEscape: onClose, fallback, initial: startOnClose ? () => box.current?.querySelector<HTMLElement>("[data-close]") : undefined });
  // drawn at the end of the page, not inside whatever opened it (Instinct #11, 2 Nov: a delete-confirm under the dark backdrop, the
  // open side panel catching the confirm's clicks): an opener inside Market Watch's panel or Home (each a CSS container, which
  // holds a fixed box inside it) kept the dimmed page and the box inside that part of the page, under the panel's own layer
  return createPortal(
    <div className={`modal-back${sheet ? " sheet" : ""}`} onMouseDown={(e) => { if (e.target === e.currentTarget) onClose(); }}>
      <div className={`modal${wide ? " wide" : ""}${sheet ? " sheet" : ""}`} role="dialog" aria-modal="true" aria-label={label ?? title} ref={box}>
        <div className="modal-head">
          <h2 className="h2">{title}</h2>
          <button type="button" className="icon-btn" data-close aria-label="Close" onClick={onClose}><Close /></button>
        </div>
        {children}
      </div>
    </div>,
    document.body,
  );
}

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
    if (!p.closest("[aria-modal=true]")) showWhole(p, trigger.current);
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
