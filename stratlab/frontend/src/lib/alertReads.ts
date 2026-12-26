import { useCallback, useEffect, useMemo, useState } from "react";
import { alertsApi, type AnyAlert } from "./alerts";
import type { AlertQuote, Levels } from "./alertPage";
import { quotesInBatches } from "./investUi";
import { liveQuote, useLiveRefresh } from "./liveRefresh";
import { researchApi, type Region } from "./research";

/** What each alert's level is worked out from (the Alerts page and My space's card, Release 246): the prices now, again each minute while they trade, and the stored
 * closes and ranges. An alert added or removed keeps what is there while the rest is read. `wait`: not all of it is in yet. */
export function useAlertReads(active: AnyAlert[] | null | undefined): { levels: Levels | "failed" | null; quotes: Record<string, AlertQuote | null> | null; wait: boolean } {
  const [levels, setLevels] = useState<Levels | "failed" | null>(null);
  const [quotes, setQuotes] = useState<Record<string, AlertQuote | null> | null>(null);
  const watched = useMemo(() => [...new Set((active ?? []).map((a) => `${a.region}:${a.symbol}`))].sort().join(","), [active]);
  const readQuotes = useCallback((live: () => boolean) => Promise.all((["IN", "US"] as Region[]).map((r) => {
    const syms = watched.split(",").filter((x) => x.startsWith(`${r}:`)).map((x) => x.slice(3));
    return syms.length ? quotesInBatches((s) => researchApi.quotes(r, s), syms, (soFar) => setQuotes((now) => ({ ...now, ...Object.fromEntries(Object.entries(soFar).flatMap(([s, q]) => (q?.price == null && now?.[`${r}:${s}`] ? [] : [[`${r}:${s}`, q]]))) })), live) : null;
  })), [watched]);
  useEffect(() => {
    if (!watched) return;
    let live = true;
    void readQuotes(() => live);
    alertsApi.levels().then((x) => { if (live) setLevels(x); }).catch(() => { if (live) setLevels("failed"); });
    return () => { live = false; };
  }, [watched, readQuotes]);
  useLiveRefresh(!!quotes && Object.values(quotes).some((q) => liveQuote(q?.at)), () => { void readQuotes(() => true); });
  return { levels, quotes, wait: !!watched && (levels === null || !quotes || watched.split(",").some((k) => !(k in quotes))) };
}
