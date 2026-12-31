import { useMemo, useState, type ReactNode } from "react";
import { TYPED } from "../lib/viewState";
import { beside } from "./viz/Scatter";
import { contracts, contractsShort, crore, dayName, OF_WORD, PARTICIPANTS, pct, posHeadline, posKey, ratio, shortDay, signed, strike, WHO_COLOUR, type ChainFacts, type PartPoint, type PosOf, type PRow, type StrikeRow, type Summary } from "../lib/positioning";
import { signTone } from "../lib/format";
import { Link } from "react-router-dom";
import { Seg, Signed, Skeleton, type Column } from "./kit";
import { Box, BoxRow, FigureTiles, SlimRow, SplitBar, type FigureTile, type IconName, type Tint } from "./kit/blocks";
import { PairLines } from "./trade/PickBoxes";
import { Lines, PickMenu, useSize } from "./viz";
import "./positionpic.css";

/* Positioning's three cards (the overhaul, 30 Dec): who is bought and who is sold in the exchange's contracts, day by day; what each of the four holds, one same box for each;
 * and where one index's options are open at each strike. Every number in them is also in the tables, which follow the same filters. */

export const POS_DEFAULT = { seg: "idx", kind: "oi", index: "NIFTY", expiry: "current", at: "oi", of: "fut", show: "share", who: "fii,client", since: "all" };
export type PosView = typeof POS_DEFAULT;
export const POS_ALLOWED = { seg: ["idx", "stk"], kind: ["oi", "vol"], expiry: ["current", "next"], at: ["oi", "chg", "vol"], of: ["fut", "call", "put"], show: ["share", "net"], since: ["1w", "1m", "3m", "6m", "ytd", "1y", "2y", "3y", "5y", "all", TYPED] } as const;
/** The participants as the page names them, each with its own colour wherever it is drawn. */
const NAMES: Record<string, { name: string; tone: string; icon: IconName; tint: Tint; code?: string }> = {
  fii: { name: "Foreign funds", tone: WHO_COLOUR.fii.line, icon: "globe", tint: "orange", code: "FII" }, client: { name: "Ordinary clients", tone: WHO_COLOUR.client.line, icon: "person", tint: "purple" },
  dii: { name: "Indian funds", tone: WHO_COLOUR.dii.line, icon: "bank", tint: "blue", code: "DII" }, pro: { name: "Brokers' own desks", tone: WHO_COLOUR.pro.line, icon: "wallet", tint: "gold" } };
const ORDER = ["fii", "client", "dii", "pro"];
export const posWho = (v: string) => ORDER.filter((id) => v.split(",").includes(id));

/** Calls above the line and puts below it at every strike, with the index's own level drawn through. */
export function StrikesPicture({ rows, mode, spot, name, unit }: { rows: StrikeRow[]; mode: "oi" | "chg" | "vol"; spot?: number | null; name: string; unit: string }) {
  const [box, { w, h }] = useSize<HTMLDivElement>();
  const [on, setOn] = useState<number | null>(null);
  const list = useMemo(() => [...rows].sort((a, b) => a.strike - b.strike), [rows]);
  const val = (r: StrikeRow, side: "call" | "put") => r[`${side}_${mode}`];
  const max = Math.max(1, ...list.flatMap((r) => [Math.abs(val(r, "call") ?? 0), Math.abs(val(r, "put") ?? 0)]));
  const n = list.length, bw = w / Math.max(1, n), mid = 24, top = 20 /* the line of names over the tallest bar */, reach = (h - top * 2 - mid) / 2, half = top + reach, gap = bw > 14 ? 1.5 : 0.75;
  const every = Math.max(1, Math.ceil(58 / Math.max(1, bw)));
  // the strikes named: round ones, as many as fit
  const step = n > 1 ? list[1].strike - list[0].strike : 1, unitStep = step * every, round = [2, 2.5, 4, 5, 10, 20].map((k) => k * step).find((k) => k >= unitStep) ?? unitStep;
  const sx = spot != null && n > 1 && spot >= list[0].strike && spot <= list[n - 1].strike ? (spot - list[0].strike) / (list[n - 1].strike - list[0].strike) * (w - bw) + bw / 2 : null;
  const hit = on != null ? list[on] : null;
  const word = mode === "oi" ? "open" : mode === "chg" ? "added since the day before" : "traded that day";
  return (
    <div className="pos-strikes" ref={box} data-testid="strikes-picture" data-n={n} data-name={name}>
      {w > 80 && h > 80 && (
        <svg width={w} height={h} role="img" aria-label={`${name} options, contracts ${word} at each strike: calls above the line, puts below it. ${n} strikes, ${strike(list[0]?.strike)} to ${strike(list[n - 1]?.strike)}. The strike table below has every figure.`} onPointerLeave={() => setOn(null)}>
          {list.map((r, i) => {
            const c = val(r, "call"), p = val(r, "put"), ch = Math.abs(c ?? 0) / max * reach, ph = Math.abs(p ?? 0) / max * reach, x = i * bw + gap;
            return (
              <g key={r.strike} onPointerEnter={() => setOn(i)} onPointerDown={() => setOn(i)}>
                <rect className={on === i ? "pos-hit on" : "pos-hit"} x={i * bw} y={0} width={bw} height={h} />
                {!!c && <rect className={`pos-c${c < 0 ? " cut" : ""}`} x={x} y={half - ch} width={Math.max(1, bw - gap * 2)} height={ch} rx="2" />}
                {!!p && <rect className={`pos-p${p < 0 ? " cut" : ""}`} x={x} y={half + mid} width={Math.max(1, bw - gap * 2)} height={ph} rx="2" />}
                {Math.abs(r.strike % round) < 1e-6 && i * bw + bw / 2 > 20 && i * bw + bw / 2 < w - 20 && <text x={i * bw + bw / 2} y={half + 17} textAnchor="middle">{strike(r.strike)}</text>}
              </g>);
          })}
          {sx != null && <>{/* the line steps over the row of strikes, whose own number may stand there */}<path className="viz-mark" fill="none" d={`M${sx},17V${half}M${sx},${half + mid}V${h}`} /><text className="viz-strong" x={Math.min(w - 60, Math.max(150, sx))} y={12} textAnchor="middle">{name} {strike(spot)}</text></>}
          <text className="pos-ct" x={0} y={12}>Calls {mode === "vol" ? "traded" : "open"}</text>
          <text className="pos-pt" x={0} y={h - 4}>Puts {mode === "vol" ? "traded" : "open"}</text>
        </svg>)}
      {hit && (
        <div className="viz-tip" style={beside({ x: on! * bw + bw / 2, y: half / 2, r: bw / 2 }, w, h)}>
          <b>Strike {strike(hit.strike)}</b>
          <span>Calls open <strong>{contracts(hit.call_oi)}</strong>{hit.call_chg != null && <> (<Signed value={hit.call_chg} fmt={signed} />)</>}</span>
          <span>Calls traded <strong>{contracts(hit.call_vol)}</strong></span>
          <span>Puts open <strong>{contracts(hit.put_oi)}</strong>{hit.put_chg != null && <> (<Signed value={hit.put_chg} fmt={signed} />)</>}</span>
          <span>Puts traded <strong>{contracts(hit.put_vol)}</strong></span>
          <span>{unit}</span>
        </div>)}
    </div>
  );
}

/** Who holds what at the last close: one same box for each of the four, its bought and sold contracts as a bar. */
function WhoBoxes({ rows, k, chg, since }: { rows: PRow[]; /** the contracts, as the file names them: fut_idx, opt_stk_call */ k: string; chg: string; since: string }) {
  const at = (r: PRow, end: string) => { const v = r[`${k}_${end}`]; return typeof v === "number" ? v : null; };
  return (
    <div className="pos-who" data-testid="pos-day" role="group" aria-label="What each of the four holds">
      {ORDER.map((id) => {
        const r = rows.find((x) => x.id === id), long = r && at(r, "long"), short = r && at(r, "short");
        if (!r || long == null || short == null) return null;
        const share = at(r, "long_pct") ?? (long + short ? (long / (long + short)) * 100 : null), net = at(r, "net") ?? long - short, day = typeof r[chg] === "number" ? (r[chg] as number) : null, w = NAMES[id];
        return (
          <BoxRow key={id} testId={`pos-who-${id}`} icon={w.icon} tint={w.tint} name={`${w.name}${w.code ? ` (${w.code})` : ""}`}
            below={<>
              <SplitBar thin label={`${w.name}, contracts`} parts={[{ id: "bought", name: "bought", value: long, tint: "blue" }, { id: "sold", name: "sold", value: short, tint: "grey" }]} />
              <p className="pos-sides2"><span>{contracts(long)} bought</span><span>{contracts(short)} sold</span></p>
              <PairLines rows={[["Bought less sold", <Signed value={net} fmt={signed} />], day != null && [since, <Signed value={day} fmt={signed} />]]} /></>}>
            {share == null ? "nothing open" : <span className={share > 50 ? "k-up" : share < 50 ? "k-down" : undefined}>{pct(share)} bought</span>}
          </BoxRow>);
      })}
    </div>);
}

const whoOf = (view: PosView) => (posWho(view.who).length ? posWho(view.who) : ["fii", "client"]);
/** Whose lines are drawn: one to all four of them. */
export function WhoPick({ view, set }: { view: PosView; set: (p: Partial<PosView>) => void }) {
  const who = whoOf(view);
  return <PickMenu label="Who" noun="groups" any="Foreign funds, clients" usual={POS_DEFAULT.who.split(",")} on={who} options={ORDER.map((id) => ({ value: id, label: `${NAMES[id].name} (${PARTICIPANTS.find(([p]) => p === id)![1]})` }))}
    onToggle={(id) => { const next = ORDER.filter((x) => (x === id ? !who.includes(x) : who.includes(x))); if (next.length) set({ who: next.join(",") }); }} />;
}
const whatOf = (view: PosView) => `${view.seg === "idx" ? "Index" : "Stock"} ${OF_WORD[view.of as PosOf]}`;
/** The lines drawn, as a table's columns: the day, then a figure for each of them. */
/** What the drawn days count, once, over the table: said in each heading it took three lines a day on a phone. */
export const drawnSays = (view: PosView) => `${whatOf(view)}, ${view.show === "share" ? "the share that is bought" : "bought less sold, in contracts"}`;
export function drawnDays(view: PosView): Column<PartPoint>[] {
  const k = posKey(view.seg as "idx" | "stk", view.of as PosOf, view.show as "share" | "net"), share = view.show === "share", at = (p: PartPoint, id: string) => p[id as "fii"]?.[k] ?? null;
  return [{ key: "day", header: "Day", rowHeader: true, cell: (p) => dayName(p.day), sortValue: (p) => p.day, csv: (p) => p.day.slice(0, 10) }, ...whoOf(view).map((id): Column<PartPoint> => ({ key: id, header: NAMES[id].name, csvHeader: `${NAMES[id].name}, ${whatOf(view).toLowerCase()} ${share ? "bought, %" : "net, contracts"}`, numeric: true, line: true,
    cell: (p) => { const v = at(p, id); return v == null ? "–" : share ? pct(v) : <Signed value={v} fmt={signed} />; }, sortValue: (p) => at(p, id), csv: (p) => at(p, id) ?? "" }))];
}

export function PositionPicture({ s, history, chain, view, set, tables }: { s: Summary; /** the stored days of the period picked; null while it is read, "none" when the plan has no history */ history: PartPoint[] | null | "error" | "none";
  chain: ChainFacts | null | "error"; view: PosView; set: (p: Partial<PosView>) => void; /** the boxes that open at the foot of "Who holds what" */ tables: ReactNode }) {
  const seg = view.seg as "idx" | "stk", of = view.of as PosOf, show = view.show as "share" | "net", who = whoOf(view), vol = view.kind === "vol";
  const rows = s.participants.oi, k = posKey(seg, of, show), head = posHeadline(rows, seg, of);
  const what = whatOf(view);
  const pts = useMemo(() => (Array.isArray(history) ? history : []), [history]);
  const days = useMemo(() => pts.map((p) => p.day.slice(0, 10)), [pts]);
  const f = show === "share" ? (v: number) => `${v.toFixed(1)}%` : (v: number) => signed(v);
  const lines = useMemo(() => who.map((id) => {
    const values = pts.map((p) => p[id as "fii"]?.[k] ?? null), now = values[values.length - 1];
    return { id, name: NAMES[id].name, tone: NAMES[id].tone, values, text: now == null ? NAMES[id].name : `${NAMES[id].name}, now ${show === "share" ? `${now.toFixed(1)}% bought` : signed(now)}` };
  }), [pts, k, view.who, show]); // eslint-disable-line react-hooks/exhaustive-deps
  const held = vol ? s.participants.vol ?? [] : rows, base = of === "fut" ? `fut_${seg}` : `opt_${seg}_${of}`;
  const flow = (label: string, x: number | null | undefined): FigureTile | null => (x == null ? null : { label, value: crore(x, true), tone: signTone(x), note: `${x < 0 ? "sold more than bought" : x > 0 ? "bought more than sold" : "bought as much as sold"}${s.cash.as_of ? `, ${shortDay(s.cash.as_of)}` : ""}` });
  const c = chain && chain !== "error" && chain.source ? chain : null;
  const puts = c?.pcr?.oi;
  const at: (FigureTile | null)[] = c ? [
    c.top?.call ? { label: "Most calls open", value: strike(c.top.call.strike), note: `${contracts(c.top.call.oi)} open; often read as a ceiling` } : null,
    c.top?.put ? { label: "Most puts open", value: strike(c.top.put.strike), note: `${contracts(c.top.put.oi)} open; often read as a floor` } : null,
    puts != null ? { label: "Puts for each call", value: ratio(puts), note: `${puts < 1 ? "fewer puts than calls" : puts > 1 ? "more puts than calls" : "as many puts as calls"}; traded ${ratio(c.pcr?.vol)}` } : null,
    c.max_pain != null ? { label: "Max pain", value: strike(c.max_pain), note: "where buyers lose most, near the money" } : null,
    c.atm_iv != null ? { label: "Expected swing", value: `${c.atm_iv.toFixed(2)}%`, note: `a year, from the ${strike(c.atm)} options' prices` } : null] : [];
  const mode = view.at as "oi" | "chg" | "vol", hasChg = !!c?.rows.some((r) => r.call_chg != null || r.put_chg != null);
  const asOf = s.participants.as_of;
  return (
    <div id="pos-picture" className="pos-boards" data-testid="pos-picture">
      <Box testId="pos-lines-card" title={head?.title ?? "Who is bought and who is sold"} note={`${what.toLowerCase()}${days.length > 1 ? `, ${days.length} trading days` : ""}`}>
        {head && <p className="pos-sub">{head.sub}</p>}
        {history === "none" ? <SlimRow icon="lock" name="Day by day" actions={<Link to="/plans" className="btn quiet sm">See the {s.plan_needed} plan</Link>}>The two lines over every stored day are on the {s.plan_needed} plan; each group's figures at the last close are below.</SlimRow>
          : history === null ? <div className="viz-lines"><Skeleton label="Reading the stored days" /></div>
          : history === "error" ? <p className="k-note">The stored days couldn't be read just now; the day's own figures are below.</p>
          : days.length < 2 ? <p className="k-note">Not enough days in this period to draw.</p>
          : <>
            <Lines days={days} lines={lines} label={`${what}, ${show === "share" ? "share that is bought" : "net contracts"}`} fmt={f} mark={show === "share" ? (v) => `${v.toFixed(0)}%` : contractsShort} zero={show === "net"}
              base={show === "share" ? { value: 50, label: "Half bought, half sold" } : { value: 0, label: "Bought and sold alike" }} dayText={dayName} testId="pos-lines" />
            <p className="k-note">{show === "share" ? "Each line is the share that is bought" : "Each line is contracts bought less sold"}, read at the day's close from the exchange's participant files. Point at a day for its figures.</p>
          </>}
      </Box>
      <Box testId="pos-holds" title="Who holds what" note={`${vol ? "" : "open "}${what.toLowerCase()} ${vol ? "traded" : "at the close"}${asOf ? ` on ${shortDay(asOf)}` : ""}`}
        tools={<><Seg label="Index or stock contracts" value={seg} onChange={(v) => set({ seg: v })} options={[{ value: "idx", label: "Index" }, { value: "stk", label: "Stock" }]} />
          <Seg label="Open interest or volume" value={view.kind} onChange={(v) => set({ kind: v })} options={[{ value: "oi", label: "Open" }, { value: "vol", label: "Traded" }]} /></>}>
        {held.length ? <WhoBoxes rows={held} k={base} chg={`${base}_net_chg`} since={s.participants.prev ? `Since ${shortDay(s.participants.prev)}` : "Since the trading day before"} />
          : <p className="k-note">No {vol ? "volume" : "open interest"} file is stored yet; it appears here once the exchange's file for a trading day is read.</p>}
        <FigureTiles label="The cash market, the last day" testId="pos-cash-tiles" tiles={[flow("Foreign funds, shares", s.cash.fii?.net), flow("Indian funds, shares", s.cash.dii?.net)]} />
        {tables}
      </Box>
      <Box testId="pos-strikes-card" title={`Where the ${view.index} options are`} note={[c?.expiry && `expiry ${dayName(c.expiry)}`, c && (mode === "oi" ? "contracts open at each strike" : mode === "chg" ? "contracts added since the day before; an outline is a cut" : "contracts traded that day at each strike")].filter(Boolean).join(", ")}>
        {chain === null ? <div className="pos-strikes"><Skeleton label={`Reading ${view.index}'s chain`} /></div>
          : !c || !c.rows.length ? <p className="k-note">No option chain for {view.index} right now; it is read while the market trades.</p>
          : mode === "chg" && !hasChg ? <p className="k-note">No recording of this expiry from the trading day before, so there's no change to show yet.</p>
          : <StrikesPicture rows={c.rows} mode={mode} spot={c.spot} name={view.index} unit={c.unit === "shares" ? "Counted in shares" : c.lot ? `In contracts of ${c.lot} shares` : "In contracts"} />}
        <FigureTiles label={`${view.index} options, the figures`} testId="pos-chain-tiles" tiles={at} />
      </Box>
    </div>
  );
}
