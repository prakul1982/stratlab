import { useEffect, useRef, useState, type CSSProperties } from "react";
import { Link } from "react-router-dom";
import { pct, price } from "../../lib/format";
import { liveQuote, useLiveRefresh } from "../../lib/liveRefresh";
import { researchApi, type Quote, type Region } from "../../lib/research";
import { watchOrder, type WatchOrder } from "../../lib/watchOrder";
import { Delta, ScrollList, type Column } from "../kit";
import { BoxRow, evenRows, OWNED } from "../kit/blocks";
import { SurvBadges } from "../Surveillance";
import "./invest.css";

const vars = (o: Record<string, number>) => o as CSSProperties;

export interface WatchFile { name: string; label: string; columns: Column<string>[]; rows: string[] }
/** The Invest home's watchlist, a box a company (the owner's approval, 29 Dec 2026; a table before): its name and any exchange note, its price and the day's change; each opens the
 * company. The prices are asked again each minute while they are live, each box kept until its new price comes (LIVE-1). The way to watch one more stands in the last place, so no
 * row ends in a hole. */
export function WatchBoxes({ region, symbols, names, label = "Your watchlist", onCsv, order = "listed" }: { region: Region; symbols: string[]; names?: Record<string, string | null>; label?: string; /** the table as a file, handed to the row it opens in, whose CSV button it is (the calm rule) */ onCsv: (f: WatchFile | null) => void; /** as watched, or by one of its figures */ order?: WatchOrder }) {
  const [q, setQ] = useState<Record<string, Quote | null> | null>(null);
  const key = symbols.join(",");
  useEffect(() => {
    let live = true;
    setQ(null);
    if (!symbols.length) return;
    researchApi.quotesAll(region, symbols).then((r) => live && setQ(r)).catch(() => live && setQ({}));
    return () => { live = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [region, key]);
  useLiveRefresh(!!q && Object.values(q).some((x) => liveQuote(x?.at)), () => {
    researchApi.quotesAll(region, symbols).then((r) => setQ((cur) => ({ ...cur, ...Object.fromEntries(Object.entries(r).filter(([, x]) => x?.price != null)) }))).catch(() => undefined);
  });
  const ccy = region === "IN" ? "INR" : "USD";
  const columns: Column<string>[] = [
      { key: "s", header: "Stock", rowHeader: true, wrap: true, cell: (s) => (
        <>
          <Link className="link" to={`/research/${region}/${encodeURIComponent(s)}`}><b>{s}</b></Link>
          {names?.[s] && <span className="k-sub-line">{names[s]}</span>}
          {/* the exchange's surveillance note only: an F&O lot change is the watchlist page's and the company's (LIVE2-015: derivatives
              jargon on the home's summary, and a two-line pill that pushed the Change column off a phone) */}
          <span className="watch-notes"><SurvBadges region={region} symbol={s} /></span>
        </>) },
      { key: "p", header: "Price", numeric: true, cell: (s) => (q == null ? <span className="skel" /> : q[s]?.price != null ? price(q[s]!.price!, ccy) : "–") },
      { key: "d", header: "Change", numeric: true, cell: (s) => (q?.[s]?.change_pct != null ? <Delta value={q[s]!.change_pct}>{pct(q[s]!.change_pct!, 2)}</Delta> : q == null ? "" : "–") },
  ];
  const say = useRef(onCsv);
  say.current = onCsv;
  useEffect(() => { say.current(symbols.length ? { name: `watchlist ${label}`, label, columns, rows: symbols } : null); }, [q, region, key]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => () => say.current(null), []);
  const move = (s: string) => q?.[s]?.change_pct ?? null, last = (s: string) => q?.[s]?.price ?? null, sorted = watchOrder(symbols, order, { name: (s) => names?.[s] ?? s, price: last, move });
  const at = evenRows(symbols.length + 1, 3);
  return (
    <div className="watch-fit"><ScrollList label={label}><div className="watch-boxes" role="list" aria-label={label} style={vars({ "--t": at.tracks })}>
      {sorted.map((s, i) => (
        <div role="listitem" key={s} style={vars({ "--s": at.span[i] })}>
          <BoxRow testId="watch-box" icon="building" tint={region === "IN" ? OWNED.shares : OWNED.us} to={`/research/${region}/${encodeURIComponent(s)}`} name={s} value={q == null ? <span className="skel" /> : last(s) != null ? price(last(s)!, ccy) : "–"}
            under={q == null ? "" : move(s) != null ? <Delta value={move(s)!}>{pct(move(s)!, 2)}</Delta> : "–"} tags={<SurvBadges region={region} symbol={s} />}>{names?.[s]}</BoxRow>
        </div>))}
      <div role="listitem" style={vars({ "--s": at.span[symbols.length] })}><BoxRow dashed icon="search" tint="grey" to={`/research?region=${region}`} name="Find a company to watch">Look one up and press Watch</BoxRow></div>
    </div></ScrollList></div>
  );
}

