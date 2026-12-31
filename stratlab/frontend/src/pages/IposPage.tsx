import { homeRegion } from "../lib/homeMarket";
import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { ApiError } from "../lib/api";
import { useApp } from "../lib/app";
import { eyebrowOf } from "../lib/eyebrow";
import { IST, asOf, fmtDate, fmtDateTime, marketTz, pct, price } from "../lib/format";
import { useLiveRefresh } from "../lib/liveRefresh";
import { ipoApi, type AlertPrefs, type EventKind, type IpoList, type IpoRow, type Market, type Stage } from "../lib/ipo";
import { TAB_LINE, badgeOf, bandText, clockText, expectedText, minText, partsText, problemNote, segmentWord, sharesText, sizeText, sizeWasText, spanText, tabsFor, timesText, unpricedRows } from "../lib/ipoText";
import { Badge, Card, CheckField, CsvButton, ChipSet, DataTable, Disclosure, ErrorState, PlanNote, Seg, Signed, usePhone, type Column } from "../components/kit";
import { AlertPop, Behind, BehindPart, CalmHead, ColumnPick, filterChips, FilterBar, FindBox, holdsOf, HowMade, Pick, PictureWait, shownColumns } from "../components/viz";
import { IpoPicture } from "../components/viz/IpoPicture";
import { IPO_FILTERS, IPO_VIEW, LEAST, PRICES, SIZE_BANDS, SIZE_IN, askOf, ipoHeadline, keepIpo } from "../lib/ipoView";
import { TYPED, useViewState } from "../lib/viewState";
import "./ipo.css";
import { useKept } from "../lib/useKept";

/* /invest/ipos: India's and the US's public offerings in their stages. India: upcoming, open for bidding, closed and awaiting
 * listing, recently listed; the issues' offer documents filed with SEBI that have no dates yet sit under Upcoming. US: expected to
 * price, priced and not yet trading, recently listed; the filings with no date under Upcoming. Each row opens the issue's own
 * page (IpoPage). Free for everyone; alerts (open, close, allotment, listing) are on Basic. Dates, prices and sizes from the
 * exchanges' and regulators' own pages; an allotment or listing date SEBI's timetable gives is marked expected.
 * Release 241, by the calm rule: the title says what is next, the picture shows each stage under its own heading with its count, and every table the page
 * had is a part under it. Every count is of the issues drawn or listed under it. The filters act on the picture and the tables together. */

const EVENT_ORDER: EventKind[] = ["open", "close", "allotment", "listing"];
const US_EVENT: Partial<Record<EventKind, string>> = { listing: "Pricing and first trading day" };

function Company({ r }: { r: IpoRow }) {
  const seg = segmentWord(r);
  return (
    <>
      <Link className="link" to={`/invest/ipos/${encodeURIComponent(r.id)}`}><b>{r.name}</b></Link>
      <span className="k-sub-line">{[r.symbol, seg === "SME" ? "SME platform" : seg === "Mainboard" ? "Main board" : r.exchange].filter(Boolean).join(" · ")}</span>
    </>
  );
}

/* Issues that did not go ahead (withdrawn, postponed or cancelled, as the exchange names them) and the Social Stock Exchange's fund
 * raises are not in the stages: they share a row of their own, the first with the word the exchange used, the second said not to be IPOs. */
const ASIDE: Column<IpoRow>[] = [{ key: "name", header: "Company", rowHeader: true, wrap: true, cell: (r) => <Company r={r} /> },
  { key: "s", header: "Status", cell: (r) => <Badge tone={badgeOf(r).tone}>{badgeOf(r).word}</Badge>, csv: (r) => badgeOf(r).word },
  { key: "d", header: "Bidding was to be", cell: (r) => (r.open || r.close ? spanText(r.open, r.close) : "–") },
  { key: "b", header: "Price band", numeric: true, cell: (r) => bandText(r) }];
function Aside({ rows, label, note, testId }: { rows: IpoRow[]; label: string; note: string; testId: string }) {
  if (!rows.length) return null;
  return (
    <BehindPart label={label} testId={testId} info={note}>
      <h3 className="ipo-part-h">{label} <b>{rows.length}</b></h3>
      <DataTable stack label={label} rows={rows} rowKey={(r) => r.id} rowAttrs={(r) => ({ "data-ipo": r.id, "data-stage": r.stage })} columns={ASIDE} />
    </BehindPart>
  );
}

function perfCell(r: IpoRow, which: "listing" | "now", newest?: string | null) {
  const p = r.perf;
  const v = which === "listing" ? p?.listing_change_pct : p?.change_pct;
  const px = which === "listing" ? p?.listing_price : p?.latest;
  // its listing day: the opening price is in, the first close comes after the session (LIVE6-010)
  if (which === "now" && px == null && p?.listing_price != null) return <span className="k-muted" data-testid="ipo-first-close">After its first close</span>;
  if (px == null) return <span className="k-muted">–</span>;
  // the latest close is dated: it is the last session's close, not a live price (RC2A-002)
  // LIVE20A-007: a close older than the list's newest is the stock's last trade (an SME stock that didn't trade since: Maxwell and HGS "Close 18 Nov"
  // beside rows of 20 Nov), and says so
  const older = !!(newest && p?.latest_date && p.latest_date < newest);
  const day = which === "now" && p?.latest_date ? (older ? `Last traded ${fmtDate(p.latest_date, { year: false })} · ` : `Close ${fmtDate(p.latest_date, { year: false })} · `) : "";
  // no final issue price published yet: the price stands without a change against it (LIVE7A-020: "– · – · –" for a stock that had traded)
  if (v == null) return <>{price(px, r.currency, 2)}<span className="k-sub-line">{day}issue price not published</span></>;
  return <>{price(px, r.currency, 2)}<span className="k-sub-line">{day}<Signed value={v} fmt={(x) => pct(x, 1)} /> on the issue price</span></>;
}

/** "2026-10-28 19:00" (the exchange's stamp, India time) as "28 Oct, 19:00". */
function bidsAt(stamp: string): string {
  const m = /^(\d{4}-\d{2}-\d{2})[ T](\d{2}:\d{2})/.exec(stamp);
  return m ? `${fmtDate(m[1], { year: false })}, ${m[2]}` : stamp;
}

/** When the app read an issue's page (a UTC moment), in India time: "18 Nov, 19:00 IST". */
const readAt = (iso: string) => fmtDateTime(iso, { tz: IST, zone: true, year: false });

/** A lot the exchange's pages don't give yet, in words, never a bare dash (rel1, CX1 problem 9: Crystal Crop's lot was "–"). Before
 * bidding opens the lot comes with the price band announcement; once open, it is on the issue's page, read again each day.
 * (updated on purpose, site76 LIVE14A-013: the words say why, from where the lot is read: Crystal Crop and Mahanadi Coalfields said
 * "Not on the exchange's page yet" on a bidding day without saying whether that page had been read at all) */
export const lotMissing = (tab: Stage, r?: Pick<IpoRow, "page" | "page_at" | "exchanges">): string => {
  if (tab === "upcoming") return "Not announced yet";
  if (bseOnly(r)) return BSE_ONLY;
  // LIVE16B-006: short in its numbers column (the long words wrapped there and the table ran 1,055 px in a 1,004 px box at 1440); the why
  // is the cell's hover text (NO_PAGE_WHY)
  if (r?.page === false) return "No NSE page yet";
  if (r?.page && !r.page_at) return "NSE's issue page not read yet";
  if (r?.page_at) return `Not on NSE's issue page, read ${readAt(r.page_at)}`;
  return "Not on the exchange's page yet";
};

/** An issue listed on BSE alone (owner, 20 Nov: Mahanadi Coalfields, in BSE's list only, said "No NSE page yet" for its lot and bids): it is
 *  BSE's issue, so its lot comes from BSE's list when that gives one (backend/app/ipo.py), and otherwise the cells say BSE hasn't published them. */
export const bseOnly = (r?: Pick<IpoRow, "exchanges">): boolean => !!r?.exchanges?.length && !r.exchanges.includes("NSE");
export const BSE_ONLY = "Listed on BSE: not published yet";
export const BSE_ONLY_WHY = "Listed on BSE only, so NSE has no issue page for it; BSE's list gives no lot or bids for it yet.";
/** The hover text of a missing lot or bids cell. */
const missingWhy = (r: Pick<IpoRow, "page" | "exchanges">) => (bseOnly(r) ? BSE_ONLY_WHY : r.page === false ? NO_PAGE_WHY : undefined);

/** Why a lot and bids are missing when NSE has no page for the issue: the hover text of those cells. */
export const NO_PAGE_WHY = "NSE has no issue page for it yet; the lot and bids are read there.";

/** LIVE14A-013: an open issue's bids that aren't in yet say why, as its lot does ("Bids so far –" on all three open issues). */
export const bidsMissing = (r: Pick<IpoRow, "page" | "page_at" | "exchanges">): string =>
  bseOnly(r) ? BSE_ONLY : r.page === false ? "No NSE page yet" : !r.page_at ? "NSE's issue page not read yet" : `None on NSE's issue page, read ${readAt(r.page_at)}`;

function baseColumns(m: Market, tab: Stage, newest: string | null = null): Column<IpoRow>[] {
  const name: Column<IpoRow> = { key: "name", header: "Company", rowHeader: true, wrap: true, cell: (r) => <Company r={r} /> };
  const band: Column<IpoRow> = { key: "band", header: "Price band", numeric: true, cell: (r) => bandText(r) };
  const lot: Column<IpoRow> = { key: "lot", header: "Lot and minimum", numeric: true, info: "Bids are made in whole lots. The amount is the smallest bid at the top of the price band: one lot on the main board; on the SME board at least two lots and more than ₹2 lakh.",
    cell: (r) => (r.lot ? <>{sharesText(r.lot)} shares<span className="k-sub-line">{minText(r)}</span></> : <span className="k-muted" data-testid="ipo-lot-none" title={missingWhy(r)}>{lotMissing(tab, r)}</span>) };
  // the size says whether it is all new shares or new shares plus a sale by existing holders, when the exchange gives the two parts (LIVE1A-030)
  const size: Column<IpoRow> = { key: "size", header: "Issue size", numeric: true,
    info: "The whole issue: the new shares the company issues plus any shares existing holders put up for sale (an offer for sale). The two parts are under the total when the exchange gives both.",
    cell: (r) => <>{sizeText(r)}{r.size != null && r.size_parts?.fresh_cr != null && r.size_parts?.ofs_cr != null && <span className="k-sub-line" data-testid="ipo-size-parts">{partsText(r.size_parts)}</span>}
      {/* LIVE9A-015: a US size that includes the underwriters' 15% option says so, with the size without it */}
      {r.size_base != null && <span className="k-sub-line" data-testid="ipo-size-option">{sizeText({ ...r, size: r.size_base })} without the underwriters' 15% option</span>}
      {r.size_was && <span className="k-sub-line k-muted" data-testid="ipo-size-was">{sizeWasText(r)}</span>}</> };
  const times: Column<IpoRow> = { key: "times", header: tab === "open" ? "Bids so far" : "Bids received", numeric: true, info: "How many times the shares on offer the bids came to, counting the bids placed on both exchanges (NSE and BSE), as the exchange's issue page totals them. NSE's own count alone is lower. The time of the reading is under each figure.",
    cell: (r) => (r.sub_times != null ? <>{timesText(r.sub_times)}{tab === "open" && r.sub_as_of && <span className="k-sub-line nowrap" data-testid="ipo-sub-at">as of {bidsAt(r.sub_as_of)}</span>}</>
      : tab === "open" && m === "IN" ? <span className="k-muted" data-testid="ipo-bids-none" title={missingWhy(r)}>{bidsMissing(r)}</span> : <span className="k-muted">–</span>) };
  if (m === "US") {
    if (tab === "upcoming") {
      return [name, { key: "d", header: "Expected to price", cell: (r) => (r.expected ? fmtDate(r.expected) : r.filed ? `Filed ${fmtDate(r.filed)}` : "–") }, band,
        { key: "sh", header: "Shares", numeric: true, cell: (r) => sharesText(r.shares, "US") }, size];
    }
    if (tab === "closed") return [name, { key: "d", header: "Priced", cell: (r) => fmtDate(r.priced) }, band, { key: "sh", header: "Shares", numeric: true, cell: (r) => sharesText(r.shares, "US") }, size];
    return [name, { key: "d", header: "First trading day", cell: (r) => fmtDate(r.priced) }, { key: "p", header: "Offer price", numeric: true, cell: (r) => bandText(r) },
      { key: "l", header: "Opening price", numeric: true, cell: (r) => perfCell(r, "listing") }, { key: "n", header: "Latest close", numeric: true, cell: (r) => perfCell(r, "now", newest) }, size];
  }
  if (tab === "upcoming") {
    return [name, { key: "d", header: "Bidding", cell: (r) => spanText(r.open, r.close) }, band, lot, size,
      { key: "l", header: "Listing", cell: (r) => expectedText(r.listing, r.listing_expected) }];
  }
  if (tab === "open") {
    return [name, { key: "d", header: "Closes", cell: (r) => <>{fmtDate(r.close)}{r.close_time && <span className="k-sub-line">{clockText(r.close_time)} IST</span>}</> }, band, lot, size, times];
  }
  if (tab === "closed") {
    return [name, { key: "d", header: "Closed", cell: (r) => fmtDate(r.close) }, { key: "a", header: "Allotment", cell: (r) => expectedText(r.allotment, r.allotment_expected) },
      { key: "l", header: "Listing", cell: (r) => expectedText(r.listing, r.listing_expected) }, band, times];
  }
  return [name, { key: "d", header: "Listed", cell: (r) => fmtDate(r.listing) }, { key: "p", header: "Issue price", numeric: true, cell: (r) => (r.price != null ? bandText({ ...r, low: r.price, high: r.price }) : bandText(r)) },
    { key: "l", header: "Listing price", numeric: true, info: "The first session's opening price against the issue price.", cell: (r) => perfCell(r, "listing") },
    { key: "n", header: "Latest close", numeric: true, info: "The latest daily close against the issue price.", cell: (r) => perfCell(r, "now", newest) }, times];
}

/** What a column is sorted by: the day, the money or the change it shows, never its words. */
const SORT: Record<string, (r: IpoRow, m: Market, tab: Stage) => string | number | null | undefined> = {
  name: (r) => r.name, a: (r) => r.allotment, band: (r) => askOf(r), p: (r) => askOf(r), lot: (r) => r.min_amount, size: (r) => r.size, times: (r) => r.sub_times, sh: (r) => r.shares, n: (r) => r.perf?.change_pct ?? null,
  l: (r, _m, tab) => (tab === "listed" ? r.perf?.listing_change_pct ?? null : r.listing), d: (r, m, tab) => (m === "US" ? r.expected ?? r.priced ?? r.filed : tab === "upcoming" ? r.open : tab === "listed" ? r.listing : r.close),
  xo: (r) => r.open, xc: (r) => r.close, xl: (r) => r.listing, xm: (r) => r.min_amount, xe: (r) => (r.exchanges ?? [r.exchange]).join(" "), xd: (r) => r.docs?.join(" "), xb: (r) => segmentWord(r),
};
/** Columns a stage's table can also show, off until picked: what the issue has on file that the table leaves out. */
function extraColumns(m: Market, tab: Stage): Column<IpoRow>[] {
  const all: Column<IpoRow>[] = [
    { key: "xo", header: "Bidding opened", cell: (r) => fmtDate(r.open) }, { key: "xc", header: "Bidding closed", cell: (r) => fmtDate(r.close) },
    { key: "a", header: "Allotment", cell: (r) => expectedText(r.allotment, r.allotment_expected) }, { key: "xl", header: "Listing", cell: (r) => expectedText(r.listing, r.listing_expected) },
    { key: "band", header: "Price band", numeric: true, cell: (r) => bandText(r) }, { key: "lot", header: "Lot", numeric: true, cell: (r) => (r.lot ? `${sharesText(r.lot)} shares` : "–") },
    { key: "xm", header: "Smallest bid", numeric: true, cell: (r) => minText(r) }, { key: "size", header: "Issue size", numeric: true, cell: (r) => sizeText(r) },
    { key: "sh", header: "Shares", numeric: true, cell: (r) => sharesText(r.shares, "US") }, { key: "xb", header: "Board", cell: (r) => segmentWord(r) || "–" },
    { key: "xe", header: "Exchange", cell: (r) => (r.exchanges ?? (r.exchange ? [r.exchange] : [])).join(", ") || "–" }, { key: "xd", header: "Offer documents", cell: (r) => (r.docs?.length ? r.docs.join(", ") : "–") },
  ];
  const has = new Set(baseColumns(m, tab).map((c) => c.key));
  return all.filter((c) => !has.has(c.key) && (m === "US" ? ["sh", "xe", "xd"].includes(c.key) && !(tab === "closed" && c.key === "sh") : c.key !== "sh" && !(tab === "upcoming" && ["xo", "xc", "xl"].includes(c.key)) && !(tab === "listed" && c.key === "xl") && !(tab === "closed" && ["xc", "xl"].includes(c.key)) && !(tab === "open" && c.key === "xc")));
}
/** A stage's table: the columns it opens with, then the ones that can be added; each sorts by what it shows. */
export function columns(m: Market, tab: Stage, newest: string | null = null): Column<IpoRow>[] {
  return [...baseColumns(m, tab, newest), ...extraColumns(m, tab)].map((c) => (SORT[c.key] ? { ...c, sortable: true, sortValue: (r: IpoRow) => SORT[c.key](r, m, tab) ?? null } : c));
}
const extraKeys = (m: Market, tab: Stage) => extraColumns(m, tab).map((c) => c.key);
const newestOf = (rows: IpoRow[]) => rows.reduce<string | null>((a, r) => (r.perf?.latest_date && (!a || r.perf.latest_date > a) ? r.perf.latest_date : a), null);

/** One stage's closed table. The listed issues whose prices could not be read (small-board names mostly) would be rows of dashes: they stand in a table of
 * their own under it (LIVE1A-031), all but those listed in the last few days, their prices to come (LIVE6-010). */
function StageTable({ rows, m, tab, today, label, cols, setCols }: { rows: IpoRow[]; m: Market; tab: Stage; today: string; label: string; cols: string; setCols: (v: string) => void }) {
  const unpriced = tab === "listed" ? unpricedRows(rows, m, today) : [], apart = unpriced.length > 0 && unpriced.length < rows.length;
  const main = apart ? rows.filter((r) => !unpriced.includes(r)) : rows, all = columns(m, tab, newestOf(rows)), extra = extraKeys(m, tab);
  return (
    <BehindPart label={label} testId="ipo-list" tools={rows.length > 0 && <ColumnPick all={all} extra={extra} value={cols} onChange={setCols} />}>
      <p className="k-note" data-testid="ipo-tab-line">{TAB_LINE[m][tab]}</p>
      {main.length > 0 && <DataTable stack label={label} rows={main} rowKey={(r) => r.id} rowAttrs={(r) => ({ "data-ipo": r.id, "data-stage": r.stage })} columns={shownColumns(all, cols, extra)} />}
      {!rows.length && <p className="k-small k-muted">{emptyOf(m, tab, false).title}.</p>}
      {apart && (
        <Disclosure summary={`Listed, no prices read yet (${unpriced.length})`} testId="ipo-unpriced">
          <DataTable csv={{ name: `IPOs listed without prices ${m}`, rows: unpriced }} stack label="Listed issues without prices" rows={unpriced} rowKey={(r) => r.id} rowAttrs={(r) => ({ "data-ipo": r.id, "data-stage": r.stage })}
            columns={[{ key: "name", header: "Company", rowHeader: true, wrap: true, cell: (r) => <Company r={r} /> },
              { key: "d", header: m === "US" ? "First trading day" : "Listed", cell: (r) => fmtDate(m === "US" ? r.priced : r.listing) },
              { key: "p", header: m === "US" ? "Offer price" : "Issue price", numeric: true, cell: (r) => bandText(r) }]} />
          <p className="k-note">The exchange's price tables have no trading figures for these yet, so they are not set against the issue price.</p>
        </Disclosure>
      )}
    </BehindPart>
  );
}

/** What a stage with nothing in it says: that nothing passes the filters, or that nothing is in it. */
export function emptyOf(m: Market, tab: Stage | "all", filtered: boolean): { title: string; text: string } {
  if (filtered) return { title: "No IPO passes these filters", text: "Remove one above to see the others." };
  const text = tab === "open" ? "Upcoming issues are under Upcoming, with the day each opens." : tab === "upcoming" ? "No dates have been announced yet. The offer documents filed are under the picture." : "Nothing in the last few months.";
  const title = tab === "open" ? "Nothing is open for bidding today" : tab === "upcoming" ? (m === "IN" ? "No issue has announced its dates" : "No offering is expected to price") : tab === "closed" ? (m === "IN" ? "No issue is waiting to list" : "No offering is priced and waiting to trade") : "No IPO to show";
  return { title, text };
}

const FILED: Record<Market, { name: string; note: string }> = {
  IN: { name: "Offer documents filed, no dates yet", note: "A company files its draft offer document with SEBI before it can announce dates. Most take months to hear back from SEBI, and some never open for bidding." },
  US: { name: "Filed with the SEC, no pricing date yet", note: "A company files its registration with the SEC before it sets a price range. Some are withdrawn." },
};
const filedColumns = (m: Market): Column<IpoRow>[] => [{ key: "name", header: "Company", rowHeader: true, wrap: true, sortable: true, sortValue: (r) => r.name, cell: (r) => <Company r={r} /> },
  // LIVE9A-015: an offering back here after its expected pricing day passed says the day it missed
  { key: "f", header: "Filed", sortable: true, sortValue: (r) => r.filed ?? null, cell: (r) => <>{fmtDate(r.filed)}{m === "US" && r.expected && <span className="k-sub-line" data-testid="ipo-missed">Was expected to price {fmtDate(r.expected)}</span>}</> },
  { key: "d", header: "Offer document", cell: (r) => (r.docs?.length ? r.docs.join(", ") : "–") },
  ...(m === "US" ? [{ key: "s", header: "Offer size", numeric: true, sortable: true, sortValue: (r: IpoRow) => r.size ?? null, cell: (r: IpoRow) => sizeText(r) } as Column<IpoRow>] : [])];

/** The IPO alert's settings, in the box under its button. */
function AlertSettings({ p, onSave, sme }: { p: AlertPrefs; onSave: (n: Partial<AlertPrefs> | ((now: AlertPrefs) => Partial<AlertPrefs>)) => void; sme: number }) {
  const names = p.event_names;
  return (
    <div className="ipo-alerts" data-testid="ipo-alerts">
      {p.allowed ? (
        <CheckField checked={p.on} onChange={(on) => onSave({ on })} label="Message me when an IPO I picked below does something" />
      ) : (
        <PlanNote plan="basic">IPO alerts are on the {p.plan} plan: a message when an issue opens, closes, is allotted or lists. The lists and every issue's page stay free.</PlanNote>
      )}
      {p.allowed && p.on && !p.channels.length && <p className="k-callout k-small" role="status" data-testid="ipo-no-channel">Alerts are on, but there is nowhere to send them yet: add a phone, Telegram or a confirmed email in <Link className="link" to="/settings#notifications">Settings</Link>.</p>}
      <div className="ipo-alert-sets">
        <ChipSet disabled={!p.allowed} label="Which events" options={EVENT_ORDER.map((e) => ({ value: e, label: names[e] ?? e }))} on={p.events}
          onToggle={(e) => p.allowed && onSave((now) => ({ events: now.events.includes(e as EventKind) ? now.events.filter((x) => x !== e) : [...now.events, e as EventKind] }))} />
        <ChipSet disabled={!p.allowed} label="Which markets" options={[{ value: "IN", label: "India" }, { value: "US", label: "US" }]} on={p.markets}
          onToggle={(m) => p.allowed && onSave((now) => ({ markets: now.markets.includes(m as Market) ? now.markets.filter((x) => x !== m) : [...now.markets, m as Market] }))} />
      </div>
      <CheckField checked={p.sme} disabled={!p.allowed} onChange={(sme) => onSave({ sme })} label="Include SME issues (India)" />
      {p.allowed && !p.sme && sme > 0 && <p className="k-note" data-testid="ipo-sme-note">{sme} SME issue{sme === 1 ? " is" : "s are"} open or coming up. SME issues are left out of the alerts unless you tick the box above.</p>}
      {p.markets.includes("US") && <p className="k-note">For the US, an alert comes on the day an offering is expected to price and on the day it starts trading ({US_EVENT.listing}).</p>}
      <p className="k-note">One message on the morning an event falls (about 08:00 IST for India; for the US, the New York morning), by phone notification, Telegram or email, whichever you set up in Settings. Dates are the exchanges' own; one marked expected is SEBI's timetable.</p>
    </div>
  );
}

const STAGE_NAME: Record<Market, { value: Stage; label: string }[]> = {
  IN: [{ value: "upcoming", label: "Upcoming" }, { value: "open", label: "Open now" }, { value: "closed", label: "Closed" }, { value: "listed", label: "Listed" }],
  US: [{ value: "upcoming", label: "Upcoming" }, { value: "closed", label: "Priced" }, { value: "listed", label: "Listed" }],
};
const ROW_NAME: Record<Market, Partial<Record<Stage, [string, string]>>> = {
  IN: { upcoming: ["Upcoming", "dates, price band, lot, smallest bid, listing day"], open: ["Open now", "closing time, price band, lot, the bids so far"], closed: ["Closed, waiting to list", "allotment, listing day, times bid for"], listed: ["Listed", "issue price, first trade, latest close, times bid for"] },
  US: { upcoming: ["Upcoming", "the day each is expected to price, price range, shares, size"], closed: ["Priced, trading next", "the price set, shares, size"], listed: ["Listed", "offer price, opening price, latest close, size"] },
};
const COLS = { upcoming: "cu", open: "co", closed: "cc", listed: "cl" } as const;
const BOARDS = [{ value: "all", label: "Both" }, { value: "mainboard", label: "Main board" }, { value: "sme", label: "SME" }];
const BIDS = [{ value: "all", label: "Any" }, { value: "1", label: "1 time or more" }, { value: "10", label: "10 times or more" }, { value: "50", label: "50 times or more" }];
const SINCE = [{ value: "all", label: "Any" }, { value: "above", label: "Above the issue price" }, { value: "below", label: "Below the issue price" }];
const WHEN = [{ value: "all", label: "Any time" }, { value: "14", label: "Last 2 weeks" }, { value: "30", label: "Last 30 days" }, { value: "60", label: "Last 60 days" }];

export function IposPage() {
  const { fail } = useApp();
  const [params, setParams] = useSearchParams();
  const market: Market = ((m) => (m === "US" || m === "IN" ? m : homeRegion()))(params.get("m"));
  const [d, setD] = useState<IpoList | null>(null);
  const [error, setError] = useState<string | null>(null);
  const tabs = tabsFor(market), phone = usePhone();
  const load = useCallback((quiet = false) => {
    if (!quiet) { setD(null); setError(null); }
    ipoApi.list(market).then(setD).catch((e) => !quiet && setError(e instanceof ApiError ? e.message : "The IPO lists couldn't be read just now."));
  }, [market]);
  useEffect(() => { load(); }, [load]);
  // the open tab's bids move through the day: the page reads them again once a minute while an issue is open
  useLiveRefresh(!!d && d.counts.open > 0, () => load(true));       // each minute while an issue is open (LIVE-1; was every two)

  const { view: chosen, set, reset } = useViewState("ipos", IPO_VIEW, { t: ["all", "upcoming", "open", "closed", "listed"], board: BOARDS.map((o) => o.value), size: ["all", "s1", "s2", "s3", "s4", TYPED], bids: [...BIDS.map((o) => o.value), TYPED],
    least: [...LEAST.map((o) => o.value), TYPED], px: [...PRICES.map((o) => o.value), TYPED], since: [...SINCE.map((o) => o.value), TYPED], listed: [...WHEN.map((o) => o.value), TYPED],
    order: ["size", "opens", "lists", "bids"], place: ["now", "first"], circle: ["size", "same"] }, ["q", "t"]);
  const every = useMemo(() => (d ? tabs.flatMap((t) => d.tabs[t.value] ?? []) : []), [d]); // eslint-disable-line react-hooks/exhaustive-deps
  const exchanges = useMemo(() => [...new Set(d ? Object.values(d.tabs).flat().flatMap((r) => r.exchanges ?? (r.exchange ? [r.exchange] : [])) : [])].sort(), [d]);
  // a choice kept from the other market that this one doesn't have (a board, its exchange, a stage) stands aside, never an empty page
  const view = useMemo(() => ({ ...chosen, ...(market === "US" ? { board: "all", bids: "all", least: "all" } : {}), ...(exchanges.includes(chosen.ex) ? {} : { ex: "all" }), ...(tabs.some((t) => t.value === chosen.t) ? {} : { t: "all" }) }), [chosen, market, exchanges]); // eslint-disable-line react-hooks/exhaustive-deps
  const filtered = IPO_FILTERS.some((k) => view[k] !== IPO_VIEW[k]);
  // the filters act on every stage at once: the picture, the stages' counts and the tables all read these
  const kept = useMemo(() => {
    const pass = (rs: IpoRow[] | undefined, terms = true) => (d && filtered ? (rs ?? []).filter((r) => keepIpo(r, view, d.today, terms)) : rs ?? []);
    const t = d?.tabs;
    return { open: pass(t?.open), upcoming: pass(t?.upcoming), closed: pass(t?.closed), listed: pass(t?.listed), filed: pass(t?.filed, false), withdrawn: pass(t?.withdrawn, false), social: pass(t?.social, false) } as Record<Stage, IpoRow[]>;
  }, [d, view, filtered]);
  // what "Custom…" takes: from the smallest to the largest the lists hold
  const holds = useMemo(() => {
    const days = every.map((r) => r.listing ?? r.priced).filter((x): x is string => !!x && !!d && x <= d.today).sort();
    return { size: holdsOf(every.map((r) => (r.size == null ? null : r.size / SIZE_IN[market].one))), bids: holdsOf(every.map((r) => r.sub_times)), least: holdsOf(every.map((r) => r.min_amount)), px: holdsOf(every.map(askOf)), since: holdsOf(every.map((r) => r.perf?.change_pct)),
      listed: days.length ? { min: days[0], max: d!.today } : {} };
  }, [every, market, d]);
  // one stamp on the page (LIVE2-023): the bids' reading while an issue is open (they move through the day), the list's reading else
  const liveBids = !!d && d.counts.open > 0 && !!d.bids_read;
  const pick = (m: Market) => { const p = new URLSearchParams(params); p.set("m", m); p.delete("t"); setParams(p, { replace: true }); };
  // every save carries all of them: each is made on the last change, and the saves take turns
  const change = useKept(d?.prefs, ({ on, events, markets, sme }) => ipoApi.saveAlerts({ on, events, markets, sme }), (prefs) => setD((cur) => (cur ? { ...cur, prefs } : cur)));
  const save = (n: Partial<AlertPrefs> | ((now: AlertPrefs) => Partial<AlertPrefs>)) => { change((now) => ({ ...now, ...(typeof n === "function" ? n(now) : n) })).catch(fail); };

  const sizes = [{ value: "all", label: "Any" }, ...SIZE_BANDS[market].map(({ value, label }) => ({ value, label }))], places = [{ value: "all", label: "Any" }, ...exchanges.map((e) => ({ value: e, label: e }))];
  const money = market === "US" ? "$" : "₹", india = market === "IN", unit = SIZE_IN[market].unit, off = (k: (typeof IPO_FILTERS)[number]) => () => set({ [k]: IPO_VIEW[k] });
  const count = (s: Stage) => kept[s].length, whole = tabs.reduce((n, t) => n + count(t.value), 0), name = india ? "India" : "US";
  const stages = [{ value: "all", label: `All ${whole}` }, ...STAGE_NAME[market].map((t) => ({ value: t.value, label: `${t.label} ${count(t.value)}` }))];
  const chips = filterChips([{ label: "Find a company", value: view.q, onRemove: off("q") }, { label: "Board", value: view.board, fallback: "all", options: BOARDS, onRemove: off("board") },
    { label: "Issue size", value: view.size, fallback: "all", options: sizes, unit, onRemove: off("size") }, { label: "Bid for", value: view.bids, fallback: "all", options: BIDS, unit: "times", onRemove: off("bids") },
    { label: "Listed", value: view.listed, fallback: "all", options: WHEN, onRemove: off("listed") }, { label: "Exchange", value: view.ex, fallback: "all", options: places, onRemove: off("ex") },
    { label: "Smallest bid", value: view.least, fallback: "all", options: LEAST, unit: "₹", onRemove: off("least") }, { label: "Price a share", value: view.px, fallback: "all", options: PRICES, unit: money, onRemove: off("px") },
    { label: "Since listing", value: view.since, fallback: "all", options: SINCE, unit: "%", onRemove: off("since") }]);

  return (
    // the alert's own plan note is in the box under its button, so the app doesn't put one under the title (PageLock)
    <div className="k-page ipo-page" data-plan-notes="">
      <CalmHead eyebrow={eyebrowOf("/invest/ipos")} title={d ? ipoHeadline(market, d.tabs, d.today) : "IPOs"} label="IPOs"
        asOf={liveBids ? d?.bids_read : d?.as_of} asOfPending={!d && !error} asOfTz={marketTz(market)} asOfLabel={liveBids ? "Bids read" : "Read"}
        info="India's and the US's public offerings in their stages, from the exchanges' and regulators' own pages: when bidding opens and closes, the price band, the lot and the smallest bid, the bids received while an issue is open, and how a new listing has traded against its issue price." infoLabel="About these lists">
        <Seg label="Market" value={market} onChange={(v) => pick(v as Market)} options={[{ value: "IN", label: "India" }, { value: "US", label: "US" }]} />
        {d && <AlertPop text={d.prefs.on ? "IPO alert on" : "Set an IPO alert"} on={d.prefs.on} label="IPO alert settings" testId="ipo-alert-link">
          <AlertSettings p={d.prefs} onSave={save} sme={[...d.tabs.open, ...d.tabs.upcoming].filter((r) => r.segment === "sme").length} /></AlertPop>}
      </CalmHead>
      {error ? <ErrorState title="The IPO lists couldn't be read" action={{ label: "Try again", onClick: () => load() }}>{error}</ErrorState>
        : !d ? <Card className="viz-card"><PictureWait high={760} label="Reading the IPO lists" /></Card> : (
        <>
          {d.problems.length > 0 && <p className="k-callout k-small" role="status" data-testid="ipo-problems">{problemNote(d.problems, d.problems_at ? asOf(d.problems_at, { tz: marketTz(market), year: false }) : null, d.next_read ? asOf(d.next_read, { tz: marketTz(market), year: false }) : null)}</p>}
          <FilterBar label="IPO filters" onReset={() => reset([...IPO_FILTERS])} chips={chips} moreSet={[view.ex, view.least, view.px, view.since].filter((v) => v !== "all").length}
            more={[
              { name: "The issue", children: <>
                {exchanges.length > 1 && <Pick label="Exchange" value={view.ex} fallback="all" onChange={(ex) => set({ ex })} options={places} />}
                {india && <Pick label="Smallest bid" value={view.least} fallback="all" onChange={(least) => set({ least })} options={LEAST} custom={{ kind: "range", unit: "₹", ...holds.least }} />}
                <Pick label="Price a share" value={view.px} fallback="all" onChange={(px) => set({ px })} options={PRICES} custom={{ kind: "range", unit: money, ...holds.px }} /></> },
              { name: "How it trades", children: <Pick label="Since listing" value={view.since} fallback="all" onChange={(since) => set({ since })} options={SINCE} custom={{ kind: "range", unit: "%", ...holds.since }} /> },
            ]}>
            <FindBox label="Find a company" value={view.q} onChange={(q) => set({ q })} testId="ipo-find" />
            {india && <Pick label="Board" value={view.board} fallback="all" onChange={(board) => set({ board })} options={BOARDS} />}
            <Pick label="Issue size" value={view.size} fallback="all" onChange={(size) => set({ size })} options={sizes} custom={{ kind: "range", unit, ...holds.size }} />
            {india && <Pick label="Bid for" value={view.bids} fallback="all" onChange={(bids) => set({ bids })} options={BIDS} custom={{ kind: "range", unit: "times", ...holds.bids }} />}
            <Pick label="Listed" value={view.listed} fallback="all" onChange={(listed) => set({ listed })} options={WHEN} custom={{ kind: "dates", ...holds.listed }} />
          </FilterBar>
          <div className="ipo-stages">
            {/* five of them don't fit side by side on a phone: there it is a drop-down */}
            {phone ? <Pick label="Stage" value={view.t} onChange={(t) => set({ t })} options={stages} /> : <Seg label="Stage" value={view.t} onChange={(t) => set({ t })} options={stages} />}
            {d.counts.open > 0 && <Badge tone="live">Live</Badge>}
          </div>
          <IpoPicture tabs={kept} market={market} today={d.today} view={view} set={set} show={view.t} tools={kept.listed.length > 0 && <CsvButton name={`IPOs listed ${market}`} label={`Listed IPOs, ${name}`} columns={shownColumns(columns(market, "listed", newestOf(kept.listed)), view.cl, extraKeys(market, "listed"))} rows={kept.listed} />} empty={emptyOf(market, view.t as Stage | "all", filtered)} />
          <Behind page="ipos" rows={[
            ...tabs.map((t) => {
              const [title, what] = ROW_NAME[market][t.value]!, k = COLS[t.value as keyof typeof COLS], rows = kept[t.value];
              return { id: t.value, ...(t.value === (kept.open?.length ? "open" : "upcoming") ? { open: "wide" as const } : {}), name: title, count: rows.length, what, csv: { name: `IPOs ${t.value} ${market}`, label: `${title} IPOs, ${name}`, columns: shownColumns(columns(market, t.value, newestOf(rows)), view[k], extraKeys(market, t.value)), rows },
                body: () => <StageTable rows={rows} m={market} tab={t.value} today={d.today} label={`${title} IPOs, ${name}`} cols={view[k]} setCols={(v) => set({ [k]: v })} /> };
            }),
            kept.filed.length > 0 && { id: "filed", testId: "ipo-filed", name: FILED[market].name, count: kept.filed.length, what: "each one's page links to its documents", csv: { name: `IPOs ${FILED[market].name}`, label: FILED[market].name, columns: filedColumns(market), rows: kept.filed },
              body: () => <BehindPart label={FILED[market].name} info={FILED[market].note}><DataTable stack label={FILED[market].name} rows={kept.filed} rowKey={(r) => r.id} rowAttrs={(r) => ({ "data-ipo": r.id })} columns={filedColumns(market)} /></BehindPart> },
            kept.withdrawn.length + kept.social.length > 0 && { id: "aside", testId: "ipo-aside", name: "Withdrawn, and social exchange raises", count: kept.withdrawn.length + kept.social.length, what: "kept apart from the rest", csv: { name: `IPOs withdrawn and social ${market}`, label: "Withdrawn issues and social exchange raises", columns: ASIDE, rows: [...kept.withdrawn, ...kept.social] },
              body: () => <>
                <Aside rows={kept.withdrawn} label="Withdrawn, postponed or cancelled" testId="ipo-withdrawn"
                  note="The exchange names these issues withdrawn, postponed or cancelled in its list. They are not open, closed or listed, and no allotment or listing date applies." />
                <Aside rows={kept.social} label="Social Stock Exchange fund raises, not IPOs" testId="ipo-social"
                  note="The Social Stock Exchange lists fund raises by social enterprises beside the IPOs. They are not offers of shares to the public in the sense the stages above describe." /></> },
            { id: "made", name: "How these figures are made", what: "where the dates, bids and prices come from", body: () => <HowMade>
              <p className="k-note" data-testid="ipo-note">{d.note}</p>
              {tabs.map((t) => <p key={t.value} className="k-note"><b>{ROW_NAME[market][t.value]![0]}.</b> {TAB_LINE[market][t.value]}</p>)}
              <p className="k-note">A listed issue is set against its issue price once the exchange has given both that price and a close. Where its list has no final price, the base price in its file of the first trading day is used, if it is inside the price band. A listing stays here for four months.</p>
              {!india && <p className="k-note" data-testid="ipo-us-note">A US offering has no public bidding window, so there is no Open stage: the price is set the evening before trading starts.</p>}</HowMade> },
          ]} />
          <p className="k-note">Facts from the exchanges and regulators, not advice.</p>
        </>
      )}
    </div>
  );
}

export default IposPage;
