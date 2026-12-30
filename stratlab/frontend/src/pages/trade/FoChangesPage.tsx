import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../../lib/api";
import { useApp } from "../../lib/app";
import { asOf, safeHref, dateOnceIn } from "../../lib/format";
import { loadFoChanges, type FoEvent, type FoKind, type FoView } from "../../lib/foChanges";
import { awayWords, circularsOf, dateLanes, didWhat, FO_ALLOWED, FO_FILTERS, FO_VIEW, foDays, foLine, GROUPS, inOrder, keptFo, KIND_NAME, KIND_PICKS, KIND_TONE, noticeNo, PERIODS, segmentOf, SEGMENTS, SIZED, SOURCES, sourcesOf, spanOfFo, symbolsOf, WHEN, type DateLane, type FoDay, type LaneMark } from "../../lib/foView";
import { useViewState } from "../../lib/viewState";
import { Info } from "../../components/ui";
import { AlertPop, Behind, CalmHead, ColumnPick, DateLanes, filterChips, FilterBar, FindBox, HowMade, Pick, PictureWait, shownColumns, ViewControls } from "../../components/viz";
import { Card, CheckField, CsvButton, DataTable, EmptyState, ErrorState, Seg, usePhone, type Column } from "../../components/kit";
import { Box, DateTile, Rows, type IconName, type Tint } from "../../components/kit/blocks";
import { OpenRow, PickBoxes } from "../../components/trade/PickBoxes";
import "./trade.css";
import "./fo.css";

/* /trade/fo-changes: the exchange's changes to its F&O contracts (stocks entering and leaving F&O with the last series they trade, lot-size
 * revisions, new names, expiry-day and session changes, and its other circulars): the kinds as boxes with how many there are, then the days
 * still ahead, each with its names and, opened, each change and the notice it rests on; the same as a picture of the dates and as a list
 * (the overhaul, 30 Dec). Free to view; an alert when a change touches your
 * watchlist or paper sessions is on Basic. Facts only. Built from the kit (components/kit). */

const longDay = (iso: string) => asOf(iso.slice(0, 10)) ?? iso;
const dayOnly = (iso: string) => longDay(iso).replace(/ \d{4}$/, "");
const weekday = (iso: string) => new Date(`${iso.slice(0, 10)}T00:00:00Z`).toLocaleDateString("en-GB", { weekday: "short", timeZone: "UTC" });
const EXTRA = ["about", "series", "last", "lot", "seg", "seen"];
const num = (v: number | null | undefined) => (v == null ? "–" : v.toLocaleString("en-IN"));
const was = (e: FoEvent) => (e.was_symbol ? e.was_symbol : num(e.was)), now = (e: FoEvent) => (e.was_symbol ? e.symbol : num(e.now));

const KIND_BOX: Record<FoKind, [string, IconName, Tint]> = { entry: ["Joining", "upload", "green"], exit: ["Leaving", "download", "red"], lot: ["Lot size", "layers", "blue"], rename: ["New name", "tag", "teal"], expiry: ["Expiry rule", "calendar", "purple"], circular: ["Notices", "news", "grey"] };
const KINDS = Object.keys(KIND_BOX) as FoKind[];
const VIEWS = [{ value: "", label: "By date" }, { value: "picture", label: "Picture" }, { value: "list", label: "List" }];
const fullDay = (iso: string) => new Date(`${iso.slice(0, 10)}T00:00:00Z`).toLocaleDateString("en-GB", { weekday: "long", timeZone: "UTC" });

/** One day: its date, a line for each kind of change with the names it touches, and, opened, every change of that day in a sentence with its notice. */
function Day({ d, today, open, onOpen, mine }: { d: FoDay; today: string; open: boolean; onOpen: () => void; mine: Set<string> }) {
  const away = awayWords(d.date, today);
  return (
    <OpenRow id={`fo-${d.date}`} testId="fo-day" open={open} onOpen={onOpen} lead={<DateTile date={d.date} tint={KIND_BOX[d.lines[0].kind][2]} year={d.date.slice(0, 4) !== today.slice(0, 4)} />} name={`${fullDay(d.date)}${away ? `, ${away}` : ""}`}
      detail={() => (
        <ul className="fo-says" aria-label={`Every change on ${longDay(d.date)}`}>
          {d.events.map((e) => <li key={e.id} data-kind={e.kind}><b>{symbolsOf(e).slice(0, 3).join(", ") || KIND_BOX[e.kind][0]}{symbolsOf(e).length > 3 ? ` and ${symbolsOf(e).length - 3} more` : ""}</b><span>{e.text}{symbolsOf(e).some((s) => mine.has(s)) && <em>Your watchlist or sessions</em>}</span><Notices e={e} /></li>)}
        </ul>)}>
      <span className="fo-lines">
        {d.lines.map((l) => (
          <span key={l.kind} className="fo-line" data-kind={l.kind}>
            <span className="fo-kind"><i data-tone={KIND_TONE[l.kind]} aria-hidden="true" />{didWhat(l.kind, l.kind === "circular" || l.kind === "expiry" ? l.events.length : Math.max(l.chips.length, 1))}</span>
            {l.chips.length > 0 && <span className="fo-chips">{l.chips.map((c) => { const says = <>{c.name}{c.was && <> <span>{c.was}</span>{c.now ? <> to <b>{c.now}</b></> : null}</>}</>; return c.index ? <span key={c.id} className="fo-chip">{says}</span> : <Link key={c.id} className="fo-chip" to={`/research/IN/${encodeURIComponent(c.name)}`}>{says}</Link>; })}</span>}
          </span>))}
      </span>
    </OpenRow>);
}

function Notices({ e, full }: { e: FoEvent; full?: boolean }) {
  return (
    <ul className="fo-sources" aria-label="Sources">
      {sourcesOf(e).map((s, i) => { const text = full ? <>{s.no ? `Circular ${noticeNo(s.no)}: ` : ""}{s.subject}</> : s.no ? noticeNo(s.no) : circularsOf(e).length ? "Circular" : "Contract file"; return (
        <li key={`${s.no}${i}`}>{safeHref(s.url) ? <a className="link" href={safeHref(s.url)} target="_blank" rel="noopener noreferrer" aria-label={full || !s.no ? undefined : `Circular ${noticeNo(s.no)}: ${s.subject}`} title={full ? undefined : s.subject}>{text}</a> : text}{full && s.date ? `, ${longDay(s.date)}` : ""}</li>); })}
    </ul>);
}

export function FoChangesPage() {
  const { fail } = useApp(), phone = usePhone();
  const { view: f, set, reset } = useViewState("fo-changes", FO_VIEW, FO_ALLOWED, ["q"]);
  const [v, setV] = useState<FoView | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [again, setAgain] = useState(0);
  const [day, setDay] = useState("");

  useEffect(() => {
    setError(null);
    loadFoChanges(true).then((x) => (x ? setV(x) : setError("The F&O contract changes couldn't be read. Try again in a minute.")));
  }, [again]);

  const events = useMemo(() => v?.events ?? [], [v]), today = v?.today ?? "", mine = useMemo(() => new Set(v?.mine ?? []), [v]);
  const rows = useMemo(() => (v ? inOrder(keptFo(events, f, today, mine), today) : []), [v, events, f, today, mine]);
  // how many of each kind the other filters keep: what is still ahead by date, everything held in the picture and the list
  const others = useMemo(() => (v ? keptFo(events, { ...f, kind: "" }, today, mine).filter((e) => f.as || f.when || e.date >= today) : []), [v, events, f, today, mine]);
  const days = useMemo(() => foDays(rows, today, f.when), [rows, today, f.when]), gone = useMemo(() => rows.filter((e) => e.date < today), [rows, today]), shown = days.reduce((n, d) => n + d.events.length, 0);
  const span = useMemo(() => (v ? spanOfFo(rows, today, f.period) : { from: "", to: "" }), [v, rows, today, f.period]), lanes = useMemo(() => (v && rows.length ? dateLanes(rows, span, f.by, f.size) : []), [v, rows, span, f.by, f.size]);
  const ends = useMemo(() => events.map((e) => e.date).sort(), [events]), drawn = lanes.length && f.by !== "stock" ? lanes.reduce((n, l) => n + l.n, 0) : null;
  const stocks = useMemo(() => [{ value: "", label: "Any" }, ...(v?.mine.length || f.stock === "mine" ? [{ value: "mine", label: "My watchlist and sessions" }] : []), ...[...new Set(events.flatMap(symbolsOf))].sort().map((s) => ({ value: s, label: s, group: "One of them" }))], [events, v, f.stock]);

  const setAlert = async (on: boolean) => {
    if (!v) return;
    try {
      const a = await api<FoView["alerts"]>("/trade/fo-changes/alerts", { method: "PUT", body: { on } });
      setV({ ...v, alerts: a });
    } catch (e) { fail(e); }
  };
  const a = v?.alerts;
  const off = (k: (typeof FO_FILTERS)[number]) => () => set({ [k]: "" }), clear = () => reset([...FO_FILTERS]);
  const chips = filterChips([{ label: "Kind", value: f.kind, options: KIND_PICKS, onRemove: off("kind") }, { label: "When", value: f.when, options: WHEN, onRemove: off("when") }, { label: "Stock", value: f.stock, options: stocks, onRemove: off("stock") },
    { label: "Index or stock", value: f.seg, options: SEGMENTS, onRemove: off("seg") }, { label: "Source", value: f.src, options: SOURCES, onRemove: off("src") }, { label: "Find", value: f.q, onRemove: off("q") }]);
  /** a circle pressed: its changes in the list below */
  const showThem = (m: LaneMark, l: DateLane) => {
    set({ as: "list", when: `c:${m.day}..${m.day}`, ...(!f.by ? { kind: l.id } : f.by === "stock" && l.id !== "*" ? { stock: l.id } : f.by === "seg" ? { seg: l.id } : {}) });
    document.getElementById("fo-changes")?.scrollIntoView({ block: "start" });
  };

  const cols: Column<FoEvent>[] = [
    { key: "from", header: "From", rowHeader: true, sortValue: (e) => e.date, csv: (e) => e.date, cell: (e) => <><span className="fo-date">{weekday(e.date)} {e.date.slice(0, 4) === today.slice(0, 4) ? dayOnly(e.date) : longDay(e.date)}</span>{awayWords(e.date, today) && <span className="k-sub-line">{awayWords(e.date, today)}</span>}</> },
    { key: "kind", header: "Kind", brief: true, sortValue: (e) => KIND_NAME[e.kind], csv: (e) => KIND_NAME[e.kind], cell: (e) => <span className="fo-kind"><i data-tone={KIND_TONE[e.kind]} aria-hidden="true" />{KIND_NAME[e.kind]}</span> },
    { key: "stock", header: "Stock", wrap: true, sortValue: (e) => symbolsOf(e)[0] ?? null, csv: (e) => symbolsOf(e).join(" "), cell: (e) => { const syms = symbolsOf(e); return !syms.length ? "–" : <>
      {syms.map((s, i) => <span key={s}>{i ? ", " : ""}{segmentOf(e) === "index" ? <b>{s}</b> : <Link className="link" to={`/research/IN/${encodeURIComponent(s)}`}><b>{s}</b></Link>}</span>)}
      {syms.some((s) => mine.has(s)) && <span className="k-sub-line">Your watchlist or sessions</span>}</>; } },
    { key: "was", header: "Was", numeric: true, sortValue: (e) => e.was ?? null, csv: (e) => e.was_symbol ?? e.was ?? null, cell: was },
    { key: "now", header: "Now", numeric: true, sortValue: (e) => e.now ?? null, csv: (e) => (e.was_symbol ? e.symbol : e.now ?? null), cell: now },
    { key: "what", header: "What happens", wrap: true, sortable: false, csv: (e) => e.text, cell: (e) => <span className="fo-what">{e.source === "circular" && e.subject ? e.subject : e.text}</span> },
    { key: "notice", header: "Notice", sortable: false, csv: (e) => sourcesOf(e).map((s) => s.no || "Contract file").join(" "), cell: (e) => <Notices e={e} /> },
    { key: "about", header: "Notice in full", wrap: true, sortable: false, csv: (e) => sourcesOf(e).map((s) => `${s.subject}${s.date ? ` (${s.date})` : ""}`).join("; "), cell: (e) => <Notices e={e} full /> }, { key: "link", header: "Notice's address", csvOnly: true, cell: () => null, csv: (e) => sourcesOf(e).map((s) => safeHref(s.url) ?? "").filter(Boolean).join(" ") },
    { key: "series", header: "Series", sortValue: (e) => e.series ?? null, csv: (e) => e.series_label ?? null, cell: (e) => e.series_label ?? "–" },
    { key: "last", header: "Last day", info: "The day a leaving stock's last contract expires.", sortValue: (e) => e.expiry ?? null, csv: (e) => e.expiry ?? null, cell: (e) => (e.expiry ? longDay(e.expiry) : "–") },
    { key: "lot", header: "Change in the lot", numeric: true, sortValue: (e) => (e.was && e.now ? e.now / e.was : null), csv: (e) => (e.was && e.now ? Number(((e.now / e.was - 1) * 100).toFixed(1)) : null), csvHeader: "Change in the lot (%)", cell: (e) => (e.was && e.now ? `${e.now >= e.was ? "+" : "−"}${Math.abs((e.now / e.was - 1) * 100).toFixed(0)}%` : "–") },
    { key: "seg", header: "Index or stock", sortValue: segmentOf, csv: segmentOf, cell: (e) => ({ stock: "Stock", index: "Index", none: "–" }[segmentOf(e)]) },
    { key: "seen", header: "First read", info: "The day StratLab first read it in the exchange's files.", sortValue: (e) => e.seen ?? null, csv: (e) => e.seen ?? null, cell: (e) => (e.seen ? longDay(e.seen) : "–") },
  ];
  const failed = v?.sources.filter((s) => s.failed) ?? [];
  const tip = (m: LaneMark, l: DateLane, kept: boolean) => { const e = m.events[0]; return <>
    <b>{longDay(m.day)}{awayWords(m.day, today) ? `, ${awayWords(m.day, today)}` : ""}</b>
    <span>{m.events.length === 1 ? (e.source === "circular" && e.subject ? e.subject : e.text) : `${m.events.length} ${f.by ? "changes" : { entry: "stocks join", exit: "stocks leave", lot: "lot sizes change", rename: "new names", expiry: "rules change", circular: "notices" }[l.id as FoKind]}${m.names.length ? `: ${m.names.slice(0, 12).join(", ")}${m.names.length > 12 ? ` and ${m.names.length - 12} more` : ""}` : ""}`}</span>
    {kept && <button type="button" className="link" onClick={() => showThem(m, l)}>Show {m.events.length === 1 ? "it" : "them"} in the list</button>}</>; };
  return (
    <div className="k-page fo-page">
      <CalmHead eyebrow="Trade · F&O desk" title="F&O changes" asOf={dateOnceIn(v ?? error, v?.as_of)} asOfLabel="Checked"
        lede={<span data-testid="fo-line">{v?.events.length ? foLine(events, today, (d) => dayOnly(d).replace(/ /g, "\u00a0")) : "What the exchange changes in its F&O contracts, and from which day: shares that join and leave, new lot sizes, and rules."}</span>}
        info={v ? <span data-testid="fo-asof">{v.sources.map((s) => `${s.label} ${s.as_of ? `as of ${longDay(s.as_of)}` : "not read yet"}${s.failed ? " (couldn't be refreshed since)" : ""}`).join(" · ")}. {v.note}</span> : undefined}
        infoLabel="Where this comes from">
        <AlertPop text={a?.on ? "Messages on" : "Tell me about my stocks"} on={!!a?.on} label="Alert" testId="fo-alert">
          {!a ? <p className="k-note">Reading your settings.</p> : a.allowed ? (
            <CheckField checked={a.on} onChange={setAlert}
              label={<>Tell me when a change touches a stock on my watchlist or in a running paper session
                <Info>Checked twice a trading day, before the open and in the evening. Each change is sent once, by phone notification, Telegram or email, whichever you set up in Settings.</Info></>} />
          ) : (
            <p className="k-small">Alerts on these changes for your watchlist and paper sessions are on the {a.plan} plan. <Link className="link" to="/plans">See the {a.plan} plan</Link></p>
          )}
          {a?.allowed && a.on && !a.channels.length && <p className="k-note">Nowhere to send it yet: add a phone, Telegram or a confirmed email in <Link className="link" to="/settings#notifications">Settings</Link>.</p>}
          {!!v?.mine.length && <p className="k-note">Watching {v.mine.length} Indian symbol{v.mine.length === 1 ? "" : "s"} from your watchlist and paper sessions.</p>}
        </AlertPop>
      </CalmHead>
      {(!v || events.length > 0) && !error && <PickBoxes label="Kind" testId="fo-kind" value={f.kind} onChange={(x) => set({ kind: x === f.kind ? "" : x })} options={[{ value: "", name: "Every change", icon: "list", count: v ? others.length : "" },
        ...KINDS.filter((k) => k !== "rename" || k === f.kind || events.some((e) => e.kind === k)).map((k) => ({ value: k, name: KIND_BOX[k][0], icon: KIND_BOX[k][1], tint: KIND_BOX[k][2], count: v ? others.filter((e) => e.kind === k).length : "" }))]} />}
      <FilterBar onReset={clear} chips={chips}>
        <FindBox label="Find a stock or a notice" value={f.q} onChange={(q) => set({ q })} testId="fo-find" />
        <Pick label="When" value={f.when} fallback="" onChange={(x) => set({ when: x })} options={WHEN} custom={{ kind: "dates", min: ends[0], max: ends[ends.length - 1] }} testId="fo-when" />
        <Pick label="Stock" value={f.stock} fallback="" onChange={(x) => set({ stock: x })} options={stocks} testId="fo-stock" />
        <Pick label="Index or stock" value={f.seg} fallback="" onChange={(x) => set({ seg: x })} options={SEGMENTS} testId="fo-seg" />
        <Pick label="Source" value={f.src} fallback="" onChange={(x) => set({ src: x })} options={SOURCES} testId="fo-src" />
      </FilterBar>
      {error ? <ErrorState title="The changes couldn't be read" action={{ label: "Try again", onClick: () => setAgain((x) => x + 1) }}>{error}</ErrorState>
        : !v ? <Card className="viz-card"><div className="viz-part"><PictureWait high={phone ? 520 : 440} label="Reading the exchange's changes" /></div></Card> : <>
        {/* a source that couldn't be read is said on the page, not only under the (i) (DC-013, DC-021) */}
        {failed.length > 0 && (
          <p className="k-callout k-small" role="status" data-testid="fo-failed">
            {failed.map((s) => s.label).join(" and ")} couldn't be read at the last check, so changes
            {" "}published since {failed.map((s) => s.as_of ? longDay(s.as_of) : "then").join(" / ")} may be missing here.
          </p>
        )}
        {!events.length ? <Card><EmptyState title="No changes read yet">The exchange's contract file and circulars are read twice a trading day; changes show here once they are.</EmptyState></Card>
          : !rows.length ? <Card><EmptyState title="No changes match" action={{ label: "Clear filters", onClick: clear }}>{`${events.length} changes are held, from ${longDay(ends[0])} to ${longDay(ends[ends.length - 1])}.`}</EmptyState></Card> : <>
          <Box id="fo-changes" testId="fo-changes" title="What changes, and when" note={f.as || f.when ? `${rows.length} change${rows.length === 1 ? "" : "s"}` : `${shown} still ahead`}
            tools={<><Seg label="How the changes are shown" value={f.as} onChange={(x) => set({ as: x })} options={VIEWS} />{f.as === "list" && <ColumnPick all={cols} value={f.cols} extra={EXTRA} onChange={(x) => set({ cols: x })} />}<CsvButton name="fo changes" label="F&O changes" columns={cols} rows={rows} /></>}>
            {f.as === "picture" ? (
              <div className="fo-draw" data-testid="fo-picture">
                <ViewControls label="How the changes are drawn"><Pick label="Group by" value={f.by} fallback="" onChange={(x) => set({ by: x })} options={GROUPS} testId="fo-by" /><Pick label="Size by" value={f.size} fallback="" onChange={(x) => set({ size: x })} options={SIZED} testId="fo-size" />
                  <Pick label="Period" value={f.period} fallback="" onChange={(x) => set({ period: x })} options={PERIODS} custom={{ kind: "dates", min: ends[0], max: ends[ends.length - 1] }} testId="fo-period" /></ViewControls>
                {lanes.length ? <DateLanes lanes={lanes} span={span} today={today} label={`What changes, and when: ${rows.length} changes from ${longDay(span.from)} to ${longDay(span.to)}, a row for each ${f.by === "stock" ? "stock" : "kind"}. The list has the same changes.`} noun="changes" tip={tip} testId="fo-lanes" /> : <p className="k-note fo-none">None of these changes is in the days drawn. Pick a longer period.</p>}
                <p className="k-note">{[f.size === "lot" ? "A bigger circle is a bigger change in the lot." : f.size === "same" ? "" : "A bigger circle touches more shares; a number is how many.", drawn != null && drawn < rows.length ? `${rows.length - drawn} outside these days ${rows.length - drawn === 1 ? "is" : "are"} in the list.` : ""].filter(Boolean).join(" ")}</p>
              </div>)
              : f.as === "list" ? (
                <section className="fo-list" aria-label="Every change"><DataTable stack compact label="F&O changes, what is still ahead first" columns={shownColumns(cols, f.cols, EXTRA)} rows={rows} rowKey={(e) => e.id} rowAttrs={(e): Record<string, string> => ({ "data-kind": e.kind, "data-symbol": e.symbol ?? "" })} />
                </section>)
              : <>
                {days.length ? <Rows label="Changes by the day they start" testId="fo-days">{days.map((d) => <Day key={d.date} d={d} today={today} mine={mine} open={day === d.date} onOpen={() => setDay(day === d.date ? "" : d.date)} />)}</Rows>
                  : <p className="k-note">{f.kind ? `No ${KIND_BOX[f.kind as FoKind][0].toLowerCase()} change` : "No change"} is still ahead.</p>}
                {!f.when && gone.length > 0 && <p className="k-note fo-gone">Already happened: {gone.length} change{gone.length === 1 ? "" : "s"} since {longDay(gone[gone.length - 1].date)}. <button type="button" className="link" onClick={() => set({ when: "past" })}>Show them</button></p>}
              </>}
          </Box>
          <Behind page="fo-changes" rows={[
            { id: "made", name: "How these changes are read", what: "the exchange's contract file and circulars", body: () => (
              <HowMade><p className="k-note">Stocks entering and leaving F&O, lot-size revisions, and changes to expiry days and sessions, each with the exchange's circular it rests on. Facts, not advice. {v.note}</p>
                <p className="k-note">{v.sources.map((s) => `${s.label}: ${s.as_of ? `read as of ${longDay(s.as_of)}` : "not read yet"}`).join(". ")}. Both are read twice a trading day, before the open and in the evening.</p></HowMade>) }]} />
        </>}
      </>}
    </div>
  );
}
