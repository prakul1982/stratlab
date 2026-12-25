import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { fmtDate, monthLong, pct, price } from "../../lib/format";
import type { IpoRow, Market } from "../../lib/ipo";
import { bandText, expectedText, minText, sharesText, sizeText, spanText, timesText } from "../../lib/ipoText";
import { dayIso, ipoTimeline, listedMoves, movesFacts, shortName, stageLine, type IpoView, type Row } from "../../lib/ipoView";
import { moveScale } from "../../lib/viz";
import { Card, ScrollList } from "../kit";
import { Key, Pick, Spread, ViewControls, type SpreadItem } from "./index";
import "./ipoPicture.css";

const at = (d: number, from: number, to: number) => `${((d - from) / (to + 1 - from)) * 100}%`;

function Facts({ x, m }: { x: Row; m: Market }) {
  const r = x.r;
  return (
    <div className="viz-tip ipo-tip" role="status">
      <b>{r.name}</b>
      {m === "US" ? <span>{r.expected ? `Expected to price ${fmtDate(r.expected)}` : `Priced ${fmtDate(r.priced)}`}</span> : <>
        <span>Bidding {spanText(r.open, r.close)}</span><span>Allotment {expectedText(r.allotment, r.allotment_expected)}</span><span>Lists {expectedText(r.listing, r.listing_expected)}</span></>}
      <span>{bandText(r)} a share, issue of {sizeText(r)}</span>
      {r.lot != null && <span>Lot {sharesText(r.lot)} shares, smallest bid {minText(r)}</span>}
      {m === "US" && r.shares != null && <span>{sharesText(r.shares, "US")} shares</span>}
      {r.sub_times != null && <span>Bid for {timesText(r.sub_times)}</span>}
    </div>
  );
}

/** What is open, next and waiting to list, a row an issue on one run of days: the bidding days as a bar, the allotment as a ring, the listing as a diamond; its
 * size and how many times it was bid for at the end of the row. */
function Now({ rows, market, today, order }: { rows: IpoRow[]; market: Market; today: string; order: string }) {
  const [on, setOn] = useState<string | null>(null);
  const t = useMemo(() => ipoTimeline(rows, today, order), [rows, today, order]);
  if (!t) return null;
  const now = Math.round(Date.parse(`${today}T00:00:00Z`) / 864e5), top = Math.max(...t.rows.map((x) => x.r.sub_times ?? 0), 1);
  const back = (
    <span className="ipo-back" aria-hidden="true">
      {t.weekends.map(([a, b]) => <i key={a} style={{ left: at(a, t.from, t.to), width: `${((b - a + 1) / (t.to + 1 - t.from)) * 100}%` }} />)}
      <u style={{ left: at(now + 0.5, t.from, t.to) }} />
    </span>);
  return (
    <div className="ipo-now" data-market={market}>
      <div className="ipo-axis" aria-hidden="true">
        <span />
        <span className="ipo-days">
          {t.mondays.filter((d) => d - now > 1 || now - d > 3).map((d) => <i key={d} className={Math.abs(d - now) < 5 ? "near" : undefined} style={{ left: at(d, t.from, t.to) }}>{fmtDate(dayIso(d), { year: false })}</i>)}
          <b style={{ left: at(now + 0.5, t.from, t.to) }}>Today</b>
        </span>
        <span>{market === "IN" ? "Size, and times bid for" : "Size"}</span>
      </div>
      <ScrollList label="Issues open, next and waiting to list" testId="ipo-timeline">
        <ul className="ipo-rows">
          {t.rows.map((x) => {
            const r = x.r, a = x.open != null ? Math.max(t.from, x.open) : null, b = x.close != null ? Math.min(t.to, x.close) : null, end = x.end != null && x.end <= t.to && x.end >= t.from ? x.end : null;
            return (
              <li key={r.id} data-row={r.id} data-stage={r.stage} onPointerEnter={(e) => e.pointerType === "mouse" && setOn(r.id)} onPointerLeave={(e) => e.pointerType === "mouse" && setOn(null)} onPointerDown={(e) => e.pointerType !== "mouse" && setOn((v) => (v === r.id ? null : r.id))}>
                <span className="ipo-who"><Link to={`/invest/ipos/${encodeURIComponent(r.id)}`} title={r.name}>{shortName(r.name)}</Link>
                  <small>{bandText({ ...r, low: undefined, high: r.high ?? r.low })} a share{r.segment === "sme" ? ", SME" : ""}</small></span>
                <span className="ipo-run" aria-hidden="true">
                  {back}
                  {b != null && end != null && <s style={{ left: at(b + 1, t.from, t.to), width: `${(Math.max(0, end - b - 0.5) / (t.to + 1 - t.from)) * 100}%` }} />}
                  {a != null && b != null && b >= a && <em style={{ left: at(a, t.from, t.to), width: `${((b - a + 1) / (t.to + 1 - t.from)) * 100}%` }} />}
                  {x.allot != null && x.allot >= t.from && x.allot <= t.to && <i className="ring" style={{ left: at(x.allot + 0.5, t.from, t.to) }} />}
                  {end != null && <i className={r.listing_expected || r.expected ? "mark soft" : "mark"} style={{ left: at(end + 0.5, t.from, t.to) }} />}
                </span>
                <span className="ipo-size"><b>{sizeText(r)}</b>
                  {market === "IN" && (r.sub_times != null ? <span className="ipo-bid" style={{ ["--b" as string]: Math.max(0.05, Math.sqrt(r.sub_times / top)) }}><i aria-hidden="true" /><span>{r.sub_times < 10 ? r.sub_times.toFixed(1) : Math.round(r.sub_times)}x</span></span>
                    : <small>{r.stage === "upcoming" ? "Not open yet" : "Not given"}</small>)}</span>
                {on === r.id && <Facts x={x} m={market} />}
              </li>
            );
          })}
        </ul>
      </ScrollList>
      <Key items={market === "IN" ? [{ tone: "ink", shape: "bar", text: "Open for bids now" }, { tone: "blue", shape: "bar", text: "Opens next" }, { tone: "flat", shape: "bar", text: "Bidding over" }, { tone: "sand", shape: "ring", text: "Allotment" }, { tone: "up", shape: "mark", text: "Lists (lighter: the expected day)" }]
        : [{ tone: "up", shape: "mark", text: "Prices (lighter: the expected day)" }]} />
    </div>
  );
}

/** How the newest listings trade against their issue price: a circle an issue. */
function Since({ rows, market, view, set }: { rows: IpoRow[]; market: Market; view: IpoView; set: (p: Partial<IpoView>) => void }) {
  const xs = useMemo(() => listedMoves(rows, view.place), [rows, view.place]);
  const f = movesFacts(xs), scale = useMemo(() => moveScale(xs.map((x) => x.value)), [xs]);
  const items: SpreadItem[] = useMemo(() => xs.map(({ r, value }) => ({
    id: r.id, at: value, size: view.circle === "size" ? r.size || (market === "US" ? 1e7 : 10) : 1, tone: value > 0 ? "up" : value < 0 ? "down" : "flat", name: r.name, short: r.symbol, href: `/invest/ipos/${encodeURIComponent(r.id)}`,
    facts: [
      r.perf?.change_pct != null && `${pct(r.perf.change_pct)} on the issue price now`, r.perf?.listing_change_pct != null && `${pct(r.perf.listing_change_pct)} at its first trade`,
      `Issued at ${r.price != null ? price(r.price, r.currency, Number.isInteger(r.price) && r.currency !== "USD" ? 0 : 2) : bandText(r)}${r.perf?.latest != null ? `, ${price(r.perf.latest, r.currency, 2)} at the close of ${fmtDate(r.perf.latest_date, { year: false })}` : ""}`,
      `Listed ${fmtDate(r.listing ?? r.priced)}, raised ${sizeText(r)}`, r.sub_times != null && `Bid for ${timesText(r.sub_times)}`].filter(Boolean),
  })), [xs, view.circle, market]);
  if (xs.length < 2) return null;
  const last = scale.ticks.length - 1;
  return (
    <div className="viz-part" data-testid="ipo-since">
      <div className="viz-headline">
        <h3>{f.up} of the last {f.of} IPOs {view.place === "first" ? "opened above their issue price" : "trade above their issue price"}</h3>
        <ViewControls>
          <Pick label="Place by" value={view.place} fallback="now" onChange={(place) => set({ place })} options={[{ value: "now", label: "Latest close" }, { value: "first", label: "First trade" }]} />
          <Pick label="Circle" value={view.circle} fallback="size" onChange={(circle) => set({ circle })} options={[{ value: "size", label: "Money raised" }, { value: "same", label: "All the same" }]} />
        </ViewControls>
      </div>
      <p className="k-note">{f.since && `Listed since ${monthLong(f.since.slice(0, 7))}. `}{f.mid != null && <>The middle one: {pct(f.mid)}. </>}{view.circle === "size" && "A bigger circle raised more."}</p>
      <Spread items={items} testId="ipo-spread" min={scale.min} max={scale.max} height={170} big={34} mark={{ at: 0 }} label={`${f.of} listed issues by their change on the issue price: ${f.up} above it.`}
        ticks={scale.ticks.map((t, i) => ({ at: t, keep: t === 0, text: t === 0 ? "Issue price" : `${pct(t, 0)}${(i === last && scale.over) ? " or more" : ""}` }))} />
    </div>
  );
}

/** The IPOs page's picture: the timeline, then the listed ones against their issue price. */
export function IpoPicture({ tabs, market, today, view, set }: { tabs: Record<"open" | "upcoming" | "closed" | "listed", IpoRow[]>; market: Market; today: string; view: IpoView; set: (p: Partial<IpoView>) => void }) {
  const rows = useMemo(() => [...tabs.open, ...tabs.upcoming, ...tabs.closed], [tabs.open, tabs.upcoming, tabs.closed]);
  return (
    <Card className="viz-card" label="IPOs at a glance" testId="ipo-picture">
      <div className="viz-part">
        <div className="viz-headline">
          <h2>{stageLine(market, { open: tabs.open.length, upcoming: tabs.upcoming.length, closed: tabs.closed.length })}</h2>
          {rows.length > 1 && <ViewControls><Pick label="Order by" value={view.order} fallback="size" onChange={(order) => set({ order })}
            options={[{ value: "size", label: "Largest" }, { value: "opens", label: market === "IN" ? "Opens first" : "Prices first" }, { value: "lists", label: "Lists first" }, { value: "bids", label: "Most bid for" }].filter((o) => market === "IN" || (o.value !== "lists" && o.value !== "bids"))} /></ViewControls>}
        </div>
        <Now rows={rows} market={market} today={today} order={view.order} />
      </div>
      <Since rows={tabs.listed} market={market} view={view} set={set} />
    </Card>
  );
}
