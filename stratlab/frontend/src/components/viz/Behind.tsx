import { useCallback, useEffect, useMemo, useRef, useState, type KeyboardEvent, type ReactNode } from "react";
import { useLocation, useSearchParams } from "react-router-dom";
import { CsvButton, type Column } from "../kit";
import { PartBar, type Bar } from "../kit/barSlot";
import { usePersisted } from "../../lib/persist";
import { afterFoot, laid, openIds, picked, tabOf, toggled, type Open } from "../../lib/behind";
import "./behind.css";

/** One part under a page's picture: its name, how many lines, its CSV, and the part itself. */
export interface BehindRow {
  id: string; name: string; count?: number | null; /** what it holds, in a few words: said when a pointer rests on its tab */ what?: ReactNode; /** what it holds right now, in words (the legs picked, the yearly premiums): a line over the part */ now?: ReactNode;
  /** an important part, always open: the whole width, or the wider and the narrower of two side by side. A page that marks none has its first open */ open?: Open;
  /** its name on a tab, when the whole one is long */ tab?: string;
  /* eslint-disable @typescript-eslint/no-explicit-any */
  csv?: { name: string; label?: string; columns: Column<any>[]; rows: any[]; /** every row, for a table read a page at a time */ all?: () => Promise<any[]> } | null;
  /* eslint-enable @typescript-eslint/no-explicit-any */
  body: () => ReactNode; testId?: string;
}

/** Shows one of a page's tabs from elsewhere on the page (an IPO's card: "Risks it names"), as a press on the tab would. */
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
/** The tabs and the part that shows: its (i) and its CSV stand on the tabs' line, its controls on a line over it. */
function Tabbed({ r, many, after, children }: { r: BehindRow; many: boolean; after?: boolean; children: ReactNode }) {
  const [bar, setInfo, setTools] = useBar();
  return (
    <section className="k-card behind-card behind-more" data-at="wide" data-after={after ? "" : undefined}>
      <div className="behind-bar" data-many={many ? "" : undefined}>{children}<span className="behind-i" ref={setInfo} /><Csv r={r} /></div>
      <div key={r.id} id={r.id} role="tabpanel" aria-label={r.name} data-open="" data-testid={r.testId}>
        <div className="behind-body" id={`${r.id}-table`}><div className="behind-slot" ref={setTools} /><Now r={r} /><PartBar.Provider value={bar}>{r.body()}</PartBar.Provider></div>
      </div>
    </section>);
}

/** What stands under a page's picture (lib/behind.ts): the important parts as cards that are always open, the rest in one card of tabs, and how the figures are made at
 * the foot, with a link that shows every part one under the other. The tab picked is in the address (?open=) and kept on this device under `page`; a link to a tab (#its-id) shows it. */
export function Behind({ page, rows, title = "The figures behind it" }: { page: string; rows: (BehindRow | null | false | undefined)[]; title?: string }) {
  const [params, setParams] = useSearchParams();
  const [kept, setKept] = usePersisted<string>(`stratlab.open.${page}`, "");
  const { hash } = useLocation(), list = rows.filter(Boolean) as BehindRow[], known = list.map((r) => r.id).join(",");
  const open = openIds(params.get("open"), kept), { cards, tabs, feet } = laid(list), ids = tabs.map((t) => t.id);
  const every = open.has("all"), at = tabOf(open, ids), on = tabs.find((t) => t.id === at);
  const write = (next: string) => { setKept(next); setParams((p) => { const q = new URLSearchParams(p); if (next) q.set("open", next); else q.delete("open"); return q; }, { replace: true, preventScrollReset: true }); };
  const seen = useRef("");
  useEffect(() => {
    const id = decodeURIComponent(hash.slice(1));
    if (!id || seen.current === id || !known.split(",").includes(id)) return;
    seen.current = id;
    if (ids.includes(id) ? at !== id : feet.some((f) => f.id === id) && !open.has(id)) write(ids.includes(id) ? picked(open, id, ids) : toggled(open, id));
  }, [hash, known]); // eslint-disable-line react-hooks/exhaustive-deps
  if (!list.length) return null;
  const keys = (e: KeyboardEvent) => {
    const i = ids.indexOf(at ?? ""), to = e.key === "ArrowRight" ? (i + 1) % ids.length : e.key === "ArrowLeft" ? (i - 1 + ids.length) % ids.length : e.key === "Home" ? 0 : e.key === "End" ? ids.length - 1 : -1;
    if (to < 0) return;
    e.preventDefault(); write(picked(open, ids[to], ids)); document.getElementById(`${ids[to]}-tab`)?.focus({ preventScroll: true });
  };
  const late = new Set(afterFoot([...cards.map((c) => c.row), ...(every ? tabs : on ? [on] : [])]));
  return (
    <section className="behind" aria-label={title} data-testid="behind">
      {cards.map((c) => <Part key={c.row.id} r={c.row} at={c.at} after={late.has(c.row.id)} />)}
      {every ? tabs.map((t) => <Part key={t.id} r={t} at="wide" after={late.has(t.id)} />) : on && (
        <Tabbed r={on} many={tabs.length > 4} after={late.has(on.id)}>
          {/* more names than a phone has room for: there they are one drop-down */}
          {tabs.length > 4 && <label className="behind-pick"><span>Show</span><select className="k-input" aria-label="More figures" value={on.id} onChange={(e) => write(picked(open, e.target.value, ids))}>
            {tabs.map((t) => <option key={t.id} value={t.id}>{t.tab ?? t.name}{t.count == null ? "" : ` (${t.count.toLocaleString("en-IN")})`}</option>)}</select></label>}
          <div className="behind-tabs" role="tablist" aria-label="More figures" onKeyDown={keys}>
            {tabs.map((t) => (
              <button key={t.id} id={`${t.id}-tab`} type="button" role="tab" className="behind-tab" data-row={t.id} aria-selected={t.id === at} aria-controls={t.id === at ? t.id : undefined} tabIndex={t.id === at ? 0 : -1}
                aria-label={t.tab ? `${t.name}${t.count == null ? "" : ` ${t.count.toLocaleString("en-IN")}`}` : undefined} title={typeof t.what === "string" ? t.what : undefined} onClick={() => write(picked(open, t.id, ids))}>
                <span className="behind-name">{t.tab ?? t.name}</span><Count n={t.count} />
              </button>))}
          </div>
        </Tabbed>)}
      <footer className="behind-foot">
        <div>{tabs.length > 0 && <button type="button" className="link" aria-pressed={every} onClick={() => write(toggled(open, "all"))}>{every ? "Back to tabs" : "Show every part"}</button>}
          {!every && feet.map((f) => <button key={f.id} type="button" className="link" aria-expanded={open.has(f.id)} aria-controls={f.id} data-row={f.id} onClick={() => write(toggled(open, f.id))}>{f.name}</button>)}</div>
        {feet.filter((f) => every || open.has(f.id)).map((f) => <section key={f.id} id={f.id} className="k-card behind-card" data-open="" data-testid={f.testId} aria-label={f.name}>{every && <div className="behind-bar"><h2 className="behind-name">{f.name}</h2></div>}<div className="behind-body" id={`${f.id}-table`}>{f.body()}</div></section>)}
      </footer>
    </section>
  );
}
