import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../../lib/api";
import { fmtDate, asOf, safeHref, fmtTime, inrCompact, IST, money, price, dateOnceIn } from "../../lib/format";
import { eyebrowOf } from "../../lib/eyebrow";
import { upDown } from "../../lib/tradeUi";
import { aboveBelow, anyValue, gapText, LIVE_PHASES, phaseText, qtyExact, qtyText, steps, type CasDay, type CasHistory, type CasPosition, type CasView } from "../../lib/closingAuction";
import { auctionScale, auctionSortDown, BOOKS, CAS_FILTERS, CAS_PAGE, COLOUR, dayOptions, EVEN, farOut, filterShares, GAPS, GROUP, isFinal, nextAuctionSort, orderShares, PLACE, sharesOf, SIZE, toldOf, type Share, type Side } from "../../lib/auctionPage";
import { TYPED, useViewState } from "../../lib/viewState";
import { BehindPart, CalmHead, ColumnPick, filterChips, FilterBar, FindBox, holdsOf, HowMade, Key, Pick, PictureWait, shownColumns, Spread, TwoSides, ViewControls, type SpreadItem, type SpreadRow } from "../../components/viz";
import { Badge, Card, CsvButton, DataTable, EmptyState, ErrorState, Signed, Skeleton, usePhone, type Column } from "../../components/kit";
import { Info } from "../../components/ui";
import { Box, FactBoxes, FigureTiles } from "../../components/kit/blocks";
import { TradeBoxes } from "../../components/trade/TradeBoxes";
import "./trade.css";
import "./auction.css";

/** A gap against the reference price: green when the price is above it, red when below, the sign printed. */
const Gap = ({ g }: { g: number | null | undefined }) => <Signed value={g}>{gapText(g)}</Signed>;

/* /trade/closing-auction: India's closing auction as the exchange publishes it (the overhaul, picture 74): five figures of the day, then the picture, where every F&O share is a
 * circle by how far its price landed from its reference, as large as the value that changed hands, green when more was wanted to buy and red when more was to sell; the indices,
 * every share with its band, quantities and orders, and three boxes: the past auctions (Basic), each of which can be shown in the picture, the timetable, and how it is worked
 * out. Through the auction the prices are the indicative ones, read again every 30 seconds. On an expiry day one box says how contracts settle and what the person's paper option
 * positions would. Facts only: an indicative price is labelled so, and nothing here says what a close will be. */

const REFRESH_MS = 30_000;
const PREOPEN_MS = 60_000;      // before the auction the page still reads each minute (LIVE-1), so it moves on at the open and shows the first prices at once
const time = (iso: string | null) => (iso ? fmtTime(iso, { tz: IST, seconds: true, zone: true }) : null);
const weekday = (iso: string) => new Date(`${iso}T00:00:00`).toLocaleDateString("en-IN", { weekday: "long", day: "numeric", month: "long" });
const EXTRA = ["buyq", "sellq", "imb", "name", "cap"];
const TONE: Record<Side, SpreadItem["tone"]> = { buy: "up", sell: "down", even: "sand" };
const LANE = { buy: "More to buy", sell: "More to sell", even: "About even", none: "Orders not kept" };

/** Where the auction is now: beside the title. */
function Now({ v }: { v: CasView }) {
  const on = v.phase === "transition" || v.phase === "entry" || v.phase === "matching";
  return (
    <div className="cas-now" role="group" aria-label="Status">
      <Badge tone={on ? "live" : v.phase === "closed" ? "ok" : "plain"}>{on ? "Auction session" : v.phase === "closed" ? "Auction over for today" : v.phase === "preopen" ? "Before the open" : v.phase === "holiday" ? "Not a trading day" : v.phase === "before" ? "Continuous trading" : "No auction today"}</Badge>
    </div>
  );
}
const Next = ({ v }: { v: CasView }) => (v.next ? <span data-testid="cas-next"> The next one is {v.next.today ? "today" : weekday(v.next.day)}, {v.next.from} to {v.next.to} IST.</span> : null);

function Timeline({ v }: { v: CasView }) {
  const s = steps(v.timetable, v.phase);
  return (
    <BehindPart label="Auction timetable">
      <p className="k-small" data-testid="cas-phase">{phaseText(v.phase, v.timetable)}</p>
      {s.length > 0 && (
        <ol className="cas-steps">
          {s.map((x) => (
            <li key={x.id} className={x.now ? "on" : undefined} aria-current={x.now ? "step" : undefined}>
              <span className="cas-step-time">{x.from}–{x.to}</span><span className="k-small">{x.label}</span>
            </li>
          ))}
        </ol>
      )}
      <FactBoxes label="The rest of the market" facts={[
        { icon: "clock", tint: "blue", name: "Everything else", text: `Other stocks trade continuously to ${v.timetable.other_continuous_end}; futures and options to ${v.timetable.derivatives_close}.` },
        { icon: "warn", tint: "orange", name: "Orders that are cancelled", text: "Stop-loss and iceberg orders, and limit orders outside the auction's band, are cancelled when continuous trading ends." }]} />
    </BehindPart>
  );
}

function Coming({ v }: { v: CasView }) {
  return (
    <BehindPart label="Rule changes coming" info={"From SEBI's consultation paper and the exchange's circulars on the closing auction. Facts as published: no date is set for any change, and nothing here changes until a circular sets one."}>
      <FactBoxes label="Rule changes coming" facts={[
        { icon: "news", tint: "purple", name: "What is proposed", text: v.expiry.proposal },
        { icon: "check", tint: "green", name: "What is in force", text: <>No change to the timetable or to how expiring contracts settle has a date yet. What is in force: {v.expiry.settlement}</> },
        ...(v.sources.consultation ? [{ icon: "doc" as const, tint: "grey" as const, name: "Where it is written", text: <a className="link" href={safeHref(v.sources.consultation)} target="_blank" rel="noopener noreferrer">SEBI's consultation paper of 12 Sep 2026</a> }] : [])]} />
    </BehindPart>
  );
}

/** An expiry day's own box, opened: how contracts settle, and the person's paper option legs at that price as it stands. */
function Expiry({ v }: { v: CasView }) {
  const e = v.expiry;
  type L = CasPosition["legs"][number];
  const cols: Column<L>[] = [
    { key: "leg", header: "Leg", rowHeader: true, cell: (l) => `${l.side === "sell" ? "Sold" : "Bought"} ${l.strike} ${l.opt}` },
    { key: "qty", header: "Qty", numeric: true, cell: (l) => qtyText(l.qty) },
    { key: "fill", header: "Filled at", numeric: true, cell: (l) => price(l.entry, "INR") },
    { key: "val", header: "Value at settlement", numeric: true, cell: (l) => (l.value == null ? "–" : price(l.value, "INR")) },
    { key: "pnl", header: "P&L", numeric: true, cell: (l) => (l.pnl == null ? "–" : <span className={upDown(l.pnl)}>{money(l.pnl, "INR")}</span>) },
  ];
  return (
    <BehindPart label="Expiry today">
      <p className="k-small">{e.settlement}</p>
      {e.positions.map((p) => (
        <div key={p.session} className="k-stack" data-cas-position={p.session}>
          <p className="k-small"><Link className="link" to={`/options/s/${p.session}`}><b>{p.name}</b></Link>
            {" "}at {p.settle_on == null ? "no price yet" : price(p.settle_on, "INR")} ({p.basis}{p.basis.includes("indicative") ? "" : ", indicative"})</p>
          <DataTable stack label={`${p.name}: open legs at the indicative settlement`} columns={cols} rows={p.legs} rowKey={(l) => l.sym} />
          <p className="k-note">Open legs {p.open_pnl == null ? "–" : money(p.open_pnl, "INR")} before charges; legs already closed {money(p.closed_pnl, "INR")}.
            Worked out on the indicative price, which changes until the auction ends.</p>
        </div>
      ))}
    </BehindPart>
  );
}

/** The index levels: each one's close against its level as the auction began, and through the auction its indicative close. */
function Indices({ v }: { v: CasView }) {
  if (!v.indices.length) return null;
  const from = v.auction_start ? `at ${v.auction_start}` : "as it began";
  return (
    <Box title={<>The indices in the auction <Info label="How an index closes">{INDEX}</Info></>} label="The indices in the auction" note={`against the level ${from}`} testId="cas-indices">
      <FigureTiles label="Indices" tiles={v.indices.map((i) => ({ label: i.name, value: i.value == null ? "–" : price(i.value), testId: `cas-index-${i.name.replace(/ /g, "-")}`,
        note: <>{i.indicative != null ? <>indicative close {price(i.indicative)} <Gap g={i.gap} /></> : i.close_gap != null ? <Gap g={i.close_gap} /> : null}{i.start != null && <> from {price(i.start)}</>}</> }))} />
    </Box>
  );
}
const INDEX = "An index isn't auctioned. Through the auction its value uses the constituents' last continuous prices, and the indicative close their indicative prices; the close comes from their final prices.";

function Past({ v, onDay }: { v: CasView; onDay: (day: string) => void }) {
  const [h, error] = usePast(v.history.allowed);
  if (!v.history.allowed) return <BehindPart label="Past auctions"><p className="k-small">Up to 60 days of auction closes (every day StratLab has saved) against the reference price, and each index's close against its value as the auction began, are on the {v.history.plan} plan. <Link className="link" to="/plans">See the {v.history.plan} plan</Link></p></BehindPart>;
  return (
    <BehindPart label="Past auctions">
      {error ? <ErrorState title="The history couldn't be read">{error}</ErrorState> : !h ? <Skeleton label="Reading past auctions" lines={8} /> : !h.days.length ? (
        <EmptyState title="No auctions recorded yet">Each trading day's auction is saved once it is over.</EmptyState>
      ) : (
        <>
          <DataTable stack label="Past auctions" columns={pastCols(onDay)} rows={h.days} rowKey={(d) => d.day} rowAttrs={(d) => ({ "data-cas-day": d.day, className: d.day === v.day ? "on" : "" })} />
          {/* DC-012: 13 days shown although the auctions began on 3 Aug: say from when they are kept */}
          <p className="k-note">Kept from {asOf(h.days[h.days.length - 1].day)}, when StratLab began saving each day's auction ({h.days.length} day{h.days.length === 1 ? "" : "s"} so far); the auctions before that weren't saved here. Pick a day to see its shares in the picture.</p>
        </>
      )}
    </BehindPart>
  );
}
const pastCols = (onDay?: (day: string) => void): Column<CasDay>[] => [
  { key: "day", header: "Day", rowHeader: true, csv: (d) => d.day, cell: (d) => (onDay ? <button type="button" className="link" onClick={() => onDay(d.day)}>{asOf(d.day)}</button> : asOf(d.day)) },
  { key: "n", header: "Stocks", numeric: true, narrow: false, cell: (d) => d.stocks },
  { key: "avg", header: "Average gap, up or down", numeric: true, wrap: true, cell: (d) => (d.avg_abs_gap == null ? "–" : `${d.avg_abs_gap.toFixed(2)}%`) },
  { key: "ud", header: "Against the reference", numeric: true, wrap: true, cell: (d) => <span className="cas-ud">{aboveBelow(d)}</span> },
  { key: "wide", header: "Widest", numeric: true, cell: (d) => (d.widest ? <>{d.widest.symbol} <Gap g={d.widest.gap} /></> : "–") },
  { key: "val", header: "Value traded", numeric: true, tight: false, csvHeader: "Value traded (₹)", csv: (d) => d.value ?? null, sortValue: (d) => d.value ?? null, cell: (d) => (d.value == null ? "–" : inrCompact(d.value)) },
  { key: "n50", header: "NIFTY 50 close", numeric: true, tight: false, cell: (d) => { const n50 = d.indices.find((i) => i.name === "NIFTY 50"); return n50 ? <>{n50.close == null ? "–" : price(n50.close)}<span className="k-sub-line cas-n50"><Gap g={n50.gap} /> from {d.start_at ?? "its start"}</span></> : "–"; } },
];

let kept: CasHistory | null = null;       // the day filter and the list read the same days
function usePast(on: boolean): [CasHistory | null, string | null] {
  const [h, setH] = useState<CasHistory | null>(on ? kept : null), [error, setError] = useState<string | null>(null);
  useEffect(() => {
    if (!on) return;
    let live = true;
    api<CasHistory>("/trade/closing-auction/history").then((x) => { kept = x; if (live) setH(x); }).catch(() => live && setError("The history couldn't be read just now."));
    return () => { live = false; };
  }, [on]);
  return [h, error];
}

export function ClosingAuctionPage() {
  const phone = usePhone();
  const { view: f, set, reset } = useViewState("auction", CAS_PAGE, { gap: [...GAPS.map((o) => o.value), TYPED], bs: [...BOOKS.map((o) => o.value), TYPED], at: PLACE.map((o) => o.value), sz: SIZE.map((o) => o.value), col: COLOUR.map((o) => o.value), grp: GROUP.map((o) => o.value) }, ["day", "q"]);
  const [v, setV] = useState<CasView | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [again, setAgain] = useState(0);
  const [stale, setStale] = useState(false);   // a poll failed while the last read is still on the page

  useEffect(() => {
    let live = true, timer: number | undefined, have = false;
    const load = () => api<CasView>(`/trade/closing-auction${f.day ? `?day=${encodeURIComponent(f.day)}` : ""}`).then((x) => {
      if (!live) return;
      have = true;
      setV(x);
      setError(null); setStale(false);
      if (f.day) return;                                     // an earlier day doesn't change
      if (LIVE_PHASES.includes(x.phase)) timer = window.setTimeout(load, REFRESH_MS);
      else if (x.phase === "preopen") timer = window.setTimeout(load, PREOPEN_MS);          // so the page moves to "continuous trading" at the open
    }).catch((e) => {
      if (!live) return;
      // with a read already on the page, keep it, say so, and keep polling; the error card is for a page with nothing to show
      if (have) { setStale(true); timer = window.setTimeout(load, REFRESH_MS); }
      else setError(f.day ? (e as Error).message || "That day's auction couldn't be read." : "The closing auction couldn't be read just now. Try again in a minute.");
    });
    setError(null); load();
    return () => { live = false; window.clearTimeout(timer); };
  }, [again, f.day]);

  const allowed = !!v?.history.allowed, [past] = usePast(allowed);
  const all = useMemo(() => (v ? sharesOf(v) : []), [v]), rows = useMemo(() => orderShares(filterShares(all, f), f.sort), [all, f]);
  const final = !!v && isFinal(v), orders = all.some((r) => r.buy != null), caps = all.some((r) => r.cap), told = toldOf(rows);
  const by = f.at === "buy" && orders ? "buy" : "gap", tint = f.col === "book" && orders ? "book" : "gap", size = f.sz === "cap" && !caps ? "value" : f.sz;
  const lands = final ? "Final price" : "Indicative price", day = v?.day ? fmtDate(v.day, { year: false }) : "";
  const sectors = useMemo(() => { const n = new Map<string, number>(); for (const r of all) n.set(r.sector, (n.get(r.sector) ?? 0) + 1); return [...n].sort((a, b) => Number(a[0] === "Other") - Number(b[0] === "Other") || b[1] - a[1] || a[0].localeCompare(b[0])); }, [all]);

  const drawn = useMemo(() => rows.filter((r) => (by === "buy" ? r.buy : r.gap) != null), [rows, by]);
  const scale = useMemo(() => auctionScale(drawn.map((r) => r.gap ?? 0), by), [drawn, by]);
  const { items, lanes } = useMemo(() => {
    const far = by === "gap" && !f.grp ? farOut(drawn, phone ? 1 : 3) : new Set<string>();
    const top = new Set(sectors.slice(0, 9).map(([s]) => s)), lane = (r: Share) => (f.grp === "sector" ? (top.has(r.sector) ? r.sector : "Other sectors") : f.grp === "book" ? r.side ?? "none" : "");
    const items = drawn.map((r): SpreadItem => ({ id: r.symbol, at: by === "buy" ? r.buy! : r.gap!, size: size === "same" ? 1 : Math.max(size === "qty" ? r.qty ?? 0 : size === "cap" ? r.cap ?? 0 : r.value ?? 0, 1e-9), name: r.name === r.symbol ? r.symbol : `${r.name} (${r.symbol})`, short: r.symbol, row: lane(r),
      tone: tint === "book" ? (r.side ? TONE[r.side] : "sand") : r.gap == null || Math.abs(r.gap) < 0.005 ? "sand" : r.gap > 0 ? "up" : "down", href: `/research/IN/${encodeURIComponent(r.symbol)}`, ...(far.has(r.symbol) ? { call: r.symbol } : {}),
      facts: [`${gapText(r.gap)} against the reference`, `${price(r.price, "INR")} from ${price(r.ref, "INR")}`, ...(r.value ? [`${inrCompact(r.value)}, ${qtyText(r.qty)} shares`] : []), ...(r.buy != null ? [`${Math.round(r.buy)}% of the shares wanted were to buy`] : []), ...(r.industry ? [r.industry] : [])] }));
    if (!f.grp) return { items, lanes: undefined };
    const order = f.grp === "book" ? ["buy", "even", "sell", "none"] : [...sectors.slice(0, 9).map(([s]) => s), "Other sectors"];
    return { items, lanes: order.filter((id) => items.some((x) => x.row === id)).map((id): SpreadRow => { const n = items.filter((x) => x.row === id).length; return { id, name: f.grp === "book" ? LANE[id as Side] : id, note: `${n} share${n === 1 ? "" : "s"}`, height: n > 60 ? 150 : n > 20 ? 96 : 60 }; }) };
  }, [drawn, by, tint, size, f.grp, sectors, phone]);

  const off = (k: (typeof CAS_FILTERS)[number]) => () => set({ [k]: "" }), clear = () => reset([...CAS_FILTERS]);
  const SH = [{ value: "", label: `All ${all.length || ""}`.trim() }, { value: "up", label: "Higher than the reference" }, { value: "down", label: "Lower than the reference" }, { value: "same", label: "At the reference" }, ...(v?.nifty50?.length ? [{ value: "n50", label: "NIFTY 50" }] : [])];
  const days = dayOptions(v?.latest ?? v?.day, (past?.days ?? []).map((d) => d.day)), SEC = [{ value: "", label: "Any" }, ...sectors.map(([s, n]) => ({ value: s, label: `${s} ${n}` }))];
  const chips = filterChips([{ label: "Day", value: f.day, options: [...days, { value: f.day, label: fmtDate(f.day, { year: false }) }], onRemove: off("day") }, { label: "Shares", value: f.sh, options: SH, onRemove: off("sh") }, { label: "Sector", value: f.sec, onRemove: off("sec") }, { label: "Gap", value: f.gap, options: GAPS, unit: "%", onRemove: off("gap") }, { label: "Buyers or sellers", value: f.bs, options: BOOKS, unit: "%", onRemove: off("bs") }, { label: "Find", value: f.q, onRemove: off("q") }]);

  const cols: Column<Share>[] = [
    { key: "stock", header: "Stock", rowHeader: true, sortable: true, csv: (r) => r.symbol, cell: (r) => <Link className="link" to={`/research/IN/${encodeURIComponent(r.symbol)}`} title={r.name}><b>{r.symbol}</b></Link> },
    // LIVE19B (LIVE18B-014): the column's head says final or indicative; a row says it only where it differs from the head
    { key: "price", header: lands, numeric: true, tight: false, sortable: true, csv: (r) => r.price, cell: (r) => <>{r.price == null ? "–" : price(r.price, "INR")}{!!r.final_out !== final && <span className="k-sub-line">{r.final_out ? "final" : "indicative"}</span>}</> },
    { key: "gap", header: "Gap", numeric: true, tight: false, sortable: true, csvHeader: "Gap to reference (%)", csv: (r) => r.gap, cell: (r) => <Gap g={r.gap} /> },
    { key: "ref", header: "Reference", numeric: true, tight: false, sortable: true, csv: (r) => r.ref, cell: (r) => (r.ref == null ? "–" : price(r.ref)) },
    { key: "band", header: "Allowed band", numeric: true, narrow: false, sortable: false, csv: (r) => (r.lower != null && r.upper != null ? `${r.lower} to ${r.upper}` : null), cell: (r) => (r.lower != null && r.upper != null ? `${price(r.lower)} to ${price(r.upper)}` : "–") },
    { key: "qty", header: final ? "Quantity" : "Indicative quantity", numeric: true, tight: false, sortable: true, csv: (r) => r.qty, cell: (r) => qtyExact(r.qty) },
    { key: "value", header: "Value", numeric: true, tight: false, sortable: true, csvHeader: "Value (₹)", csv: (r) => (r.value == null ? null : Math.round(r.value)), cell: (r) => (r.value == null ? "–" : inrCompact(r.value)) },
    ...(orders ? [{ key: "book", header: "Wanted to buy", sortable: true, csvHeader: "Wanted to buy (% of shares ordered)", csv: (r: Share) => (r.buy == null ? null : Math.round(r.buy * 10) / 10), cell: (r: Share) => (r.buy == null ? "–" : <span className="cas-book" title={`${qtyExact(r.buy_qty)} to buy, ${qtyExact(r.sell_qty)} to sell`}><TwoSides part={r.buy} /><span>{Math.round(r.buy)}% buy</span></span>) }] : []),
    { key: "sector", header: "Sector", narrow: false, sortable: true, csv: (r) => r.industry, cell: (r) => <span className="cas-sector" title={r.industry || undefined}>{r.industry || "–"}</span> },
    ...(orders ? [{ key: "buyq", header: "Shares wanted to buy", numeric: true, sortable: false, csv: (r: Share) => r.buy_qty, cell: (r: Share) => qtyExact(r.buy_qty) }, { key: "sellq", header: "Shares wanted to sell", numeric: true, sortable: false, csv: (r: Share) => r.sell_qty, cell: (r: Share) => qtyExact(r.sell_qty) }] : []),
    ...(all.some((r) => r.imbalance != null) ? [{ key: "imb", header: "Unmatched", numeric: true, sortable: true, csv: (r: Share) => r.imbalance, cell: (r: Share) => qtyExact(r.imbalance) }] : []),
    { key: "name", header: "Company", sortable: false, wrap: true, csv: (r) => r.name, cell: (r) => r.name },
    { key: "cap", header: "Market value", numeric: true, sortable: true, csvHeader: "Market value (₹ cr)", csv: (r) => r.cap, cell: (r) => (r.cap == null ? "–" : inrCompact(r.cap * 1e7)) },
  ];
  // the shares left unmatched stand in the list by themselves while there are any (through the auction); after it they are all nothing, and are a column to add
  const extra = EXTRA.filter((k) => k !== "imb" || final || !anyValue(all, (r) => r.imbalance, false)), noPrice = all.length > 0 && told.of === 0 && !chips.length;
  const higher = final ? "Ended higher" : "Higher now", lower = final ? "Ended lower" : "Lower now", held = !!v && !!f.day && v.day !== f.day, count = (n: number) => (v ? String(n) : "–");
  const e = v?.expiry, due = !!e && (e.series.length > 0 || e.positions.length > 0), shown = shownColumns(cols, f.cols, extra);

  return (
    <div className="k-page cas-page">
      <CalmHead eyebrow={eyebrowOf("/trade/closing-auction")} title="Closing auction" asOf={dateOnceIn(v ?? error, v && (final || !v.as_of) && v.day ? v.day : v?.as_of ?? v?.day)}
        lede={!v ? "Each share's final price against its reference, in the day's closing auction." : <>{!all.length ? "Each trading day's auction shows here once it has run." : final ? `Final prices of ${day}.` : `Indicative prices${v.as_of ? ` as of ${time(v.as_of)}` : ""}: they change until the auction ends.`}<Next v={v} /></>}
        infoLabel="What the numbers are" info={v?.note ?? "From the exchange's closing auction data."}>
        {v ? <Now v={v} /> : <div className="cas-now" aria-hidden="true" />}
      </CalmHead>

      {error && !v ? <ErrorState title="The closing auction couldn't be read" action={f.day ? { label: "Show the latest auction", onClick: off("day") } : { label: "Try again", onClick: () => setAgain((x) => x + 1) }}>{error}</ErrorState> : <>
        {(!v || all.length > 0) && <FigureTiles label="The auction in figures" cols={5} tiles={[
          { icon: "upload", tint: "green", label: higher, value: count(told.up), tone: told.up ? "up" : undefined, note: told.of ? `of ${told.of} share${told.of === 1 ? "" : "s"}` : "than the reference", testId: "cas-up" },
          { icon: "download", tint: "red", label: lower, value: count(told.down), tone: told.down ? "down" : undefined, note: v ? `${told.of - told.up - told.down} at the reference` : "than the reference", testId: "cas-down" },
          { icon: "scale", tint: "blue", label: "Middle gap", value: told.middle == null ? "–" : gapText(told.middle), note: "against the reference" },
          { icon: "line", tint: "green", label: "Biggest rise", value: told.most ? gapText(told.most.gap) : "–", tone: told.most ? "up" : undefined, note: told.most?.symbol ?? (v ? "none stands higher" : "against the reference") },
          { icon: "fall", tint: "red", label: "Biggest fall", value: told.least ? gapText(told.least.gap) : "–", tone: told.least ? "down" : undefined, note: told.least?.symbol ?? (v ? "none stands lower" : "against the reference") }]} />}
        <FilterBar onReset={clear} chips={chips}>
          <FindBox label="Find a stock" value={f.q} onChange={(q) => set({ q })} />
          <Pick label="Day" value={f.day} fallback="" onChange={(x) => set({ day: x })} options={f.day && !days.some((d) => d.value === f.day) ? [...days, { value: f.day, label: fmtDate(f.day, { year: false }) }] : days} disabled={!!v && !allowed} testId="cas-day" />
          <Pick label="Shares" value={f.sh} fallback="" onChange={(x) => set({ sh: x })} options={SH} />
          <Pick label="Sector" value={f.sec} fallback="" onChange={(x) => set({ sec: x })} options={SEC} />
          <Pick label="Gap" value={f.gap} fallback="" onChange={(x) => set({ gap: x })} options={GAPS} testId="cas-gap" custom={{ kind: "range", unit: "%", ...holdsOf(all.map((r) => r.gap)) }} />
          <Pick label="Buyers or sellers" value={f.bs} fallback="" onChange={(x) => set({ bs: x })} options={BOOKS} disabled={!!v && !orders} custom={{ kind: "range", unit: "%", ...holdsOf(all.map((r) => r.buy)) }} />
        </FilterBar>
        {stale && <p className="k-note" role="status" data-testid="cas-stale">The latest update didn't come through, so this is the last one received. It tries again every {REFRESH_MS / 1000} seconds.</p>}
        {error && <p className="k-note" role="status">{error}</p>}
        {v && e && due && <TradeBoxes page="auction-expiry" label="Expiry today" rows={[{ id: "cas-expiry", icon: "calendar", tint: "orange", name: e.series.length ? `Expiry today: ${e.series.join(", ")}` : "Your options expiring today",
          count: e.positions.length || null, what: e.settlement, body: () => <Expiry v={v} /> }]} />}

        {!v ? <Card className="viz-card"><div className="viz-part"><PictureWait high={phone ? 760 : 640} label="Reading the closing auction" /></div></Card>
          : !all.length ? <Card><EmptyState title="No auction recorded yet">Each trading day's auction shows here once it has run.</EmptyState></Card>
          : <Box testId="cas-picture" label="Every share by its gap to the reference" title={by === "buy" ? "How much of what was wanted was to buy" : `${lands} against the reference`} tools={
            <ViewControls label="How the picture is drawn">
              <Pick label="Place by" value={by} fallback="gap" onChange={(x) => set({ at: x })} options={orders ? PLACE : PLACE.slice(0, 1)} />
              <Pick label="Size by" value={size} fallback="value" onChange={(x) => set({ sz: x })} options={SIZE.filter((o) => o.value !== "cap" || caps)} />
              <Pick label="Colour by" value={tint} fallback={orders ? "book" : "gap"} onChange={(x) => set({ col: x })} options={orders ? COLOUR : COLOUR.slice(1)} />
              <Pick label="Group by" value={f.grp} fallback="" onChange={(x) => set({ grp: x })} options={orders ? GROUP : GROUP.slice(0, 2)} />
            </ViewControls>}>
            <div className={held ? "cas-held" : undefined} aria-busy={held || undefined}>
              {noPrice ? <EmptyState title="No price yet">{phaseText(v.phase, v.timetable)}</EmptyState>
                : !drawn.length ? <EmptyState title="No share matches these filters" action={{ label: "Clear filters", onClick: clear }}>Try a wider gap, or another word.</EmptyState>
                : <Spread items={items} rows={lanes} min={scale.min} max={scale.max} ticks={scale.ticks} mark={{ at: by === "buy" ? 50 : 0 }} height={phone ? 300 : 270} big={f.grp ? 17 : phone ? 24 : drawn.length > 60 ? 28 : 34} small={3.4} testId="cas-swarm"
                  label={`${items.length} shares by ${by === "buy" ? "how much of what was wanted was to buy" : `how far the ${lands.toLowerCase()} is from the reference`}. The list below has every one.`} />}
              <Key items={tint === "book" ? [{ tone: "up", text: final ? "More to buy at the end" : "More to buy" }, { tone: "down", text: "More to sell" }, { tone: "sand", text: `About even (${EVEN[0]} to ${EVEN[1]}% to buy)` }] : [{ tone: "up", text: "Higher than the reference" }, { tone: "down", text: "Lower" }, { tone: "sand", text: "At the reference" }]} />
            </div>
          </Box>}
        {v && all.length > 0 && <Indices v={v} />}
        {v && all.length > 0 && <Box id="cas-shares" testId="cas-shares" title={chips.length ? "The shares these filters leave" : "F&O shares in the auction"} note={`${rows.length}${told.value ? `, ${inrCompact(told.value)} ${final ? "changed hands" : "so far"}` : ""}`}
          tools={<><ColumnPick all={cols} value={f.cols} extra={extra} onChange={(x) => set({ cols: x })} /><CsvButton name={`closing auction ${v.day ?? ""}`.trim()} label="The shares in the auction" columns={cols} rows={rows} /></>}>
          <DataTable label="F&O stocks in the closing auction" columns={shown} rows={rows} rowKey={(r) => r.symbol} rowAttrs={(r) => ({ "data-cas-stock": r.symbol })} stack empty="No stock matches that."
            sort={{ key: f.sort.replace("-", ""), desc: auctionSortDown(f.sort), onSort: (k) => set({ sort: nextAuctionSort(f.sort, k) }) }} />
        </Box>}
        {v && <TradeBoxes page="auction" label="More about the closing auction" rows={[
          { id: "cas-past", testId: "cas-past", icon: "calendar", tint: "teal", name: "Past auctions", what: "Every day kept, with a download", count: past?.days.length ?? null, csv: past?.days.length ? { name: "closing auctions past", label: "Past auctions", columns: pastCols(), rows: past.days } : null, body: () => <Past v={v} onDay={(d) => { set({ day: d === v.latest ? "" : d }); window.scrollTo({ top: 0 }); }} /> },
          !!v.expiry.proposal && { id: "cas-rules", icon: "news", tint: "purple", name: "Rule changes coming", what: "What is proposed, and what is in force", body: () => <Coming v={v} /> },
          // "today's" only on a trading day (DC-010: "Today's timetable" on a Saturday)
          { id: "cas-times", testId: "cas-times", icon: "list", tint: "blue", name: v.trading_day ? "Today's timetable" : "The auction's timetable", what: "Each step of the auction, by the clock", body: () => <Timeline v={v} /> },
          { id: "cas-made", icon: "doc", tint: "grey", name: "How an index closes", what: "And what each number is", body: () => (
            <HowMade><FactBoxes label="What each number is" facts={[
              { icon: "bars", tint: "blue", name: "How an index closes", text: INDEX }, { icon: "scale", tint: "blue", name: "The gap", text: v.note },
              { icon: "coins", tint: "gold", name: "Value", text: "The price times the quantity." },
              { icon: "people", tint: "green", name: "Wanted to buy", text: `The shares on buy orders out of all the shares ordered${final ? " when the auction ended" : ""}; between ${EVEN[0]} and ${EVEN[1]}% is called about even. A day saved before its orders were kept with it shows its prices and quantities only.` },
              { icon: "calendar", tint: "orange", name: "On an expiry day", text: v.expiry.settlement },
              { icon: "doc", tint: "grey", name: "The rules", text: `SEBI's circular of 16 Jan 2026 and the exchange's circulars on the closing auction, the timetable in force since ${fmtDate(v.timetable.since)}.` },
              { icon: "play", tint: "purple", name: "In paper trading", text: "The same timetable runs StratLab's paper trading: F&O stocks stop continuous fills when the auction starts, and a square-off after that fills at the auction's closing price." }]} /></HowMade>) }]} />}
      </>}
    </div>
  );
}
