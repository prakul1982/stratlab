import { useLayoutEffect, useRef, useState, type ReactNode, type RefObject } from "react";
import { watchSize } from "../../lib/resize";
import { FLOOR_ROWS, LAST_SHARE, moreBelow, nearEnd, phoneFlows, scrollCut, scrollNote, screenRoom } from "../../lib/scrollRows";

/* SCROLL BY SCREEN (owner, Release 87: "it works on screen size, how much of the block a person can see on screen. Then you give a scroll,
 * so they don't have to scroll the whole page and can scroll the specific block"): every item of a list or table is in it; a block is never
 * taller than the screen, and only content taller than that scrolls inside the block (header row sticky, whole rows at rest, a fade while
 * more is below, overscroll contained, reachable by keyboard), never for fewer than three hidden rows. The one way to do it, for lists
 * (ScrollList) and the kit's tables (DataTable, useScrollRows). Owner's reference: Movers' table. CSS: .k-scroll-box / .k-scroll in styles.css.
 * On a phone a list moves with the page unless it would bury the rest of it (lib/scrollRows.ts phoneFlows). */

/** Phone width, as usePhone (kit/DataTable) reads it. */
const onPhone = () => !!window.matchMedia?.("(max-width: 640px)").matches;

/** Whether nothing worth scrolling to follows this list on its page (or in the pop-up that holds it). */
function lastOnPage(list: Element): boolean {
  const page = list.closest(".modal, dialog, main");
  if (!page) return false;
  const end = list.getBoundingClientRect().bottom;
  let far = end;                       // how far down whatever stands after the list goes: its siblings, its card's, its section's, up to the page
  for (let at: Element | null = list; at && at !== page; at = at.parentElement)
    for (let n = at.nextElementSibling; n; n = n.nextElementSibling) { const r = n.getBoundingClientRect(); if (r.height > 0) far = Math.max(far, r.bottom); }
  return far - end <= LAST_SHARE * document.documentElement.clientHeight;
}

/** The rows of a scrolling box: a list's items, a table's body rows, or the rows a list of groups marks as its own (a day's dates: DayList). */
const listRows = (el: HTMLElement): HTMLElement[] => {
  const own = el.querySelectorAll<HTMLElement>("[data-scroll-row]");
  if (own.length) return Array.from(own);
  const only = el.children.length === 1 ? (el.firstElementChild as HTMLElement) : null;
  return Array.from((only && only.children.length > 0 ? only : el).children) as HTMLElement[];
};

/** How tall a box's content is, from its top to its last child's bottom and its padding: its height before a row stretched it. */
function natural(el: Element): number {
  const r = el.getBoundingClientRect(), st = getComputedStyle(el);
  const bottom = Math.max(r.top, ...Array.from(el.children).map((c) => c.getBoundingClientRect().bottom));
  return bottom - r.top + (parseFloat(st.paddingBottom) || 0) + (parseFloat(st.borderBottomWidth) || 0);
}

/** A peer's own height: a card's content, or a column of stacked cards (the last one may stretch to end level, so it is its content). */
function peerNatural(p: Element): number {
  if (p.matches(".k-card")) return natural(p);
  const cards = Array.from(p.children).filter((c) => c.getBoundingClientRect().height > 0);
  if (cards.length > 1) {
    const last = cards[cards.length - 1];
    return last.getBoundingClientRect().top - p.getBoundingClientRect().top + peerNatural(last);
  }
  return natural(p.querySelector(".k-card") ?? p);
}

/** The cards beside this one (a grid's or a flex row's items, tops level) whose content fits them, and how tall the tallest of them is:
 * a long list gives way to it, so the two end level with no blank box under the shorter. null: no such card. */
export function peerHeight(card: Element): number | null {
  let item: Element = card;
  while (item.parentElement && item.parentElement.childElementCount === 1 && item.parentElement !== document.body) item = item.parentElement;
  // a card at the top of a column of cards: the column is the item beside the other card
  const col = item.parentElement;
  if (col && col !== document.body) {
    const cs = getComputedStyle(col);
    if (cs.display.includes("flex") && cs.flexDirection.startsWith("column") && col.parentElement) {
      const rs = getComputedStyle(col.parentElement);
      if (rs.display.includes("grid") || (rs.display.includes("flex") && !rs.flexDirection.startsWith("column"))) return null;   // a card inside a stack: the stack is measured whole
    }
  }
  const row = item.parentElement;
  if (!row) return null;
  const s = getComputedStyle(row);
  if (!(s.display.includes("grid") || (s.display.includes("flex") && !s.flexDirection.startsWith("column")))) return null;
  const top = item.getBoundingClientRect().top, left = item.getBoundingClientRect().left;
  const peers = Array.from(row.children).filter((c) => c !== item && c.getBoundingClientRect().height > 0 && Math.abs(c.getBoundingClientRect().top - top) < 4
    && Math.abs(c.getBoundingClientRect().left - left) > 4 && !c.querySelector(".k-scroll[data-over], .k-tbl-wrap[data-over]"));
  return peers.length ? Math.max(...peers.map(peerNatural)) : null;
}

/** Whether a card stands in a row that can hold another beside it (a grid of two columns or more, a flex row), so another block's height can
 * change its own. A page's stack of sections can't: each section added there made every table already drawn measure itself again (Release 225: a
 * theme's page has 17 of them, one after another). */
export function besideOthers(card: Element): boolean {
  let el: Element | null = card.parentElement;
  for (let i = 0; el && el !== document.body && i < 3; i += 1, el = el.parentElement) {
    const s = getComputedStyle(el);
    if (s.display.includes("grid") && s.gridTemplateColumns.trim().split(/\s+/).length > 1) return true;
    if (s.display.includes("flex") && !s.flexDirection.startsWith("column") && el.childElementCount > 1) return true;
  }
  return false;
}

/** How far down the sticky app header reaches (the phone's top bar), so a block's room starts under it. */
function stickyTop(): number {
  const bar = document.querySelector(".topbar");
  if (!bar) return 0;
  const st = getComputedStyle(bar);
  if (st.display === "none" || !(st.position === "sticky" || st.position === "fixed")) return 0;
  return Math.max(0, bar.getBoundingClientRect().height);
}

/** What a scrolling block shows at rest: whole rows drawn, of how many. */
export interface Scrolled { shown: number; of: number }

/** PHONE COUNT (Release 225): a phone hides the scrollbar, and a block cut on a whole row reads as finished (two of the review's customers
 * read "1 of 47 funds" as the whole list). So under a scrolling block a phone says how many rows there are and where the rest is. */
export function ScrollNote({ cut }: { cut: Scrolled | null }) {
  return cut ? <p className="k-scroll-note" data-testid="k-scroll-note">{scrollNote(cut.shown, cut.of)}</p> : null;
}

/** Sizes `scroller` to the reader's screen: past what fits (the viewport less the sticky header, the block's head and its foot) it scrolls
 * in whole rows, with the fade under it while more is below. Beside a shorter card whose content fits, a long list gives way to it, so the
 * pair ends level. Never for fewer than three hidden rows: then every row shows. `box`: the element whose top and bottom count as the list's
 * (ScrollList's wrapper). `onEnd`: called when the reader nears the end of the rows drawn (a list whose server sends more; `pending`: it still
 * has some, said apart where `onEnd` is held back while a part is on its way). Returns whether
 * it scrolls now. `off`: leave the box as it is. `shape`: how its rows are drawn (a table's rows as cards on a phone): when that changes they are
 * measured before the page is painted, not a frame later (Release 242: a long table stood at its full height for a moment and the page jumped). */
export function useScrollRows(scroller: RefObject<HTMLElement | null>, { box, items = listRows, off = false, shape, onEnd, pending }:
  { box?: RefObject<HTMLElement | null>; items?: (el: HTMLElement) => HTMLElement[]; off?: boolean; shape?: unknown; onEnd?: () => void; pending?: boolean } = {}): Scrolled | null {
  const [over, setOver] = useState<Scrolled | null>(null);
  const end = useRef(onEnd);
  end.current = onEnd;
  const still = useRef(false);         // the server has more of its rows to send
  still.current = pending ?? !!onEnd;
  useLayoutEffect(() => {
    const el = scroller.current, wrap = box?.current ?? null;
    const clear = () => { el?.removeAttribute("data-over"); el?.removeAttribute("data-more"); if (el) el.style.maxHeight = ""; };
    if (!el || off) { clear(); setOver(null); return; }
    const near = () => {
      if (!end.current) return;
      const r = el.getBoundingClientRect();
      const inBox = el.hasAttribute("data-over") ? nearEnd(el.scrollTop, el.clientHeight, el.scrollHeight) : r.bottom - window.innerHeight <= 400;
      if (inBox && r.height > 0) end.current();
    };
    const more = () => { el.toggleAttribute("data-more", el.hasAttribute("data-over") && moreBelow(el.scrollTop, el.clientHeight, el.scrollHeight)); near(); };
    let last: boolean | null = null;  // a phone's list taller than the screen: whether nothing followed it, as last measured
    const run = () => {
      const list = wrap ?? el;
      const top = el.getBoundingClientRect().top + el.clientTop - el.scrollTop;
      const bottoms = items(el).map((r) => r.getBoundingClientRect().bottom - top);
      const card = list.closest(".k-card");
      const lr = list.getBoundingClientRect();
      let head = 0, below = 0;
      if (card) {
        const cr = card.getBoundingClientRect();
        head = lr.top - cr.top;
        below = natural(card) - (lr.bottom - cr.top);
      }
      let avail = screenRoom(window.innerHeight, stickyTop(), head, below);
      const peer = card ? peerHeight(card) : null;
      // beside a shorter card, give way to it, but to no fewer than FLOOR_ROWS rows while the screen has room for them
      if (peer !== null && bottoms.length) avail = Math.min(avail, Math.max(Math.floor(peer - head - below), Math.ceil(bottoms[Math.min(FLOOR_ROWS, bottoms.length) - 1])));
      let cut = scrollCut(bottoms, avail);
      last = cut.over && onPhone() ? lastOnPage(list) : null;
      if (last !== null && phoneFlows(bottoms[bottoms.length - 1], document.documentElement.clientHeight, last, still.current)) cut = { ...cut, over: false };
      if (!cut.over) clear();
      // the box's own edges (its borders, a sideways scrollbar) are added, so the rows' area ends exactly on the last whole row
      else { el.setAttribute("data-over", ""); el.style.maxHeight = `${cut.fit + Math.max(0, el.offsetHeight - el.clientHeight)}px`; }
      more();
      setOver((was) => (!cut.over ? null : was && was.shown === cut.shown && was.of === bottoms.length ? was : { shown: cut.shown, of: bottoms.length }));
    };
    run();
    const content = el.firstElementChild;
    // its own card (a note that opens under the list), and the row it stands in only while something can stand beside it
    const card = (wrap ?? el).closest(".k-card"), row = card?.parentElement ?? null;
    const inRow = () => { if (card && besideOthers(card)) run(); };
    // a phone: what comes after the list often arrives after it, so whether it is the page's last is asked again as the page grows
    const page = (wrap ?? el).closest(".modal, dialog, main");
    const grown = () => { if (last !== null && lastOnPage(wrap ?? el) !== last) run(); };
    const stops = [watchSize(el, run), ...(content ? [watchSize(content, run)] : []), ...(card ? [watchSize(card, run)] : []),
      ...(page ? [watchSize(page, grown)] : []),
      ...(row ? [watchSize(row, inRow)] : []), ...(row?.parentElement ? [watchSize(row.parentElement, inRow)] : [])];
    el.addEventListener("scroll", more, { passive: true });
    window.addEventListener("resize", run);
    window.addEventListener("scroll", near, { passive: true });
    return () => { stops.forEach((s) => s()); el.removeEventListener("scroll", more); window.removeEventListener("resize", run); window.removeEventListener("scroll", near); };
  }, [scroller, box, items, off, shape]);
  return over;
}

/** A list that shows every item and, when it is taller than the screen gives it, scrolls inside its card: whole rows at rest, a fade while
 * more is below, a thin scrollbar, reachable by keyboard (named by `label`), the page not dragged along at its ends. Put the list itself
 * inside (a <ul> whose <li> are the rows, or the rows directly). */
export function ScrollList({ label, children, className, testId, onEnd }: { label: string; children: ReactNode; className?: string; testId?: string; onEnd?: () => void }) {
  const box = useRef<HTMLDivElement>(null), sc = useRef<HTMLDivElement>(null);
  const cut = useScrollRows(sc, { box, onEnd }), over = !!cut;
  return (
    <>
    <div ref={box} className={`k-scroll-box${className ? ` ${className}` : ""}`}>
      <div ref={sc} className="k-scroll" data-testid={testId} role={over ? "region" : undefined} aria-label={over ? label : undefined} tabIndex={over ? 0 : undefined}>{children}</div>
    </div>
    <ScrollNote cut={cut} />
    </>
  );
}
