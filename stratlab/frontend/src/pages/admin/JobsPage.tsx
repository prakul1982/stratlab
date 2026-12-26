import { useEffect, useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { Info, Modal } from "../../components/ui";
import { api } from "../../lib/api";
import { useApp } from "../../lib/app";
import { IST, ago, dateOnly, fmtDateTime, fmtDate, plainDates } from "../../lib/format";
import { useViewState } from "../../lib/viewState";
import { Card, DataTable, FigureTable, Light, Skeleton, type Column } from "../../components/kit";
import { Behind, CalmHead, FilterBar, FindBox, Pick, ViewControls, filterChips, useSize } from "../../components/viz";
import { useAdmin, type JobRow } from "./AdminContext";
import { RefreshButton } from "./AdminMenu";
import { FixesTable, FIX_COLUMNS } from "./Fixes";
import { fixRows, plainError, runningFor } from "./attention";
import { KINDS, clock, dayCells, dayMarks, istAt, jobsLine, kindLabel, kindOf, lastDays, marketOf, nextToday, openHours, type KindId, type Mark, type Run, type Runs, type State } from "./jobsView";
import "./jobs.css";

const RANK: Record<State, number> = { bad: 0, warn: 1, ok: 2 };
type Outcome = { at: string; text: string };

/** One line on what a "Run now" answered: the jobs' own answers differ, so only the facts they share are told. */
function outcome(label: string, r: unknown): string {
  const o = (r && typeof r === "object" ? r : {}) as Record<string, unknown>;
  if (o.started === false) return `${label}: it is already running.`;
  if (o.started === true) return `${label}: started in the background. The last-run time updates when it finishes.`;
  if (typeof o.etfs === "number") return `${label}: read ${o.etfs} ETFs.`;
  const problems = Array.isArray(o.problems) ? o.problems.length : 0;
  return `${label}: done${problems ? `, with ${problems} problem${problems === 1 ? "" : "s"} (see the log)` : ""}.`;
}

const RUN_COLS: Column<{ job: string; at: string; state: State; error: string | null }>[] = [
  { key: "at", header: "When", cell: (r) => fmtDateTime(r.at, { tz: IST, zone: true }), sortValue: (r) => r.at },
  { key: "job", header: "Job", rowHeader: true, cell: (r) => r.job },
  { key: "state", header: "How it went", cell: (r) => <Light state={r.state} word={r.state === "ok" ? "Ran fine" : "Had trouble"} /> },
  { key: "err", header: "What went wrong", wrap: true, cell: (r) => (r.error ? plainDates(plainError(r.error).text) : "–") },
];

function JobLog({ job, mine, runs, buttons, onClose }: { job: JobRow; mine: Outcome[]; runs: Run[]; buttons: React.ReactNode; onClose: () => void }) {
  return (
    <Modal title={`${job.name}: log`} onClose={onClose}>
      <div className="k-stack">
        <FigureTable label={`${job.name}: when it runs`} header="Job" valueHeader="Value" noteHeader={null} rows={[
          { key: "last", label: "Last run", value: job.last_run ? `${ago(job.last_run)} (${dateOnly(job.last_run)})` : "Not yet" },
          { key: "next", label: "Next run", value: job.next ?? (job.schedule || "–") },
          ...(job.next && job.schedule ? [{ key: "sched", label: "Schedule", value: <span className="adm-break">{job.schedule}</span> }] : []),
          { key: "kind", label: "Kind", value: kindLabel(kindOf(job.id)) },
          { key: "status", label: "Status", value: <Light state={job.state} word={job.running ? runningFor(job) : undefined} /> },
        ]} />
        {job.run.length > 0 && <div className="k-row">{buttons}</div>}
        {job.error && <p className={`k-small ${job.state === "bad" ? "k-down" : ""}`} role="alert" title={plainError(job.error).full}>{job.state === "bad" ? "Last problem" : "To check"}: {plainError(job.error).text}</p>}
        {job.note && <p className="k-small k-muted">{job.note}</p>}
        <h3 className="adm-sub">What it reported</h3>
        {job.log.length ? <ul className="adm-log">{job.log.map((l, i) => <li key={i}>{plainDates(l)}</li>)}</ul> : <p className="k-small k-muted">Nothing besides the times above.</p>}
        {mine.length > 0 && <>
          <h3 className="adm-sub">Run from here, this visit</h3>
          <ul className="adm-log">{mine.map((m, i) => <li key={i}>{ago(m.at)}: {m.text}</li>)}</ul>
        </>}
        <h3 className="adm-sub">Its last runs</h3>
        {runs.length ? <ul className="adm-log">{runs.slice(-20).reverse().map((r, i) => <li key={i}>{fmtDateTime(r[0], { tz: IST, zone: true })}: {r[1] === "ok" ? "ran fine" : `had trouble${r[2] ? `, ${plainDates(plainError(r[2]).text)}` : ""}`}</li>)}</ul>
          : <p className="k-small k-muted">None written down yet. A run is written down at the next look, within ten minutes of it.</p>}
      </div>
    </Modal>
  );
}

const MARK_WORDS = { ok: "ran fine", warn: "had trouble", bad: "failed", next: "still to come", none: "planned, no run written down" };
const markWords = (m: Mark) => (m.to != null ? `${clock(m.from)} to ${m.to >= 1440 ? "midnight" : clock(m.to)}, ${MARK_WORDS[m.state]}` : `${clock(m.from)}, ${MARK_WORDS[m.state]}`);
const ROW = 26;

/** One job's strip: its day on the clock, or its last two weeks a square a day. */
function Strip({ w, marks, open, now, cells, say }: { w: number; marks: Mark[] | null; open: { from: number; to: number }[]; now: number | null; cells: ReturnType<typeof dayCells> | null; say: (words: string | null) => void }) {
  const x = (m: number) => (m / 1440) * w;
  if (cells) {
    const step = w / cells.length, size = Math.min(16, step - 3);
    return (
      <svg width={w} height={ROW} aria-hidden="true" onPointerLeave={() => say(null)}>
        {cells.map((c, i) => <rect key={c.day} className={`jobs-m ${c.state ?? "none"}`} x={i * step + (step - size) / 2} y={(ROW - size) / 2} width={size} height={size} rx="3"
          onPointerEnter={() => say(`${fmtDate(c.day)}: ${!c.runs ? "no run written down" : `${c.runs} run${c.runs === 1 ? "" : "s"} written down${c.bad ? `, ${c.bad} with trouble` : ", all fine"}`}`)} />)}
      </svg>);
  }
  const near = (px: number) => { const m = (px / w) * 1440; let best: Mark | null = null, d = 25; for (const k of marks ?? []) { const far = k.to != null && m >= k.from && m <= k.to ? 0 : Math.min(Math.abs(m - k.from), Math.abs(m - (k.to ?? k.from))); if (far < d) { d = far; best = k; } } return best; };
  return (
    <svg width={w} height={ROW} aria-hidden="true" onPointerLeave={() => say(null)} onPointerMove={(e) => { const k = near(e.clientX - e.currentTarget.getBoundingClientRect().left); say(k && markWords(k)); }}>
      <rect width={w} height={ROW} fill="transparent" />
      {open.map((o) => <rect key={o.from} className="jobs-open" x={x(o.from)} y="0" width={x(o.to - o.from)} height={ROW} />)}
      {[180, 360, 540, 720, 900, 1080, 1260].map((m) => <line key={m} className="jobs-grid" x1={x(m)} x2={x(m)} y1="0" y2={ROW} />)}
      {(marks ?? []).map((m, i) => <rect key={i} className={`jobs-m ${m.state}`} x={Math.min(w - 5, Math.max(0, x(m.from) - 2.5))} y={(ROW - 13) / 2} width={m.to != null ? Math.max(5, x(m.to - m.from)) : 5} height="13" rx="1.5" />)}
      {now != null && <line className="jobs-now" x1={x(now)} x2={x(now)} y1="0" y2={ROW} />}
    </svg>
  );
}

/** Admin → Data → Jobs: everything that runs by itself, a day of it on a clock (or two weeks a square a day), what is in trouble with its log and its button, and every
 * list closed under it. */
export function JobsPage() {
  const { fail, notify } = useApp();
  const { ov, jobs, reloadJobs } = useAdmin();
  const [params, setParams] = useSearchParams();
  const [busy, setBusy] = useState<string | null>(null);
  const [mine, setMine] = useState<Record<string, Outcome[]>>({});
  const [runs, setRuns] = useState<Runs | null>(null);
  const [q, setQ] = useState("");
  const [say, setSay] = useState<string | null>(null);
  const [now, setNow] = useState(() => Date.now());
  const [box, { w }] = useSize<HTMLDivElement>();
  const days = lastDays(now);
  const { view, set, reset } = useViewState("admin-jobs", { kind: "all", state: "all", market: "both", show: "today", sort: "kind" }, {
    kind: ["all", ...KINDS.map((k) => k.id)], state: ["all", "look", "ok", "running", "off"], market: ["both", "IN", "US"], show: ["today", "weeks", ...days], sort: ["kind", "next", "state", "name", "last"] });
  useEffect(() => { api<Runs>("/admin/jobs/runs").then(setRuns).catch(() => setRuns({ since: null, days: 14, runs: {} })); setNow(Date.now()); }, [jobs]);
  const running = !!jobs?.some((j) => j.running);
  useEffect(() => {
    if (!running) return;
    const t = window.setInterval(reloadJobs, 8000);
    return () => window.clearInterval(t);
  }, [running, reloadJobs]);

  const log = params.get("job"), open = jobs?.find((j) => j.id === log) ?? null;
  const show = (id: string | null) => setParams((p) => { const n = new URLSearchParams(p); if (id) n.set("job", id); else n.delete("job"); return n; }, { replace: true, preventScrollReset: true });

  const runJob = async (j: JobRow, label: string, path: string) => {
    setBusy(`${j.id}:${path}`);
    try {
      const r = await api<unknown>(path, { method: "POST" });
      const text = outcome(label === "Run now" || label === "Read now" ? j.name : `${j.name} (${label.replace(/^Run /, "")})`, r);
      setMine((m) => ({ ...m, [j.id]: [{ at: new Date().toISOString(), text }, ...(m[j.id] ?? [])].slice(0, 6) }));
      notify(text);
      await reloadJobs();
    } catch (e) { fail(e); } finally { setBusy(null); }
  };
  const buttons = (j: JobRow) => j.run.map((r) => (
    <button key={r.path} type="button" className="btn quiet sm" disabled={j.running || busy === `${j.id}:${r.path}`} onClick={() => runJob(j, r.label, r.path)}
      aria-label={`${r.label}: ${j.name}`}>{busy === `${j.id}:${r.path}` ? "Running…" : r.label}</button>));
  const logButton = (j: JobRow) => <button type="button" className="btn quiet sm" onClick={() => show(j.id)} aria-label={`Log of ${j.name}`}>Log</button>;

  const cols: Column<JobRow>[] = [
    // the actual next time first, the schedule sentence behind an (i): seven lines of clock times were not a "next run" (LIVE1C-014)
    { key: "job", header: "Job", rowHeader: true, wrap: true, cell: (j) => (
      <span className="k-stack"><b>{j.name}</b>
        <span className="k-note k-muted">{j.next ? <>Next run: {j.next}{j.schedule && <Info label={`Schedule of ${j.name}`}>{j.schedule}</Info>}</> : <>Next run: {j.schedule || "–"}</>}</span>
        {j.error && <span className={`k-note ${j.state === "bad" ? "k-down" : "k-muted"}`} title={plainError(j.error).full}>{plainDates(plainError(j.error).text)}</span>}</span>) },
    { key: "kind", header: "Kind", wrap: true, cell: (j) => kindLabel(kindOf(j.id)) },
    { key: "state", header: "Status", cardLabel: "", cell: (j) => <Light state={j.state} word={j.running ? runningFor(j) : undefined} /> },
    { key: "last", header: "Last finished run", sortValue: (j) => j.last_run ?? "", cell: (j) => (j.last_run ? ago(j.last_run) : <span className="k-muted">Not yet</span>) },
    { key: "do", header: <span className="sr-only">Run now and log</span>, action: true, cell: (j) => <span className="k-row">{buttons(j)}{logButton(j)}</span> },
  ];
  const csvCols: Column<JobRow>[] = [
    { key: "job", header: "Job", cell: (j) => j.name }, { key: "kind", header: "Kind", cell: (j) => kindLabel(kindOf(j.id)) }, { key: "state", header: "Status", cell: (j) => ({ ok: "OK", warn: "Check", bad: "Problem" })[j.state] },
    { key: "last", header: "Last finished run", cell: (j) => j.last_run ?? "" }, { key: "next", header: "Next run", cell: (j) => j.next ?? "" }, { key: "sched", header: "Schedule", cell: (j) => j.schedule },
    { key: "err", header: "Problem", cell: (j) => j.error ?? "" }, { key: "log", header: "What it reported", cell: (j) => j.log.join("; ") }];

  const fits = (j: JobRow) => (view.kind === "all" || kindOf(j.id) === view.kind)
    && (view.state === "all" || (view.state === "look" ? j.state !== "ok" : view.state === "running" ? !!j.running : view.state === "off" ? j.schedule === "Off" : j.state === "ok"))
    && (view.market === "both" || marketOf(j.id) === "both" || marketOf(j.id) === view.market) && j.name.toLowerCase().includes(q.trim().toLowerCase());
  const mineOf = (id: string) => runs?.runs[id] ?? [];
  const shown = useMemo(() => {
    const at = new Map(KINDS.flatMap((k) => k.jobs).map((id, i) => [id as string, i])), by = (jobs ?? []).filter(fits);
    const order: Record<string, (a: JobRow, b: JobRow) => number> = {
      kind: (a, b) => (at.get(a.id) ?? 999) - (at.get(b.id) ?? 999), next: (a, b) => nextToday(a, now) - nextToday(b, now), state: (a, b) => RANK[a.state] - RANK[b.state],
      name: (a, b) => a.name.localeCompare(b.name), last: (a, b) => (b.last_run ?? "").localeCompare(a.last_run ?? "") };
    return by.sort(order[view.sort]);
  }, [jobs, view, q, now]); // eslint-disable-line react-hooks/exhaustive-deps
  const weeks = view.show === "weeks", day = view.show === "today" || weeks ? days[0] : view.show, today = day === days[0] && !weeks;
  const open24 = today ? openHours(jobs ?? []) : [], nowMin = today ? istAt(now).min : null;
  const lines = shown.map((j, i) => ({ j, head: view.sort === "kind" && view.kind === "all" && (i === 0 || kindOf(shown[i - 1].id) !== kindOf(j.id)) ? kindLabel(kindOf(j.id)) : null,
    marks: weeks ? null : dayMarks(j, mineOf(j.id), day, now, runs?.since ?? null), cells: weeks ? dayCells(mineOf(j.id), days) : null }));
  const trouble = shown.filter((j) => j.state !== "ok").sort((a, b) => RANK[a.state] - RANK[b.state]);
  const fixes = fixRows(ov?.server.autofix);
  const past = useMemo(() => (jobs ?? []).filter(fits).flatMap((j) => mineOf(j.id).map((r) => ({ job: j.name, at: r[0], state: r[1], error: r[2] ?? null }))).sort((a, b) => b.at.localeCompare(a.at)), [jobs, runs, view, q]); // eslint-disable-line react-hooks/exhaustive-deps
  const stateName: Record<string, string> = { all: "All", look: "Needs a look", ok: "Fine", running: "Running now", off: "Off" };
  const stateOpts = Object.entries(stateName).map(([value, label]) => ({ value, label })), kindOpts = [{ value: "all", label: "All" }, ...KINDS.map((k) => ({ value: k.id as string, label: k.label }))];
  const marketOpts = [{ value: "both", label: "Both" }, { value: "IN", label: "India" }, { value: "US", label: "US" }];
  const none = lines.some((l) => l.marks?.some((m) => m.state === "none"));
  const clear = () => { setQ(""); reset(["kind", "state", "market"]); };
  return (
    <>
      <CalmHead title="Jobs" lede={jobs ? jobsLine(jobs) : "Reading the jobs…"}><RefreshButton /></CalmHead>
      <FilterBar onReset={clear} count={jobs ? `${shown.length} of ${jobs.length} jobs` : undefined} chips={filterChips([
        { label: "Kind", value: view.kind, fallback: "all", options: kindOpts, onRemove: () => set({ kind: "all" }) }, { label: "State", value: view.state, fallback: "all", options: stateOpts, onRemove: () => set({ state: "all" }) },
        { label: "Market", value: view.market, fallback: "both", options: marketOpts, onRemove: () => set({ market: "both" }) }])}>
        <Pick label="Kind" value={view.kind} fallback="all" options={kindOpts} onChange={(kind) => set({ kind: kind as KindId })} />
        <Pick label="State" value={view.state} fallback="all" options={stateOpts} onChange={(state) => set({ state })} />
        <Pick label="Market" value={view.market} fallback="both" options={marketOpts} onChange={(market) => set({ market })} />
        <FindBox label="Find a job" value={q} onChange={setQ} />
      </FilterBar>
      <Card label="A day of jobs" className="jobs-card" testId="jobs-day">
        <div className="viz-headline"><h2>{weeks ? "Two weeks of jobs, a square a day" : `${today ? "A day of jobs" : fmtDate(day)}, India time`}</h2>
          <ViewControls>
            <Pick label="Show" value={view.show} fallback="today" options={[{ value: "today", label: "Today" }, ...days.slice(1).map((d, i) => ({ value: d, label: i === 0 ? "Yesterday" : fmtDate(d) })), { value: "weeks", label: "Two weeks" }]} onChange={(v) => set({ show: v })} />
            <Pick label="Sort" value={view.sort} fallback="kind" options={[{ value: "kind", label: "By kind" }, { value: "next", label: "Next to run" }, { value: "last", label: "Last run" }, { value: "state", label: "Trouble first" }, { value: "name", label: "By name" }]} onChange={(sort) => set({ sort })} />
          </ViewControls></div>
        {!jobs ? <Skeleton label="Loading the jobs" page /> : (
          <div className="jobs-scroll" role="group" aria-label="Each job's day" tabIndex={0}>
            <div className="jobs-axis" aria-hidden="true"><span /><div ref={box}>{w > 0 && (
              <svg width={w} height={20}>{weeks ? [...days].reverse().map((d, i) => (w > 480 || i % 3 === 1) && <text key={d} x={(i + .5) * (w / days.length)} y="14" textAnchor="middle">{Number(d.slice(8))}{(i === 0 || d.endsWith("-01")) && w > 480 ? ` ${fmtDate(d).split(" ")[1]}` : ""}</text>)
                : (w > 440 ? [0, 180, 360, 540, 720, 900, 1080, 1260, 1440] : [0, 360, 720, 1080]).map((m) => <text key={m} x={(m / 1440) * w} y="14" textAnchor={!m ? "start" : m === 1440 ? "end" : "middle"}>{m % 1440 === 0 ? (w > 440 ? "midnight" : "12 am") : m === 720 ? "noon" : `${(m / 60) % 12} ${m < 720 ? "am" : "pm"}`}</text>)}</svg>)}</div></div>
            <ul>{lines.map(({ j, head, marks, cells }) => (
              <li key={j.id}>
                {head && <h3>{head}</h3>}
                <div className="jobs-row"><button type="button" onClick={() => show(j.id)} title={j.name} aria-label={`${j.name}: ${j.state === "ok" ? "fine" : "needs a look"}. Open its log`}><i className={`jobs-dot ${j.running ? "running" : j.state}`} aria-hidden="true" /><span>{j.name}</span></button>
                  {w > 0 ? <Strip w={w} marks={marks} cells={cells} open={open24} now={nowMin} say={(t) => setSay(t && `${j.name}: ${t}`)} /> : <span />}</div>
              </li>))}</ul>
            {!lines.length && <p className="k-small k-muted">No job fits these choices.</p>}
          </div>)}
        <div className="jobs-foot"><ul className="jobs-legend" aria-label="What the marks mean">
          <li><i className="ok" />Ran fine</li><li><i className="warn" />Had trouble</li>{today && <li><i className="next" />Still to come</li>}{(none || weeks) && <li><i className="none" />{weeks ? "No run written down" : "Planned, no run written down"}</li>}</ul>
          <span role="status">{say ?? (weeks ? `Kept since ${runs?.since ? fmtDate(istAt(runs.since).day) : "today"}` : !today ? "" : open24.length ? "The shaded part is when a market is open" : "Both markets are shut today")}</span></div>
      </Card>
      {trouble.length > 0 && (
        <Card label="Jobs in trouble" className="adm-need-card" testId="jobs-trouble">
          <ul className="adm-need-list">{trouble.map((j, i) => (
            <li key={j.id}><i className={`jobs-dot ${j.state}`} aria-hidden="true" /><div><b>{j.name}</b><p title={j.error ? plainError(j.error).full : undefined}>{j.error ? plainDates(plainError(j.error).text) : j.last_run ? "It needs a look: open its log." : "It hasn't run yet since it was set up."}</p></div>
              <span className="k-row">{logButton(j)}{j.run[0] && <button type="button" className={`btn sm${i ? " outline" : ""}`} disabled={j.running || busy === `${j.id}:${j.run[0].path}`} onClick={() => runJob(j, j.run[0].label, j.run[0].path)} aria-label={`${j.run[0].label}: ${j.name}`}>{busy === `${j.id}:${j.run[0].path}` ? "Running…" : j.run[0].label}</button>}</span></li>))}</ul>
        </Card>)}
      <Behind page="admin-jobs" title="The lists behind it" rows={[
        { id: "all-jobs", name: "All jobs", count: shown.length, what: "last run, next run, its log, and Run now", csv: { name: "admin-jobs", columns: csvCols, rows: shown }, body: () => <div className="adm-jobs"><DataTable label="Background jobs" rows={[...shown].sort((a, b) => RANK[a.state] - RANK[b.state])} rowKey={(j) => j.id} columns={cols} stack /></div> },
        { id: "fixed", name: "Fixed by itself", count: fixes.length, what: "what failed in the last 7 days and how it was put right", csv: { name: "admin-fixes", columns: FIX_COLUMNS, rows: fixes }, body: () => <FixesTable rows={fixes} /> },
        { id: "runs", name: "Recent runs", count: past.length, what: "two weeks of runs; a job that runs all day keeps one an hour, then one every six hours", csv: { name: "admin-job-runs", columns: RUN_COLS, rows: past },
          body: () => <DataTable label="Recent runs" rows={past.slice(0, 400)} rowKey={(r, i) => `${r.job}${r.at}${i}`} columns={RUN_COLS} empty="No run is written down yet." stack /> }]} />
      {open && <JobLog job={open} mine={mine[open.id] ?? []} runs={mineOf(open.id)} buttons={buttons(open)} onClose={() => show(null)} />}
    </>
  );
}
