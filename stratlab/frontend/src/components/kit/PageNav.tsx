import { useCallback, useEffect, useId, useLayoutEffect, useRef, useState } from "react";
import { scrollBehavior } from "../../lib/motion";
import { navTabs, sectionAt, tabsThatFit, type NavItem, type NavTab } from "../../lib/pageNav";
import { usePhone } from "./DataTable";
import { Dialog } from "./Dialog";
import { usePopover } from "./popover";
import { openSection, useSectionOrder } from "./Section";

/** "On this page": a bar one line tall for a long page (a theme, a company, holdings, the tax report). It stays at the top while the page scrolls
 * and marks the section being read. Each link goes to the card with that `id` (give the Card an `id`), opens it if it is closed, and moves focus
 * there. Items with a `group` share a tab that opens a menu of them; a group of one, or a page without groups, is plain links; what doesn't fit
 * the line is behind "More". On a phone the bar is one button with the section's name, and the whole list is a sheet. A section the person moved
 * (kit/Section.tsx) is linked where it now is. (R217, the owner, 24 Dec: the five-column list above every theme was "still trash ui".) */
export function PageNav({ items, label = "On this page" }: { items: NavItem[]; label?: string }) {
  const kept = useSectionOrder();
  const [seq, setSeq] = useState<string[] | null>(null);
  const sig = items.map((x) => `${x.id}|${x.label}|${x.group ?? ""}`).join("\n");
  // in the order the sections are shown: the page's own, or the person's (a kept order moves them with CSS, so their places are measured)
  useLayoutEffect(() => {
    if (!kept?.length) { setSeq(null); return; }
    const at = (id: string) => { const r = document.getElementById(id)?.getBoundingClientRect(); return r ? r.top + window.scrollY : Infinity; };
    setSeq(items.map((x) => x.id).sort((a, b) => at(a) - at(b)));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sig, kept?.join(" ")]);
  const shown = seq ? [...items].sort((a, b) => seq.indexOf(a.id) - seq.indexOf(b.id)) : items;
  const tabs = navTabs(shown);

  const bar = useRef<HTMLElement>(null);
  const { current, stuck, jump } = useReading(bar, shown.map((x) => x.id), sig);
  const phone = usePhone();
  const [open, setOpen] = useState<string | null>(null);
  useEffect(() => { setOpen(null); }, [phone, sig]);
  const go = (id: string) => (e: React.MouseEvent) => {
    if (e.metaKey || e.ctrlKey || e.shiftKey || !document.getElementById(id)) return;       // a new tab, or no such section: the link's own work
    e.preventDefault();
    setOpen(null);
    // the sheet holds the focus until it has gone, so the jump waits for it
    if (phone) window.requestAnimationFrame(() => window.requestAnimationFrame(() => jump(id))); else jump(id);
  };
  const now = shown.find((x) => x.id === current) ?? shown[0];
  if (!now) return null;
  const link = (x: NavItem, className: string) => (
    <a className={className} href={`#${x.id}`} aria-current={x.id === now.id ? "location" : undefined} data-autofocus={x.id === now.id ? "" : undefined}
      onClick={go(x.id)}>{x.label}</a>
  );
  return (
    <nav className="k-pagebar" aria-label={label} ref={bar} data-stuck={stuck || undefined} data-open={open && !phone ? "" : undefined}>
      {phone ? (
        <>
          <button type="button" className="k-pagebar-now" aria-haspopup="dialog" aria-expanded={!!open} onClick={() => setOpen("all")}>
            <span className="k-pagebar-k">{label}</span><b>{now.label}</b><span className="more-caret" aria-hidden="true" />
          </button>
          {open && <Dialog title={label} sheet onClose={() => setOpen(null)}><NavList tabs={tabs} link={link} className="k-navlist sheet" /></Dialog>}
        </>
      ) : <Tabs tabs={tabs} now={now.id} open={open} setOpen={setOpen} link={link} />}
    </nav>
  );
}

type LinkOf = (x: NavItem, className: string) => React.ReactNode;

/** Sections as a list, each group under its name; `bare`: one group's own menu, whose button already says the name. */
function NavList({ tabs, link, className, bare }: { tabs: NavTab[]; link: LinkOf; className: string; bare?: boolean }) {
  const id = useId();
  const grouped = tabs.some((t) => t.items.length > 1);
  if (!grouped || bare) return <ul className={className}>{tabs.flatMap((t) => t.items).map((x) => <li key={x.id}>{link(x, "k-navlist-a")}</li>)}</ul>;
  return (
    <div className={className}>
      {tabs.map((t, i) => (
        <div key={t.key} className="k-navlist-group">
          <p className="k-navlist-k" id={`${id}-${i}`}>{t.label}</p>
          <ul aria-labelledby={`${id}-${i}`}>{t.items.map((x) => <li key={x.id}>{link(x, "k-navlist-a")}</li>)}</ul>
        </div>
      ))}
    </div>
  );
}

const MORE = "more";

/** The tabs on one line: links, buttons that open a menu, and "More" for what the line has no room for. */
function Tabs({ tabs, now, open, setOpen, link }: { tabs: NavTab[]; now: string; open: string | null; setOpen: (k: string | null) => void; link: LinkOf }) {
  const list = useRef<HTMLUListElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const panel = useRef<HTMLDivElement>(null);
  const id = useId();
  const [fit, setFit] = useState(tabs.length);
  const sig = tabs.map((t) => t.label).join("|");
  // measured, because only the browser knows how wide the words are; before the first paint, so nothing is seen to move
  useLayoutEffect(() => {
    const ul = list.current;
    if (!ul) return;
    const measure = () => {
      if (!ul.clientWidth) return;                     // the bar is in a closed view (the company page's Overview)
      const lis = Array.from(ul.children) as HTMLElement[];
      const was = lis.map((l) => l.hidden);
      lis.forEach((l) => { l.hidden = false; });
      const w = lis.map((l) => l.getBoundingClientRect().width);
      lis.forEach((l, i) => { l.hidden = was[i]; });
      const more = w.pop() ?? 0;
      setFit(tabsThatFit(w, ul.clientWidth + 1, more));
    };
    measure();
    const ro = new ResizeObserver(measure);
    ro.observe(ul);
    let live = true;
    void document.fonts?.ready.then(() => { if (live) measure(); });
    return () => { live = false; ro.disconnect(); };
  }, [sig]);
  usePopover(open !== null, (v) => { if (!v) setOpen(null); }, trigger, panel, { focusInto: false });
  // the menu stands under its tab, its words under the tab's, or ends at the bar's right edge when it would run past it; never taller than the
  // screen has room for
  useLayoutEffect(() => {
    const p = panel.current, b = trigger.current, box = list.current?.parentElement;
    if (!open || !p || !b || !box) return;
    const at = b.getBoundingClientRect(), all = box.getBoundingClientRect();
    p.style.left = `${Math.max(-12, Math.min(at.left - all.left - 5, all.width - p.offsetWidth))}px`;
    p.style.maxHeight = `${Math.max(240, window.innerHeight - at.bottom - 24)}px`;
  }, [open, fit]);

  const stops = () => Array.from(list.current?.querySelectorAll<HTMLElement>(":scope > li:not([hidden]) > .k-pagebar-t") ?? []);
  const links = () => Array.from(panel.current?.querySelectorAll<HTMLElement>("a") ?? []);
  const step = (all: HTMLElement[], by: number) => all[(all.indexOf(document.activeElement as HTMLElement) + by + all.length) % all.length]?.focus();
  const key = (e: React.KeyboardEvent) => {
    const inMenu = !!panel.current?.contains(e.target as Node);
    const onOpen = open !== null && e.target === trigger.current;
    if (e.key === "ArrowDown" && inMenu) step(links(), 1);
    else if (e.key === "ArrowUp" && inMenu) step(links(), -1);
    else if (e.key === "ArrowDown" && onOpen) links()[0]?.focus();
    else if (e.key === "ArrowDown" && (e.target as HTMLElement).tagName === "BUTTON") (e.target as HTMLElement).click();
    else if (e.key === "Home" && inMenu) links()[0]?.focus();
    else if (e.key === "End" && inMenu) links().pop()?.focus();
    else if (e.key === "ArrowRight" && !inMenu) step(stops(), 1);
    else if (e.key === "ArrowLeft" && !inMenu) step(stops(), -1);
    else return;
    e.preventDefault();
  };
  // Tab out of the menu closes it
  const left = (e: React.FocusEvent) => {
    const to = e.relatedTarget as Node | null;
    if (open !== null && to && !panel.current?.contains(to) && to !== trigger.current) setOpen(null);
  };
  const rest = tabs.slice(fit);
  const has = (ts: NavTab[]) => ts.some((t) => t.items.some((x) => x.id === now));
  const menu = (k: string, label: string, ts: NavTab[]) => (
    <>
      <button type="button" className="k-pagebar-t" aria-expanded={open === k} aria-controls={open === k ? `${id}-menu` : undefined} aria-current={has(ts) ? "true" : undefined}
        onClick={(e) => { trigger.current = e.currentTarget; setOpen(open === k ? null : k); }}>{label}<span className="more-caret" aria-hidden="true" /></button>
      {open === k && <div className="k-pagebar-menu" id={`${id}-menu`} ref={panel} onMouseDown={(e) => e.preventDefault()}><NavList tabs={ts} link={link} className="k-navlist" bare={k !== MORE} /></div>}
    </>
  );
  return (
    <ul className="k-pagebar-tabs" ref={list} onKeyDown={key} onBlur={left}>
      {tabs.map((t, i) => (
        <li key={t.key} hidden={i >= fit}>{t.items.length > 1 ? menu(t.key, t.label, [t]) : link({ ...t.items[0], label: t.label }, "k-pagebar-t")}</li>
      ))}
      <li key={MORE} hidden={rest.length === 0}>{menu(MORE, "More", rest)}</li>
    </ul>
  );
}

/** The section jumped to: `top` is where it came to rest on the screen (null while it is on its way), `h` how tall the page was then. */
type Pin = { id: string; top: number | null; h: number };
const SCROLL_KEYS = new Set(["PageDown", "PageUp", "Home", "End", "ArrowDown", "ArrowUp", " "]);
const topOf = (id: string) => { const s = document.getElementById(id); return s?.getClientRects().length ? s.getBoundingClientRect().top : null; };
const pageH = () => document.documentElement.scrollHeight;

/** Which section is being read, whether the bar is held at the top, and the way to a section. The section jumped to stays the marked one until
 * the reader scrolls: the sections flown past on the way are never marked, nor is its neighbour when the page ends before it reaches the top.
 * It stays where it is on the screen too: a chart above it that draws late would push it down, out of sight. */
function useReading(bar: React.RefObject<HTMLElement | null>, ids: string[], sig: string) {
  const [current, setCurrent] = useState<string | null>(null);
  const [stuck, setStuck] = useState(false);
  const pin = useRef<Pin | null>(null);
  const list = useRef(ids);
  list.current = ids;
  const again = useRef<() => void>(() => {});
  useEffect(() => {
    let raf = 0, still: ReturnType<typeof setTimeout> | undefined;
    const settle = (p: Pin) => {
      if (pin.current !== p) return;
      if (pageH() !== p.h) {                             // the page grew while it was on its way there: go to where the section is now
        p.h = pageH();
        document.getElementById(p.id)?.scrollIntoView({ behavior: "auto", block: "start" });
        soon();
        return;
      }
      // at rest at the section, or as near as the page's end lets it; anywhere else, the reader went their own way
      const top = topOf(p.id), under = bar.current?.getBoundingClientRect().bottom ?? 0;
      if (top != null && top >= under - 4 && top < window.innerHeight) p.top = top; else { pin.current = null; soon(); }
    };
    /** Is the section jumped to still the one being read? */
    const pinned = (p: Pin): boolean => {
      if (p.top == null) { clearTimeout(still); still = setTimeout(() => settle(p), 180); return true; }
      const top = topOf(p.id), h = pageH();
      if (top == null) return false;
      if (Math.abs(top - p.top) >= 4) {
        if (h === p.h) return false;                     // the reader scrolled
        window.scrollBy({ top: top - p.top, behavior: "auto" });
      }
      p.h = h;
      return true;
    };
    const read = () => {
      raf = 0;
      const el = bar.current;
      if (!el || !el.getClientRects().length) return;
      const r = el.getBoundingClientRect();
      setStuck(window.scrollY > 0 && r.top <= (parseFloat(getComputedStyle(el).top) || 0) + 0.5);
      const m = el.closest("main")?.getBoundingClientRect();       // held, its colour and its line run to the page's own edges
      if (m) { el.style.setProperty("--bar-l", `${Math.min(0, m.left - r.left)}px`); el.style.setProperty("--bar-r", `${Math.min(0, r.right - m.right)}px`); }
      if (pin.current) {
        if (pinned(pin.current)) { setCurrent(pin.current.id); return; }
        pin.current = null;
      }
      setCurrent(sectionAt(list.current.map((id) => ({ id, top: document.getElementById(id)?.hasAttribute("data-pending") ? null : topOf(id) })), r.bottom + Math.min(140, window.innerHeight * 0.2),
        window.scrollY > 0 && window.innerHeight + window.scrollY >= pageH() - 2));
    };
    const soon = () => { if (!raf) raf = window.requestAnimationFrame(read); };
    // the reader takes over: a scroll of their own, or a press on the page (a fold they open must not move under them)
    const own = (e: Event) => {
      if (e instanceof KeyboardEvent && !SCROLL_KEYS.has(e.key)) return;
      if ((e.type === "keydown" || e.type === "pointerdown") && bar.current?.contains(e.target as Node)) return;
      pin.current = null;
    };
    again.current = soon;
    read();
    window.addEventListener("scroll", soon, { passive: true });
    window.addEventListener("resize", soon);
    window.addEventListener("wheel", own, { passive: true });
    window.addEventListener("touchmove", own, { passive: true });
    window.addEventListener("keydown", own);
    window.addEventListener("pointerdown", own);
    const ro = new ResizeObserver(soon);               // a card that fills in later moves the ones under it
    ro.observe(document.body);
    return () => {
      if (raf) window.cancelAnimationFrame(raf);
      clearTimeout(still);
      ro.disconnect();
      window.removeEventListener("scroll", soon);
      window.removeEventListener("resize", soon);
      window.removeEventListener("wheel", own);
      window.removeEventListener("touchmove", own);
      window.removeEventListener("keydown", own);
      window.removeEventListener("pointerdown", own);
    };
  }, [bar, sig]);
  const jump = useCallback((id: string) => {
    const el = document.getElementById(id);
    if (!el) return;
    pin.current = { id, top: null, h: pageH() };
    setCurrent(id);
    openSection(el);
    el.scrollIntoView({ behavior: scrollBehavior(), block: "start" });
    if (!el.hasAttribute("tabindex")) el.setAttribute("tabindex", "-1");
    el.focus({ preventScroll: true });
    again.current();
  }, []);
  return { current, stuck, jump };
}
