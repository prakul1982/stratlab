import { useEffect, useState } from "react";
import { api } from "../../lib/api";
import type { FundNavs } from "../../lib/funds";

const EVERY = 3000, MOST = 40;
/** One plan's daily NAVs between two days. The first time a period is asked for the history is read in the background, and this asks again until it is in. `word`: what to say
 * while there is nothing to draw. */
export function useNavs(fund: string, code: string, span: { start: string; end: string } | null): { got: FundNavs | null; word: string | null } {
  const [got, setGot] = useState<FundNavs | null>(null), [error, setError] = useState(false), [tries, setTries] = useState(0);
  useEffect(() => { setGot(null); setTries(0); }, [fund, code, span?.start, span?.end]);
  useEffect(() => {
    if (!span) return;
    let live = true, timer = 0;
    setError(false);
    api<FundNavs>(`/invest/funds/${encodeURIComponent(fund)}/nav?code=${code}&start=${span.start}&end=${span.end}`)
      .then((x) => { if (!live) return; setGot(x); if (x.reading && tries < MOST) timer = window.setTimeout(() => setTries((n) => n + 1), EVERY); })
      .catch(() => { if (live) setError(true); });
    return () => { live = false; window.clearTimeout(timer); };
  }, [fund, code, span?.start, span?.end, tries]); // eslint-disable-line react-hooks/exhaustive-deps
  const word = !span ? "These days can't be read." : error || got?.failed || (got?.reading && tries >= MOST) ? "The daily NAVs couldn't be read just now. Try again in a while." : !got || got.reading ? "Reading the daily NAVs…" : null;
  return { got: got && !got.reading ? got : null, word };
}
