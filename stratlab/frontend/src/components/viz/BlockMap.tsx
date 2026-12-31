import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { blockWords } from "../../lib/blocks";
import { asShown, squarify, step, stepClass, type Over } from "../../lib/heatmap";
import { watchSize } from "../../lib/resize";
import { textWidth } from "../chart/Treemap";
import "./blockmap.css";

/** One block: as large as `size`, coloured by `value` (a change in percent), its name with `lines` under it and `foot` at the bottom where they fit, every fact on hover. */
export interface Block { id: string; name: string; /** its shorter name ("TATAPOWER"), when the whole one has no room */ short?: string; href: string; size: number; value: number | null; lines: string[]; foot?: string; facts: [string, string][] }

const GAP = 3, TIP = 250;
/** The least of the whole a block is drawn at, so that the smallest can still be seen and pressed. */
const LEAST = 0.0012;
/** On a phone a block of a short list has at least a finger's room (px², of a list of 24 or fewer). */
const FINGER = 2900, SHORT = 24;

/** Whole things drawn by what they are worth and coloured by how they moved (Release 241): business groups, a group's companies. Unlike the heatmap's many tiles
 * each block says its name and its figures in words. The page around it needs `hm-page` for the colours, and TreemapLegend under it says them. */
export function BlockMap({ blocks, over, label, high, testId }: { blocks: Block[]; /** the period, for the strength of the colour */ over: Over; label: string; /** its height on a computer and on a phone */ high: [number, number]; testId?: string }) {
  const box = useRef<HTMLDivElement>(null), [width, setWidth] = useState(0), [, fonts] = useState(0);
  const [on, setOn] = useState<{ id: string; x: number; y: number } | null>(null);
  useEffect(() => { let live = true; document.fonts?.ready.then(() => { if (live) fonts((n) => n + 1); }).catch(() => undefined); return () => { live = false; }; }, []);
  useLayoutEffect(() => { const el = box.current; if (!el) return; const read = () => setWidth(Math.floor(el.clientWidth)); read(); return watchSize(el, read); }, []);
  const height = width && width < 640 ? high[1] : high[0];
  const placed = useMemo(() => {
    if (!width) return [];
    const list = blocks.filter((b) => b.size > 0).sort((a, b) => b.size - a.size || a.name.localeCompare(b.name));
    const least = list.reduce((n, b) => n + b.size, 0) * (width < 640 && list.length <= SHORT ? Math.max(LEAST, FINGER / (width * height)) : LEAST);
    return squarify(list.map((b) => Math.max(b.size, least)), { x: 0, y: 0, w: width + GAP, h: height + GAP }).map((r, i) => ({ b: list[i], x: r.x, y: r.y, w: Math.max(2, r.w - GAP), h: Math.max(2, r.h - GAP) }));
  }, [blocks, width, height]);
  const tip = on && placed.find((p) => p.b.id === on.id);
  const up = !!on && on.y > height * 0.55;
  return (
    <div className="blocks" ref={box} role="group" aria-label={label} data-testid={testId} style={{ height }} onMouseLeave={() => setOn(null)}>
      {placed.map(({ b, x, y, w, h }) => {
        const said = blockWords(b.name, b.short, b.lines, b.foot, w, h, textWidth);
        const at = (e: { clientX: number; clientY: number }) => { const r = box.current!.getBoundingClientRect(); setOn({ id: b.id, x: e.clientX - r.left, y: e.clientY - r.top }); };
        return (
          <Link key={b.id} to={b.href} className={stepClass(step(asShown(b.value), "change", over), "change")} data-block={b.id} data-bare={said ? undefined : ""} style={{ left: x, top: y, width: w, height: h }} aria-label={[b.name, ...b.facts.map(([k, v]) => `${k} ${v}`)].join(", ")}
            onMouseEnter={at} onMouseMove={at} onFocus={() => setOn({ id: b.id, x: x + w / 2, y: y + h / 2 })} onBlur={() => setOn(null)}>
            {said && <><b aria-hidden="true" style={{ fontSize: said.px }}>{said.name}</b>{said.lines.map((l) => <span key={l} className="blocks-line" aria-hidden="true">{l}</span>)}{said.foot && <span aria-hidden="true">{b.foot}</span>}</>}
          </Link>);
      })}
      {on && tip && (
        <div className="hm-tip" aria-hidden="true" style={{ left: Math.max(0, Math.min(width - TIP, on.x + 14 + TIP > width ? on.x - TIP - 10 : on.x + 14)), top: up ? undefined : on.y + 16, bottom: up ? height - on.y + 10 : undefined, width: Math.min(TIP, width) }}>
          <div className="hm-tip-name">{tip.b.name}</div>
          <dl>{tip.b.facts.map(([k, v]) => [<dt key={k}>{k}</dt>, <dd key={`${k}v`}>{v}</dd>])}</dl>
        </div>)}
    </div>
  );
}
