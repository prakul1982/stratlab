import { shortName } from "../lib/movers";
import { Fragment, useEffect, useMemo, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api, ApiError } from "../lib/api";
import { SCOPE_OPTIONS } from "../lib/companyScope";
import { useCompanyScope } from "../lib/useCompanyScope";
import { eyebrowOf } from "../lib/eyebrow";
import { useApp } from "../lib/app";
import { ago, dayIn, fmtDate, marketTz, safeHref } from "../lib/format";
import { saveRegion, savedRegion, screenCap, type Region } from "../lib/research";
import { sizeChoices } from "../lib/calendarWeeks";
import { CALL_KINDS, CALL_TINTS, CALLS_FILTERS, CALLS_VIEW, DAYS_DRAWN, SPAN_VALUES, bandOf, dayTimes, spanDays, spans, type CallMark } from "../lib/callsView";
import { useViewState } from "../lib/viewState";
import { SIZE_NAME, indexChoices, type Facets } from "../components/CalendarFilters";
import { RegionSwitch } from "../components/Research";
import { Behind, BehindPart, CalmHead, ColumnPick, DayTimes, filterChips, FilterBar, FindBox, HowMade, Key, Lead, Pick, PictureWait, shownColumns, ViewControls, type TimeChip } from "../components/viz";
import { Card, DataTable, EmptyState, ErrorState, PlanNote, Seg, usePhone, type Column } from "../components/kit";
import { Tag } from "../components/kit/blocks";
import "../components/invest/invest.css";

/* /research/earnings-calls (f5): the Calendar's "Earnings calls" tab. Every results call and meeting with analysts or investors
 * coming up, India from the companies' own notices to the exchange (date, time and zone as filed, the notice and a webcast or
 * dial-in link when the filing gives one) and the US from the results calendar (the day and the session). "Held" lists the last
 * three weeks with what was filed after each call: its transcript, recording and presentation. Links are only ever the filings'
 * own. Free: this week's calls; Basic: the full calendar, the filters and the feed (plans.py earnings_calls). Facts only.
 * The redesign (picture 94): a card a day, its companies in order of time; the list, with every notice and dial-in link, is a row under it. */

export interface CallLink { kind: string; label: string; url: string; filed: string | null }
export interface CallRow {
  id: string; region: Region; symbol: string; name: string; date: string; until: string | null; dates: string[] | null; time: string | null;
  tz: string | null; session: string | null; type: "call" | "meet" | "results"; type_label: string; links: CallLink[]; noticed: boolean; mine: boolean;
  cap?: number | null; band?: string | null; sector?: string | null; fo?: boolean;
}
interface CallsView {
  region: Region; scope: "all" | "mine"; when: "upcoming" | "past"; kind: string; today: string; from: string; to: string; updated_at: string | null;
  matching: number; rows: CallRow[]; more: number; counts: { call: number; meet: number; results: number }; note: string; pending: boolean;
  full: boolean; plan_needed: string | null; mine_count: number; offset?: number;
  /** the picture: a day's largest companies, how many each day has, what the filters offer, and the days the page can show */ marks?: CallMark[]; days?: { date: string; count: number }[]; facets?: Facets | null; holds?: { from: string; to: string };
}

const WHEN = [{ value: "upcoming", label: "Coming up" }, { value: "past", label: "Held" }];

const SESSION: Record<string, string> = { before: "Before open", during: "In session", "z-after": "After close" };

/** "Mon 16 Nov" or "Mon 16 Nov to Wed 18 Nov" for a run of meetings. */
export function callDay(r: Pick<CallRow, "date" | "until">): string {
  const d = fmtDate(r.date, { weekday: true, year: false });
  return r.until && r.until !== r.date ? `${d} to ${fmtDate(r.until, { weekday: true, year: false })}` : d;
}

/** The time as filed with its zone ("16:00 IST"), the US session ("After the close, ET"), or nothing when the filing gives none. */
export function callTime(r: Pick<CallRow, "time" | "tz" | "session"> & { region?: string }, region?: string): string | null {
  // LIVE13A-027: a time filed without its zone says so ("09:00" sat between "09:00 IST" and "09:00 SGT")
  // LIVE15A-024 (owner's default): an Indian company's notice with no zone is in India's time, IST, said so as "(IST assumed)"
  const india = (region ?? r.region) === "IN";
  if (r.time) return `${r.time}${r.tz ? ` ${r.tz}` : india ? " IST (assumed: the notice gives no zone)" : ", zone not given"}`;
  if (r.session) return `${r.session[0].toUpperCase()}${r.session.slice(1)}${r.tz ? `, ${r.tz}` : ""}`;
  return null;
}

/** LIVE13A-027: one link per kind of document ("Notice ↗ Notice ↗" for a notice filed twice): the first of each label. */
export const oneEach = <L extends { label: string }>(links: L[]): L[] => links.filter((x, i) => links.findIndex((y) => y.label === x.label) === i);

function Links({ r }: { r: CallRow }) {
  if (!r.links.length) return <span className="k-muted">–</span>;
  return (
    <span className="calls-links">
      {oneEach(r.links).map((x) => (
        <a key={x.url} className="btn quiet sm" href={safeHref(x.url)} target="_blank" rel="noopener noreferrer">
          {x.label}<span aria-hidden="true"> ↗</span><span className="sr-only">, {r.name} (opens in a new tab)</span>
        </a>
      ))}
    </span>
  );
}

export function EarningsCallsPage() {
  const { me, fail } = useApp();
  const phone = usePhone();
  const [params] = useSearchParams(), said = params.get("region")?.toUpperCase();
  const [region, setRegionState] = useState<Region>(said === "US" || said === "IN" ? said : savedRegion());
  const [scope, setScope] = useCompanyScope();
  const { view: f, set, reset } = useViewState("calls", CALLS_VIEW, { when: WHEN.map((o) => o.value), kind: CALL_KINDS.map((o) => o.value), fo: ["", "1"], span: SPAN_VALUES, days: DAYS_DRAWN.map((o) => o.value), tint: CALL_TINTS.map((o) => o.value) });
  const past = f.when === "past", when = past ? "past" : "upcoming";
  const [q, setQ] = useState("");
  const [data, setData] = useState<CallsView | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [tries, setTries] = useState(0);
  // a plan without the full calendar asks for this week's calls only: the filters would be refused (402), so it asks again without them
  const [teaser, setTeaser] = useState(false);
  // what the page is locked to is known from the account before the calendar has come, so its note is in place from the first frame
  const full = !teaser && (data?.full ?? (me?.paid_plan ?? me?.plan) !== "free");
  const setRegion = (r: Region) => { setData(null); setRegionState(r); saveRegion(r); set({ sector: "", index: "", fo: "", region: r } as Partial<typeof CALLS_VIEW>); };
  const today = data?.today ?? dayIn(new Date(), marketTz(region)) ?? "", two = spanDays(f.span, past, today);
  const listQs = () => {
    const qs = new URLSearchParams(full ? { region, scope, when, kind: region === "IN" ? f.kind : "all", q: q.trim(), size: f.size, sector: f.sector, index: f.index, fo: f.fo && region === "IN" ? "true" : "",
      start: two?.start ?? "", end: two?.end ?? "" } : { region });
    for (const [k, v] of [...qs]) if (!v) qs.delete(k);
    return qs;
  };
  // site89b (server paging): the server answers a page of the list; the next page is asked for as the reader nears the end of the rows
  // (the DataTable's AUTO-LOAD), and a page for a list that has since changed is dropped
  const gen = useRef(0);
  const [busy, setBusy] = useState(false);
  // a list the first answer didn't hold whole keeps its "Loaded N of M" line once every row is in
  const [paged, setPaged] = useState(false);
  useEffect(() => {
    let live = true;
    const ticket = ++gen.current;
    setError(null); setBusy(false);
    const t = setTimeout(() => {
      api<CallsView>(`/research/earnings-calls?${listQs()}`).then((x) => { if (live && ticket === gen.current) { setData(x); setPaged(x.matching > x.rows.length); if (!x.full) setTeaser(true); } })
        .catch((e) => { if (!live) return; if (e instanceof ApiError && e.status === 402) setTeaser(true); else setError((e as Error).message); });
    }, q ? 300 : 0);
    return () => { live = false; clearTimeout(t); };
  }, [region, scope, when, f.kind, f.size, f.sector, f.index, f.fo, f.span, q, tries, full]);   // eslint-disable-line react-hooks/exhaustive-deps
  const page = (offset: number) => { const qs = listQs(); qs.set("offset", String(offset)); return api<CallsView>(`/research/earnings-calls?${qs}`); };
  const asking = useRef<string | null>(null);     // the page being read: the end of the rows can be reached twice before the page redraws
  const loadMore = () => {
    if (!data || busy) return;
    const ticket = gen.current, at = `${ticket}:${data.rows.length}`;
    if (asking.current === at) return;
    asking.current = at;
    setBusy(true);
    page(data.rows.length)
      .then((x) => { if (ticket === gen.current) setData((cur) => (cur ? { ...cur, rows: [...cur.rows, ...x.rows.filter((r) => !cur.rows.some((c) => c.id === r.id))], more: x.more } : cur)); })
      .catch(() => { asking.current = null; })          // a page that couldn't be read is asked again at the next nearing of the end
      .finally(() => { if (ticket === gen.current) setBusy(false); });
  };
  /** Every row, for the file: the pages not read yet are read first. */
  const every = async () => {
    const got = [...(data?.rows ?? [])];
    try {
      while (data && got.length < data.matching) {
        const more = (await page(got.length)).rows.filter((r) => !got.some((c) => c.id === r.id));
        if (!more.length) break;
        got.push(...more);
      }
    } catch (e) { fail(e); throw e; }
    return got;
  };

  const tz = marketTz(region), IN = region === "IN", facets = data?.facets ?? null;
  const cols: Column<CallRow>[] = [
    { key: "co", header: "Company", rowHeader: true, wrap: true, csv: (r) => (r.name === r.symbol ? r.name : `${r.name} · ${r.symbol}`), cell: (r) => (
      <><Link className="link" to={`/research/${r.region}/${encodeURIComponent(r.symbol)}`} title={r.name}>{shortName(r.name)}</Link>
        {/* LIVE14A-019: a row whose source gives no name ("AGTX · AGTX") says the ticker once */}
        {(r.name !== r.symbol || r.mine) && <span className="k-sub-line k-muted">{[r.name !== r.symbol && r.symbol, r.mine && "yours"].filter(Boolean).join(" · ")}</span>}</>) },
    { key: "when", header: past ? "Held" : "When", cell: (r) => (
      <span className="calls-when">{/* each day whole on its line; a meet of several days may take two, so the table keeps its links on a small screen */}
        {`${callDay(r)}${r.date === data?.today ? " · today" : ""}`.split(/ (?=to )/).map((x, i) => <Fragment key={x}>{i > 0 && " "}<span className="nowrap">{x}</span></Fragment>)}
        {callTime(r) && <span className="k-sub-line">{callTime(r)}</span>}</span>) },
    { key: "type", header: "Event", wrap: true, cell: (r) => <>{r.type === "meet" ? r.type_label : <Tag tint="blue">{r.type_label}</Tag>}{!r.noticed && <span className="k-sub-line">from the filing after it</span>}</>, csv: (r) => r.type_label + (r.noticed ? "" : " (from the filing after it)") },
    { key: "sec", header: IN ? "Sector" : "Industry division", wrap: true, cell: (r) => r.sector ?? <span className="k-muted">–</span>, csv: (r) => r.sector ?? "" },
    { key: "cap", header: "Market value", numeric: true, cell: (r) => (r.cap != null ? screenCap(r.cap, region) : <span className="k-muted">–</span>), csv: (r) => r.cap ?? "" },
    { key: "links", header: "Links", wrap: true, csv: (r) => r.links.map((x) => `${x.label}: ${x.url}`).join(" | "), cell: (r) => <Links r={r} /> },
  ];

  const picture = useMemo(() => dayTimes(data?.marks ?? [], data?.days ?? [], f.days === "every", data?.from ?? "", data?.to ?? ""), [data?.marks, data?.days, data?.from, data?.to, f.days]);
  const tone = (m: CallMark): TimeChip["tone"] => (f.tint === "mine" ? (m.mine ? "gold" : "flat") : f.tint === "size" ? (m.cap == null ? "flat" : m.cap >= mid ? "blue" : "sand") : m.type === "meet" ? "flat" : "blue");
  // the middle company of these days: larger ones and smaller ones, whatever the market or the season
  const mid = useMemo(() => { const c = (data?.marks ?? []).map((m) => m.cap).filter((x): x is number => x != null).sort((a, b) => a - b); return c.length ? c[Math.floor(c.length / 2)] : Infinity; }, [data?.marks]);
  const chipOf = (m: CallMark): TimeChip => ({ id: m.id, name: m.symbol, time: m.local ?? (m.session ? SESSION[bandOf(m)] : "No time given"), tone: tone(m), mine: f.tint !== "mine" && m.mine, href: `/research/${region}/${encodeURIComponent(m.symbol)}`,
    facts: [m.name, [m.type === "call" ? "Earnings call" : m.type === "meet" ? "Analyst or investor meet" : "Results", callDay(m), callTime({ ...m, region })].filter(Boolean).join(", "), ...(m.cap != null ? [`Worth ${screenCap(m.cap, region)}`] : []),
      ...(m.links.length ? [`Filed: ${m.links.join(", ")}`] : []), ...(m.mine ? ["Yours"] : [])] });
  const key = f.tint === "mine" ? [{ tone: "gold" as const, text: "Yours" }, { tone: "flat" as const, text: "Others" }] : f.tint === "size" ? [{ tone: "blue" as const, text: "The larger half" }, { tone: "sand" as const, text: "The smaller half" }, { tone: "flat" as const, text: "No market value kept" }]
    : IN ? [{ tone: "blue" as const, text: "Earnings call" }, { tone: "flat" as const, text: "Analyst or investor meet" }] : [{ tone: "blue" as const, text: "Results day" }];
  const drawn = new Set((data?.marks ?? []).map(tone));

  const narrowed = CALLS_FILTERS.filter((k) => f[k] !== CALLS_VIEW[k]).length + (q ? 1 : 0), off = !full || !data;
  const sizes = sizeChoices(SIZE_NAME).filter((o) => o.value === f.size || !facets || o.value.split(",").every((id) => !id || (facets.sizes.find((x) => x.id === id)?.count ?? 0) > 0));
  const sectorName = IN ? "Sector" : "Industry division";
  const sectors = [{ value: "", label: "All" }, ...(facets?.sectors ?? []).map((x) => ({ value: x.name, label: `${x.name} (${x.count})` })), ...(f.sector && !facets?.sectors.some((x) => x.name === f.sector) ? [{ value: f.sector, label: f.sector }] : [])];
  const indices = [{ value: "", label: "Any" }, ...indexChoices(facets?.indices ?? [], f.index).map((i) => ({ value: i.id, label: `${i.name} (${i.count})` }))];
  const fos = [{ value: "", label: "All stocks" }, { value: "1", label: `F&O stocks only${facets?.fo != null ? ` (${facets.fo})` : ""}` }];
  const back = (k: (typeof CALLS_FILTERS)[number]) => () => set({ [k]: CALLS_VIEW[k] }), clear = () => { setQ(""); reset([...CALLS_FILTERS]); };
  const chips = full ? filterChips([{ label: "Find", value: q, onRemove: () => setQ("") }, IN && { label: "Kind", value: f.kind === "all" ? "" : f.kind, options: CALL_KINDS, onRemove: back("kind") }, { label: "Company size", value: f.size, options: sizes, onRemove: back("size") },
    { label: sectorName, value: f.sector, options: sectors, onRemove: back("sector") }, { label: "Days", value: f.span, options: spans(past), onRemove: back("span") }, { label: "Index", value: f.index, options: indices, onRemove: back("index") },
    IN && { label: "F&O", value: f.fo, options: fos, onRemove: back("fo") }]) : [];

  const lede = IN
    ? "Results calls and meetings with analysts or investors, from the companies' own notices to the exchange: the day, the time as filed, and the notice and webcast or dial-in link when the filing gives one. After a call, its transcript, recording and presentation once they are filed."
    : "The days US companies report their results and the session they announced, before the open or after the close, with the earnings release once it is filed. A day's largest companies come first.";
  const tableName = past ? "Earnings calls and meetings held" : "Earnings calls and meetings coming up", nounOf = (n: number) => (IN ? (n === 1 ? "call or meeting" : "calls and meetings") : n === 1 ? "results day" : "results days"), noun = nounOf(2);
  const nothing = data?.scope === "mine" ? "None of your stocks has a call or meeting in these days." : q ? "No company by that name has a call in these days." : narrowed ? "Nothing in these days meets the filters." : "Nothing in these days.";
  const pending = !!data?.pending && !data.rows.length;
  return (
    <div className="k-page">
      <CalmHead eyebrow={eyebrowOf("/research/earnings-calls")} title={IN ? "Earnings calls and meets" : "US results days"} label="Earnings calls"
        asOf={data?.updated_at ?? null} asOfPending={!data && !error} asOfTz={tz} info={lede} infoLabel="About these dates">
        <RegionSwitch region={region} setRegion={setRegion} short />
        {full && <Seg label="Show" value={when} onChange={(v) => set({ when: v, span: "" })} options={WHEN} />}
        {full && <Seg label="Companies" value={scope} onChange={(v) => setScope(v)} options={SCOPE_OPTIONS} />}
      </CalmHead>
      <Lead ready={!!data || !!error} testId="calls-count">
        {data ? `${data.matching.toLocaleString("en-IN")} ${nounOf(data.matching)} ${data.when === "past" ? "held " : ""}from ${fmtDate(data.from, { weekday: true, year: false })} to ${fmtDate(data.to, { weekday: true, year: false })}${data.scope === "mine" ? ". Your holdings, watchlist, notebooks and paper sessions." : "."}` : !error ? "Reading the calendar…" : null}
      </Lead>
      <FilterBar onReset={clear} chips={chips} moreSet={full ? [f.index, f.fo].filter(Boolean).length : 0} more={[{ name: "The company", children: <>
        <Pick label="Index" value={full ? f.index : ""} fallback="" disabled={off} onChange={(v) => set({ index: v })} options={indices} />
        {IN && <Pick label="F&O" value={full ? f.fo : ""} fallback="" disabled={off} onChange={(v) => set({ fo: v })} options={fos} />}</> }]}>
        {full && <FindBox key={region} label="Find a company" value={q} onChange={setQ} testId="calls-find" />}
        {IN && <Pick label="Kind" value={full ? f.kind : "all"} fallback="all" disabled={off} onChange={(v) => set({ kind: v })} options={CALL_KINDS} />}
        <Pick label="Company size" value={full ? f.size : ""} fallback="" disabled={off} onChange={(v) => set({ size: v })} options={sizes} />
        <Pick label={sectorName} value={full ? f.sector : ""} fallback="" disabled={off} onChange={(v) => set({ sector: v })} options={sectors} />
        <Pick label="Days" value={full ? f.span : ""} fallback="" disabled={off} onChange={(v) => set({ span: v })} options={full ? spans(past) : [{ value: "", label: "This week" }]} custom={full ? { kind: "dates", min: data?.holds?.from, max: data?.holds?.to } : undefined} />
      </FilterBar>
      {!full && (
        <div data-testid="calls-locked"><PlanNote plan="basic">This week's calls, each with its notice and webcast or dial-in link, are on every plan. Every week ahead, the calls already held with their transcript, recording and presentation, the filters and your stocks' calls in your calendar feed are on the {data?.plan_needed ?? "Basic"} plan.</PlanNote></div>
      )}
      {error ? <ErrorState title="The calendar couldn't be read" action={{ label: "Try again", onClick: () => setTries((x) => x + 1) }}>{error}</ErrorState>
        : !data ? <Card className="viz-card"><PictureWait high={phone ? 700 : 420} label="Reading the calendar" /></Card>
        : pending ? (
          <Card><EmptyState title="The first read hasn't finished">The exchange's notices are read each evening after the filings of the day; the calendar fills after that read.</EmptyState></Card>
        ) : !data.rows.length ? (
          <Card><EmptyState title={nothing.replace(/\.$/, "")} action={narrowed ? { label: "Clear filters", onClick: clear } : data.scope === "mine" ? { label: "See all companies", onClick: () => setScope("all") } : undefined}>
            {`${fmtDate(data.from, { weekday: true, year: false })} to ${fmtDate(data.to, { weekday: true, year: false })}.`}</EmptyState></Card>
        ) : picture.some((d) => d.marks.length) && (
          <Card className="viz-card inv-board" label="When they are, a card a day in order of time" testId="calls-picture">
            <div className="viz-part">
              <div className="viz-headline"><h2>{past ? "When they were" : "When they are"}</h2><span className="k-note">{IN ? "times in India" : "before the open or after the close"}</span>
                <ViewControls label="How the days are drawn">
                  <Pick label="Show" value={f.days} fallback="with" onChange={(v) => set({ days: v })} options={DAYS_DRAWN} />
                  <Pick label="Colour by" value={f.tint} fallback="kind" onChange={(v) => set({ tint: v })} options={CALL_TINTS} />
                </ViewControls></div>
              <DayTimes label="A card a day, in order of time" today={data.today} days={picture.map((d) => ({ date: d.date, count: d.count, chips: d.marks.map(chipOf) }))} />
              <Key items={key.filter((k) => drawn.has(k.tone)).map((k) => ({ ...k, shape: "bar" as const }))}>{f.tint !== "mine" && data.marks?.some((m) => m.mine) ? "An outline is one of your stocks" : null}</Key>
            </div>
          </Card>)}
      {data && !pending && <Behind page="calls" rows={[
        { id: "calls", testId: "calls-table", name: past ? "Held" : "Coming up", count: data.matching, what: past ? "each with what was filed after it: transcript, recording, presentation" : IN ? "each with its notice and its webcast or dial-in link" : "each with its session, and the release once it is filed",
          csv: data.rows.length ? { name: "earnings calls", label: tableName, columns: cols, rows: data.rows, all: every } : null,
          body: () => <BehindPart label={past ? "Held" : "Coming up"} tools={<ColumnPick all={cols} value={f.cols} onChange={(v) => set({ cols: v })} />}>
            <DataTable stack label={tableName} columns={shownColumns(cols, f.cols)} rows={data.rows} rowKey={(r) => r.id}
              more={paged ? { total: data.matching, load: loadMore, busy, noun } : undefined} empty={nothing} /></BehindPart> },
        { id: "made", name: "How these dates are made", what: "where they come from, and what a time without a zone means", body: () => <HowMade>
          <p className="k-note">{lede}</p>
          <p className="k-note">{data.note}{data.updated_at ? ` Updated ${ago(data.updated_at)}.` : ""}</p>
          {IN && <p className="k-note">A notice that gives no zone is taken to be in India's time, and says so. In the picture a time given in another zone stands at its hour in India; the list keeps it as filed.</p>}
          <p className="k-note">A day of the picture holds its 40 largest companies, yours first; the list has every one.</p></HowMade> },
      ]} />}
    </div>
  );
}
