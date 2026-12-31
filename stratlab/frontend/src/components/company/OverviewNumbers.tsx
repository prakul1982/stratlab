import { useEffect, useMemo, useState, type CSSProperties, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { api } from "../../lib/api";
import { useApp } from "../../lib/app";
import type { Peers, Shareholding as HoldingHistory, Statements } from "../../lib/companyTables";
import { asOfWords, keyRows, MEASURE_NAME, measuresOf, moneyScale, OWNER_TINT, ownersOf, periodTable, placeOn, quartersOf, splitKeys, yearsOf, type KeyRow, type Measure } from "../../lib/companyView";
import { perWord, perWords } from "../../lib/halfYears";
import { fmtDate } from "../../lib/format";
import { HELP } from "../../lib/help";
import { holderRowName, metricText, type Company, type Region } from "../../lib/research";
import { holdersAge } from "../../lib/researchFormat";
import { TYPED, useViewState } from "../../lib/viewState";
import { bandIndustry, bandPosition } from "../../lib/bands";
import { Info } from "../ui";
import { Card, CardHead, CsvButton, DataTable, PlanNote, Term, type Column } from "../kit";
import { FigureTiles, SplitBar } from "../kit/blocks";
import { PeriodTable, periodColumns } from "../CompanyStatements";
import { NamedHoldersPanel } from "../NamedHolders";
import { UsOwnersCard } from "../UsFilings";
import { ReportScope } from "../kit/ReportFigure";
import { MetricsGrid, rangeFig, TERMS } from "../Research";
import { Bands, Behind, BehindPart, ColumnPick, HowMade, Key, PairBars, type PairBar, parseCustom, Pick, PictureWait, shownColumns, ViewControls } from "../viz";
import "./overview.css";

/* A company's Overview (the owner's approval, 30 Dec 2026): its key numbers, each against what is usual or among similar companies; its sales and profit, period by period, with the
 * table under the bars; and who owns it, quarter by quarter, with the holders named in the filing. The same for every company from its own figures: what a company doesn't have is left out. */

/** One read of a company's stored figures; "failed" leaves what the page itself brought. */
function useStored<T>(path: string | null): T | "wait" | "failed" {
  const [got, setGot] = useState<{ path: string | null; v: T | "failed" } | null>(null);
  useEffect(() => {
    if (!path) return;
    let live = true;
    api<T>(path).then((v) => live && setGot({ path, v })).catch(() => live && setGot({ path, v: "failed" }));
    return () => { live = false; };
  }, [path]);
  return !path ? "failed" : got?.path === path ? got.v : "wait";
}
const have = <T,>(x: T | "wait" | "failed"): T | null => (x === "wait" || x === "failed" ? null : x);

// sizes that are the data itself
const span = (from: number, to?: number): CSSProperties => ({ left: `${from}%`, ...(to == null ? {} : { width: `${Math.max(1, to - from)}%` }) });

const VIEW = { per: "quarters", basis: "", measure: "net", n: "all", vs: "usual", group: "", cols: "" };
const ALLOWED = { per: ["quarters", "years"], basis: ["", "consolidated", "standalone"], measure: ["net", "op", "margin"], n: ["4", "8", "5", "10", "all", TYPED], vs: ["usual", "peers"] };
const points = (v: number) => `${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v).toFixed(1)} ${Math.abs(v).toFixed(1) === "1.0" ? "point" : "points"}`;

export type OverviewPart = "numbers" | "trend" | "owners";
/** `part`: which of the three is open. `years`, `expected`, `sale`: the page's own cards of the same subject, which stand under the sales. */
export function OverviewNumbers({ c, region, part, deepTo, read, years: byYear, expected, sale }: { c: Company; region: Region; part: OverviewPart; /** the full analysis's address */ deepTo: string; /** the written read, drawn when its box is opened */ read: () => ReactNode; years?: ReactNode; expected?: ReactNode; sale?: ReactNode }) {
  const base = `/research/company/${region}/${encodeURIComponent(c.symbol)}`;
  return part === "numbers" ? <KeyPart c={c} region={region} base={base} deepTo={deepTo} read={read} /> : part === "trend" ? <SalesPart c={c} region={region} base={base} deepTo={deepTo} byYear={byYear} expected={expected} sale={sale} /> : <OwnersPart c={c} region={region} base={base} />;
}
interface PartOf { c: Company; region: Region; base: string }

function KeyPart({ c, region, base, deepTo, read }: PartOf & { deepTo: string; read: () => ReactNode }) {
  const { view, set, reset } = useViewState("company-overview", VIEW, ALLOWED), peers = useStored<Peers>(view.vs === "peers" ? `${base}/peers` : null);
  const industry = bandIndustry(c), rows = useMemo(() => keyRows(c.metrics, industry), [c.metrics, industry]), { table, none } = useMemo(() => splitKeys(rows), [rows]);
  const groups = [...new Set(table.map((r) => r.group))], group = groups.includes(view.group) ? view.group : "", ccy = c.currency || (region === "IN" ? "INR" : "USD");
  const changed = (["vs", "group", "cols"] as const).some((k) => view[k] !== VIEW[k]), source = `The company's reported figures and the latest price${c.numbers_at ? `, worked out ${fmtDate(c.numbers_at)}` : ""}`;
  return (
    <>
      <Behind page="company-overview" title="More about these numbers" rows={[
        { id: "co-numbers", open: "wide", name: "Key numbers", what: "Every figure stored for it, beside its usual range", testId: "key-numbers", body: () => <BehindPart label="Key numbers">{table.length > 0 ? (
          <ReportScope section="Key numbers" source={source}>
            <KeyTable rows={table.filter((r) => !group || r.group === group)} vs={view.vs} peers={peers} ccy={ccy} industry={industry} symbol={c.symbol} cols={view.cols}
              head={(cols, csvRows) => (
                <CardHead title="Key numbers" info={HELP.researchMetrics} sub={<>{view.vs === "peers" ? "Grey bar: the similar companies, lowest to highest." : "Grey bar: usual for large companies."} Blue dot: outside it.</>} actions={
                  <ViewControls label="What the table shows">
                    <Pick label="Compare with" value={view.vs} onChange={(v) => set({ vs: v })} options={[{ value: "usual", label: "Usual range" }, { value: "peers", label: "Similar companies" }]} />
                    {groups.length > 1 && view.vs === "usual" && <Pick label="Group" value={group} onChange={(v) => set({ group: v })} options={[{ value: "", label: "All" }, ...groups.map((g) => ({ value: g, label: g }))]} />}
                    <ColumnPick all={cols} value={view.cols} onChange={(v) => set({ cols: v })} />
                    <CsvButton name={`${c.symbol}-key-numbers`} label="Key numbers" columns={shownColumns(cols, view.cols)} rows={csvRows} />
                    {changed && <button type="button" className="viz-reset" onClick={() => reset(["vs", "group", "cols"])}>Reset</button>}
                  </ViewControls>} />)} />
            {none.length > 0 && <p className="k-note" data-testid="no-figure">{none.map((r) => `${r.name}: ${r.m.text && r.m.text !== "n/m" ? `${r.m.text.replace(/^n\/m \((.*)\)$/, "no figure, $1")}. ` : "no figure. "}${r.m.note ?? ""}`.trim()).join(" ")}</p>}
          </ReportScope>) : <p className="k-small k-muted">No key numbers are stored for this company yet.</p>}</BehindPart> },
        { id: "co-every", name: "Every key number", count: rows.length, what: "In groups, with its notes and what each means", testId: "every-number", body: () => (
          <BehindPart label="Every key number" tools={<Link className="link k-small" to={deepTo}>10 years in the full analysis</Link>}>
            <ReportScope section="Key numbers" source={source}><MetricsGrid groups={c.metrics} currency={ccy} industry={industry} /></ReportScope></BehindPart>) },
        { id: "co-ai", name: "AI read", what: "What the numbers say, written out, with ideas to test", testId: "ai-row", body: () => <BehindPart label="AI read">{read()}</BehindPart> },
        { id: "co-made", name: "How these figures are made", what: "Where they come from and how to read them", body: () => (
          <HowMade>
            <p><b>Key numbers.</b> From the company's own reported results and the latest price.</p>
            <p><b>The usual range.</b> Where that measure usually stands for large listed companies, a rule of thumb of ours and not this company's own history; a few industries have a range of their own. The mark is this company, blue where it stands outside the range. Outside isn't good or bad by itself.</p>
            <p><b>Similar companies.</b> Companies in the same line of business nearest in size; the bar runs from the lowest of them to the highest.</p>
          </HowMade>) },
      ]} />
    </>);
}

function SalesPart({ c, region, base, deepTo, byYear, expected, sale }: PartOf & { deepTo: string; byYear?: ReactNode; expected?: ReactNode; sale?: ReactNode }) {
  const { me } = useApp(), paid = !!me && me.plan !== "free", india = region === "IN", { view, set, reset } = useViewState("company-overview", VIEW, ALLOWED);
  const first = useStored<Statements>(`${base}/statements`), other = useStored<Statements>(view.basis && have(first)?.full && have(first)!.basis !== view.basis && have(first)!.bases.includes(view.basis) ? `${base}/statements?basis=${view.basis}` : null);
  const st = other === "wait" ? have(first) : have(other) ?? have(first), bases = st?.full ? st.bases : [];
  // a paying reader's twelve quarters come with the stored statements: their place is held rather than eight bars redrawn as twelve
  const waiting = first === "wait" && paid;
  const quarters = useMemo(() => quartersOf(c, st), [c, st]), years = useMemo(() => yearsOf(c, st), [c, st]);
  const filed = st?.quarters ?? c.quarters;            // the table the quarters come from: it says when its columns are half-years
  const per = view.per === "years" ? (years.length > 1 ? "years" : "quarters") : quarters.length > 1 ? "quarters" : "years";
  const all = per === "years" ? years : quarters, can = measuresOf(all), measure: Measure = can.includes(view.measure as Measure) ? (view.measure as Measure) : can[0] ?? "net";
  const typed = parseCustom(view.n), want = typed?.kind === "number" ? typed.n : view.n === "all" ? all.length : Number(view.n), shown = all.slice(-Math.max(2, Math.min(all.length, want)));
  const steps = [...(per === "years" ? [5, 10] : [4, 8]).filter((n) => n < all.length).map((n) => ({ value: String(n), label: String(n) })), { value: "all", label: String(all.length) }];
  const lender = !!c.bank || !!st?.lender, salesWord = c.trend?.revenue_label ?? (lender || !india ? "Revenue" : "Sales"), profitWord = c.trend?.profit_label ?? (india ? "Net profit" : "Net income"), opWord = lender ? "Financing profit" : india ? "Operating profit" : "Operating income", marginWord = lender ? "Financing margin" : "Operating margin";
  const name = (m: Measure) => (m === "margin" ? marginWord : MEASURE_NAME[m].replace("Sales", salesWord));
  const money = moneyScale(shown.flatMap((p) => [p.sales, measure === "op" ? p.op : p.net]), india, st?.currency ?? c.currency);
  const pctText = (v: number) => `${v < 0 ? "−" : ""}${Math.abs(v).toFixed(Number.isInteger(v) ? 0 : 1)}%`;
  const bars: PairBar[] = shown.map((p) => {
    const part = measure === "op" ? p.op : p.net, whole = (v: number | null) => (v == null ? "no figure" : `${money.say(v)} ${money.words.split(" ").slice(1).join(" ")}`);
    if (measure === "margin") return { id: p.id, base: p.margin, text: p.margin == null ? "" : pctText(p.margin), facts: [[marginWord, p.margin == null ? "no figure" : pctText(p.margin)]] };
    return { id: p.id, base: p.sales, over: part, text: p.sales == null ? "" : money.say(p.sales), short: p.sales == null ? "" : money.say(p.sales).replace(/\.\d+$/, ""),
      facts: [[salesWord, whole(p.sales)], [measure === "op" ? opWord : profitWord, whole(part)], ...(p.sales && part != null ? [["Of each 100 of sales", (part / p.sales * 100).toFixed(1).replace("-", "−")] as [string, string]] : []), ...(p.margin != null ? [[marginWord, pctText(p.margin)] as [string, string]] : [])] };
  });
  const lossy = shown.some((p) => ((measure === "op" ? p.op : p.net) ?? 0) < 0), title = `${name(measure).replace(" and net profit", " and profit")}, ${per === "years" ? "each year" : `each ${perWord(filed)}`}`;
  const changed = (["per", "basis", "measure", "n"] as const).some((k) => view[k] !== VIEW[k]), drawn = bars.length > 1;
  const table = useMemo(() => periodTable(st, per, shown, { sales: salesWord, net: profitWord, op: opWord, margin: marginWord }), [st, per, shown.map((p) => p.id).join(), salesWord, profitWord, opWord, marginWord]); // eslint-disable-line react-hooks/exhaustive-deps
  const columns = periodColumns(table.cols, region, per === "quarters", filed?.months), unit = st?.unit ?? (india ? "₹ crore" : `${c.currency ?? "USD"} million`);
  return (
    <>
      <Card className="viz-card" id="co-trend" label="Sales and profit">
        <div className="viz-part">
          <div className="viz-headline"><h2>{drawn ? title : "Sales and profit"}</h2>
            <ViewControls>
              {quarters.length > 1 && years.length > 1 && <Pick label="Show" value={per} onChange={(v) => set({ per: v, n: "all" })} options={[{ value: "quarters", label: perWords(filed) }, { value: "years", label: "Years" }]} />}
              {all.length > 2 && <Pick label={per === "years" ? "Years" : perWords(filed)} value={view.n} onChange={(v) => set({ n: v })} options={steps} custom={{ kind: "number", min: 2, max: all.length, step: 1 }} />}
              {bases.length > 1 && <Pick label="Basis" value={view.basis || st!.basis} onChange={(v) => set({ basis: v === have(first)?.basis ? "" : v })} options={bases.map((b) => ({ value: b, label: b === "standalone" ? "Standalone" : "Consolidated" }))} />}
              {can.length > 1 && <Pick label="Measure" value={measure} onChange={(v) => set({ measure: v })} options={can.map((m) => ({ value: m, label: name(m) }))} />}
              {drawn && !waiting && <CsvButton name={`${c.symbol}-${per}`} label={title} columns={columns} rows={table.rows} />}
              {changed && <button type="button" className="viz-reset" onClick={() => reset(["per", "basis", "measure", "n"])}>Reset</button>}
            </ViewControls></div>
          {waiting ? <PictureWait high={300} label="Reading the quarters" /> : drawn ? <>
            <PairBars bars={bars} label={title} solo={measure === "margin"} testId="co-bars" />
            {measure !== "margin" && <Key items={[{ tone: "flat", shape: "bar", text: `${salesWord}, ${money.words}` }, { tone: "up", shape: "bar", text: measure === "op" ? opWord : profitWord }, ...(lossy ? [{ tone: "down" as const, shape: "bar" as const, text: "Loss" }] : [])]} />}
            {measure === "margin" && <Key items={[{ tone: "ink", shape: "bar", text: `${marginWord}, of each 100 of sales` }]} />}
            <ReportScope section={title} source="The company's reported results">
              <div id="co-quarters"><PeriodTable label={`${c.name}: ${title.toLowerCase()}`} rows={table.rows} columns={columns} at={`${per}|${view.basis}|${view.n}`} /></div></ReportScope>
            <p className="k-note">Money in {unit}.{table.rows.some((r) => r.worked) ? " Worked out: from two figures of the same period, not a figure the company reports." : ""}{st?.profit_note ?? c.quarters?.note ? ` ${st?.profit_note ?? c.quarters?.note}` : ""}</p>
          </> : <p className="k-small k-muted">No quarter or year of sales is stored for this company yet.</p>}
        </div>
      </Card>
      <Behind page="company-trend" title="More about its sales" rows={[
        !!expected && { id: "co-expected", open: "main", name: "Results versus expectations", count: c.earnings.length, what: "Each quarter's earnings a share beside what analysts expected", body: () => <BehindPart label="Results versus expectations">{expected}</BehindPart> },
        !!sale && { id: "co-sale", open: "side", name: "Where a sale goes", what: "What is left of every 100 in sales after each layer of costs", body: () => <BehindPart label="Where a sale goes">{sale}</BehindPart> },
        !!byYear && { id: "co-years-own", open: expected || sale ? undefined : "wide", name: "Sales and profit, by year", count: c.trend?.revenue.length, what: "The two side by side, with their growth", body: () => <BehindPart label="Sales and profit, by year" tools={<Link className="link k-small" to={deepTo}>10 years in the full analysis</Link>}>{byYear}</BehindPart> },
        { id: "co-made", name: "How these figures are made", what: "Where they come from and how to read them", body: () => <HowMade><p><b>Sales and profit.</b> The company's own reported results. {st?.profit_note ?? c.quarters?.note ?? ""} A loss hangs under the line.</p></HowMade> },
      ]} />
      {/* under the closed rows, so nothing the reader is at moves when it arrives */}
      {st?.locked && <PlanNote>{st.locked.message}</PlanNote>}
    </>);
}

const OWN_VIEW = { own: "all" };
/** Who owns it: every quarter stored as a column, each kind of owner's share now with how far it has moved, then the holders named in the filing. */
function OwnersPart({ c, region, base }: PartOf) {
  const india = region === "IN", hold = useStored<HoldingHistory>(india ? `${base}/shareholding` : null), own = useMemo(() => ownersOf(c, have(hold)), [c, hold]);
  const { view, set } = useViewState("company-owners", OWN_VIEW), n = own?.cols.length ?? 0, keep = view.own === "all" ? n : Math.min(n, Number(view.own) || n);
  const cols = own ? own.cols.slice(n - keep) : [], bands = own ? own.owners.map((o) => ({ id: o.key, name: o.name, values: o.values.slice(n - keep), tint: OWNER_TINT[o.key] })) : [], locked = have(hold)?.locked?.message, yearly = c.shareholding;
  // the move in a year beside the move since the first quarter stored, where the two say different things
  const inYear = (name: string, move: number | null) => { const y = n > 1 ? yearly?.rows.find((r) => holderRowName(r.label).toLowerCase() === name.toLowerCase())?.change : null; return y == null || y === move ? null : <>, {Math.abs(y) >= 0.05 ? points(y) : "none"} in a year</>; };
  return (
    <>
      {hold === "wait" ? <Card className="viz-card" id="co-owners" label="Who owns it"><PictureWait high={300} label="Reading who owns it" /></Card> : own ? (
        <Card className="viz-card" id="co-owners" label="Who owns it">
          <div className="viz-part" data-testid="co-who">
            <div className="viz-headline"><h2>Who owns it{n > 1 ? ", each quarter" : ""} <Info>{HELP.researchHolding}</Info></h2>{n < 2 && <span className="k-note">{own.cols[0]}</span>}
              <ViewControls>
                {n > 4 && <Pick label="Quarters" value={String(keep === n ? "all" : keep)} onChange={(v) => set({ own: v })} options={[...[4, 8].filter((x) => x < n).map((x) => ({ value: String(x), label: String(x) })), { value: "all", label: String(n) }]} />}
                <CsvButton name={`${c.symbol}-who-owns-it`} label="Who owns it" rows={own.owners} columns={[{ key: "o", header: "Owner", cell: (o) => o.name }, ...own.cols.map((q, i) => ({ key: q, header: `${q}, %`, cell: (o: (typeof own.owners)[number]) => o.values[i], csv: (o: (typeof own.owners)[number]) => o.values[i] ?? "" }))]} />
              </ViewControls></div>
            {cols.length > 1 ? <Bands bars cols={cols} bands={bands} label="Who owns it" say={(v) => `${v.toFixed(1)}%`} testId="co-owners-bands" />
              : <SplitBar label="Who owns it" parts={own.owners.map((o) => ({ id: o.key, name: o.name, value: o.last, text: `${o.last.toFixed(1)}%`, tint: OWNER_TINT[o.key] }))} />}
            <FigureTiles label="Each owner's share" cols={own.owners.length > 4 ? 6 : 4} tiles={[...own.owners].sort((a, b) => b.last - a.last).map((o) => ({ label: o.name, icon: "person", tint: OWNER_TINT[o.key], value: `${o.last.toFixed(1)}%`,
              note: <>{o.move != null && <span className={Math.abs(o.move) >= 0.05 ? (o.move > 0 ? "k-up" : "k-down") : undefined}>{Math.abs(o.move) >= 0.05 ? points(o.move) : "no change"}</span>}{inYear(o.name, o.move)}</> }))} />
            <p className="k-note" data-testid="owners-as-of">As of {own.cols[n - 1]}{holdersAge(own.cols[n - 1])}. Changes are {own.over}, in percentage points.{yearly?.note ? ` ${yearly.note}` : ""}{locked ? ` ${locked}` : ""}</p>
          </div>
        </Card>) : india && <Card className="viz-card" id="co-owners" label="Who owns it"><p className="k-small k-muted">No list of owners is stored for this company yet.</p></Card>}
      <Behind page="company-owners" title="More about its owners" rows={[
        { id: "co-holders", open: "wide", name: india ? "Named holders" : "Holders above 5%", what: "Named in the latest filing", body: () => india ? <NamedHoldersPanel symbol={c.symbol} wrap={(body, right) => <BehindPart label="Named holders" tools={right}>{body}</BehindPart>} /> : <BehindPart label="Holders above 5%"><UsOwnersCard symbol={c.symbol} /></BehindPart> },
        { id: "co-made", name: "How these figures are made", what: "Where they come from and how to read them", body: () => <HowMade><p><b>Who owns it.</b> {india ? "From the shareholding pattern the company files each quarter. Changes are in percentage points." : "From what owners and insiders file with the regulator."}</p></HowMade> },
      ]} />
    </>);
}

const PEER: { key: "pe" | "sales_growth" | "ebitda" | "net" | "ret"; name: string }[] = [{ key: "pe", name: "P/E" }, { key: "sales_growth", name: "Sales growth, 3 years" }, { key: "ebitda", name: "EBITDA margin" }, { key: "net", name: "Net margin" }, { key: "ret", name: "" }];
interface Line { id: string; name: string; means?: string; value: ReactNode; csv: string; place: ReactNode; range: string; of: string; group: string }

/** The table of key numbers, each on a line from lower to higher with the usual span (or the similar companies' own span) drawn on it. */
function KeyTable({ rows, vs, peers, ccy, industry, symbol, cols, head }: { rows: KeyRow[]; vs: string; peers: Peers | "wait" | "failed"; ccy: string; industry: string | null; symbol: string; cols: string; head: (cols: Column<Line>[], rows: Line[]) => ReactNode }) {
  const p = have(peers), lines: Line[] = vs === "peers"
    ? !p?.own ? [] : PEER.flatMap(({ key, name }) => {
      const mine = p.own![key], theirs = p.rows.map((r) => r[key]).filter((v): v is number => v != null), at = mine == null ? null : placeOn(mine, theirs);
      if (mine == null || !at) return [];
      const title = name || p.return_label, say = (v: number) => (key === "pe" ? v.toFixed(1) : `${v < 0 ? "−" : ""}${Math.abs(v).toFixed(1)}%`), mid = p.median?.[key], text = `${say(at.lo)} to ${say(at.hi)}`;
      return [{ id: key, name: title, means: TERMS[title], value: say(mine), csv: say(mine), place: <RangeMark at={at.at} from={at.from} to={at.to} says={`${title}: ${symbol} ${say(mine)}, similar companies ${text}`} />, range: text, of: mid != null && theirs.length > 1 ? `Middle one ${say(mid)}` : `${theirs.length} ${theirs.length === 1 ? "company" : "companies"}`, group: "" }];
    })
    : rows.map((r) => {
      const b = r.band, text = metricText(r.m, ccy), usual = b ? `${rangeFig(b.from, r.m.unit).replace(/%$/, "")} to ${rangeFig(b.to, r.m.unit)}` : "";
      return { id: r.id, name: r.name, means: TERMS[r.label], group: r.group, csv: text + (r.m.stale ? ` (stale, ${r.m.stale})` : ""), value: <b className="inv-metric-v">{text}{r.m.stale && <span className="k-note k-down inv-stale" data-testid="stale-mark"> stale, {r.m.stale}</span>}</b>,
        place: b ? <RangeMark at={b.pos} from={b.weak} to={b.strong} says={says(r, b, text, industry)} /> : null, range: usual, of: asOfWords(r.m, r.label) };
    });
  const all: Column<Line>[] = [
    { key: "m", header: "Measure", rowHeader: true, cell: (l) => <Term means={l.means}>{l.name}</Term>, csv: (l) => l.name },
    { key: "v", header: "Value", numeric: true, cell: (l) => l.value, csv: (l) => l.csv },
    { key: "r", header: "Lower to higher", cell: (l) => l.place, csv: null },
    { key: "u", header: vs === "peers" ? "Lowest to highest" : "Usual range", numeric: true, cell: (l) => <span className="k-muted">{l.range}</span>, csv: (l) => l.range },
    { key: "a", header: vs === "peers" ? "Among them" : "As of", wrap: true, cell: (l) => <span className="k-muted">{l.of}</span>, csv: (l) => l.of },
  ];
  return <>
    {head(all, lines)}
    {vs === "peers" && peers === "wait" ? <PictureWait high={220} label="Reading the similar companies" lines={3} />
      : vs === "peers" && !lines.length ? <p className="k-small k-muted" role="status">{p?.locked?.message ?? "No similar companies with these figures are stored for this company."}</p>
      : <div className="co-keys"><DataTable label="Key numbers" rows={lines} rowKey={(l) => l.id} columns={shownColumns(all, cols)} stack sort={false} /></div>}
    {vs === "peers" && p && p.rows.length > 0 && <p className="k-note">{p.basis_words.charAt(0).toUpperCase() + p.basis_words.slice(1)}: {p.rows.map((r) => r.name).join(", ")}.</p>}
  </>;
}
const says = (r: KeyRow, b: NonNullable<ReturnType<typeof bandPosition>>, text: string, industry: string | null) =>
  `${r.name} ${text}. Usual for large listed companies${b.scaled && industry ? ` in ${industry.toLowerCase()}` : ""}: ${rangeFig(b.from, r.m.unit)} to ${rangeFig(b.to, r.m.unit)}. The line runs from ${rangeFig(b.min, r.m.unit)} to ${rangeFig(b.max, r.m.unit)}.${b.beyond ? " The figure is beyond the usual scale, so the line is widened to hold it." : ""}`;
function RangeMark({ at, from, to, says: words }: { at: number; from: number; to: number; says: string }) {
  return <span className="co-mark" role="img" aria-label={words} title={words} data-in={at >= from && at <= to ? "" : undefined}><i style={span(from, to)} /><u style={span(at)} /></span>;
}
