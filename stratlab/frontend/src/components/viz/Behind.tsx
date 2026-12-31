import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { useLocation, useSearchParams } from "react-router-dom";
import { CsvButton, type Column } from "../kit";
import { PartBar, type Bar } from "../kit/barSlot";
import { OpenBoxes, type IconName, type Tint } from "../kit/blocks";
import { iconFor } from "../kit/blocks/iconFor";
import { useEvenPairs } from "../../lib/evenPairs";
import { usePersisted } from "../../lib/persist";
import { usePrinting } from "../../lib/printing";
import { afterFoot, boxOf, laid, openIds, picked, toggled, type Open } from "../../lib/behind";
import "./behind.css";

/** One part under a page's picture: its name, how many lines, its CSV, and the part itself. */
export interface BehindRow {
  id: string; name: string; count?: number | null; /** its list scrolls inside it, on a phone too */ scrolls?: boolean; /** what it holds, in a few words: the second line of its box */ what?: ReactNode; /** something in it waits for the reader: the second line, in orange */ due?: ReactNode; /** its drawing, when its name gives another (kit/blocks/iconFor) */ icon?: IconName; tint?: Tint; /** what it holds right now, in words (the legs picked, the yearly premiums): a line over the part */ now?: ReactNode;
  /** an important part, always open: the whole width, or the wider and the narrower of two side by side. A page that marks none has its first open */ open?: Open;
  /** its name on a box, when the whole one is long */ tab?: string;
  /* eslint-disable @typescript-eslint/no-explicit-any */
  csv?: { name: string; label?: string; columns: Column<any>[]; rows: any[]; /** every row, for a table read a page at a time */ all?: () => Promise<any[]> } | null;
  /* eslint-enable @typescript-eslint/no-explicit-any */
  body: () => ReactNode; testId?: string;
}

/** Opens one of a page's boxes from elsewhere on the page (an IPO's card: "Risks it names"), as a press on the box would. */
export function useOpenRow(page: string): (id: string) => void {
  const [, setParams] = useSearchParams(), [kept, setKept] = usePersisted<string>(`stratlab.open.${page}`, "");
  return useCallback((id: string) => setParams((p) => {
    const q = new URLSearchParams(p), next = [id, ...[...openIds(q.get("open"), kept)].filter((x) => x !== id)].join(",");
    if (q.get("open") === next) return p;
    setKept(next); q.set("open", next); return q;
  }, { replace: true, preventScrollReset: true }), [setParams, kept, setKept]);
}

const Count = ({ n }: { n?: number | null }) => (n == null ? null : <span className="behind-n">{n.toLocaleString("en-IN")}</span>);
const Csv = ({ r }: { r: BehindRow }) => (r.csv && r.csv.rows.length > 0 ? <CsvButton name={r.csv.name} label={r.csv.label ?? r.name} columns={r.csv.columns} rows={r.csv.rows} all={r.csv.all} /> : null);

/** Where a part's one card puts its (i) and its controls (kit/barSlot.ts). */
function useBar(head?: string): [Bar, (el: HTMLElement | null) => void, (el: HTMLElement | null) => void] {
  const [info, setInfo] = useState<HTMLElement | null>(null), [tools, setTools] = useState<HTMLElement | null>(null);
  return [useMemo(() => ({ info, tools, head }), [info, tools, head]), setInfo, setTools];
}
const Now = ({ r }: { r: BehindRow }) => (r.now ? <p className="k-note behind-now">{r.now}</p> : null);
/** An important part: its name, its (i), its own controls and its CSV on one line, and the part under it. */
function Part({ r, at, after }: { r: BehindRow; at: Open; after?: boolean }) {
  const [bar, setInfo, setTools] = useBar(r.name);
  return (
    <section id={r.id} className="k-card behind-card" data-at={at} data-open="" data-after={after ? "" : undefined} data-testid={r.testId} aria-label={r.name}>
      <header className="behind-bar"><h2 className="behind-name" title={typeof r.what === "string" ? r.what : undefined}>{r.name}</h2><Count n={r.count} /><span className="behind-i" ref={setInfo} /><div className="behind-slot" ref={setTools} /><Csv r={r} /></header>
      <div className="behind-body" id={`${r.id}-table`}><Now r={r} /><PartBar.Provider value={bar}>{r.body()}</PartBar.Provider></div>
    </section>);
}
/** What a box holds, opened: the part's name, its (i), its controls and its CSV on one line, and the part under it. */
function Inside({ r }: { r: BehindRow }) {
  const [bar, setInfo, setTools] = useBar(r.name);
  return (
    <>
      <header className="behind-bar"><h2 className="behind-name">{r.name}</h2><span className="behind-i" ref={setInfo} /><div className="behind-slot" ref={setTools} /><Csv r={r} /></header>
      <div className="behind-body" id={`${r.id}-table`}><Now r={r} /><PartBar.Provider value={bar}>{r.body()}</PartBar.Provider></div>
    </>);
}

/** What stands under a page's picture (lib/behind.ts): the important parts as cards that are always open, the rest as outlined boxes that open under their row, one at a time, and
 * how the figures are made at the foot, with a link that shows every part one under the other. The box opened is in the address (?open=) and kept on this device under `page`; a link to a part (#its-id) opens it. */
export function Behind({ page, rows, title = "The figures behind it" }: { page: string; rows: (BehindRow | null | false | undefined)[]; title?: string }) {
  useEvenPairs();   // two important parts side by side only while they are about as tall as each other, on every page
  const [params, setParams] = useSearchParams();
  const [kept, setKept] = usePersisted<string>(`stratlab.open.${page}`, "");
  const printing = usePrinting(), { hash } = useLocation(), list = rows.filter(Boolean) as BehindRow[], known = list.map((r) => r.id).join(",");
  const open = openIds(params.get("open"), kept), { cards, tabs, feet } = laid(list), ids = tabs.map((t) => t.id);
  const every = open.has("all"), at = boxOf(open, ids);
  const write = (next: string) => { setKept(next); setParams((p) => { const q = new URLSearchParams(p); if (next) q.set("open", next); else q.delete("open"); return q; }, { replace: true, preventScrollReset: true }); };
  const seen = useRef("");
  useEffect(() => {
    const id = decodeURIComponent(hash.slice(1));
    if (!id || seen.current === id || !known.split(",").includes(id)) return;
    seen.current = id;
    if (ids.includes(id) ? at !== id : feet.some((f) => f.id === id) && !open.has(id)) write(ids.includes(id) ? picked(open, id, ids) : toggled(open, id));
  }, [hash, known]); // eslint-disable-line react-hooks/exhaustive-deps
  if (!list.length) return null;
  // (30 Dec 2026: the foot's links stand under the boxes, a long list open in one of them or not: they stood over the whole row of boxes)
  const late = new Set(afterFoot([...cards.map((c) => c.row), ...(every ? tabs : [])]));
  return (
    <section className="behind" aria-label={title} data-testid="behind">
      {cards.map((c) => <Part key={c.row.id} r={c.row} at={c.at} after={late.has(c.row.id)} />)}
      {every ? tabs.map((t) => <Part key={t.id} r={t} at="wide" after={late.has(t.id)} />) : tabs.length > 0 && (
        <div className="behind-boxes">
          <OpenBoxes label="More figures" open={at ?? null} onOpen={(id) => write(picked(open, id, ids))}
            boxes={tabs.map((t) => { const [icon, tint] = iconFor(t.name); return { id: t.id, icon: t.icon ?? icon, tint: t.tint ?? (t.icon ? "grey" : tint), name: t.name, short: t.tab, what: t.what, due: t.due, count: t.count, testId: t.testId, body: () => <Inside r={t} /> }; })} />
        </div>)}
      <footer className="behind-foot">
        <div>{tabs.length > 0 && <button type="button" className="link" aria-pressed={every} onClick={() => write(toggled(open, "all"))}>{every ? "Back to boxes" : "Show every part"}</button>}
          {!every && feet.map((f) => <button key={f.id} type="button" className="link" aria-expanded={open.has(f.id)} aria-controls={f.id} data-row={f.id} onClick={() => write(toggled(open, f.id))}>{f.name}</button>)}</div>
        {/* on paper too, open or not (31 Dec 2026): how the figures are made belongs beside them */}
        {feet.filter((f) => every || printing || open.has(f.id)).map((f) => <section key={f.id} id={f.id} className="k-card behind-card" data-open="" data-testid={f.testId} aria-label={f.name}>{(every || printing) && <div className="behind-bar"><h2 className="behind-name">{f.name}</h2></div>}<div className="behind-body" id={`${f.id}-table`}>{f.body()}</div></section>)}
      </footer>
    </section>
  );
}
