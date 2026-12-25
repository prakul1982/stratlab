import { useEffect, useMemo, useState, type CSSProperties, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { fmtDate, pct, price } from "../lib/format";
import { barsOf, compareRows, fromOneStart, howTheyDiffer, pickRows, type CompareRow, type PriceDay } from "../lib/comparePicture";
import { researchApi, type Company, type Region } from "../lib/research";
import { CsvButton, Delta, Skeleton } from "./kit";
import { Lines, Pick, ViewControls } from "./viz";
import "./viz/scatter.css";
import "./comparepic.css";

export const CMP_VIEW = { show: "main", order: "page", over: "1y" };
export const CMP_ALLOWED = { order: ["page", "gap"], over: ["6m", "1y", "5y"] } as const;
export type CmpView = typeof CMP_VIEW;
const TONES = ["s1", "s2", "s3", "s4"];
const long = (len: number): CSSProperties => ({ width: `${Math.max(len > 0 ? 1.5 : 0, len * 100).toFixed(1)}%` });
const short = (n: string) => n.replace(/\s+(Ltd\.?|Limited|Inc\.?|Corporation|Corp\.?|Company|Plc)$/i, "");

/** Every picked company's own figures (the company page's) and its closes, each asked for once and kept while the page is open. */
function useCompanies(region: Region, syms: string[], over: string) {
  const [cs, setCs] = useState<Record<string, Company | "none">>({});
  const [ps, setPs] = useState<Record<string, PriceDay[] | "none">>({});
  // a busy filings source answers with the last kept few figures (figures_kept): drawn at once, and asked again a little later for the whole set
  useEffect(() => {
    let live = true;
    const timers: number[] = [];
    const read = (s: string, again: number) => { const k = `${region}:${s}`, put = (c: Company | "none") => live && setCs((x) => ({ ...x, [k]: c === "none" ? x[k] ?? c : c }));
      researchApi.company(region, s, true).then((c) => { put(c); if (c.figures_kept && again > 0 && live) timers.push(window.setTimeout(() => read(s, again - 1), 7000)); }, () => put("none")); };
    for (const s of syms) if (!cs[`${region}:${s}`]) read(s, 2);
    return () => { live = false; timers.forEach((t) => window.clearTimeout(t)); };
  }, [region, syms.join(",")]);
  useEffect(() => { if (syms.length > 1) for (const s of syms) if (!ps[`${region}:${s}:${over}`]) researchApi.chart(region, s, over).then((r) => setPs((x) => ({ ...x, [`${region}:${s}:${over}`]: r.candles })), () => setPs((x) => ({ ...x, [`${region}:${s}:${over}`]: "none" }))); }, [region, syms.join(","), over]); // eslint-disable-line react-hooks/exhaustive-deps
  return { companies: syms.map((s) => cs[`${region}:${s}`] ?? null), prices: syms.map((s) => ps[`${region}:${s}:${over}`] ?? null) };
}

/** Two facing (the first company's bars run left, the second's right), three or four side by side. The highest figure's bar is the solid one. */
function Bars({ rows, names }: { rows: CompareRow[]; names: string[] }) {
  const two = names.length === 2;
  return (
    <div className={`cmp-bars n${names.length}`} role="table" aria-label="Their figures side by side" data-testid="compare-bars" data-n={rows.length}>
      <div role="row" className="sr-only"><span role="columnheader">Figure</span>{names.map((n) => <span role="columnheader" key={n}>{n}</span>)}</div>
      {rows.map((r) => {
        const b = barsOf(r);
        const cell = (i: number) => { const c = r.cells[i]; return (
          <span key={i} role="cell" className={`cmp-cell-b${two && i === 0 ? " l" : ""}`} title={c?.note}>
            <span className="cmp-track">{c?.value != null && <i className={`${TONES[i]}${b[i].top ? " top" : ""}${b[i].minus ? " minus" : ""}`} style={long(b[i].len)} />}<b className={b[i].top ? "top" : ""}>{c ? c.text : "no figure"}</b></span>
          </span>); };
        const name = <span role="rowheader" className="cmp-name" key="n">{r.name}</span>;
        return <div key={r.id} role="row" className="cmp-row">{two ? [cell(0), name, cell(1)] : [name, ...names.map((_, i) => cell(i))]}</div>;
      })}
    </div>
  );
}

/** The picture's place before two companies are picked: its own outline and a quiet question mark, never a ready pair. */
export function CompareGhost({ one }: { one: boolean }) {
  return (
    <div className="cmp-ghost" data-testid="compare-ghost">
      <div aria-hidden="true">{[92, 70, 84, 58, 76, 64].map((w, i) => <span key={i} className="cmp-ghost-row"><i style={long(w / 100)} /><em /><i style={long((150 - w) / 100)} /></span>)}</div>
      <p><span aria-hidden="true">?</span><b>{one ? "Add one more company" : "Pick two to four companies"}</b>Companies of one market. A company page's or the screener's Compare brings its companies here too.</p>
    </div>
  );
}

/** The Compare page's first picture: how the picked companies' figures face each other, and their share prices from the same start. */
export function ComparePicture({ region, syms, view, set, head }: { region: Region; syms: string[]; view: CmpView; set: (p: Partial<CmpView>) => void; /** each company's box, over its bars */ head: (c: (Company | null)[]) => ReactNode }) {
  const { companies, prices } = useCompanies(region, syms, view.over);
  const ready = companies.every((c) => c != null), have = companies.filter((c): c is Company => !!c && c !== "none"), all = have.length === syms.length && syms.length > 1;
  const names = companies.map((c, i) => (c && c !== "none" ? short(c.name) : syms[i]));
  const rows = useMemo(() => (all ? compareRows(have) : []), [companies.map((c) => (c === "none" ? "x" : `${c?.symbol ?? ""}${c?.figures_kept ? "*" : ""}`)).join(",")]); // eslint-disable-line react-hooks/exhaustive-deps
  const groups = [...new Set(rows.map((r) => r.group))].filter((g) => g !== "Size");
  const which = view.show === "main" || view.show === "all" || groups.includes(view.show) ? view.show : "main";
  const shown = pickRows(rows, which, view.order);
  const priced = prices.every((p) => p != null);
  const line = useMemo(() => fromOneStart(prices.map((p) => (p && p !== "none" ? p : null))), [prices.map((p) => (p === "none" ? "x" : p?.length ?? 0)).join(","), view.over, syms.join(",")]); // eslint-disable-line react-hooks/exhaustive-deps
  const lines = names.map((n, i) => { const v = line.values[i] ?? [], end = v[v.length - 1]; return { id: syms[i], name: n, text: end == null ? "" : `${n} ${pct(end, 0)}`, values: v, tone: TONES[i] }; }).filter((l) => l.values.some((v) => v != null));
  const gone = syms.filter((_, i) => companies[i] === "none");
  return (
    <>
      {head(companies.map((c) => (c === "none" ? null : c)))}
      {syms.length < 2 ? <CompareGhost one={syms.length === 1} /> : (
        <>
          <section className="cmp-pic">
            {all && <p className="cmp-differ" data-testid="compare-differ">{howTheyDiffer(have, names)}</p>}
            {!ready ? <div className="cmp-wait"><Skeleton label="Reading their figures" lines={8} /></div>
              : !all ? <p className="k-note">{gone.join(" and ")} couldn't be read just now, so the bars can't be drawn. The full comparison below doesn't depend on them.</p>
              : (
                <>
                  <div className="viz-headline"><h3>{which === "main" ? "Their main figures" : which === "all" ? "Every figure either of them has" : which}</h3>
                    <ViewControls>
                      <Pick label="Figures" value={which} onChange={(v) => set({ show: v })} options={[{ value: "main", label: "The main ones" }, { value: "all", label: `Every one (${rows.length})` }, ...groups.map((g) => ({ value: g, label: g, group: "One section" }))]} />
                      <Pick label="Order" value={view.order} onChange={(v) => set({ order: v })} options={[{ value: "page", label: "As on a company's page" }, { value: "gap", label: "Widest gap first" }]} />
                    </ViewControls></div>
                  {have.some((c) => c.figures_kept) && <p className="k-note" role="status">Only the last kept figures of {have.filter((c) => c.figures_kept).map((c) => short(c.name)).join(" and ")} could be read just now, so some rows have none.</p>}
                  <Bars rows={shown} names={names} />
                  <div className="viz-hero-foot cmp-foot"><span className="k-note">The solid bar is the highest figure of its row, not a judgement: a higher P/E or debt is only higher. Point at a figure for the period it covers.</span>
                    <CsvButton name={`compare ${syms.join(" ")} figures`} label="the figures drawn" text="Figures as CSV" rows={rows} columns={[{ key: "g", header: "Section", cell: (r) => r.group }, { key: "m", header: "Figure", cell: (r) => r.name },
                      ...names.map((n, i) => ({ key: syms[i], header: n, cell: (r: CompareRow) => r.cells[i]?.text ?? "" }))]} /></div>
                </>)}
          </section>
          <section className="cmp-pic cmp-lines">
            <div className="viz-headline"><h3>{view.over === "1y" ? "The past year" : view.over === "6m" ? "The past six months" : "The past five years"}, {syms.length === 2 ? "both" : "all"} from the same start</h3>
              <ViewControls label="How far back"><Pick label="Share price over" value={view.over} onChange={(v) => set({ over: v })} options={[{ value: "6m", label: "6 months" }, { value: "1y", label: "1 year" }, { value: "5y", label: "5 years" }]} /></ViewControls></div>
            {!priced ? <div className="viz-lines"><Skeleton label="Reading their prices" /></div>
              : line.days.length < 2 ? <p className="k-note">There aren't enough days that all of them traded to draw.</p>
              : <Lines days={line.days} lines={lines} base={{ value: 0 }} fmt={(v) => pct(v)} mark={(v) => pct(v, 0)} label="Share price change since the first day" dayText={(d) => fmtDate(d)} testId="compare-lines" />}
          </section>
        </>)}
    </>
  );
}

/** One picked company over its bars: its name, its price and the day's move, and the way to take it out. */
export function PickedCompany({ region, sym, c, tone, onRemove }: { region: Region; sym: string; c: Company | null; tone: number; onRemove: () => void }) {
  const name = c?.name ?? sym;
  return (
    <span className={`cmpd-pick cmp-box ${TONES[tone]}`}>
      <span className="cmp-box-t"><Link className="link" to={`/research/${region}/${encodeURIComponent(sym)}`}>{short(name)}</Link>
        <span className="k-note">{c?.quote?.price != null ? <>{price(c.quote.price, c.currency)}{c.quote.change_pct != null && <> <Delta value={c.quote.change_pct}>{pct(c.quote.change_pct, 1)}</Delta></>}</> : sym}</span></span>
      <button type="button" className="cmpd-x" aria-label={`Remove ${name}`} onClick={onRemove}>×</button>
    </span>
  );
}
