import { useCallback, useEffect, useRef, type ReactNode } from "react";
import { useLocation, useSearchParams } from "react-router-dom";
import { CsvButton, type Column } from "../kit";
import { usePersisted } from "../../lib/persist";
import { openIds, toggled } from "../../lib/behind";
import "./behind.css";

/** One closed table: its name, how many lines, one short line on what it holds, its CSV, and the table itself, drawn once it is opened. */
export interface BehindRow {
  id: string; name: string; count?: number | null; what?: ReactNode;
  /* eslint-disable @typescript-eslint/no-explicit-any */
  csv?: { name: string; label?: string; columns: Column<any>[]; rows: any[]; /** every row, for a table read a page at a time */ all?: () => Promise<any[]> } | null;
  /* eslint-enable @typescript-eslint/no-explicit-any */
  body: () => ReactNode; testId?: string;
}

/** Opens one of a page's closed rows from elsewhere on the page (Options builder: "Custom legs" opens the legs), as a press on the row would. */
export function useOpenRow(page: string): (id: string) => void {
  const [, setParams] = useSearchParams(), [kept, setKept] = usePersisted<string>(`stratlab.open.${page}`, "");
  return useCallback((id: string) => setParams((p) => {
    const q = new URLSearchParams(p), open = openIds(q.get("open"), kept);
    if (open.has(id)) return p;
    const next = toggled(open, id);
    setKept(next); q.set("open", next); return q;
  }, { replace: true, preventScrollReset: true }), [setParams, kept, setKept]);
}

/** The calm rule (the owner, 26 Dec): a page's tables start closed, in one card under its picture, a line each; a press opens one in place. Which are open is in the
 * address (?open=) and kept on this device under `page`; a link to a row (#its-id) opens it. */
export function Behind({ page, rows, title = "The figures behind it", all }: { page: string; rows: (BehindRow | null | false | undefined)[]; title?: string; /** a long list also offers every row at once */ all?: boolean }) {
  const [params, setParams] = useSearchParams();
  const [kept, setKept] = usePersisted<string>(`stratlab.open.${page}`, "");
  const { hash } = useLocation(), list = rows.filter(Boolean) as BehindRow[], known = list.map((r) => r.id).join(",");
  const open = openIds(params.get("open"), kept);
  const write = (next: string) => { setKept(next); setParams((p) => { const q = new URLSearchParams(p); if (next) q.set("open", next); else q.delete("open"); return q; }, { replace: true, preventScrollReset: true }); };
  const seen = useRef("");
  useEffect(() => {
    const id = decodeURIComponent(hash.slice(1));
    if (!id || seen.current === id || !known.split(",").includes(id)) return;
    seen.current = id;
    if (!open.has(id)) write(toggled(open, id));
  }, [hash, known]); // eslint-disable-line react-hooks/exhaustive-deps
  if (!list.length) return null;
  return (
    <section className="k-card behind" aria-label={title} data-testid="behind">
      <div className="behind-head"><h2>{title}</h2>
        {all && <button type="button" className="link" onClick={() => write(list.every((r) => open.has(r.id)) ? "" : list.map((r) => r.id).join(","))}>{list.every((r) => open.has(r.id)) ? "Close all" : "Open all"}</button>}</div>
      <ul>
        {list.map((r) => {
          const on = open.has(r.id);
          return (
            <li key={r.id} id={r.id} data-testid={r.testId} data-open={on ? "" : undefined}>
              <div className="behind-row">
                <button type="button" className="behind-open" aria-expanded={on} aria-controls={`${r.id}-table`} onClick={() => write(toggled(open, r.id))}>
                  <span className="behind-name">{r.name}</span>{r.count != null && <span className="behind-n">{r.count.toLocaleString("en-IN")}</span>}
                  {r.what && <span className="behind-what">{r.what}</span>}
                  <span className="behind-go">{on ? "Close" : "Open"}<svg width="12" height="7" viewBox="0 0 10 6" aria-hidden="true"><path d="M1 1l4 4 4-4" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" /></svg></span>
                </button>
                {r.csv && r.csv.rows.length > 0 && <CsvButton name={r.csv.name} label={r.csv.label ?? r.name} columns={r.csv.columns} rows={r.csv.rows} all={r.csv.all} />}
              </div>
              {on && <div className="behind-body" id={`${r.id}-table`}>{r.body()}</div>}
            </li>
          );
        })}
      </ul>
    </section>
  );
}
