import { useEffect, useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { Card, EmptyState } from "../components/kit";
import { BoxRow, Turn } from "../components/kit/blocks";
import { AlertButton } from "../components/AlertForm";
import { CalmHead, Pick } from "../components/viz";
import { ChartWorkspace } from "../components/watch/ChartWorkspace";
import { openMarkets } from "../components/watch/Launcher";
import { useApp } from "../lib/app";
import { arrowOf, currencySymbol, fmtDate, signCls } from "../lib/format";
import { researchApi } from "../lib/research";
import { companyName, knownName, rememberName, useDocTitle } from "../lib/title";
import { live, putItems } from "../lib/watchApi";
import { changeOf, changeText, currencyOf, itemFromPath, labelOf, MARKET_NAME, priceText, subtitleOf, type WatchQuote } from "../lib/watch";
import { useWatch } from "../components/watch/useWatch";
import "./chart.css";

/* /chart/<market>/<symbol>: one instrument's chart as a page (MW-1). The same chart as in the Market Watch panel: every timeframe
 * from 1 minute to 1 month, drawings, indicators and the timeframe kept on the account for this symbol, and the forming candle
 * moving with live prices. Its header holds the name, the last price and
 * the day's change, a way to put it on a list and an alert on it (the overhaul, picture 105); under the chart, where else to go with it. */
const MARKETS = ["IN", "US", "UK", "EU", "JP", "FX", "CRYPTO", "MCX", "CDS", "CMDTY"];

export function ChartPage() {
  const { market = "", symbol = "" } = useParams();
  const item = useMemo(() => itemFromPath(market, symbol), [market, symbol]);
  const known = MARKETS.includes(item.market) && /^[A-Z0-9^&._=-]{1,40}$/.test(item.symbol);
  // the company's name: as a page of it last gave it, else from the search, which knows where it trades too
  const own = known && (item.market === "IN" || item.market === "US") && item.kind !== "index", region = item.market as "IN" | "US";
  const [co, setCo] = useState<{ id: string; name: string; exchange?: string } | null>(null);
  useEffect(() => {
    if (!own) return;
    let on = true;
    researchApi.search(region, item.symbol).then((rows) => { const hit = rows.find((x) => x.symbol.toUpperCase() === item.symbol); if (on && hit) { setCo({ id: item.id, name: hit.name, exchange: hit.exchange }); rememberName(region, item.symbol, hit.name); } }).catch(() => undefined);
    return () => { on = false; };
  }, [own, region, item.symbol, item.id]);
  const found = co?.id === item.id ? co : null, name = found?.name ?? (own ? knownName(region, item.symbol) : null);
  useDocTitle(known ? `${own ? companyName(name, item.symbol) : labelOf(item)} chart` : null);
  const { notify, fail } = useApp();
  const [quote, setQuote] = useState<WatchQuote | null>(null);
  const [price, setPrice] = useState<number | null>(null);
  const [h, setH] = useState(() => Math.max(440, window.innerHeight - 330));
  const lists = useWatch();
  useEffect(() => {
    const on = () => setH(Math.max(440, window.innerHeight - 330));
    window.addEventListener("resize", on);
    return () => window.removeEventListener("resize", on);
  }, []);
  useEffect(() => {
    if (!known) return;
    setQuote(null); setPrice(null);
    const sub = live().subscribe({ quote: (k, q) => { if (k === item.id) setQuote(q); }, tick: (k, t) => { if (k === item.id) setPrice(t.p); } });
    sub.set([item.id]);
    return () => sub.close();
  }, [item.id, known]);

  if (!known) return <div className="k-page"><EmptyState title="That chart isn't here" action={{ label: "Open Market Watch", onClick: () => openMarkets() }}>Charts are for stocks, indices, crypto, currencies and commodities. Search one in Market Watch.</EmptyState></div>;

  const p = price ?? quote?.price ?? null, c = changeOf(quote ?? undefined, price), t = changeText(c);
  const cur = item.kind === "index" || item.market === "FX" || item.market === "CRYPTO" ? "" : currencySymbol(quote?.currency ?? currencyOf(item));
  const where = lists.lists?.find((l) => l.items.some((i) => i.id === item.id));
  const addTo = async (id: string) => {
    const list = lists.lists?.find((l) => l.id === id);
    if (!list) return;
    try { await putItems(id, [...list.items, item]); notify(`Added ${labelOf(item)} to ${list.name}.`); lists.reload(); } catch (e) { fail(e); }
  };
  const place = found?.exchange || MARKET_NAME[item.market], sub = subtitleOf(item), q = `market=${item.market}&symbol=${encodeURIComponent(item.symbol)}`;
  const how = p == null ? "" : quote?.kept && price == null ? `, the last price we have${quote.at ? `, ${fmtDate(quote.at, { year: false })}` : ""}: its source isn't answering just now` : quote?.delayed ? ", delayed: this price can be up to 15 minutes behind the market" : "";
  return (
    <div className="k-page chart-page">
      <CalmHead label={`Chart of ${name ?? labelOf(item)}`} title={name ?? labelOf(item)} lede={<span data-testid="chart-where">{own ? `${item.symbol} on ${place}` : sub}{how}</span>}>
          <span className="chart-quote" aria-live="off"><b className="chart-px">{p == null ? "–" : `${cur}${priceText(p, quote?.currency ?? null, item.market, item.symbol)}`}</b>
            <span className={signCls(c, t)}>{arrowOf(c, t) ? `${arrowOf(c, t)} ` : ""}{t}{c != null && !quote?.kept ? " today" : ""}</span></span>
          {where ? <span className="k-note">On your list {where.default ? "Watchlist" : where.name}</span>
            : lists.lists && <Pick label="Add to" value="" fallback="" onChange={(v) => v && void addTo(v)} options={[{ value: "", label: "a list" }, ...lists.lists.map((l) => ({ value: l.id, label: l.name }))]} testId="chart-add" />}
          {own && <AlertButton region={region} symbol={item.symbol} />}
          <button type="button" className="btn quiet sm" onClick={() => openMarkets({ open: true })}>Market Watch</button>
      </CalmHead>
      <Card><ChartWorkspace item={item} height={h} page /></Card>
      <nav className="chart-next" aria-label="More with this chart">
        {own && <BoxRow actions={<Turn />} icon="home" tint="blue" name="Company page" to={`/research/${region}/${encodeURIComponent(item.symbol)}`}>Its figures and filings</BoxRow>}
        <BoxRow actions={<Turn />} icon="pulse" tint="orange" name="Test a rule on it" to={item.kind === "index" ? "/new" : `/new?${q}`}>Opens a new notebook</BoxRow>
        <BoxRow actions={<Turn />} icon="play" tint="green" name="Practise on it" to={item.kind === "index" ? "/trade/replay" : `/trade/replay?${q}`}>Chart replay</BoxRow>
      </nav>
      <p className="k-note">Drawings, indicators and the timeframe you pick are kept on your account for this symbol and open wherever you chart it. <Link to="/plans">What each plan keeps</Link></p>
    </div>
  );
}
