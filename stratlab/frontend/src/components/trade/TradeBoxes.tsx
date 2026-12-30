import { useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { CsvButton } from "../kit";
import { PartBar, type Bar } from "../kit/barSlot";
import { OpenBoxes } from "../kit/blocks";
import { iconFor } from "../kit/blocks/iconFor";
import type { BehindRow } from "../viz";
import { usePersisted } from "../../lib/persist";
import { boxOf, openIds, picked } from "../../lib/behind";

/** What a box inside a card holds, opened: its name, its (i), its controls and its CSV on one line, and the part under it, as under a page's picture (viz/Behind). */
function Inside({ r }: { r: BehindRow }) {
  const [info, setInfo] = useState<HTMLElement | null>(null), [tools, setTools] = useState<HTMLElement | null>(null), bar = useMemo<Bar>(() => ({ info, tools, head: r.name }), [info, tools, r.name]);
  return (
    <>
      <header className="behind-bar"><h2 className="behind-name">{r.name}</h2><span className="behind-i" ref={setInfo} /><div className="behind-slot" ref={setTools} />
        {r.csv && r.csv.rows.length > 0 && <CsvButton name={r.csv.name} label={r.csv.label ?? r.name} columns={r.csv.columns} rows={r.csv.rows} all={r.csv.all} />}</header>
      <div className="behind-body" id={`${r.id}-table`}>{r.now && <p className="k-note behind-now">{r.now}</p>}<PartBar.Provider value={bar}>{r.body()}</PartBar.Provider></div>
    </>);
}

/** A row of boxes that open inside a card of the page: the same rows as `Behind` takes, for a picture whose detail stands in its own card, one box too. Which is open is in the
 * address (?open=) and kept on this device under `page`, as Behind keeps its own; the two may stand on one page. */
export function TradeBoxes({ page, rows, label, min }: { page: string; rows: (BehindRow | null | false | undefined)[]; label: string; min?: number }) {
  const [params, setParams] = useSearchParams(), [kept, setKept] = usePersisted<string>(`stratlab.open.${page}`, "");
  const list = rows.filter(Boolean) as BehindRow[], ids = list.map((r) => r.id), open = openIds(params.get("open"), kept), at = boxOf(open, ids);
  const write = (next: string) => { setKept(next); setParams((p) => { const q = new URLSearchParams(p); if (next) q.set("open", next); else q.delete("open"); return q; }, { replace: true, preventScrollReset: true }); };
  if (!list.length) return null;
  return (
    <div data-testid="behind" className="trade-boxes">
      <OpenBoxes label={label} min={min} open={at ?? null} onOpen={(id) => write(picked(open, id, ids))}
        boxes={list.map((r) => { const [icon, tint] = iconFor(r.name); return { id: r.id, icon: r.icon ?? icon, tint: r.tint ?? (r.icon ? "grey" : tint), name: r.name, short: r.tab, what: r.what, due: r.due, count: r.count, testId: r.testId, body: () => <Inside r={r} /> }; })} />
    </div>);
}
