import { useEffect, useRef, useState, type ReactNode, type CSSProperties } from "react";
import { evenRows, IconSquare, Turn, type IconName, type Tint } from "../kit/blocks";
import "./pubboxes.css";

const css = (o: Record<string, string | number>) => o as CSSProperties;

/** One box: its icon, its name, a few words under it, and what it holds. */
export interface PubBox { id: string; icon: IconName; tint?: Tint; name: string; what?: string; count?: number; body: ReactNode; /** asked for when the box first opens */ onOpen?: () => void; testId?: string }

/* The boxes that open, on the public pages: the look of the kit's OpenBoxes, drawn with the browser's own `details`, as the pages the server draws have them (backend
 * page_blocks.box). What a box holds stays in the page's own words while it is shut: a search engine and the browser's "Find in page" read it, and a question's answer in
 * the page's markup for search engines is on the page. One of a row is open at a time; what it holds shows under its row at the full width. `all`: a button that opens every one. */
export function PubBoxes({ boxes, cols = 2, label, all, start, heading: H = "b" }: { boxes: PubBox[]; cols?: number; label: string; all?: string; /** the box an address opens the page at */ start?: string; heading?: "b" | "h3" }) {
  const root = useRef<HTMLDivElement>(null), [every, setEvery] = useState(false), first = useRef(start), [opened] = useState(() => (typeof location === "undefined" ? "" : decodeURIComponent(location.hash.slice(1))) || start);
  const rows = evenRows(boxes.length, cols), group = `pub-${boxes[0]?.id ?? ""}`;
  // an address or a link that names a box (/#trade, "See Trade") opens it, whichever way it was followed
  useEffect(() => {
    const show = () => {
      const id = decodeURIComponent(location.hash.slice(1)) || first.current, at = id && document.getElementById(id), box = at && root.current?.contains(at) ? at.closest("details") : null;
      first.current = undefined;
      if (!box) return;
      box.open = true;
      // on a slow phone the frame comes late: someone who has begun to scroll by then is left where they are (31 Dec 2026)
      let moved = false;
      const stop = () => { moved = true; }, moves = ["wheel", "touchstart", "keydown"], opts = { passive: true, capture: true } as const;
      moves.forEach((e) => window.addEventListener(e, stop, opts));
      requestAnimationFrame(() => { moves.forEach((e) => window.removeEventListener(e, stop, opts)); if (!moved) (at as HTMLElement).scrollIntoView({ block: "start" }); });
    };
    show();
    window.addEventListener("hashchange", show);
    return () => window.removeEventListener("hashchange", show);
  }, []);
  return (
    <div className="pub-boxes" role="group" aria-label={label}>
      {all && <button type="button" className="btn outline sm pub-all" aria-pressed={every} onClick={() => { const next = !every; setEvery(next); requestAnimationFrame(() => root.current?.querySelectorAll("details").forEach((d) => { d.open = next; })); }}>{every ? "Close every one" : all}</button>}
      <div ref={root} className="kbs" style={css({ gridTemplateColumns: `repeat(${rows.tracks}, minmax(0, 1fr))` })}>
        {boxes.map((b, i) => (
          <details key={b.id} open={b.id === opened || undefined} className="kbx" name={every ? undefined : group} style={css({ "--s": rows.span[i] })} data-testid={b.testId} onToggle={(e) => { if (e.currentTarget.open) b.onOpen?.(); }}>
            <summary className="pub-box" id={b.id}><IconSquare icon={b.icon} tint={b.tint} /><span className="kb-words"><H>{b.name}{b.count != null && <span className="behind-n">{b.count}</span>}</H>{b.what && <em>{b.what}</em>}</span><Turn /></summary>
            <div className="kb-pane pub-pane">{b.body}</div>
          </details>))}
      </div>
    </div>);
}
