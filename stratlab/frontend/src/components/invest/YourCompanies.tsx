import { useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api } from "../../lib/api";
import { useApp } from "../../lib/app";
import { pct, price } from "../../lib/format";
import { liveQuote, useLiveRefresh } from "../../lib/liveRefresh";
import { readRecent } from "../../lib/recent";
import { useWatchlist } from "../../lib/research";
import type { WatchQuote } from "../../lib/watch";
import { getQuotes, getSparks } from "../../lib/watchApi";
import { coId, eachOnce, firstKind, YOUR_KINDS, YOUR_MOST, yearTone, type YourCo, type YourKind } from "../../lib/yourCompanies";
import { Delta, ErrorState, ScrollList, Seg, Skeleton, Spark } from "../kit";
import { EmptyBox, KeptBox } from "../kit/blocks";
import { EvenGrid } from "./EvenGrid";
import "./lookUp.css";

type Held = { symbol: string; name?: string | null; market?: string };
/** The companies the reader holds, read only when their boxes are asked for. */
function useHeld(on: boolean) {
  const [held, setHeld] = useState<YourCo[] | null>(null), [failed, setFailed] = useState(false), [tries, setTries] = useState(0);
  useEffect(() => {
    if (!on || held) return;
    let live = true;
    setFailed(false);
    api<{ rows?: Held[] }>("/holdings").then((h) => { if (live) setHeld((h.rows ?? []).filter((r) => r.symbol).map((r) => ({ region: r.market === "US" ? "US" as const : "IN" as const, symbol: r.symbol, name: r.name ?? null }))); })
      .catch(() => { if (live) setFailed(true); });
    return () => { live = false; };
  }, [on, tries]); // eslint-disable-line react-hooks/exhaustive-deps
  return { held, failed, retry: () => setTries((n) => n + 1) };
}

const NONE: Record<YourKind, { icon: "clock" | "star" | "bag"; name: string; say: string; to?: string; go?: string }> = {
  opened: { icon: "clock", name: "No company opened yet", say: "The ones you open come here, so the next visit starts where you were" },
  watching: { icon: "star", name: "You watch no company yet", say: "Press Watch on a company's page and it stands here", to: "/watchlist", go: "Open the watchlist" },
  held: { icon: "bag", name: "No holdings added yet", say: "Add your broker's file and your companies stand here", to: "/holdings", go: "Add your holdings" },
};

/** One company: its name, its price and the last day's move, and the past year as a line along its foot. */
function CompanyBox({ co, q, line }: { co: YourCo; q: WatchQuote | null | undefined; line: number[] | null | undefined }) {
  const tone = yearTone(line ?? undefined);
  return (
    <div className="lookup-co" data-testid="your-company">
      <div className="lookup-co-head">
        <div><Link className="kb-cover" to={`/research/${co.region}/${encodeURIComponent(co.symbol)}`}>{co.name || co.symbol}</Link>{co.name && co.name !== co.symbol && <small>{co.symbol}</small>}</div>
        <div><b>{q === undefined ? <span className="skel" /> : q?.price != null ? price(q.price, co.region === "IN" ? "INR" : "USD") : "–"}</b>
          <span>{q === undefined ? "" : q?.change_pct != null ? <Delta value={q.change_pct}>{pct(q.change_pct, 2)}</Delta> : "–"}</span></div>
      </div>
      {line && line.length > 1 ? <Spark values={line} tone={tone === "neutral" ? "neutral" : tone} area height={52} label={`${co.symbol}, the past year: ends ${tone === "up" ? "higher" : tone === "down" ? "lower" : "level"}`} />
        : <div className="lookup-co-none">{line === null ? "No prices for the past year" : ""}</div>}
    </div>);
}

/** Look up a company's own boxes: the ones opened lately, watched or held, whichever the reader has, each with its price, the day's move and the past year (30 Dec 2026; the ones
 * opened lately were buttons under the search before). */
export function YourCompanies() {
  const { me } = useApp();
  const [params, setParams] = useSearchParams();
  const opened = useMemo<YourCo[]>(() => readRecent(me?.id), [me?.id]);
  const watch = useWatchlist();
  const asked = YOUR_KINDS.find((k) => k.value === params.get("yours"))?.value;
  const wantHeld = asked === "held" || (!asked && !opened.length && (watch.failed || watch.items?.length === 0));      // a watchlist that couldn't be read left the lines under it moving for good
  const own = useHeld(wantHeld);
  const lists: Record<YourKind, YourCo[] | null> = { opened, watching: watch.failed && !asked ? [] : watch.items, held: own.failed && !asked ? [] : own.held };
  const kind = asked ?? firstKind(lists);
  const list = kind && lists[kind] ? eachOnce(lists[kind]!) : null;
  const [most, setMost] = useState(YOUR_MOST);
  const shown = (list ?? []).slice(0, most), key = shown.slice(most - YOUR_MOST).map(coId).join(",");      // the part drawn last: the ones before it are read already
  const [quotes, setQuotes] = useState<Record<string, WatchQuote | null>>({}), [lines, setLines] = useState<Record<string, number[] | null>>({});
  useEffect(() => {
    if (!key) return;
    let live = true;
    const ids = key.split(",");
    getQuotes(ids).catch(() => ({} as Record<string, WatchQuote | null>)).then((got) => { if (live) setQuotes((o) => ({ ...o, ...Object.fromEntries(ids.map((i) => [i, got[i] ?? o[i] ?? null])) })); });
    getSparks(ids, true).catch(() => ({} as Record<string, number[]>)).then((got) => { if (live) setLines((o) => ({ ...o, ...Object.fromEntries(ids.map((i) => [i, got[i] ?? null])) })); });
    return () => { live = false; };
  }, [key]);
  // the prices again each minute while they are live, each box kept until its new price comes (LIVE-1)
  useLiveRefresh(!!key && key.split(",").some((i) => liveQuote(quotes[i]?.at)), () => {
    getQuotes(key.split(",")).then((got) => setQuotes((o) => ({ ...o, ...Object.fromEntries(Object.entries(got).filter(([, x]) => x?.price != null)) }))).catch(() => undefined);
  });
  const choose = (v: string) => { setMost(YOUR_MOST); setParams((p) => { const n = new URLSearchParams(p); n.set("yours", v); return n; }, { replace: true, preventScrollReset: true }); };
  const failed = !asked && !opened.length && watch.failed && own.failed ? true : kind === "watching" ? watch.failed : kind === "held" ? own.failed : false, none = kind ? NONE[kind] : null;
  return (
    <KeptBox id="yours" name="Your companies" note="the last day's move, and the past year as a line" testId="your-companies" tools={<Seg label="Which companies" options={YOUR_KINDS} value={kind ?? "opened"} onChange={choose} />}>
      {failed ? <ErrorState title="Your companies couldn't be read" action={{ label: "Try again", onClick: () => { if (kind !== "watching") own.retry(); if (kind !== "held") watch.retry(); } }}>Nothing of yours is lost; only this read failed.</ErrorState>
        : !list ? <Skeleton label="Reading your companies" lines={4} />
        : !list.length ? <EmptyBox icon={none!.icon} name={none!.name} action={none!.to ? <Link className="btn sm" to={none!.to}>{none!.go}</Link> : undefined}>{none!.say}</EmptyBox>
        : <ScrollList label="Your companies" onEnd={shown.length < list.length ? () => setMost((n) => (n < list.length ? n + YOUR_MOST : n)) : undefined}><EvenGrid cols={3} label="Your companies">{shown.map((c) => <CompanyBox key={coId(c)} co={c} q={quotes[coId(c)]} line={lines[coId(c)]} />)}</EvenGrid></ScrollList>}
      {list && list.length > 6 && kind !== "opened" && <div className="k-row"><Link className="btn quiet sm" to={kind === "held" ? "/holdings" : "/watchlist"}>{kind === "held" ? "All your holdings" : "Your whole watchlist"}</Link></div>}
    </KeptBox>);
}
