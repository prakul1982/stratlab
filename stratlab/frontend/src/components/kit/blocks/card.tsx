import { useLayoutEffect, useRef, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { minusNode } from "../../../lib/format";
import { moreBelow, phoneFlows, scrollCut } from "../../../lib/scrollRows";
import { IconSquare, type IconName, type Tint } from "./icons";

/* The plainest blocks, a card, a tag and rows, on their own: a public page that draws only these downloads only these (vite.config.ts "card"). */
export type Tone = "up" | "down" | "due" | "gold";
export const tone = (t?: Tone) => (t ? ` kb-${t}` : "");
export function Tag({ children, tint = "grey" }: { children: ReactNode; tint?: Tint }) { return <span className="kb-tag" data-tint={tint}>{children}</span>; }

/** An outlined card on the page with its title line: name, a small count or date beside it, its own controls at the right end. */
export function Box({ title, note, tools, children, id, testId, on, label }: { title?: ReactNode; note?: ReactNode; tools?: ReactNode; children: ReactNode; id?: string; testId?: string; /** the main one of its row: a blue outline */ on?: boolean; label?: string }) {
  return (
    <section className="kb-card" id={id} data-testid={testId} data-on={on ? "" : undefined} aria-label={label ?? (typeof title === "string" ? title : undefined)}>
      {(title || tools) && <header className="kb-head"><h2>{note || note === 0 ? <><span>{title}</span> <small>{note}</small></> : title}</h2>{tools && <div className="kb-tools">{tools}</div>}</header>}
      {children}
    </section>);
}

/** An outlined row: an icon or a date, a name, one line under it, a figure, and its own buttons inside it (assets, loans, policies, filings, funds, files). */
export function BoxRow({ icon, tint, lead, name, tags, children, value, under, tone: t, actions, on, dashed, to, onOpen, open, below, testId, id }: { icon?: IconName; tint?: Tint; /** in place of the icon: a date tile */ lead?: ReactNode; name: ReactNode; tags?: ReactNode; /** the line under the name */ children?: ReactNode;
  value?: ReactNode; under?: ReactNode; tone?: Tone; actions?: ReactNode; on?: boolean; dashed?: boolean; to?: string; onOpen?: () => void; /** it opens in place: whether it is */ open?: boolean; /** what stands inside it under the line (figures, a bar) */ below?: ReactNode; testId?: string; id?: string }) {
  return (
    <div className="kb-row" id={id} data-on={on || open ? "" : undefined} data-dashed={dashed ? "" : undefined} data-press={onOpen || to ? "" : undefined} data-testid={testId}>
      {lead ?? (icon && <IconSquare icon={icon} tint={tint} />)}
      <div className="kb-words"><b>{to ? <Link to={to} className="kb-cover">{name}</Link> : onOpen ? <button type="button" className="kb-cover" aria-expanded={open} onClick={onOpen}>{name}</button> : name}{tags && <><span className="kb-gap"> </span><span className="kb-tags">{tags}</span></>}</b>{children && <em>{children}</em>}</div>
      {(value != null || under != null) && <div className="kb-val"><b className={tone(t).trim() || undefined}>{minusNode(value)}</b>{under != null && <span>{under}</span>}</div>}
      {actions && <div className="kb-tools">{actions}</div>}
      {below && <div className="kb-below">{below}</div>}
    </div>);
}
/** A list no taller than `most`: past it, it scrolls inside its card by whole rows, never for fewer than three hidden ones (then every row shows), and
 * on a phone it moves with the page unless it would bury the rest of it (the site's one rule: lib/scrollRows.ts). With no `most` it only marks a list
 * its page has made scroll, so that one alone keeps room for its scroll bar. */
export function useScrolls<T extends HTMLElement>(most?: number) {
  const ref = useRef<T>(null);
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el || typeof ResizeObserver === "undefined") return;
    const read = () => {
      if (most) {
        // rows as tall as their words: stretched ones (a list that fills its card) read taller, and the answer went back and forth with itself
        el.style.gridAutoRows = "max-content";
        const top = el.getBoundingClientRect().top + el.clientTop - el.scrollTop, own = el.querySelectorAll(":scope > .kb-group > ul > li"), rows = Array.from(own.length ? own : el.children).map((c) => c.getBoundingClientRect().bottom - top);
        el.style.gridAutoRows = "";
        const cut = scrollCut(rows, most), phone = !!window.matchMedia?.("(max-width: 640px)").matches;
        const over = cut.over && !(phone && phoneFlows(rows[rows.length - 1], document.documentElement.clientHeight, false, false));
        el.toggleAttribute("data-scroll", over);
        el.style.maxHeight = over ? `${cut.fit + el.offsetHeight - el.clientHeight}px` : "";
        if (over) el.tabIndex = 0; else el.removeAttribute("tabindex");
      }
      el.toggleAttribute("data-over", el.scrollHeight > el.clientHeight + 1);
      more();
    };
    // cut at a row's end it read as the whole list on a screen with no scroll bar: it fades until its last row is reached, as tables do
    const more = () => { el.toggleAttribute("data-more", /auto|scroll/.test(getComputedStyle(el).overflowY) && moreBelow(el.scrollTop, el.clientHeight, el.scrollHeight)); };
    el.addEventListener("scroll", more, { passive: true });
    read();
    const ro = new ResizeObserver(read);
    ro.observe(el); for (const c of el.children) ro.observe(c);
    return () => { ro.disconnect(); el.removeEventListener("scroll", more); };
  });
  return ref;
}
/** Rows one under the other; a list taller than `scroll` scrolls inside the card, never a "show more". */
export function Rows({ children, label, scroll, testId }: { children: ReactNode; label: string; /** taller than this scrolls inside */ scroll?: number; testId?: string }) {
  const el = useScrolls<HTMLDivElement>(scroll);
  return <div ref={el} className="kb-rows" role="group" aria-label={label} data-testid={testId}>{children}</div>;
}
