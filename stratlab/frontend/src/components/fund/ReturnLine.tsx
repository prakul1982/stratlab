import { useEffect, useMemo, useState } from "react";
import { api } from "../../lib/api";
import { fmtDate, pct, price } from "../../lib/format";
import { navFacts, periodDays } from "../../lib/fundBook";
import type { FundNavs, FundPlan } from "../../lib/funds";
import { Signed } from "../kit";
import { Lines } from "../viz";

const EVERY = 3000, MOST = 40;

/** One plan's NAV from any day to any other, from AMFI's public daily history: exact for the days asked, never the nearest step. The first time a period is asked for the
 * history is read in the background, and the line comes when it is in. */
export function ReturnLine({ fund, plan, period }: { fund: string; plan: FundPlan; period: string }) {
  const span = useMemo(() => periodDays(period, plan.date ?? "", plan.launch ?? null), [period, plan.date, plan.launch]);
  const [got, setGot] = useState<FundNavs | null>(null), [error, setError] = useState(false), [tries, setTries] = useState(0);
  useEffect(() => { setGot(null); setTries(0); }, [fund, plan.code, span?.start, span?.end]);
  useEffect(() => {
    if (!span) return;
    let live = true, timer = 0;
    setError(false);
    api<FundNavs>(`/invest/funds/${encodeURIComponent(fund)}/nav?code=${plan.code}&start=${span.start}&end=${span.end}`)
      .then((x) => { if (!live) return; setGot(x); if (x.reading && tries < MOST) timer = window.setTimeout(() => setTries((n) => n + 1), EVERY); })
      .catch(() => { if (live) setError(true); });
    return () => { live = false; window.clearTimeout(timer); };
  }, [fund, plan.code, span?.start, span?.end, tries]); // eslint-disable-line react-hooks/exhaustive-deps
  const p = got?.points ?? [], f = navFacts(p), money = (n: number) => price(n, "INR");
  const word = !span ? "These days can't be read." : error || got?.failed || (got?.reading && tries >= MOST) ? "The daily NAVs couldn't be read just now. Try again in a while."
    : !got || got.reading ? "Reading the daily NAVs…" : !f ? `No NAVs were published between ${fmtDate(span.start)} and ${fmtDate(span.end)}.` : null;
  return (
    <div className="nav-line" data-testid="nav-line">
      <p className="nav-say">{f ? <><Signed value={f.change} fmt={(x) => pct(x, 2)} /> from {fmtDate(p[0][0])} to {fmtDate(p[p.length - 1][0])}{f.yearly != null && <>, <b>{pct(f.yearly, 2)}</b> a year</>}</> : <span className="k-muted" role="status">{word}</span>}</p>
      <div className="nav-box">{f && <Lines days={p.map((x) => x[0])} lines={[{ id: "nav", name: "NAV", values: p.map((x) => x[1]), tone: "s1", fill: true }]} base={{ value: p[0][1] }} fmt={money} label={`NAV of the ${plan.plan} plan`}
        facts={(i) => <span>{pct((p[i][1] / p[0][1] - 1) * 100, 2)} since the first day</span>} testId="nav-lines" />}</div>
      <p className="k-small k-muted nav-foot">{f && <>Highest {money(f.hi[1])} on {fmtDate(f.hi[0])}, lowest {money(f.lo[1])} on {fmtDate(f.lo[0])}{f.fall.pct < 0 ? <>, deepest fall {pct(f.fall.pct, 1)} from {fmtDate(f.fall.from)} to {fmtDate(f.fall.to)}</> : null}. The benchmark and the category have no daily figures here.
        {!/growth/i.test(plan.option) && " This option pays income out, which its NAV falls by."}</>}</p>
    </div>
  );
}
