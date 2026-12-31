import { homeRegion } from "../lib/homeMarket";
import { download as save } from "../lib/share";
import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api, ApiError } from "../lib/api";
import { useApp } from "../lib/app";
import { asOf, dayIn, fmtDate, marketTz, pct, safeHref } from "../lib/format";
import { briefDay, briefTitle, issueStamp, issueTab, issueToShow, NEWS_FOOTER, pastBriefs, SECTIONS, type BriefCell, type BriefTable, beyondParts, type Issue, type IssueRow } from "../lib/news";
import { Badge, Card, CardHead, CsvButton, EmptyState, ErrorState, Seg, Signed, Skeleton, type Column, DataTable } from "../components/kit";
import { Behind, CalmHead, filterChips, FilterBar, FindBox, Pick, PickMany, type BehindRow } from "../components/viz";
import { Bell, Download } from "../components/Icons";
import { BriefTables } from "../components/BriefTables";
import { BriefParts } from "../components/brief/BriefParts";
import { PastBriefs } from "../components/brief/PastBriefs";
import { summaryBeyond } from "../lib/briefCal";
import { inAppPath } from "../lib/investUi";
import { TYPED, useViewState } from "../lib/viewState";
import { scrollBehavior } from "../lib/motion";

/* Today's brief (picture 25, approved 29 Dec 2026): one brief at a time, drawn from the same parts as its email, in the same order and with the same figures
 * (newsletter/pictures.py). Every past brief is a day of the calendar under it, or a line of its list; the day's own tables are the boxes at the foot. */

type Tab = "IN" | "US" | "mine";
const TABS: [Tab, string, string][] = [["IN", "Market brief: India", "India"], ["US", "Market brief: US", "US"], ["mine", "My stocks", "My stocks"]];
const TAB_KEY = "stratlab.news.tab";
const isTab = (t: string | null): t is Tab => t === "IN" || t === "US" || t === "mine";
const listPath = (t: Tab, limit: number) => (t === "mine" ? `/news?kind=my_stocks&limit=${limit}` : `/news?kind=market&region=${t}&limit=${limit}`);
/** The newest 20 first, so the day's brief opens at once, then all the server keeps (60) behind them (DI-027: the list once stopped at 3 Oct with nothing older). */
const FIRST = 20, ALL = 60;
/** Each list as last read, by its path: a tab opened again (or read ahead while the first one was shown) paints at once and
 * is read again behind it (LIVE10A-036: the US tab said "Loading the issues…" for over 4 s). */
const seen = new Map<string, IssueRow[]>();
/** The weekdays each market was shut over the weeks its list covers, by the exchange's calendar; a brief on your own stocks is of both markets, so none is called closed. */
const shut = new Map<string, string[]>();
const readList = (path: string) => api<{ issues?: IssueRow[]; closed?: string[] }>(path).then((r) => {
  const rows = Array.isArray(r?.issues) ? r.issues : [];
  const at = path.replace(/&limit=.*/, "");
  if (r?.closed && r.closed.length >= (shut.get(at)?.length ?? 0)) shut.set(at, r.closed);
  if (!path.includes("my_stocks")) seen.set(path, rows);   // a reader's own list is never kept past its page
  return rows;
});
const DEFAULTS = { kind: "all", span: "all", sections: "", find: "", as: "calendar" };
const ALLOWED = { kind: ["all", "daily", "weekly"], span: ["all", "7", "30", TYPED], as: ["calendar", "list"] };
const KINDS = [{ value: "all", label: "Daily and weekly" }, { value: "daily", label: "Daily" }, { value: "weekly", label: "Weekly" }];
const SPANS = [{ value: "all", label: "All kept" }, { value: "7", label: "Last 7 days" }, { value: "30", label: "Last 30 days" }];

/** The newsletters, readable in the app: the newest brief of the market, or the one picked. */
export function NewsPage() {
  const [params, setParams] = useSearchParams();
  const saved = (() => { try { return localStorage.getItem(TAB_KEY); } catch { return null; } })();
  const fromUrl = params.get("tab");
  const tab: Tab = isTab(fromUrl) ? fromUrl : isTab(saved) ? saved : homeRegion();
  const picked = params.get("issue"), kind = tab === "mine" ? "my_stocks" : "market";
  const { view, set, reset } = useViewState<typeof DEFAULTS>("news", DEFAULTS, ALLOWED);
  const sections = view.sections.split(",").filter((x) => SECTIONS[kind].some((o) => o.value === x));

  // the list with the tab it is of: a list still on screen from the tab before is never taken for this tab's (R13-004)
  const [list, setList] = useState<{ tab: Tab; rows: IssueRow[] } | null>(null);
  const rows = list && list.tab === tab ? list.rows : null;
  const [listError, setListError] = useState<string | null>(null);
  const [tries, setTries] = useState(0);
  // a brief picked from the tiles at the foot opens at the top: the page goes to it, or nothing seemed to happen (DI-025)
  const top = useRef<HTMLDivElement>(null);

  const pick = useCallback((id: string, scroll = false) => {
    setParams((p) => { const n = new URLSearchParams(p); n.set("issue", id); return n; }, { preventScrollReset: true });
    if (scroll) top.current?.scrollIntoView({ block: "start", behavior: scrollBehavior() });
  }, [setParams]);
  const choose = (t: string) => {
    try { localStorage.setItem(TAB_KEY, t); } catch { /* storage off */ }
    setParams((p) => { const n = new URLSearchParams(p); n.set("tab", t); n.delete("issue"); n.delete("sections"); return n; }, { preventScrollReset: true });
  };

  useEffect(() => {
    let live = true;
    const first = listPath(tab, FIRST), whole = listPath(tab, ALL), had = seen.get(whole) ?? seen.get(first);
    setList(had ? { tab, rows: had } : null); setListError(null);
    readList(first)
      .then((got) => {
        if (!live) return;
        setList((l) => (l && l.tab === tab && l.rows.length > got.length ? { tab, rows: [...got, ...l.rows.filter((r) => !got.some((g) => g.id === r.id))].slice(0, ALL) } : { tab, rows: got }));
        if (got.length >= FIRST) readList(whole).then((all) => { if (live && all.length) setList({ tab, rows: all }); }).catch(() => { /* the newest 20 stay */ });
        // the other market's brief read ahead, quietly, so its tab opens at once
        const other = listPath(tab === "US" ? "IN" : "US", FIRST);
        if (tab !== "mine" && !seen.has(other)) readList(other).catch(() => { /* read again when opened */ });
      })
      .catch((e: ApiError) => { if (!live || had) return; if (e.status === 404) setList({ tab, rows: [] }); else setListError(e.message || "Something went wrong."); });
    return () => { live = false; };
  }, [tab, tries]);

  // this tab's brief: the one picked when it is this tab's, else its newest; never another tab's under this tab's name (R13-004)
  const shown = issueToShow(tab, rows, picked, true);
  const { issue, error } = useIssue(shown);
  const past = useMemo(() => pastBriefs(rows ?? [], view), [rows, view]);
  const row = rows?.find((r) => r.id === shown) ?? null, at = issue ?? row;
  const asList = view.as === "list" || (params.get("open") ?? "").split(",").includes("past-briefs");      // (an address from before opened the list as a row under the picture)

  const chips = filterChips([
    { label: "Kind", value: view.kind, fallback: "all", options: KINDS, onRemove: () => set({ kind: "all" }) },
    { label: "Past briefs", value: view.span, fallback: "all", options: SPANS, onRemove: () => set({ span: "all" }) },
    { label: "Sections", value: sections.join(","), fallback: "", options: [{ value: sections.join(","), label: sections.map((x) => SECTIONS[kind].find((o) => o.value === x)?.label).join(", ") }], onRemove: () => set({ sections: "" }) },
    { label: "Find", value: view.find, fallback: "", options: [{ value: view.find, label: view.find }], onRemove: () => set({ find: "" }) },
  ]);
  const when = issue ? stampOf(issue) : null;
  const days = rows?.length ? [...rows].map((r) => r.day).sort() : null;

  return (
    <div className="k-page news-page" ref={top}>
      <CalmHead label="Today's brief" title={at ? briefTitle(at) : "Today's brief"} infoLabel="What a brief is"
        info={<>A short brief after each market close, for India, the US and the companies you follow. The email has the same parts, in the same order, with the same figures.</>}
        lede={tab === "mine" ? "After each market close: what changed for the companies you hold or watch, and what is next for them." : "After each market close: what moved, why the papers say it did, and what is next."}>
        <Seg label="Which brief" value={tab} onChange={choose} options={TABS.map(([t, title, short]) => ({ value: t, label: title, short }))} />
        <PdfButton id={issue?.id ?? null} />
        <Link className="btn quiet" to="/settings#newsletters"><Bell size={16} />Get it by email</Link>
      </CalmHead>

      {listError ? (
        <Card><ErrorState title="Couldn't load the news" action={{ label: "Try again", onClick: () => setTries((n) => n + 1) }}>{listError} Check your connection and try again; your newsletter settings are safe.</ErrorState></Card>
      ) : rows && !rows.length ? (
        // My stocks is about the stocks you hold or watch: with none, none ever comes, so it says what starts it (DP2-034)
        tab === "mine"
          ? <Card><EmptyState title="No My Stocks briefs yet" action={{ label: "Add to your watchlist", to: "/research" }}>This brief is about the stocks in your watchlist and My Holdings. Once either has a stock, one comes after each market close where something changed for them.</EmptyState></Card>
          : <Card><EmptyState title="No briefs yet" action={{ label: "Brief emails", to: "/settings#newsletters" }}>The first one arrives after the next market close. The headlines on each company's page are separate: they come in through the day.</EmptyState></Card>
      ) : (
        <>
          <FilterBar label="Which brief, and what of it" chips={chips} onReset={() => reset()}>
            <Pick label="Day" value={shown ?? ""} onChange={(v) => pick(v)} testId="news-day" options={rows?.length ? rows.map((r) => ({ value: r.id, label: briefDay(r) })) : [{ value: "", label: "…" }]} />
            <PickMany label="Sections" options={SECTIONS[kind]} on={sections} onChange={(on) => set({ sections: on.join(",") })} testId="news-sections" />
            <Pick label="Kind" value={view.kind} fallback="all" onChange={(v) => set({ kind: v })} options={KINDS} testId="news-kind" />
            <Pick label="Past briefs" value={view.span} fallback="all" onChange={(v) => set({ span: v })} options={SPANS} testId="news-span" custom={{ kind: "dates", min: days?.[0], max: days?.[days.length - 1] }} />
            <FindBox label="Find in past briefs" value={view.find} onChange={(v) => set({ find: v })} testId="news-find" aside />
          </FilterBar>
          {error ? <Card><ErrorState title="This issue couldn't be opened">{error}</ErrorState></Card>
            : !issue ? <Card className="brief-wait"><Skeleton label="Opening the brief" lines={6} page /></Card>
              : <IssueView issue={issue} only={sections} />}
          <Card label="Past briefs" className="brief-past">
            <CardHead title="Past briefs" actions={<><span className="k-note" role="status">{past.length === (rows?.length ?? 0) ? `${past.length || ""} kept${tab === "mine" ? "" : `, coloured by the ${tab === "US" ? "S&P 500" : "NIFTY 50"}`}`.trim() : `${past.length} of ${rows?.length ?? 0}`}</span>
              {asList && past.length > 0 && <CsvButton name="stratlab-briefs" label="Past briefs" columns={PAST} rows={past} text="CSV" />}
              <Seg label="Past briefs as" value={asList ? "list" : "calendar"} onChange={(v) => { set({ as: v }); if (v !== "list") setParams((p) => { const n = new URLSearchParams(p); if (n.get("open") === "past-briefs") n.delete("open"); return n; }, { replace: true, preventScrollReset: true }); }} options={[{ value: "calendar", label: "Calendar" }, { value: "list", label: "List" }]} /></>} />
            {!past.length ? <p className="k-muted">{rows ? "No brief kept has that. Clear a filter to see the others." : ""}</p>
              : asList ? <DataTable label="Past briefs" columns={PAST} rows={past} rowKey={(r) => r.id} />
                : <PastBriefs rows={rows!} past={past} tab={tab} shown={shown} today={dayIn(new Date(), marketTz(tab === "US" ? "US" : "IN")) ?? ""} holidays={shut.get(listPath(tab, 0).replace(/&limit=.*/, "")) ?? []} onPick={(id) => pick(id, true)} />}
          </Card>
          <Behind page="news" rows={tableRows(issue, sections)} />
          <p className="k-note">{when && <><span data-testid="news-stamp">Prices and numbers as of {when}</span>. </>}{NEWS_FOOTER}</p>
        </>
      )}
    </div>
  );
}

const PAST: Column<IssueRow>[] = [
  { key: "day", header: "Day", rowHeader: true, sortValue: (r) => r.day, csv: (r) => r.day, cell: (r) => <Link className="link" to={`/news?tab=${issueTab(r.id) ?? "IN"}&issue=${encodeURIComponent(r.id)}`}>{fmtDate(r.day)}</Link> },
  { key: "kind", header: "Kind", sortValue: (r) => (r.weekly ? "Weekly" : "Daily"), csv: (r) => (r.weekly ? "Weekly" : "Daily"), cell: (r) => (r.weekly ? "Weekly" : "Daily") },
  { key: "move", header: "Lead index", numeric: true, sortValue: (r) => r.move ?? null, csv: (r) => r.move ?? "", cell: (r) => (r.move == null ? "–" : <Signed value={r.move}>{pct(r.move, 2)}</Signed>) },
  { key: "subject", header: "Title", sortValue: (r) => r.subject, csv: (r) => r.subject, cell: (r) => r.subject },
  { key: "preview", header: "First lines", csv: (r) => r.preview ?? "", cell: (r) => r.preview || "–" },
];

/** The two long names, short for a tab. */
const tabName = (t: string) => (t.startsWith("Newly matched Stage 2") ? "New in Stage 2 and Supertrend" : t.startsWith("Newly in Stage 2") ? "New in Stage 2 only" : t === "Who moved the market most" ? "Who moved it" : undefined);
/** The brief's own tables, one a part, with what the picture draws beyond them (every industry, who moved the market). */
const plain = (c: BriefCell | undefined): string => (c == null ? "" : typeof c === "string" ? c : [c.t, c.sub && `(${c.sub})`, ...(c.lines ?? []).map((l) => l.t)].filter(Boolean).join(" "));
const rowId = (title: string) => `t-${title.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "").slice(0, 48)}`;
type Csv = { name: string; label: string; rows: BriefCell[][]; columns: Column<BriefCell[]>[] };
const csvOf = (issue: Issue, t: BriefTable): Csv => {
  const words = t.kind === "text", head = words ? [t.title] : t.head, rows: BriefCell[][] = words ? t.items.map((i) => [i]) : t.rows;
  // no `csv` of its own: the table's one rule writes the figures as numbers with the unit in the column's name ("▲ +0.39%" couldn't be added up)
  return { name: `stratlab-${issue.id}-${t.title}`.replace(/[^A-Za-z0-9-]+/g, "-").toLowerCase(), label: t.title, rows, columns: head.map((h, i) => ({ key: String(i), header: h, cell: (r: BriefCell[]) => plain(r[i]) })) };
};
/** A table whose every word is drawn above already is not a second list at the foot: its download stands on the part that draws it. */
const said = (issue: Issue, t: BriefTable) => { const b = beyondParts(t, issue.parts ?? []); return b.part && !b.rows && !b.cols.length ? b.part : null; };
const partCsvs = (issue: Issue): Partial<Record<string, ReactNode>> => Object.fromEntries((issue.tables ?? []).flatMap((t) => { const at = said(issue, t); return at ? [[at, <CsvButton key={t.title} {...csvOf(issue, t)} text="CSV" />]] : []; }));
const tableRows = (issue: Issue | null, only: string[]): BehindRow[] => (issue?.tables ?? []).filter((t) => { const at = said(issue!, t); return !at || (only.length > 0 && !only.includes(at)); }).map((t) => {
  const { rows, columns } = csvOf(issue!, t), head = columns.map((c) => String(c.header)), b = beyondParts(t, issue!.parts ?? []);
  return {
    id: rowId(t.title), name: t.title, tab: tabName(t.title), count: rows.length, what: b.part && b.rows ? `All of them, ${b.rows} more than above` : (b.part ? b.cols : head.slice(1)).join(", ").toLowerCase().replace("supertrend", "Supertrend") || undefined, body: () => <BriefTables tables={[t]} bare />,
    csv: csvOf(issue!, t),
  };
});

/** One issue as last read; another one's never stands under this one's day. */
function useIssue(id: string | null) {
  const [got, setGot] = useState<{ id: string; issue?: Issue; error?: string } | null>(null);
  useEffect(() => {
    if (!id) return;
    let live = true;
    api<Issue>(`/news/${encodeURIComponent(id)}`)
      .then((issue) => { if (live) setGot({ id, issue }); })
      .catch((e: ApiError) => { if (live) setGot({ id, error: e.status === 404 ? "This issue isn't available any more." : e.message || "Something went wrong." }); });
    return () => { live = false; };
  }, [id]);
  return got && got.id === id ? { issue: got.issue ?? null, error: got.error ?? null } : { issue: null, error: null };
}

/** The brief as a PDF (O6): made by the server when asked, the same tables as the page; whoever can read the brief can download it. */
function PdfButton({ id }: { id: string | null }) {
  const { fail } = useApp();
  const [getting, setGetting] = useState(false);
  const download = async () => {
    if (!id) return;
    setGetting(true);
    try {
      const r = await api<Response>(`/news/${encodeURIComponent(id)}/pdf`, { raw: true });
      save(await r.blob(), `stratlab-${id.replace(/[^A-Za-z0-9-]+/g, "-").replace(/^-|-$/g, "").toLowerCase()}.pdf`);
    } catch (e) { fail(e); } finally { setGetting(false); }
  };
  return <button type="button" className="btn quiet" onClick={() => void download()} disabled={getting || !id} data-testid="news-pdf" aria-label={getting ? "Making the PDF" : "Download PDF"}><Download size={16} />{getting ? "Making…" : "PDF"}</button>;
}

/** The close its numbers are of, or when it was made. */
const stampOf = (issue: Issue) => issueStamp({ ...issue, day: issue.close_day ?? issue.day, weekly: issue.close_day ? false : issue.weekly }, asOf(issue.at) ? asOf(issue.at, { tz: marketTz(issue.region) }) : null);

function IssueView({ issue, only }: { issue: Issue; only: string[] }) {
  // its title and its first line say each index's move, which the boxes under them say too: they stand only where the boxes don't
  const boxed = !!issue.parts?.some((p) => p.id === "indices"), more = summaryBeyond(issue.summary, issue.parts);
  const lead = <>
    <p className="brief-label">{issue.kind === "my_stocks" ? "My stocks" : `Market brief, ${issue.region === "US" ? "US" : "India"}`}{issue.weekly && <Badge>Weekly</Badge>}</p>
    {!boxed && <h2>{issue.subject}</h2>}
    {more && <p className="k-lede">{more}</p>}
    {issue.ai_summary && <p className="brief-words" data-testid="news-ai-summary">{issue.ai_summary}</p>}
  </>;
  return (
    <section className="brief news-issue" aria-label={issue.subject} data-testid="brief">
      {issue.parts?.length ? <BriefParts parts={issue.parts} only={only} near={issue.close_day ?? issue.day} csv={partCsvs(issue)} lead={lead} market={issue.kind === "market"} />
        : <div className="k-card brief-lead">{lead}{sectionsOf(issue)}</div>}
    </section>
  );
}

/** A brief no part could be made of: its sections as they were written. */
const sectionsOf = (issue: Issue): ReactNode => (issue.sections ?? []).filter((s) => s.items?.length).map((s, i) => (
  <section key={i} className="k-stack">
    <h2 className="k-sub">{s.title}</h2>
    <ul className="news-items">
      {s.items.map((it, j) => (
        <li key={j}><ItemText text={it.text} url={it.url} />
          {!!it.lines?.length && <ul className="news-lines">{it.lines.map((l, k) => <li key={k}><ItemText text={l.text} url={l.url} /></li>)}</ul>}</li>
      ))}
    </ul>
  </section>
));

/** A line of an issue: links into StratLab open in the app; anything else opens the source in a new tab. */
function ItemText({ text, url }: { text: string; url?: string | null }) {
  const href = safeHref(url);
  if (!href) return <>{text}</>;
  // safeHref gives an absolute address: a page of this app is told by its host (this site's, with or without www.) and
  // its path, then opened in the app (review 5c: the old test read the whole address and never matched)
  const inApp = inAppPath(href, window.location);
  if (inApp) return <Link className="link" to={inApp}>{text}</Link>;
  return <>{text} <a className="link" href={href} target="_blank" rel="noopener noreferrer">Source ↗</a></>;
}
