import { useEffect, useState } from "react";
import { api } from "../../lib/api";
import { asOf as asOfText, dateOnly, inr, monthLong, pctPlain, signed, signedInrCompact, signTone } from "../../lib/format";
import { DataTable, EmptyState, FactTable, Notes, PlanNote, Signed, type Column, type Fact } from "../../components/kit";
import { BoxRow, FigureTiles } from "../../components/kit/blocks";
import { fundName, sipMonths } from "../../lib/myFunds";

// Your SIP and fund behaviour: your XIRR beside each fund's own NAV return over the same dates, the gap in points and
// rupees, the SIP record, redemptions after a fall from the high, and holding periods. What happened, never advice. The page says
// each scheme once (MF-1, RC2B-047): the totals are one part (HabitsPart, BehaviourNotes), and a scheme's own return, SIP record and
// falls are folded under its row (BehaviourDetail), both read from the one load (useFundBehaviour).
export type Sip = { first: string; last: string; months_paid: number; months_missed: number; missed: string[]; instalments: number; longest_run: number;
  longest_from: string; longest_to: string; current_run: number; stopped: boolean; stopped_after: string | null };
export type Fall = { date: string; type: string; units: number; nav: number; high: number; high_date: string; fall_pct: number; received: number | null;
  worth_today: number | null; difference: number | null };
export type Row = {
  key: string; name: string; folio: string; held: boolean; xirr: number | null; fund: number | null; gap_pp: number | null; gap_rupees: number | null;
  from: string | null; to: string | null; start_nav: number | null; end_nav: number | null; idcw: boolean; short_span: boolean; full: boolean;
  sip?: Sip | null; falls?: Fall[]; high_source?: "history" | "statement"; redeemed_units?: number | null; avg_days_held?: number | null;
  value?: number | null; long_value?: number | null; long_share?: number | null;
};
export type Total = { schemes: number; compared: number; gap_rupees?: number | null; sips?: number; sips_running?: number; sips_stopped?: number; months_missed?: number;
  falls?: number; falls_received?: number | null; falls_worth_today?: number | null; avg_days_held?: number | null; held_under_year_pct?: number | null;
  long_share?: number | null; long_value?: number | null };
export type Behaviour = { full: boolean; plan: string; schemes: Row[]; total: Total | null; pending: number; last_txn: string | null; fall_pct: number;
  long_years: number; assumptions: string[]; disclaimer: string; as_of: string };

const rate = (v: number | null | undefined) => (v == null ? "–" : pctPlain(v * 100, 1));
const pts = (v: number | null | undefined) => <Signed value={v}>{v == null ? "–" : `${signed(v, 1)} pts`}</Signed>;
const rupees = (v: number | null | undefined) => <Signed value={v}>{signedInrCompact(v)}</Signed>;
const month = (m: string) => monthLong(m);
const span = (days: number | null | undefined) => (days == null ? "–" : days >= 365 ? `${(days / 365).toFixed(1)} years` : `${days} days`);

export type BehaviourQuery = { b: Behaviour | null; failed: boolean; retry: () => void };

export function useFundBehaviour(version: string, on: boolean): BehaviourQuery {
  const [b, setB] = useState<Behaviour | null>(null);
  const [failed, setFailed] = useState(false);
  const [tick, setTick] = useState(0);
  useEffect(() => {
    if (!on) return;
    let live = true;
    api<Behaviour>("/money/mutual-funds/behaviour").then((r) => { if (live) { setB(r); setFailed(false); } }).catch(() => { if (live) setFailed(true); });
    return () => { live = false; };
  }, [version, tick, on]);
  // NAV history for funds with redemptions is read in the background: look again every few seconds, for a while
  useEffect(() => {
    if (!b?.pending || tick >= 40) return;
    const t = window.setTimeout(() => setTick((n) => n + 1), 6000);
    return () => window.clearTimeout(t);
  }, [b, tick]);
  return { b, failed, retry: () => setTick((n) => n + 1) };
}

/** What the habits block has to show: its totals, or why not. */
export const behaviourShown = (q: BehaviourQuery) => q.failed || (!!q.b && !!q.b.total && q.b.schemes.length > 0);

/** One scheme's row of the comparison, by its key. */
export const behaviourOf = (q: BehaviourQuery, key: string): Row | undefined => q.b?.schemes.find((s) => s.key === key);

/** Which of the totals have anything to say (LIVE1B-017: a row of "–", "0" and "0 running · 0 stopped" is a row of nothing): a gap
 * when some fund could be compared, SIPs when there is one, redemptions after a fall when one came or the history is still being
 * read, the holding period when money was redeemed, the long-held share when it is known. */
export function behaviourParts(b: Behaviour | null) {
  if (!b || !b.total || !b.schemes.length || !b.full) return null;
  const t = b.total;
  return { gap: t.compared > 0, sips: (t.sips ?? 0) > 0, falls: b.pending > 0 || (t.falls ?? 0) > 0, held: t.avg_days_held != null, long: t.long_share != null };
}

/** How you invested, over every fund: timing in rupees, how long redeemed money was held, what was sold after a fall, what is held long, and the SIPs month by month. */
export function HabitsPart({ q }: { q: BehaviourQuery }) {
  const { b } = q, parts = behaviourParts(b);
  if (!b || !b.total || !parts) return null;
  const t = b.total, sold = b.schemes.reduce((n, s) => n + (s.redeemed_units ? 1 : 0), 0), months = parts.sips ? sipMonths(b.schemes.flatMap((s) => (s.sip ? [s.sip] : [])), b.last_txn) : [], ran = months.some((m) => m.paid || m.missed);          // (twelve empty squares say nothing)
  return (
    <>
      <FigureTiles label="How you invested" cols={2} testId="mf-habit-tiles" tiles={[
        parts.gap && { label: "Your timing", value: signedInrCompact(t.gap_rupees), tone: signTone(t.gap_rupees), note: `against the funds' own returns, ${t.compared} of ${t.schemes} fund${t.schemes === 1 ? "" : "s"} compared` },
        // DG-025: by the money redeemed, not by units of different schemes
        parts.held && { label: "Money taken out was held", value: span(t.avg_days_held), note: `on average${t.held_under_year_pct != null ? `; ${t.held_under_year_pct.toFixed(0)}% of it for a year or less` : ""}` },
        (parts.falls || sold > 0) && { label: `Sold after a ${b.fall_pct}% fall`, value: b.pending > 0 ? "–" : `${t.falls ?? 0} time${t.falls === 1 ? "" : "s"}`,
          note: b.pending > 0 ? `reading the NAV history of ${b.pending} fund${b.pending === 1 ? "" : "s"} to find each high` : (t.falls ?? 0) > 0 ? `${inr(t.falls_received)} received, ${inr(t.falls_worth_today)} today` : "no redemption came after one" },
        parts.long && { label: `Held over ${b.long_years} years`, value: `${t.long_share!.toFixed(0)}%`, note: `of today's value${t.long_value != null ? `, ${inr(t.long_value)}` : ""}` }]} />
      {parts.sips && (
        <BoxRow icon="calendar" tint="green" testId="mf-sips" name={ran ? "SIPs, last 12 months" : "SIPs"} value={`${t.sips ?? 0} SIP${t.sips === 1 ? "" : "s"}`} below={ran && (
          <ol className="mf-months" aria-label={`SIPs, the 12 months to ${month(months[11].month)}`}>{months.map((m) => <li key={m.month} data-is={m.missed ? "missed" : m.paid ? "paid" : "none"} title={`${month(m.month)}: ${m.missed ? "an instalment missed" : m.paid ? "paid" : "no SIP running"}`}><i aria-hidden="true" /><span>{month(m.month).slice(0, 3)}</span><b className="sr-only">{m.missed ? "missed" : m.paid ? "paid" : "none running"}</b></li>)}</ol>)}>
          {t.sips_running ?? 0} running, {t.sips_stopped ?? 0} stopped, {t.months_missed ? `${t.months_missed} month${t.months_missed === 1 ? "" : "s"} missed in all` : "none missed"}</BoxRow>)}
    </>);
}

/** Your timing, fund by fund: your return, the fund's own over the same dates, and the gap in points and in rupees. */
export const timingCols = (b: Behaviour): Column<Row>[] => [
  { key: "name", header: "Fund", rowHeader: true, wrap: true, cell: (s) => fundName(s.name), csv: (s) => s.name },
  { key: "you", header: "You", numeric: true, cell: (s) => rate(s.xirr) }, { key: "fund", header: "The fund", numeric: true, cell: (s) => rate(s.fund) },
  { key: "gap", header: "Gap", numeric: true, cell: (s) => pts(s.gap_pp), csv: (s) => s.gap_pp ?? "" },
  ...(b.full ? [{ key: "rs", header: "In rupees", numeric: true, cell: (s: Row) => rupees(s.gap_rupees), csv: (s: Row) => s.gap_rupees ?? "" }] : []),
];
export const timingRows = (b: Behaviour | null): Row[] => (b?.schemes ?? []).filter((s) => s.gap_pp != null);
export const TimingTable = ({ b }: { b: Behaviour }) => <><DataTable label="Your timing, fund by fund" columns={timingCols(b)} rows={timingRows(b)} rowKey={(s) => s.key} /><p className="k-note">Your return counts when your money went in and came out; the fund's is what a rupee kept in it all along earned over the same dates. The gap is what timing did: what happened, not what to do next.</p></>;

/** Every redemption after a fall, the latest first, with the fund it was from. */
export type FallOf = Fall & { key: string; fund: string; source?: Row["high_source"] };
export const allFalls = (b: Behaviour | null): FallOf[] => (b && b.full && b.pending === 0 ? b.schemes.flatMap((s) => (s.falls ?? []).map((f) => ({ ...f, key: s.key, fund: s.name, source: s.high_source }))).sort((x, y) => y.date.localeCompare(x.date)) : []);
export const fallCols = (named: boolean): Column<FallOf>[] => [
  { key: "d", header: "Date", rowHeader: true, cell: (f) => <span className="nowrap">{dateOnly(f.date)}</span> },
  ...(named ? [{ key: "f", header: "Fund", wrap: true, cell: (f: FallOf) => fundName(f.fund), csv: (f: FallOf) => f.fund }] : []),
  { key: "t", header: "What", cell: (f) => (f.type === "switch_out" ? "Switch out" : "Redemption") },
  { key: "u", header: "Units", numeric: true, cell: (f) => f.units },
  { key: "n", header: "NAV", numeric: true, cell: (f) => f.nav },
  { key: "h", header: "Below the high", numeric: true, cell: (f) => <>{f.fall_pct}%<span className="k-sub-line">high {f.high} on {dateOnly(f.high_date)}{f.source === "statement" ? ", from your statement" : ""}</span></>, csv: (f) => f.fall_pct },
  { key: "r", header: "You got", numeric: true, cell: (f) => inr(f.received) },
  { key: "w", header: "Those units today", numeric: true, cell: (f) => <>{inr(f.worth_today)}<span className="k-sub-line">{rupees(f.difference)}</span></>, csv: (f) => f.worth_today ?? "" },
];
export const FallsTable = ({ b }: { b: Behaviour }) => <><DataTable label="Sold after a fall" columns={fallCols(true)} rows={allFalls(b)} rowKey={(f) => `${f.key}${f.date}${f.type}${f.units}`} /><p className="k-note">A redemption when the fund was {b.fall_pct}% or more under its high, and what those units are worth now: known only afterwards.</p></>;

/** What the plan keeps back of the habits, or null when nothing is (LIVE13B-007: joined with the costs' into one note on the card). */
export const behaviourLock = (q: BehaviourQuery): { what: string; plan: string } | null =>
  q.b && q.b.total && q.b.schemes.length && !q.b.full && !q.failed ? { what: "the gap in rupees, your SIP record, redemptions after a fall and how long you held", plan: q.b.plan } : null;

export function BehaviourNotes({ q, lock = true }: { q: BehaviourQuery; lock?: boolean }) {
  const { b, failed, retry } = q;
  if (failed) return <EmptyState title="This couldn't be loaded" action={{ label: "Try again", onClick: retry }}>This couldn't be loaded just now.</EmptyState>;
  if (!b || !b.total || !b.schemes.length) return null;
  return (
    <>
      {lock && !b.full && <PlanNote>The gap in rupees, your SIP record, redemptions after a fall and how long you held are on the {b.plan} plan.</PlanNote>}
      {b.full && b.last_txn && b.schemes.some((s) => s.sip) && <p className="k-note">SIPs are counted up to your statement's latest transaction, {dateOnly(b.last_txn)}. Import a newer statement to bring it up to date.</p>}
    </>
  );
}

/** How your return against the fund's is worked out, for the page's one fold of method. */
export function BehaviourHow({ q }: { q: BehaviourQuery }) {
  const { b } = q;
  if (!b || !b.total || !b.schemes.length) return null;
  return (
    <>
      <Notes label="How this is worked out" items={[
        b.full && b.schemes.some((s) => (s.falls ?? []).length > 0) && "\"Those units today\" is hindsight arithmetic: the same units at today's NAV, known only afterwards.",
        ...b.assumptions,
      ]} />
      <p className="k-note">{asOfText(b.as_of) ? `Worked out ${asOfText(b.as_of)}. ` : ""}{b.disclaimer}</p>
    </>
  );
}

/** Whether a scheme has a gap to show (the scheme list leaves out the "Against the fund" column when none has). */
export function hasGap(q: BehaviourQuery, id: string): boolean {
  return behaviourOf(q, id)?.gap_pp != null;
}

/** The rest of one scheme's story, in its folded detail: the dates compared, the gap in rupees, its SIP record and its redemptions after a fall. */
export function BehaviourDetail({ q, id, name }: { q: BehaviourQuery; id: string; name?: string }) {
  const { b } = q;
  const s = behaviourOf(q, id);
  if (!b || !s) return null;
  const r = s.sip;
  const falls = s.falls ?? [];
  const facts: Fact[] = [
    { id: "span", k: "Compared over", v: s.from ? `${dateOnly(s.from)} to ${s.held ? "today" : dateOnly(s.to)}` : "No dated purchase in the statement",
      n: s.start_nav != null && s.end_nav != null ? `NAV ${s.start_nav} to ${s.end_nav}` : undefined },
    ...(b.full ? [{ id: "gap", k: "Gap in ₹", v: rupees(s.gap_rupees) }] : []),
    ...(b.full && r ? [{ id: "sip", k: "SIP record", v: `${r.months_paid} month${r.months_paid === 1 ? "" : "s"} paid, ${r.months_missed} missed`,
      n: <>{month(r.first)} to {month(r.last)} · longest unbroken run {r.longest_run} month{r.longest_run === 1 ? "" : "s"} ({month(r.longest_from)} to {month(r.longest_to)})
        {r.stopped ? ` · no instalment after ${month(r.stopped_after!)}` : ` · running for ${r.current_run} month${r.current_run === 1 ? "" : "s"}`}</> }] : []),
    ...(b.full && r && r.missed.length > 0 ? [{ id: "missed", k: "Missed", v: <>{r.missed.map(month).join(", ")}{r.months_missed > r.missed.length ? " and earlier" : ""}</> }] : []),
  ];
  // TABLE-SWEEP (owner, 29 Oct): the scheme's story as a table of facts, and each redemption after a fall as a row (they were sentences)
  return (
    <section aria-label={name ? `How you invested, ${name}` : "How you invested"}>
      <h3>How you invested</h3>
      <FactTable label={name ? `How you invested in ${name}` : "How you invested in it"} itemHead="Fact" figureHead="Figure" noteHead="Detail" rows={facts} noteUnder />
      <Notes label="About these figures" items={[
        s.idcw && "IDCW option: the NAV return leaves out payouts; your XIRR counts them.",
        s.short_span && "Under a year: both rates annualised from a short span.",
      ]} />
      {b.full && falls.length > 0 && b.pending === 0 && (
        <>
          <h3>Redemptions after a fall of {b.fall_pct}% or more</h3>
          <DataTable label={name ? `Redemptions after a fall, ${name}` : "Redemptions after a fall, this scheme"} columns={fallCols(false)} rows={falls.map((f) => ({ ...f, key: s.key, fund: s.name, source: s.high_source }))} rowKey={(f) => `${f.date}${f.type}${f.units}`} />
        </>
      )}
    </section>
  );
}
