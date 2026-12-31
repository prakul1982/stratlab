import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { api, ApiError } from "../lib/api";
import { arrowOf } from "../lib/format";
import { FLOW_KINDS, flowMatch, flowRows, type FlowKind, type FlowRow, type FlowStep } from "../lib/flows";
import { crore, dayName, spanLine, statusLine, whoColour, type CashPoint, type Summary } from "../lib/positioning";
import { TYPED, useViewState } from "../lib/viewState";
import { LineChart } from "../components/Charts";
import { Behind, BehindPart, CalmHead, cutSpan, filterChips, FilterBar, holdsOf, HowMade, isSpan, Lead, Pick, spanName, SpanPick } from "../components/viz";
import { FLOWS_ALLOWED, FLOWS_VIEW, FlowsPicture, flowsLead, LatestDay, latestLead, stepName } from "./FlowsPicture";
import { Card, DataTable, EmptyState, ErrorState, PlanNote, Signed, Skeleton, useRange, type Column } from "../components/kit";

/* /invest/flows (IA-1: Market today's Flows tab): what foreign portfolio investors (FII/FPI) and domestic institutions (DII)
 * bought and sold in India's cash market, from the exchange's provisional evening figures. The latest day for everyone;
 * every recorded day (a table and a chart) on the plan that has Positioning's history, as on Positioning. The same reads as
 * Positioning's cash card, so the two pages never disagree. Facts only. */

/** A crore figure with its sign and ▲/▼, in the kit's colours. */
function Net({ v }: { v: number | null | undefined }) {
  if (v == null) return <span className="k-muted">–</span>;
  const t = crore(v, true), a = arrowOf(v, t);
  return <Signed value={v}>{`${a ? `${a} ` : ""}${t}`}</Signed>;
}

const KINDS = FLOW_KINDS.map((k) => k.value);
const SIZES = [{ value: "0", label: "Any" }, { value: "1000", label: "₹1,000 cr or more" }, { value: "2500", label: "₹2,500 cr or more" }, { value: "5000", label: "₹5,000 cr or more" }, { value: "10000", label: "₹10,000 cr or more" }];
const ALLOWED = { ...FLOWS_ALLOWED, kind: KINDS, min: [...SIZES.map((x) => x.value), TYPED] };

export function FlowsPage() {
  const [s, setS] = useState<Summary | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [again, setAgain] = useState(0);
  const [hist, setHist] = useState<CashPoint[] | null | "error">(null);
  useEffect(() => {
    setError(null);
    api<Summary>("/trade/positioning?pcr=false").then(setS).catch((e) => setError(e instanceof ApiError ? e.message : "The flows couldn't be read."));
  }, [again]);
  const full = !!s?.full;
  useEffect(() => {
    if (!full) return;
    let live = true;
    api<{ points: CashPoint[] }>("/trade/positioning/history?kind=cash&range=all").then((r) => live && setHist(r.points)).catch(() => live && setHist("error"));
    return () => { live = false; };
  }, [full]);
  const all = useMemo(() => (Array.isArray(hist) ? hist.filter((p) => p.fii != null || p.dii != null) : []), [hist]);
  const times = useMemo(() => all.map((p) => p.day.slice(0, 10)), [all]);
  const rng = useRange("flows", times, "3m");
  const { view: v, set, reset } = useViewState("flows", FLOWS_VIEW, ALLOWED);
  // the stretch in the address wins over the one this device remembers, when the days reach it
  const range = isSpan(v.range, times) ? v.range : rng.value, usual = rng.options.some((o) => o.value === "3m") ? "3m" : "all";
  const shown = useMemo(() => cutSpan(all, range), [all, range]);
  const kind = v.kind as FlowKind, min = v.min, by = v.by as FlowStep, picked = kind !== "all" || min !== "0";
  const kept = useMemo(() => (picked ? shown.filter((p) => flowMatch(p, kind, min)) : shown), [shown, picked, kind, min]);
  const steps = useMemo(() => flowRows(kept, by), [kept, by]);
  const rows = useMemo(() => [...steps].reverse(), [steps]);
  const total = (k: "fii" | "dii" | "both") => rows.reduce((n, r) => n + (r[k] ?? 0), 0);
  const c = s?.cash;
  const cols: Column<FlowRow>[] = [
    { key: "d", header: by === "day" ? "Day" : by === "week" ? "Week" : "Month", rowHeader: true, cell: (r) => stepName(r, by), sortValue: (r) => r.day },
    ...(by === "day" ? [] : [{ key: "n", header: "Trading days", numeric: true, cell: (r: FlowRow) => r.days }]),
    { key: "f", header: "FII/FPI net", numeric: true, cell: (r) => <Net v={r.fii} />, sortValue: (r) => r.fii },
    { key: "i", header: "DII net", numeric: true, cell: (r) => <Net v={r.dii} />, sortValue: (r) => r.dii },
    { key: "b", header: "Both, net", numeric: true, cell: (r) => <Net v={r.both} />, sortValue: (r) => r.both },
    { key: "sf", header: "FII/FPI, added up", numeric: true, phone: false, cell: (r) => <Net v={r.sumF} />, sortValue: (r) => r.sumF },
    { key: "si", header: "DII, added up", numeric: true, phone: false, cell: (r) => <Net v={r.sumI} />, sortValue: (r) => r.sumI },
  ];
  const wait = hist === null;
  // one recorded day is no line yet: the day itself is said and drawn, as for a plan without the days
  const days = full && !(Array.isArray(hist) && all.length < 2);
  const day = c?.fii && c.dii ? [{ id: "fii", k: "FII/FPI", n: c.fii }, { id: "dii", k: "DII", n: c.dii }] : [];
  const dayCols: Column<(typeof day)[number]>[] = [
    { key: "k", header: "Who", rowHeader: true, cell: (r) => r.k },
    { key: "buy", header: "Bought", numeric: true, cell: (r) => crore(r.n.buy) },
    { key: "sell", header: "Sold", numeric: true, cell: (r) => crore(r.n.sell) },
    { key: "net", header: "Net", numeric: true, cell: (r) => <Net v={r.n.net} /> },
  ];
  const setRange = (r: string) => { if (!r.startsWith("c:")) rng.pick(r); set({ range: r }); };
  const holds = useMemo(() => holdsOf(all.flatMap((p) => [Math.abs(p.fii ?? 0), Math.abs(p.dii ?? 0)])), [all]);
  const chips = filterChips([{ label: "Time range", value: range === usual ? "" : range, options: [{ value: range, label: spanName(range) }], onRemove: () => setRange(usual) }, { label: "Days", value: v.kind, fallback: "all", options: FLOW_KINDS, onRemove: () => set({ kind: "all" }) }, { label: "Either side's net", value: v.min, fallback: "0", options: SIZES, unit: "₹ cr", onRemove: () => set({ min: "0" }) }]);
  return (
    <div className="k-page">
      <CalmHead eyebrow="Invest · Market today" title="Flows" info="What large investors bought and sold in Indian shares each day, as the exchanges publish it. Facts, not advice." infoLabel="About this page" />
      {error ? <ErrorState title="The flows couldn't be read" action={{ label: "Try again", onClick: () => setAgain((x) => x + 1) }}>{error}</ErrorState>
        : !s || !c ? <Card><Skeleton label="Reading the newest flows" /></Card>
        : (
          <>
            {/* Release 241: the picture and its filters first; every table the page has is a part under it (the calm rule). Foreign funds are FII/FPI, Indian funds DII */}
            {days ? <Lead testId="fl-lead" ready={!wait}>{flowsLead(kept, picked)}</Lead> : <Lead testId="fl-day" ready>{latestLead(c)}</Lead>}
            {full && (
              <FilterBar label="What to show" onReset={() => { rng.pick(usual); reset(["kind", "min", "range"]); }} chips={chips}>
                <SpanPick times={times} options={rng.options} value={range} fallback={usual} onChange={setRange} testId="fl-range" />
                <Pick label="Days" value={v.kind} fallback="all" options={FLOW_KINDS} onChange={(x) => set({ kind: x })} testId="fl-kind" />
                <Pick label="Either side's net" value={v.min} fallback="0" options={SIZES} custom={{ kind: "range", unit: "₹ cr", ...holds }} onChange={(x) => set({ min: x })} testId="fl-min" />
              </FilterBar>)}
            {days && <FlowsPicture points={Array.isArray(hist) ? kept : wait ? null : []} of={shown.length} rows={steps} view={v} set={set} picked={picked} off={hist === "error" ? "The recorded days couldn't be read just now." : undefined} />}
            <Behind page="flows" rows={[
              { id: "latest", open: "wide", testId: "flows-latest", name: c.as_of ? `The latest day: ${dayName(c.as_of)}` : "The latest day", what: "what each side bought and sold, and the net",
                csv: { name: "FII DII latest day", label: "FII and DII cash market, the latest day", columns: dayCols, rows: day },
                body: () => (
                  <BehindPart label="The latest day">
                    {day.length ? <LatestDay cash={c} /> : <p className="k-small k-muted">{statusLine(c, "cash numbers")}</p>}
                  </BehindPart>) },
              full && { id: "days", open: "wide", testId: "flows-days", name: `Every recorded ${by}`, count: wait || hist === "error" ? null : rows.length, what: "each side's net, both together, and added up",
                csv: { name: "FII DII flows by day", label: "FII and DII net buying by day", columns: cols, rows },
                body: () => (
                  <BehindPart label="Every recorded day" info={`The exchange shows only its latest day, so the days start when StratLab began reading them${s.coverage?.cash ? `: ${spanLine(s.coverage.cash)}` : ""}.`}>
                    {hist === null ? <Skeleton label="Reading the recorded days" />
                      : hist === "error" ? <ErrorState title="The recorded days couldn't be read">Try again in a minute.</ErrorState>
                      : !all.length ? <EmptyState title="No days recorded yet">The first day appears after the exchange's next evening figures.</EmptyState>
                      : (
                          <DataTable label="FII and DII net buying by day" columns={cols} rows={rows} rowKey={(r) => r.day} empty="No recorded day matches these filters."
                            foot={{ d: `${rows.length} ${by}${rows.length === 1 ? "" : "s"}, total`, f: <Net v={total("fii")} />, i: <Net v={total("dii")} />, b: <Net v={total("both")} /> }} />
                      )}
                  </BehindPart>) },
              full && shown.length >= 2 && { id: "lines", icon: "line", tint: "blue", testId: "flows-lines", name: "Each day as two lines", what: `the net of ${shown.length} days, foreign funds beside Indian funds`,
                body: () => (
                  <BehindPart label="Each day as two lines">
                    <LineChart lines={[{ values: shown.map((p) => p.fii), color: whoColour("fii"), width: 2, label: "FII/FPI" },
                      { values: shown.map((p) => p.dii), color: whoColour("dii"), width: 2, label: "DII" }]}
                      labels={shown.map((p) => dayName(p.day))} times={shown.map((p) => p.day.slice(0, 10))} x={shown.map((p) => Date.parse(`${p.day.slice(0, 10)}T00:00:00Z`))} ranges={false} legend format={(v) => crore(v, true)} signedTip
                      axisFormat={(v) => crore(v)} baseline={0} height={220} ariaLabel="FII and DII net cash market flows by day" />
                  </BehindPart>) },
              { id: "made", name: "How these figures are made", what: "provisional figures, and who the two sides are", body: () => (
                <HowMade>
                  <p>What foreign and domestic institutions bought and sold in India's cash market, in ₹ crore: the exchange's provisional figures, published each trading evening. Final numbers can differ a little.</p>
                  <p>Foreign funds are foreign portfolio investors (FII/FPI). Indian funds are domestic institutions (DII): mutual funds, insurers, banks and pension funds.</p>
                </HowMade>) },
            ]} />
            {/* LIVE9A-018, and under the day it speaks of (30 Dec 2026: it stood between the sentence and the day): the lock said once, here, as the page's own plan note (the banner over the page said it a second time and
                arrived after the figures, moving the page: CLS 0.277) */}
            {!full && <div data-testid="flows-locked"><PlanNote>Each recorded day's FII and DII net buying, as a table and a chart, is on the {s.plan_needed} plan, as on Positioning. The latest day above is on every plan.</PlanNote></div>}
            <p className="k-note">FII futures and options positions, PCR and India VIX are on <Link className="link" to="/trade/positioning">Positioning</Link> (Trade › F&amp;O desk). Facts, not advice.</p>
          </>
        )}
    </div>
  );
}
