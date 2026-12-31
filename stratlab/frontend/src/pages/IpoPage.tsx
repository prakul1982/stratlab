import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { Link, useParams } from "react-router-dom";
import { ApiError } from "../lib/api";
import { useApp } from "../lib/app";
import { eyebrowOf } from "../lib/eyebrow";
import { asOf, fmtDate, istToday, marketTz, pct, price, safeHref } from "../lib/format";
import { useLiveRefresh } from "../lib/liveRefresh";
import { ipoApi, type AlertPrefs, type Facts, type IpoDetail, type Summary } from "../lib/ipo";
import { amountText, dollars, epsOf, hasSale, mainDoc, nextWords, objectLines, otherEps, ownerRows } from "../lib/ipoOne";
import {
  BASE_PRICE, KPI_LABELS, badgeOf, bandText, clockText, croreText, expectedText, figure, freshCrore, growthPct, kpiText, minText, objectRows, partsText, periodText,
  priceToEarnings, sharesText, sizeText, sizeWasText, spanText, timesText, yearKey,
} from "../lib/ipoText";
import { shortName } from "../lib/ipoView";
import { Badge, Card, CardHead, CheckField, DataTable, Disclosure, FactTable, type Fact, EmptyState, ErrorState, PlanNote, Signed, type Column } from "../components/kit";
import { EmptyBox, type IconName, type Tint } from "../components/kit/blocks";
import { AlertPop, Behind, BehindPart, CalmHead, HowMade, PictureWait, type BehindRow, type Open } from "../components/viz";
import { IpoCard, PaidBars, PeerBars, UseBars, Years } from "../components/ipo/IpoCard";
import { Download } from "../components/Icons";
import { LockedPreview } from "../components/LockedPreview";
import { useKept } from "../lib/useKept";
import "./ipo.css";

/* /invest/ipos/:id: one issue, drawn (Release 241, picture 71; IpoCard.tsx) with every table behind it closed, a line each (O7's tables, one a kind). The issue's
 * terms and dates, the bids by category (refreshed while it is open), how it has traded since listing against the issue price, and what the offer document says, read
 * by fixed rules and each with its page: the split of the offer, the money's use, every risk, the years' figures, the indicators beside its listed peers', who holds
 * the shares and what they paid, the open cases, the document's own sentences. All free for everyone. The AI summary (Basic) is the business and how its revenue
 * splits, each statement with the document's words behind one fold. Facts only, in the document's and the exchanges' own figures. */

type Line = Fact;

/** One of the page's tables: its rows and columns, drawn when its row is opened and downloaded from the row itself. */
// eslint-disable-next-line @typescript-eslint/no-explicit-any
interface Tab { label: string; rows: any[]; columns: Column<any>[]; rowKey: (r: any, i: number) => string }
/** A block of "item, figure, note" rows: the issue's terms, its dates, a US offering's facts. */
const LineTable = FactTable;

const lineTab = (label: string, rows: Line[]): Tab => ({ label, rows, rowKey: (x) => x.id, columns: [{ key: "k", header: "Item", cell: (x) => x.k }, { key: "v", header: "Figure", cell: (x) => x.v }, { key: "n", header: "Note", cell: (x) => x.n ?? "" }] });

function termRows(d: IpoDetail): Line[] {
  const r = d.ipo, h = d.facts.handlers, managers = r.lead_managers?.length ? r.lead_managers : h?.managers;
  const us = r.market === "US";
  const rows: (Line | null)[] = [
    { id: "name", k: "Company", v: r.name, n: r.symbol ? `Symbol ${r.symbol}` : undefined },
    { id: "band", k: us ? "Price" : r.stage === "listed" && r.price != null ? "Issue price" : "Price band", v: !us && r.stage === "listed" && r.price != null ? bandText({ ...r, low: r.price, high: r.price }) : bandText(r),
      n: us && r.stage === "upcoming" ? "The range is not final." : !us && r.stage === "listed" && r.price != null && r.low != null && r.low !== r.high ? `Band ${bandText(r)}.` : undefined },
    !us ? { id: "lot", k: "Lot", v: r.lot ? `${sharesText(r.lot)} shares` : "–", n: r.lot ? `Minimum bid ${minText(r)}` : undefined } : null,
    {
      id: "size", k: "Issue size", v: sizeText(r),
      n: [r.size != null && r.size_parts ? `${partsText(r.size_parts)}, ${r.size_basis}` : r.size_basis && r.size_basis !== "stated" ? r.size_basis[0].toUpperCase() + r.size_basis.slice(1) : null,
        r.size_in_bids != null ? `The exchange's bid table covers ${croreText(r.size_in_bids)}; the rest is the anchor portion${r.anchor_shares ? ` (${sharesText(r.anchor_shares)} shares)` : ""}.` : null,
        sizeWasText(r),
      ].filter(Boolean).join(". ") || undefined,
    },
    us && r.shares != null ? { id: "shares", k: "Shares offered", v: sharesText(r.shares, "US") } : null,
    !us && r.anchor_shares ? { id: "anchor", k: "Goes to anchors", v: `${sharesText(r.anchor_shares)} shares`, n: "Large institutions that take their shares the day before bidding opens." } : null,
    !us && (r.fresh != null || r.fresh_cr != null) ? { id: "fresh", k: "Fresh issue", v: r.fresh != null ? `${sharesText(r.fresh)} shares` : croreText(r.fresh_cr), n: "New shares the company issues." } : null,
    !us && (r.ofs != null || r.ofs_cr != null) ? { id: "ofs", k: "Offer for sale", v: r.ofs != null ? `${sharesText(r.ofs)} shares` : croreText(r.ofs_cr), n: "Shares existing holders offer, as against new shares the company issues." } : null,
    !us && r.face_value != null ? { id: "face", k: "Face value", v: price(r.face_value, "INR", 2) } : null,
    !us && r.retail_max != null ? { id: "retail", k: "Most a retail bid can be", v: price(r.retail_max, "INR", 0) } : null,
    r.issue_type ? { id: "type", k: "Issue type", v: r.issue_type } : null,
    r.exchanges && r.exchanges.length > 0 ? { id: "lists", k: "Lists on", v: `${r.exchanges.join(" and ")}${r.segment === "sme" ? " (SME platform)" : ""}` } : null,
    us && r.exchange ? { id: "xch", k: "Lists on", v: r.exchange } : null,
    r.industry ? { id: "ind", k: "Industry", v: r.industry } : null,
    r.isin ? { id: "isin", k: "ISIN", v: r.isin } : null,
    managers && managers.length > 0 ? { id: "lm", k: "Lead managers", v: managers.join(", ") } : null,
    r.registrar || h?.registrar ? { id: "reg", k: "Registrar", v: r.registrar ?? h?.registrar, n: [h?.registrar_email, h?.registrar_phone].filter(Boolean).join(", ") || undefined } : null,
  ];
  return rows.filter((x): x is Line => !!x);
}
function Terms({ d }: { d: IpoDetail }) {
  return (
    <Card label="The issue" testId="ipo-terms" className="ipo-terms">
      <LineTable label="The terms of the issue" rows={termRows(d)} />
      <h3 className="k-sub">Dates</h3>
      <Dates d={d} />
    </Card>
  );
}


function dateRows(d: IpoDetail): Line[] {
  const r = d.ipo;
  const tt = "SEBI's timetable";
  let rows: Line[];
  if (r.market === "US") {
    const us: (Line | null)[] = [
      r.filed ? { id: "filed", k: "Filed with the SEC", v: fmtDate(r.filed) } : null,
      r.expected ? { id: "exp", k: "Expected to price", v: fmtDate(r.expected) } : null,
      r.priced ? { id: "priced", k: r.stage === "listed" ? "First trading day" : "Priced", v: fmtDate(r.priced), n: r.stage === "listed" ? undefined : "Trading starts next session." } : null,
    ];
    rows = us.filter((x): x is Line => !!x);
  } else {
    const inr: (Line | null)[] = [
      { id: "open", k: "Bidding opens", v: fmtDate(r.open) },
      { id: "close", k: "Bidding closes", v: <span data-testid="ipo-close-time-row">{fmtDate(r.close)}</span>, n: r.close_time ? <span data-testid="ipo-close-time">{clockText(r.close_time)} IST</span> : undefined },
      { id: "allot", k: "Allotment", v: expectedText(r.allotment, r.allotment_expected), n: r.allotment_expected ? `${tt}: the working day after bidding closes. The exchange publishes the actual day.` : undefined },
      r.credit ? { id: "credit", k: "Money unblocked or refunded, shares credited", v: `${fmtDate(r.credit)} (expected)`, n: `${tt}: two working days after bidding closes.` } : null,
      { id: "list", k: "Listing", v: expectedText(r.listing, r.listing_expected), n: r.listing_expected ? `${tt}: three working days after bidding closes. The exchange publishes the actual day.` : undefined },
    ];
    rows = inr.filter((x): x is Line => !!x);
  }
  return rows;
}
function Dates({ d }: { d: IpoDetail }) {
  const r = d.ipo;
  return (
    <>
      <div data-testid="ipo-dates"><LineTable label="The dates of the issue" rows={dateRows(d)} noteHead="Rule" /></div>
      {r.hours && <p className="k-note" data-testid="ipo-hours">Bidding hours as the exchange states them: {r.hours.replace(/\.+$/, "")}.</p>}
    </>
  );
}

/** Why no bids are shown, in words, while an issue has none. */
function noBids(d: IpoDetail) {
  if (d.subscription) return null;
  return d.ipo.market === "IN" && d.ipo.stage !== "listed" && d.ipo.stage !== "withdrawn" && d.ipo.stage !== "social" ? (
      <section className="viz-part" aria-label="Bids received" data-testid="ipo-bids">
        {/* an issue only BSE lists has no NSE page here: said as that, not as "no bids" (RC2A-005: the one open SME issue read as having none) */}
        {d.ipo.stage === "upcoming" ? <EmptyBox icon="list" tint="grey" name="Bidding has not opened" testId="ipo-no-bids">The bids received by category show here once it does{d.ipo.open ? `, from ${fmtDate(d.ipo.open, { year: false, weekday: true })}` : ""}, refreshed through the day.</EmptyBox>
          : !d.ipo.symbol && d.ipo.exchanges?.length === 1 && d.ipo.exchanges[0] === "BSE" ? <EmptyBox icon="list" tint="grey" name="Its bids are on BSE's own page" testId="ipo-no-bids">This issue is listed on BSE only. Its bids are not read here yet, so none are shown.</EmptyBox>
          : <EmptyBox icon="list" tint="grey" name="No bids to show" testId="ipo-no-bids">The exchange has no bids to show for this issue.</EmptyBox>}
      </section>
    ) : null;
}

function bidsTab(d: IpoDetail): Tab | null {
  const s = d.subscription;
  if (!s) return null;
  const rows = s.rows.some((r) => r.sr === "total") ? s.rows : [...s.rows, { label: "Whole issue", sr: "total", offered: null, bid: null, times: s.times }];
  const cols: Column<(typeof s.rows)[number]>[] = [
    { key: "c", header: "Category", rowHeader: true, wrap: true, cell: (r) => (r.sr === "total" ? <b>{r.label}</b> : r.label) },
    { key: "o", header: "Shares on offer", numeric: true, cell: (r) => sharesText(r.offered) },
    { key: "b", header: "Shares bid for", numeric: true, cell: (r) => sharesText(r.bid) },
    { key: "t", header: "Times", numeric: true, info: "Shares bid for divided by shares on offer in the category.", cell: (r) => (r.times != null ? timesText(r.times).replace(" times", "×") : "–") },
  ];
  return { label: "Bids received by category", rows, rowKey: (r) => r.sr, columns: cols };
}
function Bids({ d, t }: { d: IpoDetail; t: Tab }) {
  const s = d.subscription!;
  const at = s.as_of ? asOf(s.as_of.replace(" ", "T") + ":00+05:30", { tz: marketTz("IN") }) : null;
  return (
    <Card label="Bids received" testId="ipo-bids">
      <CardHead level={2} title="Bids received" info="By category, over both exchanges, as the exchange publishes them. While the issue is open the figures move through the day; the final ones are published after the close."
        infoLabel="About the bids" actions={d.subscription?.live ? <Badge tone="live">Live</Badge> : undefined} />
      <DataTable stack {...t} />
      <p className="k-note" data-testid="ipo-bids-asof">Whole issue {timesText(s.times)}{at ? `, as of ${at}` : ""}.</p>
      {d.ipo.segment === "sme" && <p className="k-note">An SME issue's exchange page gives the bids per category without the shares reserved for each, so only the whole issue has a count of times.</p>}
    </Card>
  );
}

function listingTab(d: IpoDetail): Tab | null {
  const p = d.perf;
  const r = d.ipo;
  if (r.stage !== "listed" || !p) return null;
  const chg = (v: number | null | undefined) => (v == null ? "–" : <Signed value={v} fmt={(x) => pct(x, 1)} />);
  type Row = { id: string; k: string; v: number | null | undefined; c: number | null | undefined };
  const rows: Row[] = [
    { id: "issue", k: "Issue price", v: p.issue_price, c: undefined },
    ...(p.listing_price != null ? [{ id: "list", k: "Listing price", v: p.listing_price, c: p.listing_change_pct }] : []),
    { id: "day", k: "First day's close", v: p.day_close, c: p.day_change_pct },
    { id: "now", k: p.latest_date ? `Close on ${fmtDate(p.latest_date, { year: false })}` : "Latest", v: p.latest, c: p.change_pct },
  ];
  return { label: "Trading against the issue price", rows, rowKey: (x) => x.id, columns: [
    { key: "k", header: "Item", rowHeader: true, cell: (x) => x.k },
    { key: "v", header: "Price", numeric: true, cell: (x) => price(x.v, r.currency, 2) },
    { key: "c", header: "Against the issue price", numeric: true, cell: (x) => (x.id === "issue" ? "–" : chg(x.c)) },
  ] };
}
function Listing({ d, t }: { d: IpoDetail; t: Tab }) {
  const p = d.perf!, r = d.ipo;
  return (
    <Card label="After listing" testId="ipo-listing">
      <CardHead level={2} title="After listing" info={`${p.basis === "exchange"
        ? "From the exchange's own table of how its listed issues have traded: the first day's close and the latest price against the issue price."
        : "The listing price is the first session's opening price; the latest is the latest daily close. Each against the issue price."}${r.price_source ? ` ${BASE_PRICE}` : ""}`} infoLabel="About these prices" />
      <DataTable {...t} />
      <p className="k-small">{r.company_link ? <Link className="link" to={r.company_link}>Open {r.name}'s company page</Link> : null}
        {r.company_link ? ": its day one, charts, results and filings." : null}</p>
    </Card>
  );
}

const pageOf = (page?: number) => (page ? `Page ${page} of the PDF.` : "");
/** The unread document's words: none found, or not read yet. Null once it is read. */
function waiting(d: IpoDetail): string | null {
  const f = d.facts;
  if (f.state === "none") return `No offer document has been found for this issue yet. ${d.ipo.market === "IN" ? "The draft and red herring prospectuses filed with SEBI are listed under Documents once they are." : "The registration statement and prospectus filed with the SEC are listed under Documents once they are."}`;
  if (f.state === "pending") return `The ${f.kind ?? "offer document"} is read automatically a few at a time. What it says about the promoters, the objects and the figures shows here once it has been. Open it under Documents meanwhile.`;
  return null;
}

const docRead = (f: Facts) => !!(f.promoters?.length || f.selling?.length || f.objects || f.utilisation || f.financials || f.kpis || f.holding || f.peers || f.risks?.length || f.split || f.statements || f.cost);

/** Who the shares are for, as the document's own table splits them. */
function splitTab(f: Facts): Tab | null {
  const s = f.split;
  if (!s?.rows.length) return null;
  const whole = s.rows.find((x) => x.key === "total")?.shares;
  const rows = [...s.rows, ...(s.before != null ? [{ key: "before", label: "Shares before the offer", shares: s.before }] : []), ...(s.after != null ? [{ key: "after", label: "Shares after the offer", shares: s.after }] : [])] as (typeof s.rows)[number][];
  return { label: "How the offer is split", rows, rowKey: (x) => x.key, columns: [
    { key: "l", header: "Part of the offer", rowHeader: true, wrap: true, cell: (x) => x.label },
    { key: "s", header: "Shares", numeric: true, cell: (x) => (x.shares == null ? "–" : sharesText(x.shares)) },
    { key: "a", header: "Amount (₹ crore)", numeric: true, cell: (x) => figure(x.amount) },
    { key: "p", header: "Share of the offer", numeric: true, cell: (x) => (x.pct != null ? `${x.least ? "at least" : "at most"} ${figure(x.pct, 0)}% of the net offer` : whole && x.shares != null && !["before", "after"].includes(x.key) ? `${figure((x.shares / whole) * 100, 1)}%` : "–") },
  ] };
}

/** What the money is for: each object with its amount in ₹ crore and its share of the fresh issue, as the document gives them. */
function objectsTab(f: Facts, d: IpoDetail): Tab | null {
  const u = f.utilisation;
  if (u) return { label: "Objects of the issue", rows: objectRows(u.rows, freshCrore(d.ipo)), rowKey: (x) => String(x.n), columns: [
    { key: "n", header: "#", numeric: true, cell: (x) => x.n },
    { key: "l", header: "Object", rowHeader: true, wrap: true, cell: (x) => x.label },
    { key: "a", header: "Amount (₹ crore)", numeric: true, cell: (x) => (x.amount == null ? <span className="k-muted">Not given</span> : figure(x.amount)) },
    { key: "s", header: "Share of the fresh issue", numeric: true, cell: (x) => (x.share == null ? "–" : `${figure(x.share, 1)}%`) },
  ] };
  const t = f.objects?.table;
  return t ? { label: "Objects of the issue", rows: t.rows, rowKey: (_x, i) => String(i), columns: [
    { key: "l", header: "Object", rowHeader: true, wrap: true, cell: (x) => x.label },
    { key: "a", header: t.unit ? `Amount (${t.unit})` : "Amount", numeric: true, cell: (x) => x.figures ?? "–" },
  ] } : null;
}
/** The uses in the document's sentence, numbered: the row's download when it gives no table. */
function usesTab(f: Facts): Tab | null {
  const rows = objectLines(f);
  return rows.length ? { label: "Objects of the issue", rows, rowKey: (_x, i) => String(i), columns: [{ key: "l", header: "Object", rowHeader: true, wrap: true, cell: (x) => x.name }] } : null;
}
function Objects({ f, d, t }: { f: Facts; d: IpoDetail; t: Tab | null }) {
  const u = f.utilisation, fresh = freshCrore(d.ipo), rows = u ? objectRows(u.rows, fresh) : [];
  return (
    <Card label="What the money is for" testId="ipo-objects">
      <CardHead level={2} title="What the money is for" info="The objects of the fresh issue as the offer document lists them, with the amount it gives each. A share is the amount over the fresh issue's size." infoLabel="About the objects" />
      {u && t ? (
        <>
          <DataTable stack {...t} foot={rows.some((x) => x.amount != null) ? { n: "", l: "Amounts given", a: figure(rows.reduce((n, x) => n + (x.amount ?? 0), 0)), s: fresh ? `${figure((rows.reduce((n, x) => n + (x.amount ?? 0), 0) / fresh) * 100, 1)}%` : "–" } : undefined} />
          <p className="k-note">{fresh ? `Fresh issue ${croreText(fresh)}. ` : ""}An object with no amount is one the document gives none for at this stage (usually general corporate purposes, which it sizes after the price is set). {pageOf(u.page)}</p>
        </>
      ) : f.objects && (
        <div data-testid="ipo-objects-text">
          <p className="k-small">{f.objects.text}</p>
          {t && <DataTable {...t} />}
          <p className="k-note">The document's words. {pageOf(f.objects.page)}</p>
        </div>
      )}
    </Card>
  );
}

/** Promoters and the selling shareholders: one table, with who offers shares in this issue and what each paid for theirs. */
function ownersTab(f: Facts): Tab | null {
  const rows = ownerRows(f), some = (f.selling ?? []).length > 0;
  if (!rows.length) return null;
  return { label: "Promoters and selling shareholders", rows, rowKey: (x) => x.name, columns: [
    { key: "n", header: "Name", rowHeader: true, wrap: true, cell: (x) => x.name },
    { key: "r", header: "Role", cell: (x) => x.role },
    { key: "s", header: "Sells shares in this issue", cell: (x) => (x.sells ? "Yes" : some ? "No" : "–") },
    ...(f.cost ? [{ key: "h", header: "Shares", numeric: true, cell: (x) => (x.shares == null ? "–" : sharesText(x.shares)) }, { key: "c", header: "Average cost a share (₹)", numeric: true, cell: (x) => (x.cost == null ? "–" : x.cost === 0 ? "Nothing" : figure(x.cost)) }] as Tab["columns"] : []),
  ] };
}
function Owners({ d, f, t }: { d: IpoDetail; f: Facts; t: Tab }) {
  return (
    <Card label="Promoters and selling shareholders" testId="ipo-promoters">
      <CardHead level={2} title="Promoters and selling shareholders" info="The promoters are read from the offer document's cover; the selling shareholders from its table of the offer for sale. A holder who sells puts existing shares up in this issue. The cost is the document's average cost of acquisition, after any bonus shares and splits." infoLabel="About these names" />
      <DataTable stack {...t} />
      {!t.rows.some((x) => x.sells || x.role === "Selling shareholder") && <p className="k-note" data-testid="ipo-selling">{hasSale(d) ? "This issue includes shares sold by existing holders; the document's own table of who sells couldn't be read. Its cover names them." : "No shareholder sells in this issue: it is a fresh issue only, as far as the document's table shows."}</p>}
      {f.cost && <p className="k-note">The costs: {pageOf(f.cost.page)}</p>}
    </Card>
  );
}

const pctText = (v: number | null | undefined) => (v == null ? "–" : `${figure(v)}%`);
/** The two sides first, then every holder the document lists: one table. */
function holdingTab(f: Facts): Tab | null {
  const h = f.holding, s = h?.split;
  if (!h?.rows.length && !s) return null;
  type Row = { id: string; name: string; group?: string; total?: boolean; shares: number | null; pct: number | null; post: number | null };
  const rows: Row[] = [
    ...(s ? [{ id: "p", name: "Promoters and promoter group", total: true, shares: s.promoter_shares, pct: s.promoter_pct, post: s.post_promoter_pct ?? null },
      { id: "u", name: "Public and other holders", total: true, shares: s.public_shares, pct: s.public_pct, post: s.post_public_pct ?? null }] : []),
    ...(h?.rows ?? []).map((x, i) => ({ id: `h${i}`, name: x.name, group: x.group, total: x.total, shares: x.shares, pct: x.pct, post: x.post_pct })),
  ];
  return { label: "Shareholding before the offer", rows, rowKey: (x) => x.id, columns: [
    { key: "n", header: "Holder", rowHeader: true, wrap: true, cell: (x: Row) => (x.total ? <b>{x.name}</b> : <>{x.name}<span className="k-sub-line">{x.group}</span></>) },
    { key: "s", header: "Shares", numeric: true, cell: (x: Row) => sharesText(x.shares) },
    { key: "p", header: "Before the offer", numeric: true, cell: (x: Row) => pctText(x.pct) },
    ...(rows.some((x) => x.post != null) ? [{ key: "q", header: "After the offer", numeric: true, cell: (x: Row) => pctText(x.post) }] : []),
  ] };
}
function Holding({ f, t }: { f: Facts; t: Tab | null }) {
  const h = f.holding;
  // a table the rules couldn't read is said plainly, not left as an empty space (LO1-2)
  if (!t) {
    return (
      <Card label="Who holds the shares" testId="ipo-holding">
        <CardHead level={2} title="Who holds the shares" />
        <p className="k-small k-muted" data-testid="ipo-holding-unread">The shareholding table in this document couldn't be read by StratLab's fixed rules, so no figures are shown here. It is in the document's capital structure chapter (open it under Documents).</p>
      </Card>
    );
  }
  const s = h?.split;
  return (
    <Card label="Who holds the shares" testId="ipo-holding">
      <CardHead level={2} title="Who holds the shares" info="The document's own tables: its shareholding pattern for the promoter and public split, and its table of the promoters, the promoter group and other holders. After the offer is filled in once the price is set." infoLabel="About these tables" />
      <DataTable stack {...t} />
      <p className="k-note">As at the date the document gives.{!t.columns.some((c) => c.key === "q") ? " The holdings after the offer are filled in once the price is set." : ""}{" "}
        {s && h?.rows.length && s.page !== h.page ? `The split is on page ${s.page} of the PDF, the holders on page ${h.page}.` : pageOf(s && !h?.rows.length ? s.page : h?.page)}</p>
    </Card>
  );
}

/** Every year's figure the document gives: revenue and profit, earnings a share, then the balance sheet and the cash. */
function yearsTab(f: Facts): Tab | null {
  const fin = f.financials, st = f.statements;
  if (!fin && !st) return null;
  const years = fin?.years ?? st!.years;
  const own = (k: "basic" | "diluted") => (years.some((y) => epsOf(f, y)?.[k] != null) ? [{ key: `eps-${k}`, label: `Earnings per share, ${k} (₹)`, values: years.map((y) => epsOf(f, y)?.[k] ?? null), page: f.eps?.page }] : []);
  // a statement's column goes under its own year, whatever order the two tables run in
  const under = (vs: (number | null)[]) => years.map((y) => { const i = st!.years.findIndex((x) => yearKey(x) != null && yearKey(x) === yearKey(y)); return i < 0 ? null : vs[i]; });
  const rows = [...(fin?.rows ?? []).map((x) => ({ ...x, page: fin!.page })), ...own("basic"), ...own("diluted"), ...(st?.rows ?? []).map((x) => ({ key: x.key, label: x.label, values: under(x.values), page: x.page }))];
  type Row = (typeof rows)[number];
  const unit = fin?.unit ?? st!.unit, say = (x: Row, v: number | null) => (v == null ? "–" : x.key.startsWith("eps") ? <Signed value={v} fmt={(n) => figure(n)} /> : /profit|loss|income \(|net income|cash/i.test(x.label) ? <Signed value={v} fmt={(n) => amountText(n, unit)} /> : amountText(v, unit));      // colour only where a sign means a gain or a loss: a cost or an asset has none
  return { label: "Revenue and profit from the offer document", rows, rowKey: (x: Row) => x.key, columns: [
    { key: "l", header: unit, rowHeader: true, wrap: true, cell: (x: Row) => x.label },
    ...years.map((y, i) => ({ key: y, header: y, numeric: true, cell: (x: Row) => say(x, x.values[i]) })),
    { key: "g", header: "Latest year's change", numeric: true, cell: (x: Row) => { const g = growthPct(x.values[0], x.values[1]); return g == null ? "–" : <Signed value={g} fmt={(v) => pct(v, 1)} />; } },
    ...(st ? [{ key: "p", header: "Page", numeric: true, cell: (x: Row) => x.page ?? "–" }] : []),
  ] };
}
function Financials({ f, kind, t }: { f: Facts; kind: string; t: Tab }) {
  const part = otherEps(f);
  return (
    <Card label="Revenue and profit" testId="ipo-financials">
      <CardHead level={2} title="Revenue and profit" info={`From the restated summary financial information of the ${kind}. The change is the latest year against the one before; none is given where the year before was a loss.`} infoLabel="About these figures" />
      <DataTable stack {...t} />
      {part.length > 0 && <DataTable stack label="Earnings per share for the other periods given" rows={part} rowKey={(x) => x.period} columns={[
        { key: "p", header: "Other period", rowHeader: true, cell: (x) => periodText(x.period) }, { key: "b", header: "Earnings per share, basic (₹)", numeric: true, cell: (x) => figure(x.basic) }, { key: "d", header: "Diluted (₹)", numeric: true, cell: (x) => figure(x.diluted) }]} />}
      <p className="k-note">Year ends as the document gives them. {pageOf(f.financials?.page)}</p>
    </Card>
  );
}

function kpiTabs(f: Facts): { all: Tab; peers: Tab | null; period: string } | null {
  const k = f.kpis;
  if (!k) return null;
  const rows = KPI_LABELS.filter((l) => k.periods.some((p) => p.values[l.key] != null));
  const fiscal = k.periods.find((p) => /^fiscal|^(fy|financial year)/i.test(p.label) && KPI_LABELS.some((l) => p.peers[l.key]?.some((v) => v != null)));
  const peerRows = fiscal ? KPI_LABELS.filter((l) => fiscal.values[l.key] != null && fiscal.peers[l.key]?.some((v) => v != null)) : [];
  type Row = (typeof rows)[number];
  const name: Column<Row> = { key: "l", header: "Indicator", rowHeader: true, wrap: true, cell: (x) => x.label };
  return { period: fiscal ? periodText(fiscal.label) : "",
    all: { label: "Key indicators by period", rows, rowKey: (x: Row) => x.key, columns: [name, ...k.periods.map((p, i): Column<Row> => ({ key: `p${i}`, header: periodText(p.label), numeric: true, cell: (x) => kpiText(p.values[x.key], x.unit) }))] },
    peers: fiscal && peerRows.length ? { label: "Key indicators beside listed peers", rows: peerRows, rowKey: (x: Row) => x.key, columns: [name, { key: "c", header: "This company", numeric: true, cell: (x: Row) => kpiText(fiscal.values[x.key], x.unit) },
      ...k.peers.map((n, i): Column<Row> => ({ key: `n${i}`, header: n, numeric: true, cell: (x) => kpiText(fiscal.peers[x.key]?.[i], x.unit) }))] } : null };
}
const Indicators = ({ f, t }: { f: Facts; t: Tab }) => (
  <Card label="Key indicators" testId="ipo-kpis">
    <CardHead level={2} title="Key indicators" info="The document's table of the key performance indicators, as it gives them for each period. Amounts in ₹ crore; margins and returns in percent." infoLabel="About the indicators" />
    <DataTable grid {...t} />
    <p className="k-note">{pageOf(f.kpis?.page)}</p>
  </Card>
);
const PeerIndicators = ({ t, period }: { t: Tab; period: string }) => (
  <Card label="Key indicators beside listed peers" testId="ipo-peer-kpis">
    <CardHead level={2} title={`Beside its listed peers, ${period}`} info="The same indicators for the listed companies the document names as its peers, for the same period. A blank is one the document does not give." infoLabel="About the peers" />
    <DataTable stack {...t} />
  </Card>
);

function peersTab(f: Facts, d: IpoDetail): Tab | null {
  const t = f.peers, r = d.ipo;
  if (!t?.peers.length) return null;
  const top = r.price ?? r.high ?? null, eps = t.company.eps ?? f.eps?.rows[0]?.basic ?? null;
  type Row = { name: string; price: number | null; revenue: number | null | undefined; eps: number | null | undefined; nav: number | null | undefined; pe: number | null; ronw: number | null | undefined; own?: boolean };
  const rows: Row[] = [{ name: r.name, price: top, revenue: t.company.revenue, eps, nav: t.company.nav, pe: priceToEarnings(top, eps), ronw: t.company.ronw, own: true }, ...t.peers.map((p) => ({ ...p }))];
  return { label: "Price to earnings against listed peers", rows, rowKey: (x: Row) => x.name, columns: [
    { key: "n", header: "Company", rowHeader: true, wrap: true, cell: (x: Row) => (x.own ? <><b>{x.name}</b><span className="k-sub-line">at the {r.price != null ? "issue price" : "top of the price band"}</span></> : x.name) },
    { key: "p", header: "Price (₹)", numeric: true, cell: (x: Row) => figure(x.price) },
    { key: "r", header: "Revenue (₹ crore)", numeric: true, cell: (x: Row) => figure(x.revenue) },
    { key: "e", header: "Earnings per share (₹)", numeric: true, cell: (x: Row) => figure(x.eps) },
    { key: "v", header: "Book value per share (₹)", numeric: true, cell: (x: Row) => figure(x.nav) },
    { key: "pe", header: "Price to earnings", numeric: true, cell: (x: Row) => (x.pe == null ? "–" : `${figure(x.pe, 1)}×`) },
    { key: "ro", header: "Return on net worth", numeric: true, cell: (x: Row) => (x.ronw == null ? "–" : `${figure(x.ronw)}%`) },
  ] };
}
const Valuation = ({ f, t }: { f: Facts; t: Tab }) => (
  <Card label="Price against listed peers" testId="ipo-peers">
    <CardHead level={2} title="Price against listed peers" info="The document's table of the listed companies it compares this one with. The peers' prices are as at the date the document gives. This company's row is the top of its price band over its earnings per share for the last year the document gives." infoLabel="About this comparison" />
    <DataTable stack {...t} />
    <p className="k-note">{f.peers?.price_on ? `Peers' prices as on ${f.peers.price_on}. ` : ""}{pageOf(f.peers?.page)}</p>
  </Card>
);

/** Every risk the offer document numbers, in its order and its words, each with its page. */
const risksTab = (f: Facts): Tab | null => (f.risks?.length ? { label: "Risks the document names", rows: f.risks, rowKey: (x) => String(x.n), columns: [
  { key: "n", header: "#", numeric: true, cell: (x) => x.n },
  { key: "t", header: "Risk, as the document words it", rowHeader: true, wrap: true, cell: (x) => x.text },
  { key: "p", header: "Page", numeric: true, cell: (x) => x.page ?? "–" },
] } : null);
const Risks = ({ t }: { t: Tab }) => (
  <Card label="Risks the document names" testId="ipo-risks">
    <CardHead level={2} title="Risks the document names" info="The headings of the risk factors in the offer document that are about this company, in its order and its words, with the page of the PDF each is on. The document explains each at length." infoLabel="About these risks" />
    <DataTable stack sort={false} {...t} />
  </Card>
);

/** The open cases and the possible dues: one table, a line each. */
function casesTab(f: Facts): Tab | null {
  const c = f.cases, o = f.contingent;
  if (!c && !o) return null;
  type Row = { id: string; who: string; what: string; count: number | null; amount: number | null; page?: number };
  const rows: Row[] = [...(c?.rows ?? []).map((x, i) => ({ id: `c${i}`, who: x.who, what: `${x.label}${x.side ? (x.side === "by" ? ", brought by them" : ", against them") : ""}`, count: x.count, amount: x.amount ?? null, page: c!.page })),
    ...(o ? [...(o.rows ?? []).map((x, i) => ({ id: `d${i}`, who: "Possible dues", what: x.label, count: null, amount: x.amount, page: o.page })), { id: "dues", who: "Possible dues, in all", what: o.on ? `on ${o.on}` : "", count: null, amount: o.amount, page: o.page }] : [])];
  return { label: "Open cases and possible dues", rows, rowKey: (x: Row) => x.id, columns: [
    { key: "w", header: "Whose", rowHeader: true, cell: (x: Row) => x.who }, { key: "k", header: "What", wrap: true, cell: (x: Row) => x.what },
    { key: "c", header: "Cases", numeric: true, cell: (x: Row) => x.count ?? "–" }, { key: "a", header: "Amount (₹ crore)", numeric: true, cell: (x: Row) => figure(x.amount) }, { key: "p", header: "Page", numeric: true, cell: (x: Row) => x.page ?? "–" },
  ] };
}
const saysTab = (f: Facts): Tab | null => (f.says?.length ? { label: "In the document's own words", rows: f.says, rowKey: (x) => x.key, columns: [
  { key: "l", header: "About", rowHeader: true, cell: (x) => x.label }, { key: "t", header: "The document's words", wrap: true, cell: (x) => x.text }, { key: "p", header: "Page", numeric: true, cell: (x) => x.page ?? "–" },
] } : null);

function usRows(f: Facts): Line[] {
  const u = f.us, n = (v: number) => sharesText(v, "US");
  return ([
    u?.company_shares != null ? { id: "cs", k: "Shares offered by the company", v: n(u.company_shares) } : null,
    u?.selling_shares != null ? { id: "ss", k: "Shares offered by selling stockholders", v: n(u.selling_shares) } : null,
    u?.option != null ? { id: "op", k: "Extra shares the underwriters may take", v: n(u.option) } : null,
    u?.price != null ? { id: "pr", k: "Offer price", v: price(u.price, "USD", 2) } : null,
    u?.range ? { id: "rg", k: "Price range on the cover", v: `${price(u.range[0], "USD", 2)} to ${price(u.range[1], "USD", 2)}` } : null,
    u?.discount != null ? { id: "ud", k: "The underwriters' cut a share", v: price(u.discount, "USD", 2), n: u.discount_total != null ? `${dollars(u.discount_total)} in all` : undefined } : null,
    u?.net_total != null ? { id: "nt", k: "Reaches the company", v: dollars(u.net_total), n: "Before the offering's own costs." } : null,
    u?.before != null ? { id: "sb", k: "Shares before the offering", v: n(u.before) } : null,
    u?.after != null ? { id: "sa", k: "Shares after the offering", v: n(u.after) } : null,
    u?.lockup_days != null ? { id: "lu", k: "Lock-up", v: `${u.lockup_days} days`, n: "How long the company, its directors and its holders have agreed not to trade their shares." } : null,
    u?.underwriters?.length ? { id: "uw", k: "Underwriters", v: u.underwriters.join(", ") } : null,
    u?.listing ? { id: "li", k: "Listing", v: `${u.listing}${u.symbol ? `, symbol ${u.symbol}` : ""}` } : null,
    u?.proceeds ? { id: "up", k: "Use of proceeds", v: <span data-testid="ipo-proceeds">{u.proceeds}</span>, n: "The document's words." } : null,
  ] as (Line | null)[]).filter((x): x is Line => !!x);
}

/** Said in the card's own quiet style when the summary couldn't be written just now (the AI unavailable): it is queued, never a red error
 * (item 40, owner 30 Oct: a red "Today's summary limit is reached" on an IPO page). */
export const SUMMARY_QUEUED = "The written summary of this document is queued and is usually ready within a day.";
export const SUMMARY_TABLES = "The figures above are read from the document already.";

function SummaryCard({ d, sum, onWrite, busy, queued }: { d: IpoDetail; sum: Summary; onWrite: () => void; busy: boolean; queued: boolean }) {
  const kind = sum.kind ?? "offer document";
  if (sum.state === "locked") {
    return (
      <Card label="Summary of the offer document" testId="ipo-summary">
        <CardHead level={2} title="Summary of the offer document" />
        <PlanNote plan="basic">The summary of the offer document is on the {sum.plan} plan. The figures above and the document itself stay free.</PlanNote>
        <LockedPreview title="the summary" actions={false} points={[
          "What the company does and where its money comes from.",
          "How its revenue splits by business segment, product or place, as the document gives it.",
          "Every statement comes with the words of the document it rests on.",
        ]} />
      </Card>
    );
  }
  const items = sum.items;
  const quotes = items ? [items.business && { id: "b", what: "The business", quote: items.business.quote }, ...(items.segments ?? []).map((s, i) => ({ id: `s${i}`, what: `Segment ${i + 1}`, quote: s.quote }))].filter(Boolean) as { id: string; what: string; quote: string }[] : [];
  return (
    <Card label="Summary of the offer document" testId="ipo-summary">
      <CardHead level={2} title="Business and segments" info={`Written once from the passages of the ${kind} and kept for everyone. A statement stays only when the words it quotes are really in the document and every figure in it is in those words. It is not advice: open the document for the whole.`} infoLabel="About this summary" />
      {sum.state === "ready" && items ? (
        <>
          {items.business && <p className="k-small" data-testid="ipo-sum-business">{items.business.text}</p>}
          {items.segments.length > 0 && (
            <div data-testid="ipo-sum-segments">
              <DataTable stack label="How the revenue splits" rows={items.segments} rowKey={(x) => x.text} columns={[{ key: "t", header: "How the revenue splits, as the document gives it", rowHeader: true, wrap: true, cell: (x) => x.text }]} />
            </div>
          )}
          {quotes.length > 0 && (
            <Disclosure summary="Show the document's words" testId="ipo-sum-words">
              <DataTable stack label="The document's words behind each statement" rows={quotes} rowKey={(x) => x.id} columns={[
                { key: "w", header: "Statement", rowHeader: true, cell: (x) => x.what },
                { key: "q", header: "The document's words", wrap: true, cell: (x) => <q className="ipo-quote">{x.quote}</q> },
              ]} />
            </Disclosure>
          )}
          <p className="k-note">Written {sum.at ? asOf(sum.at) : ""} from the {kind}. Facts the document states, not a view on the issue. Figures are in the document's own units (₹ million or ₹ crore, as it writes them).</p>
        </>
      ) : sum.state === "none" ? (
        <p className="k-small k-muted">No offer document has been found for this issue yet, so there is nothing to summarise.</p>
      ) : sum.state === "problem" ? (
        <p className="k-small k-muted">{sum.message ?? "The document couldn't be summarised."}</p>
      ) : queued ? (
        <p className="k-small k-muted" data-testid="ipo-sum-queued">{SUMMARY_QUEUED}{d.ipo.market === "IN" ? ` ${SUMMARY_TABLES}` : ""}</p>
      ) : (
        <EmptyState title="The summary isn't written yet" action={{ label: busy ? "Reading the document…" : "Write it now", onClick: onWrite }}>
          It is written automatically, a few documents at a time. Reading a long offer document takes a minute or two.
        </EmptyState>
      )}
      {d.ipo.market === "IN" && sum.state === "pending" && !queued && <p className="k-note">The figures above are already read; this adds the business and its segments in words.</p>}
    </Card>
  );
}

const docsTab = (d: IpoDetail): Tab | null => (d.documents.length ? { label: "Offer documents", rows: d.documents, rowKey: (x) => x.url, columns: [
  { key: "d", header: "Document", rowHeader: true, wrap: true, cell: (x) => <a className="link" href={safeHref(x.url)} target="_blank" rel="noopener noreferrer">{x.label} ↗</a> },
  { key: "s", header: "From", cell: (x) => x.source },
  { key: "t", header: "Dated", cell: (x) => (x.date ? fmtDate(x.date) : "–") },
] } : null);
const Documents = ({ d, t }: { d: IpoDetail; t: Tab | null }) => (
  <Card label="Documents" testId="ipo-docs">
    <CardHead level={2} title="Documents" info={d.ipo.market === "IN" ? "The draft and red herring prospectuses filed with SEBI, and the exchange's copy of the red herring prospectus (a ZIP)." : "The registration statement, its amendments and the final prospectus filed with the SEC."} infoLabel="About these documents" />
    {t ? <DataTable stack {...t} /> : <p className="k-small k-muted">No offer document found yet.</p>}
  </Card>
);

/** "Remind me": every date of this one issue, whatever the general IPO alert is set to. */
function Remind({ d, onSave }: { d: IpoDetail; onSave: (id: string, yes: boolean) => void }) {
  const p: AlertPrefs = d.prefs, all = p.issues ?? [], on = all.includes(d.ipo.id), us = d.ipo.market === "US";
  return (
    <AlertPop text={on ? "Reminder on" : "Remind me"} on={on} label="Reminder for this issue" testId="ipo-remind">
      <div className="ipo-alerts" data-testid="ipo-remind-box">
        {p.allowed ? <CheckField checked={on} onChange={(yes) => onSave(d.ipo.id, yes)} label={us ? "Message me when this offering prices and starts trading" : "Message me when this issue opens, closes, is allotted and lists"} />
          : <PlanNote plan="basic">IPO alerts are on the {p.plan} plan: a message when an issue opens, closes, is allotted or lists. This page stays free, and so do its dates on the <Link className="link" to="/calendar">Calendar</Link>, which you can add to your phone's.</PlanNote>}
        {p.allowed && on && !p.channels.length && <p className="k-callout k-small" role="status">There is nowhere to send it yet: add a phone, Telegram or a confirmed email in <Link className="link" to="/settings#notifications">Settings</Link>.</p>}
        <p className="k-note">One message on the morning of each date. Alerts for every IPO are set on the <Link className="link" to={`/invest/ipos?m=${d.ipo.market}`}>IPOs page</Link>.</p>
      </div>
    </AlertPop>
  );
}

export function IpoPage() {
  const { id = "" } = useParams();
  const { fail } = useApp();
  const [d, setD] = useState<IpoDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [gone, setGone] = useState(false);            // the address names no issue: nothing to try again (RC5-004)
  const [busy, setBusy] = useState(false);
  const [queued, setQueued] = useState(false);
  const [business, setBusiness] = useState<string | null>(null);      // the summary's own line in the picture: only when it was there as the page opened, so nothing moves while it is read below
  const alive = useRef(true);
  useEffect(() => () => { alive.current = false; }, []);
  const load = useCallback((quiet = false) => {
    if (!quiet) { setD(null); setError(null); setGone(false); }
    ipoApi.one(id).then((x) => { setD(x); if (!quiet) setBusiness(x.summary.items?.business?.text ?? null); }).catch((e) => {
      if (quiet) return;
      setGone(e instanceof ApiError && e.status === 404);
      setError(e instanceof ApiError ? e.message : "This IPO couldn't be read just now.");
    });
  }, [id]);
  useEffect(() => { load(); }, [load]);
  useLiveRefresh(d?.ipo.stage === "open", () => load(true));       // each minute while bidding is open (LIVE-1; was every two)
  // Item 41 (owner, 30 Oct): the summary is written on the spot for whoever opens the issue. While another document is being read
  // ("busy") the page waits and asks again by itself; when the AI can't be reached the card says, calmly, that it is queued.
  const write = async () => {
    setBusy(true); setQueued(false);
    try {
      for (let tries = 0; ; tries++) {
        try {
          const got = await ipoApi.summary(id);
          if (alive.current) setD((cur) => (cur ? { ...cur, facts: got.facts, summary: got.summary } : cur));
          return;
        } catch (e) {
          if (e instanceof ApiError && e.status === 429 && e.code === "busy" && tries < 10 && alive.current) {
            await new Promise((ok) => window.setTimeout(ok, 15_000));
            continue;
          }
          if (e instanceof ApiError && (e.status === 429 || e.status === 503)) { if (alive.current) setQueued(true); return; }
          throw e;
        }
      }
    } catch (e) { fail(e); } finally { if (alive.current) setBusy(false); }
  };

  // the whole choice goes in every save: a tick on and off again take turns
  const change = useKept(d?.prefs, ({ on, events, markets, sme, issues }) => ipoApi.saveAlerts({ on, events, markets, sme, issues: issues ?? [] }), (prefs) => setD((cur) => (cur ? { ...cur, prefs } : cur)));
  const remind = (id: string, yes: boolean) => { change((p) => ({ ...p, issues: [...(p.issues ?? []).filter((x) => x !== id), ...(yes ? [id] : [])] })).catch(fail); };

  const r = d?.ipo;
  const badge = r ? badgeOf(r) : null;
  const next = r ? nextWords(r, istToday()) : null;
  const lede = r ? [r.market === "IN" ? `${r.segment === "sme" ? "SME" : "Main board"} issue` : "US offering", r.symbol,
    !next && r.open && r.close ? `bidding ${spanText(r.open, r.close)}` : null, next].filter(Boolean).join(" · ") : error ? undefined : <>&nbsp;</>;      // its line is held while the issue is read, so nothing moves
  const doc = d ? mainDoc(d.documents) : null;
  return (
    // the reminder's plan note is in the box under its button, the summary's in its own row
    <div className="k-page ipo-page" data-plan-notes="">
      <CalmHead eyebrow={eyebrowOf("/invest/ipos")} title={r ? shortName(r.name) : "IPO"} label={r?.name} lede={lede}
        info={r ? "One share issue, from its own offer document and the exchange's notices. Facts, not advice." : undefined} infoLabel="About this page">
        {!error && <span className="ipo-stage">{badge && <Badge tone={badge.tone}>{badge.word}</Badge>}</span>}
        <Link className="btn quiet" to={`/invest/ipos?m=${r?.market ?? "IN"}`}>All IPOs</Link>
        {d && r && (r.stage === "upcoming" || r.stage === "open" || r.stage === "closed") && <Remind d={d} onSave={remind} />}
        {doc && <a className="btn ipo-doc-btn" href={safeHref(doc.url)} target="_blank" rel="noopener noreferrer" title={doc.label}><Download size={16} />{/DRHP|draft/i.test(doc.kind) ? "Draft prospectus" : "Prospectus"}</a>}
      </CalmHead>
      {error ? (gone ? <ErrorState title="That IPO isn't on the list">The address may be old, or the issue was taken off the list. Every issue the exchanges list is on the IPOs page.</ErrorState>
        : <ErrorState title="This IPO couldn't be read" action={{ label: "Try again", onClick: () => load() }}>{error}</ErrorState>)
        : !d ? <Card className="viz-card"><PictureWait high={1100} label="Reading the issue" /></Card> : (
        <>
          {d.ipo.stage === "withdrawn" && <p className="k-callout k-small" role="status" data-testid="ipo-not-gone-ahead">The exchange lists this issue as {(d.ipo.issue_status ?? "withdrawn")}. The dates and price band below are the ones announced before; no bidding, allotment or listing follows from them.</p>}
          {d.ipo.stage === "social" && <p className="k-callout k-small" role="status" data-testid="ipo-social-note">This is a fund raise on the Social Stock Exchange, not an IPO of shares. It is listed here only because the exchange lists it beside the IPOs.</p>}
          <IpoCard d={d} business={business} bids={noBids(d)} />
          {waiting(d) && <Card compact label="From the offer document" testId="ipo-facts"><p className="k-small k-muted">{waiting(d)}</p></Card>}
          {d.ipo.market === "IN" && d.facts.state === "ready" && !docRead(d.facts) && <Card compact label="From the offer document" testId="ipo-facts"><p className="k-small k-muted">The rules couldn't read the cover or the summary tables of this document. Open it under Documents.</p></Card>}
          <Behind page="ipo" rows={rowsOf(d, <SummaryCard d={d} sum={d.summary} onWrite={write} busy={busy} queued={queued} />)} />
          <p className="k-note">Facts from the exchange and the offer document, not advice.</p>
        </>
      )}
    </div>
  );
}

/** The issue's own table stays open, and once it trades how it has done; the rest of what the document says is a box each, under short names, its drawing over its table. */
const IMPORTANT: Record<string, Open> = { issue: "wide", listing: "wide" };
const LOOK: Record<string, [IconName, Tint]> = { bids: ["list", "orange"], prospectus: ["doc", "blue"], split: ["pie", "purple"], objects: ["wallet", "green"], owners: ["people", "purple"], holding: ["people", "blue"], years: ["pulse", "blue"], kpis: ["bars", "green"], "peer-kpis": ["scale", "teal"],
  peers: ["building", "gold"], risks: ["warn", "red"], cases: ["receipt", "orange"], words: ["news", "grey"], summary: ["doc", "green"], docs: ["doc", "grey"] };
const SHORT: Record<string, string> = { owners: "Promoters and who sells", years: "Its sales and profit", bids: "Bids received, by group", kpis: "Key indicators", "peer-kpis": "Indicators beside peers", peers: "Its largest listed peers", cases: "Court cases and dues", words: "In its own words" };
/** The page's parts: a table a kind, each named with its count and what it holds. */
function rowsOf(d: IpoDetail, summary: ReactNode): (BehindRow | null | false)[] {
  const f = d.facts, us = d.ipo.market === "US", kind = f.kind ?? "offer document", sum = d.summary, k = kpiTabs(f), years = yearsTab(f), own = f.state === "ready" && !us;
  const row = (id: string, name: string, what: string, t: Tab | null, body: (t: Tab) => ReactNode, count: number | null = t?.rows.length ?? null): BehindRow | null =>
    t && { id, name, open: IMPORTANT[id], icon: LOOK[id]?.[0], tint: LOOK[id]?.[1], tab: SHORT[id], count, what, csv: { name: `${shortName(d.ipo.name)} ${name}`, label: t.label, columns: t.columns, rows: t.rows }, body: () => <BehindPart label={name}>{body(t)}</BehindPart> };
  const said = lineTab("From the prospectus", usRows(f));
  return [
    row("issue", "The issue and its dates", us ? "price, size, exchange, and each date" : "price band, lot, size, each date and SEBI's rule for it", lineTab("The issue and its dates", [...termRows(d), ...dateRows(d)]), () => <Terms d={d} />, null),
    row("bids", "Bids received", "by category: shares on offer, shares bid for, times", bidsTab(d), (t) => <Bids d={d} t={t} />),
    row("listing", "After listing", "the first trade, the first close and the latest, against the issue price", listingTab(d), (t) => <Listing d={d} t={t} />),
    us && usRows(f).length > 0 && row("prospectus", "From the prospectus", "shares, price, the underwriters' cut, the lock-up", said, () => <Card label="From the prospectus" testId="ipo-facts"><LineTable label="From the prospectus" rows={usRows(f)} /></Card>),
    row("split", "How the offer is split", "new and sold shares, and who each part is for", splitTab(f), (t) => <Card label="How the offer is split" testId="ipo-split"><DataTable stack sort={false} {...t} /><p className="k-note">{pageOf(f.split?.page)}</p></Card>),
    !!(f.utilisation || f.objects) && { ...(row("objects", "What the money is for", "each use, its amount and its share of the new money", objectsTab(f, d) ?? usesTab(f), () => null) ?? { id: "objects", name: "What the money is for", what: "in the document's words" }), body: () => <BehindPart label="What the money is for"><UseBars f={f} /><Objects f={f} d={d} t={objectsTab(f, d)} /></BehindPart> },
    row("owners", "Promoters and who sells", "each one's role, who offers shares here, what they paid", ownersTab(f), (t) => <><PaidBars d={d} f={f} /><Owners d={d} f={f} t={t} /></>),
    !!(holdingTab(f) || (own && f.holding_unread)) && { ...(row("holding", "Who holds the shares", "each holder's shares, before and after the offer", holdingTab(f), () => null) ?? { id: "holding", name: "Who holds the shares", what: "the document's table couldn't be read" }), body: () => <BehindPart label="Who holds the shares"><Holding f={f} t={holdingTab(f)} /></BehindPart> },
    row("years", "Year by year", us ? "revenue, operating result, net income" : "revenue, profit, earnings a share, assets, cash", years, (t) => <><Years f={f} /><Financials f={f} kind={kind} t={t} /></>),
    row("kpis", "Key indicators", "margins, returns and debt, a column a period", k?.all ?? null, (t) => <Indicators f={f} t={t} />),
    row("peer-kpis", "Indicators beside its listed peers", k?.period ?? "", k?.peers ?? null, (t) => <PeerIndicators t={t} period={k!.period} />),
    row("peers", "Price against its listed peers", "price to earnings, book value, return on net worth", peersTab(f, d), (t) => <><PeerBars d={d} f={f} /><Valuation f={f} t={t} /></>),
    row("risks", "Risks it names", "each in the document's words, with its page", risksTab(f), (t) => <Risks t={t} />),
    row("cases", "Court cases and possible dues", "whose, of what kind, how many, how much", casesTab(f), (t) => <Card label="Court cases and possible dues" testId="ipo-cases-table"><DataTable stack sort={false} {...t} /></Card>),
    row("words", "In the document's own words", "customers, orders, staff and more, with the page", saysTab(f), (t) => <Card label="In the document's own words" testId="ipo-words"><DataTable stack sort={false} {...t} /></Card>),
    { id: "summary", icon: "doc", tint: "green", tab: "Summary of the offer document", name: "Summary of the offer document", what: sum.state === "locked" ? `the business and its segments in words, on the ${sum.plan} plan` : sum.state === "ready" ? "the business and its segments, with the words behind each line" : "the business and its segments in words", body: () => <BehindPart label="Summary of the offer document">{summary}</BehindPart> },
    { ...(row("docs", "Documents", "each filing, where it is from and its date", docsTab(d), () => null) ?? { id: "docs", icon: "doc", name: "Documents", what: "none found yet" }), body: () => <BehindPart label="Documents"><Documents d={d} t={docsTab(d)} /></BehindPart> },
    { id: "made", name: "How these figures are made", what: "where the dates, bids and the document's facts come from", body: () => <HowMade>
      <p data-testid="ipo-note">{d.note}</p>
      {f.state === "ready" && <p>Read by fixed rules from the places the {kind} puts these, each with the page of the PDF it is on{f.pages_read ? ` (its first ${f.pages_read} pages are read)` : ""}. A fact the rules can't find is left out, not guessed. Open the document for everything else.</p>}</HowMade> },
  ];
}

export default IpoPage;
