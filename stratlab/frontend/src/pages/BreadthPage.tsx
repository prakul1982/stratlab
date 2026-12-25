import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { useSearchParams } from "react-router-dom";
import { useApp } from "../lib/app";
import { useMarketRefresh } from "../lib/marketLive";
import {
  BROAD_GROUP, breadthApi, groupRegion, savedPick, breadthChipLabel, dailyTitle, breadthStart, count, liveReadLine, withLive, MOVES_TITLE, liveSeries, sectorColumnLabel, liveNoticeTone, liveTag, liveTitle, orderGroups, revisionLines, savePick, share, shortDay, spikeCap, thrustDays,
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
import { useTiles } from "../lib/tiles";
import { useViewState } from "../lib/viewState";
import { FilterBar, Lead, Pick } from "../components/viz";
import { BREADTH_ALLOWED, BREADTH_VIEW, BreadthCompanies, BreadthPicture, breadthLead } from "./BreadthPicture";
import "./breadth.css";
import {
  Badge, Card, CardHead, ChartFrame, ChipBar, CsvButton, DataTable, Delta, EmptyState, ErrorState, FoldCard, Notice, PageHeader, PlanNote, Seg, Skeleton, Stat, StatRow,
  type Column, usePhone,
} from "../components/kit";

/* Market breadth: how many stocks in a group take part in the market's moves. Today's numbers for everyone; the
 * history as small charts (one measure each, never two scales on one chart) on Basic and up. Facts only.
 * The page asks for the whole stored history once per group and cuts it by the period chosen, so the period buttons
 * answer at once and a period the stored days can't tell apart from "All" isn't offered. */

const A = "var(--bx-a)", B = "var(--bx-b)";
const fmt1 = (v: number) => minus(v.toLocaleString("en-IN", { maximumFractionDigits: 1 }));
const fmtPct = (v: number) => minus(`${v.toFixed(1)}%`);
const fmtInt = (v: number) => minus(Math.round(v).toLocaleString("en-IN"));
const PERIOD_UNITS = [
  { value: "days", label: "day", plural: "days" }, { value: "weeks", label: "week", plural: "weeks" },
  { value: "months", label: "month", plural: "months" }, { value: "years", label: "year", plural: "years" },
];

export function BreadthPage() {
  const { fail } = useApp();
  // the group or market the address names (the Invest home's card, review 5c), else the reader's market opens on its
  // own group (R6O-007: an India reader landed on the S&P 500)
  const [params, setParams] = useSearchParams();
  const [first] = useState(() => breadthStart(params, homeRegion()));
  const [group, setGroup] = useState<GroupId>(first.group);
  const [period, setPeriod] = useState<string>(first.range);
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
  const isPreset = /^(1w|1m|3m|6m|ytd|1y|2y|3y|5y)$/.test(period);
  const chosen = !isPeriod(period) || (isPreset && !presets.some((p) => p.value === period)) ? "all" : period;     // a preset the days can't tell from All isn't kept
  const from = all ? firstInPeriod(all.days, chosen) : 0;
  const shown = useMemo(() => (all ? cutSeries(all, from) : null), [all, from]);
  const days = periodDays(chosen, lastDay);
  const coversAll = !!all && days != null && days >= span;
  const pick = (p: string) => { setPeriod(p); savePick(group, p); };
  const pickGroup = (g: GroupId) => {
    setGroup(g); savePick(g, period);
    // the group picked stays in the address, so Back to this page opens it again
    setParams((p) => { const n = new URLSearchParams(p); n.set("group", g); n.delete("region"); return n; }, { replace: true });
  };

  const help = data?.help ?? {};
  // Release 241: the picture over the page's own numbers; its choices are kept in the address and on this device
  const v = useViewState("breadth", BREADTH_VIEW, BREADTH_ALLOWED);
  const region = groupRegion(group), phone = usePhone();
  const tiles = useTiles(region, group);
  const drawn = useMemo(() => (data ? { ...data, history: shown } : null), [data, shown]);
  const groups = (["IN", "US"] as const).flatMap((r) => orderGroups((data?.groups ?? []).filter((x) => x.region === r), r).map((x) => ({ value: x.id, label: x.name, group: r === "IN" ? "India" : "United States" })));
  return (
    <div className="k-page breadth">
      <PageHeader eyebrow={eyebrowOf("/invest/breadth")} title="Market breadth" asOf={dateOnceIn(data ?? error, data?.today ? data.as_of : null)} asOfLabel={breadthChipLabel(data?.live)} asOfTz={marketTz(data?.group.region)}
        info={help.members} infoLabel="Which stocks are counted"
        lede="How many stocks in a group rose or fell, sit above their averages, or made new highs and lows, day by day, from daily closes. Every stock counts once: facts about what happened, not a forecast." />

      <Lead testId="bx-lead">{breadthLead(data)}</Lead>
      {/* one compact row, as the other pages' filter bars (MOOD-1, Release 241): the market, the group, and the range the day-by-day pictures and charts are drawn over */}
      <div className="breadth-bar">
        <FilterBar label="What to show" changed={v.changed} onReset={() => v.reset()}>
          <Seg label="Market" value={region} onChange={(r) => { if (r !== region) pickGroup(savedPick(r as "IN" | "US").group); }} options={[{ value: "IN", label: "India" }, { value: "US", label: "US" }]} />
          <Pick label="Group of stocks" value={group} options={groups.length ? groups : [{ value: group, label: "Loading…" }]} onChange={(g) => pickGroup(g as GroupId)} />
          {data && !data.locked && all && (
            // named for what it moves: the pictures by day and the history charts, not the live card (R63-008)
            <ChipBar label="History charts' range" options={presets} value={chosen} onChange={pick} custom={{ storageKey: "stratlab.breadth.periods", units: PERIOD_UNITS, defaultUnit: "months" }} />
          )}
        </FilterBar>
      </div>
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
                {data.live && <LiveCard live={data.live} group={data.group} today={data.today} lastLevel={data.history?.index?.filter((v): v is number => v != null).slice(-1)[0] ?? null} help={help} />}
                <Headline t={data.today} h={data.history} group={data.group} help={help} live={data.live} pending={data.pending} revised={data.revised} locked={data.locked} />
                {data.locked ? (
                  <div data-testid="breadth-locked"><PlanNote>Today's numbers and today's charts are on every plan. The history charts, from 3 months back, and the sector table are on the {data.plan_needed} plan.</PlanNote></div>
                ) : shown && <Charts data={data} h={shown} help={help} />}
                {/* Release 241: the companies the dots are, folded on a phone as this page's other long tables are (LIVE10A-027) */}
                {tiles && tiles !== "error" && tiles.tiles.length > 0 && (phone
                  ? <FoldCard title="Every company" meta={`${tiles.tiles.length} companies`} testId="breadth-companies"><BreadthCompanies data={data} tiles={tiles} view={v.view} set={v.set} /></FoldCard>
                  : <Card testId="breadth-companies"><BreadthCompanies data={data} tiles={tiles} view={v.view} set={v.set} /></Card>)}
              </>
            )}
          </div>
        )}
    </div>
  );
}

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
 * live prices can't be read it says so in words and the last close below stands. */
function LiveCard({ live, group, today, lastLevel, help }: { live: LiveView; group: Group; today: Today | null; lastLevel: number | null; help: Record<string, string> }) {
  if ((live.state !== "live" && live.state !== "final") || !live.latest) {
    return (
      <Card label="Breadth today" testId="breadth-live-off">
        <CardHead title="Today, live" info={LIVE_INFO} infoLabel="About the live numbers" />
        <Notice tone={liveNoticeTone(live)} role="status">{live.message ?? "Live prices aren't available right now. The numbers below are the last close."}</Notice>
      </Card>
    );
  }
  const s = liveSeries(live);
  const l = live.latest;
  const tag = liveTag(live), read = liveReadLine(l);
  const several = s.times.length > 1;
  const at = (i: number) => `${group.name}, ${s.times[i]}`;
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
  return (
    <div className="k-page" data-testid="breadth-live">
      <Card label="Breadth today, live">
        {/* LIVE12A-011: "Download CSV" beside the Live tag in the card's head, as on the last-close card, never alone on a row under it */}
        <CardHead title={liveTitle(live)} info={LIVE_INFO} infoLabel="About the live numbers" actions={<span className="k-row" data-testid="breadth-live-tools">
          <span data-testid="breadth-live-tag"><Badge tone={tag.tone}>{tag.text}</Badge></span>
          {rows.length > 0 && <CsvButton name="breadth today" label={liveLabel} columns={cols} rows={rows} />}</span>} />
        {live.late && <Notice tone="warn" role="status">The newest live point is {live.age_minutes} minutes old. A point is added every {live.every_minutes} minutes while the market is open; the next one comes when live prices are read again.</Notice>}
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
      </Card>
      {several && (
        <div className="k-cols">
          <ChartFrame title="Rose and fell through the day" info="How many stocks are above and below the previous close at each point."
            table={{ label: "Rose and fell through the day", columns: [{ key: "t", header: "Time", rowHeader: true, cell: (i: number) => s.times[i] },
              { key: "a", header: "Rose", numeric: true, cell: (i: number) => count(s.adv[i]) }, { key: "d", header: "Fell", numeric: true, cell: (i: number) => count(s.dec[i]) }],
              rows: s.times.map((_, i) => s.times.length - 1 - i), rowKey: (i: number) => s.times[i] }}>
            <LineChart lines={[{ values: s.adv, color: A, label: "Rose", width: 2 }, { values: s.dec, color: B, label: "Fell", width: 2 }]} legend labels={s.times.map((_, i) => at(i))}
              axisLabels={s.times} ranges={false} table={false} height={200} format={fmtInt} ariaLabel={`Stocks that rose and fell today, ${s.times[0]} to ${s.times[s.times.length - 1]}`} />
          </ChartFrame>
          <ChartFrame title="Above their averages today" info="The share of stocks above their 20-, 50- and 200-day averages at each point, with the live price as the latest close."
            table={{ label: "Above their averages today", columns: [{ key: "t", header: "Time", rowHeader: true, cell: (i: number) => s.times[i] },
              { key: "p20", header: "20-day", numeric: true, cell: (i: number) => share(s.pct20[i]) }, { key: "p50", header: "50-day", numeric: true, cell: (i: number) => share(s.pct50[i]) },
              { key: "p200", header: "200-day", numeric: true, cell: (i: number) => share(s.pct200[i]) }],
              rows: s.times.map((_, i) => s.times.length - 1 - i), rowKey: (i: number) => s.times[i] }}>
            <LineChart lines={[{ values: s.pct20, color: "var(--ink-2)", label: "20-day", width: 2 }, { values: s.pct50, color: A, label: "50-day", width: 2 }, { values: s.pct200, color: B, label: "200-day", width: 2 }]} legend
              labels={s.times.map((_, i) => at(i))} axisLabels={s.times} ranges={false} table={false} height={200} format={fmtPct} axisFormat={(v) => `${Math.round(v)}%`}
              ariaLabel={`Share of stocks above their 20-, 50- and 200-day averages today, ${s.times[0]} to ${s.times[s.times.length - 1]}`} />
          </ChartFrame>
        </div>
      )}
    </div>
  );
}

function Headline({ t, h, group, help, live, pending, revised, locked }: { t: Today; h: History | null; group: Group; help: Record<string, string>; live?: unknown; pending?: Pending; revised?: Revision[]; locked: boolean }) {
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
  return (
    <Card label={`Breadth on ${shortDay(t.day)}`} testId="breadth-today">
      {/* LIVE9A-016: the alert on the share above the 50-day average sits in the card's head, not inside one row (it made that row taller) */}
      {/* LIVE11A-018/024: "Download CSV" beside "Alert me" in the card's head, never alone on a row of its own under it */}
      <CardHead title={latestDue(t.day, pending) ?? dailyTitle(shortDay(t.day), live)} actions={<span className="k-row" data-testid="breadth-today-tools">
        {!locked && <BreadthAlertButton group={group} />}
        {rows.length > 0 && <CsvButton name={`breadth ${t.day}`} label={`Breadth on ${shortDay(t.day)} against the day before`} columns={cols} rows={rows} />}</span>} />
      <DataTable stack label={`Breadth on ${shortDay(t.day)} against the day before`} columns={cols} rows={rows} rowKey={(r) => r.key} />
      <p className="k-note" data-testid="breadth-counted">{count(t.stocks.value)} stocks counted · {count(t.unch.value)} unchanged.</p>
      {/* DE-023: the correction is one short line with its details behind the (i), not a paragraph in the headline card */}
      {changed.length > 0 && <p className="k-note" data-testid="breadth-revised">{changed.length === 1 ? "An earlier day's count was revised" : `${changed.length} earlier counts were revised`}
        <Info label="About the revision">{changed.join(". ")}. A stock's price was corrected after the day was first counted.</Info></p>}
    </Card>
  );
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
  const phone = usePhone();
  return (
    <div data-testid="breadth-charts" className="k-page">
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
      {/* LIVE10A-027: on a phone the page ran to 17,313 px; the measures after the first four, the sectors and the last 20 days are each
          one row under a clear heading there, opened with a tap (the same charts and tables, nothing left out) */}
      <PhoneFold phone={phone} title="More breadth measures" meta="6 charts" testId="breadth-more">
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
      </PhoneFold>
      {data.sectors && data.sectors.rows.length > 0 && (phone
        ? <FoldCard title={SECTORS_FOLD} info={help.sectors} meta={`${data.sectors.rows.length} sectors`} testId="breadth-sectors-fold"><SectorHeat t={data.sectors} /></FoldCard>
        : <Card>
          <CardHead title={SECTORS_TITLE} info={help.sectors} />
          <SectorHeat t={data.sectors} />
        </Card>)}
      {phone
        ? <FoldCard title={RECENT_TITLE} info={RECENT_INFO} meta={`${Math.min(20, h.days.length)} days`} testId="breadth-recent-fold"><Recent h={h} /></FoldCard>
        : <Card>
          <CardHead title={RECENT_TITLE} info={RECENT_INFO} />
          <Recent h={h} />
        </Card>}
    </div>
  );
}

const SECTORS_TITLE = "Sectors: share above the 50-day average";
const SECTORS_FOLD = "Sectors above the 50-day average";       // a phone's fold title is one line (it doesn't wrap: ui-lint R10/R26 at 390)
const RECENT_TITLE = "The last 20 trading days";
const RECENT_INFO = "The counts behind the charts, newest first.";

/** On a phone, `children` under one tap-to-open row; elsewhere as they are. */
function PhoneFold({ phone, title, meta, testId, children }: { phone: boolean; title: string; meta: ReactNode; testId: string; children: ReactNode }) {
  return phone ? <FoldCard title={title} meta={meta} testId={testId}>{children}</FoldCard> : <>{children}</>;
}

function SectorHeat({ t }: { t: SectorTable }) {
  return (
    <div className="k-stack">
      <DataTable csv="breadth sectors above 50-day average" stack label="Share of each sector's stocks above their 50-day average" rows={t.rows} rowKey={(r) => r.sector}
        columns={[{ key: "s", header: "Sector", rowHeader: true, cell: (r) => <span className="hyphens">{softHyphens(r.sector)}</span> /* "Telecommunica-tion", not "Telecommunicatio / n" on a phone (R54-012, R55-001) */ }, { key: "n", header: "Stocks", numeric: true, cell: (r) => r.stocks },
          ...t.columns.map((c, i) => ({ key: c.label, header: <span title={c.day}>{sectorColumnLabel(c, shortDay)}</span>, cardLabel: sectorColumnLabel(c, shortDay), numeric: true,
            cell: (r: SectorTable["rows"][number]) => {
              const v = r.values[i];
              return <span className={`inv-heat-cell heat${v == null ? 0 : Math.min(9, Math.floor(v / 10))}`} title={`${r.sector}, ${c.label.toLowerCase()} (${c.day}): ${share(v)}`}>{share(v)}</span>;
            } }))]} />
      <div className="k-row k-small k-muted" aria-hidden="true">
        <span>0%</span><span className="inv-scale" /><span>100%</span>
        <span className="k-note">Darker: more of the sector's stocks above their 50-day average.</span>
      </div>
      {t.small && t.small.length > 0 && <p className="k-note" data-testid="breadth-small-sectors">Not shown, with fewer than {t.min_stocks ?? 5} stocks to count: {t.small.map((x) => `${x.sector} (${x.stocks})`).join(", ")}.</p>}
    </div>
  );
}

function Recent({ h }: { h: History }) {
  const n = h.days.length;
  const idx = Array.from({ length: Math.min(20, n) }, (_, k) => n - 1 - k);
  const num = (key: string, header: string, get: (i: number) => string): Column<number> => ({ key, header, numeric: true, cell: get });
  return (
    <DataTable csv="breadth last 20 trading days" stack label="The last 20 trading days" rows={idx} rowKey={(i) => h.days[i]} empty="No days to show."
      columns={[{ key: "d", header: "Day", rowHeader: true, cell: (i) => shortDay(h.days[i]) },
        num("adv", "Rose", (i) => count(h.adv[i])), num("dec", "Fell", (i) => count(h.dec[i])),
        num("p50", "Above 50-day", (i) => share(h.pct50[i])), num("p200", "Above 200-day", (i) => share(h.pct200[i])),
        num("hi", "Highs", (i) => count(h.highs[i])), num("lo", "Lows", (i) => count(h.lows[i])),
        num("u4", "Up 4%", (i) => count(h.up4[i])), num("d4", "Down 4%", (i) => count(h.down4[i])),
        num("mc", "McClellan", (i) => fmt1(h.mcclellan[i])), num("tr", "TRIN", (i) => (h.trin[i] == null ? "–" : h.trin[i]!.toFixed(2)))]} />
  );
}
