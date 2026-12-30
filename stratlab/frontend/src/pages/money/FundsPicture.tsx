import { BoxRow, FigureTiles, Rows, ShareBoxes, SlimRow, SplitBar, SumRow, Tag, type SharePart } from "../../components/kit/blocks";
import { PairBars, pairScale, type Pair } from "../../components/money/PairBars";
import { Pick, ViewControls } from "../../components/viz";
import { dateOnly, inr, pct, pctPlain, signTone } from "../../lib/format";
import { aheadOf, besideOf, fundName, FUND_SORTS, FUND_VS, FUND_YEARS, gapWords, kindName, kinds, kindTints, partsBy, planOf, sumHolds, type Benches, type FundLine, type FundPart, type FundView } from "../../lib/myFunds";

/** A figure with no sign of a change: "9.1%", "−2.0%". */
const plain = (v: number, dp = 1) => pctPlain(v, dp).replace("-", "−");
const some = (n: number, one: string) => `${n} ${one}${n === 1 ? "" : "s"}`;
const periodOf = (years: string) => FUND_YEARS.find((y) => y.value === years)!.label;

export interface FundTotals { value: number; invested: number; gain: number; base: number; held: number; unknown: number; noNav: number }

/** Where you stand: what the schemes are worth is what was put in and the gain, when every one has a cost and a NAV; else the signs go and what is left out is said. */
export function FundsStand({ t, rows, narrowed, xirr, bench, failed, view: f }: { t: FundTotals; rows: FundLine[]; narrowed: boolean; xirr: string; bench: Benches | null; failed: boolean; view: FundView }) {
  const n = aheadOf(rows, f, (k) => bench?.schemes[k]), wait = !bench && !failed, own = f.vs !== "kind", sum = sumHolds(t, t.unknown, t.noNav), period = periodOf(f.years);
  return (
    <>
      <div className="mf-stand-box"><div className="mf-stand" data-testid="mf-stand">
        <SumRow label="Where you stand" parts={[
          { label: "Worth now", value: inr(t.value), note: `${narrowed ? "the ones picked, " : ""}in ${some(t.held, "scheme")}`, testId: "mf-worth" },
          { op: sum ? "=" : undefined, label: "You put in", value: inr(t.invested), note: "for the units you hold", testId: "mf-put" },
          { op: sum ? "+" : undefined, label: "Gain", value: inr(t.gain), tone: signTone(t.gain), note: t.base > 0 ? pct((t.gain / t.base) * 100) : undefined, testId: "mf-gain-now" }]} />
        <FigureTiles label="How they have done" cols={2} tiles={[
          { label: "Your yearly return", value: xirr, tone: xirr.startsWith("+") ? "up" : /^[−-]/.test(xirr) ? "down" : undefined, note: narrowed ? "a year, every scheme" : "a year, all schemes", testId: "mf-xirr" },
          { label: own ? "Ahead of their index" : "Ahead of their kind", value: wait ? "…" : n.of ? `${n.ahead} of ${n.of}` : "–", note: n.of || wait ? `over ${period}` : `no figures for ${period}`, testId: "mf-ahead" }]} />
      </div></div>
      {t.unknown > 0 && <SlimRow icon="warn" tint="orange" name={`${some(t.unknown, "scheme")} with units of no known cost`} testId="mf-no-cost">{t.unknown === 1 ? "It isn't" : "They aren't"} in what you put in or the gain, so these don't add up to what your funds are worth.</SlimRow>}
      {t.noNav > 0 && <SlimRow icon="warn" tint="orange" name={`${some(t.noNav, "scheme")} ${t.noNav === 1 ? "waits" : "wait"} for a NAV`} testId="mf-no-nav">Counted at cost from your statement, and left out of the gain.</SlimRow>}
    </>);
}

/** Each fund and its index: a box a fund, its two bars on the scale of them all, and how far ahead or behind it is in words. */
export function FundsBeside({ rows, all, bench, failed, view: f, set }: { rows: FundLine[]; /** every scheme of the files: a kind keeps its colour whatever is picked */ all: FundLine[]; bench: Benches | null; failed: boolean; view: FundView; set: (p: Partial<FundView>) => void }) {
  const of = (k: string) => bench?.schemes[k], own = f.vs !== "kind", tint = kindTints(all), period = periodOf(f.years), a = f.years === "1" ? "" : " a year";
  const line = rows.map((s) => {
    const b = of(s.key), g = besideOf(b, f.years, f.vs), mark = own ? b?.index ?? "Its index" : `The average of ${s.sub || "its kind"}`;
    const pair: Pair | null = g ? { id: s.key, bars: [{ name: "The fund", value: g.back, text: plain(g.back), tint: tint(kindName(s)) }, { name: mark, value: g.mark, text: plain(g.mark), tint: "grey" }] } : null;
    return { s, g, pair, mark, none: !bench && !failed ? "Its index is being read" : failed ? "The indices couldn't be read just now" : !b?.returns || !Object.keys(b.returns).length ? "Not in the published table, so it has no index here"
      : own && !b.index ? "No index is published for it" : `No figure for ${period} yet` };
  });
  const scale = pairScale(line.map((l) => l.pair));
  return (
    <>
      <ViewControls>
        <Pick label="Period" value={f.years} fallback="3" options={FUND_YEARS} onChange={(years) => set({ years })} />
        <Pick label="Compare with" value={f.vs} fallback="index" options={FUND_VS} onChange={(vs) => set({ vs })} />
        <Pick label="Sort" value={f.sort} fallback="value" options={FUND_SORTS} onChange={(sort) => set({ sort })} />
      </ViewControls>
      <Rows label={`Each scheme's ${period} return beside ${own ? "its index" : "funds of its kind"}`} scroll={rows.length > 4 ? 560 : undefined} testId="funds-beside">
        {line.map(({ s, g, pair, mark, none }) => { const w = g && gapWords(g.gap), name = fundName(s.name); return (
          <BoxRow key={s.key} testId="mf-pair" name={name} tags={w && <Tag tint={w.tint}>{w.text}</Tag>} below={pair && <PairBars pair={pair} scale={scale} label={`${name}: ${plain(g!.back)}${a} over ${period} against ${plain(g!.mark)} for ${own ? mark : "the average fund of its kind"}`} />}>{pair ? null : none}</BoxRow>); })}
      </Rows>
      <p className="k-note">{failed ? "The indices couldn't be read just now." : `Return${a} over ${period}, the fund's own record${bench?.date ? ` to ${dateOnly(bench.date)}` : ""}, whatever day you bought.`}</p>
    </>);
}

const box = (p: FundPart, tint: SharePart["tint"], class_?: boolean): SharePart => ({ id: p.id, name: p.name, value: p.value, text: inr(p.value), note: `${some(p.count, "scheme")}${class_ && p.broad && p.broad !== p.name ? `, ${p.broad}` : ""}`, tint });
const PLAN = { direct: "Direct", regular: "Regular", "": "Plan not in the name" } as const;
/** What you hold: by kind of fund, by class where a class has more than one kind, and how much of it is in regular plans. */
export function FundsHold({ rows, all, bench }: { rows: FundLine[]; all: FundLine[]; bench: Benches | null }) {
  const tint = kindTints(all), kind = kinds(rows).map((p) => box(p, tint(p.name), true)), broad = partsBy(rows, (s) => s.broad || "Other");
  const plan = partsBy(rows, (s) => PLAN[planOf(s, bench?.schemes[s.key]) as keyof typeof PLAN] ?? PLAN[""]).map((p) => box(p, p.name === "Direct" ? "green" : p.name === "Regular" ? "orange" : "grey"));
  if (!kind.length) return <p className="k-note">None of these has a value yet.</p>;
  return (
    <div className="mf-hold" data-testid="made-of">
      <SplitBar label="By kind of fund" parts={kind} /><ShareBoxes label="By kind of fund" parts={kind} cols={1} />
      {broad.length > 1 && kind.length > broad.length && <><h3 className="k-sub">By class</h3><SplitBar label="By class" parts={broad.map((p) => box(p, undefined))} thin /><ShareBoxes label="By class" parts={broad.map((p) => box(p, undefined))} cols={2} /></>}
      <h3 className="k-sub">Direct or regular plan</h3><SplitBar label="Direct or regular plan" parts={plan} thin /><ShareBoxes label="Direct or regular plan" parts={plan} cols={2} />
    </div>);
}
