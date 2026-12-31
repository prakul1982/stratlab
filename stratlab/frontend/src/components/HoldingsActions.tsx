import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../lib/api";
import { useApp } from "../lib/app";
import { inr, istToday, price, qty as qtyText } from "../lib/format";
import { fyLink } from "../lib/fy";
import { CardHead, Notice, Working } from "./kit";
import { BoxRow, DateList, DateTile, dateTint, FigureTiles, inDays, MonthBars, Rows, type DatedRow } from "./kit/blocks";
import { sortRows, type SortWay } from "../lib/sortRows";
import { Pick } from "./viz";
import { monthsPaid } from "../lib/moneyHome";

/* My Holdings: bonuses and splits since the holdings were saved (offered, never made silently), and dividend income. */
interface IncomeLine { symbol: string; label: string; ex_date: string; record_date: string | null; amount: number; qty: number; total: number }
interface Notice1 {
  symbol: string; id: string; kind: string; label: string; text: string; text_action: string; ex_date: string;
  from_qty: number; to_qty: number; from_avg: number | null; to_avg: number | null; more: number;
}
export interface HoldingsActions {
  ahead: IncomeLine[]; ahead_total: number; received: IncomeLine[]; received_total: number; by_fy?: { fy: number; label: string; total: number; count: number }[]; notices: Notice1[];
  undo: { symbol: string; id: string; label: string; qty: number; avg: number | null }[]; checking: number; today: string;
}

/** A dividend a share as announced: ₹11.00, ₹0.50, ₹0.125 (never padded to four places). */
const perShare = (v: number) => `₹${v.toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 4 })}`;

/** The button that was pressed is gone once the notice is answered, which drops focus to the top of the page. Put it on the next
 * notice's first button; else on the Undo beside the adjusted stocks; else on the dividends card; else the page heading. */
export function focusAfterAnswer(doc: Document = document) {
  const el = doc.querySelector<HTMLElement>(".ha-notice button:not(:disabled)") ?? doc.querySelector<HTMLElement>(".ha-undo button:not(:disabled)")
    ?? doc.getElementById("holdings-dividends") ?? doc.querySelector<HTMLElement>("h1");
  if (!el) return;
  if (!el.matches("button, a[href], input, select, textarea, [tabindex]")) el.tabIndex = -1;
  el.focus();
}

/** The read, and what a press on a notice does: the page draws the notices above its picture and the dividends in a closed row under it (Release 246). */
export function useHoldingsActions<V>({ onHoldings, version, held, onLoaded }: { onHoldings: (v: V) => void; version: number; /** something is held: nothing is read for an empty account */ held: boolean; onLoaded?: () => void }) {
  const { fail, notify } = useApp();
  const [data, setData] = useState<HoldingsActions | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [again, setAgain] = useState(0);              // how many times the page has asked again while some stocks were still being read
  useEffect(() => {
    if (!held) { setData(null); return; }
    let live = true;
    // onLoaded: the page keeps the cards below this one waiting until it knows its size, so nothing jumps when it arrives
    api<HoldingsActions>("/holdings/corp-actions").then((x) => live && setData(x)).catch(() => live && setData(null)).finally(() => live && onLoaded?.());
    return () => { live = false; };
  }, [version, again, held]); // eslint-disable-line react-hooks/exhaustive-deps
  // stocks whose dividends are still being read: the page asks again by itself every half minute (six times at most), so nobody has to reload (LIVE2-033)
  useEffect(() => {
    if (!data || data.checking <= 0 || again >= 6) return;
    const t = setTimeout(() => setAgain((n) => n + 1), 30_000);
    return () => clearTimeout(t);
  }, [data, again]);

  const act = async (symbol: string, id: string, action: "apply" | "dismiss" | "undo", done: string) => {
    setBusy(`${symbol}:${action}`);
    try {
      const r = await api<{ holdings: V; actions: HoldingsActions }>("/holdings/corp-actions", { method: "POST", body: { symbol, id, action } });
      setData(r.actions);
      onHoldings(r.holdings);
      notify(done);
      requestAnimationFrame(() => focusAfterAnswer());
    } catch (e) { fail(e); } finally { setBusy(null); }
  };

  return { data, busy, act };
}
export type HoldingsActionsOf = ReturnType<typeof useHoldingsActions>;

/** Bonuses and splits since the holdings were saved, each waiting for an answer, and the ones answered with an Undo. */
export function HoldingsNotices({ data, busy, act }: HoldingsActionsOf) {
  if (!data || (!data.notices.length && !data.undo.length)) return null;
  return (
    <>
      {data.notices.map((n) => (
        <Notice key={n.id} role="status" className="ha-notice" actions={<>
          <button type="button" className="btn sm" disabled={!!busy} onClick={() => act(n.symbol, n.id, "apply", `${n.symbol}: quantity ${qtyText(n.to_qty)}${n.to_avg != null ? `, average price ${price(n.to_avg, "INR")}` : ""}.`)}>Apply</button>
          <button type="button" className="btn quiet sm" disabled={!!busy} onClick={() => act(n.symbol, n.id, "dismiss", `${n.symbol} kept as it is.`)}>Already in my file</button>
        </>}>
          <b>{n.text}</b>
          <span className="k-sub-line">{n.text_action}. Your saved quantity ({qtyText(n.from_qty)}{n.from_avg != null ? ` at ${price(n.from_avg, "INR")}` : ""}) is from before it. Apply it, or keep it as it is if your broker's file already showed the new quantity.{n.more > 0 ? ` ${n.more} more for ${n.symbol} after this one.` : ""}</span>
        </Notice>
      ))}
      {data.undo.length > 0 && (
        <p className="k-note ha-undo">
          Adjusted for corporate actions: {data.undo.map((u, i) => (
            <span key={u.symbol}>{i > 0 && " · "}{u.symbol} ({u.label}) <button type="button" className="btn quiet sm" disabled={!!busy} onClick={() => act(u.symbol, u.id, "undo", `${u.symbol} is back to ${qtyText(u.qty)} shares.`)}>Undo</button></span>
          ))}
        </p>
      )}
    </>
  );
}

/** How many dividend lines there are to list: none, and the row isn't drawn. */
export const dividendLines = (d: HoldingsActions | null): number => (d ? d.ahead.length + d.received.length : 0);

/** The ways the dividends' table could be put in order; the first is by day. */
export const PAID_WAYS: SortWay<IncomeLine>[] = [{ value: "name", label: "By company", of: (d) => d.symbol }, { value: "most", label: "Largest first", of: (d) => d.total, down: true }, { value: "share", label: "Most a share", of: (d) => d.amount, down: true }, { value: "qty", label: "Most shares", of: (d) => d.qty, down: true }];

/** The dividends of what is held: announced, and paid in the last 12 months, a bar a month (laid out as kit/blocks' DividendBlock, inside this page's own card). */
export function HoldingsDividends({ data }: { data: HoldingsActions }) {
  const row = (d: IncomeLine): DatedRow => ({ id: `${d.symbol}-${d.ex_date}-${d.label}`, date: d.ex_date, kind: "dividend", title: d.symbol, to: `/research/IN/${encodeURIComponent(d.symbol)}`, line: `${d.label}, ${perShare(d.amount)} a share on ${qtyText(Math.round(d.qty * 10000) / 10000)} share${d.qty === 1 ? "" : "s"}`, amount: inr(d.total) });
  const stocks = (l: IncomeLine[]) => { const n = new Set(l.map((d) => d.symbol)).size; return `from ${n} stock${n === 1 ? "" : "s"}`; }, pays = (n: number) => `${n} payment${n === 1 ? "" : "s"}`;
  // a financial year with the same total as the last twelve months is that figure said twice (LIVE1C-058: ₹49,724 twice): one tile, which says it is both
  const years = (data.by_fy ?? []).filter((y) => y.count > 0), same = years.find((y) => Math.round(y.total) === Math.round(data.received_total)), day = data.today || istToday();
  const [by, setBy] = useState(""), sorted = (label: string, rows: IncomeLine[], scroll: number, testId: string) => <Rows label={label} scroll={scroll} testId={testId}>{sortRows(rows, PAID_WAYS, by).map(row).map((r) => (
    <BoxRow key={r.id} lead={<DateTile date={r.date} tint={dateTint(r.kind, r.date, day)} />} name={r.title} value={r.amount} under={inDays(r.date, day)} to={r.to}>{r.line}</BoxRow>))}</Rows>;
  return (
    <>
      <CardHead title="Dividends" info="Amount a share as the company announced it, times the shares you'd hold on the ex-date. The last 12 months assume you held today's quantity throughout (worked back through any bonus or split), so they're an estimate; amounts are before tax. Every total here places a dividend by its record date (the ex-date where none is given), as Tax tools and the ITR export do by financial year (April to March): the financial-year rows below are their figures, and the twelve months are the same payments over a rolling year."
        actions={<>{dividendLines(data) > 1 && <Pick label="Sort" testId="h-div-sort" value={by} fallback="" onChange={setBy} options={[{ value: "", label: "By ex-date" }, ...PAID_WAYS.map(({ value, label }) => ({ value, label }))]} />}<Link className="link k-small" to="/research/corporate-actions?region=IN">Corporate actions calendar →</Link></>} />
      <div className="hold-divs">
        {/* the figures beside their months, then what is coming beside what was paid: one long list beside the figures left a hole under the chart */}
        <FigureTiles label="Dividends in total" cols={2} tiles={[
            { label: same ? `Last 12 months, and ${same.label}` : "In the last 12 months", value: inr(data.received_total), tone: data.received_total > 0 ? "up" : undefined, note: `${stocks(data.received)}, ${pays(data.received.length)}, estimated by record date`, to: same ? fyLink("/money/tax-tools", same.fy) : undefined },
            { label: "Announced, still to come", value: inr(data.ahead_total), note: data.ahead.length ? `${stocks(data.ahead)}, ${pays(data.ahead.length)}` : "nothing announced" },
            ...years.filter((y) => y !== same).map((y) => ({ label: `${y.label}, as in Tax tools`, to: fyLink("/money/tax-tools", y.fy), value: inr(y.total), note: `${pays(y.count)}, estimated` })),
        ]} />
        <MonthBars label="Dividends by month, by record date" months={monthsPaid(data.received, day).map((m) => ({ ...m, text: inr(m.value) }))} />
        {data.ahead.length > 0 && <section aria-label="Dividends ahead"><h3 className="k-sub">{by ? "Coming" : "Coming, by ex-date"}</h3>{by ? sorted("Dividends ahead", data.ahead, 250, "div-ahead") : <DateList label="Dividends ahead" flat today={day} scroll={250} rows={data.ahead.map(row)} testId="div-ahead" />}</section>}
        {data.received.length > 0 && <section aria-label="Dividends in the last 12 months"><h3 className="k-sub">{by ? "Paid in the last 12 months" : "Paid in the last 12 months, by ex-date"}</h3>{by ? sorted("Dividends in the last 12 months", data.received, 250, "div-paid") : <DateList label="Dividends in the last 12 months" flat newest today={day} scroll={250} rows={data.received.map(row)} testId="div-paid" />}</section>}
      </div>
      {data.checking > 0 && <div data-testid="ha-checking"><Working small label="Collecting the rest of your stocks' dividends…" /></div>}
    </>);
}
