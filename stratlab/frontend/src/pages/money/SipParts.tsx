import { useState } from "react";
import { Card, CardHead, type Column, CsvButton, DataTable, PlanNote, Signed, TitleNote } from "../../components/kit";
import { BoxRow, FactBoxes, FigureLine, FigureTiles, OpenBoxes, Rows, SplitBar } from "../../components/kit/blocks";
import { Door } from "../../components/money/Door";
import { StartBars } from "../../components/money/StartBars";
import { dateOnly, inr, inrCompact, money, monthLong, pctPlain, signed } from "../../lib/format";
import { sipFact, type SipAsk } from "../../lib/sipPicture";

export type Leg = { symbol: string; weight: number; units: number; buys: number; spent: number; avg_price: number | null; last: number | null; value: number; cash_waiting: number };
export type Run = {
  start: string; end: string; instalments: number; invested: number; value: number; gain: number; gain_pct: number; xirr: number | null;
  deepest_fall_pct: number; underwater_days: number; underwater_from: string | null; underwater_to: string | null; charges: number; stamp: number;
  days?: number; days_below?: number; cash_waiting: number; avg_price?: number | null; legs?: Leg[]; series?: { d: string; invested: number; value: number }[];
};
type Lump = { invested: number; value: number; gain: number; xirr: number | null; deepest_fall_pct: number; charges: number; avg_price?: number | null; series: { d: string; value: number }[] };
type SpreadRun = { start: string; xirr: number; deepest_fall_pct: number; plain_xirr?: number | null };
type Spread = { years: number; count: number; every_months: number; worst: SpreadRun; best: SpreadRun; median: number; below_zero: number; runs: SpreadRun[];
  dip?: { compared: number; beat: number; median_diff_pp: number | null; worst_diff_pp: number | null; best_diff_pp: number | null } };
export type Reply = {
  result: Run; lump_sum: Lump | null; plain: Run | null; full: boolean; plan: string; legs: { symbol: string; name: string; inst_id: string; weight: number }[];
  history: { from: string; to: string }; window: { from: string; to: string; years: number }; words: string; spread: Spread | null;
  assumptions: string[]; disclaimer: string;
  /** the last bar is today's, before the close (RC2B-035); a demerger in the window, said (RC2B-007) */
  last_live?: boolean; notes?: string[];
};
type Way = { key: string; name: string; short: string; how: string; invested: number; value: number; xirr: number | null; fall: number; charges: number; avg?: number | null };

const rate = (v: number | null | undefined) => (v == null ? "–" : pctPlain(v * 100, 1));
/** A return in the kit's colours (green above zero, red below). */
const percent = (v: number | null | undefined) => (v == null ? null : Math.round(v * 1e4) / 100);          // a file's rate is in %, as the table shows it
const rateNode = (v: number | null | undefined) => <Signed value={v}>{rate(v)}</Signed>;
const ptsNode = (v: number | null | undefined) => <Signed value={v}>{v == null ? "–" : `${signed(v, 1)} pts`}</Signed>;
const span = (days: number) => (days >= 365 ? `${(days / 365).toFixed(1)} years` : days >= 60 ? `${Math.round(days / 30)} months` : `${days} days`);
const toneOf = (v: number | null | undefined) => (v == null || v === 0 ? undefined : v > 0 ? "up" as const : "down" as const);
const EVERY = { daily: "every trading day", weekly: "every week", monthly: "every month" };

/** The button that shows a part's rows as one table, under them. */
const Lines = ({ open, onOpen, name }: { open: boolean; onOpen: (v: boolean) => void; name: string }) => <button type="button" className="btn quiet sm" aria-expanded={open} onClick={() => onOpen(!open)}>{open ? "Hide the table" : name}</button>;

/** The same money put in the ways the test ran: this SIP, the plain one beside a dip rule, and all of it on the first day. */
function Ways({ res, ask }: { res: Reply; ask: SipAsk }) {
  const [table, setTable] = useState(false), r = res.result, one = ask.mode === "amount" ? inr(ask.amount) : `${ask.qty} share${ask.qty === 1 ? "" : "s"}`;
  const ways: Way[] = [
    { key: "this", name: "This SIP", short: "This SIP", how: `${one} ${EVERY[ask.freq]}${ask.step ? `, raised ${ask.step}% a year` : ""}`, invested: r.invested, value: r.value, xirr: r.xirr, fall: r.deepest_fall_pct, charges: r.charges, avg: r.avg_price },
    ...(res.plain ? [{ key: "plain", name: "The same SIP, no dip rule", short: "The same SIP, no dip rule", how: `${one} ${EVERY[ask.freq]}, on schedule`, invested: res.plain.invested, value: res.plain.value, xirr: res.plain.xirr, fall: res.plain.deepest_fall_pct, charges: res.plain.charges, avg: res.plain.avg_price }] : []),
    ...(res.lump_sum ? [{ key: "lump", name: `All of it on ${dateOnly(r.start)}`, short: "All on day one", how: `${inrCompact(res.lump_sum.invested)} on ${dateOnly(r.start)}`, invested: res.lump_sum.invested, value: res.lump_sum.value, xirr: res.lump_sum.xirr, fall: res.lump_sum.deepest_fall_pct, charges: res.lump_sum.charges, avg: res.lump_sum.avg_price }] : []),
  ];
  const cols: Column<Way>[] = [
    { key: "name", header: "How the money went in", rowHeader: true, cell: (x) => x.name, csv: (x) => x.name },
    { key: "in", header: "Put in", numeric: true, sortValue: (x) => x.invested, csv: (x) => x.invested, cell: (x) => inr(x.invested) },
    { key: "val", header: "Value", numeric: true, sortValue: (x) => x.value, csv: (x) => x.value, cell: (x) => inr(x.value) },
    { key: "xirr", header: "XIRR", numeric: true, sortValue: (x) => x.xirr, csvHeader: "XIRR a year (%)", csv: (x) => percent(x.xirr), cell: (x) => rateNode(x.xirr) },
    { key: "fall", header: "Worst fall", numeric: true, sortValue: (x) => x.fall, csv: (x) => x.fall, cell: (x) => pctPlain(x.fall, 1) },
    ...(ways.some((x) => x.avg != null) ? [{ key: "avg", header: "Average cost", numeric: true, sortValue: (x: Way) => x.avg ?? null, csv: (x: Way) => x.avg ?? null, cell: (x: Way) => money(x.avg ?? null, "INR", 2) }] : []),
    { key: "ch", header: "Charges", numeric: true, sortValue: (x) => x.charges, csv: (x) => x.charges, cell: (x) => inr(x.charges) },
  ];
  const most = Math.max(...ways.map((w) => Math.max(w.value, w.invested))), same = ways.every((w) => Math.abs(w.invested - r.invested) < 1);
  return (
    <Card id="sip-ways" testId="sip-ways">
      <CardHead title={`${same ? inrCompact(r.invested) : "The same money"}, ${ways.length === 3 ? "three" : ways.length === 2 ? "two" : "one"} way${ways.length === 1 ? "" : "s"}`}
        info="A year is the XIRR: what the money made a year, by when each rupee went in. The worst fall is the largest drop of the pot from a high, leaving out the instalments themselves." infoLabel="What a year and the worst fall are"
        actions={<><Lines open={table} onOpen={setTable} name="As a table" /><CsvButton name="sip-side-by-side" label="Side by side" columns={cols} rows={ways} /></>} />
      <div className="sip-ways">
        {ways.map((w) => { const gain = w.value - w.invested; return (
          <BoxRow key={w.key} on={w.key === "this"} testId={`sip-way-${w.key}`} name={w.short} value={inr(w.value)} below={<>
            <SplitBar thin of={most} label={w.name} parts={gain >= 0 ? [{ id: "in", name: "Put in", value: w.invested, tint: "blue" }, { id: "gain", name: "Gained", value: gain, tint: "green" }] : [{ id: "left", name: "Left", value: w.value, tint: "blue" }, { id: "lost", name: "Lost", value: -gain, tint: "red" }]} />
            <FigureLine label={w.name} figures={[{ label: "A year", value: rate(w.xirr), tone: toneOf(w.xirr) }, { label: "Worst fall", value: pctPlain(w.fall, 1), tone: w.fall ? "down" : undefined }, w.avg != null ? { label: "Average cost", value: money(w.avg, "INR", 2) } : { label: "Charges", value: inr(w.charges) }]} /></>}>
            {w.how}, {gain < 0 ? "lost" : "gained"} {inr(Math.abs(gain))}</BoxRow>); })}
      </div>
      {table && <DataTable label="Side by side" columns={cols} rows={ways} rowKey={(x) => x.key} />}
    </Card>);
}

/** What the SIP would hold on its last day, a box a stock, with the longest wait below the money put in, the cash waiting and the charges. */
function Holds({ res }: { res: Reply }) {
  const [table, setTable] = useState(false), r = res.result, legs = r.legs ?? [], many = legs.length > 1, last = res.last_live ? "Last price" : "Last close";
  const cols: Column<Leg>[] = [
    { key: "share", header: "Share of each instalment (%)", csvOnly: true, cell: () => null, csv: (l) => l.weight },
    { key: "sym", header: "Stock or ETF", rowHeader: true, sortValue: (l) => l.symbol, csv: (l) => l.symbol, cell: (l) => <><b>{l.symbol}</b>{many && <span className="k-sub-line">{l.weight}% of each instalment</span>}</> },
    { key: "units", header: "Shares", numeric: true, sortValue: (l) => l.units, csv: (l) => l.units, cell: (l) => l.units.toLocaleString("en-IN") },
    { key: "buys", header: "Purchases", numeric: true, sortValue: (l) => l.buys, csv: (l) => l.buys, cell: (l) => l.buys },
    { key: "avg", header: "Average cost", numeric: true, sortValue: (l) => l.avg_price, csv: (l) => l.avg_price, cell: (l) => money(l.avg_price, "INR", 2) },
    { key: "last", header: last, numeric: true, sortValue: (l) => l.last, csv: (l) => l.last, cell: (l) => money(l.last, "INR", 2) },
    { key: "val", header: "Value", numeric: true, sortValue: (l) => l.value, csv: (l) => l.value, cell: (l) => inr(l.value) },
  ];
  return (
    <Card id="sip-hold" testId="sip-hold">
      <CardHead title="What you would hold now" actions={legs.length > 0 && <><Lines open={table} onOpen={setTable} name="As a table" /><CsvButton name="sip-each-stock" label="Each stock or ETF" columns={cols} rows={legs} /></>} />
      <p className="k-note">{dateOnly(r.start)} to {dateOnly(r.end)}: {r.instalments} instalment{r.instalments === 1 ? "" : "s"} into {many ? res.legs.map((l) => `${l.weight}% ${l.symbol}`).join(", ") : res.legs[0].symbol}.</p>
      <div className="sip-grow">
        {legs.map((l) => <BoxRow key={l.symbol} testId="sip-leg" name={l.symbol} value={inr(l.value)} below={<FigureLine label={l.symbol} figures={[{ label: "Shares", value: l.units.toLocaleString("en-IN") }, { label: "Average cost", value: money(l.avg_price, "INR", 2) }, { label: "Purchases", value: String(l.buys) }]} />}>
          {many ? `${l.weight}% of each instalment, ` : ""}{last.toLowerCase()} {money(l.last, "INR", 2)}</BoxRow>)}
        <BoxRow icon="calendar" tint="red" testId="sip-under" name="Longest below the money put in" value={r.underwater_days ? span(r.underwater_days) : "Never"}>{r.underwater_from ? `${dateOnly(r.underwater_from)} to ${dateOnly(r.underwater_to)}` : "worth more than you had put in on every day"}</BoxRow>
        {r.cash_waiting > 1 && <BoxRow icon="wallet" tint="gold" testId="sip-cash" name="Cash still waiting" value={inr(r.cash_waiting)}>{res.plain ? "for a dip that hadn't come" : "short of a whole share"}; it is counted in the value</BoxRow>}
        <BoxRow icon="receipt" testId="sip-charges" name="Charges" value={inr(r.charges)}>{inr(r.stamp)} of it stamp duty</BoxRow>
      </div>
      {table && <DataTable label="Each stock or ETF" columns={cols} rows={legs} rowKey={(l) => l.symbol} />}
    </Card>);
}

/** The same SIP from every start month there is: the lowest, the middle, the highest and the runs that lost money, with a bar a start month. */
function Starts({ res }: { res: Reply }) {
  const [table, setTable] = useState(false), s = res.spread;
  if (!s) return res.full ? null : (
    <Card id="sip-starts" testId="sip-starts"><CardHead title="If you had started in another month" />
      <PlanNote>The same SIP from every start month, and dip rules with their luck check, are on the {res.plan} plan.</PlanNote></Card>);
  const cols: Column<SpreadRun>[] = [
    { key: "s", header: "Started", rowHeader: true, cell: (x) => monthLong(x.start), sortValue: (x) => x.start, csv: (x) => x.start },
    { key: "x", header: "XIRR", numeric: true, cell: (x) => rateNode(x.xirr), sortValue: (x) => x.xirr, csvHeader: "XIRR a year (%)", csv: (x) => percent(x.xirr) },
    { key: "f", header: "Worst fall", numeric: true, cell: (x) => pctPlain(x.deepest_fall_pct, 1), sortValue: (x) => x.deepest_fall_pct, csvHeader: "Worst fall (%)", csv: (x) => x.deepest_fall_pct },
    ...(s.dip ? [{ key: "p", header: "No dip rule", numeric: true, cell: (x: SpreadRun) => rateNode(x.plain_xirr), sortValue: (x: SpreadRun) => x.plain_xirr ?? null, csvHeader: "No dip rule, XIRR a year (%)", csv: (x: SpreadRun) => percent(x.plain_xirr) }] : []),
  ];
  const years = `${s.years} year${s.years === 1 ? "" : "s"} each`;
  return (
    <Card id="sip-starts" testId="sip-starts">
      <CardHead title={<>If you had started in another month<TitleNote>{s.count} starts, {years}</TitleNote></>} info={`How much the answer depends on when you began: ${s.count} runs of ${years}, starting ${s.every_months > 1 ? `every ${s.every_months} months` : "every month"} from ${monthLong(s.runs[0].start)}. Each figure is the XIRR, a year.`} infoLabel="About every start month"
        actions={<><Lines open={table} onOpen={setTable} name="Every start" /><CsvButton name="sip-every-start-month" label="Every start month" columns={cols} rows={s.runs} /></>} />
      <div className="sip-starts">
        <FigureTiles label="Every start month, in figures" cols={1} tiles={[
          { label: "Lowest", value: `${rate(s.worst.xirr)} a year`, tone: "down", note: `from ${monthLong(s.worst.start)}, the red bar` },
          { label: "In the middle", value: `${rate(s.median)} a year`, note: s.below_zero ? `${s.below_zero} of the ${s.count} lost money` : `none of the ${s.count} lost money`, testId: "sip-middle" },
          { label: "Highest", value: `${rate(s.best.xirr)} a year`, tone: "up", note: `from ${monthLong(s.best.start)}, the green bar` },
        ]} />
        <StartBars runs={s.runs} dip={!!s.dip} label="What the same SIP made a year, by the month it began" />
      </div>
      {s.dip && <FigureTiles label="The dip rule against the plain SIP" tiles={[
        { label: "The dip rule did better", value: `${s.dip.beat} of ${s.dip.compared}`, note: "start months, by a year's return" }, { label: "Difference in the middle", value: ptsNode(s.dip.median_diff_pp), note: "percentage points a year" },
        { label: "At worst", value: ptsNode(s.dip.worst_diff_pp), note: "against the plain SIP" }, { label: "At best", value: ptsNode(s.dip.best_diff_pp), note: "against the plain SIP" }]} />}
      {table && <DataTable grid label="XIRR by start month" columns={cols} rows={s.runs} rowKey={(x) => x.start} />}
    </Card>);
}

type DayRow = { d: string; invested: number; value: number; i: number };
const DAY_COLS: Column<DayRow>[] = [
  { key: "d", header: "Day", rowHeader: true, sortValue: (x) => x.d, csv: (x) => x.d, cell: (x) => dateOnly(x.d) }, { key: "in", header: "Put in", numeric: true, sortValue: (x) => x.invested, csv: (x) => x.invested, cell: (x) => inr(x.invested) },
  { key: "v", header: "Value", numeric: true, sortValue: (x) => x.value, csv: (x) => x.value, cell: (x) => inr(x.value) },
  { key: "g", header: "Gain", numeric: true, sortValue: (x) => x.value - x.invested, csv: (x) => Math.round((x.value - x.invested) * 100) / 100, cell: (x) => <Signed value={x.value - x.invested}>{inr(x.value - x.invested)}</Signed> }];
/** Date by date, the rule in words, and how it is worked out. */
function More({ res }: { res: Reply }) {
  const [copied, setCopied] = useState(false), byDate = (res.result.series ?? []).map((p, i) => ({ ...p, i })).reverse();
  return (
    <Card id="sip-more" testId="sip-more">
      <CardHead title={<>More about this test<TitleNote>press one to open it here</TitleNote></>} />
      <OpenBoxes label="More about this test" boxes={[
        ...(byDate.length > 0 ? [{ id: "days", icon: "calendar" as const, tint: "blue" as const, name: "Date by date", what: `${byDate.length} dates, with a CSV`, body: () => (
          <Door title="The value and the money put in, by date" tools={<CsvButton name="sip-by-date" label="The value by date" columns={DAY_COLS} rows={byDate} />}>
            <DataTable grid label="The SIP's value and the money put in, by date" rows={byDate} rowKey={(x) => String(x.i)} columns={DAY_COLS} /></Door>) }] : []),
        { id: "rule", icon: "doc", tint: "purple", name: "Your rule in words", what: "to copy into your broker's form", body: () => (
          <Rows label="Your rule in plain words"><BoxRow name={<span data-testid="sip-words">{res.words}</span>} actions={<>{copied && <span className="k-note" role="status">Copied.</span>}
            <button type="button" className="btn sm" onClick={() => { navigator.clipboard?.writeText(res.words).then(() => setCopied(true)).catch(() => setCopied(false)); }}>Copy the rule</button></>} /></Rows>) },
        { id: "how", icon: "warn", tint: "gold", name: "How this is worked out", what: "prices, charges, assumptions", body: () => (
          <FactBoxes label="Assumptions" facts={[{ icon: "calendar", tint: "blue", text: `Prices from ${dateOnly(res.history.from)} to ${dateOnly(res.history.to)}.` }, ...res.assumptions.map((text) => ({ ...sipFact(text), text }))]} />) },
      ]} />
    </Card>);
}

/** Everything the test came to, under its picture. */
export function SipResults({ res, ask }: { res: Reply; ask: SipAsk }) {
  return (
    <section className="k-page" aria-label="What the SIP did">
      <div className="even-pair"><Ways res={res} ask={ask} /><Holds res={res} /></div>
      <Starts res={res} />
      <More res={res} />
      <p className="k-note">{res.disclaimer}</p>
    </section>);
}

/** The settings the menus over the picture don't hold, a tile each. */
export function SipTiles({ buys, dip, first, last, fee }: { buys: [string, string]; dip: [string, string]; first?: string; last?: string; fee: number }) {
  return <FigureTiles label="More settings" testId="sip-tiles" cols={5} tiles={[
    { icon: "calendar", tint: "green", label: "Buys on", value: buys[0], note: buys[1] }, { icon: "clock", tint: "blue", label: "First instalment", value: first ? dateOnly(first) : "–", note: "or pick a date" }, { icon: "check", tint: "purple", label: "Valued on", value: last ? dateOnly(last) : "–", note: "or pick a date" },
    { icon: "wallet", label: "Brokerage", value: inr(fee), note: "an order" }, { icon: "pulse", tint: "orange", label: "Dip rule", value: dip[0], note: dip[1] }]} />;
}
