import { useMemo, type ReactNode } from "react";
import { fmtDate, money, pct, signCls } from "../../lib/format";
import { moneyCompact } from "../../lib/chartFormat";
import { checkTone, unseenRet } from "../../lib/tradeUi";
import { everyWords, lineOf, yearRows, type BtCheck, type BtResult } from "../../lib/screenBt";
import type { Figure } from "../../lib/viz";
import { Badge } from "../kit";
import { FigureStrip, Lines, Pick, ViewControls, VsBar, type LineOf } from "../viz";
import { HeldGrid } from "./HeldGrid";

const STATUS: Record<BtCheck["status"], string> = { pass: "Passed", warn: "Warning", fail: "Failed", skip: "Not run" };
export type BtView = { vs: string; show: string; cost: string };
const curOf = (r: BtResult) => (r.spec.region === "IN" ? "INR" : "USD");
const wide = (v: number) => ({ width: `${Math.max(0, Math.min(100, v))}%` });

/** The account's line against the index, or against owning every company in equal amounts, with the part the checks call unseen on a tint. */
function Chart({ r, view, set }: { r: BtResult; view: BtView; set: (p: Partial<BtView>) => void }) {
  const cur = curOf(r), has = !!r.series.all, vs = view.vs === "all" && !has ? "bench" : view.vs, money0 = view.show === "value";
  const all = `All ${r.stats.all_n}, equal amounts`;
  const lines = useMemo(() => {
    const out: LineOf[] = [{ id: "screen", name: view.cost === "out" ? "The screen, before costs" : "The screen, after costs", text: "The screen", tone: "s1", values: lineOf(r, view.cost === "out" ? "gross" : "equity", view.show) ?? [] }];
    if (vs !== "all") out.push({ id: "bench", name: r.bench.name, text: r.bench.name, tone: "muted", values: lineOf(r, "bench", view.show) ?? [] });
    if (vs !== "bench" && has) out.push({ id: "all", name: all, text: "All of them", tone: vs === "both" ? "s4" : "muted", dash: vs === "both", values: lineOf(r, "all", view.show) ?? [] });
    return out;
  }, [r, vs, view.show, view.cost]); // eslint-disable-line react-hooks/exhaustive-deps
  const fmt = (v: number) => (money0 ? money(v, cur, 0) : pct(v, 1));
  return (
    <section className="viz-part" aria-label={`The screen against ${vs === "all" ? "owning all of them" : r.bench.name}`}>
      <div className="viz-headline">
        <h2>The screen against {vs === "all" ? "owning all of them" : vs === "both" ? `${r.bench.name} and owning all of them` : r.bench.name}</h2>
        <ViewControls>
          <Pick label="Compare with" value={vs} fallback="bench" onChange={(v) => set({ vs: v })} options={[{ value: "bench", label: r.bench.name }, ...(has ? [{ value: "all", label: all }, { value: "both", label: "Both" }] : [])]} testId="bt-vs" />
          <Pick label="Show" value={view.show} fallback="value" onChange={(v) => set({ show: v })} options={[{ value: "value", label: "Account value" }, { value: "change", label: "Change since the start" }, { value: "fall", label: "Fall from its high" }]} testId="bt-show" />
          <Pick label="Costs" value={view.cost} fallback="in" onChange={(v) => set({ cost: v })} options={[{ value: "in", label: "Taken out" }, { value: "out", label: "Not taken out" }]} testId="bt-cost" />
        </ViewControls>
      </div>
      <div className="bt-chart">
        <Lines days={r.series.t} lines={lines} fmt={fmt} mark={money0 ? (v) => moneyCompact(v, cur) : (v) => pct(v, 0)} zero={!money0} testId="bt-lines"
          base={view.show === "value" ? { value: r.stats.capital } : view.show === "change" ? { value: 0 } : undefined}
          shade={{ from: r.series.t.findIndex((d) => d >= r.range.unseen_from), label: "Unseen part" }} label={`${view.show === "value" ? "Account value" : view.show === "change" ? "Change since the start" : "Fall from its high"}, the screen and what it is held against`} />
      </div>
    </section>
  );
}

const figures = (r: BtResult, vs: string): Figure[] => {
  const s = r.stats, cur = curOf(r), all = vs === "all" && s.all_ret != null, name = all ? "All of them" : r.bench.name;
  return [
    { label: "The screen", value: pct(s.ret), tone: s.ret > 0 ? "up" : s.ret < 0 ? "down" : undefined, note: `${money(s.end, cur, 0)} from ${money(s.capital, cur, 0)}` },
    { label: "A year, after costs", value: s.cagr == null ? "–" : pct(s.cagr), note: s.cagr == null ? "too short for a yearly rate" : `over ${s.years.toFixed(1)} years` },
    { label: name, value: pct(all ? s.all_ret! : s.bench_ret), note: (all ? s.all_cagr : s.bench_cagr) == null ? "same days" : `same days, ${pct((all ? s.all_cagr : s.bench_cagr)!)} a year` },
    { label: "Worst fall", value: pct(-s.mdd), note: `${name} ${pct(-(all ? s.all_mdd! : s.bench_mdd))}` },
    { label: "Changed each time", value: s.changed == null ? "–" : `${s.changed.toFixed(1)} of ${Math.round(s.avg_held ?? 0)}`, note: `on average, ${s.rebalances} rebalances` },
    { label: "Costs", value: money(s.costs, cur, 0), note: "taken out" },
  ] as Figure[];
};

/** The calendar years, or the months of a test too short to have several. */
function Years({ r }: { r: BtResult }) {
  const years = yearRows(r), short = years.length < 3 && r.months.length <= 14, title = short ? "Month by month" : "Year by year";
  const rows = short ? r.months.map(([y, a, b]) => ({ y: fmtDate(`${y}-01`).replace(/^\d+ (\w+) \d\d(\d\d)$/, years.length > 1 ? "$1 $2" : "$1"), a, b })) : years, xs = rows.flatMap((x) => [x.a, x.b, 0]), lo = Math.min(...xs), hi = Math.max(...xs);
  return (
    <section className="viz-part" aria-label={title}>
      <div className="viz-headline"><h2>{title}</h2><span className="k-note">the mark is {r.bench.name}</span></div>
      <ul className="bt-years" data-testid="bt-years">
        {rows.map((x) => <li key={x.y} title={`${x.y}: the screen ${pct(x.a)}, ${r.bench.name} ${pct(x.b)}`}><span>{x.y}</span><VsBar value={x.a} against={x.b} lo={lo} hi={hi} /><b className={signCls(x.a, "")}>{pct(x.a)}</b><small>{pct(x.b)}</small></li>)}
      </ul>
    </section>
  );
}

function Keep({ r }: { r: BtResult }) {
  const s = r.stats, cur = curOf(r), top = Math.max(s.end, s.capital, s.kept);
  const rows: { k: string; v: number; tone: string; b?: boolean }[] = [{ k: "Put in", v: s.capital, tone: "flat" }, { k: "Worth at the end, after costs", v: s.end, tone: "blue" },
    ...(s.tax != null ? [{ k: "Tax estimate", v: s.tax, tone: "orange" }, { k: "In your pocket", v: s.kept, tone: "ink", b: true }] : [])];      // with no tax estimate (US) nothing more comes off
  return (
    <section className="viz-part" aria-label="What you'd keep">
      <div className="viz-headline"><h2>What you'd keep</h2>{s.kept_cagr != null && <span className="k-note">{pct(s.kept_cagr)} a year</span>}</div>
      <ul className="bt-keep" data-testid="bt-keep">
        {rows.map((x) => <li key={x.k} data-b={x.b ? "" : undefined}><span>{x.k}</span><b>{money(x.v, cur, 0)}</b><i data-tone={x.tone} aria-hidden="true"><em style={wide(x.v / top * 100)} /></i></li>)}
      </ul>
      {r.costs.length > 0 && (
        <div className="bt-costs"><p><span>Taken out on the way</span><b>{money(s.costs, cur, 0)}</b></p>
          <ul>{r.costs.map((c) => <li key={c.key}><span>{c.label}</span><span>{money(c.amount, cur, 0)}</span></li>)}</ul></div>)}
    </section>
  );
}

/** The years of one part of the test, or its days when both parts are in one year. */
const span = (r: BtResult, d: { [k: string]: string }, unseen: boolean) => (d.built_from !== d.unseen_to ? (unseen ? `${d.unseen_from}–${d.unseen_to}` : `${d.built_from}–${d.built_to}`)
  : unseen ? `since ${fmtDate(r.range.unseen_from)}` : `${fmtDate(r.range.from)} to ${fmtDate(r.range.unseen_from)}`);

/** Each check as a column: what it asked, whether it passed, and its sentence. Its table is in the rows under the picture. */
function Checks({ r }: { r: BtResult }) {
  return (
    <ul className="bt-checks" data-testid="bt-checks">
      {r.verdict.checks.map((c) => (
        <li key={c.id}>
          <div><h3>{c.title}</h3><Badge tone={checkTone(c.status)}>{STATUS[c.status]}</Badge></div>
          {c.id === "unseen" && c.data && (
            <p>Built on {span(r, c.data, false)}: <b className={signCls(c.data.built_ret, "")}>{pct(c.data.built_ret)}</b>. Unseen {span(r, c.data, true)}: <b className={signCls(unseenRet(c.data), "")}>{pct(unseenRet(c.data))}</b>
              {c.data.hold != null && <> against {pct(c.data.hold)} for {r.bench.name}</>}.</p>)}
          <p className="k-muted">{c.detail}</p>
        </li>))}
    </ul>
  );
}

export function BtPicture({ r, view, set, verdict, foot, stale }: { r: BtResult; view: BtView; set: (p: Partial<BtView>) => void; /** the headline, with its demerger note */ verdict: ReactNode; foot: ReactNode; stale: boolean }) {
  const s = r.spec, held = new Set(r.holdings.flatMap((h) => h.holdings.map((x) => x[0]))).size;
  return (
    <section className={`k-card viz-card bt-card${stale ? " is-stale" : ""}`} aria-label="What the screen did" data-testid="screen-bt-result" aria-busy={stale || undefined}>
      <Chart r={r} view={view} set={set} />
      <FigureStrip figures={figures(r, view.vs)} label="The result" />
      <section className="viz-part" aria-label="Skill or luck">
        <div className="viz-headline">{verdict}<span className="k-note">{r.verdict.passed} of {r.verdict.total} checks passed</span></div>
        <p className="bt-say">{r.verdict.summary}</p>
        <Checks r={r} />
      </section>
      <div className="viz-sides even"><Years r={r} /><Keep r={r} /></div>
      <section className="viz-part" aria-label="What it held">
        <div className="viz-headline"><h2>What it held, rebalance by rebalance</h2><span className="k-note">{held} companies; a filled box means it was held</span></div>
        {held ? <HeldGrid r={r} region={s.region} /> : <p className="k-muted">No company met the screen on any rebalance day: the account stayed in cash.</p>}
        <p className="k-note">Up to {s.cap} companies, equal amounts, picked again {everyWords(s)} from {fmtDate(r.range.from)} to {fmtDate(r.range.to)}.{r.stats.empty > 0 && <> No company met the screen at {r.stats.empty} of the {r.stats.rebalances} rebalances: the account stood in cash then.</>}</p>
      </section>
      {foot}
    </section>
  );
}
