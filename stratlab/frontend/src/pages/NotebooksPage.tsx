import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api } from "../lib/api";
import { useApp } from "../lib/app";
import { ago, fall, fmtDate, monthYear, pct, TF_NAME } from "../lib/format";
import { badgeLabel, upDown } from "../lib/tradeUi";
import { aheadOf, DRAW, drawnRun, ideaOf, IDEAS_FILTERS, ideasLine, IDEAS_VIEW, passedOf, PERIOD, pickIdeas, SORT, START, together, VERDICTS, type Idea, type SmallRun } from "../lib/ideasView";
import { firstPeriod } from "../lib/testPeriods";
import { trackBacktest } from "../lib/analytics";
import { TYPED, useViewState } from "../lib/viewState";
import type { Experiment, Notebook, Tf, VerdictKind } from "../lib/types";
import { Copy, Pin, Plus, Upload } from "../components/Icons";
import { MoreMenu } from "../components/MoreMenu";
import { Modal, STATUS_NAME, VerdictBadge, VERDICT_FACT } from "../components/ui";
import { DataTable, EmptyState, ErrorState, Field, FormActions, FormGrid, PageHeader, ScrollList, Skeleton, type Column } from "../components/kit";
import { Box, BoxRow, Tag, type Tint } from "../components/kit/blocks";
import { TradeBoxes } from "../components/trade/TradeBoxes";
import { Behind, BehindPart, CalmHead, ColumnPick, filterChips, FilterBar, FindBox, HowMade, Lines, Pair, Pick, PictureWait, shownColumns, ViewControls } from "../components/viz";
import "./trade/trade.css";
import "./notebooks.css";

/* /notebooks: every idea's last run against simply holding, a box each with its figures and its four checks (one not tested yet has a button that runs it),
 * and two boxes that open: the list, and two ideas side by side. */

const CHECK: Record<string, string> = { unseen: "Unseen data", nearby: "Nearby settings", shuffle: "Bad luck", sample: "Enough trades" };
const SHORT: Record<string, string> = { unseen: "Unseen", nearby: "Nearby", shuffle: "Bad luck", sample: "Trades" };
const SAID: Record<VerdictKind, Tint> = { edge: "green", mixed: "orange", luck: "orange", no_edge: "red", not_enough: "grey" };
const EXTRA = ["tf", "hold", "trades", "fall", "folder"];
const values = (xs: { value: string }[]) => xs.map((x) => x.value);
const MARKET: Record<string, string> = { IN: "India", US: "US", CRYPTO: "Crypto", FX: "Forex", CSV: "Uploaded data", GROUP: "Groups" };

const Checks = ({ x }: { x: Idea }) => (
  <ul className="ib-checks" aria-label="Its four checks">{(x.run?.checks ?? []).map((c) => (
    <li key={c.id} title={`${CHECK[c.id] ?? c.id}: ${STATUS_NAME[c.status]}`}><i data-status={c.status} aria-hidden="true" />{SHORT[c.id] ?? c.id}<span className="sr-only">: {STATUS_NAME[c.status]}</span></li>))}</ul>);

const NONE = "–";
/** One idea: its verdict, its line beside holding's, its figures and its checks; one that hasn't been tested has a button that runs it. */
function IdeaBox({ x, f, verdict, wait, more, running, onRun }: { x: Idea; f: typeof IDEAS_VIEW; verdict?: string; /** its last run is still being read */ wait: boolean; more: React.ReactNode; running: boolean; onRun: () => void }) {
  const r = x.run, d = useMemo(() => (r ? drawnRun(r, f) : null), [r, f]), end = (row: number[]) => pct(row[row.length - 1], 1);
  const says = !d ? "" : `${x.name}, ${fmtDate(d.t[0])} to ${fmtDate(d.t[d.t.length - 1])}: ${f.draw === "gap" ? `${end(d.own)} against holding` : `the rule ${end(d.own)}, holding ${end(d.hold!)}`}`;
  const figures: [string, string, string?][] = [["Rule", r ? pct(r.ret) : NONE, upDown(r?.ret)], ["Holding", r ? pct(r.buy_hold_ret) : NONE], ["Trades", String(r?.n ?? NONE)], ["Won", r?.n ? `${(r.win ?? 0).toFixed(0)}%` : NONE], ["Worst fall", r ? fall(r.mdd) : NONE]];
  const what = [x.symbol, TF_NAME[x.tf as keyof typeof TF_NAME]].filter(Boolean).join(", ") + (x.question ? `${x.symbol || x.tf ? ". " : ""}${x.question}` : "");
  // what one press can do from here: run it, or open it where something has to be chosen first
  const press = x.on === "list" ? <button type="button" className="btn outline sm" disabled={running} onClick={onRun}>{running ? "Running…" : x.runs ? "Run it again" : "Run it"}</button>
    : <Link className="btn outline sm" to={x.on === "" ? `/n/${x.id}/market` : `/n/${x.id}`}>{x.on === "" ? "Pick what to test it on" : "Open it to run it"}</Link>;
  return (
    <li className="ib-one" data-idea={x.id}>
      <BoxRow name={<Link className="k-title-link" to={`/n/${x.id}`}>{x.name}</Link>} actions={<Tag tint={x.verdict ? SAID[x.verdict] ?? "grey" : "grey"}>{!x.runs ? "Not run yet" : verdict ?? (x.verdict ? VERDICT_FACT[x.verdict] : "Tested")}</Tag>}
        below={<>
          {r ? <Link className="ib-pic" to={r.v == null ? `/n/${x.id}` : `/n/${x.id}/e/${r.v}`} aria-label={`Open the last run of ${x.name}`}>
            {d ? <><Pair b={{ own: d.own, against: d.hold, base: f.draw === "gap" ? 0 : undefined, shade: d.shade, says }} />
              <span className="ib-days" aria-hidden="true"><span>{monthYear(d.t[0])}</span><span>{monthYear(d.t[d.t.length - 1])}</span></span></>
              : <span className="k-note ib-none">None of this test is in that period.</span>}</Link>
            : wait ? <PictureWait high={150} label={`Reading the last run of ${x.name}`} />
              : <div className="ib-press"><span>{x.runs ? "Its last run is from an older version, with no line to draw." : x.on === "list" ? "Not tested yet. It takes one press." : "Not tested yet."}</span>{press}</div>}
          <dl className="ib-figs">{figures.map(([k, v, tone]) => <div key={k}><dt>{k}</dt><dd className={v === NONE ? "k-muted" : tone}>{v}</dd></div>)}</dl>
          <div className="ib-end">{r ? <Checks x={x} /> : <span className="k-note">{x.runs ? "The four checks run with the next test" : "The four checks run with the first test"}</span>}{more}</div></>}>
        <span className="ib-what" title={x.question || undefined}>{what}</span></BoxRow>
    </li>);
}

/** Two ideas on one picture, over the days both were tested on, with their figures side by side. */
function TwoIdeas({ a, b, onClose }: { a: Idea; b: Idea; onClose: () => void }) {
  const d = useMemo(() => together(a.run!, b.run!), [a, b]), p = (v: number) => pct(v, 1), sign = (v: number | null) => <span className={upDown(v)}>{pct(v)}</span>;
  const rows: { k: string; a: React.ReactNode; b: React.ReactNode }[] = ([
    ["Tested on", (x) => x.symbol || "–"], ["Candles", (x) => TF_NAME[x.tf as keyof typeof TF_NAME] ?? "–"], ["Period", (x) => `${monthYear(x.run!.t[0])} to ${monthYear(x.run!.t[x.run!.t.length - 1])}`], ["Return", (x) => sign(x.run!.ret)], ["Buy and hold", (x) => pct(x.run!.buy_hold_ret)], ["Against holding", (x) => sign(aheadOf(x))],
    ["Trades", (x) => x.run!.n ?? "–"], ["Won", (x) => (x.run!.n ? `${(x.run!.win ?? 0).toFixed(0)}%` : "–")], ["Worst fall", (x) => fall(x.run!.mdd)], ["Checks passed", (x) => `${passedOf(x)} of ${x.run!.checks.length}`],
  ] as [string, (x: Idea) => React.ReactNode][]).map(([k, get]) => ({ k, a: get(a), b: get(b) }));
  return (
    <section className="ib-pair" data-testid="two-ideas" aria-label="Two ideas side by side">
      <div className="ib-pair-head"><h3>{a.name} and {b.name}</h3><button type="button" className="btn quiet sm" onClick={onClose}>Clear the comparison</button></div>
      <div className="ib-two">
        <div>{d ? <><Lines days={d.t} testId="two-lines" lines={[{ id: "a", name: a.name, text: a.name.length < 34 ? a.name : "The first", values: d.a, tone: "s1" }, { id: "b", name: b.name, text: b.name.length < 34 ? b.name : "The second", values: d.b, tone: "s2" }]} fmt={p} mark={(v) => pct(v, 0)} zero base={{ value: 0 }} label="Return of both ideas" />
          <p className="k-note">Each starts with the same money on {fmtDate(d.t[0])}, the first day both were tested on. The figures are of each one's whole test.</p></>
          : <p className="k-note">These two were tested on different days, so there is no stretch to draw them over together. Their figures are still side by side.</p>}</div>
        <DataTable grid sort={false} label={`${a.name} and ${b.name}`} rows={rows} rowKey={(r) => r.k} columns={[{ key: "k", header: "Figure", rowHeader: true, cell: (r) => r.k }, { key: "a", header: a.name, numeric: true, cell: (r) => r.a }, { key: "b", header: b.name, numeric: true, cell: (r) => r.b }]} />
      </div>
    </section>);
}

/** The box that sets two ideas side by side: the two are picked at its top, and drawn as soon as both are. */
function CompareTwo({ ideas, a, b, onPick }: { ideas: Idea[]; a: string; b: string; onPick: (a: string, b: string) => void }) {
  const opts = [{ value: "", label: "Pick one" }, ...ideas.map((x) => ({ value: x.id, label: x.name }))], one = ideas.find((x) => x.id === a), two = ideas.find((x) => x.id === b);
  return (
    <BehindPart label="Compare two notebooks" tools={<>
      <Pick label="First" value={one ? a : ""} fallback="" onChange={(x) => onPick(x, b)} options={opts.filter((x) => !x.value || x.value !== b)} testId="compare-a" />
      <Pick label="Second" value={two ? b : ""} fallback="" onChange={(x) => onPick(a, x)} options={opts.filter((x) => !x.value || x.value !== a)} testId="compare-b" /></>}>
      {one && two ? <TwoIdeas a={one} b={two} onClose={() => onPick("", "")} /> : <p className="k-note">Pick two notebooks that have been tested: their lines are drawn together over the days both cover, with their figures side by side.</p>}
    </BehindPart>);
}

function FolderBox({ x, folders, onSave, onClose }: { x: Idea; folders: string[]; onSave: (folder: string) => void; onClose: () => void }) {
  const [name, setName] = useState(x.folder);
  return (
    <Modal title={`Folder of "${x.name}"`} onClose={onClose}>
      <FormGrid onSubmit={(e) => { e.preventDefault(); onSave(name.trim()); }} label="Folder">
        <Field label="Folder's name" wide value={name} maxLength={40} list="nb-folders" placeholder="Dips to buy" autoComplete="off" hint="A new name makes a new folder. Leave it empty to take the notebook out of its folder." onChange={(e) => setName(e.target.value)} data-testid="folder-name" />
        <datalist id="nb-folders">{folders.map((v) => <option key={v} value={v} />)}</datalist>
        <FormActions><button type="button" className="btn quiet" onClick={onClose}>Cancel</button><button type="submit" className="btn">Save</button></FormActions>
      </FormGrid>
    </Modal>);
}

export function NotebooksHome() {
  const { notebooks, notebooksFailed, refreshNotebooks, refreshMe, fail, notify, markets } = useApp(), nav = useNavigate();
  const [runs, setRuns] = useState<Record<string, SmallRun> | null>(null), [read, setRead] = useState<"" | "yes" | "no">(""), [folderOf, setFolderOf] = useState<Idea | null>(null), [running, setRunning] = useState("");
  const { view: f, set, reset } = useViewState("notebooks", IDEAS_VIEW, { verdict: values(VERDICTS), sort: values(SORT), draw: values(DRAW), period: [...values(PERIOD), TYPED], start: values(START) }, ["q", "a", "b"]);
  const load = useCallback(() => api<{ runs: Record<string, SmallRun> }>("/notebooks/lines").then((d) => { setRuns(d.runs); setRead("yes"); }, () => setRead("no")), []);
  const has = !!notebooks?.length;
  useEffect(() => { if (has) void load(); }, [has, load]);
  const all = useMemo(() => (notebooks ?? []).map((n) => ideaOf(n, runs)), [notebooks, runs]), rows = useMemo(() => pickIdeas(all, f), [all, f]);

  const head = (lede: React.ReactNode, buttons = false) => (
    <CalmHead eyebrow="Trade · Strategies" title="Your notebooks" lede={lede} info="Each notebook holds one idea: its rules, every test run on real prices after costs, and the verdict." infoLabel="About notebooks">
      {buttons && <><Link className="viz-pick pop-btn" to="/new?import=1"><Upload size={16} />Import a strategy</Link><Link className="viz-pick pop-btn" data-filled="" to="/new"><Plus size={16} />New notebook</Link></>}
    </CalmHead>);
  if (notebooks === null) return <div className="k-page"><PageHeader eyebrow="Trade · Strategies" title="Your notebooks" /><Box label="Your notebooks"><Skeleton label="Opening your notebooks" onRetry={() => { void refreshNotebooks(); }} /></Box></div>;
  if (notebooksFailed && !has) return (
    <div className="k-page">{head(undefined)}
      <ErrorState title="Your notebooks couldn't be read" action={{ label: "Try again", onClick: () => { void refreshNotebooks(); } }}>Nothing was changed. Check your connection and try again.</ErrorState></div>);
  // /notebooks is always the list (the menu's "Notebooks"); with none yet it says so and offers the first, on /new
  if (!has) return (
    <div className="k-page">{head("Each notebook holds one idea: its rules, every test run on real prices after costs, and the verdict.")}
      <EmptyState title="No notebooks yet" action={{ label: "Test your first idea", to: "/new" }}>
        Describe a trading idea in plain words; StratLab turns it into rules and tests it on years of real prices.
      </EmptyState></div>);

  const change = async (x: Idea, body: object) => { try { await api(`/notebooks/${x.id}`, { method: "PUT", body }); await refreshNotebooks(); } catch (e) { fail(e); } };
  const copy = async (x: Idea) => {
    try { const nb = await api<Notebook>(`/notebooks/${x.id}/duplicate`, { method: "POST" }); await refreshNotebooks(); notify(`Copied as "${nb.name}", without its runs.`, { label: "Open it", run: () => nav(`/n/${nb.id}`) }); } catch (e) { fail(e); }
  };
  /** An idea's first test from here, over the years its own page would pick. */
  const run = async (x: Idea) => {
    if (running) return;
    setRunning(x.id);
    try {
      const days = firstPeriod(x.tf as Tf, markets.find((m) => m.id === x.market)?.max_days?.[x.tf as Tf] ?? 3650) ?? 365, out = await api<{ experiment: Experiment }>(`/notebooks/${x.id}/experiments`, { method: "POST", body: { label: "", days } });
      trackBacktest("notebook");
      refreshMe();
      await Promise.all([refreshNotebooks(), load()]);
      notify(`"${x.name}" is tested.`, { label: "Open the result", run: () => nav(`/n/${x.id}/e/${out.experiment.v}`) });
    } catch (e) { fail(e); } finally { setRunning(""); }
  };
  const folders = [...new Set(all.map((x) => x.folder).filter(Boolean))].sort((a, b) => a.localeCompare(b)), some = (xs: string[], name: (v: string) => string, any: string) => [{ value: "", label: any }, ...[...new Set(xs.filter(Boolean))].map((v) => ({ value: v, label: name(v) }))];
  const P = { market: some(all.map((x) => x.market), (v) => MARKET[v] ?? markets.find((m) => m.id === v)?.name ?? v, "All"), tf: some(all.map((x) => x.tf), (v) => TF_NAME[v as keyof typeof TF_NAME] ?? v, "All"),
    folder: [...some(folders, (v) => v, "All"), ...(folders.length && all.some((x) => !x.folder) ? [{ value: "-", label: "In no folder" }] : [])] };
  const off = (k: (typeof IDEAS_FILTERS)[number]) => () => set({ [k]: "" }), clearAll = () => reset([...IDEAS_FILTERS]);
  const chips = filterChips([{ label: "Find", value: f.q, onRemove: off("q") }, { label: "Verdict", value: f.verdict, options: VERDICTS, onRemove: off("verdict") }, { label: "Market", value: f.market, options: P.market, onRemove: off("market") },
    { label: "Candles", value: f.tf, options: P.tf, onRemove: off("tf") }, { label: "Folder", value: f.folder, options: P.folder, onRemove: off("folder") }]);
  const tested = rows.filter((x) => x.runs > 0), drawn = tested.filter((x) => x.run), ends = drawn.flatMap((x) => [x.run!.t[0], x.run!.t[x.run!.t.length - 1]]).sort();
  const known = all.filter((x) => x.run), wait = !read && tested.length > 0;

  const num = (key: string, header: string, val: (x: Idea) => number | null | undefined, cell: Column<Idea>["cell"], more: Partial<Column<Idea>> = {}): Column<Idea> => ({ key, header, numeric: true, cell, csv: (x) => val(x) ?? null, sortValue: (x) => val(x) ?? null, ...more });
  const signed = (v: number | null | undefined) => (v == null ? "–" : <span className={upDown(v)}>{pct(v)}</span>);
  // the count when some checks didn't pass, as in the notebook's own runs table: never "Passed the checks" beside "2 of 4"
  const said = (x: Idea) => (x.verdict && x.run ? badgeLabel({ verdict: x.verdict, passed: passedOf(x) ?? 0, total: x.run.checks.length }) : undefined);
  const menu = (x: Idea, pin = false) => (
    <MoreMenu align="right" label="More" buttonClass={pin ? "btn outline sm" : undefined} items={[{ label: "Open", run: () => nav(`/n/${x.id}`) }, ...(pin ? [{ label: x.pinned ? "Unpin it" : "Pin it to the top", icon: <Pin size={15} filled={x.pinned} />, run: () => void change(x, { pinned: !x.pinned }) }] : []), { label: "Make a copy", icon: <Copy size={15} />, run: () => void copy(x) }, { label: x.folder ? "Change its folder" : "Put it in a folder", run: () => setFolderOf(x) }, ...(x.runs > 1 ? [{ label: "Compare its runs", run: () => nav(`/n/${x.id}/compare`) }] : [])]} />);
  const columns: Column<Idea>[] = [
    { key: "name", header: "Notebook", rowHeader: true, wrap: true, csv: (x) => x.name, sortValue: (x) => x.name.toLowerCase(), cell: (x) => (
      <span className="k-stack k-tight"><Link to={`/n/${x.id}`} className="k-title-link nb-name">{x.name}</Link>{x.question && <span className="k-note nb-question" title={x.question}>{x.question}</span>}</span>) },
    { key: "inst", header: "Tested on", csv: (x) => x.symbol, sortValue: (x) => x.symbol, cell: (x) => (x.symbol ? <span className="k-stack k-tight"><span>{x.symbol}</span><span className="k-note">{TF_NAME[x.tf as keyof typeof TF_NAME] ?? ""}</span></span> : <span className="k-muted">Not picked yet</span>) },
    { key: "tf", header: "Candles", csv: (x) => TF_NAME[x.tf as keyof typeof TF_NAME] ?? "", cell: (x) => TF_NAME[x.tf as keyof typeof TF_NAME] ?? "–" },
    { key: "verdict", header: "Last verdict", wrap: true, csv: (x) => said(x) ?? (x.verdict ? VERDICT_FACT[x.verdict as VerdictKind] : ""), cell: (x) => <VerdictBadge v={x.verdict} label={said(x)} /> },
    num("ret", "Return", (x) => x.run?.ret, (x) => signed(x.run?.ret)), num("hold", "Buy and hold", (x) => x.run?.buy_hold_ret, (x) => pct(x.run?.buy_hold_ret)), num("ahead", "Against holding", aheadOf, (x) => signed(aheadOf(x))),
    num("trades", "Trades", (x) => x.run?.n, (x) => x.run?.n ?? "–"), num("fall", "Worst fall", (x) => x.run?.mdd, (x) => fall(x.run?.mdd)),
    num("checks", "Checks passed", passedOf, (x) => (x.run ? `${passedOf(x)} of ${x.run.checks.length}` : "–")),
    num("exp", "Runs", (x) => x.runs, (x) => x.runs), { key: "folder", header: "Folder", csv: (x) => x.folder, cell: (x) => x.folder || "–" },
    { key: "upd", header: "Changed", csv: (x) => x.updated, sortValue: (x) => x.updated, cell: (x) => ago(x.updated) },
    { key: "pin", header: "", action: true, corner: true, cell: (x) => (
      <button type="button" className={`k-pin${x.pinned ? " on" : ""}`} aria-pressed={x.pinned} aria-label={x.pinned ? `Unpin ${x.name}` : `Pin ${x.name} to the top`}
        title={x.pinned ? "Unpin it" : "Keep it at the top of the list"} onClick={() => void change(x, { pinned: !x.pinned })}><Pin size={16} filled={x.pinned} /></button>) },
    { key: "acts", header: "", action: true, cell: (x) => menu(x) },
  ];

  return (
    <div className="k-page">
      {head(<span data-testid="ideas-line">{ideasLine(all, !!read)}</span>, true)}
      <FilterBar onReset={clearAll} chips={chips}>
        <FindBox label="Find a notebook" value={f.q} onChange={(q) => set({ q })} />
        <Pick label="Verdict" value={f.verdict} fallback="" onChange={(x) => set({ verdict: x })} options={VERDICTS} testId="nb-verdict" />
        <Pick label="Market" value={f.market} fallback="" onChange={(x) => set({ market: x })} options={P.market} testId="nb-market" />
        <Pick label="Candles" value={f.tf} fallback="" onChange={(x) => set({ tf: x })} options={P.tf} testId="nb-candles" />
        <Pick label="Folder" value={f.folder} fallback="" onChange={(x) => set({ folder: x })} options={P.folder} disabled={!folders.length} testId="nb-folder" />
        <Pick label="Sort" value={f.sort} fallback="" onChange={(x) => set({ sort: x })} options={SORT} testId="nb-sort" />
      </FilterBar>
      {!rows.length ? <Box label="No notebook to show"><EmptyState title={f.q ? `No notebooks match "${f.q}"` : "No notebook matches these filters"} action={{ label: "Clear filters", onClick: clearAll }}>Try a stock symbol or a word from the question.</EmptyState></Box> : <>
        <Box title="Each idea against buying and holding" testId="ideas-picture" tools={tested.length > 0 && <ViewControls><Pick label="Draw" value={f.draw} fallback="" onChange={(x) => set({ draw: x })} options={DRAW} testId="nb-draw" />
          <Pick label="Period" value={f.period} fallback="" onChange={(x) => set({ period: x })} options={PERIOD} custom={{ kind: "dates", min: ends[0], max: ends[ends.length - 1] }} testId="nb-period" />
          <Pick label="Start at" value={f.start} fallback="" onChange={(x) => set({ start: x })} options={START} testId="nb-start" /></ViewControls>}>
          {read === "no" && tested.length > 0 && <p className="k-note">The lines couldn't be read just now. <button type="button" className="link" onClick={() => void load()}>Try again</button></p>}
          <ScrollList label="The ideas" testId="ideas"><ul className="ib-list">{rows.map((x) => <IdeaBox key={x.id} x={x} f={f} verdict={said(x)} wait={x.runs > 0 && !x.run && (wait || read === "no")} more={menu(x, true)} running={running === x.id} onRun={() => void run(x)} />)}</ul></ScrollList>
          {drawn.length > 0 && <ul className="viz-keys"><li><i className="s1" />{f.draw === "gap" ? "The rule, against holding" : "The rule"}</li>{f.draw !== "gap" && <li><i className="muted" />Buying and holding</li>}<li><i className="ib-t" />Years it had not seen</li>
            <li><i className="up ib-r" />Check passed</li><li><i className="orange ib-r" />Not sure</li><li><i className="down ib-r" />Failed</li></ul>}
          {drawn.length > 0 && (f.period || f.start) && <p className="k-note">The figures are of each whole test, whatever part is drawn.</p>}
        </Box>
        <TradeBoxes page="notebooks" label="The list, and two side by side" rows={[
          { id: "list", icon: "list", tint: "blue", testId: "behind-notebooks", name: chips.length ? "The notebooks these filters leave, as a table" : "Every notebook as a table", count: rows.length, what: `${columns.filter((c) => !c.action).length - 1} columns to choose from, and a download`, csv: { name: "notebooks", label: "Notebooks", columns: columns.filter((c) => !c.action), rows }, body: () => (
            <BehindPart label="Every notebook" tools={<ColumnPick all={columns} value={f.cols} extra={EXTRA} onChange={(x) => set({ cols: x })} />}>
              <DataTable label="Your notebooks" rows={rows} rowKey={(x) => x.id} stack columns={shownColumns(columns, f.cols, EXTRA)} rowAttrs={(x) => ({ "data-notebook": x.id })} />
            </BehindPart>) },
          known.length > 1 && { id: "compare", icon: "compass", tint: "purple", name: "Compare two notebooks", what: "side by side, figure by figure", testId: "compare-two", body: () => <CompareTwo ideas={known} a={f.a} b={f.b} onPick={(a, b) => set({ a, b })} /> }]} />
        <Behind page="notebooks-how" rows={[
          { id: "made", name: "How these figures are made", what: "which run is drawn, and what holding means", body: () => (
            <HowMade><p className="k-note">Each idea is drawn from its last run, after costs. The grey line is the same money simply kept in the same instrument over the same days. Both start at the same point, and each picture has its own scale, so compare the figures, not the heights.</p>
              <p className="k-note">The tinted end is the part kept unseen while the rule was built. Against holding is the rule's return less holding's, in points. The four checks are the ones on each run's own page. The first hundred changed last are drawn.</p></HowMade>) }]} />
      </>}
      {folderOf && <FolderBox x={folderOf} folders={folders} onClose={() => setFolderOf(null)} onSave={(folder) => { const x = folderOf; setFolderOf(null); void change(x, { folder }); }} />}
    </div>
  );
}
