import { useEffect, useState, type CSSProperties } from "react";
import { Link } from "react-router-dom";
import { api } from "../lib/api";
import { useApp } from "../lib/app";
import { IST, fmtDate, fmtDateTime, fmtTime, inr, pct } from "../lib/format";
import { goldLineParts, type IndiaGold } from "../lib/gold";
import { useLiveRefresh } from "../lib/liveRefresh";
import { marketState, usSettling } from "../lib/marketHours";
import { useMarketsLive } from "../lib/marketLive";
import { STRIP_MARKETS, moveOf, tileMarket, tileToday, tileWhen, useMarketStrip, type Series } from "../lib/mine";
import { homeRegion } from "../lib/homeMarket";
import { MOST_TILES, TILES, TILE_GROUPS, goodPrice, moveTile, sameTiles, tileRows, tilesFor, type MarketTile, type TilePrefs } from "../lib/mineTiles";
import { Card, CardHead, Delta, Seg, Spark } from "../components/kit";
import { evenRows } from "../components/kit/blocks";

/* My space's Markets card: up to twelve levels in two rows, the person's own choice behind Edit (the owner, 29 Dec 2026). One read for all of them (lib/mine useMarketStrip). */

const vars = (o: Record<string, number>) => o as CSSProperties;
const OVER_WORDS = { day: "", week: "over a week", month: "over a month" };

export function MarketsCard({ later, tiles, onTiles }: { later: boolean; tiles: TilePrefs; onTiles: (t: TilePrefs) => void }) {
  const [edit, setEdit] = useState(false);
  const rows = tileRows(tiles), all = rows.flatMap((g) => g.tiles);
  // the levels (and gold in rupees) are read again each minute while India, the US, the commodity exchange, the dollar or the world's goods trade (LIVE-1)
  const live = useMarketsLive(STRIP_MARKETS);
  const series = useMarketStrip(later, live, all, tiles.money);
  // undefined while India's price is read: the tile waits for it rather than say the world price first and change its definition a moment
  // later (LIVE9B-031: one account read "at the world price … before import duty", another "in India, the price Net worth uses")
  const withGold = tiles.ids.includes("gold") && tiles.money === "INR";
  const [gold, setGold] = useState<IndiaGold | null | undefined>(undefined);
  useEffect(() => { if (later && withGold) api<IndiaGold>("/money/gold").then(setGold).catch(() => setGold(null)); }, [later, withGold]);
  useLiveRefresh(later && live && withGold, () => { api<IndiaGold>("/money/gold").then(setGold).catch(() => undefined); });
  const { markets } = useApp(), shown = all.map((t) => series[t.id]).filter((s): s is Series => !!s);
  // when the levels were read, beside the title: the newest of them
  const readAt = Math.max(0, ...shown.map((s) => (!s.stale ? s.at ?? 0 : 0)));
  // LIVE11B-010: levels kept from an earlier visit that are no longer the latest are drawn faded, with the time they were read
  const keptAt = Math.max(0, ...shown.map((s) => (s.stale ? s.at ?? 0 : 0)));
  const closed = (id: string | null) => { const m = id ? markets.find((x) => x.id === id) : null; return !!m && !marketState(m).open; };
  // the US closing prints settle about 50 minutes after the bell (the server's SETTLE_MIN): until then a tile's last value is the last trade
  const settling = (id: string | null) => usSettling(id === "US" ? markets.find((x) => x.id === id) : null);
  // India's gold price is the one Net worth uses; the world price at the dollar's rate, and the duty between the two, are behind the (i) (VR1-002)
  const g = series.gold, gline = g && gold !== undefined && withGold ? goldLineParts(gold, (g.world ? g.last : g.worldPrice) ?? null, inr) : null;
  const world = shown.some((s) => s.world), india = shown.some((s) => s.india);

  const tile = (t: MarketTile, span: number) => {
    const s = series[t.id], waits = s === undefined || (t.id === "gold" && withGold && gold === undefined);
    const move = s ? moveOf(s, tiles.over) : null, own = s ? tileMarket(t, s) : null;
    const level = s ? (t.id === "gold" && withGold && gold?.per_10g ? goodPrice(gold.per_10g, "INR") : t.good ? goodPrice(s.last, s.currency ?? tiles.money) : t.fmt(s.last)) : "";
    // India's last gold price while its feed is out: its own day; any other good stands at the world price then
    const keptGold = t.id === "gold" && !!s?.world && !!gold?.per_10g && withGold;
    const w = !s || move == null ? null : tiles.over !== "day" ? OVER_WORDS[tiles.over] : keptGold ? `price of ${fmtDate(gold.as_of ?? "", { year: false })}` : s.world ? "world price" : tileWhen(s.day, tileToday(t, new Date(), s), (d) => fmtDate(d, { year: false }), closed(own), !!own, settling(own), !own);
    const line = s && <Spark values={s.values} area height={44} tone={move != null && move < 0 ? "down" : "up"} label={`${t.label}, last month${s.stale ? ", as last read" : ""}`} />;
    return (
      <div key={t.id} className="mine-mkt" data-market={t.id} style={vars({ "--s": span })}>
        <span className="k-stat-k">{t.label}</span>
        {/* LIVE7B-012: while the levels are read the tile holds the height it will have (the value's line, the change with its day,
            the month's line): a 64px tile that grew to 167px moved every card under it, Coming up and the watchlist included */}
        {waits ? <span className="mine-mkt-hold" aria-hidden="true"><span className="mine-mkt-v"><span className="k-skel w70" />{t.good && <small>{"\u00a0"}</small>}</span>
          <span className="k-stat-d mine-hold-ghost"><Delta value={0.5}>+0.00%</Delta><span className="k-note nowrap"> {tiles.over !== "day" ? OVER_WORDS[tiles.over] : t.good ? "world price" : "on 00 Oct"}</span></span><span className="mine-spark-hold" /></span>
          : s === null || s === undefined ? <span className="k-stat-d mine-mkt-none">Not available right now</span>
          : s.stale ? (
            <span className="mine-mkt-old" data-testid="mine-mkt-old" title={`Kept from your last visit, read ${fmtDateTime(s.at ?? 0, { tz: IST, zone: true, year: false })}`}>
              <span className="mine-mkt-v">{level}{s.unit && <small>{s.unit.replace(/^(?=\d)/, "for ")}</small>}</span>
              <span className="k-stat-d">{move != null ? <Delta value={move}>{pct(move, 2)}</Delta> : "No change to show"}
                <span className="k-note nowrap"> read {fmtTime(s.at ?? 0, { tz: IST })}</span></span>
              {line}
            </span>
          ) : (
            <>
              <span className="mine-mkt-v">{level}{s.unit && <small>{s.unit.replace(/^(?=\d)/, "for ")}</small>}</span>
              <span className="k-stat-d">{move != null ? <Delta value={move}>{pct(move, 2)}</Delta> : "No change to show"}
                {/* a move that isn't today's says its day (R7T-003); "on 16 Oct" stays together (R53-008), the long settling words wrap inside the tile (R89-003) */}
                {w && <span className={`mine-mkt-when ${w.includes("settling") ? "k-note" : "k-note nowrap"}`} data-testid="mine-mkt-when"> {w}</span>}</span>
              {line}
            </>
          )}
      </div>);
  };
  return (
    <Card testId="mine-markets" label="Markets">
      <CardHead title="Markets" info={<>Each line is the last month of daily closes. {tiles.over === "day" ? "The change is the latest session against the one before, with its day when that session is not today." : `The change is ${OVER_WORDS[tiles.over]}, to the latest close.`} Every tile is green or red by that change, the dollar and the commodities too: it says which way the price went, not whether that is good for you. The levels are read again each minute while a market is open.{tiles.money === "INR" && rows.some((r) => r.tiles[0].good) ? " Commodities are the nearest futures contract on India's commodity exchange, in rupees." : ""}{world ? " Where a tile says world price, it is the world's price times the dollar, before import duty and tax; while India's feed is out, gold keeps its last price here and its change and line are the world price's." : ""}{india ? " A metal with no world contract here is the Indian price divided by the dollar." : ""}{gline ? <span data-testid="mine-gold-inr"> Gold: {[gline.short, gline.more].filter(Boolean).join(" ")}</span> : ""}</>}
        actions={<>
          <span className="k-note mine-mkt-at" data-testid="mine-mkt-at">{readAt > 0 ? <>Read at {fmtTime(readAt, { tz: IST, zone: true })}<span className="mine-wide">, and again each minute while a market is open</span></> : keptAt > 0 ? <>Faded levels are from your last visit, read {fmtDateTime(keptAt, { tz: IST, zone: true, year: false })}: the latest are on their way.</> : ""}</span>
          <button type="button" className="btn quiet sm" aria-expanded={edit} aria-controls="mine-tiles" data-testid="mine-tiles-edit" onClick={() => setEdit(!edit)}>Edit</button>
          <Link className="btn quiet sm" to="/research/pulse" aria-label="Open market pulse">Open</Link></>} />
      {rows.map((g) => { const e = evenRows(g.tiles.length, 6); return (
        <section key={g.name} className="mine-mkts" aria-label={g.name}>
          <h3 className="kb-h">{g.name}</h3>
          <div className="mine-markets" style={vars({ "--t": e.tracks })} data-odd={g.tiles.length % 2 ? "" : undefined}>{g.tiles.map((t, i) => tile(t, e.span[i]))}</div>
        </section>); })}
      {edit && <EditTiles tiles={tiles} onTiles={onTiles} onDone={() => { setEdit(false); requestAnimationFrame(() => document.querySelector<HTMLButtonElement>('[data-testid="mine-tiles-edit"]')?.focus()); }} />}
    </Card>
  );
}

/** What the card shows, in the person's order: up, down and off; every other market under its group, or found by its name. */
function EditTiles({ tiles, onTiles, onDone }: { tiles: TilePrefs; onTiles: (t: TilePrefs) => void; onDone: () => void }) {
  const [q, setQ] = useState(""), full = tiles.ids.length >= MOST_TILES, one = tiles.ids.length === 1;
  const put = (id: string, on: boolean) => onTiles({ ...tiles, ids: on ? [...tiles.ids, id] : tiles.ids.filter((x) => x !== id) });
  const hit = (t: MarketTile) => !q.trim() || `${t.label} ${t.group}`.toLowerCase().includes(q.trim().toLowerCase()), found = TILE_GROUPS.map((g) => [g, TILES.filter((t) => t.group === g && hit(t))] as const).filter(([, l]) => l.length);
  return (
    <div id="mine-tiles" className="mine-edit" role="group" aria-label="Edit Markets">
      <div className="mine-edit-side">
        <h4 className="kb-h">Showing now, {tiles.ids.length} of {MOST_TILES}</h4>
        <ul className="mine-custom">
          {tileRows(tiles).flatMap((g) => g.tiles.map((t, i) => (
            <li key={t.id}><span>{t.label}</span>
              <span className="mine-move">
                <button type="button" className="btn quiet sm" aria-label={`Move ${t.label} up`} disabled={i === 0} onClick={() => onTiles(moveTile(tiles, t.id, -1))}>↑</button>
                <button type="button" className="btn quiet sm" aria-label={`Move ${t.label} down`} disabled={i === g.tiles.length - 1} onClick={() => onTiles(moveTile(tiles, t.id, 1))}>↓</button>
                <button type="button" className="btn quiet sm" aria-label={`Take ${t.label} off`} disabled={one} onClick={() => put(t.id, false)}>✕</button>
              </span></li>)))}
        </ul>
        <div className="mine-edit-set"><span className="k-note" id="mine-over">Change over</span><Seg label="Change over" value={tiles.over} onChange={(v) => onTiles({ ...tiles, over: v as TilePrefs["over"] })} options={[{ value: "day", label: "Day" }, { value: "week", label: "Week" }, { value: "month", label: "Month" }]} /></div>
        <div className="mine-edit-set"><span className="k-note">Commodity prices in</span><Seg label="Commodity prices in" value={tiles.money} onChange={(v) => onTiles({ ...tiles, money: v as TilePrefs["money"] })} options={[{ value: "INR", label: "Rupees" }, { value: "USD", label: "Dollars" }]} /></div>
      </div>
      <div className="mine-edit-side">
        <h4 className="kb-h">Add or remove</h4>
        <input type="search" className="k-input" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Find a market, currency, commodity or coin" aria-label="Find a market, currency, commodity or coin" />
        {full && <p className="k-note" role="status">Twelve are showing. Take one off to add another.</p>}
        {found.map(([g, list]) => (
          <fieldset key={g} className="mine-pick"><legend>{g}</legend>
            {list.map((t) => { const on = tiles.ids.includes(t.id); return <label key={t.id} className="k-check"><input type="checkbox" checked={on} disabled={on ? one : full} onChange={() => put(t.id, !on)} /> {t.label}</label>; })}
          </fieldset>))}
        {!found.length && <p className="k-note">Nothing here is called that.</p>}
      </div>
      <div className="mine-custom-end"><p className="k-note">Kept with your account, so your phone and laptop match.</p>
        <button type="button" className="btn quiet sm" disabled={sameTiles(tiles, tilesFor(homeRegion()))} onClick={() => onTiles(tilesFor(homeRegion()))}>Reset</button><button type="button" className="btn sm" onClick={onDone}>Done</button></div>
    </div>
  );
}
