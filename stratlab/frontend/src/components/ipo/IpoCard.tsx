import type { CSSProperties, ReactNode } from "react";
import { Link } from "react-router-dom";
import { istToday, price } from "../../lib/format";
import type { Facts, IpoDetail, IpoRow } from "../../lib/ipo";
import { figure, priceToEarnings, timesText } from "../../lib/ipoText";
import { amountText, bidBars, hoursText, ipoDays, ipoFigures, keptFor, moneyWent, objectLines, ownedAfter, ownerRows, yearBars, type PartOf, type Step, type Whole } from "../../lib/ipoOne";
import { withMeanings } from "../../content/words";
import { Badge, Card } from "../kit";
import { BoxRow, DateTile, FactBoxes, Rows, SplitBar, inDays, sharesOf, shareText, type Tint } from "../kit/blocks";
import { Info } from "../ui";
import { Figures } from "../invest/Figures";
import "./ipoCard.css";

/* One IPO drawn (Release 241, picture 71; the approved page of 29 Dec 2026): its six figures as tiles, the bids beside its dates, who owns it once it lists beside who the
 * shares are kept for, and what the company does. The rest of the offer document is in the boxes under it, each with its drawing (the exports below) over its table.
 * The sums are in lib/ipoOne.ts. */

const len = (v: number) => ({ "--v": `${v}%` }) as CSSProperties, line = (v: number | null) => (v == null ? undefined : ({ "--one": `${v}%` }) as CSSProperties);
const page = (kind: string | undefined, n?: number) => (n ? `${kind === "DRHP" ? "Draft" : "Prospectus"}, page ${n}` : null);

function Part({ title, side, info, testId, children }: { title: ReactNode; side?: ReactNode; info?: string; testId?: string; children: ReactNode }) {
  return (
    <section className="viz-part ipo-part" aria-label={typeof title === "string" ? title : undefined} data-testid={testId}>
      <div className="viz-headline"><div className="ipo-h2"><h2>{title}</h2>{info && <Info label={`About ${String(title).toLowerCase()}`}>{info}</Info>}</div>{side && <span className="k-note">{side}</span>}</div>
      {children}
    </section>
  );
}

const DAY_TINT: Record<string, Tint> = { open: "green", close: "orange", allotment: "gold", credit: "purple", listing: "blue", filed: "grey", expected: "gold", priced: "blue" };
/** Its days, a row each: the day as a tile, what it is, and how far off it is. The next one is outlined. */
function Dates({ steps, today, hours }: { steps: Step[]; today: string; hours: string | null }) {
  const weekday = (iso: string) => new Date(`${iso.slice(0, 10)}T00:00:00Z`).toLocaleDateString("en-GB", { weekday: "long", timeZone: "UTC" });
  const far = (s: Step) => (!s.done ? inDays(s.day, today) : s.expected ? "by the timetable" : weekday(s.day));
  return (
    <Part title="The dates" testId="ipo-when">
      <Rows label="The dates of the issue">
        {steps.map((s) => <BoxRow key={s.id} testId={`ipo-day-${s.id}`} lead={<DateTile date={s.day} tint={DAY_TINT[s.id]} year={s.day.slice(0, 4) !== today.slice(0, 4) && s.done} />} name={s.name} on={s.next} value={<span className="ipo-far">{far(s)}</span>} under={s.expected && !s.done ? "expected" : undefined} />)}
      </Rows>
      {hours && <p className="k-note">{hours}</p>}
    </Part>
  );
}

const PART_TINT: Record<PartOf["key"], Tint> = { own: "blue", rest: "teal", sold: "orange", new: "green", a: "teal", b: "purple", c: "gold", d: "green", e: "grey" };
/** One whole cut into its parts: the bar, and under it each part's name, its count and its share. */
function WholeBar({ w, us, kind, info, testId }: { w: Whole; us: boolean; kind?: string; info?: string; testId?: string }) {
  const note = [w.note, page(kind, w.page) && `${page(kind, w.page)}.`].filter(Boolean).join(" "), pct = sharesOf(w.parts.map((p) => p.value));
  return (
    <Part title={w.title} info={info} testId={testId}>
      {/* under the title, never beside it: two of these stand side by side, and a long total broke one's head in two */}
      <p className="k-note ipo-total">{w.total}</p>
      <SplitBar label={w.title} parts={w.parts.map((p) => ({ id: p.name, name: p.name, value: p.value, tint: PART_TINT[p.key] }))} />
      <ul className="ipo-whole">
        {w.parts.map((p, i) => <li key={p.name}><i className="kb-dot" data-tint={PART_TINT[p.key]} aria-hidden="true" /><span>{p.name}<em>{p.words ?? p.value.toLocaleString(us ? "en-US" : "en-IN")}</em></span><b>{shareText(pct[i], p.value)}</b></li>)}
      </ul>
      {note && <p className="k-note">{note}</p>}
    </Part>
  );
}

interface Bar { name: ReactNode; title?: string; share: number; value: ReactNode; note?: ReactNode; tone?: "blue" | "ink" | "up" | "down" | "dash" | "orange"; id: string }
/** `one`: a line across every bar, where one is reached (a bid for every share). */
function BarList({ rows, label, one = null }: { rows: Bar[]; label: string; one?: number | null }) {
  return (
    <ul className="ipo-bars" aria-label={label} data-one={one == null ? undefined : ""} style={line(one)}>
      {rows.map((r) => <li key={r.id} data-tone={r.tone ?? "blue"}><span className="n" title={r.title}>{r.name}</span><i aria-hidden="true"><em style={len(r.share)} /></i><b>{r.value}</b>{r.note && <small>{r.note}</small>}</li>)}
    </ul>
  );
}

function Bids({ d }: { d: IpoDetail }) {
  const s = d.subscription, b = s ? bidBars(s) : null;
  if (!s || !b?.rows.length) return null;
  const open = d.ipo.stage === "open", times = s.times != null ? timesText(s.times) : null;
  return (
    <Part title={times ? `${open ? "Bids so far" : "Bids received"}: ${times} the shares on offer` : open ? "Bids so far" : "Bids received"} side={s.live && <Badge tone="live">Live</Badge>} testId="ipo-bid-bars"
      info="By category, over both exchanges, as the exchange publishes them. While the issue is open the figures move through the day; the final ones are published after the close.">
      <BarList label="Bids by category" one={b.one} rows={b.rows.map((x) => ({ id: x.full, title: x.full, ...x }))} />
      {b.one != null && <p className="k-note">The line across the bars is 1 time: every share on offer has a bid.</p>}
    </Part>
  );
}

/** What the company does, from the written summary, who handles the issue, and where else to read about it. */
function About({ d, business }: { d: IpoDetail; business: string | null }) {
  const f = d.facts, r = d.ipo, h = f.handlers, us = r.market === "US", managers = r.lead_managers?.length ? r.lead_managers : h?.managers ?? f.us?.underwriters ?? [], registrar = r.registrar ?? h?.registrar;
  if (!business && !managers.length && !registrar && !r.company_link && !d.public_page) return null;
  return (
    <Part title={business ? "What the company does" : "Who handles the issue"} side={business ? "summary of the offer document" : undefined} testId="ipo-business">
      {business && <p className="ipo-business">{business}</p>}
      <FactBoxes label="Who handles the issue" facts={[
        managers.length > 0 && { icon: "building", tint: "blue", name: us ? "Underwriters" : managers.length > 1 ? "Lead managers" : "Lead manager", text: managers.join(", ") },
        !!registrar && { icon: "receipt", tint: "purple", name: "Registrar", text: registrar },
        !!r.company_link && { icon: "line", tint: "green", name: <Link className="link" to={r.company_link}>{r.name}'s company page</Link>, text: "Its charts, results and filings." },
        // seo208: the issue's public page, which anyone can open without signing in: the address to share
        !!d.public_page && { icon: "globe", tint: "teal", name: "To share this issue", text: <span data-testid="ipo-public-page"><a className="link" href={d.public_page}>Its public page</a> opens without signing in.</span> },
      ]} />
    </Part>
  );
}

/* ---- the drawings that stand over a box's table ---- */

/** What the money is for: each use with its amount, the largest first drawn against it; uses without amounts are the table's alone. */
export function UseBars({ f }: { f: Facts }) {
  const rows = objectLines(f).filter((x) => x.amount != null && x.amount > 0), top = Math.max(0, ...rows.map((x) => x.amount!));
  if (rows.length < 2) return null;
  return <div className="ipo-draw"><BarList label="Each use and its amount" rows={rows.map((x, i) => ({ id: String(i), name: x.name, share: (x.amount! / top) * 100, value: `₹${figure(x.amount!)} cr` }))} /></div>;
}

export function Years({ f }: { f: Facts }) {
  const ys = yearBars(f), fin = f.financials;
  if (!ys.length || !fin) return null;
  return (
    <div className="ipo-draw" data-testid="ipo-years">
      <ul className="ipo-years">{ys.map((y) => <li key={y.year}><b>{y.year}</b><BarList label={`${y.year}, revenue and profit`} rows={y.rows.map((x) => ({ id: x.key, name: x.label, share: x.share, value: amountText(x.value, fin.unit), tone: x.key === "revenue" ? "blue" : x.value < 0 ? "down" : "up" }))} /></li>)}</ul>
    </div>
  );
}

/** A share's price over its earnings for the last year: this company's, at the top of its price band, beside the listed peers the document names. */
export function PeerBars({ d, f }: { d: IpoDetail; f: Facts }) {
  const t = f.peers, r = d.ipo, own = priceToEarnings(r.price ?? r.high, t?.company.eps ?? f.eps?.rows[0]?.basic);
  const rows = [...(own != null ? [{ name: r.name, pe: own, own: true }] : []), ...(t?.peers ?? []).filter((p) => p.pe != null && p.pe > 0).map((p) => ({ name: p.name, pe: p.pe!, own: false }))], top = Math.max(0, ...rows.map((x) => x.pe));
  if (rows.length < 2 || !t) return null;
  return (
    <div className="ipo-draw" data-testid="ipo-pe">
      <h3>Price for each rupee of profit</h3>
      <BarList label="Price to earnings beside listed peers" rows={rows.map((x) => ({ id: x.name, name: x.own ? <b>{x.name}</b> : x.name, share: (x.pe / top) * 100, value: `${figure(x.pe, 1)}x`, tone: x.own ? "blue" : "dash" }))} />
    </div>
  );
}

/** What its owners paid a share, against the price in this issue. */
export function PaidBars({ d, f }: { d: IpoDetail; f: Facts }) {
  const top = d.ipo.price ?? d.ipo.high, rows = ownerRows(f).filter((x) => x.cost != null);
  if (!rows.length) return null;
  return (
    <div className="ipo-draw" data-testid="ipo-paid">
      <h3>What its owners paid a share</h3>
      <BarList label="Average cost a share" rows={[...rows.map((x) => ({ id: x.name, name: x.name, share: top ? Math.min(100, (x.cost! / top) * 100) : 0, value: x.cost === 0 ? "Nothing" : price(x.cost!, "INR", 2), tone: "dash" as const })),
        ...(top ? [{ id: "issue", name: <b>{d.ipo.price != null ? "The issue price" : "The top of the price band"}</b>, share: 100, value: price(top, "INR", 2), tone: "blue" as const }] : [])]} />
    </div>
  );
}

/** Two parts side by side; one alone has the whole width. */
const Two = ({ a, b }: { a: ReactNode; b: ReactNode }) => (a && b ? <div className="viz-sides even">{a}{b}</div> : <>{a || b}</>);

export function IpoCard({ d, business, bids }: { d: IpoDetail; /** why no bids show yet, in words */ bids: ReactNode; /** what the company does, from the written summary */ business: string | null }) {
  const f = d.facts, r: IpoRow & { hours?: string } = d.ipo, us = r.market === "US", today = istToday();
  const figs = ipoFigures(d, today), steps = r.stage === "social" ? [] : ipoDays(d.ipo, today), own = ownedAfter(d), kept = keptFor(f), money = moneyWent(f);
  const drawn = d.subscription && bidBars(d.subscription).rows.length ? <Bids d={d} /> : null;
  return (
    <Card label={r.name} className="viz-card inv-board ipo-one" testId="ipo-picture">
      {figs.length > 1 && <Figures figures={withMeanings(figs.map(({ due, ...x }) => ({ ...x, tone: due ? "due" as const : x.tone })))} label={`${r.name}, the issue in figures`} />}
      <Two a={drawn} b={steps.length > 0 ? <Dates steps={steps} today={today} hours={us ? null : hoursText(r.hours)} /> : null} />
      {/* no bids yet: one line under the dates, which take the whole width; beside them it left half the card empty (31 Dec 2026) */}
      {!drawn && bids}
      <Two a={own && <WholeBar us={us} w={own} kind={f.kind} testId="ipo-owned" info="The shares there are today, from the document's shareholding table, and the new ones this issue adds." />}
        b={kept ? <WholeBar us={us} w={kept} kind={f.kind} testId="ipo-kept" info="The parts of the issue the document sets aside for each kind of bidder. Anchor investors are large institutions that take their shares the day before bidding opens." /> : money && <WholeBar us={us} w={money} testId="ipo-went" />} />
      {kept && money && <WholeBar us={us} w={money} testId="ipo-went" />}
      <About d={d} business={business} />
    </Card>
  );
}
