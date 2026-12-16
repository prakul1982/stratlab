import { useEffect, useState } from "react";
import { api } from "../lib/api";
import { arrowOf, dateOnly, pctPlain, signCls } from "../lib/format";
import { inrWithUsd, usdRate } from "../lib/usdAbout";
import { Card, CardHead, DataTable, EmptyState, ErrorState, Notes, PlanNote, Skeleton, Stat, StatRow, type Column } from "../components/kit";
import { XrayThemes, type FlagsThemes } from "./XrayThemes";

// Portfolio X-ray (feat110): the tab on My Holdings. Facts about the user's own stored holdings, trades and funds: no scores and no
// advice. Your XIRR beside the index's and the concentration of what you hold are on every plan; the look-through into funds is Basic's; fund overlap and the drawdown history are Pro's. Loaded on its own (a chunk the
// holdings page fetches only when the tab opens), so nothing here is in the landing page's script.
type Index = { key: string; name: string; symbol: string; xirr: number | null; label: string; gap_pp: number | null; available: boolean };
type Block = { xirr: number | null; from: string; to: string; days: number; flows: number; index: Index[]; short: boolean; note?: string;
  covers?: { stocks_trades: number; stocks_saved: number; stocks_left_out: string[]; funds: number; funds_left_out: string[]; dividends: number } };
type Line = { key: string; name: string; value: number; direct: number; via: { fund: string; value: number }[]; kind: string; pct: number | null; rank: number };
type Share = { name: string; value: number; pct: number | null };
type Pair = { a: string; b: string; overlap_pct: number | null; as_of: string | null };
type Episode = { fall_pct: number; peak: string; trough: string; recovered: string | null; peak_value: number; trough_value: number };
type FundLine = { name: string; value: number; equity: boolean; stored: boolean; as_of: string | null };
type Fall = { episodes?: Episode[]; fall_pct: number; peak: string; trough: string; peak_value: number; trough_value: number; recovered: string | null; from: string; to: string; days: number };
export type Xray = {
  as_of: string; full: boolean; level: "free" | "basic" | "pro"; plan: string; plan_pro: string; method: string; usd_inr: number | null;
  xirr: { india: Block | null; us: Block | null; empty: boolean };
  concentration?: { total: number; top5: { n: number; pct: number | null; value: number }; top10: { n: number; pct: number | null; value: number }; holdings: Line[];
    note: string | null; look_through: boolean; largest: { name: string; pct: number | null; value: number } | null; funds: FundLine[]; funds_single: number; funds_looked_through: number; us_left_out: string[] };
  mix?: { sector: Share[]; size: Share[]; size_known: boolean; size_basis: string; funds: Share[]; funds_basis: string };
  overlap?: { pairs: Pair[]; funds: number; note: string | null };
  fall?: { result: Fall | null; stocks: number; left_out: string[]; funds_left_out: string[]; since: string; note: string };
  flags_themes?: FlagsThemes | null;      // cdeck4a: themes, checks of the filings (their audience only) and what changed
};

const pct = (v: number | null | undefined, dp = 1) => (v == null ? "–" : pctPlain(v, dp));
const rate = (v: number | null | undefined) => (v == null ? "–" : pctPlain(v * 100, 1));
/** A change in points or percent in the house colours: ▲ green, ▼ red, with the sign in the words. */
function Move({ v, text }: { v: number | null | undefined; text: string }) {
  if (v == null) return <>–</>;
  const a = arrowOf(v, text);
  return <span className={signCls(v, text)}>{a ? `${a} ` : ""}{text}</span>;
}

export function XrayTab() {
  const [x, setX] = useState<Xray | null>(null);
  const [failed, setFailed] = useState(false);
  const [tick, setTick] = useState(0);
  useEffect(() => {
    let live = true;
    setFailed(false);
    api<Xray>("/holdings/xray").then((r) => live && setX(r)).catch(() => live && setFailed(true));
    return () => { live = false; };
  }, [tick]);
  if (failed) return <ErrorState title="The X-ray couldn't be read" action={{ label: "Try again", onClick: () => setTick((n) => n + 1) }}>Your holdings are fine; the prices and index history it needs didn't arrive.</ErrorState>;
  if (!x) return <Card><Skeleton label="Reading your portfolio" /></Card>;
  const fx = usdRate(x.usd_inr ? { usd_inr: { rate: x.usd_inr } } : null);
  const rs = (v: number) => inrWithUsd(Math.round(v), fx);
  return (
    <div className="k-stack" data-testid="xray">
      <XirrCard x={x} />
      {x.concentration && <ConcentrationCard x={x} rs={rs} />}
      {x.mix && <MixCard x={x} />}
      {x.flags_themes && <XrayThemes ft={x.flags_themes} />}
      {x.overlap && <OverlapCard o={x.overlap} />}
      {x.fall && <FallCard f={x.fall} rs={rs} />}
      {x.level !== "pro" && <Card label="More in the X-ray"><PlanNote>{x.level === "free" ? `The stocks inside your funds added to yours are on the ${x.plan} plan; ` : ""}how much your funds overlap and your drawdown history are on the {x.plan_pro} plan.</PlanNote></Card>}
    </div>
  );
}

type XRow = { id: string; name: string; rate: number | null; gap: number | null; basis: string; isYou: boolean };

function BlockTable({ title, b }: { title: string; b: Block }) {
  const rows: XRow[] = [{ id: "you", name: "Your cash flows", rate: b.xirr, gap: null, basis: `${b.flows} dated cash flows`, isYou: true },
    ...b.index.map((i) => ({ id: i.key, name: `Same flows in the ${i.name}`, rate: i.xirr, gap: i.gap_pp, basis: i.available ? i.label : "No index prices could be read", isYou: false }))];
  const cols: Column<XRow>[] = [
    { key: "n", header: "What", rowHeader: true, wrap: true, cell: (r) => r.name, sortValue: (r) => r.name },
    { key: "r", header: "XIRR a year", numeric: true, cell: (r) => rate(r.rate), sortValue: (r) => r.rate },
    { key: "g", header: "You vs it", numeric: true, info: "Your XIRR minus the index's, in percentage points. ▲ means you earned more on the same dates.",
      cell: (r) => (r.isYou ? "" : <Move v={r.gap} text={r.gap == null ? "–" : `${Math.abs(r.gap).toFixed(1)} pts`} />), sortValue: (r) => r.gap },
    { key: "b", header: "Basis", wrap: true, cell: (r) => <span className="k-note">{r.basis}</span>, sortValue: (r) => r.basis },
  ];
  return <DataTable label={title} columns={cols} rows={rows} rowKey={(r) => r.id} />;
}

function XirrCard({ x }: { x: Xray }) {
  const { india, us, empty } = x.xirr;
  return (
    <Card label="Your XIRR against the index">
      <CardHead title="Your XIRR against the index" info={x.method} infoLabel="About this comparison" sub={`As of ${dateOnly(x.as_of)}`} />
      {empty && <EmptyState title="No dated cash flows to work from yet">Upload your broker's tradebook (Tax report) or a mutual fund statement, or save your holdings, and your XIRR appears here beside the index's.</EmptyState>}
      {india && <section className="k-stack" aria-label="India" data-testid="xirr-india">
        <h3 className="k-sub">India, in rupees</h3>
        {india.short ? <p className="k-note">Your cash flows span {india.days} days; a yearly rate over under 30 days isn't worked out.</p> : <BlockTable title="XIRR, India" b={india} />}
        <p className="k-note">From {dateOnly(india.from)} to {dateOnly(india.to)} ({india.days.toLocaleString("en-IN")} days), {india.flows} dated cash flows.{india.covers && ` Counted: ${india.covers.stocks_trades} stock${india.covers.stocks_trades === 1 ? "" : "s"} from your tradebooks, ${india.covers.stocks_saved} at their cost on the day saved, ${india.covers.funds} mutual fund${india.covers.funds === 1 ? "" : "s"}, ${india.covers.dividends} stock${india.covers.dividends === 1 ? "" : "s"} with stored dividends.`}{india.covers && india.covers.stocks_left_out.length > 0 && ` Left out (the files don't add up): ${india.covers.stocks_left_out.join(", ")}.`}{india.covers && india.covers.funds_left_out.length > 0 && ` Funds left out (no cost or NAV): ${india.covers.funds_left_out.join(", ")}.`}</p>
      </section>}
      {us && <section className="k-stack" aria-label="US" data-testid="xirr-us">
        <h3 className="k-sub">US, in dollars</h3>
        {us.short ? <p className="k-note">Your US holdings were saved {us.days} days ago; a yearly rate over under 30 days isn't worked out.</p> : <BlockTable title="XIRR, US" b={us} />}
        <p className="k-note">From {dateOnly(us.from)} to {dateOnly(us.to)}. {us.note}</p>
      </section>}
    </Card>
  );
}

function ConcentrationCard({ x, rs }: { x: Xray; rs: (v: number) => string }) {
  const c = x.concentration!;
  const cols: Column<Line>[] = [
    { key: "k", header: "#", numeric: true, cell: (r) => r.rank, sortValue: (r) => r.rank },
    { key: "n", header: "Holding", rowHeader: true, wrap: true, cell: (r) => <>{r.name}{r.kind === "fund" && <span className="k-note"> · fund, one line</span>}{r.via.length > 0 && <span className="k-note"> · incl. via {r.via.map((v) => v.fund).join(", ")}</span>}</>, sortValue: (r) => r.name },
    { key: "v", header: "Value", numeric: true, cell: (r) => rs(r.value), sortValue: (r) => r.value },
    { key: "p", header: "Share", numeric: true, cell: (r) => pct(r.pct, 1), sortValue: (r) => r.pct },
  ];
  return (
    <Card label="Concentration">
      <CardHead title="Concentration" sub={`Your portfolio is ${rs(c.total)}`} />
      <StatRow>
        <Stat label="Top 5 holdings" value={pct(c.top5.pct, 1)} note={`${c.top5.n} holding${c.top5.n === 1 ? "" : "s"}, ${rs(c.top5.value)}`} />
        <Stat label="Top 10 holdings" value={pct(c.top10.pct, 1)} note={`${c.top10.n} holding${c.top10.n === 1 ? "" : "s"}, ${rs(c.top10.value)}`} />
        <Stat label="Largest stock" value={c.largest ? pct(c.largest.pct, 1) : "–"} note={c.largest ? `${c.largest.name}, ${rs(c.largest.value)}` : "No stocks held directly"} />
      </StatRow>
      <DataTable label="Your largest holdings" columns={cols} rows={c.holdings} rowKey={(r) => r.key} empty="No holdings with a value yet." />
      {c.funds.length > 0 && <DataTable label="Your funds and their stored holdings" columns={fundCols(rs, c.look_through)} rows={c.funds} rowKey={(r) => r.name} />}
      <Notes items={[
        c.note ?? (c.funds_looked_through ? `The stocks inside ${c.funds_looked_through} equity fund${c.funds_looked_through === 1 ? "" : "s"} are added to the same company's line, from each fund's latest monthly portfolio disclosure.` : "No mutual funds in this portfolio."),
        ...(c.us_left_out.length ? [`US stocks (${c.us_left_out.join(", ")}) are left out: there is no dollar rate to convert them to rupees right now.`] : []),
        "A share is of everything held that has a value, stocks and funds together; US stocks are in rupees at today's rate.",
      ]} />
    </Card>
  );
}

function fundCols(rs: (v: number) => string, through: boolean): Column<FundLine>[] {
  return [
    { key: "n", header: "Fund", rowHeader: true, wrap: true, cell: (r) => r.name, sortValue: (r) => r.name },
    { key: "v", header: "Value", numeric: true, cell: (r) => rs(r.value), sortValue: (r) => r.value },
    { key: "s", header: "Its holdings", wrap: true, sortValue: (r) => (r.stored ? 1 : 0),
      cell: (r) => (!r.equity ? "Not an equity fund: kept as one line" : !through ? "Look-through is on Basic" : r.stored ? `Stored${r.as_of ? `, as of ${dateOnly(r.as_of)}` : ""}` : "Not stored: kept as one line") },
  ];
}

function ShareTable({ label, head, rows }: { label: string; head: string; rows: Share[] }) {
  const cols: Column<Share>[] = [
    { key: "n", header: head, rowHeader: true, wrap: true, cell: (r) => r.name, sortValue: (r) => r.name },
    { key: "p", header: "Share", numeric: true, cell: (r) => pct(r.pct, 1), sortValue: (r) => r.pct },
  ];
  return <DataTable label={label} columns={cols} rows={rows} rowKey={(r) => r.name} empty="Nothing to show." />;
}

function MixCard({ x }: { x: Xray }) {
  const m = x.mix!;
  return (
    <Card label="Mix">
      <CardHead title="Mix" />
      <div className="k-stack">
        <h3 className="k-sub">Sector (stocks and ETFs)</h3>
        <ShareTable label="Sector mix" head="Sector" rows={m.sector} />
        <h3 className="k-sub">Size of your Indian stocks</h3>
        {m.size_known ? <ShareTable label="Size mix" head="Size" rows={m.size} /> : <p className="k-note">The index lists that size is read from aren't stored yet, so the size mix isn't shown.</p>}
        <p className="k-note">{m.size_basis}</p>
        <h3 className="k-sub">Your mutual funds by SEBI category</h3>
        {m.funds.length ? <ShareTable label="Funds by category" head="Category" rows={m.funds} /> : <p className="k-note">No mutual funds in your statement.</p>}
        <p className="k-note">{m.funds_basis}</p>
      </div>
    </Card>
  );
}

function OverlapCard({ o }: { o: NonNullable<Xray["overlap"]> }) {
  const cols: Column<Pair>[] = [
    { key: "a", header: "Fund", rowHeader: true, wrap: true, cell: (r) => r.a, sortValue: (r) => r.a },
    { key: "b", header: "and fund", wrap: true, cell: (r) => r.b, sortValue: (r) => r.b },
    { key: "o", header: "Overlap", numeric: true, cell: (r) => (r.overlap_pct == null ? "not available" : pct(r.overlap_pct, 1)), sortValue: (r) => r.overlap_pct },
    { key: "d", header: "Disclosures of", cell: (r) => (r.as_of ? dateOnly(r.as_of) : "–"), sortValue: (r) => r.as_of },
  ];
  return (
    <Card label="Fund overlap">
      <CardHead title="Fund overlap" sub="Each pair of your equity funds" />
      {o.pairs.length === 0 ? <p className="k-note">{o.funds < 2 ? "Overlap needs two or more equity funds in your mutual fund statement." : "No pairs to compare."}</p>
        : <DataTable label="Overlap of each pair of equity funds" columns={cols} rows={o.pairs} rowKey={(r) => `${r.a}|${r.b}`} />}
      <Notes items={[o.note ?? "Overlap is, for each stock both funds hold, the smaller of its two weights, added up.", "Not available means a fund's monthly portfolio disclosure isn't stored."]} />
    </Card>
  );
}

const epCols: Column<Episode>[] = [
  { key: "f", header: "Fall", numeric: true, cell: (e) => <Move v={e.fall_pct} text={`${Math.abs(e.fall_pct).toFixed(1)}%`} />, sortValue: (e) => e.fall_pct },
  { key: "p", header: "Peak", cell: (e) => dateOnly(e.peak), sortValue: (e) => e.peak },
  { key: "t", header: "Low", cell: (e) => dateOnly(e.trough), sortValue: (e) => e.trough },
  { key: "r", header: "Back above the peak", cell: (e) => (e.recovered ? dateOnly(e.recovered) : "Not yet"), sortValue: (e) => e.recovered ?? "9999" },
];

function FallCard({ f, rs }: { f: NonNullable<Xray["fall"]>; rs: (v: number) => string }) {
  const r = f.result;
  return (
    <Card label="Deepest fall">
      <CardHead title="Deepest fall, last 3 years" sub={`From ${dateOnly(f.since)}`} />
      {r ? (
        <StatRow>
          <Stat label="Deepest fall" value={<Move v={r.fall_pct} text={`${Math.abs(r.fall_pct).toFixed(1)}%`} />} note={r.fall_pct === 0 ? "No fall in this period" : `${rs(r.peak_value)} to ${rs(r.trough_value)}`} />
          <Stat label="Peak" value={dateOnly(r.peak)} />
          <Stat label="Low" value={dateOnly(r.trough)} note={r.recovered ? `Back above the peak on ${dateOnly(r.recovered)}` : "Not back above the peak yet"} />
        </StatRow>
      ) : <p className="k-note">Not enough price history for your holdings to work out a fall.</p>}
      {r?.episodes && r.episodes.length > 0 && <DataTable label="Drawdown history" columns={epCols} rows={r.episodes} rowKey={(e) => e.peak} />}
      <Notes items={[f.note, `${f.stocks} stock${f.stocks === 1 ? "" : "s"} counted.${f.left_out.length ? ` No price history for ${f.left_out.join(", ")}.` : ""}${f.funds_left_out.length ? ` Funds left out: ${f.funds_left_out.join(", ")}.` : ""}`]} />
    </Card>
  );
}

export default XrayTab;
