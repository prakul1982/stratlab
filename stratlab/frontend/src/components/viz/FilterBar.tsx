import { useEffect, useId, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { customLabel, moreFiltersLabel, parseCustom, saysAny, type CustomSpec, type FilterChip } from "./chips";
import { CustomBox } from "./Custom";
import { ownList, PickList } from "./PickList";

export interface PickOption { value: string; label: string; /** options under one heading */ group?: string }

const CUSTOM = "custom";

/** One filter or view choice, as a drop-down that says its own name and what it stands at ("Size: Large"), marked when it isn't at its default.
 * `custom`: a choice with fixed steps of a number, a date or a length of time ends with "Custom…", which opens small boxes in place under it for any value the
 * data holds; the value is then one string (chips.ts parseCustom reads it), and the drop-down says it in words. */
export function Pick({ label, value, options, onChange, fallback, testId, disabled, custom }: { label: string; value: string; options: PickOption[]; onChange: (v: string) => void;
  /** the default's value: anything else is marked as changed */ fallback?: string; testId?: string; /** the plan or the page doesn't offer it now */ disabled?: boolean; custom?: CustomSpec }) {
  const [typing, setTyping] = useState(false), [list, setList] = useState(false), select = useRef<HTMLSelectElement>(null);
  const press = useRef("mouse");
  const choose = (v: string) => { setList(false); if (custom && v === CUSTOM) setTyping(true); else { setTyping(false); if (v !== value) onChange(v); } };
  const kind = parseCustom(value)?.kind, own = kind && (!custom || kind === (custom.kind === "days" ? "number" : custom.kind)) ? { value, label: customLabel(value, custom?.unit ?? (custom?.kind === "days" ? "days" : "")) } : null;   // without `custom` (the days held aren't read yet) a value typed before still says itself
  const now = own ?? options.find((o) => o.value === value) ?? options[0];
  const groups = [...new Set(options.map((o) => o.group ?? ""))];
  const opt = (o: PickOption) => <option key={o.value} value={o.value}>{o.label}</option>;
  const pick = (
    <label className="viz-pick" data-on={fallback !== undefined && value !== fallback ? "" : undefined} data-any={saysAny(now?.label)} data-off={disabled ? "" : undefined} data-list={list ? "" : undefined}>
      <span className="viz-pick-k">{label}</span><span className="viz-pick-v" aria-hidden="true">{now?.label}</span>
      <svg width="10" height="6" viewBox="0 0 10 6" aria-hidden="true"><path d="M1 1l4 4 4-4" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" /></svg>
      <select ref={select} aria-label={label} value={now?.value} disabled={disabled}
        onMouseDown={(e) => { if (e.button !== 0 || !ownList(press.current)) return; e.preventDefault(); select.current?.focus({ preventScroll: true }); setList(!list); }} onPointerDown={(e) => { press.current = e.pointerType; }} onChange={(e) => choose(e.target.value)} data-testid={testId}>
        {groups.map((g) => (g ? <optgroup key={g} label={g}>{options.filter((o) => o.group === g).map(opt)}</optgroup> : options.filter((o) => !o.group).map(opt)))}
        {own && opt(own)}
        {custom && <option value={CUSTOM}>Custom…</option>}
      </select>
      {list && !disabled && <PickList select={select} options={own ? [...options, own] : options} value={now?.value} custom={custom ? CUSTOM : undefined} onPick={choose} onClose={() => setList(false)} />}
    </label>
  );
  if (!custom) return pick;
  return (
    <div className="viz-pick-box" data-typing={typing ? "" : undefined}>{pick}
      {typing && !disabled && <CustomBox label={label} spec={custom} value={value} onApply={(v) => { setTyping(false); onChange(v); select.current?.focus(); }} onClose={(back) => { setTyping(false); if (back) select.current?.focus(); }} />}
    </div>
  );
}

/** The filters behind "More filters", under the subject they belong to. */
export interface MoreGroup { name: string; children: ReactNode }

/** On a computer no filter stands alone on a second line (30 Dec 2026: "More filters", "Save" or the last drop-down did on eleven pages at 1280): the row first stands a little
 * closer; where that isn't enough (31 Dec 2026, Holdings) a filter that leaves nothing out says its name alone, "Sector" for "Sector All"; and then its last line takes two of them or more.
 * What stands at the row's right end is no company for a filter: "More filters" beside Picture and List on a second line is alone too (31 Dec 2026, Holdings while its fonts were on
 * their way: the two fell together and the row stayed on two lines). */
function evenRow(row: HTMLElement) {
  row.removeAttribute("data-close"); row.style.maxWidth = "";
  if (!window.matchMedia?.("(min-width: 641px)").matches) return;
  const things = [...row.children].filter((c): c is HTMLElement => c instanceof HTMLElement && c.offsetWidth > 0), n = things.length;
  if (n < 3) return;
  const below = (i: number) => things[i].offsetTop >= things[i - 1].offsetTop + things[i - 1].offsetHeight, end = things[n - 1].matches(".viz-filters-end");
  const alone = () => below(n - 1) || (end && below(n - 2));
  if (!alone()) return;
  for (const step of ["", "names"]) { row.setAttribute("data-close", step); if (!alone()) return; }
  const at = things[n - 2], left = row.getBoundingClientRect().left;
  if (at.getBoundingClientRect().left > left + 1) row.style.maxWidth = `${Math.floor(at.getBoundingClientRect().left - left)}px`;      // the one before the last goes down with it
}

/** On a phone a page's row of filters is one line (Release 249, pictures 76 to 78): its first two drop-downs, and "Filters", which opens all the others in place. A row of
 * three things or fewer stays whole. A search box that is not the page's main job (FindBox `aside`) is one of the others while it is empty. Someone who opens them finds them open on the next page too, until they shut them. The two in view are marked `data-keep`
 * before the first paint, so nothing moves. */
const SHOWN_KEY = "stratlab.filters", PICKS = ".viz-pick, .viz-pick-box, .viz-many, .viz-menu, .pop, .co-pop";
function useFold(row: { current: HTMLDivElement | null }) {
  const [need, setNeed] = useState(false);
  const [shown, setShown] = useState(() => { try { return localStorage.getItem(SHOWN_KEY) === "shown"; } catch { return false; } });
  const look = () => {
    if (row.current) evenRow(row.current);
    const phone = !!window.matchMedia?.("(max-width: 640px)").matches, things = [...(row.current?.children ?? [])].filter((c) => !c.matches(".viz-fold, .viz-filters-end, .viz-act, .viz-reset, .viz-find:not([data-aside])"));
    const picks = things.filter((c) => c.matches(PICKS)), most = things.some((c) => c.matches(".viz-add")) ? 1 : 2;      // a box that adds to the list stands in the row too, in the second one's place
    things.forEach((c) => c.toggleAttribute("data-keep", picks.indexOf(c) >= 0 && picks.indexOf(c) < most));
    setNeed(phone && things.length > 3 && picks.length > 0);
    // what was picked is read before what it is called: a name shows whole or not at all (then only a screen reader has it), never a part of it
    // (31 Dec 2026: "None" and "Everything" alone said nothing of what they choose: one that leaves nothing out shows its name instead, which often leaves the other its own)
    const name = (c: Element) => c.querySelector(".viz-pick-k"), said = (c: Element) => (c.matches("[data-any]") ? c : c.querySelector("[data-any]"))?.querySelector(".viz-pick-v");
    things.forEach((c) => { name(c)?.classList.remove("sr-only"); c.querySelector(".viz-pick-v")?.classList.remove("sr-only"); });
    const cut = (c: Element) => { const v = c.querySelector(".viz-pick-v"); return !!v && v.scrollWidth > v.clientWidth; };
    if (row.current?.hasAttribute("data-fold")) {
      const kept = things.filter((c) => c.hasAttribute("data-keep"));
      if (kept.some(cut)) kept.forEach((c) => said(c)?.classList.add("sr-only"));
      kept.filter((c) => !said(c) && cut(c)).forEach((c) => name(c)?.classList.add("sr-only"));
    }
  };
  useLayoutEffect(look);
  useEffect(() => {
    let on = true, wide = window.innerWidth;
    const turned = () => { if (window.innerWidth !== wide) { wide = window.innerWidth; look(); } };        // a phone turned; not its address bar coming and going
    window.addEventListener("resize", turned);
    // the row itself is given a width of its own (evenRow), so it is the bar round it that is watched: the menu beside the page folded, a window made narrower
    const bar = row.current?.parentElement, size = bar && typeof ResizeObserver !== "undefined" ? new ResizeObserver(() => { if (on && row.current) evenRow(row.current); }) : null;
    if (bar) size?.observe(bar);
    void document.fonts?.ready.then(() => { if (on) look(); });
    return () => { on = false; size?.disconnect(); window.removeEventListener("resize", turned); };
  }, []); // eslint-disable-line react-hooks/exhaustive-deps
  const flip = () => { try { localStorage.setItem(SHOWN_KEY, shown ? "" : "shown"); } catch { /* a private window: this page only */ } setShown(!shown); };
  return { need, shown, flip };
}

/** A page's filters in one row over its picture: they act on the picture and the table together. `count`: how much is left ("84 of 500 companies"). `end`: what
 * the page does with the result (save, alert, download).
 * The calm rule: the row holds at most five drop-downs, the ones used most; `more` is the rest, by subject, in a panel one press opens in place under the row, and
 * `moreSet` is how many of those are set. `chips` (filterChips) says every filter that is set, each with its own cross, and one Clear (`onReset`). */
export function FilterBar({ label = "Filters", children, count, changed = 0, onReset, end, more, moreSet, moreName, act, chips }: { label?: string; children: ReactNode; count?: ReactNode; changed?: number; onReset?: () => void; end?: ReactNode;
  more?: MoreGroup[]; moreSet?: number; /** the panel's name when it holds settings, not filters */ moreName?: string; /** what the settings are for (Run again, Reset), right after the last of them */ act?: ReactNode; chips?: FilterChip[] }) {
  const [open, setOpen] = useState(false);
  const id = useId(), btn = useRef<HTMLButtonElement>(null), bar = useRef<HTMLDivElement>(null), line = useRef<HTMLDivElement>(null);
  const fold = useFold(line);
  useEffect(() => {
    if (!open) return;
    // first in line for Esc, so one press shuts a list that is open in the bar and the next one shuts the panel; another part's Esc is left alone
    const esc = (e: KeyboardEvent) => {
      if (e.key !== "Escape" || e.defaultPrevented || !bar.current || bar.current.querySelector("details[open], .viz-custom")) return;
      const at = document.activeElement;
      if (at && at !== document.body && !bar.current.contains(at)) return;
      setOpen(false); btn.current?.focus();
    };
    document.addEventListener("keydown", esc, true);
    return () => document.removeEventListener("keydown", esc, true);
  }, [open]);
  const row = (
    <>
      {children}
      {more && more.length > 0 && <button ref={btn} type="button" className="viz-more" aria-expanded={open} aria-controls={open ? id : undefined} data-on={moreSet ? "" : undefined} onClick={() => setOpen(!open)}>{moreFiltersLabel(moreSet, moreName)}</button>}
      {act && <span className="viz-act">{act}</span>}
      {!chips && onReset && changed > 0 && <button type="button" className="viz-reset" onClick={onReset}>Reset</button>}
      {(count || end) && <span className="viz-filters-end">{count && <span className="k-note" role="status">{count}</span>}{end}</span>}
    </>
  );
  if (!more && !chips) return <div className="viz-filters" role="group" aria-label={label} data-testid="filter-bar">{row}</div>;
  return (
    <div ref={bar} className="viz-bar" role="group" aria-label={label} data-testid="filter-bar">
      <div ref={line} className="viz-filters" data-fold={fold.need ? (fold.shown ? "open" : "shut") : undefined}>
        {/* first in line for the keyboard, third on the row for the eye */}
        {fold.need && <button type="button" className="viz-more viz-fold" aria-expanded={fold.shown} data-testid="filters-fold" onClick={fold.flip}>Filters</button>}
        {row}</div>
      {open && more && (!fold.need || fold.shown) && (
        <div id={id} className="viz-more-panel" role="group" aria-label={moreName ?? "More filters"} data-testid="more-filters">
          {more.map((g) => <div key={g.name} role="group" aria-label={g.name}><span className="viz-more-n" aria-hidden="true">{g.name}</span><div className="viz-filters">{g.children}</div></div>)}
        </div>)}
      {chips && chips.length > 0 && (
        <ul className="viz-chips" aria-label="Filters set" data-testid="filter-chips">
          {chips.map((c) => (
            <li key={c.label}><span className="viz-chip-t"><span className="viz-pick-k">{c.label}</span> <b>{c.value}</b></span>
              <button type="button" aria-label={`Remove ${c.label}`} title={`Remove ${c.label}`} onClick={c.onRemove}><svg width="9" height="9" viewBox="0 0 10 10" aria-hidden="true"><path d="M1 1l8 8M9 1L1 9" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" /></svg></button></li>))}
          {onReset && <li className="viz-chips-end"><button type="button" className="viz-reset" onClick={onReset}>Clear</button></li>}
        </ul>)}
    </div>
  );
}

/** A picture's own small controls (what places, sizes and colours its marks), at the end of its title's line. */
export function ViewControls({ children, label = "How the picture is drawn" }: { children: ReactNode; label?: string }) {
  return <div className="viz-controls" role="group" aria-label={label}>{children}</div>;
}

/** The day in one sentence under a page's title, from its own figures. Its place is held while they load, so nothing under it moves;
 * once they are in (`ready`) and there is nothing to say, it takes no room. */
export function Lead({ children, testId, ready }: { children: ReactNode; testId?: string; ready?: boolean }) {
  if (ready && !children) return null;
  return <p className="viz-lead" data-testid={testId}>{children}</p>;
}
