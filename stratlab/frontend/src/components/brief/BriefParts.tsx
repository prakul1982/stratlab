import { createContext, useContext, type CSSProperties, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { safeHref } from "../../lib/format";
import { inAppPath } from "../../lib/investUi";
import { dayOfWords } from "../../lib/briefCal";
import { kindOfDate } from "../../lib/mine";
import { briefColumns, type BriefPart, type BriefTone, type MoveRow } from "../../lib/news";
import { DayList, type DayRow } from "../DayList";
import { Spark } from "../kit/Spark";
import { BoxRow, FigureTiles, IndexBars, RangeBar, Rows, SplitBar, EmptyBox, type FigureTile } from "../kit/blocks";
import "./brief.css";

/* A brief's parts as the page draws them (picture 25, approved 29 Dec 2026). Every word and figure is the server's own (newsletter/pictures.py), the ones its email
 * prints; only lengths are worked out here. */

const TONE: Record<BriefTone, string> = { up: "k-up", down: "k-down", flat: "k-muted" };
const tone = (t: BriefTone) => (t === "flat" ? undefined : t);
// lengths that are the data itself
const of = (share: number) => ({ "--of": share.toFixed(4) }) as CSSProperties;

/** An address on this site opens in the app, a story's in a new tab; without one the words stand alone. */
function To({ href, children }: { href?: string | null; children: string }) {
  const safe = safeHref(href);
  if (!safe) return <>{children}</>;
  const inApp = inAppPath(safe, window.location);
  return inApp ? <Link className="link" to={inApp}>{children}</Link> : <a className="link" href={safe} target="_blank" rel="noopener noreferrer">{children}</a>;
}
/** The app's own path of an address, for a box that is pressed whole. */
const pathOf = (href?: string | null) => { const safe = safeHref(href); return (safe && inAppPath(safe, window.location)) || undefined; };

/** Each part's own download, where the part draws its whole table: it stands at the end of its title. */
const Csvs = createContext<Partial<Record<string, ReactNode>>>({});
function Head({ p, note, children }: { p: { id?: string; title: string; note?: string }; note?: string; children?: ReactNode }) {
  const csv = useContext(Csvs)[p.id ?? ""];
  return <div className="brief-head"><h2>{p.title}</h2>{(note ?? p.note) && <span className="k-note">{note ?? p.note}</span>}{(children || csv) && <span className="brief-tools">{csv}{children}</span>}</div>;
}

/** The rises in one box and the falls in another, the largest first; all their bars on one scale, so a bar in one box can be held against a bar in the other. */
function Sides({ rows, up, down, testId }: { rows: MoveRow[]; up: string; down: string; testId: string }) {
  const most = Math.max(1e-9, ...rows.map((r) => Math.abs(r.v)));
  const box = (title: string, t: "up" | "down", list: MoveRow[]) => list.length > 0 && (
    <div className="brief-side" key={t} style={of(Math.max(...list.map((r) => Math.abs(r.v))) / most)}><h3 className={TONE[t]}>{title}</h3>
      <IndexBars label={title} rows={list.map((r) => ({ id: r.s ?? r.name, name: r.name, to: pathOf(r.href), sub: r.move ?? (r.n != null ? `${r.n} companies` : undefined), value: Math.abs(r.v), tint: t === "up" ? "green" : "red", text: <span className={TONE[r.tone]}>{r.text}</span> }))} /></div>);
  return <div className="brief-sides" data-testid={`${testId}-bars`}>{box(up, "up", rows.filter((r) => r.v >= 0).sort((a, b) => b.v - a.v))}{box(down, "down", rows.filter((r) => r.v < 0).sort((a, b) => a.v - b.v))}</div>;
}

type Dated = Extract<BriefPart, { id: "next" | "dates" | "same" }>;
/** Dates a day at a time; one whose words name no day keeps its words in a row of its own. */
function Days({ p, near }: { p: Dated; near: string }) {
  const rows = (p.rows ?? []).map((r, i) => ({ r, i, day: dayOfWords(r.when, near) }));
  const dated = rows.filter((x) => x.day).map(({ r, i, day }): DayRow => ({ id: String(i), date: day!, kind: kindOfDate(r.text, p.id === "next" ? "Market" : ""), icon: r.text === "The next session" ? "check" : undefined, tint: r.text === "The next session" ? "green" : undefined,
    title: r.name || r.text, to: r.name ? pathOf(r.href) : undefined, line: r.name ? [r.text, r.at].filter(Boolean).join(", ") : r.at }));
  return <>
    {p.said?.map((x) => <p key={x} className="brief-said">{x}</p>)}
    {dated.length > 0 && <DayList label={p.title} rows={dated} />}
    {rows.filter((x) => !x.day).map(({ r, i }) => <BoxRow key={i} icon="calendar" tint="grey" name={r.name || r.text} to={r.name ? pathOf(r.href) : undefined}>{[r.when, r.name && r.text, r.at].filter(Boolean).join(", ")}</BoxRow>)}
  </>;
}

const indexTiles = (p: Extract<BriefPart, { id: "indices" }>): FigureTile[] => p.cells.map((c) => ({ label: c.name, value: <>{c.level} <small className={TONE[c.tone]}>{c.text}</small></>,
  under: (c.at != null || c.under) && <>{c.at != null && <span title={`52 weeks: ${c.low} to ${c.high}`}><RangeBar low={c.at} high={c.at} value={c.at} min={0} max={1} label={`Its last 52 weeks ran from ${c.low} to ${c.high}`} /></span>}{c.under && <span className="kb-d">{c.under}</span>}</> }));

function draw(p: BriefPart, near: string): ReactNode {
  switch (p.id) {
    case "indices": return <FigureTiles label={p.title} cols={p.cells.length > 4 ? 3 : p.cells.length} tiles={indexTiles(p)} />;
    case "breadth": { const group = / of the (.+?) rose/.exec(p.title)?.[1]; return (
      <FigureTiles label={p.title} cols={1} tiles={[{ label: group ? `Of the ${group}` : "How many rose", value: <span className="brief-rose"><b className="k-up">{p.up}</b> <small>rose</small> <b className="k-down">{p.down}</b> <small>fell</small></span>,
        under: <><SplitBar thin label={p.title} parts={[{ id: "up", name: "Rose", value: p.up, tint: "green" }, { id: "same", name: "Didn't change", value: p.same, tint: "grey" }, { id: "down", name: "Fell", value: p.down, tint: "red" }]} />
          <span className="kb-d">{[p.same > 0 && `${p.same} didn't change`, p.note].filter(Boolean).join(". ")}</span></> }]} />); }
    case "industries": return <><Head p={p} /><Sides rows={p.rows} up="Rose most" down="Fell most" testId="brief-industries" /></>;
    case "movers": return <><Head p={p} /><Sides rows={p.rows} up="Added most" down="Lost most" testId="brief-movers" /></>;
    case "stage2": return (
      <><Head p={p} />
        <Rows label={p.title}>{p.rows.map((r) => (
          <BoxRow key={`${r.s}${r.rule}`} icon="line" tint="green" name={r.name} to={pathOf(r.href)} value={r.price} under={<span className={TONE[r.tone]}>{r.text}</span>}
            actions={r.spark && r.spark.length > 1 ? <span className="brief-spark"><Spark values={r.spark} tone="neutral" height={34} label={`${r.name}, its last six months of closes`} /></span> : undefined}>{r.said}</BoxRow>))}</Rows></>);
    case "headlines": return (
      <><Head p={p} note={p.note ?? `${p.rows.length}`} />
        <Rows label={p.title}>{p.rows.map((r) => <BoxRow key={r.text} lead={r.when ? <span className="brief-when">{r.when}</span> : undefined} name={<span className="brief-line">{r.text}</span>}>
          {(r.source || r.href) && <To href={r.href}>{r.source || "Source"}</To>}{r.lines?.map((x, k) => <span key={k} className="k-sub-line"><To href={x.href}>{x.t}</To></span>)}</BoxRow>)}</Rows></>);
    case "next": case "dates": case "same": return <><Head p={p.id === "next" ? { ...p, title: "What is next" } : p}>{p.id !== "same" && <Link className="btn quiet sm" to={p.id === "next" ? "/calendar" : "/calendar?show=mine"}>Calendar</Link>}</Head><Days p={p} near={near} /></>;
    case "moved": {
      const most = Math.max(1e-9, ...p.rows.map((r) => Math.abs(r.v ?? 0)));
      return (
        <><Head p={p} />
          <Rows label={p.title}>{p.rows.map((r, i) => (
            <BoxRow key={`${r.s}${i}`} name={r.name} to={pathOf(r.href)} value={r.text} tone={tone(r.tone)} under={r.since} actions={r.v != null ? <span className="brief-bar" aria-hidden="true"><i data-tone={r.tone} style={of(Math.abs(r.v) / most)} /></span> : undefined}
              below={r.lines.length > 0 && <ul className="brief-lines">{r.lines.map((x, k) => <li key={k}><To href={x.href}>{x.t}</To></li>)}</ul>}>{r.price}</BoxRow>))}</Rows></>);
    }
    case "paper": return <><Head p={p} /><Rows label={p.title}>{p.rows.map((r) => <BoxRow key={r.name} icon="candles" tint="purple" name={r.name} to={pathOf(r.href)} value={r.text} tone={tone(r.tone)}>{r.note}</BoxRow>)}</Rows></>;
  }
}

const wide = (cells: number) => ({ "--cells": cells }) as CSSProperties;
const TOP = ["indices", "breadth"];
/** The parts in the server's order, the order its email has them in: the indices and how many rose in the top box under the brief's words, then a box each, on a computer some beside
 * each other. `lead`: those words. */
export function BriefParts({ parts, only, near, lead, market, csv = {} }: { csv?: Partial<Record<string, ReactNode>>; parts: BriefPart[]; only?: string[]; /** the brief's own day */ near: string; lead: ReactNode; /** a market's brief: one with nothing newly in Stage 2 says so */ market?: boolean }) {
  const shown = only?.length ? parts.filter((p) => only.includes(p.id)) : parts, top = shown.filter((p) => TOP.includes(p.id)), rest = shown.filter((p) => !TOP.includes(p.id));
  const cells = top.reduce((n, p) => n + (p.id === "indices" ? Math.min(4, p.cells.length) : 0), 0), none = market && !parts.some((p) => p.id === "stage2") && (!only?.length || only.includes("stage2"));
  const part = (p: BriefPart, card: boolean) => <section key={p.id} className={card ? "k-card brief-part" : "brief-part"} data-part={p.id} data-testid={`brief-${p.id}`} aria-label={p.title}>{draw(p, near)}
    {none && p.id === (rest.some((x) => x.id === "next") ? "next" : rest[rest.length - 1]?.id) && noStage}</section>;
  const noStage = <EmptyBox icon="line" tint="blue" name="Newly in Stage 2">None in this brief. When a stock enters it, it shows here with its chart.</EmptyBox>;
  return <Csvs.Provider value={csv}>
    <div className="k-card brief-lead">{top.some((p) => p.id === "indices") && csv.indices && <span className="brief-tools brief-lead-csv">{csv.indices}</span>}{lead}{top.length > 0 && <div className="brief-top" style={wide(cells)}>{top.map((p) => part(p, false))}</div>}</div>
    {rest.length > 0 ? <div className="brief-parts">{briefColumns(rest).map(({ left, right }) => right.length ? <div key={left[0].id} className="brief-cols"><div>{left.map((p) => part(p, true))}</div><div>{right.map((p) => part(p, true))}</div></div> : part(left[0], true))}</div> : none && noStage}
  </Csvs.Provider>;
}
