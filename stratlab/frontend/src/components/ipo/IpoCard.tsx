import type { CSSProperties, ReactNode } from "react";
import { Link } from "react-router-dom";
import { fmtDate, istToday, price } from "../../lib/format";
import type { Facts, IpoDetail, IpoRow } from "../../lib/ipo";
import { figure, priceToEarnings, timesText } from "../../lib/ipoText";
import { amountText, bidBars, firstSentence, hoursText, ipoFigures, ipoWhen, keptFor, moneyWent, objectLines, ownedAfter, ownerRows, yearBars, type When, type Whole } from "../../lib/ipoOne";
import { Badge, Card } from "../kit";
import { Info } from "../ui";
import { FigureStrip } from "../viz";
import "./ipoCard.css";

/* One IPO drawn (Release 241, picture 71): its six figures, its days on a line, who owns it once it lists, what the money is for, who runs it and the risks its
 * offer document names, each with the page it is on. The sums are in lib/ipoOne.ts; every figure is in a table under the picture too. */

const len = (v: number) => ({ "--v": `${v}%` }) as CSSProperties, at = (v: number) => ({ "--x": `${v}%` }) as CSSProperties, grow = (v: number): CSSProperties => ({ flexGrow: Math.max(v, 0.5) });
const run = ([a, b]: [number, number]) => ({ "--x": `${a}%`, "--v": `${b - a}%` }) as CSSProperties;
const page = (kind: string | undefined, n?: number) => (n ? `${kind === "DRHP" ? "Draft" : "Prospectus"}, page ${n}` : null);
const day = (iso: string) => fmtDate(iso, { year: false, weekday: true });

function Part({ title, side, info, testId, children }: { title: string; side?: ReactNode; info?: string; testId?: string; children: ReactNode }) {
  return (
    <section className="viz-part ipo-part" aria-label={title} data-testid={testId}>
      <div className="viz-headline"><div className="ipo-h2"><h2>{title}</h2>{info && <Info label={`About ${title.toLowerCase()}`}>{info}</Info>}</div>{side && <span className="k-note">{side}</span>}</div>
      {children}
    </section>
  );
}

/** Its days on one line: the bidding as a bar, then each day after it, its date above and its name below. A narrow screen has them as a list. */
function Dates({ w, hours }: { w: When; hours: string | null }) {
  return (
    <Part title="The dates" side={hours} testId="ipo-when">
      <div className="ipo-line-box">
        <ol className="ipo-line" data-scale={w.scale ? "" : undefined}>
          {w.bid && <li className="run" aria-hidden="true" style={run(w.bid)} />}
          {w.today != null && <li className="now" style={at(w.today)}>Today</li>}
          {w.steps.map((s) => (
            <li key={s.id} data-step={s.id} data-low={s.low ? "" : undefined} data-done={s.done ? "" : undefined} style={at(s.at)}><b>{day(s.day)}</b><i aria-hidden="true" /><span>{s.name}</span></li>
          ))}
        </ol>
      </div>
    </Part>
  );
}

/** One whole cut into its parts: each as wide as its share, its share inside, its name and count under it. */
function WholeBar({ w, us, kind, info, testId }: { w: Whole; us: boolean; kind?: string; info?: string; testId?: string }) {
  const note = [w.note, page(kind, w.page) && `${page(kind, w.page)}.`].filter(Boolean).join(" ");
  const say = (p: Whole["parts"][number]) => `${p.name}, ${p.words ?? p.value.toLocaleString(us ? "en-US" : "en-IN")}`;
  const tight = w.parts.some((p) => p.pct < 9);      // a part too narrow for its own words: the words go in one line under the bar, each with its colour
  return (
    <Part title={w.title} side={w.total} info={info} testId={testId}>
      <ul className={tight ? "ipo-whole tight" : "ipo-whole"}>
        {w.parts.map((p) => (
          <li key={p.name} data-part={p.key} style={grow(p.pct)}>
            <i title={`${say(p)}, ${p.pct.toFixed(1)}%`}><b>{p.pct.toFixed(1)}%</b></i>
            <span>{say(p)}</span>
          </li>
        ))}
      </ul>
      {tight && <p className="ipo-key">{w.parts.map((p) => <span key={p.name} data-part={p.key}><i />{say(p)}{p.pct < 4 && <em>{p.pct.toFixed(1)}%</em>}</span>)}</p>}
      {note && <p className="k-note">{note}</p>}
    </Part>
  );
}

interface Bar { name: ReactNode; share: number; value: ReactNode; note?: ReactNode; tone?: "blue" | "ink" | "up" | "down" | "dash"; id: string }
function BarList({ rows, label }: { rows: Bar[]; label: string }) {
  return (
    <ul className="ipo-bars" aria-label={label}>
      {rows.map((r) => <li key={r.id} data-tone={r.tone ?? "blue"}><span className="n">{r.name}</span><i aria-hidden="true"><em style={len(r.share)} /></i><b>{r.value}</b>{r.note && <small>{r.note}</small>}</li>)}
    </ul>
  );
}

function MoneyAndPeople({ d, f }: { d: IpoDetail; f: Facts }) {
  const lines = objectLines(f), h = f.handlers, r = d.ipo, us = r.market === "US";
  const managers = r.lead_managers?.length ? r.lead_managers : h?.managers ?? f.us?.underwriters ?? [], registrar = r.registrar ?? h?.registrar;
  const words = us ? f.us?.proceeds : f.objects?.text, owners = ownerRows(f), promoters = owners.filter((x) => x.role === "Promoter").map((x) => x.name), sellers = owners.filter((x) => x.role !== "Promoter" && (x.sells || /sell/i.test(x.role)));
  if (!lines.length && !words && !promoters.length && !managers.length) return null;
  return (
    <section className="viz-part ipo-part" aria-label="What the money is for" data-testid="ipo-money">
      <div className="viz-headline"><h2>What the money is for</h2><span className="k-note">{page(f.kind, f.utilisation?.page ?? f.objects?.page)}</span></div>
      {lines.length > 0 ? (
        <ol className="ipo-uses">{lines.map((x, i) => <li key={i}><b aria-hidden="true">{i + 1}</b><span>{x.name}</span>{(x.amount != null || x.figures) && <em>{x.amount != null ? `₹${figure(x.amount)} cr` : x.figures}</em>}</li>)}</ol>
      ) : words ? <p className="ipo-words">{words}</p> : r.stage !== "filed" && <p className="k-note">The document's own list couldn't be read.</p>}
      {promoters.length > 0 && <><h3>Promoters</h3><p className="ipo-names">{promoters.join(", ")}</p></>}
      {sellers.length > 0 && <><h3>Also selling shares</h3><p className="ipo-names">{sellers.map((s) => s.name).join(", ")}</p></>}
      {(managers.length > 0 || registrar) && <><h3>Handled by</h3><p className="ipo-names">{managers.length > 0 && `${managers.join(", ")}, ${us ? (managers.length > 1 ? "underwriters" : "underwriter") : managers.length > 1 ? "lead managers" : "lead manager"}. `}{registrar && `${registrar}, registrar.`}</p></>}
    </section>
  );
}

/** Risks listed beside the money's use, in the document's order; every one is in the table below. */
const SHOWN = 5;
function Risks({ f, onAll }: { f: Facts; onAll: () => void }) {
  const xs = f.risks ?? [];
  if (!xs.length) return null;
  return (
    <section className="viz-part ipo-part" aria-label="Risks it names" data-testid="ipo-risk-list">
      <div className="viz-headline"><h2>Risks it names</h2>{xs.length > SHOWN ? <button type="button" className="link ipo-all" onClick={onAll}>{xs.length} in the full table</button> : <span className="k-note">The page is in the {f.kind === "DRHP" ? "draft" : "prospectus"}</span>}</div>
      <ul className="ipo-risks">{xs.slice(0, SHOWN).map((x) => <li key={x.n}><span title={x.text}>{firstSentence(x.text)}</span>{x.page && <em>page {x.page}</em>}</li>)}</ul>
    </section>
  );
}

function Years({ f }: { f: Facts }) {
  const ys = yearBars(f), fin = f.financials;
  if (!ys.length || !fin) return null;
  return (
    <Part title="Revenue and profit" side={page(f.kind, fin.page)} testId="ipo-years">
      <ul className="ipo-years">{ys.map((y) => <li key={y.year}><b>{y.year}</b><BarList label={`${y.year}, revenue and profit`} rows={y.rows.map((x) => ({ id: x.key, name: x.label, share: x.share, value: amountText(x.value, fin.unit), tone: x.key === "revenue" ? "dash" : x.value < 0 ? "down" : "up" }))} /></li>)}</ul>
    </Part>
  );
}

function Peers({ d, f }: { d: IpoDetail; f: Facts }) {
  const t = f.peers, r = d.ipo, own = priceToEarnings(r.price ?? r.high, t?.company.eps ?? f.eps?.rows[0]?.basic);
  const rows = [...(own != null ? [{ name: r.name, pe: own, own: true }] : []), ...(t?.peers ?? []).filter((p) => p.pe != null && p.pe > 0).map((p) => ({ name: p.name, pe: p.pe!, own: false }))], top = Math.max(0, ...rows.map((x) => x.pe));
  if (rows.length < 2 || !t) return null;
  return (
    <Part title="Price for each rupee of profit" side={page(f.kind, t.page)} testId="ipo-pe" info="The price to earnings: a share's price over its earnings for the last year. This company's is at the top of its price band; its listed peers are the ones the document itself names, at the prices and date it gives.">
      <BarList label="Price to earnings beside listed peers" rows={rows.map((x) => ({ id: x.name, name: x.own ? <b>{x.name}</b> : x.name, share: (x.pe / top) * 100, value: `${figure(x.pe, 1)}x`, tone: x.own ? "blue" : "dash" }))} />
    </Part>
  );
}

function Paid({ d, f }: { d: IpoDetail; f: Facts }) {
  const top = d.ipo.price ?? d.ipo.high, rows = ownerRows(f).filter((x) => x.cost != null);
  if (!rows.length) return null;
  return (
    <Part title="What its owners paid a share" side={page(f.kind, f.cost?.page)} testId="ipo-paid" info="The average cost of acquisition the document gives for its promoters and the holders who sell, after any bonus shares and splits. The bar is that cost against the price in this issue.">
      <BarList label="Average cost a share" rows={[...rows.map((x) => ({ id: x.name, name: x.name, share: top ? Math.min(100, (x.cost! / top) * 100) : 0, value: x.cost === 0 ? "Nothing" : price(x.cost!, "INR", 2), tone: "ink" as const })),
        ...(top ? [{ id: "issue", name: <b>{d.ipo.price != null ? "The issue price" : "The top of the price band"}</b>, share: 100, value: price(top, "INR", 2), tone: "blue" as const }] : [])]} />
    </Part>
  );
}

function Cases({ f }: { f: Facts }) {
  const c = f.cases, o = f.contingent;
  if (!c && !o) return null;
  return (
    <Part title="Court cases and possible dues" side={page(f.kind, c?.page ?? o?.page)} testId="ipo-cases" info="The cases still open are from the document's own summary table. Possible dues are its contingent liabilities: amounts it may have to pay, not in its accounts as owed.">
      <ul className="ipo-risks">
        {c && !c.rows.length && <li><span>The document's table lists no open case against the company, its promoters or its directors</span></li>}
        {c?.rows.map((x, i) => <li key={i}><span>{x.who}, {x.label.toLowerCase()}{x.side ? (x.side === "by" ? ", brought by them" : ", against them") : ""}: {x.count} {x.count === 1 ? "case" : "cases"}</span>{x.amount != null && <em>₹{figure(x.amount)} cr</em>}</li>)}
        {o && <li><span>Possible dues{o.on ? ` on ${o.on}` : ""}{c && o.page !== c.page ? `, page ${o.page}` : ""}</span><em>₹{figure(o.amount)} cr</em></li>}
      </ul>
    </Part>
  );
}

function Says({ f }: { f: Facts }) {
  if (!f.says?.length) return null;
  return (
    <Part title="In the document's own words" testId="ipo-says">
      <ul className="ipo-says">{f.says.map((s) => <li key={s.key}><h3>{s.label}{s.page && <em>page {s.page}</em>}</h3><p>{s.text}</p></li>)}</ul>
    </Part>
  );
}

function Bids({ d }: { d: IpoDetail }) {
  const s = d.subscription;
  if (!s) return null;
  const rows = bidBars(s);
  if (!rows.length) return null;
  return (
    <Part title="Bids received" side={<>{timesText(s.times)} the shares on offer{s.live && <> <Badge tone="live">Live</Badge></>}</>} testId="ipo-bid-bars" info="By category, over both exchanges, as the exchange publishes them. While the issue is open the figures move through the day; the final ones are published after the close.">
      <BarList label="Bids by category" rows={rows.map((x) => ({ id: x.name, ...x }))} />
    </Part>
  );
}

/** Two parts to a row in the order given; an odd one out takes a row of its own. */
function Pairs({ parts }: { parts: (ReactNode | null)[] }) {
  const live = parts.filter(Boolean), rows: ReactNode[][] = [];
  for (let i = 0; i < live.length; i += 2) rows.push(live.slice(i, i + 2));
  return <>{rows.map((r, i) => (r.length === 2 ? <div key={i} className="viz-sides even">{r[0]}{r[1]}</div> : <div key={i} className="ipo-solo">{r[0]}</div>))}</>;
}

export function IpoCard({ d, business, bids, onRisks }: { d: IpoDetail; /** why no bids show yet, in words */ bids: ReactNode; /** what the company does, from the written summary */ business: string | null; onRisks: () => void }) {
  const f = d.facts, r: IpoRow & { hours?: string } = d.ipo, us = r.market === "US", today = istToday();
  const figs = ipoFigures(d), when = r.stage === "social" ? null : ipoWhen(d.ipo, today), own = ownedAfter(d), kept = keptFor(f), money = moneyWent(f);
  const parts = [
    <MoneyAndPeople key="m" d={d} f={f} />, f.risks?.length ? <Risks key="r" f={f} onAll={onRisks} /> : null,
    yearBars(f).length ? <Years key="y" f={f} /> : null, f.peers && f.peers.peers.some((p) => p.pe) ? <Peers key="p" d={d} f={f} /> : null,
    f.cost ? <Paid key="c" d={d} f={f} /> : null, f.cases || f.contingent ? <Cases key="k" f={f} /> : null,
  ];
  return (
    <Card label={r.name} className="viz-card ipo-one" testId="ipo-picture">
      {figs.length > 1 && <FigureStrip figures={figs} label={`${r.name}, the issue in figures`} />}
      {business && <section className="viz-part ipo-part" aria-label="What the company does" data-testid="ipo-business"><p className="ipo-business">{business}</p></section>}
      <Bids d={d} />
      {when && <Dates w={when} hours={us ? null : hoursText(r.hours)} />}
      {bids}
      {own && <WholeBar us={us} w={own} kind={f.kind} testId="ipo-owned" info="The shares there are today, from the document's shareholding table, and the new ones this issue adds." />}
      {kept && <WholeBar us={us} w={kept} kind={f.kind} testId="ipo-kept" info="The parts of the issue the document sets aside for each kind of bidder. Anchor investors are large institutions that take their shares the day before bidding opens." />}
      {money && <WholeBar us={us} w={money} testId="ipo-went" />}
      <Pairs parts={parts} />
      <Says f={f} />
            {(d.ipo.company_link || d.public_page) && (
        <div className="ipo-links">
          {d.ipo.company_link && <Link className="link" to={d.ipo.company_link}>{r.name}'s company page</Link>}
          {/* seo208: the issue's public page, which anyone can open without signing in: the address to share */}
          {d.public_page && <span data-testid="ipo-public-page">To share this issue: <a className="link" href={d.public_page}>its public page</a>, which opens without signing in.</span>}
        </div>
      )}
    </Card>
  );
}
