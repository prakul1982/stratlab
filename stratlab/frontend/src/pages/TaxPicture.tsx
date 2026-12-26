import { Card, EmptyState } from "../components/kit";
import { FigureStrip, Key, Lanes, Pick, SplitBars, ViewControls, type Lane, type StripFigure } from "../components/viz";
import { dateOnly, inr, inrCompact, signTone } from "../lib/format";
import { fundName } from "../lib/myFunds";
import { daysHeld, drawn, gainBars, longFrom, TAX_DRAW, TAX_GROUPS, TAX_SORTS, TAX_TONES, yearScale, type TaxBucket, type TaxLook, type TaxSale } from "../lib/taxPicture";

const signed = (v: number) => `${v > 0 ? "+" : ""}${inr(v)}`;
/** A tax year drawn (Release 246): its figures, what each rate's gains are made of, and every sale from the day it was bought to the day it was sold. Every sale's
 * figures are in the list under it. */
export function SalesPicture({ label, fy, figures, buckets, losses, rows, all, brokers, view: f, set, name, special, clear }: { label: string; fy: number; figures: StripFigure[]; buckets: TaxBucket[]; losses: TaxBucket[];
  /** the sales the filters leave, in order */ rows: TaxSale[]; /** the year's sales in all */ all: number; brokers: boolean; view: TaxLook; set: (p: Partial<TaxLook>) => void; name: (key: string) => string;
  /** a unit with a rule of its own for when it is long-term */ special: (key: string) => boolean; clear: () => void }) {
  const bars = gainBars(buckets, losses), n = drawn(f.draw, rows.length), some = rows.slice(0, n), scale = yearScale(some, fy), byGain = f.tone === "gain";
  const groupOf = (r: TaxSale) => (f.group === "stock" ? name(r.key) : f.group === "term" ? (r.term === "LT" ? "Long-term" : "Short-term") : f.group === "broker" ? r.broker ?? "Broker not known" : undefined);
  const order = [...new Set(some.map(groupOf))], put = f.group ? order.flatMap((g) => some.filter((r) => groupOf(r) === g)) : some;
  const lanes: Lane[] = put.map((r, i) => {
    const days = daysHeld(r), who = fundName(name(r.key)), lt = r.term === "LT";
    return { id: `${i}`, name: who, from: r.bought, to: r.sold, mark: longFrom(r, special(r.key)), group: groupOf(r), text: Math.abs(r.gain) >= 1e7 ? inrCompact(r.gain) : signed(r.gain), textTone: signTone(r.gain),
      tone: byGain ? (r.gain < 0 ? "down" : "up") : r.gain < 0 ? "down" : lt ? "ink" : "blue",
      say: `${who}: bought ${dateOnly(r.bought)}, sold ${dateOnly(r.sold)}, held ${days.toLocaleString("en-IN")} day${days === 1 ? "" : "s"}, ${lt ? "long-term" : "short-term"}, a ${r.gain < 0 ? "loss" : "gain"} of ${inr(Math.abs(r.gain))}` };
  });
  const steps = [...TAX_DRAW.filter((o) => o.value === "all" || Number(o.value) < rows.length)], fallback = rows.length > 20 ? "20" : "all", sum = rows.reduce((x, r) => x + r.gain, 0);
  const groups = brokers ? TAX_GROUPS : TAX_GROUPS.filter((g) => g.value !== "broker"), notch = lanes.some((l) => l.mark);
  return (
    <Card className="viz-card" label={`${label} in a picture`} testId="tax-picture">
      <FigureStrip label={`${label} in figures`} figures={figures} />
      {bars.length > 0 && <div className="viz-part"><div className="viz-headline"><h2>What the gains are taxed on</h2><span className="k-note">Every sale of {label}</span></div>
        <SplitBars rows={bars} label="Gains by rate" testId="tax-bars" /></div>}
      {all > 0 && <div className="viz-part">
        <div className="viz-headline"><h2>Each sale, from the day bought to the day sold</h2>
          {all > 1 && <ViewControls>
            <Pick label="Group by" value={groups.some((g) => g.value === f.group) ? f.group : ""} fallback="" options={groups} onChange={(group) => set({ group })} />
            <Pick label="Sort" value={f.sort} fallback="bought" options={TAX_SORTS} onChange={(sort) => set({ sort })} />
            <Pick label="Colour by" value={f.tone} fallback="term" options={TAX_TONES} onChange={(tone) => set({ tone })} />
            {rows.length > 1 && <Pick label="Draw" testId="tax-draw" value={n >= rows.length ? "all" : f.draw} fallback={fallback} options={steps} onChange={(draw) => set({ draw })} custom={{ kind: "number", unit: "sales", step: 1, min: 1, max: rows.length }} />}
          </ViewControls>}</div>
        {rows.length > 0 ? <>
          <Lanes rows={lanes} start={scale.from} end={scale.to} ticks={scale.ticks} band={[`${fy}-04-01`, `${fy + 1}-04-01`]} label={`Sales in ${label}`} testId="tax-lanes" />
          <Key items={[...(byGain ? [{ tone: "up" as const, text: "Sold at a gain", shape: "bar" as const }] : [...(put.some((r) => r.gain >= 0 && r.term === "LT") ? [{ tone: "ink" as const, text: "Long-term", shape: "bar" as const }] : []), ...(put.some((r) => r.gain >= 0 && r.term === "ST") ? [{ tone: "blue" as const, text: "Short-term", shape: "bar" as const }] : [])]),
            ...(put.some((r) => r.gain < 0) ? [{ tone: "down" as const, text: "Sold at a loss", shape: "bar" as const }] : [])]}>
            {[notch ? "The notch: the day it turned long-term" : "", n < rows.length ? `${n} of ${rows.length} sales drawn, all in the list below` : "", rows.length < all ? `These sales: ${signed(sum)} in all` : ""].filter(Boolean).join(". ")}</Key>
        </> : <EmptyState title="No sale matches these filters" action={{ label: "Clear filters", onClick: clear }}>Try another term, or another word.</EmptyState>}
      </div>}
    </Card>
  );
}
