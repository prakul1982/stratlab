import { useEffect, useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { useLiveRefresh } from "../lib/liveRefresh";
import { changeDir, fmtDate, fmtTime, marketTz, pct, safeHref } from "../lib/format";
import { newsWhen } from "../lib/researchFormat";
import { researchApi, type MoodBreadthRow, type NewsItem, type PulseAI, type PulseMood, type Region } from "../lib/research";
import { keepMood, keptMood, moodOldAt, moodStale } from "../lib/moodCache";
import { companyRows, crore, fromHighText, moverRows, movedBy, quoteMove, riskLevel, sectorCount, sessionHeader, sessionWord, signedPoints, signedPts, signedWhole, storyOf, whole } from "../lib/pulseMood";
import { Card, CardHead, DataTable, Delta, EmptyState, Signed, Skeleton, Working, type Column } from "../components/kit";
import { IconSquare, Tag } from "../components/kit/blocks";
import { moodTone, moodWords } from "../lib/moodWords";
import { sparseNotes } from "../components/kit/DataTable";

/* The Market pulse's tables (MOOD-1). On a phone the tables of figures are DataTable's `compact` rows (LIVE4-010/007: Mood was 16,604px
 * on a phone, a card of labelled figures a row): the name with its day's figures at the right, the rest in one line under it. Every block that shows figures or records is a table with a header row, numbers
 * right-aligned and a ▲/▼ with a sign for a change; on a phone each row is a card (DataTable's stack). The words above them
 * come from the same payload (intel/mood.py), so a line and its table agree. Facts only: no advice, no forecast. */

const day = (iso: string | null | undefined) => (iso ? fmtDate(iso, { year: false }) : "");
const chg = (v: number | null | undefined) => (v == null ? "–" : <Delta value={v}>{pct(v, 2)}</Delta>);

/** The mood as the server read it, again each minute while the market trades; `pending` until its first read is back. */
export function usePulseMood(region: Region) {
  // the last read at once (this session's, else this device's), a fresh one read behind it; the loading bar only when there is none
  const [mood, setMood] = useState<PulseMood | null>(() => keptMood(region));
  const [error, setError] = useState<string | null>(null);
  const [again, setAgain] = useState(0);
  useEffect(() => {
    let live = true, tries = 0, fresher = 0;
    let next: ReturnType<typeof setTimeout> | undefined;
    const shown = keptMood(region);
    setMood(shown); setError(null);
    const load = () => researchApi.pulseMood(region).then((d) => {
      if (!live) return;
      if (d.pending) {
        if (tries++ < 20) next = setTimeout(load, 3000);
        else if (!keptMood(region)) setError("The market's figures are taking longer than usual.");
        return;
      }
      keepMood(region, d);
      setMood(d);
      // an old copy (the server's last read from before a restart, or from before the open or close): asked again for the fresh one
      if (moodStale(d) && fresher++ < 8) next = setTimeout(load, 4000);
    }).catch((e) => { if (live && !keptMood(region)) setError((e as Error).message || "The market's figures couldn't be read."); });
    load();
    return () => { live = false; if (next) clearTimeout(next); };
  }, [region, again]);
  useLiveRefresh(!!mood?.is_open, () => { researchApi.pulseMood(region).then((d) => { if (!d.pending) { keepMood(region, d); setMood((cur) => (cur ? d : cur)); } }).catch(() => undefined); });
  return { mood, error, retry: () => setAgain((n) => n + 1), updating: moodStale(mood) };
}

/** The time of a session read over 20 minutes old (LIVE15A-002), with its zone, for the tables' day column; else null. */
export const moodOldTime = (m: PulseMood | null, region: Region): string | null => {
  const at = moodOldAt(m);
  return at ? fmtTime(at, { tz: marketTz(region), zone: true }) : null;
};

/** The headline and its few lines, each from one of the tables below. */
export function MoodCard({ m, region, updating = false, behindNote }: { m: PulseMood; region: Region;
  /** an older read shown while a fresh one is read behind it: its read time says when, with the kit's small bar beside it (LIVE4-024) */
  updating?: boolean;
  /** the read is of an earlier session than the index levels above: said once, here (LIVE7A-001) */
  behindNote?: string | null }) {
  const tz = region === "IN" ? "Asia/Kolkata" : "America/New_York";
  const readDay = m.read_at ? new Date(m.read_at).toLocaleDateString("en-CA", { timeZone: tz }) : null;
  const today = new Date().toLocaleDateString("en-CA", { timeZone: tz });
  const readAt = m.read_at ? `${readDay !== today ? `${fmtDate(readDay!, { weekday: true, year: false })}, ` : ""}${fmtTime(m.read_at, { tz: marketTz(region), zone: true })}` : "";
  // LIVE9A-001/002: a read of an earlier session than the index levels above is never shown as the current one: its card is titled with its
  // session and its headline starts with that day, and the line saying the new session's read is under way comes first
  const behind = !!behindNote && !!m.session;
  // LIVE15A-002: a session read over 20 minutes old says its time: its lines and the tables below are of then, the index levels above of now
  const old = !behind ? moodOldTime(m, region) : null, tone = m.headline ? moodTone(m.headline) : null, said = tone ? tone.rest : m.headline;
  return (
    <Card testId="pulse-mood-card">
      <CardHead title={behind ? `The mood · ${day(m.session)} session` : "The mood"} info="One short headline and a few lines, each worked out from the tables below with one rounding, so a line and its table cannot disagree. Facts about today, not a forecast. The index levels are in the first table."
        actions={m.read_at ? <span className="k-row k-note" data-testid="pulse-mood-read">Read {readAt}{m.during ? ", during the session" : ""}{updating && <Working inline label="Reading the market again" />}</span> : undefined} />   {/* with its zone (LIVE4-007) */}
      {behindNote && <p className="k-note" data-testid="pulse-mood-behind">{behindNote}</p>}
      {old && <p className="k-note" data-testid="pulse-mood-old">These lines and the tables below are from the {old} read; the index levels above are newer.{updating ? " A new read is under way." : ""}</p>}
      {m.headline ? <p className="inv-summary" data-testid="pulse-mood">{tone && <Tag tint={tone.tint}>{tone.tone}</Tag>} <b>{behind ? `On ${day(m.session)}: ${said}` : old ? `At ${old}: ${said}` : said}</b></p> : <p className="k-small k-muted">The tables below are the day's figures; their summary isn't available right now.</p>}
      {m.lines.length > 0 && <ul className="mood-words" data-testid="pulse-mood-lines">{moodWords(m).map((w) => <li key={w.line}><IconSquare icon={w.icon} tint={w.tint} size={36} />{w.title && <b>{w.title}</b>}<span>{w.line}</span></li>)}</ul>}
    </Card>
  );
}

export function BreadthTable({ b: given, open = true, behind = false }: { b: NonNullable<PulseMood["breadth"]>; /** the market trades now */ open?: boolean;
  /** the read is of an earlier session than the levels: its live count is labelled with its own day, never "Today" (LIVE7A-001) */
  behind?: boolean }) {
  // a read behind the levels: its count is that day's, headed with its day, never "Today" (LIVE7A-001)
  const b = behind && given.live ? { ...given, live: false } : given;
  // after the close the live round is the day's final count: "on 6 Nov", not "so far today" (LIVE5-009)
  const when = b.live && open ? "so far today" : `on ${day(b.day)}`;
  // a 52-week cell without a count: while the market trades it comes with the close; after it, with the evening's count (LIVE5-003:
  // "At the close" stood 56 minutes after the close)
  const waiting = open ? "At the close" : "This evening";
  const cols: Column<MoodBreadthRow>[] = [
    { key: "m", header: "Measure", rowHeader: true, wrap: true, cell: (r) => <><b>{r.label}</b><span className="k-sub-line">{r.means}</span></> },
    // live, the 52-week highs and lows are counted at the close: their cell says so rather than standing empty (owner, 5 Nov)
    // the live count's own quarter-hour in its header, so Mood's count and Breadth's are each labelled with their round (LIVE4-005)
    { key: "now", header: b.live ? (b.at_close ? "Today, at the close" : b.at ? `Today, ${b.at}` : "Today") : day(b.day), numeric: true, brief: true, briefLabel: true, cell: (r) => (r.now == null ? (b.live ? <span className="k-muted" title="Counted from the exchange's evening price file">{waiting}</span> : "–") : r.kind === "share" ? `${r.now.toFixed(1)}%` : whole(r.now)) },
    { key: "prev", header: day(b.prev_day) || "Day before", numeric: true, cell: (r) => (r.before == null ? "–" : r.kind === "share" ? `${r.before.toFixed(1)}%` : whole(r.before)) },
    // LIVE10A-024: more stocks falling or at 52-week lows is no good news: those rows' changes in the plain chip ("New 52-week lows ▲+1" was green)
    { key: "chg", header: "Change", numeric: true, cell: (r) => (r.change == null ? "–" : <Delta badRise={r.key === "dec" || r.key === "lows"} value={r.change}>{r.kind === "share" ? signedPts(r.change) : signedWhole(r.change)}</Delta>) },
  ];
  return (
    <Card testId="pulse-breadth">
      <CardHead title={`How many stocks took part · ${b.group}`} info={`The stocks of ${b.group} counted ${when}${b.live ? (open ? " (a count every quarter hour from live prices, the 52-week highs and lows among them)" : " (the last quarter hour's count from live prices; the evening's count from the exchange's price file replaces it)") : ""}. Every stock counts once, whatever its size.`} />
      <DataTable stack compact label={`Breadth of ${b.group}`} columns={cols} rows={b.rows} rowKey={(r) => r.key} />
      {b.ratio != null && <p className="k-note">{whole(b.adv)} rose to {whole(b.dec)} fell: {b.ratio.toFixed(2)} to 1, of {whole(b.stocks)} stocks{b.live && b.at_close ? ", in the count at the closing prices" : b.live && b.at ? `, in the ${b.at} IST count${open ? "" : ", before the closing prices"}` : ""}.</p>}
    </Card>
  );
}

type SectorRow = NonNullable<PulseMood["sectors"]>["rows"][number];
/** The sector table's columns, the CSV's on its row too. `own`: the reader's own two days in words, a column of their own; `oldAt` (LIVE15A-002): the time of a
 * session read over 20 minutes old, which heads the day's column, never "Today". */
export const moodSectorCols = (own?: string | null, closedDay?: string | null, oldAt?: string | null): Column<SectorRow>[] => [
  { key: "n", header: "Sector index", rowHeader: true, cell: (r) => r.label },
  { key: "d", header: !closedDay && oldAt ? `At ${oldAt}` : sessionHeader(closedDay, day), numeric: true, brief: true, cell: (r) => chg(r.change_pct) },
  { key: "w", header: "1 week", numeric: true, cell: (r) => chg(r.w1) },
  { key: "m", header: "1 month", numeric: true, cell: (r) => chg(r.m1) },
  ...(own ? [{ key: "own", header: own, numeric: true, cell: (r: SectorRow) => chg(r.own) }] : []),
  { key: "by", header: "Moved by", wrap: true, phone: false, cell: (r) => (r.movers.length ? movedBy(r.movers, (v) => pct(v, 2)) : "–") },
];

export function SectorsTable({ s, rows = s.rows, own, closedDay, oldAt }: { /** the reader's own two days in words, a column of their own */ own?: string | null; s: NonNullable<PulseMood["sectors"]>; /** the ones the page's filter keeps (Release 241); the count above them is every one's */ rows?: NonNullable<PulseMood["sectors"]>["rows"]; closedDay?: string | null;
  /** LIVE15A-002: the time of a session read over 20 minutes old: the day's column is headed with it, never "Today" */
  oldAt?: string | null }) {
  return (
    <Card testId="pulse-sectors">
      <CardHead title="Sectors" info="Each sector index's move today, over the last 5 and 21 sessions (against today's level), and the two of its largest companies that moved it most in the direction it moved, from their size (free-float market value in India, market value in the US) and today's move." />
      <p className="k-small" data-testid="pulse-sector-count">{sectorCount(s)}.{rows.length < s.rows.length ? ` Shown: ${rows.length}, as the filter above asks.` : ""}</p>
      <DataTable stack compact label="Sector indices, best first" columns={moodSectorCols(own, closedDay, oldAt)} rows={rows} rowKey={(r) => r.name} empty="No sector index matches the filter above." />
    </Card>
  );
}

export function MoversTable({ m, closedDay, oldAt }: { m: NonNullable<PulseMood["movers"]>[number]; closedDay?: string | null; oldAt?: string | null }) {
  const rows = moverRows(m);
  const cols: Column<(typeof rows)[number]>[] = [
    { key: "n", header: "Company", rowHeader: true, cell: (r) => r.name ?? r.symbol },
    { key: "c", header: closedDay ? `Move on ${day(closedDay)}` : oldAt ? `Move at ${oldAt}` : "Move today", numeric: true, brief: true, cell: (r) => chg(r.change_pct) },
    { key: "p", header: "Points", numeric: true, cell: (r) => <Delta value={r.points}>{signedPoints(r.points)}</Delta> },
  ];
  return (
    <Card testId="pulse-movers" label={`What moved the ${m.index}`}>
      <CardHead title={`What moved the ${m.index}`} info={`The companies adding the most points to the index and taking the most from it today. ${m.note || "Points are estimated from each company's market value against the index's total, so they differ a little from the exchange's own free-float figures."}`} />
      <DataTable stack compact label={`Companies that moved the ${m.index} most`} columns={cols} rows={rows} rowKey={(r) => r.symbol}
        foot={m.est_total != null && m.actual != null ? { n: "All its companies, estimated", c: "", p: <span>{signedPoints(m.est_total)}</span> } : undefined} />
      {m.actual != null && <p className="k-note" data-testid="pulse-movers-actual">The {m.index} itself moved {signedPoints(m.actual)} points.</p>}
    </Card>
  );
}

/** `source`: the AI read's line on where its FII/DII figures come from, under the table it is about (LIVE4-006: it sat under the headlines read). */
export function FlowsTable({ f, source }: { f: NonNullable<PulseMood["flows"]>; source?: string | null }) {
  type Row = (typeof f.rows)[number];
  // R15 #16 (owner, 7 Nov: "fix ui"): coloured figures as in the other tables, not a pill each
  const net = (v: number) => <Signed value={v}>{crore(v)}</Signed>;
  const cols: Column<Row>[] = [
    { key: "d", header: "Day", rowHeader: true, cell: (r) => day(r.day) },
    { key: "f", header: "FII net", numeric: true, cell: (r) => net(r.fii) },
    { key: "i", header: "DII net", numeric: true, cell: (r) => net(r.dii) },
  ];
  return (
    <Card testId="pulse-flows">
      <CardHead title="FII and DII, cash market" info={f.note} />
      <DataTable stack compact label="FII and DII net buying, last five days" columns={cols} rows={[...f.rows].reverse()} rowKey={(r) => r.day}
        foot={{ d: `${f.rows.length}-day total`, f: net(f.fii_total), i: net(f.dii_total) }} />
      {source && <p className="k-note" data-testid="pulse-flows-source">{source}</p>}
    </Card>
  );
}

/** A change's text with its ▲/▼ before it (none when it rounds to nothing), for coloured text in a table that has no pills. */
function arrowed(value: number, text: string): ReactNode {
  const dir = changeDir(value, text);
  return dir === "flat" ? text : <><span aria-hidden="true">{dir === "up" ? "▲" : "▼"}</span>{text}</>;
}

export function RiskTable({ r }: { r: NonNullable<PulseMood["risk"]> }) {
  const cols: Column<(typeof r.rows)[number]>[] = [
    { key: "n", header: "Measure", rowHeader: true, cell: (x) => x.label },
    { key: "p", header: "Level", numeric: true, brief: true, cell: (x) => riskLevel(x) },
    // a yield's move in basis points, the rest in percent (LIVE7A-023)
    // LIVE9A-002 asked for ▲/▼ like the other tables; R15 #16 (owner, 7 Nov) keeps this card and FII/DII beside it in coloured text, no
    // pills: the arrow is in the coloured text (ci60)
    { key: "c", header: "Change", numeric: true, brief: true, cell: (x) => { const mv = quoteMove(x); return mv.value == null ? mv.text : <Signed value={mv.value}>{arrowed(mv.value, mv.text)}</Signed>; } },
    // LIVE9A-002: each level's own session, so a level from an earlier day is never read as today's (it had no date at all)
    { key: "s", header: "As of", cell: (x) => sessionWord(x.day, "", day) },
  ];
  return (
    <Card testId="pulse-risk">
      <CardHead title="Volatility, currencies and rates" info="The volatility index, the rupee, crude oil, gold, the US 10-year yield and the dollar index, with the move since the previous close (the yield's in basis points)." />
      <DataTable stack compact label="Volatility, currencies and rates" columns={cols} rows={r.rows} rowKey={(x) => x.symbol} />
    </Card>
  );
}

export function GlobalTable({ g, region, today }: { g: NonNullable<PulseMood["global"]>; region: Region;
  /** the market's date now: each row's "today" is worked out against it, not against the day the read was made (LIVE7A-001) */
  today?: string | null }) {
  const cols: Column<(typeof g.rows)[number]>[] = [
    { key: "n", header: "Market", rowHeader: true, cell: (x) => x.label },
    { key: "a", header: "Area", cell: (x) => x.tag },
    { key: "c", header: "Move", numeric: true, brief: true, cell: (x) => chg(x.change_pct) },
    { key: "s", header: "Session", cell: (x) => sessionWord(x.day, today ?? "", day) },
  ];
  return (
    <Card testId="pulse-global">
      <CardHead title={region === "IN" ? "Other markets" : "Markets overseas"} info={region === "IN" ? "Asian and European markets and US futures: their latest session's move." : "The latest session of the Asian and European markets, and India's."} />
      <DataTable stack compact label="Other markets" columns={cols} rows={g.rows} rowKey={(x) => x.symbol} />
    </Card>
  );
}

type ComingRow = { key: string; when: string; kind: string; what: ReactNode };
/** The week's results, IPOs and events, one row each. `today`: the market's date now: a result or event dated before it is over, never "coming up"
 * (LIVE9A-002: "13 Nov Results" on 16 Nov). */
export function calendarRows(c: NonNullable<PulseMood["calendar"]>, today: string | null | undefined, region: Region): ComingRow[] {
  const ahead = <T,>(xs: T[], at: (x: T) => string | null | undefined) => xs.filter((x) => { const d = at(x); return !today || !d || d.slice(0, 10) >= today; });
  return [
    ...ahead(c.results, (r) => r.date).map((r) => ({ key: `r-${r.symbol}-${r.date}`, when: day(r.date), kind: "Results", what: <>{r.name}{r.purpose ? <span className="k-sub-line">{r.purpose}</span> : null}</> })),
    ...ahead(c.ipos, (i) => i.close).map((i) => ({ key: `i-${i.name}`, when: i.close ? `closes ${day(i.close)}` : "open", kind: "IPO open", what: <>{i.name}{i.low != null && i.high != null ? <span className="k-sub-line">Price band {region === "US" ? "$" : "₹"}{i.low}–{i.high}</span> : null}</> })),
    ...ahead(c.events, (e) => e.date).map((e) => ({ key: `e-${e.date}-${e.title}`, when: `${day(e.date)}${e.time ? `, ${e.time}` : ""}`, kind: "Event", what: e.title })),
  ];
}
export function CalendarTable({ c, today, region = "IN" }: { c: NonNullable<PulseMood["calendar"]>; region?: Region; today?: string | null }) {
  const rows = calendarRows(c, today, region);
  const cols: Column<ComingRow>[] = [
    { key: "w", header: "When", rowHeader: true, cell: (r) => r.when },
    { key: "k", header: "Type", brief: true, cell: (r) => r.kind },
    { key: "d", header: "Details", wrap: true, cell: (r) => r.what },
  ];
  if (!rows.length) return null;
  return (
    <Card testId="pulse-calendar">
      <CardHead title="Coming up" info="Results due from the largest companies in the next seven days, IPOs open now, and the economic events on the app's calendar." />
      <DataTable stack compact label="Results, IPOs and events this week" columns={cols} rows={rows} rowKey={(r) => r.key} />
    </Card>
  );
}

/** The index levels, as a table (they were four tiles each with its own small line). */
export function IndexTable({ indices, missing, dayText, whenOf }: { indices: { name: string; price: number; change_pct: number | null; from_high_pct: number | null; stale?: boolean; day?: string | null; live?: boolean; settling?: boolean; delayed?: boolean; at?: string | null }[]; missing?: string[];
  dayText: (iso: string) => string; whenOf: (i: { name: string; price: number; change_pct: number | null; from_high_pct: number | null; stale?: boolean; day?: string | null; live?: boolean; settling?: boolean; delayed?: boolean; at?: string | null }) => string }) {
  type Row = (typeof indices)[number];
  const level = (i: Row) => i.price.toLocaleString(i.name.includes("NIFTY") || i.name === "SENSEX" ? "en-IN" : "en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  const cols: Column<Row>[] = [
    { key: "n", header: "Index", rowHeader: true, cell: (i) => i.name },
    { key: "l", header: "Level", numeric: true, brief: true, cell: level },
    { key: "c", header: "Change", numeric: true, brief: true, cell: (i) => (i.change_pct == null ? "–" : <Delta value={i.change_pct}>{pct(i.change_pct, 2)}</Delta>) },
    // LIVE9A-027: the brief's own rule, so the two never differ ("near its high" here, "0.3% below" in the brief, for one level)
    { key: "h", header: "Against 52-week high", numeric: true, cell: (i) => (i.from_high_pct == null ? "–" : fromHighText(i.from_high_pct)) },
    { key: "w", header: "When", cell: (i) => <span data-testid="index-when" data-stale={i.stale ? "1" : undefined}>{whenOf(i)}</span> },
  ];
  void dayText;
  return (
    <>
      <DataTable stack compact label="Index levels" columns={cols} rows={indices} rowKey={(i) => i.name} />
      {!!missing?.length && <p className="k-small k-muted" data-testid="index-missing">{missing.join(", ")} couldn't load.</p>}
    </>
  );
}

/* ---------- the AI's read: only lines that stand on a headline or a figure ---------- */
export function HotTable({ ai, region }: { ai: PulseAI; region: Region }) {
  type Row = PulseAI["hot"][number];
  const cols: Column<Row>[] = [
    { key: "n", header: "Company", rowHeader: true, cell: (h) => <b>{h.name}</b> },
    { key: "t", header: "Symbol", cell: (h) => (h.ticker ? <Link className="link" to={`/research/${region}/${encodeURIComponent(h.ticker)}`}>{h.ticker} →</Link> : "–") },
    { key: "w", header: "In the headlines", wrap: true, cell: (h) => h.why },
  ];
  return (
    <Card testId="pulse-hot">
      <CardHead title="Companies in today's headlines" />
      <DataTable stack label="Companies named in today's headlines" columns={cols} rows={companyRows(ai.hot)} rowKey={(h) => h.ticker + h.name} />
    </Card>
  );
}

export function TopicsTable({ ai }: { ai: PulseAI }) {
  type Row = PulseAI["flows"][number];
  // the direction of an institutional flow is a tag under its topic, not a column of dashes for the rows that are stories (LIVE5-009:
  // "Broad sector gains | – |")
  const cols: Column<Row>[] = [
    { key: "t", header: "Topic", rowHeader: true, wrap: true, cell: (f) => <><b>{f.title}</b>{f.direction && <span className="k-sub-line">{f.direction.toLowerCase()}</span>}</> },
    { key: "w", header: "In the headlines", wrap: true, cell: (f) => f.detail },
  ];
  return (
    <Card testId="pulse-topics">
      <CardHead title="Money and markets in the headlines" />
      <DataTable stack label="Money and markets in the headlines" columns={cols} rows={ai.flows} rowKey={(f) => f.title} />
    </Card>
  );
}

export function ThemesTable({ ai, region }: { ai: PulseAI; region: Region }) {
  type Row = PulseAI["themes"][number];
  const cols: Column<Row>[] = [
    { key: "t", header: "Theme", rowHeader: true, wrap: true, cell: (t) => <Link className="link" to={`/research/themes?region=${region}&q=${encodeURIComponent(t.theme)}`}>{t.theme}</Link> },
    { key: "d", header: "In the headlines", wrap: true, cell: (t) => t.detail },
    { key: "e", header: "Example", cell: (t) => t.example || "–" },
  ];
  return (
    <Card testId="pulse-themes">
      <CardHead title="Themes in play" />
      <DataTable stack label="Themes in play" columns={cols} rows={ai.themes} rowKey={(t) => t.theme} />
    </Card>
  );
}

/** The headlines the main story counts, marked, so "3 of 8" can be counted by eye. */
export function HeadlinesTable({ items, ai }: { items: NewsItem[]; ai: PulseAI | null }) {
  const sorted = [...items].sort((a, b) => (b.at ? Date.parse(b.at) : -Infinity) - (a.at ? Date.parse(a.at) : -Infinity));
  const story = ai?.story ?? null;
  // the main story marks a column only when most headlines carry it; else it is a line under the ones that do (LIVE4-006: "–" in 12 of 14 rows)
  const marked = story ? sorted.filter((n) => storyOf(story, n.headline)).length : 0;
  const under = !!story && sparseNotes(marked, sorted.length);
  const cols: Column<NewsItem>[] = [
    { key: "h", header: "Headline", rowHeader: true, wrap: true, cell: (n) => {
      const mark = under ? storyOf(story, n.headline) : null;
      return <><a className="link" href={safeHref(n.url)} target="_blank" rel="noopener noreferrer">{n.headline} ↗</a>{mark && <span className="k-sub-line" data-testid="pulse-story-mark">Main story: {mark}</span>}</>;
    } },
    ...(story && !under ? [{ key: "s", header: "Main story", cell: (n: NewsItem) => storyOf(story, n.headline) ?? "–" } as Column<NewsItem>] : []),
    { key: "src", header: "Source", cell: (n) => n.source ?? "–" },
    { key: "w", header: "When", cell: (n) => newsWhen(n.at) ?? "–" },
  ];
  // a read written from the last session's headlines stands above an empty list: the list says it has nothing newer (LIVE4-007)
  if (!items.length) return <EmptyState title={ai ? "No newer headlines yet" : "No headlines yet today"}>{ai ? "The read above was written from the last session's headlines. New ones are read every few minutes." : "They are read again every few minutes."}</EmptyState>;
  return (
    <>
      <DataTable stack compact label="Today's headlines" columns={cols} rows={sorted} rowKey={(n, i) => `${i}-${n.headline}`} />
      {story && <p className="k-note" data-testid="pulse-story">The main story in today's headlines: {story.label}, {story.n} of {story.of} (marked above{under ? " under each headline it counts" : ""}).</p>}
    </>
  );
}

export function MoodSkeleton() { return <Card><Skeleton label="Reading the tape" lines={3} /></Card>; }
