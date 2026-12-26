import type { CSSProperties, ReactNode } from "react";
import { Link } from "react-router-dom";
import { safeHref } from "../../lib/format";
import { inAppPath } from "../../lib/investUi";
import { briefPlaces, type BriefPart, type BriefTone, type IndexCell, type MoveRow } from "../../lib/news";
import { Spark } from "../kit/Spark";
import "./brief.css";

/* A brief's parts as the page draws them (Release 241, picture 55). Every word and figure is the server's own (newsletter/pictures.py), the ones its email
 * prints; only lengths are worked out here. */

const TONE: Record<BriefTone, string> = { up: "k-up", down: "k-down", flat: "k-muted" };
// lengths that are the data itself
const at = (share: number) => ({ "--at": `${(share * 100).toFixed(2)}%` }) as CSSProperties;
const bar = (from: number, long: number): CSSProperties => ({ left: `${from}%`, width: `${long}%` });
const grow = (n: number): CSSProperties => ({ flexGrow: n });

/** An address on this site opens in the app, a story's in a new tab; without one the words stand alone. */
function To({ href, children }: { href?: string | null; children: string }) {
  const safe = safeHref(href);
  if (!safe) return <>{children}</>;
  const inApp = inAppPath(safe, window.location);
  return inApp ? <Link className="link" to={inApp}>{children}</Link> : <a className="link" href={safe} target="_blank" rel="noopener noreferrer">{children}</a>;
}

function Head({ p, children }: { p: { title: string; note?: string }; children?: ReactNode }) {
  return <div className="viz-headline"><h2>{p.title}</h2>{p.note && <span className="k-note">{p.note}</span>}{children}</div>;
}

function Index({ c }: { c: IndexCell }) {
  return (
    <div className="brief-cell">
      <span className="k-note">{c.name}</span>
      <b>{c.level}</b>
      <span className={`brief-move ${TONE[c.tone]}`}>{c.text}</span>
      {c.at != null && <span className="brief-year" style={at(c.at)} role="img" aria-label={`Its last 52 weeks ran from ${c.low} to ${c.high}`} title={`52 weeks: ${c.low} to ${c.high}`}><i /></span>}
      {c.under && <span className="k-note brief-under">{c.under}</span>}
    </div>
  );
}

/** Names with a bar from a middle line, left for a fall and right for a rise, and the figure at the end. */
function Bars({ rows, gap, testId }: { rows: MoveRow[]; gap?: number | null; testId: string }) {
  const lo = Math.max(0, ...rows.map((r) => -r.v)), hi = Math.max(0, ...rows.map((r) => r.v)), all = lo + hi || 1, zero = (lo / all) * 100;
  return (
    <ul className="brief-bars" data-testid={testId}>
      {rows.map((r, i) => {
        const long = Math.max(0.8, (Math.abs(r.v) / all) * 100);
        return (
          <li key={r.s ?? r.name} data-gap={gap === i ? "" : undefined}>
            <span className="brief-name"><To href={r.href}>{r.name}</To>{(r.move || r.n != null) && <small title={r.n != null ? `${r.n} companies` : undefined}>{r.move ?? r.n}</small>}</span>
            <span className="brief-bar" style={at(zero / 100)} aria-hidden="true"><i className={r.tone} style={bar(r.v < 0 ? zero - long : zero, long)} /></span>
            <b className={TONE[r.tone]}>{r.text}</b>
          </li>);
      })}
    </ul>
  );
}

function draw(p: BriefPart): ReactNode {
  switch (p.id) {
    case "indices": return <div className="brief-cells" role="group" aria-label={p.title}>{p.cells.map((c) => <Index key={c.name} c={c} />)}</div>;
    case "breadth": return (
      <><Head p={p} />
        <div className="brief-split" aria-hidden="true">{p.up > 0 && <i className="up" style={grow(p.up)} />}{p.same > 0 && <i style={grow(p.same)} />}{p.down > 0 && <i className="down" style={grow(p.down)} />}</div></>);
    case "industries": return <><Head p={p} /><Bars rows={p.rows} gap={p.gap} testId="brief-industries" /></>;
    case "movers": return <><Head p={p} /><Bars rows={p.rows} testId="brief-movers" /></>;
    case "stage2": return (
      <><Head p={p} />
        <ul className="brief-stage">{p.rows.map((r) => (
          <li key={`${r.s}${r.rule}`}>
            <b><To href={r.href}>{r.name}</To></b>
            <span className="brief-spark">{r.spark && r.spark.length > 1 && <Spark values={r.spark} tone="neutral" height={28} label={`${r.name}, its last six months of closes`} />}</span>
            <span>{r.price}</span><b className={TONE[r.tone]}>{r.text}</b>
            <p className="k-note">{r.said}</p>
          </li>))}</ul></>);
    case "headlines": return (
      <><Head p={p} />
        <ul className="brief-news">{p.rows.map((r) => <li key={r.text}><span className="k-note">{r.when}</span><span>{r.text}{(r.source || r.href) && <> <small><To href={r.href}>{r.source || "Source"}</To></small></>}{r.lines?.map((x, k) => <span key={k} className="k-sub-line"><To href={x.href}>{x.t}</To></span>)}</span></li>)}</ul></>);
    case "next": case "dates": case "same": return (
      <><Head p={p} />
        {p.said?.map((x) => <p key={x} className="brief-said">{x}</p>)}
        {!!p.rows?.length && <ul className="brief-days">{p.rows.map((r, i) => <li key={i}><span className="k-note">{r.when}</span><span>{r.name && <><b><To href={r.href}>{r.name}</To></b> </>}{r.text}{r.at && <span className="k-muted">, {r.at}</span>}</span></li>)}</ul>}</>);
    case "moved": {
      const most = Math.max(1e-9, ...p.rows.map((r) => Math.abs(r.v ?? 0)));
      return (
        <><Head p={p} />
          <ul className="brief-moved">{p.rows.map((r, i) => (
            <li key={`${r.s}${i}`}>
              <span className="brief-name"><b><To href={r.href}>{r.name}</To></b><small>{r.price}</small></span>
              <span className="brief-bar" aria-hidden="true">{r.v != null && <i className={r.tone} style={bar(0, Math.max(0.8, (Math.abs(r.v) / most) * 100))} />}</span>
              <span className="brief-fig"><b className={TONE[r.tone]}>{r.text}</b><small>{r.since}</small></span>
              <ul>{r.lines.map((x, k) => <li key={k}><To href={x.href}>{x.t}</To></li>)}</ul>
            </li>))}</ul></>);
    }
    case "paper": return (
      <><Head p={p} />
        <ul className="brief-paper">{p.rows.map((r) => <li key={r.name}><span><b><To href={r.href}>{r.name}</To></b><small className="k-note">{r.note}</small></span><b className={TONE[r.tone]}>{r.text}</b></li>)}</ul></>);
  }
}

/** The parts in the server's order, the order its email has them in; on a computer some stand beside each other. */
export function BriefParts({ parts, only }: { parts: BriefPart[]; only?: string[] }) {
  const shown = only?.length ? parts.filter((p) => only.includes(p.id)) : parts;
  const place = briefPlaces(shown);
  return <>{shown.map((p) => <section key={p.id} className="brief-part" data-part={p.id} data-side={place[p.id]?.side} data-span={place[p.id]?.span} data-testid={`brief-${p.id}`} aria-label={p.title}>{draw(p)}</section>)}</>;
}
