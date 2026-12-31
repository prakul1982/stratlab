import { useEffect, useMemo, useState, type CSSProperties, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { fmtDate, pct, price } from "../lib/format";
import { barsOf, compareRows, fromOneStart, howTheyDiffer, onDays, pickRows, type CompareRow, type PriceDay } from "../lib/comparePicture";
import { researchApi, type Company, type Region } from "../lib/research";
import { atLastClose } from "../lib/researchFormat";
import { TYPED } from "../lib/viewState";
import { DataTable, Delta, Skeleton, type Column } from "./kit";
import { BehindPart, cutSpan, isSpan, Lines, parseCustom, spanName, type BehindRow } from "./viz";
import "./comparepic.css";

export const CMP_VIEW = { show: "main", order: "page", over: "1y" };
export const CMP_ALLOWED = { order: ["page", "gap"], over: ["1m", "3m", "6m", "ytd", "1y", "3y", "5y", "all", TYPED] } as const;
export type CmpView = typeof CMP_VIEW;
const TONES = ["s1", "s2", "s3", "s4"];
const long = (len: number): CSSProperties => ({ width: `${Math.max(len > 0 ? 1.5 : 0, len * 100).toFixed(1)}%` });
const short = (n: string) => n.replace(/\s+(Ltd\.?|Limited|Inc\.?|Corporation|Corp\.?|Company|Plc)$/i, "");

/** Every picked company's own figures (the company page's) and its closes, each asked for once and kept while the page is open. */
function useCompanies(region: Region, syms: string[]) {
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
  // the days held (five years of closes), read once a company: every length of time and any two days are cut from them
  useEffect(() => { if (syms.length > 1) for (const s of syms) if (!ps[`${region}:${s}`]) researchApi.chart(region, s, "5y").then((r) => setPs((x) => ({ ...x, [`${region}:${s}`]: r.candles })), () => setPs((x) => ({ ...x, [`${region}:${s}`]: "none" }))); }, [region, syms.join(",")]); // eslint-disable-line react-hooks/exhaustive-deps
  return { companies: syms.map((s) => cs[`${region}:${s}`] ?? null), prices: syms.map((s) => ps[`${region}:${s}`] ?? null) };
}

/** Two facing (the first company's bars run left, the second's right), three or four side by side. The highest figure's bar is the solid one. */
export function Bars({ rows, names }: { rows: CompareRow[]; names: string[] }) {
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

/** What the page's picture, its choices and its closed tables all draw from. */
export function useComparison(region: Region, syms: string[], view: CmpView) {
  const { companies, prices } = useCompanies(region, syms);
  // the bars and tables stand on the last close, as the deck's pages under them do; only a company's own box moves with its price
  const have = companies.filter((c): c is Company => !!c && c !== "none").map(atLastClose), all = have.length === syms.length && syms.length > 1;
  const names = companies.map((c, i) => (c && c !== "none" ? short(c.name) : syms[i]));
  const rows = useMemo(() => (all ? compareRows(have) : []), [companies.map((c) => (c === "none" ? "x" : `${c?.symbol ?? ""}${c?.figures_kept ? "*" : ""}`)).join(",")]); // eslint-disable-line react-hooks/exhaustive-deps
  const groups = [...new Set(rows.map((r) => r.group))].filter((g) => g !== "Size");
  const which = view.show === "main" || view.show === "all" || groups.includes(view.show) ? view.show : "main";
  const given = prices.map((p) => (p === "none" ? "x" : p?.length ?? 0)).join(","), key = syms.join(",");
  const held = useMemo(() => fromOneStart(prices.map((p) => (p && p !== "none" ? p : null))).days, [given, key]); // eslint-disable-line react-hooks/exhaustive-deps
  // the days all of them hold may start later than a length asked for: every day held then
  const over = isSpan(view.over, held) ? view.over : "all";
  const line = useMemo(() => fromOneStart(onDays(prices.map((p) => (p && p !== "none" ? p : null)), cutSpan(held.map((day) => ({ day })), over).map((d) => d.day))), [held, over]); // eslint-disable-line react-hooks/exhaustive-deps
  return { companies, prices, have, all, names, rows, groups, which, held, over, line, ready: companies.every((c) => c != null), priced: prices.every((p) => p != null) };
}
export type Comparison = ReturnType<typeof useComparison>;

/** The Compare page's first picture: how the picked companies' figures face each other, and their share prices from the same start. */
export function ComparePicture({ syms, view, c, head }: { syms: string[]; view: CmpView; c: Comparison; /** each company's box, over its bars */ head: ReactNode }) {
  const { companies, have, all, names, rows, which, line, over, ready, priced } = c;
  const lines = names.map((n, i) => { const v = line.values[i] ?? [], end = v[v.length - 1]; return { id: syms[i], name: n, text: end == null ? "" : `${n} ${pct(end, 0)}`, values: v, tone: TONES[i] }; }).filter((l) => l.values.some((v) => v != null));
  const gone = syms.filter((_, i) => companies[i] === "none"), span = parseCustom(over) ? spanName(over) : over === "all" ? "Every day held" : over === "ytd" ? "This year" : `The past ${spanName(over).replace(/^1 /, "")}`;
  return (
    <>
      {head}
      {syms.length < 2 ? <CompareGhost one={syms.length === 1} /> : (
        <>
          <section className="cmp-pic">
            {all && <p className="cmp-differ" data-testid="compare-differ">{howTheyDiffer(have, names)}</p>}
            {!ready ? <div className="cmp-wait"><Skeleton label="Reading their figures" lines={8} /></div>
              : !all ? <p className="k-note">{gone.join(" and ")} couldn't be read just now, so the bars can't be drawn. The pages below don't depend on them.</p>
              : (
                <>
                  <div className="viz-headline"><h3>{which === "main" ? "Their main figures" : which === "all" ? "Every figure either of them has" : which}</h3></div>
                  {have.some((x) => x.figures_kept) && <p className="k-note" role="status">Only the last kept figures of {have.filter((x) => x.figures_kept).map((x) => short(x.name)).join(" and ")} could be read just now, so some rows have none.</p>}
                  <Bars rows={pickRows(rows, which, view.order)} names={names} />
                  <p className="k-note">The solid bar is the highest figure of its row, not a judgement: a higher P/E or debt is only higher.{have.some((x) => x.market_open) && " Market value and the figures against the price are at the last close, before today's trading."} Point at a figure for the period it covers.</p>
                </>)}
          </section>
          <section className="cmp-pic cmp-lines">
            <div className="viz-headline"><h3>{span}, {syms.length === 2 ? "both" : "all"} from the same start</h3></div>
            {!priced ? <div className="viz-lines"><Skeleton label="Reading their prices" /></div>
              : line.days.length < 2 ? <p className="k-note">There aren't enough days that all of them traded to draw.</p>
              : <Lines days={line.days} lines={lines} base={{ value: 0 }} fmt={(v) => pct(v)} mark={(v) => pct(v, 0)} label="Share price change since the first day" dayText={(d) => fmtDate(d)} testId="compare-lines" />}
          </section>
        </>)}
    </>
  );
}

/** The picture's two tables, closed: every figure any of them has with the period it covers, and their closes on every day drawn. */
export function compareTables(c: Comparison, syms: string[]): BehindRow[] {
  const { rows, names, line, companies, prices } = c, money = companies.map((x) => (x && x !== "none" ? x.currency : "INR"));
  const figs: Column<CompareRow>[] = [
    { key: "m", header: "Figure", rowHeader: true, cell: (r) => r.name }, { key: "g", header: "Section", phone: false, cell: (r) => r.group },
    ...names.map((n, i): Column<CompareRow> => ({ key: syms[i], header: n, numeric: true, cell: (r) => (r.cells[i] ? <span title={r.cells[i]!.note}>{r.cells[i]!.text}</span> : "–"), sortValue: (r) => r.cells[i]?.value ?? null, csv: (r) => r.cells[i]?.text ?? "" })),
    { key: "note", header: "Period", csvOnly: true, cell: () => null, csv: (r) => [...new Set(r.cells.flatMap((x) => (x?.note ? [x.note] : [])))].join("; ") }];
  const at = prices.map((p) => new Map(p && p !== "none" ? p.map((d) => [d.t.slice(0, 10), d.c]) : []));
  const days = line.days.map((day, k) => ({ day, k })).reverse(); type D = (typeof days)[number];
  const cols: Column<D>[] = [{ key: "d", header: "Day", rowHeader: true, cell: (r) => fmtDate(r.day), sortValue: (r) => r.day, csv: (r) => r.day },
    ...names.flatMap((n, i): Column<D>[] => [{ key: `${syms[i]}c`, header: `${n}, close`, numeric: true, cell: (r) => price(at[i].get(r.day) ?? null, money[i]), sortValue: (r) => at[i].get(r.day) ?? null, csv: (r) => at[i].get(r.day) ?? "" },
      { key: `${syms[i]}p`, header: `${n}, since the first day`, numeric: true, cell: (r) => { const v = line.values[i]?.[r.k]; return v == null ? "–" : <Delta value={v}>{pct(v, 1)}</Delta>; }, sortValue: (r) => line.values[i]?.[r.k] ?? null, csv: (r) => (line.values[i]?.[r.k] == null ? "" : Number(line.values[i][r.k]!.toFixed(2))) }])];
  return [
    { id: "figures", name: "Every figure, side by side", count: rows.length || null, what: "all that any of them has, not only the main ones", csv: { name: `compare ${syms.join(" ")} figures`, label: "Every figure, side by side", rows, columns: figs },
      body: () => <BehindPart label="Every figure, side by side"><DataTable label="Every figure, side by side" rows={rows} rowKey={(r) => r.id} columns={figs} empty="Their figures aren't here yet." /></BehindPart> },
    { id: "closes", name: "Share prices, day by day", count: days.length || null, what: "each close, and the change since the first day drawn", csv: { name: `compare ${syms.join(" ")} closes`, label: "Share prices, day by day", rows: days, columns: cols },
      body: () => <BehindPart label="Share prices, day by day"><DataTable label="Share prices, day by day" rows={days} rowKey={(r) => r.day} columns={cols} empty={c.priced ? "No day that all of them traded." : "Reading their prices…"} /></BehindPart> },
  ];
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
