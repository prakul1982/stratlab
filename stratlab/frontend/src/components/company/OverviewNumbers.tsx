import { useEffect, useMemo, useState, type CSSProperties, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { api } from "../../lib/api";
import { useApp } from "../../lib/app";
import type { Peers, Shareholding as HoldingHistory, Statements } from "../../lib/companyTables";
import { asOfWords, keyRows, MEASURE_NAME, measuresOf, moneyScale, ownersOf, placeOn, quartersOf, splitKeys, yearsOf, type KeyRow, type Measure } from "../../lib/companyView";
import { fmtDate } from "../../lib/format";
import { HELP } from "../../lib/help";
import { metricText, type Company, type Region } from "../../lib/research";
import { TYPED, useViewState } from "../../lib/viewState";
import { bandPosition } from "../../lib/bands";
import { Info } from "../ui";
import { Card, CardHead, CsvButton, DataTable, PlanNote, Term, type Column } from "../kit";
import { ReportScope } from "../kit/ReportFigure";
import { MetricsGrid, QuarterTable, rangeFig, Shareholding, TERMS } from "../Research";
import { Bands, Behind, BehindPart, ColumnPick, FigureStrip, HowMade, Key, PairBars, type PairBar, parseCustom, Pick, PictureWait, shownColumns, ViewControls } from "../viz";
import "./overview.css";

/* A company's Overview, its key numbers (the owner's pick 42): sales and profit period by period beside who owns it, a strip of the figures that have no usual range, and every
 * other key number on the range that is usual for it. The same for every company from its own figures: what a company doesn't have is left out (US companies file no split of
 * their owners, so the bars take the card's width). The tables these pictures are drawn from are closed under them. */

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
const asWide = (share: number): CSSProperties => ({ flexGrow: share });
const span = (from: number, to?: number): CSSProperties => ({ left: `${from}%`, ...(to == null ? {} : { width: `${Math.max(1, to - from)}%` }) });

const TONE: Record<string, string> = { promoters: "ink", diis: "blue", fiis: "gold", government: "orange", public: "flat", others: "sand" };
const VIEW = { per: "quarters", basis: "", measure: "net", n: "all", vs: "usual", group: "", cols: "" };
const ALLOWED = { per: ["quarters", "years"], basis: ["", "consolidated", "standalone"], measure: ["net", "op", "margin"], n: ["4", "8", "5", "10", "all", TYPED], vs: ["usual", "peers"] };
const points = (v: number) => `${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v).toFixed(1)} ${Math.abs(v).toFixed(1) === "1.0" ? "point" : "points"}`;

export function OverviewNumbers({ c, region, deepTo, read }: { c: Company; region: Region; /** the full analysis's address */ deepTo: string; /** the written read, drawn when its row is opened */ read: () => ReactNode }) {
  const { me } = useApp(), paid = !!me && me.plan !== "free", india = region === "IN", base = `/research/company/${region}/${encodeURIComponent(c.symbol)}`;
  const { view, set, reset } = useViewState("company-overview", VIEW, ALLOWED);
  const first = useStored<Statements>(`${base}/statements`), other = useStored<Statements>(view.basis && have(first)?.full && have(first)!.basis !== view.basis && have(first)!.bases.includes(view.basis) ? `${base}/statements?basis=${view.basis}` : null);
  const st = other === "wait" ? have(first) : have(other) ?? have(first);
  const hold = useStored<HoldingHistory>(india ? `${base}/shareholding` : null), peers = useStored<Peers>(view.vs === "peers" ? `${base}/peers` : null);
  const bases = st?.full ? st.bases : [];
  // a paying reader's twelve quarters come with the stored statements: their place is held rather than eight bars redrawn as twelve
  const waiting = first === "wait" && paid;

  const quarters = useMemo(() => quartersOf(c, st), [c, st]), years = useMemo(() => yearsOf(c, st), [c, st]);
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
  const lossy = shown.some((p) => ((measure === "op" ? p.op : p.net) ?? 0) < 0), title = `${name(measure).replace(" and net profit", " and profit")}, ${per === "years" ? "each year" : "each quarter"}`;
  const own = useMemo(() => ownersOf(c, have(hold)), [c, hold]);

  const industry = c.industry ?? (c.bank ? "bank" : null), rows = useMemo(() => keyRows(c.metrics, industry), [c.metrics, industry]), { strip, table, none } = useMemo(() => splitKeys(rows), [rows]);
  const groups = [...new Set(table.map((r) => r.group))], group = groups.includes(view.group) ? view.group : "";
  const ccy = c.currency || (india ? "INR" : "USD");
  const changed = (["per", "basis", "measure", "n"] as const).some((k) => view[k] !== VIEW[k]), tableChanged = (["vs", "group", "cols"] as const).some((k) => view[k] !== VIEW[k]);
  const drawn = bars.length > 1;

  return (
    <>
      <Card className="viz-card" id="co-numbers" label="Key numbers">
        {(waiting || drawn || own) && (
          <div className={own ? "viz-sides" : undefined}>
            <div className="viz-part">
              <div className="viz-headline"><h2>{drawn ? title : "Sales and profit"}</h2>
                <ViewControls>
                  {quarters.length > 1 && years.length > 1 && <Pick label="Show" value={per} onChange={(v) => set({ per: v, n: "all" })} options={[{ value: "quarters", label: "Quarters" }, { value: "years", label: "Years" }]} />}
                  {all.length > 2 && <Pick label={per === "years" ? "Years" : "Quarters"} value={view.n} onChange={(v) => set({ n: v })} options={steps} custom={{ kind: "number", min: 2, max: all.length, step: 1 }} />}
                  {bases.length > 1 && <Pick label="Basis" value={view.basis || st!.basis} onChange={(v) => set({ basis: v === have(first)?.basis ? "" : v })} options={bases.map((b) => ({ value: b, label: b === "standalone" ? "Standalone" : "Consolidated" }))} />}
                  {can.length > 1 && <Pick label="Measure" value={measure} onChange={(v) => set({ measure: v })} options={can.map((m) => ({ value: m, label: name(m) }))} />}
                  {changed && <button type="button" className="viz-reset" onClick={() => reset(["per", "basis", "measure", "n"])}>Reset</button>}
                </ViewControls></div>
              {waiting ? <PictureWait high={300} label="Reading the quarters" /> : drawn ? <>
                <PairBars bars={bars} label={title} solo={measure === "margin"} testId="co-bars" />
                {measure !== "margin" && <Key items={[{ tone: "flat", shape: "bar", text: `${salesWord}, ${money.words}` }, { tone: "up", shape: "bar", text: measure === "op" ? opWord : profitWord }, ...(lossy ? [{ tone: "down" as const, shape: "bar" as const, text: "Loss" }] : [])]} />}
                {measure === "margin" && <Key items={[{ tone: "ink", shape: "bar", text: `${marginWord}, of each 100 of sales` }]} />}
              </> : <p className="k-small k-muted">No quarter or year of sales is stored for this company yet.</p>}
            </div>
            {own && <Who own={own} more={have(hold)?.locked?.message} />}
          </div>)}
        <FigureStrip label={`${c.name}: figures with no usual range`} figures={strip.map((r) => ({ label: r.name, value: metricText(r.m, ccy), note: asOfWords(r.m, r.label).replace(/^A year$/, "a year"), tone: r.m.unit === "%±" ? (r.m.value! > 0 ? "up" : r.m.value! < 0 ? "down" : undefined) : undefined }))} />
        {table.length > 0 && (
          <div className="viz-part" data-testid="key-numbers">
            <ReportScope section="Key numbers" source={`The company's reported figures and the latest price${c.numbers_at ? `, worked out ${fmtDate(c.numbers_at)}` : ""}`}>
              <KeyTable rows={table.filter((r) => !group || r.group === group)} vs={view.vs} peers={peers} ccy={ccy} industry={industry} symbol={c.symbol} cols={view.cols}
                head={(cols, csvRows) => (
                  <div className="viz-headline"><h2>Key numbers, against {view.vs === "peers" ? "similar companies" : "the usual range"} <Info>{HELP.researchMetrics}</Info></h2>
                    <ViewControls label="What the table shows">
                      <Pick label="Compare with" value={view.vs} onChange={(v) => set({ vs: v })} options={[{ value: "usual", label: "Usual range" }, { value: "peers", label: "Similar companies" }]} />
                      {groups.length > 1 && view.vs === "usual" && <Pick label="Group" value={group} onChange={(v) => set({ group: v })} options={[{ value: "", label: "All" }, ...groups.map((g) => ({ value: g, label: g }))]} />}
                      <ColumnPick all={cols} value={view.cols} onChange={(v) => set({ cols: v })} />
                      <CsvButton name={`${c.symbol}-key-numbers`} label="Key numbers" columns={shownColumns(cols, view.cols)} rows={csvRows} />
                      {tableChanged && <button type="button" className="viz-reset" onClick={() => reset(["vs", "group", "cols"])}>Reset</button>}
                    </ViewControls></div>)} />
            </ReportScope>
            {none.length > 0 && <p className="k-note" data-testid="no-figure">{none.map((r) => `${r.name}: ${r.m.text && r.m.text !== "n/m" ? `${r.m.text.replace(/^n\/m \((.*)\)$/, "no figure, $1")}. ` : "no figure. "}${r.m.note ?? ""}`.trim()).join(" ")}</p>}
          </div>)}
      </Card>
      <Behind page="company-overview" rows={[
        !!c.quarters?.cols.length && { id: "co-quarters", open: "main", name: "Last quarters", count: c.quarters.cols.length, what: `${salesWord}, net profit and margin, to ${c.quarters.cols[c.quarters.cols.length - 1]}`, body: () => <BehindPart label="Last quarters"><QuarterTable q={c.quarters!} bank={!!c.bank} /></BehindPart> },
        !!c.shareholding?.rows.length && { id: "co-owners", open: "side", name: "Who owns it", count: c.shareholding.rows.length, what: `Each holder group's share, and its change in a year, ${c.shareholding.as_of}`, body: () => (
          <BehindPart label="Who owns it"><Card><CardHead title="Who owns it" info={HELP.researchHolding} /><Shareholding s={c.shareholding!} /></Card></BehindPart>) },
        { id: "co-every", name: "Every key number", count: rows.length, what: "In groups, with what each is counted over, its notes and what each term means", testId: "every-number", body: () => (
          <BehindPart label="Every key number" tools={<Link className="link k-small" to={deepTo}>10 years in the full analysis</Link>}>
            <ReportScope section="Key numbers" source={`The company's reported figures and the latest price${c.numbers_at ? `, worked out ${fmtDate(c.numbers_at)}` : ""}`}><MetricsGrid groups={c.metrics} currency={ccy} industry={industry} /></ReportScope></BehindPart>) },
        { id: "co-ai", name: "AI read", what: "What the numbers on this page say, written out, with ideas to test", testId: "ai-row", body: () => <BehindPart label="AI read">{read()}</BehindPart> },
        { id: "co-made", name: "How these figures are made", what: "Where they come from and how to read them", body: () => (
          <HowMade>
            <p><b>Sales and profit.</b> The company's own reported results. {st?.profit_note ?? c.quarters?.note ?? ""} A loss hangs under the line.</p>
            {own && <p><b>Who owns it.</b> From the quarterly shareholding pattern the company files. Changes are in percentage points.</p>}
            <p><b>The usual range.</b> Where that measure usually stands for large listed companies, a rule of thumb of ours and not this company's own history; a few industries have a range of their own. The mark is this company, blue where it stands outside the range. Outside isn't good or bad by itself.</p>
            <p><b>Similar companies.</b> Companies in the same line of business nearest in size; the bar runs from the lowest of them to the highest.</p>
          </HowMade>) },
      ]} />
      {/* under the closed rows, so nothing the reader is at moves when it arrives */}
      {st?.locked && <PlanNote>{st.locked.message}</PlanNote>}
    </>
  );
}

/** Who owned it, quarter by quarter, and each kind of owner's share now with how far it has moved. With the latest quarter alone, the list by itself. */
function Who({ own, more }: { own: NonNullable<ReturnType<typeof ownersOf>>; /** what a plan adds to it */ more?: string }) {
  const last = own.cols[own.cols.length - 1], top = [...own.owners].sort((a, b) => b.last - a.last);
  return (
    <div className="viz-part" data-testid="co-who">
      <div className="viz-headline"><h2>Who owns it <Info>{HELP.researchHolding}</Info></h2><span className="k-note">{last}</span></div>
      {own.cols.length > 1 && <Bands cols={own.cols} bands={own.owners.map((o) => ({ id: o.key, name: o.name, values: o.values, tone: TONE[o.key] }))} label="Who owns it" say={(v) => `${v.toFixed(1)}%`} testId="co-owners-bands" />}
      {own.cols.length === 1 && <div className="co-owned" aria-hidden="true">{own.owners.map((o) => <i key={o.key} data-tone={TONE[o.key]} style={asWide(o.last)} />)}</div>}
      <ul className="viz-owner" aria-label="Each owner's share">
        {top.map((o) => <li key={o.key} data-tone={TONE[o.key]}><i aria-hidden="true" /><span>{o.name}</span><b>{o.last.toFixed(1)}%</b><span className={o.move && Math.abs(o.move) >= 0.05 ? (o.move > 0 ? "k-up" : "k-down") : "k-muted"}>{o.move == null ? "" : Math.abs(o.move) >= 0.05 ? points(o.move) : "no change"}</span></li>)}
      </ul>
      <p className="k-note">Changes are {own.over}.{more ? ` ${more}` : ""}</p>
    </div>
  );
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
