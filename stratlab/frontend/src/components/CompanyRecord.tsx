import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../lib/api";
import { fmtDate } from "../lib/format";
import { perShare } from "../lib/perShare";
import { dividendsOf, recordRows, yearName, yearsIn } from "../lib/actionsRecord";
import type { Region } from "../lib/research";
import { ActionCell, ActionFigure, KIND_NAME, exDay, recordCell, type ActionKind, type CorpAction } from "./CorpActions";
import { DataTable, ErrorState, Field, Skeleton, StockPicker, type Column } from "./kit";
import { BehindPart, Pick } from "./viz";

/* One company's whole record on the corporate actions page (Release 241): every dividend, bonus, split and the rest the exchange lists for it, as the company
 * declared each, cut to a financial year or to any two days, added up, in one file. People file their tax from it, so nothing is rounded and nothing left out quietly. */

interface Answer { ahead: CorpAction[]; past: CorpAction[]; note: string; record?: { all: boolean; first: string | null } }
export interface CompanyRecord { symbol: string; data: Answer | null; failed: boolean; again: () => void; rows: CorpAction[]; shown: CorpAction[] }

/** Read once a company is picked and the row is open; kept while the page is. */
export function useCompanyRecord(region: Region, symbol: string, year: string, kind: string, wanted: boolean): CompanyRecord {
  const [got, setGot] = useState<{ key: string; data: Answer | null; failed: boolean } | null>(null), [tries, setTries] = useState(0);
  const key = symbol ? `${region}:${symbol}` : "";
  useEffect(() => {
    if (!key || !wanted) return;
    let live = true;
    setGot({ key, data: null, failed: false });
    api<Answer>(`/research/corp-actions/${region}/${encodeURIComponent(symbol)}?whole=true`).then((data) => live && setGot({ key, data, failed: false })).catch(() => live && setGot({ key, data: null, failed: true }));
    return () => { live = false; };
  }, [key, wanted, tries]); // eslint-disable-line react-hooks/exhaustive-deps
  const now = got?.key === key ? got : null, rows = now?.data ? [...now.data.ahead].reverse().concat(now.data.past) : [];
  return { symbol, data: now?.data ?? null, failed: !!now?.failed, again: () => setTries((n) => n + 1), rows, shown: recordRows(rows, region, year, kind) };
}

const none = <span className="k-muted">–</span>;
/** The table's columns; the file has each figure as a plain number beside the company's own words. */
export function recordColumns(cur: string, symbol: string): Column<CorpAction>[] {
  return [
    { key: "ex", header: "Ex-date", rowHeader: true, csv: (r) => r.ex_date.slice(0, 10), cell: (r) => exDay(r.ex_date, true), sortValue: (r) => Date.parse(r.ex_date) },
    { key: "sym", header: "Symbol", csv: () => symbol, cell: () => symbol },
    { key: "act", header: "Action", wrap: true, csv: (r) => r.text, cell: (r) => <ActionCell a={r} cur={cur} /> },
    { key: "fig", header: "Amount or ratio", numeric: true, csv: (r) => (r.kind === "dividend" || r.kind === "buyback" ? r.amount ?? "" : r.ratio ? r.ratio.join(":") : r.factor ?? ""), cell: (r) => <ActionFigure a={r} cur={cur} /> },
    { key: "now", header: "In today's shares", numeric: true, info: "A dividend declared before a bonus or a split, as an amount for each share held today. Tax is on what was paid, the amount declared.",
      csv: (r) => (r.kind === "dividend" ? r.now_amount ?? r.amount ?? "" : ""), cell: (r) => (r.kind !== "dividend" || r.amount == null ? none : perShare(r.now_amount ?? r.amount, cur)) },
    { key: "rec", header: "Record date", csv: (r) => r.record_date ?? "", cell: (r) => recordCell(r, true), sortValue: (r) => (r.record_date ? Date.parse(r.record_date) : null) },
    { key: "pay", header: "Paid on", csv: (r) => r.pay_date ?? "", cell: (r) => (r.pay_date ? exDay(r.pay_date, true) : <span className="k-muted">Not given</span>), sortValue: (r) => (r.pay_date ? Date.parse(r.pay_date) : null) },
    { key: "filed", header: "As filed", wrap: true, csv: (r) => r.purpose ?? "", cell: (r) => r.purpose || none },
  ];
}

export function CompanyRecordTable({ record, region, year, kind, set }: { record: CompanyRecord; region: Region; year: string; kind: string; set: (p: { co?: string; yr?: string; rk?: string }) => void }) {
  const { symbol, data, rows, shown } = record, cur = region === "IN" ? "INR" : "USD", sum = dividendsOf(shown), name = data?.past[0]?.name ?? data?.ahead[0]?.name ?? symbol;
  const days = rows.map((r) => r.ex_date.slice(0, 10)), years = yearsIn(region, days), kinds = [...new Set(rows.map((r) => r.kind))];
  const columns = recordColumns(cur, symbol).filter((c) => c.key !== "sym" && (c.key !== "pay" || rows.some((r) => r.pay_date)) && (c.key !== "now" || rows.some((r) => r.now_amount != null)));
  const first = days[days.length - 1];
  return (
    <BehindPart label="One company's whole record" testId="act-record" tools={<>
      <div className="act-pick"><Field label="Company">{(id) => <StockPicker id={id} market={region} value={symbol} onPick={(s) => set({ co: s, yr: "", rk: "" })} placeholder={region === "IN" ? "Like TCS or Infosys" : "Like AAPL or Apple"} />}</Field></div>
      {data && rows.length > 0 && <>
        <Pick label={region === "IN" ? "Financial year" : "Year"} value={year} fallback="" onChange={(yr) => set({ yr })} options={[{ value: "", label: "All of them" }, ...years.map((y) => ({ value: y, label: yearName(region, y) }))]}
          custom={{ kind: "dates", min: days.reduce((a, b) => (a < b ? a : b)), max: days.reduce((a, b) => (a > b ? a : b)) }} />
        <Pick label="Action" value={kind} fallback="" onChange={(rk) => set({ rk })} options={[{ value: "", label: "Every kind" }, ...kinds.map((k: ActionKind) => ({ value: k, label: KIND_NAME[k] }))]} />
      </>}
    </>}>
      {!symbol ? <p className="k-note">Pick a company to see every dividend, bonus and split on its record.</p>
        : record.failed ? <ErrorState title="The record couldn't be read" action={{ label: "Try again", onClick: record.again }} />
        : !data ? <Skeleton label="Reading the record" lines={5} />
        : !rows.length ? <p className="k-note">No dividend, bonus or split on record for {symbol}{data.record?.all ? "" : " in the past three years"}.</p>
        : <>
          <p className="act-sum" data-testid="record-sum"><Link className="link" to={`/research/${region}/${encodeURIComponent(symbol)}`}>{name}</Link>:{" "}
            {sum.n ? <>{sum.n} dividend{sum.n === 1 ? "" : "s"} adding up to <b>{perShare(sum.sum, cur)}</b> a share, as declared</> : "no dividend with an amount"}{sum.unstated ? `, and ${sum.unstated} with no amount stated` : ""}. {shown.length} of {rows.length} actions shown.</p>
          <DataTable stack label={`Every action of ${symbol}`} rows={shown} rowKey={(r) => r.id} columns={columns} empty="Nothing went ex in these days." />
          <p className="k-note">{data.record?.all ? `Every action the exchange lists for the company, the oldest of ${fmtDate(first)}.` : region === "US" ? `Read from the past three years, since ${fmtDate(data.record?.first ?? first)}. Older ones are not here.`
            : `The dividends of the past three years, since ${fmtDate(data.record?.first ?? first)}, and every bonus and split. The rest of the exchange's list couldn't be read just now.`} A dividend is counted by its ex-date; in a tax return it belongs to the day it was paid. Check it against your own statements.</p>
        </>}
    </BehindPart>
  );
}
