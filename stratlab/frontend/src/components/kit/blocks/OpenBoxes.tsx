import { useCallback, useLayoutEffect, useRef, useState, type CSSProperties, type ReactNode } from "react";
import { hold, open as grow, shut, swap } from "../../../lib/move";
import { IconSquare, Turn, type IconName, type Tint } from "./icons";
import { evenRows } from "./even";
import { usePrinting } from "../../../lib/printing";

export interface OpenBox {
  id: string; icon: IconName; tint?: Tint; name: string; /** the name on the box when the whole one is long; a screen reader hears the whole one */ short?: string;
  /** what is inside, in a few words */ what?: ReactNode; /** something in it waits for the reader: said in orange */ due?: ReactNode; count?: number | null; body: () => ReactNode; testId?: string;
}

/** An opened box: where its row ends, and the number of its panel. */
type Stand = { id: string; end: number; n: number };

const GAP = 12;
/** How many boxes a row has room for, from the width there is. */
function useCols(el: HTMLElement | null, min: number) {
  const [cols, setCols] = useState(1);
  useLayoutEffect(() => {
    if (!el) return;
    const read = () => setCols(Math.max(1, Math.min(4, Math.floor((el.clientWidth + GAP) / (min + GAP)))));
    read();
    if (typeof ResizeObserver === "undefined") return;
    const ro = new ResizeObserver(read);
    ro.observe(el);
    return () => ro.disconnect();
  }, [el, min]);
  return cols;
}

/** The panel under a row: it opens to its height, changes its contents in place when another box of its row is pressed, and its point stands under the pressed box. */
function Panel({ box, at, x, leaving, onGone, id }: { box: OpenBox; at: number; x: number; leaving: boolean; onGone: () => void; id: string }) {
  const el = useRef<HTMLDivElement>(null), pane = useRef<HTMLDivElement>(null), was = useRef({ id: box.id, at, h: 0 }), gone = useRef(onGone);
  gone.current = onGone;
  useLayoutEffect(() => { grow(el.current); }, []);
  useLayoutEffect(() => { if (leaving) shut(el.current, () => gone.current()); }, [leaving]);
  useLayoutEffect(() => {
    const prev = was.current;
    if (prev.id !== box.id) swap(el.current, pane.current, prev.h, at > prev.at ? 1 : -1);          // (the same box in another place, a box having come before it, is no change)
    was.current = { id: box.id, at, h: el.current?.offsetHeight ?? 0 };
  }, [at, box.id]);
  // the height it stands at just before the next change, whatever its contents did meanwhile (a table that came later, a part opened in it)
  useLayoutEffect(() => {
    if (!el.current || typeof ResizeObserver === "undefined") return;
    const ro = new ResizeObserver(() => { if (el.current) was.current.h = el.current.offsetHeight; });
    ro.observe(el.current);
    return () => ro.disconnect();
  }, []);
  return (
    <div ref={el} className="kb-panel" style={{ "--x": `${x}px` } as CSSProperties} data-leaving={leaving ? "" : undefined} aria-hidden={leaving || undefined}>
      <div ref={pane} key={box.id} id={leaving ? undefined : id} role="region" aria-label={box.name} className="kb-pane" data-open={leaving ? undefined : ""} data-testid={leaving ? undefined : box.testId}>{box.body()}</div>
    </div>);
}

/** A row of outlined boxes that open: the pressed one gets the blue outline, and what is in it opens under its row at the full width (on a phone right under the box), one at a
 * time. Only detail, method and history go in one: what a page is for stands open on the page (THE PARTS CHECK, rule 3), and the box's second line says what is inside. */
export function OpenBoxes({ boxes, open, onOpen, label, min = 250, testId }: { boxes: OpenBox[]; /** the open one's id: the page keeps it (its address) */ open?: string | null; onOpen?: (id: string | null) => void; label: string;
  /** the narrowest a box may be before a row holds one fewer */ min?: number; testId?: string }) {
  const [own, setOwn] = useState<string | null>(null), [grid, setGrid] = useState<HTMLDivElement | null>(null), cols = useCols(grid, min), rows = evenRows(boxes.length, cols), printing = usePrinting();
  const [x, setX] = useState(0), at = open === undefined ? own : open, i = boxes.findIndex((b) => b.id === at), end = i < 0 ? -1 : rows.end[i];
  // one panel, `n`, while the box stays open or another box of its row is pressed: also when the boxes come to stand in other rows (a screen turned, a box that came later), so
  // what is in it is never read twice. A panel that closes, or that another row's panel takes over from, stays until it has shut
  const [{ cur, leaving }, setPanels] = useState<{ cur: Stand | null; leaving: Stand | null; n: number }>(() => ({ cur: i < 0 ? null : { id: boxes[i].id, end, n: 0 }, leaving: null, n: 0 }));
  if ((i < 0 ? undefined : boxes[i].id) !== cur?.id || (cur && end !== cur.end))
    setPanels((p) => {
      if (i < 0) return { ...p, cur: null, leaving: p.cur };
      const same = p.cur && (p.cur.id === boxes[i].id || p.cur.end === end), n = same ? p.cur!.n : p.n + 1;
      return { cur: { id: boxes[i].id, end, n }, leaving: same ? p.leaving : p.cur, n: Math.max(p.n, n) };
    });
  useLayoutEffect(() => {
    const b = grid?.querySelector<HTMLElement>(`[data-row="${CSS.escape(at ?? "")}"]`);
    if (b && grid) setX(b.offsetLeft + b.offsetWidth / 2 - grid.offsetLeft - (b.offsetParent === grid ? -grid.offsetLeft : 0));
  }, [at, cols, grid]);
  const press = useCallback((id: string, el: HTMLElement) => { hold(el); const next = id === at ? null : id; if (open === undefined) setOwn(next); onOpen?.(next); }, [at, open, onOpen]);
  if (!boxes.length) return null;
  const panel = (row: number) => {
    const out: ReactNode[] = [];
    if (leaving && leaving.end === row && row !== end) { const b = boxes.find((q) => q.id === leaving.id); if (b) out.push(<Panel key={`panel-${leaving.n}`} box={b} at={0} x={x} id="" leaving onGone={() => setPanels((p) => (p.leaving === leaving ? { ...p, leaving: null } : p))} />); }
    if (row === end && cur) out.push(<Panel key={`panel-${cur.n}`} box={boxes[i]} at={i} x={x} id={boxes[i].id} leaving={false} onGone={() => undefined} />);
    return out;
  };
  // where a row ends, as the grid stands now; a panel that is leaving keeps the place it had
  const ends = new Set([end, leaving?.end ?? -1]);
  return (
    <div ref={setGrid} className="kb-boxes" role="group" aria-label={label} data-testid={testId} style={{ gridTemplateColumns: `repeat(${rows.tracks}, minmax(0, 1fr))` }}>
      {boxes.flatMap((b, k) => [
        <button key={b.id} type="button" id={`${b.id}-tab`} className="kb-box" style={{ gridColumn: `span ${rows.span[k]}` }} data-row={b.id} aria-expanded={b.id === at} aria-controls={b.id === at ? b.id : undefined} aria-label={b.short ? b.name : undefined} onClick={(e) => press(b.id, e.currentTarget)}>
          <IconSquare icon={b.icon} tint={b.tint} />
          <span className="kb-words"><b>{b.short ?? b.name}{b.count != null && <span className="behind-n">{b.count.toLocaleString("en-IN")}</span>}</b>{(b.due || b.what) && <em data-due={b.due ? "" : undefined}>{b.due ?? b.what}</em>}</span>
          <Turn />
        </button>,
        ...(ends.has(k) ? panel(k) : [])])}
      {/* on paper nothing can be pressed: every closed box prints with its name, after the row (30 Dec 2026) */}
      {printing && boxes.filter((b) => b.id !== at).map((b) => <section key={`print-${b.id}`} className="kb-printed" aria-label={b.name}><h3>{b.name}</h3>{b.body()}</section>)}
    </div>);
}
