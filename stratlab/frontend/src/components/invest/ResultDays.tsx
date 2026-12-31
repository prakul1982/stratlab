import { useState, type CSSProperties, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { pct, price, safeHref } from "../../lib/format";
import { screenCap, type Region } from "../../lib/research";
import { capAt, purposeShown, quarterLabel, reportedQuarter, whenShort } from "../../lib/resultsRows";
import { dayWords } from "../../lib/resultsView";
import { resultDay } from "../../lib/resultDay";
import { usualTitle } from "../../lib/usualMove";
import type { Implied, MovesAnswer, ResultRow } from "../../pages/ResultsPage";
import { Chevron } from "../Icons";
import { ScrollList, Signed, Working } from "../kit";
import { DATED, DateTile, FigureLine, Tag } from "../kit/blocks";
import { BarCell } from "./BarCell";
import "./resultDays.css";

export interface DayReads { quotes: Record<string, { price?: number | null; change_pct?: number | null } | null | undefined>; moves: Record<string, MovesAnswer | null>; implied: Record<string, Implied | null>; /** option prices can be read now */ options: boolean; /** no row has a usual move: no column for it */ bare: boolean }
const muted = (t: ReactNode) => <span className="k-muted">{t}</span>;
const share = (v: number) => <Signed value={v}>{pct(v)}</Signed>;
/** The heads stand on one line at every width (31 Dec 2026: three of them took two at 1280): the names a phone's rows use, the whole of each said on hover and read out. */
const HEADS: [string, string?][] = [["Company"], ["Market value"], ["Price"], ["Sales", "Sales, latest quarter"], ["Profit", "Profit, latest quarter"], ["Usual move", "Usual move on the day"]];
const cols = (bare: boolean): CSSProperties => ({ "--usual": bare ? "0px" : "minmax(150px, 1.1fr)", "--usual-s": bare ? "0px" : "108px" } as CSSProperties);

/** The companies by their day (picture 60): one head for every day, a box a day with its date beside it, those still ahead first. A row opens to what the shares did on the company's
 * earlier results days and the rest of what is held about this one; a long day reads its next companies as its end comes near. */
export function ResultDays({ days, today, region, mine, reads, busy, onNear }: { days: { date: string; rows: ResultRow[]; count: number }[]; today: string; region: Region; /** the reader's own stocks are marked */ mine: boolean; reads: DayReads; busy: string; onNear: (day: string, have: number) => void }) {
  const [open, setOpen] = useState<string | null>(null), { quotes, moves, bare } = reads, cur = region === "IN" ? "INR" : "USD", dp = region === "IN" ? 2 : undefined;
  const usual = (r: ResultRow) => moves[r.symbol]?.moves ?? r.moves ?? null, most = Math.max(1, ...days.flatMap((d) => d.rows).map((r) => usual(r)?.avg ?? 0));
  const grown = (r: ResultRow, v: number | null | undefined) => (r.q?.unreported ? muted(r.out ? "not read yet" : "not reported") : v == null ? muted("no figure") : share(v));
  return (
    <div className="rd" role="table" aria-label="Results by date" style={cols(bare)} data-testid="results-by-date">
      <div className="rd-head" role="row">{HEADS.slice(0, bare ? -1 : undefined).map(([name, whole]) => <span key={name} role="columnheader" title={whole} aria-label={whole}>{name}</span>)}<span role="columnheader"><span className="sr-only">Details</span></span></div>
      {days.map((d) => (
        <section key={d.date} className="rd-day" role="rowgroup" aria-label={resultDay(d.date)} data-testid="results-date">
          <DateTile date={d.date} tint={d.date < today ? "grey" : DATED.result} />
          <div className="rd-in">
            <h3><span className="rd-phone">{resultDay(d.date).replace(/^\w+,? /, "")}, </span>{dayWords(d.date, today, region === "US" ? "reported" : "held")}<small>{d.count.toLocaleString("en-IN")} {d.count === 1 ? "company" : "companies"}</small></h3>
            <ScrollList label={`Results on ${resultDay(d.date)}`} onEnd={d.count > d.rows.length ? () => onNear(d.date, d.rows.length) : undefined}>{d.rows.map((r) => {
              const id = `${r.symbol}-${r.date}`, on = open === id, now = quotes[r.symbol]?.price, cap = capAt(r.cap, r.last, now), m = usual(r), shown = now ?? r.last;
              const q = r.q && (r.q.sales != null || r.q.profit != null) ? quarterLabel(r.q.of, r.date, { reported: reportedQuarter(r.purpose), filedAt: r.out?.at }) : null;
              return (
                <div key={id} className="rd-row" data-open={on ? "" : undefined}>
                  <div className="rd-line" role="row">
                    <span role="cell" className="rd-co"><Link className="link" to={`/research/${region}/${encodeURIComponent(r.symbol)}`}>{r.name ?? r.symbol}</Link>
                      <small>{r.symbol}{cap != null && <span className="rd-phone">{screenCap(cap, region)}</span>}{r.when && <span>{whenShort(r.when)}</span>}{mine && r.mine && <span>Yours</span>}{r.fo && <span>F&amp;O</span>}{r.out && <span>Filed {resultDay(r.out.at)}</span>}</small></span>
                    <span role="cell" className="rd-cap">{cap == null ? muted("–") : screenCap(cap, region)}</span>
                    <span role="cell" className="rd-px">{shown == null ? muted("–") : price(shown, cur, dp)}</span>
                    <span role="cell" data-label="Sales" title={r.q?.of ?? undefined}>{grown(r, r.q?.sales)}{q && <small>{q.prior && r.out ? q.text.replace("previous quarter, to", "quarter before,") : q.text.replace(/^(previous )?quarter,? to/, "to")}</small>}</span>
                    <span role="cell" data-label="Profit" title={r.q?.of ?? undefined}>{grown(r, r.q?.profit)}</span>
                    {!bare && <span role="cell" data-label="Usual move" className="rd-usual" title={m ? usualTitle(m) : undefined}>{m ? <BarCell pct={(m.avg / most) * 100}>±{m.avg.toFixed(1)}%</BarCell> : r.mv_days !== 0 && moves[r.symbol] === undefined ? <Working inline label="Reading earlier results days" /> : muted("no history yet")}</span>}
                    <span role="cell" className="rd-more"><button type="button" className="rd-btn" aria-expanded={on} aria-label={`More on ${r.symbol}`} onClick={() => setOpen(on ? null : id)}><Chevron size={16} /></button></span>
                  </div>
                  {on && <More r={r} region={region} reads={reads} moves={m} />}
                </div>); })}
              {busy === d.date && <p className="k-note"><Working inline label="Reading more companies of this day" /></p>}</ScrollList>
          </div>
        </section>))}
    </div>);
}

/** What else is held about one company's results: its moves on earlier results days, the day's change, what options price in, what the meeting is for and what was filed. */
function More({ r, region, reads, moves }: { r: ResultRow; region: Region; reads: DayReads; moves: ResultRow["moves"] }) {
  const day = reads.quotes[r.symbol]?.change_pct, since = reads.moves[r.symbol]?.since, im = reads.implied[r.symbol];
  const figures = [
    day != null && { label: "The share today", value: pct(day, 2), tone: day > 0 ? "up" as const : day < 0 ? "down" as const : undefined },
    since && { label: `Since its results of ${resultDay(since.date)}`, value: pct(since.pct), tone: since.pct > 0 ? "up" as const : since.pct < 0 ? "down" as const : undefined },
    r.fo && reads.options && { label: "Options price in", value: im ? `±${im.pct.toFixed(1)}%` : im === undefined ? "…" : "–", note: im ? `to the ${resultDay(im.expiry)} expiry` : im === null ? "no option prices now" : undefined },
    { label: region === "US" ? "What it reports" : "The meeting is for", value: purposeShown(region, r.purpose) },
    ...(r.out?.numbers ?? []).map((n) => ({ label: `${n.label}, as filed`, value: n.value })),
  ];
  return (
    <div className="rd-panel" data-testid="results-more">
      <div className="rd-past">{moves ? <><span>{moves.n > moves.last.length ? `Its last ${moves.last.length} of ${moves.n} results days` : `Its last ${moves.last.length} results days`}</span>{moves.last.map((v, i) => <Tag key={i} tint={v > 0 ? "green" : v < 0 ? "red" : "grey"}><span title={moves.dates[i] ? resultDay(moves.dates[i]) : undefined}>{pct(v)}</span></Tag>)}</> : <span>No earlier results days kept for it yet</span>}
        <span className="rd-acts">{(r.out?.url ?? r.url) && <a className="btn quiet sm" href={safeHref(r.out?.url ?? r.url!)} target="_blank" rel="noopener noreferrer">{r.out ? "Read what was filed" : "Read the notice"}</a>}<Link className="btn quiet sm" to={`/research/${region}/${encodeURIComponent(r.symbol)}`}>Open {r.symbol}</Link></span></div>
      <FigureLine label={`${r.symbol}, more`} figures={figures} />
    </div>);
}
