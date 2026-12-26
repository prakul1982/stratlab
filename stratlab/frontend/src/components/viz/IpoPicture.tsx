import { useMemo, useState, type CSSProperties, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { fmtDate, pct, price } from "../../lib/format";
import type { IpoRow, Market } from "../../lib/ipo";
import { bandText, expectedText, minText, sharesText, sizeText, spanText, timesText } from "../../lib/ipoText";
import { dayIso, dayNo, ipoTimeline, listedMoves, movesFacts, shortName, type IpoView, type Row, type Timeline } from "../../lib/ipoView";
import { moveScale, type Scale } from "../../lib/viz";
import { Card, EmptyState } from "../kit";
import { Key, Pick, Scroller, Spread, ViewControls, type SpreadItem } from "./index";
import "./ipoPicture.css";

const at = (d: number, from: number, to: number) => `${((d - from) / (to + 1 - from)) * 100}%`;
const pageOf = (r: IpoRow) => `/invest/ipos/${encodeURIComponent(r.id)}`;
const listedOn = (r: IpoRow) => r.listing ?? r.priced;
/** One figure for a price: the issue's own, else the top of its band. */
const ask = (r: IpoRow) => bandText({ ...r, low: undefined, high: r.high ?? r.low });

/** What an issue's row says under the pointer, or once its name is reached by the keyboard. */
function Facts({ r, m }: { r: IpoRow; m: Market }) {
  const p = r.perf;
  return (
    <div className="viz-tip ipo-tip" role="status">
      <b>{r.name}</b>
      {m === "US" ? <span>{r.expected ? `Expected to price ${fmtDate(r.expected)}` : `Priced ${fmtDate(r.priced)}`}</span> : <>
        <span>Bidding {spanText(r.open, r.close)}</span><span>Allotment {expectedText(r.allotment, r.allotment_expected)}</span><span>{r.stage === "listed" ? "Listed" : "Lists"} {expectedText(r.listing, r.listing_expected)}</span></>}
      <span>{bandText(r)} a share, issue of {sizeText(r)}</span>
      {r.lot != null && <span>Lot {sharesText(r.lot)} shares, smallest bid {minText(r)}</span>}
      {m === "US" && r.shares != null && <span>{sharesText(r.shares, "US")} shares</span>}
      {r.sub_times != null && <span>Bid for {timesText(r.sub_times)}</span>}
      {p?.listing_price != null && <span>First trade {price(p.listing_price, r.currency, 2)}{p.listing_change_pct != null && `, ${pct(p.listing_change_pct)}`}</span>}
      {p?.latest != null && <span>{price(p.latest, r.currency, 2)} at the close of {fmtDate(p.latest_date, { year: false })}{p.change_pct != null && `, ${pct(p.change_pct)}`}</span>}
    </div>
  );
}

/** One issue: its name, its line of the picture, its figures; all of it opens the issue's own page. */
function Issue({ r, m, sub, line, children }: { r: IpoRow; m: Market; sub: ReactNode; line: ReactNode; children: ReactNode }) {
  const [on, setOn] = useState(false);
  return (
    <li data-row={r.id} data-stage={r.stage} onPointerEnter={(e) => e.pointerType === "mouse" && setOn(true)} onPointerLeave={() => setOn(false)}>
      <span className="ipo-who"><Link to={pageOf(r)} aria-label={r.name} onFocus={(e) => e.currentTarget.matches(":focus-visible") && setOn(true)} onBlur={() => setOn(false)}>{shortName(r.name)}</Link><small>{sub}</small></span>
      <span className="ipo-run" aria-hidden="true">{line}</span>
      <span className="ipo-size">{children}</span>
      {on && <Facts r={r} m={m} />}
    </li>
  );
}

const STAGES = { upcoming: "Upcoming", open: "Open now", closed: "Closed, waiting to list" } as const;
/** The stages with a day still to come, one under the other on one run of days: bidding as a bar, the allotment as a ring, the listing as a diamond. */
function Now({ t, market, today }: { t: Timeline; market: Market; today: string }) {
  const now = dayNo(today), india = market === "IN", top = Math.max(...Object.values(t.parts).flat().map((x) => x.r.sub_times ?? 0), 1);
  const back = (
    <span className="ipo-back">
      {t.weekends.map(([a, b]) => <i key={a} style={{ left: at(a, t.from, t.to), width: `${((b - a + 1) / (t.to + 1 - t.from)) * 100}%` }} />)}
      <u style={{ left: at(now + 0.5, t.from, t.to) }} />
    </span>);
  const line = (x: Row) => {
    const a = x.open != null ? Math.max(t.from, x.open) : null, b = x.close != null ? Math.min(t.to, x.close) : null, end = x.end != null && x.end <= t.to && x.end >= t.from ? x.end : null;
    return (
      <>
        {back}
        {b != null && end != null && <s style={{ left: at(b + 1, t.from, t.to), width: `${(Math.max(0, end - b - 0.5) / (t.to + 1 - t.from)) * 100}%` }} />}
        {a != null && b != null && b >= a && <em style={{ left: at(a, t.from, t.to), width: `${((b - a + 1) / (t.to + 1 - t.from)) * 100}%` }} />}
        {x.allot != null && x.allot >= t.from && x.allot <= t.to && <i className="ring" style={{ left: at(x.allot + 0.5, t.from, t.to) }} />}
        {end != null && <i className={x.r.listing_expected || x.r.expected ? "mark soft" : "mark"} style={{ left: at(end + 0.5, t.from, t.to) }} />}
        {x.open == null && x.end == null && <b>No dates yet</b>}
      </>);
  };
  return (
    <div className="ipo-now" data-market={market} data-testid="ipo-timeline">
      <div className="ipo-axis" aria-hidden="true">
        <span />
        <span className="ipo-days">
          {t.mondays.filter((d) => d - now > 1 || now - d > 3).map((d) => <i key={d} className={Math.abs(d - now) < 5 ? "near" : undefined} style={{ left: at(d, t.from, t.to) }}>{fmtDate(dayIso(d), { year: false })}</i>)}
          <b style={{ left: at(now + 0.5, t.from, t.to) }}>Today</b>
        </span>
      </div>
      {(Object.keys(STAGES) as (keyof typeof STAGES)[]).filter((k) => t.parts[k].length).map((k) => (
        <section key={k} data-part={k} aria-label={`${india ? STAGES[k] : k === "closed" ? "Priced, trading next" : STAGES[k]}, ${t.parts[k].length}`}>
          <header><h2>{india ? STAGES[k] : k === "closed" ? "Priced, trading next" : STAGES[k]} <b>{t.parts[k].length}</b></h2><span className="ipo-run" aria-hidden="true">{back}</span><span>{!india ? "Size, shares" : k === "upcoming" ? "Size, smallest bid" : "Size, times bid for"}</span></header>
          <ul className="ipo-rows">
            {t.parts[k].map((x) => {
              const r = x.r;
              return (
                <Issue key={r.id} r={r} m={market} line={line(x)} sub={`${ask(r) === "–" ? "No price yet" : `${ask(r)} a share`}${r.segment === "sme" ? ", SME" : ""}`}>
                  <b>{sizeText(r)}</b>
                  {!india ? <small>{r.shares != null ? sharesText(r.shares, "US") : ""}</small> : k === "upcoming" ? <small>{r.min_amount != null ? price(r.min_amount, r.currency, 0) : "Not given"}</small>
                    : r.sub_times != null ? <span className="ipo-bid" style={{ "--b": Math.max(0.05, Math.sqrt(r.sub_times / top)) } as CSSProperties}><i aria-hidden="true" /><span>{r.sub_times < 10 ? r.sub_times.toFixed(1) : Math.round(r.sub_times)}x</span></span>
                      : <small>Not given</small>}
                </Issue>);
            })}
          </ul>
        </section>))}
    </div>
  );
}

/** One listed issue's line: from its issue price to its latest close, on the same scale as the circles over it, its first trade a ring. */
function Since({ r, s }: { r: IpoRow; s: Scale }) {
  const p = r.perf, X = (v: number) => ((Math.max(s.min, Math.min(s.max, v)) - s.min) / (s.max - s.min)) * 100, zero = X(0), v = p?.change_pct;
  if (v == null) return <><u style={{ left: `${zero}%` }} /><b>{p?.latest != null ? `Issue price not published, band ${bandText(r)}` : p?.listing_price != null ? "First close to come" : "No price read yet"}</b></>;
  return (
    <>
      <u style={{ left: `${zero}%` }} />
      <em data-tone={v > 0 ? "up" : v < 0 ? "down" : "flat"} style={{ left: `${Math.min(zero, X(v))}%`, width: `${Math.max(0.4, Math.abs(X(v) - zero))}%` }} />
      {p?.listing_change_pct != null && <i className="ring" style={{ left: `${X(p.listing_change_pct)}%` }} />}
    </>);
}

/** The listed ones: how each trades against its issue price, a circle each, and all of them newest first on the same scale. */
function Listed({ rows, market, view, set }: { rows: IpoRow[]; market: Market; view: IpoView; set: (p: Partial<IpoView>) => void }) {
  const xs = useMemo(() => listedMoves(rows, view.place), [rows, view.place]);
  const f = movesFacts(xs), scale = useMemo(() => moveScale(xs.map((x) => x.value)), [xs]), rest = rows.length - xs.length;
  const newest = useMemo(() => [...rows].sort((a, b) => (listedOn(b) ?? "").localeCompare(listedOn(a) ?? "") || (b.size ?? 0) - (a.size ?? 0)), [rows]);
  const items: SpreadItem[] = useMemo(() => xs.map(({ r, value }) => ({
    id: r.id, at: value, size: view.circle === "size" ? r.size || (market === "US" ? 1e7 : 10) : 1, tone: value > 0 ? "up" : value < 0 ? "down" : "flat", name: r.name, short: r.symbol, href: pageOf(r),
    facts: [
      r.perf?.change_pct != null && `${pct(r.perf.change_pct)} on the issue price now`, r.perf?.listing_change_pct != null && `${pct(r.perf.listing_change_pct)} at its first trade`,
      `Issued at ${r.price != null ? price(r.price, r.currency, Number.isInteger(r.price) && r.currency !== "USD" ? 0 : 2) : bandText(r)}${r.perf?.latest != null ? `, ${price(r.perf.latest, r.currency, 2)} at the close of ${fmtDate(r.perf.latest_date, { year: false })}` : ""}`,
      `Listed ${fmtDate(listedOn(r))}, raised ${sizeText(r)}`, r.sub_times != null && `Bid for ${timesText(r.sub_times)}`].filter(Boolean),
  })), [xs, view.circle, market]);
  const last = scale.ticks.length - 1;
  return (
    <div className="viz-part" data-testid="ipo-since">
      <div className="viz-headline">
        <h2 className="ipo-h">Listed <b>{rows.length}</b></h2>
        <ViewControls>
          <Pick label="Place by" value={view.place} fallback="now" onChange={(place) => set({ place })} options={[{ value: "now", label: "Latest close" }, { value: "first", label: "First trade" }]} />
          <Pick label="Circle" value={view.circle} fallback="size" onChange={(circle) => set({ circle })} options={[{ value: "size", label: "Money raised" }, { value: "same", label: "All the same" }]} />
        </ViewControls>
      </div>
      {xs.length > 1 && <>
        <p className="k-note" data-testid="ipo-since-line">{f.up} of {f.of} {view.place === "first" ? "opened above their issue price" : "trade above their issue price"}{f.mid != null && `. The middle one is ${pct(f.mid)}`}{view.circle === "size" && ". A bigger circle raised more"}.{rest > 0 && ` The other ${rest} ${rest === 1 ? "has" : "have"} no price or no issue price on file yet, so ${rest === 1 ? "it is" : "they are"} only in the list.`}</p>
        <Spread items={items} testId="ipo-spread" min={scale.min} max={scale.max} height={170} big={34} mark={{ at: 0 }} label={`${f.of} listed issues by their change on the issue price: ${f.up} above it.`}
          ticks={scale.ticks.map((t, i) => ({ at: t, keep: t === 0, text: t === 0 ? "Issue price" : `${pct(t, 0)}${i === last && scale.over ? " or more" : ""}` }))} />
      </>}
      <div className="ipo-now ipo-listed" data-testid="ipo-newest">
        <header><h3>Newest first</h3><Key items={[{ tone: "up", shape: "bar", text: "Above its issue price" }, { tone: "down", shape: "bar", text: "Below it" }, { tone: "sand", shape: "ring", text: "First trade" }]} /><span>Latest close</span></header>
        <Scroller high={430} label="Listed issues, newest first">
          <ul className="ipo-rows">
            {newest.map((r) => (
              <Issue key={r.id} r={r} m={market} sub={`${fmtDate(listedOn(r), { year: false })}, ${sizeText(r)}${r.segment === "sme" ? ", SME" : ""}`} line={<Since r={r} s={scale} />}>
                <b>{r.perf?.latest != null ? price(r.perf.latest, r.currency, 2) : r.perf?.listing_price != null ? price(r.perf.listing_price, r.currency, 2) : "–"}</b>
                {r.perf?.change_pct != null && <span className="ipo-ch" data-tone={r.perf.change_pct > 0 ? "up" : r.perf.change_pct < 0 ? "down" : "flat"}>{pct(r.perf.change_pct, 1)}</span>}
              </Issue>))}
          </ul>
        </Scroller>
      </div>
    </div>
  );
}

/** The IPOs page's picture, split by stage: what is coming, open and waiting to list on one run of days, then the listed ones against their issue price.
 * `show`: one stage alone, or "all". `empty`: what a stage with nothing in it says. */
export function IpoPicture({ tabs, market, today, view, set, show, empty }: { tabs: Record<"open" | "upcoming" | "closed" | "listed", IpoRow[]>; market: Market; today: string; view: IpoView; set: (p: Partial<IpoView>) => void; show: string;
  empty: { title: string; text: string } }) {
  const on = (k: keyof typeof tabs) => (show === "all" || show === k ? tabs[k] : []);
  const t = useMemo(() => ipoTimeline({ upcoming: on("upcoming"), open: on("open"), closed: on("closed") }, today, view.order), [tabs, today, view.order, show]); // eslint-disable-line react-hooks/exhaustive-deps
  const n = t.parts.upcoming.length + t.parts.open.length + t.parts.closed.length, listed = on("listed"), india = market === "IN";
  return (
    <Card className="viz-card" label="IPOs at a glance" testId="ipo-picture">
      {n > 0 && <div className="viz-part">
        <Now t={t} market={market} today={today} />
        <div className="ipo-foot">
          <Key items={india ? [t.parts.upcoming.length > 0 && { tone: "blue" as const, shape: "bar" as const, text: "Opens for bids next" }, t.parts.open.length > 0 && { tone: "ink" as const, shape: "bar" as const, text: "Open for bids now" }, t.parts.closed.length > 0 && { tone: "flat" as const, shape: "bar" as const, text: "Bidding over" },
            { tone: "sand" as const, shape: "ring" as const, text: "Allotment" }, { tone: "up" as const, shape: "mark" as const, text: "Lists (lighter: the expected day)" }].filter((x) => !!x) : [{ tone: "up", shape: "mark", text: "Prices (lighter: the expected day)" }]} />
          {n > 1 && <ViewControls label="How the rows are ordered"><Pick label="Order by" value={view.order} fallback="size" onChange={(order) => set({ order })}
            options={[{ value: "size", label: "Largest" }, { value: "opens", label: india ? "Opens first" : "Prices first" }, { value: "lists", label: "Lists first" }, { value: "bids", label: "Most bid for" }].filter((o) => india || (o.value !== "lists" && o.value !== "bids"))} /></ViewControls>}
        </div>
      </div>}
      {listed.length > 0 && <Listed rows={listed} market={market} view={view} set={set} />}
      {!n && !listed.length && <div className="viz-part"><EmptyState title={empty.title}>{empty.text}</EmptyState></div>}
    </Card>
  );
}
