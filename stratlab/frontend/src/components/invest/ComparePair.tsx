import { useEffect, useMemo, useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { api, ApiError } from "../../lib/api";
import { comparePage } from "../../lib/compareDeck";
import { howTheyDiffer, type CompareRow } from "../../lib/comparePicture";
import { aboutLine, pairRows, pairWords, type PairWord } from "../../lib/comparePair";
import { fmtDate, pct, price } from "../../lib/format";
import { offeredRanges } from "../../lib/range";
import { priceLabel, type Company, type Region } from "../../lib/research";
import { useViewState } from "../../lib/viewState";
import { Bars, CMP_ALLOWED, CMP_VIEW, useComparison } from "../ComparePicture";
import { Delta, EmptyState, Field, PlanNote, Skeleton, StockPicker, type Column } from "../kit";
import { FilingRow, IconSquare, Rows, SlimRow } from "../kit/blocks";
import { StarButton } from "../Research";
import { Key, Lines, SpanPick, spanName, parseCustom, ViewControls } from "../viz";
import { EvenGrid } from "./EvenGrid";
import { useDeckFile } from "./useDeckFile";
import "./invest.css";
import "./comparePair.css";

const short = (n: string) => n.replace(/\s+(Ltd\.?|Limited|Inc\.?|Corporation|Corp\.?|Company|Plc)$/i, "");
const TINT = ["blue", "orange"] as const, ORDER = ["First", "Second"];

/** One of the two: its colour on the page, its name (its own page's link), its price and the day's move, Watch, and Change; the search itself while none is picked. */
export function PairSide({ k, region, sym, c, today, dayText, onPick }: { k: 0 | 1; region: Region; sym: string; c: Company | null; today: string | undefined; dayText: (d: string) => string; onPick: (s: string) => void }) {
  const [changing, setChanging] = useState(false);
  useEffect(() => setChanging(false), [sym]);
  const at = c ? priceLabel(c.quote?.kept ? { ...c, kept: true } : c, today, dayText) : null;
  if (!sym || changing) return (
    <div className="pair-side pair-card" data-tint={TINT[k]} data-testid={`pair-${k ? "b" : "a"}`}>
      <Field label={`${ORDER[k]} company`}>{(id) => <StockPicker id={id} market={region} value={sym} autoFocus={changing} placeholder={sym ? `Change ${sym}…` : k ? "Name or symbol, e.g. Infosys" : "Name or symbol, e.g. TCS"} onPick={(s) => { setChanging(false); onPick(s); }} />}</Field>
      {changing && <button type="button" className="btn quiet sm" onClick={() => setChanging(false)}>Keep {sym}</button>}
    </div>);
  return (
    <div className="pair-side pair-card" data-tint={TINT[k]} data-testid={`pair-${k ? "b" : "a"}`}>
      <span className="pair-who"><Link className="link" to={`/research/${region}/${encodeURIComponent(c?.symbol ?? sym)}`}><b>{c ? short(c.name) : sym}</b></Link><small>{[c?.symbol ?? "", c?.industry].filter(Boolean).join(", ") || <>&nbsp;</>}</small></span>
      {c && <span className="pair-px"><b>{c.quote?.price != null ? price(c.quote.price, c.currency) : "–"}</b><small>{c.quote?.change_pct != null && <Delta value={c.quote.change_pct}>{pct(c.quote.change_pct, 2)}</Delta>} {[at?.label, !c.quote?.kept && at?.since].filter(Boolean).join(" ")}</small></span>}
      <span className="pair-do">{c && <StarButton region={region} symbol={c.symbol} name={c.name} />}<button type="button" className="btn quiet sm" aria-label={`Change ${sym}`} onClick={() => setChanging(true)}>Change</button></span>
    </div>);
}

/** The page's picture: the few figures both have as facing bars, and their prices from the same 100. */
export function PairPicture({ a, b, csv }: { a: Company; b: Company; csv: ReactNode }) {
  const names: [string, string] = [short(a.name), short(b.name)], rows = pairRows([a, b]), year = rows.find((r) => r.id === "revenue")?.cells[0]?.note;
  const { view, set } = useViewState("comparepair", CMP_VIEW, CMP_ALLOWED), syms = useMemo(() => [a.symbol, b.symbol], [a.symbol, b.symbol]);
  const c = useComparison(a.region, syms, view), spans = useMemo(() => offeredRanges(c.held), [c.held]);
  const lines = names.map((name, i) => ({ id: syms[i], name, values: (c.line.values[i] ?? []).map((v) => (v == null ? null : 100 + v)), tone: i ? "s2" : "s1" }));
  const span = parseCustom(c.over) ? spanName(c.over) : c.over === "all" ? "Every day held" : c.over === "ytd" ? "This year" : `The past ${spanName(c.over).replace(/^1 /, "")}`;
  return (
    <>
      <section className="viz-part" aria-label="Their numbers, side by side">
        <div className="viz-headline"><h2>Their numbers, side by side</h2><span className="k-note">{year ? `revenue of the ${year.replace(/^Year FY(\d\d)$/, "year to March 20$1").replace(/^Year /, "year ")}` : "each from its latest filings"}</span><ViewControls label="The numbers as a file">{csv}</ViewControls></div>
        {howTheyDiffer([a, b], names) && <p className="cmp-differ" data-testid="compare-differ">{howTheyDiffer([a, b], names)}</p>}
        {rows.length ? <Bars rows={rows} names={names} /> : <p className="k-note">They have no figure both of them file. What each has is in the full table below.</p>}
        <p className="k-note">The solid bar is the higher figure, not the better one. Every other measure either company has is in the full table below.</p>
      </section>
      <section className="viz-part cmp-lines" id="cmp-chart" aria-label="Their share prices">
        <div className="viz-headline"><h2>{span}</h2><span className="k-note">both start at 100</span><ViewControls label="The days drawn"><SpanPick label="Period" times={c.held} options={spans} value={c.held.length ? c.over : view.over} fallback="1y" onChange={(over) => set({ over })} testId="pair-over" /></ViewControls></div>
        {!c.priced ? <div className="viz-lines"><Skeleton label="Reading their prices" /></div> : c.line.days.length < 2 ? <p className="k-note">There aren't enough days that both traded to draw.</p> : <>
          <Lines days={c.line.days} lines={lines} base={{ value: 100 }} fmt={(v) => v.toFixed(1)} mark={(v) => v.toFixed(0)} label="Their share prices, both 100 on the first day" dayText={(d) => fmtDate(d)} testId="pair-lines" />
          <Key items={names.map((n, i) => { const v = c.line.values[i] ?? [], end = v[v.length - 1]; return { tint: TINT[i], text: `${n}${end == null ? "" : `, ${pct(end, 1)}`}` }; })} /></>}
      </section>
    </>);
}

/** Lines on how they differ as boxes, each under what it is about. */
export const DifferBoxes = ({ words, testId }: { words: PairWord[]; testId?: string }) => (
  <EvenGrid cols={3} label="Where they differ" testId={testId}>{words.map((w) => <div key={w.line} className="pair-word"><IconSquare icon={w.icon} tint={w.tint} size={36} /><b>{w.title}</b><p>{w.line}</p></div>)}</EvenGrid>);
export const wordsOf = (lines: string[]) => lines.map(aboutLine);
export const figureWords = (a: Company, b: Company) => pairWords(pairRows([a, b]), [short(a.name), short(b.name)], a.currency === "USD" ? "$" : "₹");

/** The way to two to four of them as one deck: a page of its own, and the two files. */
export function PairDeck({ region, syms }: { region: Region; syms: string[] }) {
  const { making, note, locked, file } = useDeckFile(region, syms), two = syms.length === 2;
  return (
    <div data-testid="cmp-to-deck" className="pair-deck">
      <SlimRow icon="layers" tint="purple" name="Compare 2 to 4 companies as a deck" actions={<>
        <Link className="btn quiet sm" to={comparePage(region, syms)}>{two ? "Add a third company" : "Compare 2 to 4 companies"}</Link>
        {two && (["pdf", "pptx"] as const).map((f) => <button key={f} type="button" className="btn quiet sm" disabled={making != null} title={locked ? "See the plans for company decks" : "The whole comparison, one deck of the month"} onClick={() => void file(f)}>{making === f ? "Making it…" : f === "pdf" ? "PDF" : "PowerPoint"}</button>)}
      </>}>Growth, margins, returns, valuation, ownership and flags, side by side</SlimRow>
      {note && <p className="k-note" role="status">{note}</p>}
    </div>);
}

interface FlagItem { id: string; symbol: string; at: string; label: string; severity: "red" | "amber"; subject: string; text: string; url: string | null }
/** What each of the two filed in the past year that needs a closer look, newest first; and where each one's promises are kept beside what came. */
export function PairFlags({ a, b, from }: { a: Company; b: Company; from: string }) {
  const [got, setGot] = useState<Record<string, FlagItem[] | "plan" | "none">>({});
  useEffect(() => {
    let live = true;
    for (const c of [a, b]) api<{ items: FlagItem[] }>(`/research/redflags?${new URLSearchParams({ region: c.region, q: c.symbol, frm: from })}`)
      .then((r) => live && setGot((x) => ({ ...x, [c.symbol]: r.items.filter((f) => f.symbol === c.symbol) })))
      .catch((e) => live && setGot((x) => ({ ...x, [c.symbol]: e instanceof ApiError && e.status === 402 ? "plan" : "none" })));
    return () => { live = false; };
  }, [a.symbol, b.symbol, a.region, from]); // eslint-disable-line react-hooks/exhaustive-deps
  if (got[a.symbol] === "plan") return <PlanNote plan="basic">What each company filed that needs a closer look is on Basic.</PlanNote>;
  return (
    <div className="pair-two">{[a, b].map((c, i) => { const g = got[c.symbol]; return (
      <section key={c.symbol} aria-label={`${c.name}: red flags`}>
        <h3 className="pair-h" data-tint={TINT[i]}>{short(c.name)}{Array.isArray(g) && <span className="k-note">{["red", "amber"].map((s) => [g.filter((f) => f.severity === s).length, s === "red" ? "red" : "to look closer at"] as const).filter(([n]) => n).map(([n, w]) => `${n} ${w}`).join(", ") || "none in the past year"}</span>}</h3>
        {!g ? <Skeleton label={`Reading ${c.symbol}'s filings`} lines={2} /> : g === "none" || g === "plan" ? <p className="k-note">Its filings couldn't be read just now.</p>
          : g.length === 0 ? <EmptyState title="No red flag filed">Nothing {short(c.name)} filed in the past year is of a kind that needs a closer look.</EmptyState>
          : <Rows label={`${c.symbol}: red flags`} scroll={420}>{g.map((f) => <FilingRow key={f.id} f={{ id: f.id, date: f.at.slice(0, 10), title: f.text || f.subject, kind: f.label, tint: f.severity === "red" ? "red" : "gold", href: f.url ?? undefined }} />)}</Rows>}
        <SlimRow icon="flag" tint="blue" name="What it promised, and what came" actions={<Link className="btn quiet sm" to={`/research/${c.region}/${encodeURIComponent(c.symbol)}?view=analysis`}>Full analysis</Link>}>In its full analysis, from its own calls and filings</SlimRow>
      </section>); })}</div>);
}

/** Who owns each: the holder groups either names, facing each other like the figures, and the same as a table. */
export function PairOwners({ a, b, owners, holder, held }: { a: Company; b: Company; owners: string[]; holder: (l: string) => string; held: (c: Company, l: string) => string }) {
  const of = (c: Company, l: string) => c.shareholding?.rows.find((r) => r.label === l)?.value ?? null;
  const rows: CompareRow[] = owners.map((l) => ({ id: l, group: "Owners", name: holder(l), cells: [a, b].map((c) => { const v = of(c, l); return v == null ? null : { value: v, text: held(c, l) }; }) }));
  return (
    <div className="k-stack" data-testid="cmp-owners">
      <Bars rows={rows} names={[short(a.name), short(b.name)]} />
      <span className="k-note">From each company's latest shareholding pattern: {[a, b].map((c) => `${c.symbol} as of ${c.shareholding?.as_of ?? "–"}`).join(", ")}.</span>
    </div>);
}
export const ownersCsv = (a: Company, b: Company, owners: string[], holder: (l: string) => string, held: (c: Company, l: string) => string) => ({ name: `compare ${a.symbol} ${b.symbol} owners`, label: "Who owns each company", rows: owners,
  columns: [{ key: "m", header: "Holder", cell: (l: string) => holder(l) }, { key: "a", header: a.symbol, cell: (l: string) => held(a, l) }, { key: "b", header: b.symbol, cell: (l: string) => held(b, l) }] as Column<string>[] });
