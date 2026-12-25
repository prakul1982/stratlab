import { useMemo, useState } from "react";
import { cutPoints } from "../lib/range";
import { beside } from "./viz/Scatter";
import { contracts, contractsShort, crore, dayName, OF_WORD, PARTICIPANTS, pct, posHeadline, posKey, ratio, shortDay, signed, strike, type ChainFacts, type PartPoint, type PosOf, type PRow, type StrikeRow, type Summary } from "../lib/positioning";
import { signTone } from "../lib/format";
import { vixNum, vixPercentileLine, type Vix } from "../lib/vix";
import { Card, CsvButton, Signed, Skeleton, type Column } from "./kit";
import { FigureStrip, Lines, Pick, PickMenu, useSize, ViewControls } from "./viz";
import type { Figure } from "../lib/viz";
import "./positionpic.css";

/* Positioning's picture (Release 241): who is bought and who is sold in the exchange's contracts, day by day, over the figures of the day, over where one index's
 * options are open at each strike. Every number in it is also in the cards below, which follow the same filters. */

export const POS_DEFAULT = { seg: "idx", kind: "oi", index: "NIFTY", expiry: "current", at: "oi", of: "fut", show: "share", who: "fii,client", since: "all" };
export type PosView = typeof POS_DEFAULT;
export const POS_ALLOWED = { seg: ["idx", "stk"], kind: ["oi", "vol"], expiry: ["current", "next"], at: ["oi", "chg", "vol"], of: ["fut", "call", "put"], show: ["share", "net"], since: ["1m", "3m", "6m", "1y", "all"] } as const;
/** The participants as the picture names them, each with its own colour wherever it is drawn. */
const NAMES: Record<string, { name: string; tone: string }> = { fii: { name: "Foreign funds", tone: "s2" }, client: { name: "Ordinary clients", tone: "s1" }, dii: { name: "Domestic funds", tone: "s3" }, pro: { name: "Brokers' own desks", tone: "s4" } };
const ORDER = ["fii", "client", "dii", "pro"];
export const posWho = (v: string) => ORDER.filter((id) => v.split(",").includes(id));

/** Calls above the line and puts below it at every strike, with the index's own level drawn through. */
export function StrikesPicture({ rows, mode, spot, name, unit }: { rows: StrikeRow[]; mode: "oi" | "chg" | "vol"; spot?: number | null; name: string; unit: string }) {
  const [box, { w, h }] = useSize<HTMLDivElement>();
  const [on, setOn] = useState<number | null>(null);
  const list = useMemo(() => [...rows].sort((a, b) => a.strike - b.strike), [rows]);
  const val = (r: StrikeRow, side: "call" | "put") => r[`${side}_${mode}`];
  const max = Math.max(1, ...list.flatMap((r) => [Math.abs(val(r, "call") ?? 0), Math.abs(val(r, "put") ?? 0)]));
  const n = list.length, bw = w / Math.max(1, n), mid = 24, half = (h - mid - 6) / 2, gap = bw > 14 ? 1.5 : 0.75;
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
            const c = val(r, "call"), p = val(r, "put"), ch = Math.abs(c ?? 0) / max * half, ph = Math.abs(p ?? 0) / max * half, x = i * bw + gap;
            return (
              <g key={r.strike} onPointerEnter={() => setOn(i)} onPointerDown={() => setOn(i)}>
                <rect className={on === i ? "pos-hit on" : "pos-hit"} x={i * bw} y={0} width={bw} height={h} />
                {!!c && <rect className={`pos-c${c < 0 ? " cut" : ""}`} x={x} y={half - ch} width={Math.max(1, bw - gap * 2)} height={ch} rx="2" />}
                {!!p && <rect className={`pos-p${p < 0 ? " cut" : ""}`} x={x} y={half + mid} width={Math.max(1, bw - gap * 2)} height={ph} rx="2" />}
                {Math.abs(r.strike % round) < 1e-6 && i * bw + bw / 2 > 20 && i * bw + bw / 2 < w - 20 && <text x={i * bw + bw / 2} y={half + 17} textAnchor="middle">{strike(r.strike)}</text>}
              </g>);
          })}
          {sx != null && <><line className="viz-mark" x1={sx} x2={sx} y1={0} y2={h} /><text className="viz-strong" x={sx + (sx > w * 0.6 ? -6 : 6)} y={12} textAnchor={sx > w * 0.6 ? "end" : "start"}>{name} {strike(spot)}</text></>}
          <text className="viz-strong" x={0} y={12}>Calls {mode === "vol" ? "traded" : "open"}</text>
          <text className="viz-strong" x={0} y={h - 4}>Puts {mode === "vol" ? "traded" : "open"}</text>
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

/** The day alone, when the days before it aren't on the plan: each participant's bought share as a bar. */
function DayBars({ rows, k, short }: { rows: PRow[]; k: string; short: string }) {
  return (
    <ul className="pos-day" data-testid="pos-day" aria-label="Share that is bought, at the last close">
      {ORDER.map((id) => {
        const r = rows.find((x) => x.id === id), v = r?.[k];
        return typeof v === "number" ? <li key={id}><span>{NAMES[id].name}</span>
          <svg viewBox="0 0 100 12" preserveAspectRatio="none" aria-hidden="true"><rect className="pos-p" width={v} height="12" /><rect className="pos-c" x={v} width={100 - v} height="12" /></svg>
          <span><b>{pct(v)}</b> bought, {pct(100 - v)} sold, net {signed(r![short] as number)}</span></li> : null;
      })}
    </ul>
  );
}

export function PositionPicture({ s, history, chain, vix, view, set }: { s: Summary; /** every stored day; null while it is read, "none" when the plan has no history */ history: PartPoint[] | null | "error" | "none";
  chain: ChainFacts | null | "error"; vix: Vix | null; view: PosView; set: (p: Partial<PosView>) => void }) {
  const seg = view.seg as "idx" | "stk", of = view.of as PosOf, show = view.show as "share" | "net", who = posWho(view.who).length ? posWho(view.who) : ["fii", "client"];
  const rows = s.participants.oi, k = posKey(seg, of, show), head = posHeadline(rows, seg, of);
  const what = `${seg === "idx" ? "Index" : "Stock"} ${OF_WORD[of]}`;
  const pts = useMemo(() => (Array.isArray(history) ? cutPoints(history, view.since) : []), [history, view.since]);
  const days = useMemo(() => pts.map((p) => p.day.slice(0, 10)), [pts]);
  const f = show === "share" ? (v: number) => `${v.toFixed(1)}%` : (v: number) => signed(v);
  const lines = useMemo(() => who.map((id) => {
    const values = pts.map((p) => p[id as "fii"]?.[k] ?? null), now = values[values.length - 1];
    return { id, name: NAMES[id].name, tone: NAMES[id].tone, values, text: now == null ? NAMES[id].name : `${NAMES[id].name}, now ${show === "share" ? `${now.toFixed(1)}% bought` : signed(now)}` };
  }), [pts, k, view.who, show]); // eslint-disable-line react-hooks/exhaustive-deps
  const row = (id: PRow["id"]) => rows.find((r) => r.id === id);
  const net = posKey(seg, of, "net");
  const figure = (id: PRow["id"]): Figure[] => {
    if (view.kind === "vol") { const t = s.participants.vol?.find((r) => r.id === id)?.[net]; return typeof t === "number" ? [{ label: `${NAMES[id as string].name}, net`, value: signed(t), tone: signTone(t), note: "contracts bought less sold that day" }] : []; }
    const v = row(id)?.[net], c = row(id)?.[`${net}_chg`];
    return typeof v === "number" ? [{ label: `${NAMES[id as string].name}, net`, value: signed(v), tone: signTone(v), note: typeof c === "number" && c !== 0 ? `contracts, ${contracts(Math.abs(c))} more ${c < 0 ? "sold" : "bought"} than the day before` : "contracts" }] : [];
  };
  const flow = (label: string, x: number | null | undefined): Figure[] => (x == null ? [] : [{ label, value: crore(x, true), tone: signTone(x), note: s.cash.as_of ? `shares bought less sold, ${shortDay(s.cash.as_of)}` : "shares bought less sold" }]);
  const day: Figure[] = [...figure("fii"), ...figure("client"), ...figure("dii"), ...figure("pro"), ...flow("Foreign funds, cash", s.cash.fii?.net), ...flow("Domestic funds, cash", s.cash.dii?.net)];
  const c = chain && chain !== "error" && chain.source ? chain : null, ex = c?.expiry ? shortDay(c.expiry) : "";
  const at: Figure[] = [
    ...(c?.top?.call ? [{ label: "Most calls open", value: strike(c.top.call.strike), note: `strike, ${contracts(c.top.call.oi)} open` }] : []),
    ...(c?.top?.put ? [{ label: "Most puts open", value: strike(c.top.put.strike), note: `strike, ${contracts(c.top.put.oi)} open` }] : []),
    ...(c?.pcr?.oi != null ? [{ label: "Puts open for each call", value: ratio(c.pcr.oi), note: `put-call ratio near the money; traded ${ratio(c.pcr.vol)}` }] : []),
    ...(c?.max_pain != null ? [{ label: "Max pain", value: strike(c.max_pain), note: "near the money, not the whole chain" }] : []),
    ...(c?.atm_iv != null ? [{ label: "Implied volatility", value: `${c.atm_iv.toFixed(2)}%`, note: `at the ${strike(c.atm)} strike, StratLab's model` }] : []),
    ...(vix?.value != null ? [{ label: "India VIX", value: vixNum(vix.value), note: vix.percentile.percentile != null ? vixPercentileLine(vix.percentile) : undefined }] : [])];
  const cols: Column<PartPoint>[] = [{ key: "day", header: "Day", cell: (p) => p.day.slice(0, 10) }, ...who.map((id) => ({ key: id, header: `${NAMES[id].name}, ${what.toLowerCase()} ${show === "share" ? "bought, %" : "net, contracts"}`, numeric: true, cell: (p: PartPoint) => p[id as "fii"]?.[k] ?? "" }))];
  const mode = view.at as "oi" | "chg" | "vol", hasChg = !!c?.rows.some((r) => r.call_chg != null || r.put_chg != null);
  return (
    <Card id="pos-picture" label="Who is bought and who is sold" className="viz-hero" testId="pos-picture">
      <section className="pos-pad">
        {head && <div className="pos-head"><h2>{head.title}</h2><p>{head.sub}</p></div>}
        <div className="viz-headline">
          <h3>{history === "none" ? `${what}: share that is bought, at the last close` : `${what}: ${show === "share" ? "share that is bought" : "bought less sold"}${days.length > 1 ? `, ${days.length} trading days` : ""}`}</h3>
          <ViewControls>
            <Pick label="Contracts" value={of} onChange={(v) => set({ of: v })} options={(["fut", "call", "put"] as const).map((v) => ({ value: v, label: OF_WORD[v][0].toUpperCase() + OF_WORD[v].slice(1) }))} />
            {history !== "none" && <>
              <Pick label="Show" value={show} onChange={(v) => set({ show: v })} options={[{ value: "share", label: "Share bought" }, { value: "net", label: "Net contracts" }]} />
              <PickMenu label="Who" noun="groups" any="Foreign funds, clients" on={who} options={ORDER.map((id) => ({ value: id, label: `${NAMES[id].name} (${PARTICIPANTS.find(([p]) => p === id)![1]})` }))}
                onToggle={(id) => { const next = ORDER.filter((x) => (x === id ? !who.includes(x) : who.includes(x))); if (next.length) set({ who: next.join(",") }); }} />
              <Pick label="Period" value={view.since} onChange={(v) => set({ since: v })} options={[{ value: "1m", label: "1 month" }, { value: "3m", label: "3 months" }, { value: "6m", label: "6 months" }, { value: "1y", label: "1 year" }, { value: "all", label: "Every stored day" }]} />
            </>}
          </ViewControls>
        </div>
        {history === "none" ? <><DayBars rows={rows} k={posKey(seg, of, "share")} short={net} /><p className="k-note">The same picture day by day is on the {s.plan_needed} plan.</p></>
          : history === null ? <div className="viz-lines"><Skeleton label="Reading the stored days" /></div>
          : history === "error" ? <p className="k-note">The stored days couldn't be read just now; the day's own figures are below.</p>
          : days.length < 2 ? <p className="k-note">Not enough days stored yet to draw.</p>
          : <>
            <Lines days={days} lines={lines} label={`${what}, ${show === "share" ? "share that is bought" : "net contracts"}`} fmt={f} mark={show === "share" ? (v) => `${v.toFixed(0)}%` : contractsShort} zero={show === "net"}
              base={show === "share" ? { value: 50, label: "Half bought, half sold" } : { value: 0, label: "Bought and sold alike" }} dayText={dayName} testId="pos-lines" />
            <div className="viz-hero-foot"><span className="k-note">Point at a day for its figures. Read at each day's close from the exchange's participant files.</span>
              <CsvButton name="participants by day" label="The days drawn" columns={cols} rows={pts} text="Download these days" /></div>
          </>}
      </section>
      <FigureStrip figures={day} label={`${what} and the cash market, the last day`} />
      <section className="pos-pad pos-top">
        <div className="viz-headline">
          <h3>Where the {view.index} options are{c?.expiry ? `, expiry ${dayName(c.expiry)}` : ""}</h3>
          <span className="k-note">{c ? `${mode === "oi" ? "Contracts open" : mode === "chg" ? "Contracts added since the day before; an outline is a cut" : "Contracts traded that day"} at each strike` : ""}</span>
        </div>
        {chain === null ? <div className="pos-strikes"><Skeleton label={`Reading ${view.index}'s chain`} /></div>
          : !c || !c.rows.length ? <p className="k-note">No option chain for {view.index} right now; it is read while the market trades.</p>
          : mode === "chg" && !hasChg ? <p className="k-note">No recording of this expiry from the trading day before, so there's no change to show yet.</p>
          : <StrikesPicture rows={c.rows} mode={mode} spot={c.spot} name={view.index} unit={c.unit === "shares" ? "Counted in shares" : c.lot ? `In contracts of ${c.lot} shares` : "In contracts"} />}
      </section>
      <FigureStrip figures={at} label={`${view.index} options${ex ? `, expiry ${ex}` : ""}`} />
    </Card>
  );
}
