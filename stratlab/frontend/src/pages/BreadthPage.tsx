import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { useSearchParams } from "react-router-dom";
import { useApp } from "../lib/app";
import { useMarketRefresh } from "../lib/marketLive";
import {
  BROAD_GROUP, breadthApi, groupRegion, savedPick, breadthChipLabel, dailyTitle, breadthStart, count, liveReadLine, withLive, MOVES_TITLE, liveSeries, sectorColumnLabel, liveTag, liveTitle, orderGroups, revisionLines, savePick, share, shortDay, spikeCap, thrustDays,
  type BreadthView, type Group, type GroupId, type History, type LiveView, type Revision, type SectorTable, type Today,
} from "../lib/breadth";
import { cutSeries, firstInPeriod, isPeriod, offeredPresets, periodDays, spanDays } from "../lib/period";
import { eyebrowOf } from "../lib/eyebrow";
import { flatZero } from "../lib/chartFormat";
import { latestDue, marketTz, minus, softHyphens, type Pending, dateOnceIn } from "../lib/format";
import { homeRegion } from "../lib/homeMarket";
import { LineChart, PairBars } from "../components/Charts";
import { BreadthAlertButton } from "../components/BreadthAlert";
import { change as figChange, figure, liveRows, measureRows, partTone, type MeasureRow, type Part } from "../lib/breadthTable";
import { Info } from "../components/ui";
import { useViewState } from "../lib/viewState";
import { PERIOD_OPTIONS } from "../lib/periods";
import { useTilesOver } from "../lib/ownPeriod";
import { useEvenPairs } from "../lib/evenPairs";
import { Behind, BehindPart, CalmHead, filterChips, FilterBar, HowMade, Lead, Pick, parseCustom, spanName, SpanPick, type BehindRow } from "../components/viz";
import { BREADTH_ALLOWED, BREADTH_VIEW, BreadthPicture, breadthLead, useBreadthCompanies } from "./BreadthPicture";
import "./breadth.css";
import {
  Badge, Card, ChartFrame, DataTable, Delta, EmptyState, ErrorState, PlanNote, Seg, Skeleton, Stat, StatRow,
  type Column,
} from "../components/kit";
import { DEMERGER_LINE } from "../components/DemergerNote";

/* Market breadth: how many stocks in a group take part in the market's moves. Today's numbers for everyone; the
 * history as small charts (one measure each, never two scales on one chart) on Basic and up. Facts only.
 * The page asks for the whole stored history once per group and cuts it by the period chosen, so the period buttons
 * answer at once and a period the stored days can't tell apart from "All" isn't offered. */

const A = "var(--bx-a)", B = "var(--bx-b)";
const fmt1 = (v: number) => minus(v.toLocaleString("en-IN", { maximumFractionDigits: 1 }));
const fmtPct = (v: number) => minus(`${v.toFixed(1)}%`);
const fmtInt = (v: number) => minus(Math.round(v).toLocaleString("en-IN"));

export function BreadthPage() {
  useEvenPairs();
  const { fail } = useApp();
  // the group or market the address names (the Invest home's card, review 5c), else the reader's market opens on its
  // own group (R6O-007: an India reader landed on the S&P 500)
  const [params, setParams] = useSearchParams();
  const [first] = useState(() => breadthStart(params, homeRegion()));
  const [group, setGroup] = useState<GroupId>(first.group);
  const usual = first.range;
  const [data, setData] = useState<BreadthView | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [tries, setTries] = useState(0);
  const seq = useRef(0);

  useEffect(() => {
    const n = ++seq.current;
    setLoading(true);
    breadthApi.get(group, "all")
      .then((d) => {
        if (n !== seq.current) return;
        // a market's own group with no counts yet, not one the reader picked: its broad group, which has them
        if (!d.today && !first.picked && group === first.group && BROAD_GROUP[first.region] !== group) { setGroup(BROAD_GROUP[first.region]); return; }
        setData(d); setError(null);
      })
      .catch((e) => {
        if (n !== seq.current) return;
        if ((e as { status?: number }).status === 404 && group !== "nifty500") { setGroup("nifty500"); return; }   // a group no longer offered
        setData(null); setError((e as Error).message);     // not the last group's numbers under the new group's name
        fail(e);
      })
      .finally(() => { if (n === seq.current) setLoading(false); });
  }, [group, fail, tries]);

  // India's live counts (a round every quarter hour while it trades) again each minute, in place: the history and charts are not read
  // again, only the live card and the next count's note; a read that fails keeps what is shown (LIVE-1)
  useMarketRefresh(["IN"], () => {
    const g = group;
    breadthApi.live(g).then((x) => setData((cur) => {
      const next = withLive(cur, x, g);
      return next === "error" ? cur : next;
    })).catch(() => undefined);
  }, !!data?.today && data.group.region === "IN");

  // the days stored, the periods that tell apart, and the history cut to the one chosen
  const all = data?.history ?? null;
  const span = all ? spanDays(all.days) : 0;
  const lastDay = all?.days[all.days.length - 1];
  const presets = useMemo(() => offeredPresets(span, lastDay), [span, lastDay]);
  // Release 241: the picture's choices and the days its charts cover, kept in the address and on this device
  const v = useViewState("breadth", BREADTH_VIEW, BREADTH_ALLOWED);
  const typed = parseCustom(v.view.range)?.kind === "dates" ? v.view.range : null, period = isPeriod(v.view.range) ? v.view.range : usual;
  const isPreset = /^(1w|1m|3m|6m|ytd|1y|2y|3y|5y)$/.test(period);
  const chosen = typed ?? (!isPeriod(period) || (isPreset && !presets.some((p) => p.value === period)) ? "all" : period);     // a preset the days can't tell from All isn't kept
  const shown = useMemo(() => {
    if (!all) return null;
    const c = typed ? parseCustom(typed) : null;
    if (c?.kind !== "dates") return cutSeries(all, firstInPeriod(all.days, chosen));
    const from = all.days.findIndex((d) => d >= c.from), to = all.days.filter((d) => d <= c.to).length;       // both days typed are counted
    return from < 0 || to - from < 2 ? null : Object.fromEntries(Object.entries(all).map(([k, x]) => [k, x.slice(from, to)])) as History;
  }, [all, chosen, typed]);
  const days = typed ? null : periodDays(chosen, lastDay);
  const coversAll = !!all && days != null && days >= span;
  const pick = (p: string) => { if (isPeriod(p)) savePick(group, p); v.set({ range: p }); };
  const pickGroup = (g: GroupId) => {
    setGroup(g); savePick(g, isPeriod(period) ? period : usual);
    // the group picked stays in the address, so Back to this page opens it again
    setParams((p) => { const n = new URLSearchParams(p); n.set("group", g); n.delete("region"); return n; }, { replace: true });
  };

  const help = data?.help ?? {};
  const region = groupRegion(group);
  const { heat: tiles, why } = useTilesOver(region, group, v.view.p);
  const drawn = useMemo(() => (data ? { ...data, history: shown } : null), [data, shown]);
  const groups = (["IN", "US"] as const).flatMap((r) => orderGroups((data?.groups ?? []).filter((x) => x.region === r), r).map((x) => ({ value: x.id, label: x.name, group: r === "IN" ? "India" : "United States" })));
  const companies = useBreadthCompanies({ data, tiles, view: v.view, set: v.set });
  const chosenUsual = presets.some((p) => p.value === "1y") ? "1y" : "all";
  const chips = filterChips([!!all && !data?.locked && { label: "History charts' range", value: chosen === chosenUsual ? "" : chosen, options: [{ value: chosen, label: spanName(chosen) }], onRemove: () => pick(chosenUsual) }, { label: "Sectors", value: v.view.sec.split("|").filter(Boolean), onRemove: () => v.set({ sec: "" }) },
    { label: "Over", value: v.view.p, fallback: "1d", options: PERIOD_OPTIONS, onRemove: () => v.set({ p: "1d" }) }]);
  return (
    <div className="k-page breadth">
      <CalmHead eyebrow={eyebrowOf("/invest/breadth")} title="Market breadth" asOf={dateOnceIn(data ?? error, data?.today ? data.as_of : null)} asOfLabel={breadthChipLabel(data?.live)} asOfTz={marketTz(data?.group.region)}
        info={help.members} infoLabel="Which stocks are counted">
        <Seg label="Market" value={region} onChange={(r) => { if (r !== region) pickGroup(savedPick(r as "IN" | "US").group); }} options={[{ value: "IN", label: "India" }, { value: "US", label: "US" }]} />
        {/* the page's one alert, in the title's row (the calm rule; LIVE9A-016 had it in the table's head) */}
        {data?.today && !data.locked && <BreadthAlertButton group={data.group} />}
      </CalmHead>

      <Lead testId="bx-lead" ready={!loading}>{breadthLead(data)}</Lead>
      {data?.today && data.live && !isLive(data.live) && (
        <p className="k-note" role="status" data-testid="breadth-live-off">{data.live.message ?? "Live prices aren't available right now. The numbers below are the last close."}</p>)}
      {data?.today && data.live && isLive(data.live) && data.live.late && (
        <p className="k-note" role="status" data-testid="breadth-live-late">The newest live point is {data.live.age_minutes} minutes old. A point is added every {data.live.every_minutes} minutes while the market is open; the next one comes when live prices are read again.</p>)}
      {/* one compact row, as the other pages' filter bars (MOOD-1, Release 241): the group, and the range the day-by-day pictures and charts are drawn over */}
      <div className="breadth-bar">
        <FilterBar label="What to show" onReset={() => { savePick(group, chosenUsual); v.reset(["sec", "p", "range"]); }} chips={chips}>
          <Pick label="Group of stocks" value={group} options={groups.length ? groups : [{ value: group, label: "Loading…" }]} onChange={(g) => pickGroup(g as GroupId)} />
          {(data ? !data.locked && all : loading) && (
            // named for what it moves: the pictures by day and the history charts, not the live figures (R63-008)
            // (its place is held while the days are read, so the picture doesn't move down when it comes)
            <SpanPick label="History charts' range" times={all?.days ?? []} options={presets} value={all ? chosen : typed ?? period} fallback={all ? chosenUsual : undefined} onChange={pick} testId="bx-range" />
          )}
        </FilterBar>
      </div>
      {why && <p className="k-note" role="status">{why}</p>}
      {all && typed && !shown && <p className="k-note" role="status">Those two days hold fewer than two trading days, so there is nothing to draw between them.</p>}
      {coversAll && chosen !== "all" && <p className="k-note">Only {Math.round(span).toLocaleString("en-IN")} days of data so far, so this shows all of them.</p>}

      {(data?.today || (!data && loading)) && <BreadthPicture data={drawn} tiles={tiles} view={v.view} set={v.set} />}
      {!data && loading ? <Card><Skeleton label="Counting the market" lines={4} /></Card>
        : !data ? <ErrorState title="Market breadth couldn't be opened just now" action={{ label: "Try again", onClick: () => setTries((n) => n + 1) }}>{error ?? "Check your connection and try again."}</ErrorState>
        : (
          <div className="k-page" aria-busy={loading}>
            {!data.today ? (
              <Card testId="breadth-empty">
                <EmptyState title={`No counts for ${data.group.name} yet`}>Breadth is worked out after each market's close; the first run reads about two years of prices, so it takes a while. Check back after the next close.</EmptyState>
              </Card>
            ) : (
              <>
                {data.locked && <div data-testid="breadth-locked"><PlanNote>Today's numbers and today's charts are on every plan. The history charts, from 3 months back, and the sector table are on the {data.plan_needed} plan.</PlanNote></div>}
                {/* the calm rule: every table and chart the page has, a part each */}
                <Behind page="breadth" rows={[
                  ...(data.live && isLive(data.live) ? liveCharts({ live: data.live, group: data.group }) : []),
                  data.live && isLive(data.live) && liveRow({ live: data.live, group: data.group, today: data.today, lastLevel: data.history?.index?.filter((x): x is number => x != null).slice(-1)[0] ?? null, help }),
                  todayRow({ t: data.today, h: data.history, help, live: data.live, pending: data.pending, revised: data.revised }),
                  !data.locked && shown && { id: "charts", testId: "breadth-charts", name: "Charts over time", count: 10, icon: "pulse", tint: "orange", what: "advance and decline, averages, highs and lows, McClellan, thrust and TRIN, each with its table", body: () => <Charts data={data} h={shown} help={help} /> },
                  !data.locked && shown && data.sectors && data.sectors.rows.length > 0 && { id: "sectors", tab: "Sectors", testId: "breadth-sectors", name: "Sectors: share above the 50-day average", count: data.sectors.rows.length, what: "now and in the weeks before",
                    csv: { name: "breadth sectors above 50-day average", label: SECTORS_LABEL, columns: sectorCols(data.sectors), rows: data.sectors.rows }, body: () => <SectorHeat t={data.sectors!} info={help.sectors} /> },
                  !data.locked && shown && { id: "recent", testId: "breadth-recent", name: RECENT_TITLE, count: Math.min(20, shown.days.length), what: "the counts behind the charts, newest first",
                    csv: { name: "breadth last 20 trading days", label: RECENT_TITLE, columns: recentCols(shown), rows: recentRows(shown) },
                    body: () => <BehindPart label={RECENT_TITLE}><DataTable stack label={RECENT_TITLE} rows={recentRows(shown)} rowKey={(i) => shown.days[i]} empty="No days to show." columns={recentCols(shown)} /></BehindPart> },
                  companies,
                  { id: "made", name: "How these figures are made", what: "what is counted, when, and which stocks", body: () => (
                    <HowMade>
                      <p>How many stocks in a group rose or fell, sit above their averages, or made new highs and lows, day by day, from daily closes. Every stock counts once.</p>
                      {data.live && <p>{LIVE_INFO}</p>}
                      <p>{DEMERGER_LINE}</p>
                      {help.members && <p>{help.members}</p>}
                    </HowMade>) },
                ]} />
                <p className="k-note">Facts about what happened, not a forecast.</p>
              </>
            )}
          </div>
        )}
    </div>
  );
}

const isLive = (l: LiveView) => (l.state === "live" || l.state === "final") && !!l.latest;

/* ---------- today's numbers ---------- */
const LIVE_INFO = "Worked out every 15 minutes while the market is open, from live prices: each stock's price against the previous close "
  + "(rose, fell, unchanged), and against its 20-, 50- and 200-day averages with the live price counted as the latest close. "
  + "The numbers for the close, further down, are worked out after the market shuts and are not changed by these.";

/** A measure's name with its (i) and a line on what it means, as the breadth tables write it. */
function MeasureName({ r, help }: { r: MeasureRow; help: Record<string, string> }) {
  return (
    <>
      {/* LIVE9A-016: the (i) stays on the line of the label's last word (with the Markets panel docked it dropped onto a line of its own) */}
      {r.info && help[r.info] ? (() => { const cut = r.label.lastIndexOf(" "); return <b>{cut > 0 ? `${r.label.slice(0, cut)} ` : ""}<span className="k-keep">{r.label.slice(cut + 1)}<Info label={`About ${r.label.toLowerCase()}`}>{help[r.info!]}</Info></span></b>; })() : <b>{r.label}</b>}
      <span className="k-sub-line">{r.means}</span>
    </>
  );
}

/** One cell of a measure row: its parts side by side ("254 / 244"), a pair coloured the way the page always did (rose green, fell red). */
function Parts({ parts, of }: { parts: Part[]; of: (p: Part) => ReactNode }) {
  return <>{parts.map((p, i) => <span key={i}>{i > 0 && <span className="k-muted"> / </span>}{of(p)}</span>)}</>;
}
const figCell = (p: Part, v: number | null) => <span className={partTone(p, v)}>{figure(v, p.unit)}</span>;
/** The change of a row: its parts' changes with a ▲/▼ and a sign (never colour alone), green up and red down like every change pill (item 39). */
function Changes({ parts }: { parts: Part[] }) {
  if (parts.every((p) => p.change == null)) return <>–</>;
  // LIVE10A-024: a "down" part (fell, 52-week lows, down 4% or more) in the plain chip: its rise was green
  return <Parts parts={parts} of={(p) => (p.change == null ? "–" : <Delta badRise={p.tone === "down"} value={Number(p.change.toFixed(p.unit === "count" ? 0 : p.unit === "ratio" || p.unit === "level" ? 2 : 1))}>{figChange(p.change, p.unit)}</Delta>)} />;
}

/** While the market is open: the counts so far today against the last close, as one table, with the line through the day under it. When
 * live prices can't be read the page says so in words under its title and the last close stands. */
function liveRow({ live, group, today, lastLevel, help }: { live: LiveView; group: Group; today: Today | null; lastLevel: number | null; help: Record<string, string> }): BehindRow {
  const l = live.latest!, several = liveSeries(live).times.length > 1;
  const tag = liveTag(live), read = liveReadLine(l);
  const final = live.state === "final";
  const rows = today ? liveRows(l, today, group.index_name, lastLevel, final) : [];
  const liveLabel = final ? "Breadth on the day against the last close" : "Breadth so far today against the last close";
  const cols: Column<MeasureRow>[] = [
    { key: "m", header: "Measure", rowHeader: true, wrap: true, cell: (r) => <MeasureName r={r} help={help} /> },
    // after the bell the column is the day's count, never "Now" (LIVE7A-015)
    { key: "now", header: final ? (live.close ? "Close" : `At ${live.as_of}`) : "Now", numeric: true, cell: (r) => <Parts parts={r.parts} of={(p) => figCell(p, p.now)} /> },
    { key: "prev", header: today ? `Close, ${shortDay(today.day)}` : "Last close", numeric: true, cell: (r) => <Parts parts={r.parts} of={(p) => figCell(p, p.before)} /> },
    { key: "chg", header: "Change", numeric: true, cell: (r) => <Changes parts={r.parts} /> },
  ];
  return { id: "live", open: "wide", testId: "breadth-live", name: liveTitle(live), what: "the counts through the day against the last close", csv: { name: "breadth today", label: liveLabel, columns: cols, rows }, body: () => (
    <BehindPart titled label={liveLabel} tools={<span data-testid="breadth-live-tag"><Badge tone={tag.tone}>{tag.text}</Badge></span>}>
        {rows.length > 0
          ? <DataTable stack label={liveLabel} columns={cols} rows={rows} rowKey={(r) => r.key} />
          : <StatRow>
              <Stat label="Rose / fell" value={<><span className="k-up">{count(l.adv)}</span> <span className="k-muted">/</span> <span className="k-down">{count(l.dec)}</span></>} note={`${count(l.unch)} unchanged · against the previous close`} />
              <Stat label="Above 20-day average" value={share(l.pct20)} />
              <Stat label="Above 50-day average" value={share(l.pct50)} />
              <Stat label="Above 200-day average" value={share(l.pct200)} />
            </StatRow>}
        <p className="k-note">{count(l.unch)} unchanged against the previous close.</p>
        {read && <p className="k-note" data-testid="breadth-live-read">{read}.</p>}
        {!several && live.state !== "final" && <p className="k-note">A point is added every {live.every_minutes} minutes while the market is open, so the line through the day starts after the second.</p>}
    </BehindPart>
  ) };
}

/** The day so far as two charts, side by side over the counts: how many rose and fell, and the share above each average. None until a second point is in. */
function liveCharts({ live, group }: { live: LiveView; group: Group }): BehindRow[] {
  const s = liveSeries(live), at = (i: number) => `${group.name}, ${s.times[i]}`;
  if (s.times.length < 2) return [];
  return [
    { id: "live-rose", open: "main", testId: "breadth-live-rose", name: "Rose and fell through the day", body: () => (
      <BehindPart label="Rose and fell through the day">
          <ChartFrame title="Rose and fell through the day" info="How many stocks are above and below the previous close at each point."
            table={{ label: "Rose and fell through the day", columns: [{ key: "t", header: "Time", rowHeader: true, cell: (i: number) => s.times[i] },
              { key: "a", header: "Rose", numeric: true, cell: (i: number) => count(s.adv[i]) }, { key: "d", header: "Fell", numeric: true, cell: (i: number) => count(s.dec[i]) }],
              rows: s.times.map((_, i) => s.times.length - 1 - i), rowKey: (i: number) => s.times[i] }}>
            <LineChart lines={[{ values: s.adv, color: A, label: "Rose", width: 2 }, { values: s.dec, color: B, label: "Fell", width: 2 }]} legend labels={s.times.map((_, i) => at(i))}
              axisLabels={s.times} ranges={false} table={false} height={200} format={fmtInt} ariaLabel={`Stocks that rose and fell today, ${s.times[0]} to ${s.times[s.times.length - 1]}`} />
          </ChartFrame>
      </BehindPart>) },
    { id: "live-avg", open: "side", testId: "breadth-live-avg", name: "Above their averages today", body: () => (
      <BehindPart label="Above their averages today">
          <ChartFrame title="Above their averages today" info="The share of stocks above their 20-, 50- and 200-day averages at each point, with the live price as the latest close."
            table={{ label: "Above their averages today", columns: [{ key: "t", header: "Time", rowHeader: true, cell: (i: number) => s.times[i] },
              { key: "p20", header: "20-day", numeric: true, cell: (i: number) => share(s.pct20[i]) }, { key: "p50", header: "50-day", numeric: true, cell: (i: number) => share(s.pct50[i]) },
              { key: "p200", header: "200-day", numeric: true, cell: (i: number) => share(s.pct200[i]) }],
              rows: s.times.map((_, i) => s.times.length - 1 - i), rowKey: (i: number) => s.times[i] }}>
            <LineChart lines={[{ values: s.pct20, color: "var(--ink-2)", label: "20-day", width: 2 }, { values: s.pct50, color: A, label: "50-day", width: 2 }, { values: s.pct200, color: B, label: "200-day", width: 2 }]} legend
              labels={s.times.map((_, i) => at(i))} axisLabels={s.times} ranges={false} table={false} height={200} format={fmtPct} axisFormat={(v) => `${Math.round(v)}%`}
              ariaLabel={`Share of stocks above their 20-, 50- and 200-day averages today, ${s.times[0]} to ${s.times[s.times.length - 1]}`} />
          </ChartFrame>
      </BehindPart>) },
  ];
}

/** The last close's counts against the day before. */
function todayRow({ t, h, help, live, pending, revised }: { t: Today; h: History | null; help: Record<string, string>; live?: unknown; pending?: Pending; revised?: Revision[] }): BehindRow {
  const changed = revisionLines(revised, shortDay);
  const rows = measureRows(t, h);
  const cols: Column<MeasureRow>[] = [
    { key: "m", header: "Measure", rowHeader: true, wrap: true,
      cell: (r) => <MeasureName r={r} help={help} /> },
    { key: "now", header: shortDay(t.day), numeric: true, cell: (r) => <Parts parts={r.parts} of={(p) => figCell(p, p.now)} /> },
    { key: "prev", header: t.prev_day ? shortDay(t.prev_day) : "Day before", numeric: true, cell: (r) => <Parts parts={r.parts} of={(p) => figCell(p, p.before)} /> },
    { key: "chg", header: "Change", numeric: true, cell: (r) => <Changes parts={r.parts} /> },
    // the average of the last 20 days of the stored history, where there is one (the history is a Basic plan's)
    ...(h ? [{ key: "avg", header: "20-day average", numeric: true, cell: (r: MeasureRow) => <Parts parts={r.parts} of={(p) => (p.avg == null ? "–" : figure(p.avg, p.unit))} /> } as Column<MeasureRow>] : []),
  ];
  const label = `Breadth on ${shortDay(t.day)} against the day before`;
  return { id: "today", ...(live ? {} : { open: "wide" as const }), testId: "breadth-today", name: latestDue(t.day, pending) ?? dailyTitle(shortDay(t.day), live), count: rows.length, what: h ? "every measure, the day before, the change and the 20-day average" : "every measure, the day before and the change",
    csv: { name: `breadth ${t.day}`, label, columns: cols, rows }, body: () => (
    <BehindPart label={label}>
      <DataTable stack label={label} columns={cols} rows={rows} rowKey={(r) => r.key} />
      <p className="k-note" data-testid="breadth-counted">{count(t.stocks.value)} stocks counted · {count(t.unch.value)} unchanged.</p>
      {/* DE-023: the correction is one short line with its details behind the (i), not a paragraph in the headline card */}
      {changed.length > 0 && <p className="k-note" data-testid="breadth-revised">{changed.length === 1 ? "An earlier day's count was revised" : `${changed.length} earlier counts were revised`}
        <Info label="About the revision">{changed.join(". ")}. A stock's price was corrected after the day was first counted.</Info></p>}
    </BehindPart>
  ) };
}

/* ---------- the charts ---------- */
type Col = { header: string; get: (i: number) => string };

/** One chart in its card, with the same numbers as a table under its Table switch (newest day first). */
function Box({ title, info, h, cols, note, none, children }: { title: string; info?: string; h: History; cols: Col[]; note?: ReactNode; none?: boolean; children: ReactNode }) {
  const idx = Array.from({ length: h.days.length }, (_, k) => h.days.length - 1 - k);
  const columns: Column<number>[] = [{ key: "day", header: "Day", rowHeader: true, cell: (i) => shortDay(h.days[i]) },
    ...cols.map((c) => ({ key: c.header, header: c.header, numeric: true, cell: (i: number) => c.get(i) }))];
  return (
    <ChartFrame title={title} info={info} table={{ label: title, columns, rows: idx, rowKey: (i) => h.days[i], empty: "No days to show." }}
      footer={note || none ? <p className="k-note">{none && <b data-testid="breadth-none">None in this period. </b>}{note}</p> : undefined}>
      {children}
    </ChartFrame>
  );
}

function Charts({ data, h, help }: { data: BreadthView; h: History; help: Record<string, string> }) {
  const labels = h.days.map(shortDay);
  const since = data.since ? shortDay(data.since) : null;
  const hasIndex = h.index.some((v) => v != null);
  const last = h.days.length ? shortDay(h.days[h.days.length - 1]) : "";
  const thrusts = (data.thrusts ?? []).filter((d) => !h.days.length || d >= h.days[0]);
  const f = (v: number | null | undefined, fn: (x: number) => string) => (v == null ? "–" : fn(v));
  // one spike (TRIN near 10) flattened every other day: the rare days above the cap are drawn at the top edge (DE-022)
  const trinCap = spikeCap(h.trin);
  const trinOver = trinCap == null ? 0 : h.trin.filter((v) => v != null && v > trinCap).length;
  return (
    <div className="behind-part bx-charts" data-arrange="off">
      <div className="k-cols">
        <Box title="Advance/decline line" info={help.ad_line} h={h} cols={[{ header: "A/D line", get: (i) => fmtInt(h.ad_line[i]) }, { header: "Rose", get: (i) => count(h.adv[i]) }, { header: "Fell", get: (i) => count(h.dec[i]) }]}
          note={`Running total from ${since ?? "the first day"} · last ${last}`}>
          <LineChart lines={[{ values: h.ad_line, color: A, label: "A/D line", width: 2 }]} labels={labels} times={h.days} sync="breadth" ranges={false} table={false} height={200}
            format={fmtInt} ariaLabel={`Advance/decline line, ${labels[0]} to ${last}`} />
        </Box>
        <Box title="Share above averages" info={help.ma} h={h} cols={[{ header: "Above 50-day", get: (i) => share(h.pct50[i]) }, { header: "Above 200-day", get: (i) => share(h.pct200[i]) }]} note={`Last ${last}`}>
          <LineChart lines={[{ values: h.pct50, color: A, label: "Above 50-day", width: 2 }, { values: h.pct200, color: B, label: "Above 200-day", width: 2 }]} legend
            labels={labels} times={h.days} sync="breadth" ranges={false} table={false} height={200} format={fmtPct} axisFormat={(v) => `${Math.round(v)}%`} ariaLabel="Share of stocks above their 50- and 200-day averages" />
        </Box>
        <Box title={data.group.index_name} info={help.index} h={h} cols={[{ header: "Close", get: (i) => f(h.index[i], (v) => v.toLocaleString("en-IN", { maximumFractionDigits: 2 })) }]} note={`Closing level · last ${last}`}>
          {hasIndex ? <LineChart lines={[{ values: h.index, color: "var(--ink-2)", label: data.group.index_name, width: 2 }]} labels={labels} times={h.days} sync="breadth" ranges={false} table={false} height={200}
            format={(v) => minus(v.toLocaleString("en-IN", { maximumFractionDigits: 2 }))} axisFormat={fmtInt} ariaLabel={`${data.group.index_name} closing level`} />
            : <p className="k-small k-muted">The index's prices weren't available for these days.</p>}
        </Box>
        <Box title="New 52-week highs and lows" info={help.highs_lows} h={h} cols={[{ header: "New highs", get: (i) => count(h.highs[i]) }, { header: "New lows", get: (i) => count(h.lows[i]) }]} none={flatZero(h.highs, h.lows)} note={`Highs drawn up, lows down · last ${last}`}>
          <PairBars up={h.highs} down={h.lows} labels={labels} times={h.days} sync="breadth" ranges={false} table={false} upLabel="new highs" downLabel="new lows" upName="New highs" downName="New lows" upColor={A} downColor={B}
            format={fmtInt} ariaLabel="New 52-week highs (up) and lows (down) each day" />
        </Box>
      </div>
      <div className="k-cols">
        <Box title="McClellan oscillator" info={help.mcclellan} h={h} cols={[{ header: "Oscillator", get: (i) => fmt1(h.mcclellan[i]) }]} note={`Last ${last}`}>
          <LineChart lines={[{ values: h.mcclellan, color: A, label: "Oscillator", width: 2 }]} labels={labels} times={h.days} sync="breadth" ranges={false} table={false} height={200}
            baseline={0} format={fmt1} axisFormat={fmtInt} ariaLabel="McClellan oscillator" />
        </Box>
        <Box title="McClellan summation index" info={help.summation} h={h} cols={[{ header: "Summation", get: (i) => fmt1(h.summation[i]) }]}
          note={`Added up from ${since ?? "the first day"}, the first day stored for this group, so its level depends on that start: read its direction, not its level against another group's · last ${last}`}>
          <LineChart lines={[{ values: h.summation, color: A, label: "Summation", width: 2 }]} labels={labels} times={h.days} sync="breadth" ranges={false} table={false} height={200}
            baseline={0} format={fmt1} axisFormat={fmtInt} ariaLabel="McClellan summation index" />
        </Box>
        <Box title={MOVES_TITLE} info={help.moves} h={h} cols={[{ header: "Up 4%+", get: (i) => count(h.up4[i]) }, { header: "Down 4%+", get: (i) => count(h.down4[i]) }]} none={flatZero(h.up4, h.down4)} note={`Last ${last}`}>
          <PairBars up={h.up4} down={h.down4} labels={labels} times={h.days} sync="breadth" ranges={false} table={false} upLabel="up 4%+" downLabel="down 4%+" upName="Up 4% or more" downName="Down 4% or more" upColor={A} downColor={B}
            format={fmtInt} ariaLabel="Stocks up 4% or more (up) and down 4% or more (down) each day" />
        </Box>
        <Box title="Share in Stage 2" info={help.stage2} h={h} cols={[{ header: "In Stage 2", get: (i) => share(h.stage2[i]) }]} none={flatZero(h.stage2)} note={`Last ${last}`}>
          <LineChart lines={[{ values: h.stage2, color: A, label: "In Stage 2", width: 2 }]} labels={labels} times={h.days} sync="breadth" ranges={false} table={false} height={200}
            format={fmtPct} axisFormat={(v) => `${Math.round(v)}%`} ariaLabel="Share of stocks in Stage 2" />
        </Box>
        <Box title="Breadth thrust measure" info={help.thrust} h={h} cols={[{ header: "10-day average", get: (i) => fmtPct(h.thrust[i]) }]}
          note={<span data-testid="breadth-thrusts">{thrusts.length ? `A thrust happened on ${thrustDays(thrusts)}.` : "No thrust in these days."} Dashed lines at 40% and 61.5%.</span>}>
          <LineChart lines={[{ values: h.thrust, color: A, label: "10-day average", width: 2 }]} labels={labels} times={h.days} sync="breadth" ranges={false} table={false} height={200}
            levels={[{ v: 40, color: "var(--dash)", label: "40%" }, { v: 61.5, color: "var(--dash)", label: "61.5%" }]}
            format={fmtPct} axisFormat={(v) => `${Math.round(v)}%`} ariaLabel="Breadth thrust measure, with lines at 40% and 61.5%" />
        </Box>
        <Box title="TRIN" info={help.trin} h={h} cols={[{ header: "TRIN", get: (i) => f(h.trin[i], (v) => v.toFixed(2)) }]}
          note={`Dashed line at 1${trinCap != null ? ` · ${trinOver} day${trinOver === 1 ? "" : "s"} above ${trinCap} drawn at the top edge (the table and the tooltip give the value)` : ""} · last ${last}`}>
          <LineChart lines={[{ values: trinCap != null ? h.trin.map((v) => (v == null ? v : Math.min(v, trinCap))) : h.trin, color: A, label: "TRIN", width: 2 }]} labels={labels} times={h.days} sync="breadth" ranges={false} table={false} height={200} refs={[{ v: 1, dash: true }]}
            format={(v) => v.toFixed(2)} tipExtra={trinCap != null ? (i) => (h.trin[i] != null && h.trin[i]! > trinCap ? <span>Actual: {h.trin[i]!.toFixed(2)}</span> : null) : undefined}
            ariaLabel="TRIN each day, with a line at 1" />
        </Box>
      </div>
    </div>
  );
}

const SECTORS_LABEL = "Share of each sector's stocks above their 50-day average";
const RECENT_TITLE = "The last 20 trading days";

const sectorCols = (t: SectorTable): Column<SectorTable["rows"][number]>[] => [
  { key: "s", header: "Sector", rowHeader: true, cell: (r) => <span className="hyphens">{softHyphens(r.sector)}</span> /* "Telecommunica-tion", not "Telecommunicatio / n" on a phone (R54-012, R55-001) */, sortValue: (r) => r.sector, csv: (r) => r.sector },
  { key: "n", header: "Stocks", numeric: true, cell: (r) => r.stocks },
  ...t.columns.map((c, i): Column<SectorTable["rows"][number]> => ({ key: c.label, header: <span title={c.day}>{sectorColumnLabel(c, shortDay)}</span>, cardLabel: sectorColumnLabel(c, shortDay), numeric: true, sortValue: (r) => r.values[i],
    cell: (r) => {
      const v = r.values[i];
      return <span className={`inv-heat-cell heat${v == null ? 0 : Math.min(9, Math.floor(v / 10))}`} title={`${r.sector}, ${c.label.toLowerCase()} (${c.day}): ${share(v)}`}>{share(v)}</span>;
    } }))];

function SectorHeat({ t, info }: { t: SectorTable; info?: string }) {
  return (
    <BehindPart titled label={SECTORS_LABEL} info={info}>
      <DataTable stack label={SECTORS_LABEL} rows={t.rows} rowKey={(r) => r.sector} columns={sectorCols(t)} />
      <div className="k-row k-small k-muted" aria-hidden="true">
        <span>0%</span><span className="inv-scale" /><span>100%</span>
        <span className="k-note">Darker: more of the sector's stocks above their 50-day average.</span>
      </div>
      {t.small && t.small.length > 0 && <p className="k-note" data-testid="breadth-small-sectors">Not shown, with fewer than {t.min_stocks ?? 5} stocks to count: {t.small.map((x) => `${x.sector} (${x.stocks})`).join(", ")}.</p>}
    </BehindPart>
  );
}

const recentRows = (h: History) => Array.from({ length: Math.min(20, h.days.length) }, (_, k) => h.days.length - 1 - k);
function recentCols(h: History): Column<number>[] {
  const num = (key: string, header: string, get: (i: number) => string): Column<number> => ({ key, header, numeric: true, cell: get });
  return [{ key: "d", header: "Day", rowHeader: true, cell: (i) => shortDay(h.days[i]) },
    num("adv", "Rose", (i) => count(h.adv[i])), num("dec", "Fell", (i) => count(h.dec[i])),
    num("p50", "Above 50-day", (i) => share(h.pct50[i])), num("p200", "Above 200-day", (i) => share(h.pct200[i])),
    num("hi", "Highs", (i) => count(h.highs[i])), num("lo", "Lows", (i) => count(h.lows[i])),
    num("u4", "Up 4%", (i) => count(h.up4[i])), num("d4", "Down 4%", (i) => count(h.down4[i])),
    num("mc", "McClellan", (i) => fmt1(h.mcclellan[i])), num("tr", "TRIN", (i) => (h.trin[i] == null ? "–" : h.trin[i]!.toFixed(2)))];
}
