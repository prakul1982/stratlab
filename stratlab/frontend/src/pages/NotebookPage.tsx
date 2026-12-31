import { download } from "../lib/share";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { notebookTitle, useDocTitle } from "../lib/title";
import { Link, useLocation, useNavigate, useParams } from "react-router-dom";
import { api, ApiError } from "../lib/api";
import { useApp } from "../lib/app";
import { fillsLine, liveLimitLine, STOP_IS_FINAL, trialStartLine } from "../lib/paperText";
import { currencySymbol, dateOnly, money, pct, periodName, TF_NAME } from "../lib/format";
import { followNames, isAutoNotebookName, rebuiltGaps, rebuiltRisk, riskForCurrency, stopChosen, stopIsDefault, stopUnset, usesPro, wordsNow } from "../lib/rules";
import { runCopy, runTime, setupOf, setupOfRun, tradesCount, type Setup } from "../lib/notebookText";
import { isCurrentSetup } from "../lib/compare";
import { runLabel } from "../lib/runView";
import type { Experiment, Instrument, LiveRow, Notebook, Strategy } from "../lib/types";
import { getUpload } from "../lib/upload";
import { fitGaps, makeSaver, type SaveState } from "../lib/notebookSave";
import { track, trackBacktest } from "../lib/analytics";
import { dateSpan, spanCheck, spanDates, spanDays, SPAN_UNITS } from "../lib/intervals";
import { addDays, showDay } from "../lib/dateInput";
import { firstPeriod, PERIODS } from "../lib/testPeriods";
import { GapsCard, type GapInfo } from "../components/Gaps";
import { Copy, Download, Pin, Pulse, Sparkle, Trash } from "../components/Icons";
import { RuleAlertButton } from "../components/RuleAlertButton";
import { MoreMenu } from "../components/MoreMenu";
import { RulesCard } from "../components/Rules";
import { AutoGrow, Info, Modal, VerdictBadge } from "../components/ui";
import { Card, CheckField, ChipBar, ConfirmDialog, DataTable, EmptyState, ErrorState, Field, FormGrid, Notice, PageHeader, PlanNote, Signed, Skeleton, type Column } from "../components/kit";
import { HELP } from "../lib/help";
import { sipTestLink } from "../lib/sip";
import { isLegacyEmptied, legacyNote } from "../lib/legacyRun";
import { IdeaComposer } from "../components/IdeaComposer";
import { LastResult } from "../components/test/LastResult";
import { TradeBoxes } from "../components/trade/TradeBoxes";
import { KeptBox } from "../components/kit/blocks";
import { CalmHead } from "../components/viz";
import "./trade/trade.css";
import "./notebook.css";
import { usePlansAction, usePlansToast } from "../components/PlanInterest";
import { badgeLabel, unseenRet } from "../lib/tradeUi";
import { LIMITS } from "../lib/plans";
import { scrollBehavior } from "../lib/motion";
import { DemergerFlag } from "../components/DemergerNote";

/* /n/:id: one notebook: its question, what it tests on, the rules, and every experiment run on them. Built from the kit
 * (components/kit). The last result stands on top, then the rules, then testing them again; every test, the lab notes, the name and
 * the question are boxes that open (the overhaul the owner approved 29 Dec; the notes floated at the bottom-right before). */


/** `page` names a sub-page of the notebook for the tab ("Run v2", "Compare runs"); the notebook's own page has none. */
export function useNotebook(id: string | undefined, page?: string) {
  const { fail, refreshNotebooks } = useApp();
  const [nb, setNb] = useState<Notebook | null>(null);
  useDocTitle(notebookTitle(nb?.name, page));          // the notebook's own name in the tab, not "Notebooks"; a run or the compare page says which
  // why there's no notebook to show: none at this address (deleted, mistyped, another account's), or it couldn't be read
  const [problem, setProblem] = useState<"missing" | "error" | null>(null);
  // "failed": the last save didn't reach the server; its edits wait for Retry (or the next save)
  const [saving, setSaving] = useState<SaveState>("idle");
  const timer = useRef<number>(undefined);

  const seq = useRef(0);       // a slower answer for the notebook just left must not land on this one
  const load = useCallback(async () => {
    if (!id) return;
    const n = ++seq.current;
    setProblem(null);
    try { const x = await api<Notebook>(`/notebooks/${id}`); if (n === seq.current) setNb(x); } catch (e) {
      if (n !== seq.current) return;
      const status = (e as ApiError).status;
      if (status === 404 || status === 400 || status === 422) setProblem("missing");      // a page says so; no toast
      else { setProblem("error"); fail(e); }
    }
  }, [id, fail]);
  useEffect(() => { setNb(null); load(); }, [load]);

  // the edits on their way to the server (lib/notebookSave): a failed save keeps them for Retry or the next save
  const failRef = useRef(fail);
  failRef.current = fail;
  const refreshRef = useRef(refreshNotebooks);
  refreshRef.current = refreshNotebooks;
  const saver = useMemo(() => makeSaver((body) => api(`/notebooks/${id}`, { method: "PUT", body }), {
    state: setSaving,
    saved: (body) => { if ("name" in body || "instrument" in body || "question" in body) refreshRef.current(); },
    failed: (e, quiet) => { if (!quiet) failRef.current(e); },
  }), [id]);
  const flush = useCallback((quiet = false): Promise<boolean> => (id ? saver.flush(quiet) : Promise.resolve(true)), [id, saver]);

  const held = useRef<Notebook | null>(null);        // the notebook as it stands, edits made in the same moment included
  held.current = nb;
  const patch = useCallback((edit: Partial<Notebook> & { instrumentId?: string | null }, now = false) => {
    let p = edit;
    // a notebook tests on one instrument or on a group: picking one leaves the other, here as on the server
    if (p.instrumentId !== undefined && p.group === undefined) p = { ...p, group: null };
    // a name and a question the notebook was given follow its rules and its market; ones the person typed never change (Release 226, trader 12)
    if (held.current && p.name === undefined && (p.strategy || p.instrument || p.group)) {
      const f = followNames(held.current, { ...held.current, ...p } as Notebook);
      if (f.name) p = { ...p, name: f.name, strategy: { ...(p.strategy ?? held.current.strategy), name: f.strategyName! } };
      if (f.question && p.question === undefined) p = { ...p, question: f.question };
    }
    if (held.current) held.current = { ...held.current, ...p };
    setNb((cur) => (cur ? { ...cur, ...p } : cur));
    const body: Record<string, unknown> = {};
    if (p.name !== undefined) body.name = p.name;
    if (p.question !== undefined) body.question = p.question;
    if (p.notes !== undefined) body.notes = p.notes;
    if (p.strategy !== undefined) body.strategy = p.strategy;
    // the questions go through the same queue as the pick they follow: two requests at once could each write over the other's
    // field, and a pick made just before leaving was lost while its question stayed ticked (DA-003)
    if (p.gaps !== undefined) { if (p.gaps) body.gaps = fitGaps(p.gaps); else body.clearGaps = true; }
    if (p.instrumentId !== undefined) { body.instrument = p.instrumentId ?? ""; body.group = undefined; }
    if (p.group) { body.group = p.group; body.instrument = undefined; }
    // an upload's currency is the one picked for it (the server can't tell from the file)
    if (p.instrumentId?.startsWith("CSV:") && p.instrument && "currency" in p.instrument && p.instrument.currency) body.currency = p.instrument.currency;
    saver.add(body);
    window.clearTimeout(timer.current);
    if (now) void flush(); else timer.current = window.setTimeout(() => void flush(), 700);
  }, [flush, saver]);

  useEffect(() => () => { window.clearTimeout(timer.current); void flush(); }, [flush]);
  return { nb, setNb, patch, saving, reload: load, flush, problem };
}

/** What a notebook page shows instead of skeletons when there's no notebook to open: not found (with the way to your
 * notebooks, like the site's own not-found page), or couldn't be read (with Try again). Undefined while it loads. */
export function NotebookProblem({ problem, retry }: { problem: "missing" | "error" | null; retry: () => void }) {
  if (problem === "missing") return (
    <div className="k-page">
      <PageHeader eyebrow="Not found" title="Notebook not found"
        lede="There's no notebook at this address. It may have been deleted, or the link may be mistyped or from another account." />
      <div className="gate-actions">
        <Link className="btn" to="/notebooks">Go to notebooks</Link>
        <Link className="btn quiet" to="/new">Start a new notebook</Link>
      </div>
    </div>
  );
  if (problem === "error") return (
    <div className="k-page">
      <PageHeader eyebrow="Trade · Strategies" title="Notebook" />
      <ErrorState title="The notebook couldn't be opened" action={{ label: "Try again", onClick: retry }}>
        Nothing in it has changed. Try again in a moment, or go to <Link className="link" to="/notebooks">your notebooks</Link>.
      </ErrorState>
    </div>
  );
  return null;
}

/** A return at the account's floor says the money was lost, not just "−100.0%" (R30-012: the engine holds a wiped-out account's loss to −100%). */
const lost = (v: number | null | undefined) => (typeof v === "number" && v <= -100 ? `Capital lost (${pct(v)})` : pct(v));

function marketName(inst: Instrument | null, markets: { id: string; name: string }[]) {
  if (!inst) return null;
  return markets.find((m) => m.id === inst.market)?.name ?? (inst.market === "IN" ? "India" : inst.market);
}

/** One notebook's page, started fresh for each notebook: what was typed for the run, the test period, the paper-session
 * lookup and any open editor belong to the notebook they were set on. */
export function NotebookPage() {
  const { id } = useParams();
  return <NotebookView key={id} />;
}

function NotebookView() {
  const { id } = useParams();
  const nav = useNavigate();
  const plansToast = usePlansToast();
  const plansAction = usePlansAction();
  const loc = useLocation();
  const { markets, fail, notify, refreshMe, refreshNotebooks, me, allIndicators, fno } = useApp();
  const feats = me?.plan_info.features;
  const canExport = !!feats?.export;
  // what the plan allows, known before Start (the server says the same at Start): paper trading a group (Basic), and its
  // faster entries and spread limit (Pro)
  const groupOk = feats ? !!feats.group_live : true, fastOk = feats ? !!feats.fast_entries : true;
  const { nb, patch, saving, setNb, flush, problem, reload } = useNotebook(id);
  const [gaps, setGaps] = useState<GapInfo | null>((loc.state as { gaps?: GapInfo } | null)?.gaps ?? null);
  const [days, setDays] = useState("");
  const [label, setLabel] = useState("");
  const [running, setRunning] = useState(false);
  const mounted = useRef(true);       // a run finishing after you've gone to another page doesn't take you back
  useEffect(() => { mounted.current = true; return () => { mounted.current = false; }; }, []);
  const starting = useRef(false);     // set before the flush, so a second click can't start another run
  // how long the run has taken so far, said on the button: a group's first run reads every stock's prices and can take a
  // minute or two (R11C-018: over 2 minutes with no sign of progress under "Takes a few seconds")
  const [elapsed, setElapsed] = useState(0);
  useEffect(() => {
    if (!running) { setElapsed(0); return; }
    const t0 = Date.now();
    const t = window.setInterval(() => setElapsed(Math.floor((Date.now() - t0) / 1000)), 1000);
    return () => window.clearInterval(t);
  }, [running]);
  const [rewrite, setRewrite] = useState(false);
  const [groupStart, setGroupStart] = useState(false);
  const [paperAsk, setPaperAsk] = useState(false);
  // a paper session already running these rules: the button opens it instead of starting another
  const [live, setLive] = useState<LiveRow | null>(null);
  useEffect(() => {
    if (!nb?.id) return;
    let on = true;
    const instId = nb.instrument && "id" in nb.instrument ? nb.instrument.id : null;
    api<LiveRow[]>("/live/sessions").then((rows) => {
      if (on) setLive(rows.find((r) => r.status === "running" && r.name === nb.name && (!instId || r.instrument?.id === instId)) ?? null);
    }).catch(() => undefined);
    return () => { on = false; };
  }, [nb?.id, nb?.name]);   // eslint-disable-line react-hooks/exhaustive-deps
  const [removing, setRemoving] = useState(false);
  const [fast, setFast] = useState({ ticks: false, maxSpreadPct: 0, minPrice: 0 });

  // the questions about the idea are kept with the notebook: the ones a new notebook arrives with are saved, and a
  // notebook opened again shows the ones still open (R5O-010)
  const saveGaps = useCallback((g: GapInfo) => {
    setGaps(g);
    if (id) patch({ gaps: g }, true);
  }, [id, patch]);
  const arrived = (loc.state as { gaps?: GapInfo } | null)?.gaps ?? null;
  const loadedId = nb?.id;
  useEffect(() => {
    if (!loadedId) { setGaps(arrived); return; }
    if (arrived) { if (!nb?.gaps) saveGaps(arrived); else setGaps(nb.gaps); }
    else setGaps(nb?.gaps ?? null);
  }, [id, loc.state, loadedId]);    // eslint-disable-line react-hooks/exhaustive-deps
  const applyRef = useRef<(action: string) => void>(undefined);
  const runRef = useRef<() => void>(undefined);
  const pendingAction = useRef<{ action?: string; use?: number } | null>(null);
  useEffect(() => { const st = loc.state as { action?: string; use?: number } | null; pendingAction.current = st?.action || st?.use ? { action: st.action, use: st.use } : null; }, [loc.state]);
  const backRef = useRef<(v: number) => Promise<boolean>>(undefined);
  // the run whose rules and market were brought back, and what the notebook held before, to put back
  const [broughtBack, setBroughtBack] = useState<{ v: number; before: Setup } | null>(null);
  useEffect(() => {
    // a button pressed on a verdict page is applied once the notebook has loaded; one on an older run brings that run's own rules and market
    // back first (Release 226: "Only buy above the 200-period average" on v1 changed v3's rules)
    if (!nb || !pendingAction.current) return;
    const { action, use } = pendingAction.current;
    pendingAction.current = null;
    nav(loc.pathname + loc.search, { replace: true, state: null });      // done once: opening the page again (Back, a reload) doesn't repeat it
    setTimeout(() => void (async () => {
      if (use && !(await backRef.current?.(use))) return;
      if (action) setTimeout(() => applyRef.current?.(action), 50);
    })(), 50);
  }, [nb?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key === "Enter" && !document.querySelector(".modal")) { e.preventDefault(); runRef.current?.(); }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  if (!nb && problem) return <NotebookProblem problem={problem} retry={reload} />;
  if (!nb) return <div className="k-page"><PageHeader eyebrow="Trade · Strategies" title="Notebook" /><Card><Skeleton label="Opening notebook" /></Card></div>;
  const s = nb.strategy;
  const inst = nb.instrument && "symbol" in nb.instrument ? nb.instrument : null;
  const group = nb.group && nb.group.members?.length ? nb.group : null;
  const market = markets.find((m) => m.id === (group?.market ?? inst?.market));
  // nothing chosen yet: no currency is shown, so the capital doesn't read as rupees for a test that may run in dollars (DP1-012)
  const currency = group ? (market?.currency ?? "") : inst ? inst.currency || (inst.market === "IN" ? "INR" : "") : "";
  const maxDays = market?.max_days?.[s.tf] ?? 3650;
  const periods = PERIODS[s.tf].filter((d) => d <= maxDays);
  // a test between two dates (Release 226: "I can't test only the 2020 fall")
  const today = new Date().toISOString().slice(0, 10);
  const earliest = addDays(today, 1 - maxDays);
  const asDates = spanDates(days);
  const between = asDates && asDates.start >= earliest ? asDates : null;
  const picked = spanDays(days) ?? Number(days);
  // the first test covers years of prices, as the page promises: 5 years of daily candles (or all there is), a
  // shorter span of intraday ones (R5O-010)
  const last = (nb.experiments ?? []).slice(-1)[0] as Experiment | undefined;
  // the test period the last run used, when this notebook still offers it: the next run starts there, not back at 5 years (round 39)
  const lastDays = last && last.tf === s.tf && periods.includes(last.days) ? last.days : undefined;
  const fallbackPeriod = lastDays ?? firstPeriod(s.tf, maxDays);
  const period = between ? Math.min(3650, Math.max(5, between.days)) : periods.includes(picked) || (picked >= 5 && picked <= maxDays) ? picked : fallbackPeriod ?? 365;
  const periodValue = between ? days : periods.includes(period) ? String(period) : days;
  // the period in use always has its chip, also one brought back from a run that this device never added
  const periodChips = [...periods.map((d) => ({ value: String(d), label: periodName(d) })),
    ...(between ? [{ value: days, label: `${showDay(between.start)} to ${showDay(between.end)}` }]
      : days && periodValue === days && /^\d+$/.test(days) && !periods.includes(period) ? [{ value: days, label: periodName(period) }] : [])];
  const isUpload = inst?.market === "CSV";
  const experiments = [...(nb.experiments || [])].reverse();
  const nextV = ((nb.experiments ?? []).slice(-1)[0]?.v ?? 0) + 1;

  // saving rules saves the rules: the notebook's name is the person's, and only a name the notebook was given (none, or
  // the strategy's own) follows a new strategy name (R11C-001: every rule edit put "TCS SMA Crossover" over the name typed)
  const setStrategy = (st: Strategy) => patch({ strategy: st,
    ...(st.name !== s.name && st.name && isAutoNotebookName(nb.name, s.name) ? { name: st.name } : {}) });

  // this month's experiments are used up on the plan (also when viewing as a smaller plan than the owner's own use, R17-004)
  const outOfRuns = me?.usage.backtests_limit != null && me.usage.backtests_used >= me.usage.backtests_limit;
  // what the plan won't run, said under the Run button before it's pressed, not only after (R92-002)
  const groupCap = me?.plan_info.group_size;
  const planBlock = !fno && inst?.fno ? "Indian F&O is on the Pro plan."
    : !allIndicators && usesPro(s) ? "These rules use indicators beyond price, SMA, EMA and RSI. Basic unlocks all of them."
    : group && groupCap != null && group.members.length > groupCap
      ? `Your ${me!.plan_info.name} plan tests up to ${groupCap} instruments in a group and this one has ${group.members.length}: pick fewer, or ${group.members.length <= LIMITS.basic.group_size ? `Basic tests up to ${LIMITS.basic.group_size}` : `Pro tests up to ${LIMITS.pro.group_size}`}.`
    : null;
  // what starting one more paper session would meet, said before Paper trade is pressed (DP1-014)
  const nextLive = me?.plan === "free" ? { name: "Basic", limit: LIMITS.basic.live_limit } : me?.plan === "basic" ? { name: "Pro", limit: LIMITS.pro.live_limit } : null;
  const liveFull = me && !live ? liveLimitLine(me.live_running, me.live_limit, nextLive) : null;
  // a group trades on intraday candles only: said on the button, before the click (DP1-016)
  const groupDaily = !!group && groupOk && s.tf === "1d";
  // when the month's backtests start again, and what the next plan gives (DP1-009)
  // (the month is India's, as the server counts it)
  const resetDay = (() => { const ist = new Date(Date.now() + 5.5 * 3600_000);
    return new Date(Date.UTC(ist.getUTCFullYear(), ist.getUTCMonth() + 1, 1)).toLocaleDateString("en-GB", { timeZone: "UTC", day: "numeric", month: "short" }); })();
  const moreRuns = me?.plan === "free" ? ` Basic gives ${LIMITS.basic.backtests_per_month} a month.` : me?.plan === "basic" ? " Pro has no limit on backtests." : "";
  const run = async () => {
    if (running || starting.current) return;
    if (!s.entry.length && !(s.shortEntry ?? []).length) { notify("Add at least one entry rule first."); return; }
    if (planBlock) { plansToast(planBlock); return; }
    // nothing chosen to test on: the run would go to the default instrument and its defaults for money (BTC/USD with $500,000
    // and a $20 order fee, DA-003), so it waits for a choice
    if (!inst && !group) { notify("Choose what to test it on first: a market and an instrument, or a group.", { label: "Choose market", run: () => nav(`/n/${nb.id}/market`) }); return; }
    const body: Record<string, unknown> = { label: label.trim(), days: period, ...(between ? { start: between.start, end: between.end } : {}) };
    if (isUpload) {
      const up = getUpload(nb.id);
      if (!up) { notify("Upload your CSV again: this browser no longer has it."); nav(`/n/${nb.id}/market`); return; }
      Object.assign(body, { bars: up.bars, upload: { name: up.name, currency: up.currency, step: up.step } });
    }
    starting.current = true;
    setRunning(true);
    try {
      // the run tests the rules on the server: a save that didn't get there would test the old ones
      if (!(await flush(true))) {
        notify("The rules couldn't be saved, so nothing was run. The test would have used the rules as they were before your edit.",
          { label: "Retry the save", run: () => void flush() });
        return;
      }
      const out = await api<{ experiment: Experiment; defaulted?: string | null; instrument?: Instrument | null }>(`/notebooks/${nb.id}/experiments`, { method: "POST", body });
      trackBacktest(group ? "group" : "notebook");
      setNb((cur) => (cur ? { ...cur, ...(out.instrument ? { instrument: out.instrument } : {}), experiments: [...(cur.experiments || []), out.experiment] } : cur));
      setLabel("");
      refreshMe();
      refreshNotebooks();
      // nothing was picked, so it ran on the default; say which, and where to change it
      if (out.defaulted) notify(`Tested on ${out.defaulted}, the default. Change it under Testing on.`, { label: "Change market", run: () => nav(`/n/${nb.id}/market`) });
      if (mounted.current) nav(`/n/${nb.id}/e/${out.experiment.v}`);
      else notify(`Test ${out.experiment.v} of "${nb.name}" finished.`, { label: `Open v${out.experiment.v}`, run: () => nav(`/n/${nb.id}/e/${out.experiment.v}`) });
    } catch (e) {
      // the run it repeats can be an earlier one of today's, not only the last (DP1-009): the message names it
      const sameV = e instanceof ApiError && e.code === "unchanged" ? Number(/\bv(\d+)\b/.exec(e.message)?.[1] ?? last?.v) : NaN;
      if (sameV) notify(e instanceof Error ? e.message : "Nothing has changed since the last run.", { label: `Open v${sameV}`, run: () => nav(`/n/${nb.id}/e/${sameV}`) });
      else fail(e);
    } finally { starting.current = false; if (mounted.current) setRunning(false); }
  };

  runRef.current = run;

  const del = async () => {
    setRemoving(false);
    try { await api(`/notebooks/${nb.id}`, { method: "DELETE" }); await refreshNotebooks(); nav("/notebooks"); } catch (e) { fail(e); }
  };

  const togglePin = async () => {
    const pinned = !nb.pinned;
    setNb({ ...nb, pinned });
    try { await api(`/notebooks/${nb.id}`, { method: "PUT", body: { pinned } }); await refreshNotebooks(); notify(pinned ? "Pinned to the top of your notebooks." : "Unpinned."); }
    catch (e) { setNb({ ...nb, pinned: !pinned }); fail(e); }
  };

  const duplicate = async () => {
    try {
      // copy the rules as they are on screen, including an edit that hasn't saved yet
      if (!(await flush(true))) { notify("The rules couldn't be saved, so no copy was made.", { label: "Retry the save", run: () => void flush() }); return; }
      const copy = await api<Notebook>(`/notebooks/${nb.id}/duplicate`, { method: "POST" });
      await refreshNotebooks();
      nav(`/n/${copy.id}`);
      notify("Made a copy with the same rules and market. Its tests start fresh.");
    } catch (e) { fail(e); }
  };

  const exportStrategy = async () => {
    if (!canExport) { plansToast("Strategy export is on the Pro plan."); return; }
    try {
      // the group a notebook tests on goes with its rules, so an import sets up the same group (R11C-013)
      const r = await api<Response>("/export/strategy", { method: "POST", raw: true,
        body: { strategy: { ...s, name: nb.name, text: wordsNow(s, group ? [group.name] : [inst?.symbol, inst?.name]) }, instrument: group ? null : inst?.id ?? null, ...(group ? { group } : {}) } });
      download(await r.blob(), (nb.name.replace(/[^a-z0-9]+/gi, "-").replace(/^-+|-+$/g, "") || "strategy") + ".json");
    } catch (e) { fail(e); }
  };

  const paperTrade = async () => {
    if (liveFull) { plansToast(liveFull); return; }       // before the dialog, not as a toast after Start (DP1-014)
    if (group) {
      if (!groupOk) { plansToast("Paper trading a group is on the Basic plan."); return; }
      if (s.tf === "1d") { notify("Paper trading a group needs intraday candles. Switch the rules to 5-minute, 15-minute or 1-hour candles first."); return; }
      setGroupStart(true);
      return;
    }
    if (!inst || isUpload) { notify(isUpload ? "Paper trading needs live prices, so it doesn't work on uploaded data." : "Pick what to trade first."); return; }
    setPaperAsk(true);         // what is about to start, said first (R1-031)
  };
  const startSingle = async () => {
    setPaperAsk(false);
    if (!inst) return;
    try {
      const snap = await api<{ id: string }>("/live/sessions", { method: "POST", body: { strategy: { ...s, name: nb.name }, instrument: inst.id, stopDefault: stopIsDefault(s, gaps) } });
      track("paper trading started", { kind: "single" });
      refreshMe();
      nav(`/paper/${snap.id}`);
    } catch (e) { fail(e); }
  };

  const startGroup = async () => {
    try {
      const snap = await api<{ id: string }>("/live/groups", { method: "POST", body: { strategy: { ...s, name: nb.name }, group, fast, stopDefault: stopIsDefault(s, gaps) } });
      track("paper trading started", { kind: "group" });
      refreshMe();
      nav(`/paper/${snap.id}`);
    } catch (e) { fail(e); }
  };

  backRef.current = async (v) => {
    const e = nb.experiments.find((x) => x.v === v);
    if (!e) return false;
    if (isCurrentSetup(e, nb)) return true;
    const before = setupOf(nb);
    patch(setupOfRun(e, nb));
    // ...and the period it ran over, unless that was a length these candles no longer go back to
    setDays(e.req_range?.start && e.req_range.end ? dateSpan(e.req_range.start, e.req_range.end) : String(e.req_days ?? e.days));
    // saved before anything acts on it: the market page and the options builder read the notebook afresh
    if (!(await flush(true))) { notify(`v${v}'s rules couldn't be saved.`, { label: "Retry the save", run: () => void flush() }); return false; }
    setBroughtBack({ v, before });
    return true;
  };

  const apply = (action: string) => {
    if (action === "longer_period") setDays(String(periods[periods.length - 1]));
    else if (action === "other_instrument") nav(`/n/${nb.id}/market`);
    else if (action === "group") nav(`/n/${nb.id}/market#group`);
    else if (action === "options") nav(`/options?enter=rules&nb=${nb.id}`);
    else if (action === "paper_trade") paperTrade();
    else if (action === "note") { nav({ search: loc.search, hash: "#lab-notes" }, { replace: true }); window.setTimeout(() => document.getElementById("notes")?.focus(), 400); }
    else if (action === "edit_rules") document.querySelector('[data-section="rules-h"]')?.scrollIntoView({ behavior: scrollBehavior(), block: "start" });
    else if (action === "loosen_entry") setStrategy({ ...s, entry: s.entry.map((c) => ({ ...c, op: c.op === "xa" ? "gt" : c.op === "xb" ? "lt" : c.op })) });
    else if (action === "trend_filter") setStrategy({ ...s, entryJoin: "all", entry: [...s.entry, { l: { t: "price" }, op: s.side === "short" ? "lt" : "gt", r: { t: "sma", p: 200 } }] });
    if (["loosen_entry", "trend_filter", "longer_period"].includes(action)) notify("Rules updated. Run the next test to compare.");
  };
  applyRef.current = apply;

  const steps = [
    // a group is something to test on too (R11C-017: a library copy set to a group showed step 1 as next)
    { done: !!inst || !!group, text: "Pick what to test it on", act: () => nav(`/n/${nb.id}/market`) },
    { done: s.entry.length > 0, text: "Check the rules", act: () => document.querySelector('[data-section="rules-h"]')?.scrollIntoView({ behavior: scrollBehavior() }) },
    { done: experiments.length > 0, text: "Run a test", act: () => document.querySelector('[data-section="exp-h"]')?.scrollIntoView({ behavior: scrollBehavior() }) },
  ];
  const nextStep = steps.findIndex((x) => !x.done);

  const cols: Column<Experiment>[] = [
    { key: "v", header: "Run", rowHeader: true, cell: (e) => <Link className="link" to={`/n/${nb.id}/e/${e.v}`}><b>v{e.v}</b></Link> },
    // a run whose figures contradict each other says so in its row, never "Capital lost" (R38-001)
    { key: "ret", header: "Overall", numeric: true, brief: true, cell: (e) => isLegacyEmptied(e) ? "Not shown" : <Signed value={e.stats.ret}>{lost(e.stats.ret)}</Signed> },
    { key: "what", header: "What changed", wrap: true, line: true, cell: (e) => <><Link className="link" to={`/n/${nb.id}/e/${e.v}`}><b>{runLabel(e.label)}</b></Link><span className="k-sub-line">{dateOnly(e.created_at)} · {e.instrument.symbol} · {e.req_range?.start && e.req_range.end ? `${showDay(e.req_range.start)} to ${showDay(e.req_range.end)}` : periodName(e.days)}{isLegacyEmptied(e) ? "" : ` · ${tradesCount(e.stats.n, (e.trades ?? []).filter((t) => !t.exit_t).length)}`}</span>{isLegacyEmptied(e) && <span className="k-sub-line">{legacyNote(e)}</span>}<DemergerFlag note={e.demerger_note} /></> },
    { key: "unseen", header: "Unseen part", numeric: true, cell: (e) => { if (isLegacyEmptied(e)) return "–"; const u = e.verdict.checks.find((c) => c.id === "unseen")?.data; return u ? <Signed value={unseenRet(u)}>{lost(unseenRet(u))}</Signed> : "–"; } },
    { key: "verdict", header: "Verdict", cell: (e) => isLegacyEmptied(e) ? "Not shown" : <VerdictBadge v={e.verdict.verdict} label={badgeLabel(e.verdict)} /> },
  ];

  return (
    <div className="k-page">
      <CalmHead eyebrow="Trade · Strategies" title={nb.name} lede={<Link className="nb-on" to={`/n/${nb.id}/market`} data-testid="nb-market">{group ? `${group.name}, ${group.members.length} ${group.market === "CRYPTO" ? "coins" : "stocks"}` : inst ? inst.symbol : "Choose what to test it on"}{(group || inst) && `${marketName(inst, markets) ?? (group && market?.name) ? `, ${marketName(inst, markets) ?? market?.name}` : ""}, ${TF_NAME[s.tf].toLowerCase()} candles`}</Link>}>
        <span className="k-note nb-save" aria-live="polite">{saving === "failed"
          ? <button type="button" className="link k-down" data-testid="save-retry" onClick={() => void flush()}>Not saved · Retry</button>
          : saving === "saving" ? "Saving…" : saving === "saved" ? "Saved" : ""}</span>
        <button type="button" className="btn outline sm" onClick={togglePin} aria-pressed={!!nb.pinned}><Pin size={17} filled={!!nb.pinned} />{nb.pinned ? "Pinned" : "Pin"}</button>
        <RuleAlertButton nb={nb} inst={isUpload ? { market: "CSV" } : inst} group={!!group} save={() => flush(true)} />
        <MoreMenu align="right" buttonClass="btn outline sm" items={[
          { label: "Describe the idea again", icon: <Sparkle size={16} />, run: () => setRewrite(true) },
          { label: "Change the market", icon: <Pulse size={16} />, run: () => nav(`/n/${nb.id}/market`) },
          { label: "Make a copy", icon: <Copy size={16} />, run: duplicate },
          // says what it gives: the rules as a file to import again; a run's trades download from its verdict page (DA-041)
          { label: `Export the rules${canExport ? "" : " (Pro)"}`, icon: <Download size={16} />, run: exportStrategy },
          { label: "Delete notebook", icon: <Trash size={16} />, run: () => setRemoving(true), danger: true },
        ]} />
        {live ? <Link className="btn sm" to={`/paper/${live.id}`} title={`Running since ${dateOnly(live.started_at)}`}><Pulse size={17} />Paper trading · open</Link>
          : <button type="button" className="btn sm" onClick={paperTrade} disabled={(!inst && !group) || isUpload}
            title={liveFull ?? (groupDaily ? "Paper trading a group needs 5-minute, 15-minute or 1-hour candles." : undefined)}>
            <Pulse size={17} />Paper trade it{group && !groupOk ? " (Basic)" : groupDaily ? " (needs intraday candles)" : liveFull ? " (limit reached)" : ""}</button>}
      </CalmHead>

      {broughtBack && (
        <Notice role="status" label="Rules brought back" actions={<>
          <button type="button" className="btn quiet sm" onClick={() => { patch(broughtBack.before, true); setBroughtBack(null); }}>Put back what was here</button>
          <button type="button" className="btn quiet sm" onClick={() => setBroughtBack(null)}>Keep v{broughtBack.v}'s</button>
        </>}>
          <span data-testid="brought-back"><b>The notebook has v{broughtBack.v}'s rules and market again</b> ({group?.name ?? inst?.symbol ?? "uploaded data"}). Every run stays as it is.</span>
        </Notice>
      )}

      {last && <LastResult nb={nb} e={last} changed={!isCurrentSetup(last, nb)} />}

      {nextStep !== -1 && (
        <ol className="steps" aria-label="Getting started">
          {steps.map((st, i) => (
            <li key={st.text} className={st.done ? "done" : i === nextStep ? "next" : ""}>
              <button type="button" onClick={st.act}>
                <span className="num" aria-hidden="true">{st.done ? "✓" : i + 1}</span>
                <span>{st.text}{i === nextStep && <span className="sr-only"> (next step)</span>}</span>
              </button>
            </li>
          ))}
        </ol>
      )}

      {/* the questions are for before the first run: once the idea has been tested they are answered or no longer matter, and
          "Question 1 of 3" beside a finished experiment reads as unfinished (DA-011) */}
      {gaps && experiments.length === 0 && (
        <GapsCard s={s} gaps={gaps} hasInstrument={!!inst || !!group} currency={currency}
          onStrategy={setStrategy}
          onInstrument={(i) => patch({ instrument: i, instrumentId: i.id, strategy: { ...s, risk: riskForCurrency(s.risk, i.currency) } }, true)}
          onPickMarket={() => nav(`/n/${nb.id}/market`)} onDone={() => { setGaps(null); patch({ gaps: null }, true); }}
          onAnswered={(answered) => saveGaps({ ...gaps, answered })} />
      )}
      {(!gaps || experiments.length > 0) && s.entry.length > 0 && !s.exit.length && !(s.shortExit ?? []).length && (
        <Notice tone="warn" role="status">No {s.side === "short" ? "buy-back" : "sell"} rule is set: {(() => {
          // what closes a trade without a sell rule: the stop, the target, the trailing stop, a time limit, the day's square-off
          const ways = [s.risk.sl > 0 && "stop loss", s.risk.tgt > 0 && "target", (s.risk.trail ?? 0) > 0 && "trailing stop", (s.risk.maxBars ?? 0) > 0 && "time limit",
            s.tf !== "1d" && s.session?.squareoff && `${s.session.squareoff} square-off`].filter(Boolean);
          return ways.length ? `a trade closes only at the ${ways.join(" or the ")}, or at the end of the test.` : "a trade stays open until the end of the test.";
        })()} Add one under The rules.</Notice>
      )}

      <RulesCard s={s} currency={currency} defaultStop={stopIsDefault(s, gaps)} noStop={experiments.length > 0 && s.entry.length > 0 && stopUnset(s, gaps)}
        onChange={(n) => { setStrategy(n); const kept = stopChosen(s, n, gaps); if (kept) saveGaps(kept); }}
        onRebuilt={(g) => saveGaps(rebuiltGaps(gaps, gaps ? { ...g, instName: gaps.instName, instMarket: gaps.instMarket, usedAI: gaps.usedAI, fallback: gaps.fallback } : g))} />


      <KeptBox id="exp-h" name="Test it again" title={experiments.length ? "Test it again" : "Test it"} tools={!isUpload && <div className="nb-period">
        <ChipBar label="Test period" wrap value={periodValue} onChange={setDays}
          options={periodChips}
          custom={{ storageKey: `stratlab.chips.period.${me?.id ?? "anon"}`, units: SPAN_UNITS, defaultUnit: "months", validate: spanCheck(maxDays, 5), dates: { min: earliest, max: today, minDays: 20 } }} />
        <Info label="About the test period">{HELP.period} Add your own with + Custom: any whole number of days, weeks, months or years up to the {maxDays.toLocaleString("en-IN")} days stored for {TF_NAME[s.tf].toLowerCase()} candles here, or two dates to test between.</Info>
      </div>}>
        <form className="nb-run" aria-label="Run a test" onSubmit={(e) => { e.preventDefault(); void run(); }}>
          <input className="k-input" aria-label="What is different this time? (optional)" maxLength={120} value={label} placeholder={nextV === 1 ? "Name this test. For example, first try" : "What is different this time?"} onChange={(e) => setLabel(e.target.value)} />
          {/* nothing chosen to test on: the button waits for a choice, as the note under it says (DP1-012) */}
          <button type="submit" className="btn" disabled={running || outOfRuns || (!inst && !group)} title={outOfRuns ? "This month's backtests are used up on your plan" : !inst && !group ? "Choose what to test it on first" : undefined}>{running ? `Running 4 honesty checks…${elapsed >= 3 ? ` ${runTime(elapsed)}` : ""}` : `Run test ${nextV}`}</button>
        </form>
        {!inst && !group && (
          <div data-testid="run-needs-market">
            {/* the link follows the sentence: at the far end of a wide row it sat 260px from the words it acts on (ui-lint R20,
                first measured on a notebook still asking "Which stock or index?", 57.1) */}
            <Notice tone="warn" role="status">Choose what to test it on before you run it: the rules need a market and an instrument, or a group.{" "}
              <Link className="btn sm" to={`/n/${nb.id}/market`}>Choose market</Link></Notice>
          </div>
        )}
        {/* the one lock wording (DP2-022, DP1-018): the plan note, with the price and its button, not an emoji and a bare link */}
        {planBlock && <div data-testid="run-plan-block"><PlanNote>{planBlock}</PlanNote></div>}
        {outOfRuns && me?.usage.backtests_limit != null
          ? <PlanNote>You've used all {me.usage.backtests_limit} backtests this month (limit reached). The count starts again on {resetDay}.{moreRuns}</PlanNote>
          : <p className="k-note">
            {me?.usage.backtests_limit != null ? `${Math.max(0, me.usage.backtests_limit - me.usage.backtests_used)} of ${me.usage.backtests_limit} backtests left this month. ` : ""}
            {runCopy(group?.members.length ?? 0, running, elapsed)}
            {/* the shortcut is offered only while it can run something (DP1-009) */}
            {!outOfRuns && (inst || group) && <span className="kbd-hint"> Or press <kbd>{navigator.platform.includes("Mac") ? "⌘" : "Ctrl"}</kbd>+<kbd>Enter</kbd>.</span>}{" "}
            <Info label="What happens when I run a test?">{HELP.runExperiment}</Info>
          </p>}
      </KeptBox>

      <TradeBoxes page="notebook" label="More of this notebook" min={230} rows={[
        { id: "tests", icon: "list", tint: "blue", name: "Every test", count: experiments.length || null, what: experiments.length > 1 ? "Open one, or compare two" : experiments.length ? "One so far" : "None yet", testId: "every-test", body: () => (
          <div className="k-stack">
            <div className="k-row"><span className="k-note">Each run is kept as it was <Info label="About tests">{HELP.experiments}</Info></span>{nb.experiments.length >= 2 && <Link className="btn outline sm" to={`/n/${nb.id}/compare`}>Compare two tests</Link>}</div>
            {experiments.length === 0
              ? <EmptyState title="No tests yet">Your first run shows whether the idea holds up.</EmptyState>
              : <DataTable stack tap label="Tests" columns={cols} rows={experiments} rowKey={(e) => String(e.v)} />}
          </div>) },
        { id: "lab-notes", icon: "news", tint: "gold", name: "Lab notes", what: nb.notes?.trim() ? <span className="nb-cut">{nb.notes.trim()}</span> : "Write what you learn", testId: "lab-notes", body: () => (
          <div className="k-stack">
            <div className="k-row"><label className="k-lbl" htmlFor="notes">Your notes on this idea</label><Info label="About lab notes">{HELP.labNotes}</Info></div>
            <textarea id="notes" className="lab-note" value={nb.notes ?? ""} maxLength={4000} placeholder="What did you notice? What do you want to try next?" onChange={(e) => patch({ notes: e.target.value })} />
          </div>) },
        { id: "about", icon: "sliders", tint: "grey", name: "Name and question", what: nb.question ? <span className="nb-cut" title={s.text && s.text.trim() !== nb.question ? s.text.trim() : undefined} data-testid="nb-question">{nb.question}</span> : "And what it is tested on", testId: "nb-about", body: () => (
          <div className="k-stack">
            <FormGrid label="Notebook name and question">
              <Field label="Notebook name" info={HELP.notebook} wide maxLength={80} value={nb.name} onChange={(e) => patch({ name: e.target.value })}
                onBlur={(e) => { if (!e.target.value.trim()) patch({ name: "Untitled notebook" }, true); }} />
              <Field label="The question this notebook tests" wide>{(fid) => (
                <AutoGrow id={fid} className="k-textarea nb-q" aria-label="The question this notebook tests" value={nb.question ?? ""} maxLength={300}
                  placeholder="The question you want answered, e.g. Does buying NIFTY on RSI dips beat just holding it?" onChange={(e) => patch({ question: e.target.value })} />
              )}</Field>
            </FormGrid>
            <Link to={`/n/${nb.id}/market`} className={`market-btn${inst || group ? "" : " empty"}`}>
              <span className="k-eyebrow">{inst || group ? "Testing on" : "Not chosen yet"}</span>
              <span className="market-btn-main">
                {group ? <>{group.name}<span className="muted"> · {group.members.length} {group.market === "CRYPTO" ? "coins" : "stocks"}, up to {group.maxOpen} at once · {market?.name ?? group.market} · {TF_NAME[s.tf]} candles</span>{group.maxOpen < group.members.length && <span className="muted k-small"> · when more signal at once than there are free slots, the members listed first take them</span>}
                  {/* the plan's cap on a group, said before a run is refused for it (R44-003) */}
                  {me?.plan_info.group_size != null && group.members.length > me.plan_info.group_size && <span className="k-small" data-testid="group-over-cap"> · Your {me.plan_info.name} plan tests up to {me.plan_info.group_size} instruments in a group: pick fewer, or {group.members.length <= LIMITS.basic.group_size ? `Basic tests up to ${LIMITS.basic.group_size}` : `Pro tests up to ${LIMITS.pro.group_size}`}</span>}</>
                  : inst ? <>{inst.symbol}<span className="muted">{marketName(inst, markets) ? ` · ${marketName(inst, markets)}` : ""}{currency ? ` · ${currency}` : ""} · {TF_NAME[s.tf]} candles</span></>
                  : "Pick a market and instrument"}
              </span>
              <span className="market-btn-cta">{inst || group ? "Change" : "Choose"}<span aria-hidden="true"> →</span></span>
            </Link>
          </div>) },
        !!sipTestLink(inst, group) && { id: "sip", icon: "calendar", tint: "green", name: "Test as a SIP", what: "Buy a bit every month", testId: "nb-sip", body: () => (
          <div className="k-stack"><p className="k-small">Put the same amount into {inst!.symbol} every month instead of waiting for a signal, over real past prices, and see what it came to.</p>
            <div className="k-row"><Link className="btn outline sm" to={sipTestLink(inst, group)!}>Test as a SIP</Link></div></div>) },
      ]} />

      {paperAsk && inst && (
        <ConfirmDialog title={`Paper trade on ${inst.symbol}?`} confirmLabel="Start paper trading" danger={false} onConfirm={() => void startSingle()} onClose={() => setPaperAsk(false)}>
          {/* three short lines, not four paragraphs of small print (LIVE1A-014): fake money, fills and costs, stopping */}
          <ul className="k-list paper-ask" data-testid="paper-ask">
            {/* a backtest's open position is not carried in (LIVE10B-014) */}
            <li>The rules of "{nb.name}" on {TF_NAME[s.tf]} candles, live, with {money(s.risk.capital, currency)} of fake money. Nothing real is ever placed. It starts with no position: the first trade comes at the next signal.</li>
            {/* how fills and fees really work, not "at live prices" (DB-021) */}
            <li data-testid="paper-fills">{fillsLine(s.risk, markets.find((m) => m.id === inst.market)?.costs, money(s.risk.brokerage, currency, 2))}</li>
            {/* Free's session is a trial of 5 market days: said here, not "It runs until you stop it" (DP1-013) */}
            <li>{me?.plan === "free" && trialStartLine(me.trial) ? <span data-testid="paper-trial">{trialStartLine(me.trial)}</span>
              : "It runs until you stop it and counts as one of your plan's paper sessions."}{" "}{STOP_IS_FINAL} A message for each paper trade is {me?.alerts.enabled ? "on" : "off"} in Settings (Notifications).</li>
          </ul>
        </ConfirmDialog>
      )}
      {groupStart && group && (
        <Modal title="Paper trade this group" onClose={() => setGroupStart(false)}>
          <div className="k-stack">
            <p className="k-small k-muted">{group.name}: {group.members.length} instruments, up to {group.maxOpen} open at once, on {TF_NAME[s.tf]} candles, with fake money.</p>
            <p className="k-note">{STOP_IS_FINAL}</p>
            {group.market === "IN" && (
              <div className="k-stack k-tight">
                <CheckField label={<><b>Faster entries</b>{!fastOk && " (Pro)"}</>} checked={fast.ticks} disabled={!fastOk && !fast.ticks} onChange={(on) => setFast({ ...fast, ticks: on })} />
                <span className="k-note">Check the entry rules on the live price every 15 seconds, and enter as soon as they hold, instead of waiting for the candle to close. Exits still wait for the close. A backtest can't see inside a candle, so paper results will differ from it.</span>
              </div>
            )}
            <FormGrid label="Group limits">
              {group.market === "IN" && (
                <Field label={`Skip if the spread is over${fastOk ? "" : " (Pro)"}`} unit="% of price" disabled={!fastOk && !fast.maxSpreadPct} info="The spread is the gap between the best bid and ask. With a spread limit set, an entry is skipped when the order book is too thin or unknown; the session counts how many were skipped." type="number" min={0} max={5} step={0.05}
                  value={fast.maxSpreadPct || ""} placeholder="Off" onChange={(e) => setFast({ ...fast, maxSpreadPct: Math.max(0, Math.min(5, +e.target.value || 0)) })} />
              )}
              <Field label="Skip anything cheaper than" unit={currencySymbol(currency) || undefined} type="number" min={0} step={1} value={fast.minPrice || ""} placeholder="Off"
                onChange={(e) => setFast({ ...fast, minPrice: Math.max(0, +e.target.value || 0) })} />
            </FormGrid>
            {group.market === "IN" && !fastOk && <Notice action={plansAction}>Faster entries and the spread limit are on the Pro plan.</Notice>}
            <div className="k-row">
              <button type="button" className="btn" onClick={() => { setGroupStart(false); startGroup(); }}>Start paper trading</button>
              <button type="button" className="btn quiet" onClick={() => setGroupStart(false)}>Cancel</button>
            </div>
          </div>
        </Modal>
      )}

      {rewrite && (
        <Modal title="Describe the idea again" onClose={() => setRewrite(false)}>
          <p className="k-small k-muted">This replaces the rules in this notebook. Your tests stay as they are.</p>
          <IdeaComposer busyLabel="Replace the rules" autoFocus byHand={false} market={group?.market ?? inst?.market} symbol={inst?.symbol ?? null} onBuilt={async (b) => {
            // the rules are replaced; the capital, costs, sizing and risk per trade stay unless the new words give them
            const picked = b.instrument && !inst ? b.instrument : null;
            const kept = rebuiltRisk(s.risk, b.strategy.risk, b.gaps.mentioned);
            const risk = picked ? riskForCurrency(kept, picked.currency) : kept;
            // the strategy keeps its own name: given the notebook's typed one, it would read as a name the notebook was given
            patch({ strategy: { ...b.strategy, name: s.name, risk }, ...(picked ? { instrument: picked, instrumentId: picked.id } : {}) }, true);
            saveGaps(b.gaps);
            setRewrite(false);
          }} />
        </Modal>
      )}

      {removing && (
        <ConfirmDialog title={`Delete the notebook "${nb.name}"?`} confirmLabel="Delete notebook" onConfirm={del} onClose={() => setRemoving(false)}>
          This removes the notebook and all its tests. It can't be undone.
          {/* a paper session has its own page and isn't the notebook's to stop (RC6-014) */}
          {live && <> Its paper session is running and stays running: stop it on the <Link className="link" to="/paper">Paper trading</Link> page.</>}
        </ConfirmDialog>
      )}
    </div>
  );
}
