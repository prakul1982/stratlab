import { type ReactNode } from "react";
import { Card, EmptyState } from "../../components/kit";
import { Dumbbells, FigureStrip, Key, MadeOf, Pick, ViewControls, type DumbbellPair } from "../../components/viz";
import { dateOnly, inr, pct, pctPlain, signTone } from "../../lib/format";
import { aheadOf, besideOf, FUND_SIZES, FUND_SORTS, FUND_VS, FUND_YEARS, fundName, kinds, sums, type Benches, type FundLine, type FundView } from "../../lib/myFunds";

/** A figure with no sign of a change: "9.1%", "−2.0%". */
const plain = (v: number, dp = 1) => pctPlain(v, dp).replace("-", "−");

/** The schemes left by the filters, drawn (Release 246): their value against what was put in, each one's published yearly return beside the index it is measured
 * against, and what kinds of fund the money is in. The list with every figure is under it. */
export function FundsPicture({ rows, whole, xirr, navWhen, bench, failed, view: f, set, notes, clear }: { rows: FundLine[]; /** every scheme held is shown: the totals are the server's own */ whole: { value: number; invested: number; gain: number; base: number; held: number } | null;
  xirr: string; navWhen: string | null; bench: Benches | null; failed: boolean; view: FundView; set: (p: Partial<FundView>) => void; notes?: ReactNode; clear: () => void }) {
  const t = whole ?? sums(rows), of = (key: string) => bench?.schemes[key], wait = !bench && !failed, period = FUND_YEARS.find((y) => y.value === f.years)!.label, own = f.vs !== "kind";
  const n = aheadOf(rows, f, of), top = Math.max(0, ...rows.map((s) => (f.size === "invested" ? s.invested : s.value) ?? 0));
  const share = kinds(rows), a = own ? "its index" : "funds of its kind";
  const pairs: DumbbellPair[] = rows.map((s) => {
    const b = of(s.key), g = besideOf(b, f.years, f.vs), mark = own ? b?.index : b ? `The average of ${s.sub || "its kind"}` : null, big = (f.size === "invested" ? s.invested : s.value) ?? 0;
    return { id: s.key, name: fundName(s.name), note: wait ? "Its index is being read" : mark ?? "No index published for it", value: g?.back ?? null, mark: g?.mark ?? null, size: f.size === "same" || !top ? 0.4 : Math.sqrt(big / top),
      text: g ? `${pct(g.gap, 1)}${f.years === "1" ? "" : " a year"}` : "", none: b?.returns && Object.keys(b.returns).length ? `No figure for ${period}` : "Not in the published table",
      say: g ? `${fundName(s.name)}: ${plain(g.back, 1)}${f.years === "1" ? "" : " a year"} over ${period} against ${plain(g.mark, 1)} for ${own ? b!.index ?? "its index" : "the average fund of its kind"}, ${plain(Math.abs(g.gap), 1)}${f.years === "1" ? "" : " a year"} ${g.gap < 0 ? "behind" : "ahead"}` : "" };
  });
  if (!rows.length) return <Card className="viz-card" testId="funds-mine"><div className="viz-part"><EmptyState title="No scheme matches these filters" action={{ label: "Clear filters", onClick: clear }}>Try another kind of fund, or another word.</EmptyState></div></Card>;
  return (
    <Card className="viz-card" label="Your schemes, drawn" testId="funds-mine">
      <FigureStrip label="Your funds in figures" figures={[
        { label: "Current value", value: inr(t.value), note: navWhen ? `At the NAV of ${navWhen}` : "No NAV yet" },
        { label: "Put in", value: inr(t.invested), note: "What the units you hold cost" },
        { label: "Gain", value: inr(t.gain), tone: signTone(t.gain), note: t.base > 0 ? pct(t.gain / t.base * 100) : "–" },
        { label: "XIRR, all schemes", value: xirr, tone: xirr.startsWith("+") ? "up" : /^[−-]/.test(xirr) ? "down" : undefined, note: "Your own yearly return" },
        { label: own ? "Ahead of their index" : "Ahead of their kind", value: wait ? "…" : n.of ? `${n.ahead} of ${n.of}` : "–", note: n.of || wait ? `Over ${period}` : `No figures for ${period}` },
      ]} />
      <div className="viz-part">
        <div className="viz-headline"><h2>{f.years === "1" ? "Return over a year" : "Return a year"}, each scheme and {own ? "its index" : "its kind"}</h2>
          <ViewControls>
            <Pick label="Period" value={f.years} fallback="3" options={FUND_YEARS} onChange={(years) => set({ years })} />
            <Pick label="Sort" value={f.sort} fallback="value" options={FUND_SORTS} onChange={(sort) => set({ sort })} />
            <Pick label="Size by" value={f.size} fallback="value" options={FUND_SIZES} onChange={(size) => set({ size })} />
            <Pick label="Compare with" value={f.vs} fallback="index" options={FUND_VS} onChange={(vs) => set({ vs })} />
          </ViewControls></div>
        <Dumbbells rows={pairs} wait={wait} format={(v) => plain(v, 0)} label={`Each scheme's ${period} return beside ${a}`} testId="funds-beside" />
        <Key items={[{ tone: "up", text: own ? "Beat its index" : "Ahead of its kind" }, { tone: "down", text: "Trailed it" }, { tone: "ink", text: own ? "The index" : "The average", shape: "bar" }]}>
          {failed ? "The indices couldn't be read just now." : <>The fund's own record{bench?.date ? ` to ${dateOnly(bench.date)}` : ""}, whatever day you bought{f.size === "same" ? "" : `. A bigger dot: ${f.size === "invested" ? "more put in" : "worth more"}`}</>}</Key>
        {notes}
      </div>
      <MadeOf title="By kind of fund" note="Share of the value" parts={share} />
    </Card>
  );
}
