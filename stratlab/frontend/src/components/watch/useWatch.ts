/* The person's lists and every change to them (MW-1): read once when the panel opens, changed on the page at once and sent in
 * the same moment; a change the server refuses puts the lists back as the server has them and says why. */
import { useCallback, useEffect, useRef, useState } from "react";
import { useApp } from "../../lib/app";
import { adoptWatchlist, onWatchlistSaved, watchTurns, type Region } from "../../lib/research";
import { createList, deleteList, getLists, putItems, putOrder, renameList, type WatchAnswer } from "../../lib/watchApi";
import { DEFAULT_ID, type WatchItem, type WatchLimits, type WatchList } from "../../lib/watch";

/** The last answer, kept for the page's life: the panel opens on it at once and reads again behind it. */
let kept: WatchAnswer | null = null;
let keptFor: string | null = null;

export function useWatch() {
  const { fail, me } = useApp();
  if (me && keptFor !== me.id) { kept = null; keptFor = me.id; }          // another person signed in on this page: not their lists
  const [data, setData] = useState<WatchAnswer | null>(kept);
  const [failed, setFailed] = useState(false);
  const alive = useRef(true);
  useEffect(() => { alive.current = true; return () => { alive.current = false; }; }, []);
  const take = useCallback((a: WatchAnswer) => {
    kept = a;
    if (alive.current) { setData(a); setFailed(false); }
    // the first list is the Research watchlist: its stocks and ETFs are that list's copy too (MWR1-007)
    const first = a.lists.find((l) => l.default);
    if (first) adoptWatchlist(first.items.filter((i) => (i.market === "IN" || i.market === "US") && (i.kind === "stock" || i.kind === "etf")).map((i) => ({ region: i.market as Region, symbol: i.symbol, name: i.name })));
  }, []);
  // a read that began before a change, or ended while one was on its way, is older than what is on the screen
  const reload = useCallback(() => { const made = watchTurns.made(); return getLists().then((a) => { if (!kept || (made === watchTurns.made() && !watchTurns.due())) take(a); }).catch((e) => { if (alive.current && !kept) setFailed(true); else if (alive.current) fail(e); }); }, [take, fail]);
  useEffect(() => { void reload(); }, [reload, me?.id]);
  // a stock starred (or removed) on a company page while the panel is open: read the lists again, so the next change here is made on them (MWR1-007)
  useEffect(() => onWatchlistSaved(() => { void reload(); }), [reload]);

  /** Change the lists at once on the page, send the change, and take the answer to the newest one (an earlier answer lacks what was changed since);
   * refused: take the server's lists back and say why. True when it was saved. */
  const change = useCallback(async (local: (lists: WatchList[]) => WatchList[], send: () => Promise<WatchAnswer>): Promise<boolean> => {
    if (kept) take({ ...kept, lists: local(kept.lists) });
    try { const a = await send(); if (!watchTurns.due()) take(a); return true; } catch (e) { fail(e); if (!watchTurns.due()) void reload(); return false; }
  }, [take, fail, reload]);

  const items = (id: string, f: (xs: WatchItem[]) => WatchItem[]) => (ls: WatchList[]) => ls.map((l) => (l.id === id ? { ...l, items: f(l.items) } : l));
  return {
    lists: data?.lists ?? null, limits: (data?.limits ?? null) as WatchLimits | null, failed, reload,
    add: (id: string, it: WatchItem) => {
      const list = kept?.lists.find((l) => l.id === id);
      if (!list || list.items.some((x) => x.id === it.id)) return Promise.resolve(false);
      return change(items(id, (xs) => [...xs, it]), () => putItems(id, [...list.items, it]));
    },
    set: (id: string, next: WatchItem[]) => change(items(id, () => next), () => putItems(id, next)),
    remove: (id: string, key: string) => {
      const list = kept?.lists.find((l) => l.id === id);
      return list ? change(items(id, (xs) => xs.filter((x) => x.id !== key)), () => putItems(id, list.items.filter((x) => x.id !== key))) : Promise.resolve(false);
    },
    moveTo: async (from: string, to: string, it: WatchItem) => {
      const a = kept?.lists.find((l) => l.id === from), b = kept?.lists.find((l) => l.id === to);
      if (!a || !b) return;
      if (b.items.some((x) => x.id === it.id)) return change(items(from, (xs) => xs.filter((x) => x.id !== it.id)), () => putItems(from, a.items.filter((x) => x.id !== it.id)));
      // the new list first: if its limit refuses, the instrument stays where it was
      return change((ls) => items(to, (xs) => [...xs, it])(items(from, (xs) => xs.filter((x) => x.id !== it.id))(ls)),
        () => putItems(to, [...b.items, it]).then(() => putItems(from, (kept?.lists.find((l) => l.id === from) ?? a).items.filter((x) => x.id !== it.id))));
    },
    create: async (name: string): Promise<string | null> => {
      try { const a = await createList(name); take(a); return a.lists[a.lists.length - 1].id; } catch (e) { fail(e); return null; }
    },
    rename: (id: string, name: string) => change((ls) => ls.map((l) => (l.id === id ? { ...l, name } : l)), () => renameList(id, name)),
    delete: (id: string) => change((ls) => ls.filter((l) => l.id !== id), () => deleteList(id)),
    order: (ids: string[]) => change((ls) => [ls[0], ...ids.map((i) => ls.find((l) => l.id === i)!).filter(Boolean)], () => putOrder(ids)),
    DEFAULT_ID,
  };
}
