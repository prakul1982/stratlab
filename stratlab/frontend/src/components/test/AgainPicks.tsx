import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, ApiError } from "../../lib/api";
import { useApp } from "../../lib/app";
import { trackBacktest } from "../../lib/analytics";
import { isCurrentSetup } from "../../lib/compare";
import { fmtDate, periodName, TF_NAME } from "../../lib/format";
import { addDays } from "../../lib/dateInput";
import { runWith } from "../../lib/runView";
import { PERIODS } from "../../lib/testPeriods";
import type { Experiment, Notebook, Tf } from "../../lib/types";
import { ConfirmDialog } from "../kit";
import { Pick } from "../viz";
import { parseCustom } from "../viz/chips";

type Want = { tf: Tf; days?: number; range?: { start: string; end: string } | null };

/** A run's candles and period as two of the page's choices. A run is one test, so another choice opens the notebook's run that has it, and where there is none it asks
 *  first: the same rules are then tested again as the notebook's next version. `reload` reads the notebook again before the new run's page opens. */
export function AgainPicks({ nb, e, reload }: { nb: Notebook; e: Experiment; reload: () => Promise<void> }) {
  const { markets, fail, notify, refreshMe, refreshNotebooks } = useApp(), nav = useNavigate();
  const [ask, setAsk] = useState<Want | null>(null), [busy, setBusy] = useState(false);
  const market = markets.find((m) => m.id === (e.instrument.market === "GROUP" ? nb.group?.market : e.instrument.market)), current = isCurrentSetup(e, nb);
  const upload = e.instrument.market === "CSV", most = (tf: Tf) => market?.max_days?.[tf] ?? 3650, today = new Date().toISOString().slice(0, 10);
  const tfs = (Object.keys(TF_NAME) as Tf[]).filter((t) => t === e.tf || !market?.max_days || !!market.max_days[t]);
  const ran = e.req_range?.start && e.req_range.end ? `c:${e.req_range.start}..${e.req_range.end}` : String(e.req_days ?? e.days);
  const steps = [...new Set([...PERIODS[e.tf].filter((d) => d <= most(e.tf)), ...(/^\d+$/.test(ran) ? [Number(ran)] : [])])].sort((a, b) => a - b);
  const pick = (want: Want) => {
    const had = runWith(nb, e, want);
    if (had?.v === e.v) return;
    if (had) nav(`/n/${nb.id}/e/${had.v}`); else setAsk(want);
  };
  const candles = (tf: Tf) => {
    const days = e.req_range?.start ? undefined : Number(ran), cap = most(tf);
    pick({ tf, ...(e.req_range?.start ? { range: e.req_range as { start: string; end: string } } : { days: days! > cap ? PERIODS[tf].filter((d) => d <= cap).pop() ?? cap : days }) });
  };
  const period = (v: string) => { const c = parseCustom(v); pick(c?.kind === "dates" ? { tf: e.tf, range: { start: c.from || addDays(today, 1 - most(e.tf)), end: c.to || today } } : { tf: e.tf, days: Number(v), range: null }); };
  const says = (w: Want) => `${(TF_NAME[w.tf] ?? w.tf).toLowerCase()} candles, ${w.range?.start ? `${fmtDate(w.range.start)} to ${fmtDate(w.range.end)}` : `the last ${periodName(w.days ?? Number(ran))}`}`;
  const run = async () => {
    const w = ask!;
    setAsk(null);
    if (!current) { nav(`/n/${nb.id}`, { state: { use: e.v } }); return; }
    setBusy(true);
    const turned = w.tf !== nb.strategy.tf, back = nb.strategy;
    try {
      if (turned) await api(`/notebooks/${nb.id}`, { method: "PUT", body: { strategy: { ...back, tf: w.tf } } });
      try {
        const span = w.range?.start ? Math.round((Date.parse(w.range.end) - Date.parse(w.range.start)) / 864e5) + 1 : w.days!;
        const out = await api<{ experiment: Experiment }>(`/notebooks/${nb.id}/experiments`, { method: "POST", body: { label: "", days: Math.min(3650, Math.max(5, span)), ...(w.range?.start ? { start: w.range.start, end: w.range.end } : {}) } });
        trackBacktest(e.group ? "group" : "notebook"); refreshMe(); void refreshNotebooks();
        await reload();
        nav(`/n/${nb.id}/e/${out.experiment.v}`);
      } catch (x) {
        if (turned) await api(`/notebooks/${nb.id}`, { method: "PUT", body: { strategy: back } }).catch(() => undefined);      // nothing was run: the notebook keeps the candles it had
        const v = x instanceof ApiError && x.code === "unchanged" ? /\bv(\d+)\b/.exec(x.message)?.[1] : null;
        if (v) notify((x as Error).message, { label: `Open v${v}`, run: () => nav(`/n/${nb.id}/e/${v}`) }); else throw x;
      }
    } catch (x) { fail(x); } finally { setBusy(false); }
  };
  return (
    <>
      <Pick label="Candles" value={e.tf} onChange={(v) => candles(v as Tf)} options={tfs.map((t) => ({ value: t, label: TF_NAME[t] }))} disabled={upload || busy} testId="run-candles" />
      <Pick label="Period" value={ran} onChange={period} options={steps.map((d) => ({ value: String(d), label: periodName(d) }))} custom={upload ? undefined : { kind: "dates", min: addDays(today, 1 - most(e.tf)), max: today }} disabled={upload || busy} testId="run-period" />
      {busy && <span className="k-note" role="status">Testing the rules again…</span>}
      {ask && (
        <ConfirmDialog title={current ? "Test it again?" : `Use v${e.v}'s rules again?`} danger={false} confirmLabel={current ? "Run the test" : "Take me to the notebook"} onConfirm={() => void run()} onClose={() => setAsk(null)}>
          {current ? <>No run of this notebook has {says(ask)} with these rules. Testing them makes the notebook's next version and counts as one experiment. This one stays as it is.</>
            : <>No run of this notebook has {says(ask)} with these rules, and the notebook has moved on since v{e.v}. It takes these rules back first, so you can test them again there.</>}
        </ConfirmDialog>)}
    </>
  );
}
