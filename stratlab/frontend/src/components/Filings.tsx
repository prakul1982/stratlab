import { Link } from "react-router-dom";
import { safeHref, fmtDate } from "../lib/format";
import { bodyAfter } from "../lib/filingText";
import { Badge } from "./kit";

export type Severity = "red" | "amber" | "info";
export interface FilingItem { id: string; at: string; category: string; label: string; severity: Severity; subject: string; text: string; url: string | null;
  /** fix12 (CX2): the same filing listed this many times by the exchange (shown once) */
  copies?: number }
export interface FilingSummary {
  /** null: counted from the stored read of flagged filings alone, so the number of filings in all isn't known (DE-032) */
  days: number; total: number | null; red: number; amber: number; fund_raise: boolean; fund_raise_last: string | null;
  flags: { category: string; label: string; count: number }[];
}
export interface FilingReport { symbol: string; items: FilingItem[]; summary: FilingSummary; window_days: number; lookback_days: number }

const SEV_NAME: Record<Severity, string> = { red: "Red flag", amber: "Look closer", info: "Routine" };

function day(at: string) {
  return fmtDate(at);
}

export function SevBadge({ s, label }: { s: Severity; label: string }) {
  return <span title={SEV_NAME[s]}><Badge tone={s === "red" ? "warn" : "plain"} dot={false}>{s === "red" ? "⚑ " : ""}{label}</Badge></span>;
}

/** The last-3-months verdict in one line: what was found, stated as facts. A list that shows only the flagged filings passes
 * `to` (the company's own filings), so "N filings in all" is a link to the rest whenever there are more than the ones listed. */
export function SummaryLine({ s, to, rowsHaveFundRaise, bare }: { s: FilingSummary; to?: string; rowsHaveFundRaise?: boolean; bare?: boolean }) {
  // a list of lines says the window once above them and leaves "Last 90 days:" off each (VR2-021)
  const since = bare ? null : <>Last {s.days} days: </>;
  // the rows listed under it already show the fund raise and its date: not said twice (VR1-100)
  // ui100: a fund raise here is new shares (a QIP, preferential, rights issue or warrants): borrowing is the "Debt raise" flag, so "No fund raise
  // filed" read wrong under two "Debt raise (NCDs or bonds)" rows (Reliance, 27 Nov)
  const raise = s.fund_raise ? (rowsHaveFundRaise ? null : <b>Share issue to raise money filed on {day(s.fund_raise_last!)}.</b>) : <span className="k-muted">No share issue to raise money filed.</span>;
  if (s.total == null) return (
    <span className="k-small">
      {since}<b>{s.red} red flag{s.red === 1 ? "" : "s"}</b>, {s.amber} to look closer at, from the evening's read of every company's filings.{" "}
      {raise}
    </span>
  );
  if (!s.total) return <span className="k-small k-muted">No filings in the last {s.days} days.</span>;
  return (
    <span className="k-small">
      {since}<b>{s.red} red flag{s.red === 1 ? "" : "s"}</b>, {s.amber} to look closer at, {to && s.total > s.red + s.amber ? <Link className="link" to={to}>{s.total} filings in all</Link> : `${s.total} filing${s.total === 1 ? "" : "s"} in all`}.{" "}
      {raise}
    </span>
  );
}

export function FilingRow({ i }: { i: FilingItem }) {
  const text = bodyAfter(i.subject, i.text);
  return (
    <div className="inv-filing">
      <span className="k-note">{day(i.at)}</span>
      <div className="k-stack">
        <div className="k-row"><SevBadge s={i.severity} label={i.label} /><span className="k-small">{i.subject}{(i.copies ?? 1) > 1 && <span className="k-note" data-testid="filing-copies"> · listed {i.copies} times by the exchange</span>}</span></div>
        {text && <span className="k-note inv-clamp" title={i.text}>{text}</span>}
      </div>
      {i.url ? <a className="link k-small" href={safeHref(i.url)} target="_blank" rel="noopener noreferrer">Filing ↗</a> : <span />}
    </div>
  );
}
