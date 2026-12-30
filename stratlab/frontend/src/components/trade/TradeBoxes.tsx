import { useEffect, useMemo, useRef, useState } from "react";
import { useLocation, useSearchParams } from "react-router-dom";
import { CsvButton } from "../kit";
import { PartBar, type Bar } from "../kit/barSlot";
import { OpenBoxes } from "../kit/blocks";
import { iconFor } from "../kit/blocks/iconFor";
import type { BehindRow } from "../viz";
import "./tradeboxes.css";
import { usePersisted } from "../../lib/persist";
import { boxOf, openIds, picked, toggled } from "../../lib/behind";

/** What a box inside a card holds, opened: its name, its (i), its controls and its CSV on one line, and the part under it, as under a page's picture (viz/Behind). */
function Inside({ r }: { r: BehindRow }) {
  const [info, setInfo] = useState<HTMLElement | null>(null), [tools, setTools] = useState<HTMLElement | null>(null), bar = useMemo<Bar>(() => ({ info, tools, head: r.name }), [info, tools, r.name]);
  return (
    <>
      <header className="behind-bar"><h2 className="behind-name">{r.name}</h2>{r.count != null && <span className="behind-n">{r.count.toLocaleString("en-IN")}</span>}<span className="behind-i" ref={setInfo} /><div className="behind-slot" ref={setTools} />
        {r.csv && r.csv.rows.length > 0 && <CsvButton name={r.csv.name} label={r.csv.label ?? r.name} columns={r.csv.columns} rows={r.csv.rows} all={r.csv.all} />}</header>
      <div className="behind-body" id={`${r.id}-table`}>{r.now && <p className="k-note behind-now">{r.now}</p>}<PartBar.Provider value={bar}>{r.body()}</PartBar.Provider></div>
    </>);
}

/** A row of boxes that open where every part of a page, or of one of its cards, is a box: the same rows as `Behind` takes, which has its first part always open. Which is open is in
 * the address (?open=) and kept on this device under `page`, as Behind keeps its own, so the two may stand on one page; three boxes or more can be shown all at once. */
export function TradeBoxes({ page, rows, label, min }: { page: string; rows: (BehindRow | null | false | undefined)[]; label: string; min?: number }) {
  const [params, setParams] = useSearchParams(), [kept, setKept] = usePersisted<string>(`stratlab.open.${page}`, ""), { hash } = useLocation(), seen = useRef("");
  const list = rows.filter(Boolean) as BehindRow[], ids = list.map((r) => r.id), known = ids.join(","), open = openIds(params.get("open"), kept), at = boxOf(open, ids), every = list.length > 2 && open.has("all");
  const write = (next: string) => { setKept(next); setParams((p) => { const q = new URLSearchParams(p); if (next) q.set("open", next); else q.delete("open"); return q; }, { replace: true, preventScrollReset: true }); };
  useEffect(() => {          // a link to a part (#its-id) opens it
    const id = decodeURIComponent(hash.slice(1));
    if (!id || seen.current === id || !known.split(",").includes(id)) return;
    seen.current = id;
    if (at !== id) write(picked(open, id, ids));
  }, [hash, known]); // eslint-disable-line react-hooks/exhaustive-deps
  if (!list.length) return null;
  return (
    <section data-testid="behind" className="trade-boxes" aria-label={label}>
      {every ? list.map((r) => <section key={r.id} id={r.id} className="k-card behind-card" data-open="" data-testid={r.testId} aria-label={r.name}><Inside r={r} /></section>)
        : <OpenBoxes label={label} min={min} open={at ?? null} onOpen={(id) => write(picked(open, id, ids))}
          boxes={list.map((r) => { const [icon, tint] = iconFor(r.name); return { id: r.id, icon: r.icon ?? icon, tint: r.tint ?? (r.icon ? "grey" : tint), name: r.name, short: r.tab, what: r.what, due: r.due, count: r.count, testId: r.testId, body: () => <Inside r={r} /> }; })} />}
      {list.length > 2 && <footer className="behind-foot"><div><button type="button" className="link" aria-pressed={every} onClick={() => write(toggled(open, "all"))}>{every ? "Back to boxes" : "Show every part"}</button></div></footer>}
    </section>);
}
