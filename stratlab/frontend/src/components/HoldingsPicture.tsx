import { useMemo, type ReactNode } from "react";
import { inr, inrCompact, pct, pctPlain, signCls } from "../lib/format";
import { between, changeOver, daysOf, drawnOf, holdBlocks, holdFull, HOLD_COLORS, HOLD_GROUPS, HOLD_LINES, HOLD_SIZES, HOLD_VIEW, runOf, totalsOf, twinOf, accountOf, marketOf, worthOf, type HoldHistory, type HoldRow, type Rate } from "../lib/holdingsPicture";
import { offeredRanges } from "../lib/range";
import { TreemapLegend } from "./chart/Treemap";
import { Card, Delta, EmptyState } from "./kit";
import { BlockMap, cutSpan, isSpan, Lines, Pick, PictureWait, ShareBars, spanName, SpanPick, ViewControls, type Block, type LineOf } from "./viz";
import "./holdpic.css";

type View = typeof HOLD_VIEW & { p: string };
/** What the page's own totals say, from the server: drawn while no filter is set. */
export interface HoldSaid { value: number; invested: number; pnl: number | null; pnl_pct: number | null; day: number | null; day_pct: number | null; dayName: string; pnlNote: string | null }

const tone = (v: number | null | undefined) => (v ? (v > 0 ? "k-up" : "k-down") : undefined);
const money = (v: number) => inr(v);
const signed = (v: number) => (v > 0 ? "+" : "") + inr(v);

/** My Holdings' first card (Release 246): what is held is worth, against the money put in over the days held; what it is made of; and the sectors. */
export function HoldingsPicture({ rows, narrowed, said, session, rate, history, failed, view, set, notes, phone }: { /** the holdings the filters leave */ rows: HoldRow[]; narrowed: boolean; said: HoldSaid; session: string | null | undefined; rate: Rate;
  history: HoldHistory | null; /** the days couldn't be read */ failed: boolean; view: View; set: (v: Partial<View>) => void; notes: ReactNode; phone: boolean }) {
  const t = useMemo(() => totalsOf(rows, rate, session), [rows, rate, session]);
  const all = useMemo(() => daysOf(history, rows, rate, session), [history, rows, rate, session]);
  const times = all?.days ?? [], span = all && isSpan(view.p, times) ? view.p : "all";
  const d = useMemo(() => { if (!all) return null; const p = cutSpan(all.days.map((day) => ({ day })), span); return p.length > 1 ? between(all, p[0].day, p[p.length - 1].day) : all; }, [all, span]);
  const index = history?.index ?? [], against = view.vs === "in" || view.vs === "none" ? null : index.find((x) => x.key === view.vs) ?? null;
  const twin = useMemo(() => (d ? twinOf(d, against ?? index[0], history) : null), [d, against, index, history]);
  const drawn = useMemo(() => (d ? drawnOf(d, view.line, against ? twin : view.vs === "in" && view.line === "value" ? d.cost : null) : null), [d, view.line, view.vs, against, twin]);
  const run = d && runOf(d), twinRun = d && twin && twin[0] ? runOf({ ...d, value: twin.map((v) => v ?? 0) }).change : null;
  const own = narrowed ? { ...t, dayName: said.dayName, pnlNote: null } : said;
  const versus = [{ value: "in", label: "Money put in" }, ...index.map((x) => ({ value: x.key, label: x.name })), { value: "none", label: "Nothing" }];
  const lines = useMemo((): LineOf[] => (!drawn ? [] : [{ id: "value", name: view.line === "value" ? "Worth" : "Gain", text: view.line === "value" ? "Value" : "Gain", values: drawn.mine, tone: "s1", fill: true },
    ...(drawn.other ? [{ id: "other", name: against ? `The same money in the ${against.name}` : "Money put in", text: against ? against.name : "Money put in", values: drawn.other, tone: "muted", dash: true }] : [])]), [drawn, against, view.line]);
  const fmt = view.line === "pct" ? (v: number) => pct(v, 1) : view.line === "gain" ? signed : money, mark = view.line === "pct" ? (v: number) => pctPlain(v, 0) : (v: number) => inrCompact(v);
  const period = (r: HoldRow) => (d ? changeOver(history, r, d.days) : null);
  const long = d ? (Date.parse(d.days[d.days.length - 1]) - Date.parse(d.days[0])) / 86_400_000 : 365, over = { place: 0, full: holdFull(view.color, long) };
  const colour = view.color === "period" ? `Change over ${spanName(span).toLowerCase()}` : HOLD_COLORS.find((o) => o.value === view.color)!.label;
  const cells = holdBlocks(rows, view, rate, session, period);
  const link = (id: string, r: HoldRow) => (view.group === "sector" ? `?sec=${encodeURIComponent(id)}&group=none` : view.group === "acct" ? `?acct=${encodeURIComponent(id)}&group=none` : view.group === "market" ? `?mkt=${marketOf(r)}&group=none`
    : !r.kind || r.kind === "stock" ? `/research/${marketOf(r)}/${encodeURIComponent(r.symbol)}` : `?show=list&q=${encodeURIComponent(r.symbol)}`);
  const blocks = cells.map((b): Block => {
    const v = view.color === "day" ? b.day : view.color === "period" ? b.period : b.gain, one = view.group === "none", r = b.rows[0];
    return { id: b.id, name: b.name, href: link(b.id, r), size: b.size, value: v, lines: [v == null ? (b.rows.every((x) => x.price == null) ? "No price yet" : view.color === "gain" ? "No buy price" : "No figure") : pct(v, 1), pctPlain(b.share, 1)], foot: one ? undefined : `${b.rows.length} holding${b.rows.length === 1 ? "" : "s"}`,
      facts: [...(one ? [["Company", b.full] as [string, string]] : [["Holdings", b.rows.map((x) => x.symbol).join(", ")] as [string, string]]), ["Worth", inr(b.worth)], ["Share", pctPlain(b.share, 1)], ["Gain since bought", b.gain == null ? "–" : pct(b.gain, 1)], ["Last session", b.day == null ? "–" : pct(b.day, 2)],
        ...(b.period == null ? [] : [[`Over ${spanName(span).toLowerCase()}`, pct(b.period, 1)] as [string, string]]), ...(one ? [["Sector", r.sector], ["Account", accountOf(r)]] as [string, string][] : [])] };
  });
  const sectors = useMemo(() => holdBlocks(rows, { group: "sector", size: "value" }, rate, session, () => null), [rows, rate, session]);
  const others = d ? d.drawn - d.traded : 0, missing = rows.filter((r) => worthOf(r, rate) != null).length - (d?.drawn ?? 0);
  const made = !d ? null : [d.traded === 0 ? "Drawn as if today's shares were held on every day: a holdings file has no buy dates." : others === 0 ? "Drawn from the days your uploaded trades bought and sold on."
    : `${d.traded} of ${d.drawn} follow the days your uploaded trades bought on; the rest are drawn as if held on every day, since a holdings file has no buy dates.`,
    missing > 0 ? `${missing} with no buy price or no past prices ${missing === 1 ? "is" : "are"} left out.` : ""].filter(Boolean).join(" ");
  const figs: { k: string; v: ReactNode; cls?: string }[] = [
    { k: "Money put in", v: inr(own.invested) },
    { k: own.dayName, v: own.day == null ? "–" : <>{signed(own.day)} <small>({pct(own.day_pct, 2)})</small></>, cls: tone(own.day) },
    { k: "In gain", v: t.priced ? `${t.up} of ${t.priced}` : "–" },
    { k: spanName(span) === "Every day held" ? "Over the days drawn" : `Over ${spanName(span).toLowerCase()}`, v: run ? pct(run.change, 1) : "–", cls: run ? tone(run.change) : undefined },
    { k: `${(against ?? index[0])?.name ?? "The index"} then`, v: twinRun == null ? "–" : pct(twinRun, 1), cls: tone(twinRun) },
    { k: "Worst fall", v: run ? pct(run.fall, 1) : "–", cls: run ? tone(run.fall) : undefined },
    { k: "The five largest", v: t.top5 == null ? "–" : pctPlain(t.top5, 0) },
  ];
  return (
    <Card label="What you hold" className="viz-card viz-hero hm-page" testId="holdings-picture">
      <div className="viz-hero-top">
        <div className="viz-hero-side hold-side">
          <div><span className="k-stat-k">{narrowed ? `Value of ${rows.length === 1 ? "this one" : `these ${rows.length}`}` : "Current value"}</span>
            <p className="viz-big" data-testid="holdings-value">{inr(own.value)}</p>
            <p className="hold-gain">{own.pnl == null ? <span className="k-muted">No gain or loss without a buy price</span> : <><b className={tone(own.pnl)}>{signed(own.pnl)}</b> <Delta value={own.pnl}>{pct(own.pnl_pct)}</Delta></>}</p>
            {own.pnlNote && <p className="k-note">{own.pnlNote}</p>}</div>
          <table className="viz-returns" aria-label="What you hold, in figures"><tbody>{figs.map((f) => <tr key={f.k}><th scope="row">{f.k}</th><td className={f.cls}>{f.v}</td></tr>)}</tbody></table>
          {notes}
        </div>
        <section className="viz-hero-main" aria-label="Value against money put in">
          <div className="viz-headline"><h2>{view.line === "value" ? (against ? `Value against the ${against.name}` : view.vs === "none" ? "Value" : "Value against money put in") : view.line === "gain" ? "Gain over the money put in" : "Gain on the money put in, in %"}</h2>
            <ViewControls>
              <Pick label="Show" value={view.line} fallback="value" onChange={(line) => set({ line })} options={HOLD_LINES} />
              <SpanPick label="Period" times={times} options={offeredRanges(times)} value={span} fallback="1y" onChange={(p) => set({ p })} testId="holdings-period" />
              <Pick label="Compare" value={against || view.vs === "none" ? view.vs : "in"} fallback="in" onChange={(vs) => set({ vs })} options={versus} />
            </ViewControls></div>
          <div className="hold-lines">
            {d && drawn ? <Lines days={d.days} lines={lines} fmt={fmt} mark={mark} base={view.line === "value" ? undefined : { value: 0 }} testId="holdings-lines" label={`Your holdings' ${view.line === "value" ? "value" : "gain"}, day by day`}
              facts={(i) => <><span>Money put in <strong>{inr(d.cost[i])}</strong></span><span className={signCls(d.value[i] - d.cost[i], "")}>{signed(d.value[i] - d.cost[i])}</span></>} />
              : history || failed ? <EmptyState title="No past days to draw yet">{failed ? "The daily closes couldn't be read just now. Everything else here is as usual." : "The daily closes of what you hold aren't in yet. They are stored after each session."}</EmptyState>
                : <PictureWait high={300} label="Reading the days" />}
          </div>
          <p className="k-note hold-made" data-testid="holdings-made">{made ?? " "}</p>
        </section>
      </div>
      <section className="viz-part hold-own" aria-label="What you own">
        <div className="viz-headline"><h2>What you own</h2>
          <ViewControls label="How the blocks are drawn">
            <Pick label="Size by" value={view.size} fallback="value" onChange={(size) => set({ size })} options={HOLD_SIZES} />
            <Pick label="Colour by" value={view.color} fallback="gain" onChange={(color) => set({ color })} options={HOLD_COLORS} />
            <Pick label="Group by" value={view.group} fallback="none" onChange={(group) => set({ group })} options={HOLD_GROUPS} />
          </ViewControls></div>
        <BlockMap blocks={blocks} over={over} high={[blocks.length > 6 ? 300 : 220, blocks.length > 6 ? 420 : 300]} testId="holdings-map" label={`${blocks.length} ${view.group === "none" ? "holdings" : "groups of holdings"} by ${view.size === "value" ? "value" : view.size === "invested" ? "money put in" : "name"}, coloured by: ${colour.toLowerCase()}`} />
        <TreemapLegend color="change" period={over} title={colour} />
      </section>
      {/* only while filters leave some of them: all of them are "By sector" below, each with its value (said once) */}
      {narrowed && sectors.length > 0 && <section className="viz-part" aria-label="Sectors">
        <div className="viz-headline"><h2>By sector, of these</h2><span className="k-note">Share of the value{phone ? "" : ", at cost where there is no price"}</span></div>
        <ShareBars label="Your sectors by share of the value" testId="holdings-sectors" rows={sectors.map((s) => ({ id: s.id, name: s.id, share: s.share, text: pctPlain(s.share, 1), facts: `${s.id}: ${inr(s.worth)}, ${s.rows.length} holding${s.rows.length === 1 ? "" : "s"}`, href: `?sec=${encodeURIComponent(s.id)}` }))} />
      </section>}
    </Card>
  );
}
