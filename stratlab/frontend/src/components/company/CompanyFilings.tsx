import { useEffect, useMemo, useState, type CSSProperties, type ReactNode } from "react";
import { useSearchParams } from "react-router-dom";
import { companyLoader } from "../../charts/price/lazy";
import { api } from "../../lib/api";
import { bodyAfter } from "../../lib/filingText";
import { daysOf, isoDay, lanesOf, periodOf, SERIOUS, seriousFits, sevTone, within, yearTitle, type YearEvent } from "../../lib/filingsYear";
import { fmtDate, inrCompact, price, safeHref, signed } from "../../lib/format";
import { monthName, type FundMoves } from "../../lib/funds";
import { filerName } from "../../lib/themeFormat";
import type { Company, InsiderRow, Region } from "../../lib/research";
import type { Figure } from "../../lib/viz";
import { TYPED, useViewState } from "../../lib/viewState";
import { BizUpdatesPanel } from "../BizUpdates";
import { CompanyLinksPart } from "../CompanyLinks";
import { CompanyActions } from "../CorpActions";
import { DealsPanel, type Deal, type DealsReport } from "../Deals";
import { DocSearchLink } from "../DocSearchLink";
import { SevBadge, SummaryLine, type FilingItem, type FilingReport, type Severity } from "../Filings";
import { FundMovesPanel } from "../FundMoves";
import { Badge, Card, CardHead, DataTable, ErrorState, Signed, type Column } from "../kit";
import { isQuarterEnd, NamedHoldersPanel, quarterEnd, type CompanyHolders } from "../NamedHolders";
import { UsOwnersCard, type UsOut } from "../UsFilings";
import { AxisBars, Behind, BehindPart, ColumnPick, EventLanes, FigureStrip, filterChips, FilterBar, FindBox, HowMade, Key, PartTabs, partProps, Pick, PictureWait, shownColumns } from "../viz";
import "./filings.css";

/* What a company files and who moved in it (the owner's pick 44): a year of filings and deals as marks under its share price, then who holds it and which funds moved; the filings
 * themselves in a closed row. Business updates, holders, funds, deals and corporate actions are one press away on the line of tabs, each as it was. The same for an Indian and a US
 * company from what each files: a picture without figures is left out. */

type Got<T> = T | "wait" | "failed";
/** One read of the page's; a failure says so where it matters and leaves the rest standing. */
function useRead<T>(path: string | null, tries = 0): Got<T> {
  const [got, setGot] = useState<{ key: string; v: T | "failed" } | null>(null), key = `${path}|${tries}`;
  useEffect(() => {
    if (!path) return;
    let live = true;
    api<T>(path).then((v) => live && setGot({ key, v })).catch(() => live && setGot({ key, v: "failed" }));
    return () => { live = false; };
  }, [path, key]);
  return !path ? "failed" : got?.key === key ? got.v : "wait";
}
const have = <T,>(x: Got<T>): T | null => (x === "wait" || x === "failed" ? null : x);
const wide = (pct: number): CSSProperties => ({ width: `${Math.max(0.8, Math.min(100, pct))}%` });

const PARTS: Record<Region, { value: string; label: string; short?: string }[]> = {
  IN: [{ value: "filings", label: "Filings" }, { value: "business-updates", label: "Business updates", short: "Updates" }, { value: "named-holders", label: "Named holders", short: "Holders" }, { value: "fund-moves", label: "Mutual funds", short: "Funds" },
    { value: "deals", label: "Deals" }, { value: "corporate-actions", label: "Corporate actions", short: "Actions" }],
  US: [{ value: "filings", label: "Filings" }, { value: "us-owners", label: "Holders above 5%", short: "Holders" }, { value: "insiders", label: "Insider trades", short: "Insiders" }, { value: "corporate-actions", label: "Corporate actions", short: "Actions" }],
};
/** The tab a link into this view names, then the one in the address, then the filings. */
export const filesTab = (region: Region, part: string, at: string | null) => { const all = PARTS[region].map((p) => p.value); return all.includes(part) ? part : at && all.includes(at) ? at : "filings"; };

export function CompanyFilings({ c, region, part }: { c: Company; region: Region; /** what the address's # names */ part: string }) {
  const [params, setParams] = useSearchParams(), [named, setNamed] = useState(part);
  useEffect(() => { if (part) setNamed(part); }, [part]);
  const tab = filesTab(region, named, params.get("files"));
  const go = (v: string) => { setNamed(""); setParams((p) => { const q = new URLSearchParams(p); if (v === "filings") q.delete("files"); else q.set("files", v); return q; }, { replace: true, preventScrollReset: true }); };
  const wrap = (title: string, id: string, info: string) => (body: ReactNode, right?: ReactNode) => <Card id={id}><CardHead title={title} info={info} actions={right} />{body}</Card>;
  const items = PARTS[region].filter((p) => (p.value !== "insiders" || !!c.insider?.rows.length) && (!c.delisted || !["fund-moves", "us-owners"].includes(p.value)));
  return (
    <div className="k-stack">
      <PartTabs id="cf" label={`${c.name}: filings and deals`} value={tab} onChange={go} items={items} />
      <div className="viz-tabpart" {...partProps("cf", tab)}>
        {tab === "filings" && <FilingsYear key={`${region}:${c.symbol}`} c={c} region={region} />}
        {tab === "business-updates" && <BizUpdatesPanel symbol={c.symbol} wrap={wrap("Business updates", "business-updates",
          "Monthly or quarterly numbers the company files between results (sales volumes, deposits and advances, and the like), copied from its own filing with the line and page each comes from.")} />}
        {tab === "named-holders" && <NamedHoldersPanel symbol={c.symbol} wrap={wrap("Named holders", "named-holders",
          "From the latest quarterly shareholding pattern: the promoter group's members and every public holder above 1%, with the change since the quarter before.")} />}
        {/* feat207mf: the mutual funds read that hold it, and which added shares or cut them last month */}
        {tab === "fund-moves" && <FundMovesPanel symbol={c.symbol} wrap={wrap("Mutual funds that added or cut it", "fund-moves",
          "From the fund houses' monthly portfolios StratLab reads: each fund's stake at the last month-end, and the change in shares since the month before.")} />}
        {tab === "deals" && <>
          <Card id="deals"><CardHead title="Deals and insider trades"
            info="Who bought or sold, from exchange disclosures: promoters', directors' and key staff's own trades and pledges, holders crossing 5% and moving 2% at a time (substantial acquisitions), and bulk and block deals with the named client." /><DealsPanel symbol={c.symbol} /></Card>
          {!!c.insider?.rows.length && <Insiders c={c} region={region} />}</>}
        {tab === "us-owners" && <UsOwnersCard symbol={c.symbol} />}
        {tab === "insiders" && <Insiders c={c} region={region} />}
        {tab === "corporate-actions" && <Card id="corporate-actions"><CardHead title="Corporate actions"
          info="Dividends, bonus issues, splits, buybacks and rights issues, with ex-dates and record dates, as the company announced them." /><CompanyActions region={region} symbol={c.symbol} /></Card>}
      </div>
    </div>
  );
}

/** Shares bought or sold by the company's own directors and officers, as they filed it. */
function Insiders({ c, region }: { c: Company; region: Region }) {
  const ins = c.insider!, ccy = c.currency || (region === "IN" ? "INR" : "USD");
  return (
    <Card id="insiders">
      <CardHead title="Insider trades" info="Shares bought or sold by the company's own directors and officers, from filings." />
      {/* the net is the sum of exactly the rows below, grouped as the company's market writes numbers */}
      {/* Release 225: only market purchases and sales count in it */}
      <p className="k-small k-muted">{ins.trades === 0 ? "None of the changes below was a purchase or sale in the market."
        : <>Net <Signed value={ins.net} fmt={(v) => signed(Math.round(v), 0, region)} /> shares {ins.trades == null ? `over the ${ins.rows.length} filing${ins.rows.length === 1 ? "" : "s"} below`
          : `from the ${ins.trades} market purchase${ins.trades === 1 ? "" : "s"} or sale${ins.trades === 1 ? "" : "s"} among the ${ins.rows.length} changes below`}</>}</p>
      <DataTable label="Insider trades" rows={ins.rows} rowKey={(t) => `${t.name}-${t.date}-${t.change}`}
        columns={[{ key: "n", header: "Name", rowHeader: true, wrap: true, cell: (t) => filerName(t.name) },
          ...(ins.rows.some((t) => t.what) ? [{ key: "w", header: "What", wrap: true, cell: (t: InsiderRow) => t.what ?? "–" }] : []),
          { key: "c", header: "Shares", numeric: true, cell: (t) => <Signed value={t.change} fmt={(v) => signed(v, 0, region)} /> },
          ...(ins.rows.some((t) => t.price) ? [{ key: "p", header: "Price", numeric: true, cell: (t: InsiderRow) => (t.price ? price(t.price, ccy) : "–") }] : []),
          { key: "d", header: "Date", numeric: true, cell: (t) => (t.date ? fmtDate(t.date) : "–") }]} />
    </Card>
  );
}

const VIEW = { fperiod: "365", fkind: "", fsev: "", ffind: "", fcols: "" };
const ALLOWED = { fperiod: ["365", "180", "90", "30", TYPED], fsev: SERIOUS.map((s) => s.value) };
const PERIODS = [{ value: "365", label: "Last 12 months" }, { value: "180", label: "Last 6 months" }, { value: "90", label: "Last 90 days" }, { value: "30", label: "Last 30 days" }];
const PLEDGE = "Shares pledged or released";
const count = (n: number, one: string, more = `${one}s`) => `${n.toLocaleString("en-IN")} ${n === 1 ? one : more}`;

interface Row { id: string; day: string; label: string; severity: Severity; subject: string; text: string; copies: number; url: string | null }
interface Candles { currency?: string; candles: { t: string; c: number }[] }
/** The year's daily closes: the read the card at the top of the page already made (charts/price/lazy keeps it). */
function useYear(c: Company, region: Region): Got<Candles> {
  const [got, setGot] = useState<Got<Candles>>("wait");
  useEffect(() => {
    if (c.delisted) return setGot("failed");
    let live = true;
    companyLoader(region, c.symbol)("1d", { range: "1y" }).then((a) => live && setGot(a as Candles)).catch(() => live && setGot("failed"));
    return () => { live = false; };
  }, [region, c.symbol, c.delisted]);
  return got;
}

function FilingsYear({ c, region }: { c: Company; region: Region }) {
  const india = region === "IN", sym = encodeURIComponent(c.symbol), [tries, setTries] = useState(0);
  const { view, set, reset } = useViewState("company-filings", VIEW, ALLOWED, ["ffind"]);
  const rep = useRead<FilingReport>(india ? `/research/filings/${sym}` : null, tries), us = useRead<UsOut>(india ? null : `/research/us-company/${sym}`, tries);
  const deals = useRead<DealsReport>(india ? `/research/deals/${sym}` : null), hold = useRead<CompanyHolders>(india ? `/research/holders/${sym}` : null), funds = useRead<FundMoves>(india && !c.delisted ? `/research/fund-moves/${sym}` : null);
  const chart = useYear(c, region);
  const main = india ? rep : us, today = isoDay(Date.now());

  const rows = useMemo((): Row[] => (india
    ? (have(rep)?.items ?? []).map((i: FilingItem) => ({ id: i.id, day: i.at.slice(0, 10), label: i.label, severity: i.severity, subject: i.subject, text: bodyAfter(i.subject, i.text) ?? "", copies: i.copies ?? 1, url: i.url }))
    : (have(us)?.flags.items ?? []).map((i) => ({ id: i.id, day: i.at.slice(0, 10), label: i.label, severity: i.severity, subject: i.subject, text: "", copies: 1, url: i.url }))).sort((a, b) => b.day.localeCompare(a.day)), [india, rep, us]);
  const period = useMemo(() => periodOf(view.fperiod, today), [view.fperiod, today]), kinds = [...new Set(rows.map((r) => r.label))].sort(), kind = kinds.includes(view.fkind) ? view.fkind : "", find = view.ffind.trim().toLowerCase();
  const shown = useMemo(() => rows.filter((r) => within(r.day, period) && (!kind || r.label === kind) && seriousFits(view.fsev, r.severity) && (!find || `${r.label} ${r.subject} ${r.text}`.toLowerCase().includes(find))), [rows, period, kind, view.fsev, find]);

  // what happened, as marks: the filings the reader's filters keep, a US company's 5% holders, and the trades on the price itself
  const events = useMemo((): YearEvent[] => [
    ...shown.map((r) => ({ id: r.id, day: r.day, tone: sevTone(r.severity), kind: r.label, text: r.subject, url: r.url })),
    ...(kind || view.fsev || find ? [] : [
      ...(have(us)?.holders.items ?? []).map((h) => ({ id: `h${h.id}`, day: h.at.slice(0, 10), tone: "flat" as const, kind: "Holders above 5%", text: `${h.holder ?? "A holder"}${h.pct == null ? "" : `, ${h.pct.toFixed(2)}%`} (${h.label})`, url: h.url })),
      ...(have(deals)?.items ?? []).filter((d) => !["bought", "sold"].includes(d.side)).map((d) => ({ id: `d${d.id}`, day: d.date.slice(0, 10), tone: "gold" as const, kind: PLEDGE, text: dealText(d), url: d.url })),
    ]),
  ].filter((e) => within(e.day, period)), [shown, us, deals, period, kind, view.fsev, find]);
  const trades = useMemo((): YearEvent[] => [
    ...(have(deals)?.items ?? []).filter((d) => ["bought", "sold"].includes(d.side) && d.mode === "market").map((d) => ({ id: `t${d.id}`, day: d.date.slice(0, 10), tone: d.side === "bought" ? "up" as const : "down" as const, kind: d.label, text: dealText(d), url: d.url, trade: true })),
    ...(india ? [] : (c.insider?.rows ?? []).filter((t) => t.date && t.change).map((t, i) => ({ id: `i${i}`, day: t.date!, tone: t.change > 0 ? "up" as const : "down" as const, kind: "Insider trade", text: `${filerName(t.name)} ${t.change > 0 ? "added" : "sold or gave up"} ${Math.abs(t.change).toLocaleString("en-US")} shares`, url: null, trade: true }))),
  ].filter((e) => within(e.day, period)), [deals, c.insider, period, india]);
  const days = useMemo(() => daysOf(period), [period]);
  const line = useMemo(() => { const l = (have(chart)?.candles ?? []).map((x) => ({ day: x.t.slice(0, 10), v: x.c })).filter((x) => within(x.day, period)); return l.length > 1 ? l : null; }, [chart, period]);
  const lanes = useMemo(() => lanesOf(events), [events]);
  const ccy = have(chart)?.currency ?? c.currency ?? (india ? "INR" : "USD"), hi = line ? Math.max(...line.map((p) => p.v)) : 0, lo = line ? Math.min(...line.map((p) => p.v)) : 0;
  const waiting = main === "wait" || chart === "wait" || deals === "wait";
  const tones = new Set([...events, ...trades].map((e) => `${e.trade ? "t" : ""}${e.tone}`)), title = yearTitle(period, trades.length || india ? "filings and deals" : "filings", waiting || !!line);

  const reset3 = () => reset(["fperiod", "fkind", "fsev", "ffind"]);
  const all: Column<Row>[] = [
    { key: "d", header: "Date", sortValue: (r) => r.day, cell: (r) => fmtDate(r.day), csv: (r) => r.day },
    { key: "k", header: "Kind", wrap: true, sortValue: (r) => r.label, cell: (r) => <SevBadge s={r.severity} label={r.label} />, csv: (r) => r.label },
    { key: "s", header: "What it says", rowHeader: true, wrap: true, cell: (r) => <>{r.subject}{r.copies > 1 && <span className="k-note" data-testid="filing-copies">, listed {r.copies} times by the exchange</span>}{r.text && <span className="k-sub-line inv-clamp" title={r.text}>{r.text}</span>}</>, csv: (r) => [r.subject, r.text].filter(Boolean).join(": ") },
    { key: "h", header: "How serious", sortValue: (r) => ({ red: 0, amber: 1, info: 2 })[r.severity], cell: (r) => SERIOUS.find((s) => s.value === r.severity)!.label.replace(/s$/, ""), csv: (r) => SERIOUS.find((s) => s.value === r.severity)!.label.replace(/s$/, "") },
    { key: "u", header: "Filing", cell: (r) => (r.url ? <a className="link" href={safeHref(r.url)} target="_blank" rel="noopener noreferrer" aria-label={`Filing: ${r.subject}, ${fmtDate(r.day)}`}>Filing</a> : "–"), csv: (r) => r.url },
  ];
  const cols = shownColumns(all, view.fcols, ["h"]);

  return (
    <>
      <FilterBar label="Filings shown" onReset={reset3} end={<DocSearchLink region={region} symbol={c.symbol} />}
        chips={filterChips([{ label: "Period", value: view.fperiod, fallback: "365", options: PERIODS, onRemove: () => set({ fperiod: "365" }) }, { label: "Kind", value: kind, onRemove: () => set({ fkind: "" }) },
          { label: "How serious", value: view.fsev, options: SERIOUS, onRemove: () => set({ fsev: "" }) }, { label: "Find", value: view.ffind, onRemove: () => set({ ffind: "" }) }])}>
        <Pick label="Period" value={view.fperiod} fallback="365" onChange={(v) => set({ fperiod: v })} options={PERIODS} custom={{ kind: "dates", min: isoDay(Date.now() - 366 * 86_400_000), max: today }} />
        <Pick label="Kind" value={kind} fallback="" onChange={(v) => set({ fkind: v })} options={[{ value: "", label: "All kinds" }, ...kinds.map((k) => ({ value: k, label: k }))]} />
        <Pick label="How serious" value={view.fsev} fallback="" onChange={(v) => set({ fsev: v })} options={SERIOUS} />
        <FindBox label="Find in filings" value={view.ffind} onChange={(v) => set({ ffind: v })} />
      </FilterBar>

      <Card className="viz-card" id="co-year" label="Filings and deals over the year">
        {main === "failed" ? <div className="viz-part"><ErrorState title="The filings couldn't be read" action={{ label: "Try again", onClick: () => setTries((n) => n + 1) }}>The exchange's list didn't answer just now.</ErrorState></div> : <>
          <div className="viz-part">
            <div className="viz-headline"><h2>{title}</h2></div>
            {waiting ? <PictureWait high={330} label="Reading the filings and the share price" /> : <>
              {events.length + trades.length > 0 || line ? <EventLanes days={days} line={line} trades={trades} lanes={lanes} testId="filings-year"
                label={`${title}: ${count(shown.length, "filing")}${trades.length ? `, ${count(trades.length, "purchase or sale", "purchases and sales")}` : ""}, ${fmtDate(period.from)} to ${fmtDate(period.to)}. ${lanes.map((l) => `${l.name} ${l.events.length}`).join(", ")}.`}
                facts={["Share price", `Highest close ${price(hi, ccy)}`, `Lowest close ${price(lo, ccy)}`]}
                tip={(e) => <><b>{fmtDate(e.day)}</b><span>{e.kind}</span><span>{e.text}</span></>}
                link={(e) => (safeHref(e.url ?? "") ? <a className="link" href={safeHref(e.url!)} target="_blank" rel="noopener noreferrer">{e.trade ? "Disclosure" : "Filing"}</a> : null)} />
                : <p className="k-small k-muted" role="status">Nothing filed in these days that fits the filters.</p>}
              {events.length + trades.length === 0 && line && <p className="k-small k-muted" role="status">{rows.length ? "No filing in these days fits the filters." : india ? "No filing is listed for this company in the last year." : "No flagged filing in the last year."}</p>}
              <Key items={[...(tones.has("flat") ? [{ tone: "muted" as const, text: india ? "Routine" : "A holder's filing or a routine one" }] : []), ...(tones.has("gold") ? [{ tone: "gold" as const, text: "Worth a look" }] : []),
                ...(tones.has("down") || tones.has("tdown") ? [{ tone: "down" as const, text: tones.has("down") && tones.has("tdown") ? "Red flag, or a holder sold" : tones.has("down") ? "Red flag" : "A holder sold" }] : []), ...(tones.has("tup") ? [{ tone: "up" as const, text: "A holder bought" }] : [])]} />
            </>}
          </div>
          <FigureStrip label={`${c.name}: filings in figures`} figures={india ? inFigures(have(rep), have(deals), have(funds)) : usFigures(have(us), c, rows)} />
          {india && <Beside hold={have(hold)} funds={have(funds)} />}
          {!india && (have(us)?.holders.items.some((h) => h.pct != null) || !!c.insider?.rows.length) && <BesideUs us={have(us)} c={c} />}
        </>}
      </Card>

      <Behind page="company-filings" rows={[
        { id: "filings", open: "wide", name: india ? "Filings" : "Flagged filings", count: main === "wait" ? null : shown.length, what: india ? "Every filing in the days picked, newest first, with its document" : "Form 8-K items worth a look, newest first, with the filing", testId: india ? undefined : "us-filings",
          csv: { name: `${c.symbol}-filings`, label: "Filings", columns: all, rows: shown },
          body: () => (
            <BehindPart label="Filings" tools={<ColumnPick all={all} extra={["h"]} value={view.fcols} onChange={(v) => set({ fcols: v })} />}
              info={india ? "From the company's filings with the exchange. Labels come from fixed keyword rules on each filing's subject; open the filing to read it. Not advice." : have(us)?.note}>
              {india && have(rep) && <><SummaryLine s={have(rep)!.summary} />
                {have(rep)!.summary.flags.length > 1 && <div className="k-row">{have(rep)!.summary.flags.map((f) => <Badge key={f.category} tone="plain" dot={false}>{f.label} ×{f.count}</Badge>)}</div>}</>}
              {!india && have(us) && (have(us)!.flags.total === 0
                ? <p className="k-small k-muted">No flagged Form 8-K item in the last 12 months{have(us)!.flags.as_of ? `, read through ${fmtDate(have(us)!.flags.as_of)}` : ""}. Only items such as a bankruptcy, a delisting notice, an auditor or officer change, or a material agreement are flagged; ordinary filings are not listed.</p>
                : <p className="k-small">{have(us)!.flags.total} flagged Form 8-K item{have(us)!.flags.total === 1 ? "" : "s"} in the last 12 months.</p>)}
              {main !== "wait" && rows.length > 0 && <DataTable label={india ? "Filings" : "Flagged Form 8-K items, newest first"} rows={shown} rowKey={(r) => r.id} columns={cols} stack empty="No filing fits the filters." />}
              {main !== "wait" && !rows.length && india && <p className="k-small k-muted">No filing is listed for this company in the last year.</p>}
            </BehindPart>) },
        ...(c.delisted ? [] : [{ id: "customers-suppliers", name: "Customers and suppliers", what: "Who its filings name, and whose filings name it, word for word", body: () => <CompanyLinksPart region={region} symbol={c.symbol} /> }]),
        { id: "co-filings-made", name: "How these figures are made", what: "Where they come from and what each mark means", body: () => (
          <HowMade>
            <p><b>Filings.</b> {india ? "What the company told the exchange: fund raises, pledges, resignations, defaults, regulator action, rating changes, results and calls. The exchange's list is read over the last year." : "Form 8-K items worth a look and the filings of anyone who holds more than 5%, from the SEC's lists, read each evening."}</p>
            <p><b>How serious.</b> A red flag and a filing worth a look are marked by fixed rules on its subject, never by an opinion of the company. Routine is everything else.</p>
            <p><b>On the price.</b> {india ? "Purchases and sales in the open market by promoters, insiders and large holders, and bulk and block deals, as they were disclosed, on the day of the trade." : "Shares the company's own directors and officers reported adding or giving up, on the day of the change."}</p>
            {india && <p><b>Funds.</b> The fund houses' monthly portfolios StratLab reads. A move is in shares, so a price change alone never shows as one.</p>}
          </HowMade>) },
      ]} />
    </>
  );
}

const VERB: Record<Deal["side"], string> = { bought: "bought", sold: "sold", pledged: "pledged", released: "released from a pledge", invoked: "lost to a pledge" };
const dealText = (d: Deal) => `${d.who} ${VERB[d.side]}${d.qty == null ? "" : ` ${Math.round(d.qty).toLocaleString("en-IN")} shares`}${d.value ? `, ${inrCompact(d.value)}` : ""}`;

function inFigures(rep: FilingReport | null, deals: DealsReport | null, funds: FundMoves | null): Figure[] {
  const big = deals?.items.filter((d) => d.kind === "bulk" || d.kind === "block") ?? [], n = funds?.counts ?? {}, look = rep?.items.filter((i) => i.severity === "amber").length ?? 0;
  const moved = [n.cut && `${n.cut} cut`, n.added && `${n.added} added`, n.new && `${n.new} new`, n.exited && `${n.exited} left`].filter(Boolean).join(", ");
  return [
    ...(rep ? [{ label: "Filings in 12 months", value: rep.items.length.toLocaleString("en-IN"), note: look ? `${look} worth a look` : "none marked worth a look" },
      { label: "Red flags, 90 days", value: String(rep.summary.red), note: rep.summary.total == null ? "from the evening's read" : `${count(rep.summary.total, "filing")} in all` }] : []),
    ...(funds?.available ? [{ label: "Funds that hold it", value: String((funds.held ?? 0) + (funds.by_rule_held ?? 0)), note: [moved || "none changed its shares", funds.by_rule_held ? `${funds.by_rule_held} follow an index or a rule` : ""].filter(Boolean).join("; ") }] : []),
    ...(deals ? [{ label: "Large deals, 12 months", value: String(big.length), note: big.length ? `${big.filter((d) => d.side === "sold").length} sold, ${big.filter((d) => d.side === "bought").length} bought` : "no bulk or block deal" }] : []),
  ];
}
function usFigures(us: UsOut | null, c: Company, rows: Row[]): Figure[] {
  const ins = c.insider;
  return us ? [
    { label: "Flagged filings, 12 months", value: String(us.flags.total), note: `${rows.filter((r) => r.severity === "red").length} red flags` },
    { label: "Holders above 5%", value: String(us.holders.total), note: us.holders.newest ? `newest filing ${fmtDate(us.holders.newest)}` : "filings in 13 months" },
    ...(ins?.rows.length ? [{ label: "Insiders, net shares", value: signed(Math.round(ins.net), 0, "US"), tone: ins.net > 0 ? "up" as const : ins.net < 0 ? "down" as const : undefined, note: `over ${count(ins.rows.length, "change")}` }] : []),
  ] : [];
}

/** Two parts side by side; one alone has the width to itself. */
const Sides = ({ two, children }: { two: boolean; children: ReactNode }) => (two ? <div className="viz-sides even">{children}</div> : <>{children}</>);

/** Who holds the most of it, beside the funds that moved the most of its shares. */
function Beside({ hold, funds }: { hold: CompanyHolders | null; funds: FundMoves | null }) {
  const top = hold && hold.available !== false ? [...hold.holders].sort((a, b) => b.pct - a.pct).slice(0, 8) : [], most = Math.max(...top.map((h) => h.pct), 1);
  const moves = (funds?.available ? funds.rows : []).filter((r) => r.qty_change).sort((a, b) => Math.abs(b.qty_change!) - Math.abs(a.qty_change!)).slice(0, 8), month = funds?.rows[0]?.month;
  if (!top.length && !funds?.available) return null;
  return (
    <Sides two={top.length > 0 && !!funds?.available && moves.length > 0}>
      {top.length > 0 && <div className="viz-part" data-testid="top-holders">
        <div className="viz-headline"><h2>Named holders</h2><span className="k-note">{isQuarterEnd(hold!.quarter) ? "Quarter to" : "As of"} {quarterEnd(hold!.quarter)}</span></div>
        <ul className="co-holders" aria-label="The largest named holders">
          {top.map((h) => <li key={`${h.group}-${h.name}`}><span title={`${h.name}, ${h.group === "promoter" ? "promoter group, " : ""}${h.kind.toLowerCase()}`}>{filerName(h.name)}</span><i aria-hidden="true" data-own={h.group === "promoter" ? "" : undefined}><u style={wide(h.pct / most * 100)} /></i><b>{h.pct.toFixed(2)}%</b>
            <span className={h.pct_change ? (h.pct_change > 0 ? "k-up" : "k-down") : "k-muted"}>{h.change === "new" ? "new" : h.pct_change ? `${h.pct_change > 0 ? "+" : "−"}${Math.abs(h.pct_change).toFixed(2)}` : h.change === "same" ? "no change" : ""}</span></li>)}
        </ul>
        <Key items={[...(top.some((h) => h.group === "promoter") ? [{ tone: "ink" as const, shape: "bar" as const, text: "Promoter group" }] : []), ...(top.some((h) => h.group !== "promoter") ? [{ tone: "blue" as const, shape: "bar" as const, text: "Public holders" }] : [])]}>Change in points of the company</Key>
      </div>}
      {funds?.available && <div className="viz-part" data-testid="fund-shares">
        <div className="viz-headline"><h2>Mutual funds, shares moved{month ? ` in ${monthName(month)}` : ""}</h2>{moves.length > 0 && <span className="k-note">Left sold, right bought</span>}</div>
        {moves.length ? <AxisBars label="Shares each fund added or cut" rows={moves.map((r) => ({ id: `${r.house}-${r.fund}`, name: r.fund, value: r.qty_change!, text: `${r.qty_change! > 0 ? "+" : "−"}${inrCompact(Math.abs(r.qty_change!)).replace("₹", "")}` }))} />
          : <p className="k-small k-muted">{funds.held ? `None of the ${count((funds.held ?? 0) + (funds.by_rule_held ?? 0), "fund")} read that hold it changed its number of shares.` : "None of the funds read holds it."}</p>}
      </div>}
    </Sides>
  );
}
function BesideUs({ us, c }: { us: UsOut | null; c: Company }) {
  const seen = new Set<string>(), top = (us?.holders.items ?? []).filter((h) => h.pct != null && h.holder && !seen.has(h.holder) && seen.add(h.holder)).sort((a, b) => b.pct! - a.pct!).slice(0, 8), most = Math.max(...top.map((h) => h.pct!), 1);
  const ins = (c.insider?.rows ?? []).filter((t) => t.change).sort((a, b) => Math.abs(b.change) - Math.abs(a.change)).slice(0, 8);
  if (!top.length && !ins.length) return null;
  return (
    <Sides two={top.length > 0 && ins.length > 0}>
      {top.length > 0 && <div className="viz-part" data-testid="top-holders">
        <div className="viz-headline"><h2>Holders above 5%</h2><span className="k-note">Each one's latest filing</span></div>
        <ul className="co-holders" aria-label="Holders above 5%">{top.map((h) => <li key={h.id}><span title={h.holder!}>{h.holder}</span><i aria-hidden="true"><u style={wide(h.pct! / most * 100)} /></i><b>{h.pct!.toFixed(2)}%</b><span className="k-muted">{fmtDate(h.at)}</span></li>)}</ul>
      </div>}
      {ins.length > 0 && <div className="viz-part" data-testid="insider-shares">
        <div className="viz-headline"><h2>Insiders, shares moved</h2><span className="k-note">Left given up, right added</span></div>
        <AxisBars label="Shares each insider added or gave up" rows={ins.map((t, i) => ({ id: String(i), name: `${filerName(t.name)}${t.date ? `, ${fmtDate(t.date, { year: false })}` : ""}`, value: t.change, text: signed(t.change, 0, "US") }))} />
      </div>}
    </Sides>
  );
}
