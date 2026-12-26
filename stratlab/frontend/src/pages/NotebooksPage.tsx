import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api } from "../lib/api";
import { useApp } from "../lib/app";
import { ago, fall, fmtDate, monthYear, pct, TF_NAME } from "../lib/format";
import { badgeLabel, upDown } from "../lib/tradeUi";
import { aheadOf, DRAW, drawnRun, ideaOf, IDEAS_FILTERS, ideasLine, IDEAS_VIEW, passedOf, PERIOD, pickIdeas, SORT, START, together, VERDICTS, type Idea, type SmallRun } from "../lib/ideasView";
import { TYPED, useViewState } from "../lib/viewState";
import type { Notebook, VerdictKind } from "../lib/types";
import { Close } from "../components/IconsLite";
import { Copy, Pin, Plus, Upload } from "../components/Icons";
import { MoreMenu } from "../components/MoreMenu";
import { Modal, STATUS_NAME, VerdictBadge, VERDICT_FACT } from "../components/ui";
import { Card, DataTable, EmptyState, ErrorState, Field, FormActions, FormGrid, PageHeader, ScrollList, Skeleton, usePhone, type Column } from "../components/kit";
import { Behind, BehindPart, CalmHead, ColumnPick, filterChips, FilterBar, FindBox, HowMade, Lines, Pair, Pick, PictureWait, PopButton, shownColumns, ViewControls } from "../components/viz";
import "./trade/trade.css";
import "./notebooks.css";

/* /notebooks: every idea's last run against simply holding, drawn small one under the other with its figures and its four checks, two of them on one picture when asked, and the list. */

const CHECK: Record<string, string> = { unseen: "Unseen data", nearby: "Nearby settings", shuffle: "Bad luck", sample: "Enough trades" };
const EXTRA = ["tf", "hold", "trades", "fall", "folder"];
const values = (xs: { value: string }[]) => xs.map((x) => x.value);
const MARKET: Record<string, string> = { IN: "India", US: "US", CRYPTO: "Crypto", FX: "Forex", CSV: "Uploaded data", GROUP: "Groups" };

const Checks = ({ x }: { x: Idea }) => (
  <ul className="ib-checks" aria-label="Its four checks">{(x.run?.checks ?? []).map((c) => (
    <li key={c.id} title={STATUS_NAME[c.status]}><i data-status={c.status} aria-hidden="true" />{CHECK[c.id] ?? c.id}<span className="sr-only">: {STATUS_NAME[c.status]}</span></li>))}</ul>);

/** One idea: its words, its figures and its checks, and its line beside holding's. */
function IdeaRow({ x, f }: { x: Idea; f: typeof IDEAS_VIEW }) {
  const r = x.run!, d = useMemo(() => drawnRun(r, f), [r, f]), end = (row: number[]) => pct(row[row.length - 1], 1);
  const says = !d ? "" : `${x.name}, ${fmtDate(d.t[0])} to ${fmtDate(d.t[d.t.length - 1])}: ${f.draw === "gap" ? `${end(d.own)} against holding` : `the rule ${end(d.own)}, holding ${end(d.hold!)}`}`;
  const figures: [string, string, string?][] = [["The rule", pct(r.ret), upDown(r.ret)], ["Buy and hold", pct(r.buy_hold_ret)], ["Trades", String(r.n ?? "–")], ["Won", r.n ? `${(r.win ?? 0).toFixed(0)}%` : "–"], ["Worst fall", fall(r.mdd)]];
  return (
    <li className="ib-row" data-idea={x.id}>
      <div className="ib-say">
        <h3><Link className="k-title-link" to={`/n/${x.id}`}>{x.name}</Link></h3>
        <p className="k-note nb-question" title={x.question || undefined}>{x.question || [x.symbol, TF_NAME[x.tf as keyof typeof TF_NAME]].filter(Boolean).join(", ")}</p>
        <dl>{figures.map(([k, v, tone]) => <div key={k}><dt>{k}</dt><dd className={tone}>{v}</dd></div>)}</dl>
        <Checks x={x} />
      </div>
      <Link className="ib-pic" to={r.v == null ? `/n/${x.id}` : `/n/${x.id}/e/${r.v}`} aria-label={`Open the last run of ${x.name}`}>
        {d ? <><Pair b={{ own: d.own, against: d.hold, base: f.draw === "gap" ? 0 : undefined, shade: d.shade, says }} />
          <span className="ib-days" aria-hidden="true"><span>{monthYear(d.t[0])}</span><span>{monthYear(d.t[d.t.length - 1])}</span></span></>
          : <span className="k-note ib-none">None of this test is in that period.</span>}
      </Link>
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
    <Card className="viz-card" label="Two ideas side by side" testId="two-ideas">
      <div className="viz-part"><div className="viz-headline"><h2>{a.name} and {b.name}</h2><button type="button" className="btn quiet sm" onClick={onClose}><Close size={14} />Close the comparison</button></div>
        <div className="ib-two">
          <div>{d ? <><Lines days={d.t} testId="two-lines" lines={[{ id: "a", name: a.name, text: a.name.length < 34 ? a.name : "The first", values: d.a, tone: "s1" }, { id: "b", name: b.name, text: b.name.length < 34 ? b.name : "The second", values: d.b, tone: "s2" }]} fmt={p} mark={(v) => pct(v, 0)} zero base={{ value: 0 }} label="Return of both ideas" />
            <p className="k-note">Each starts with the same money on {fmtDate(d.t[0])}, the first day both were tested on. The figures are of each one's whole test.</p></>
            : <p className="k-note">These two were tested on different days, so there is no stretch to draw them over together. Their figures are still side by side.</p>}</div>
          <DataTable label={`${a.name} and ${b.name}`} rows={rows} rowKey={(r) => r.k} columns={[{ key: "k", header: "Figure", rowHeader: true, cell: (r) => r.k }, { key: "a", header: a.name, numeric: true, cell: (r) => r.a }, { key: "b", header: b.name, numeric: true, cell: (r) => r.b }]} />
        </div></div>
    </Card>);
}

/** The two to set side by side, picked in a box under the button. */
function CompareTwo({ ideas, a, b, onPick }: { ideas: Idea[]; a: string; b: string; onPick: (a: string, b: string) => void }) {
  const [one, setOne] = useState(a), [two, setTwo] = useState(b), opts = [{ value: "", label: "Pick one" }, ...ideas.map((x) => ({ value: x.id, label: x.name }))];
  useEffect(() => { setOne(a); setTwo(b); }, [a, b]);
  return (
    <PopButton key={`${a}|${b}`} label="Compare two ideas" text="Compare two" on={!!a && !!b} testId="compare-two">
      <Pick label="First" value={one} fallback="" onChange={setOne} options={opts.filter((x) => !x.value || x.value !== two)} testId="compare-a" />
      <Pick label="Second" value={two} fallback="" onChange={setTwo} options={opts.filter((x) => !x.value || x.value !== one)} testId="compare-b" />
      <button type="button" className="btn sm" disabled={!one || !two} onClick={() => onPick(one, two)}>Draw them together</button>
    </PopButton>);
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
  const { notebooks, notebooksFailed, refreshNotebooks, fail, notify, markets } = useApp(), nav = useNavigate(), phone = usePhone();
  const [runs, setRuns] = useState<Record<string, SmallRun> | null>(null), [read, setRead] = useState<"" | "yes" | "no">(""), [folderOf, setFolderOf] = useState<Idea | null>(null);
  const { view: f, set, reset } = useViewState("notebooks", IDEAS_VIEW, { verdict: values(VERDICTS), sort: values(SORT), draw: values(DRAW), period: [...values(PERIOD), TYPED], start: values(START) }, ["q", "a", "b"]);
  const load = useCallback(() => api<{ runs: Record<string, SmallRun> }>("/notebooks/lines").then((d) => { setRuns(d.runs); setRead("yes"); }, () => setRead("no")), []);
  const has = !!notebooks?.length;
  useEffect(() => { if (has) void load(); }, [has, load]);
  const all = useMemo(() => (notebooks ?? []).map((n) => ideaOf(n, runs)), [notebooks, runs]), rows = useMemo(() => pickIdeas(all, f), [all, f]);

  const head = (lede: React.ReactNode, buttons = false) => (
    <CalmHead eyebrow="Trade · Strategies" title="Your notebooks" lede={lede} info="Each notebook holds one idea: its rules, every test run on real prices after costs, and the verdict." infoLabel="About notebooks">
      {buttons && <><Link className="viz-pick pop-btn" data-filled="" to="/new"><Plus size={16} />New notebook</Link><Link className="viz-pick pop-btn" to="/new?import=1"><Upload size={16} />Import a strategy</Link></>}
    </CalmHead>);
  if (notebooks === null) return <div className="k-page"><PageHeader eyebrow="Trade · Strategies" title="Your notebooks" /><Card><Skeleton label="Opening your notebooks" onRetry={() => { void refreshNotebooks(); }} /></Card></div>;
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
  const folders = [...new Set(all.map((x) => x.folder).filter(Boolean))].sort((a, b) => a.localeCompare(b)), some = (xs: string[], name: (v: string) => string, any: string) => [{ value: "", label: any }, ...[...new Set(xs.filter(Boolean))].map((v) => ({ value: v, label: name(v) }))];
  const P = { market: some(all.map((x) => x.market), (v) => MARKET[v] ?? markets.find((m) => m.id === v)?.name ?? v, "All"), tf: some(all.map((x) => x.tf), (v) => TF_NAME[v as keyof typeof TF_NAME] ?? v, "All"),
    folder: [...some(folders, (v) => v, "All"), ...(folders.length && all.some((x) => !x.folder) ? [{ value: "-", label: "In no folder" }] : [])] };
  const off = (k: (typeof IDEAS_FILTERS)[number]) => () => set({ [k]: "" }), clearAll = () => reset([...IDEAS_FILTERS]);
  const chips = filterChips([{ label: "Find", value: f.q, onRemove: off("q") }, { label: "Verdict", value: f.verdict, options: VERDICTS, onRemove: off("verdict") }, { label: "Market", value: f.market, options: P.market, onRemove: off("market") },
    { label: "Candles", value: f.tf, options: P.tf, onRemove: off("tf") }, { label: "Folder", value: f.folder, options: P.folder, onRemove: off("folder") }]);
  const tested = rows.filter((x) => x.runs > 0), drawn = tested.filter((x) => x.run), unread = tested.length - drawn.length, ends = drawn.flatMap((x) => [x.run!.t[0], x.run!.t[x.run!.t.length - 1]]).sort();
  const known = all.filter((x) => x.run), one = known.find((x) => x.id === f.a), two = known.find((x) => x.id === f.b), wait = !read && tested.length > 0;

  const num = (key: string, header: string, val: (x: Idea) => number | null | undefined, cell: Column<Idea>["cell"], more: Partial<Column<Idea>> = {}): Column<Idea> => ({ key, header, numeric: true, cell, csv: (x) => val(x) ?? null, sortValue: (x) => val(x) ?? null, ...more });
  const signed = (v: number | null | undefined) => (v == null ? "–" : <span className={upDown(v)}>{pct(v)}</span>);
  // the count when some checks didn't pass, as in the notebook's own runs table: never "Passed the checks" beside "2 of 4"
  const said = (x: Idea) => (x.verdict && x.run ? badgeLabel({ verdict: x.verdict, passed: passedOf(x) ?? 0, total: x.run.checks.length }) : undefined);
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
    { key: "acts", header: "", action: true, cell: (x) => (
      <MoreMenu align="right" label="More" items={[{ label: "Open", run: () => nav(`/n/${x.id}`) }, { label: "Make a copy", icon: <Copy size={15} />, run: () => void copy(x) }, { label: x.folder ? "Change its folder" : "Put it in a folder", run: () => setFolderOf(x) }, ...(x.runs > 1 ? [{ label: "Compare its runs", run: () => nav(`/n/${x.id}/compare`) }] : [])]} />) },
  ];

  return (
    <div className="k-page">
      {head(<span data-testid="ideas-line">{ideasLine(all, !!read)}</span>, true)}
      <FilterBar onReset={clearAll} chips={chips} end={known.length > 1 && <CompareTwo ideas={known} a={f.a} b={f.b} onPick={(a, b) => set({ a, b })} />}>
        <FindBox label="Find a notebook" value={f.q} onChange={(q) => set({ q })} />
        <Pick label="Verdict" value={f.verdict} fallback="" onChange={(x) => set({ verdict: x })} options={VERDICTS} testId="nb-verdict" />
        <Pick label="Market" value={f.market} fallback="" onChange={(x) => set({ market: x })} options={P.market} testId="nb-market" />
        <Pick label="Candles" value={f.tf} fallback="" onChange={(x) => set({ tf: x })} options={P.tf} testId="nb-candles" />
        <Pick label="Folder" value={f.folder} fallback="" onChange={(x) => set({ folder: x })} options={P.folder} disabled={!folders.length} testId="nb-folder" />
        <Pick label="Sort" value={f.sort} fallback="" onChange={(x) => set({ sort: x })} options={SORT} testId="nb-sort" />
      </FilterBar>
      {one && two && <TwoIdeas a={one} b={two} onClose={() => set({ a: "", b: "" })} />}
      {!rows.length ? <Card><EmptyState title={f.q ? `No notebooks match "${f.q}"` : "No notebook matches these filters"} action={{ label: "Clear filters", onClick: clearAll }}>Try a stock symbol or a word from the question.</EmptyState></Card> : <>
        {tested.length > 0 && <Card className="viz-card" label="Each idea against buying and holding" testId="ideas-picture">
          <div className="viz-part ib-head"><div className="viz-headline"><h2>Each idea against buying and holding</h2>
            <ViewControls><Pick label="Draw" value={f.draw} fallback="" onChange={(x) => set({ draw: x })} options={DRAW} testId="nb-draw" />
              <Pick label="Period" value={f.period} fallback="" onChange={(x) => set({ period: x })} options={PERIOD} custom={{ kind: "dates", min: ends[0], max: ends[ends.length - 1] }} testId="nb-period" />
              <Pick label="Start at" value={f.start} fallback="" onChange={(x) => set({ start: x })} options={START} testId="nb-start" /></ViewControls></div></div>
          {wait ? <div className="viz-part"><PictureWait high={Math.min(tested.length, 5) * (phone ? 330 : 196)} label="Reading each idea's last run" /></div>
            : !drawn.length ? <p className="k-note viz-part">{read === "no" ? "The lines couldn't be read just now. " : "These runs were saved by an older version and have no line to draw. "}{read === "no" ? <button type="button" className="link" onClick={() => void load()}>Try again</button> : "Test the idea again for its picture."}</p>
              : <ScrollList label="Each idea against buying and holding" testId="ideas"><ul className="ib-list">{drawn.map((x) => <IdeaRow key={x.id} x={x} f={f} />)}</ul></ScrollList>}
          <div className="viz-part ib-foot"><ul className="viz-keys"><li><i className="s1" />{f.draw === "gap" ? "The rule, against holding" : "The rule"}</li>{f.draw !== "gap" && <li><i className="muted" />Buy and hold</li>}<li><i className="ib-t" />Unseen while it was built</li>
            <li><i className="up ib-r" />Check passed</li><li><i className="orange ib-r" />Not sure</li><li><i className="down ib-r" />Failed</li></ul>
            {(unread > 0 || rows.length > tested.length || (f.period || f.start)) && <p className="k-note">{[f.period || f.start ? "The figures are of each whole test, whatever part is drawn." : "", !wait && drawn.length > 0 && unread > 0 ? `${unread} with no line to draw ${unread === 1 ? "is" : "are"} in the list below.` : "", rows.length > tested.length ? `${rows.length - tested.length} not tested yet ${rows.length - tested.length === 1 ? "is" : "are"} in the list below.` : ""].filter(Boolean).join(" ")}</p>}</div>
        </Card>}
        <Behind page="notebooks" rows={[
          { id: "list", open: "wide", testId: "behind-notebooks", name: chips.length ? "The notebooks these filters leave" : "Notebooks", count: rows.length, what: "what each was tested on, its last verdict and when it changed", csv: { name: "notebooks", label: "Notebooks", columns: columns.filter((c) => !c.action), rows }, body: () => (
            <BehindPart label="Every notebook" tools={<ColumnPick all={columns} value={f.cols} extra={EXTRA} onChange={(x) => set({ cols: x })} />}>
              <DataTable label="Your notebooks" rows={rows} rowKey={(x) => x.id} stack columns={shownColumns(columns, f.cols, EXTRA)} rowAttrs={(x) => ({ "data-notebook": x.id })} />
            </BehindPart>) },
          { id: "made", name: "How these figures are made", what: "which run is drawn, and what holding means", body: () => (
            <HowMade><p className="k-note">Each idea is drawn from its last run, after costs. The grey line is the same money simply kept in the same instrument over the same days. Both start at the same point, and each picture has its own scale, so compare the figures, not the heights.</p>
              <p className="k-note">The tinted end is the part kept unseen while the rule was built. Against holding is the rule's return less holding's, in points. The four checks are the ones on each run's own page. The first hundred changed last are drawn.</p></HowMade>) }]} />
      </>}
      {folderOf && <FolderBox x={folderOf} folders={folders} onClose={() => setFolderOf(null)} onSave={(folder) => { const x = folderOf; setFolderOf(null); void change(x, { folder }); }} />}
    </div>
  );
}
