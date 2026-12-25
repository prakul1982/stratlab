import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../lib/api";
import { useApp } from "../lib/app";
import { COPY_ANY_PLAN, copyNeeds } from "../lib/rules";
import { LIMITS } from "../lib/plans";
import { GROUP_HOLD_SAID, VS_HOLD_SAID } from "../lib/termMeanings";
import { LibraryTable, libMeta, marketChoices, strategyName, trails, VERDICTS, type LibEntry, CHECKS_NOT_HOLD } from "../components/LibraryBits";
import { Search } from "../components/Icons";
import { LibraryPicture } from "../components/LibraryPicture";
import { Card, ConfirmDialog, EmptyState, ErrorState, PageHeader, Select, Skeleton } from "../components/kit";
import { FilterBar, Pick } from "../components/viz";
import { TF_NAME } from "../lib/format";
import { LIB_HOLD, LIB_SIDE, sift } from "../lib/libraryPicture";
import { useViewState } from "../lib/viewState";
import { LIBRARY_DATES } from "../lib/libraryText";
import "./trade/trade.css";

const LIB_VIEW = { market: "", verdict: "", whose: "official", hold: "", side: "", tf: "", sort: "hold" };
const LIB_ALLOWED = { verdict: VERDICTS.map(([v]) => v), whose: ["official", "users"], hold: LIB_HOLD.map(([v]) => v), side: LIB_SIDE.map(([v]) => v), sort: ["hold", "best", "new", "copied"] } as const;
const SORTS = [{ value: "hold", label: "Most points vs buy and hold" }, { value: "best", label: "Most checks passed" }, { value: "new", label: "Newest" }, { value: "copied", label: "Most copied" }];

/* /library: rules people published with the verdict they earned, luck included. Copy any of them and re-test it
 * yourself. Built from the kit (components/kit). */
export function LibraryPage() {
  const { fail, notify, refreshNotebooks, me, allIndicators } = useApp();
  // what a copy would need that the plan lacks, said on the card before the copy (DP1-008)
  const needs = (e: LibEntry) => me ? copyNeeds(e.strategy, e.group?.members?.length ?? 0,
    { allIndicators, groupCap: me.plan_info.group_size, basicCap: LIMITS.basic.group_size, proCap: LIMITS.pro.group_size }) : null;
  const nav = useNavigate();
  const [rows, setRows] = useState<LibEntry[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [total, setTotal] = useState(0);
  // how many strategies each market has, so the market filter offers only those that have some (MO-5b)
  const [counts, setCounts] = useState<Record<string, number> | undefined>(undefined);
  const [q, setQ] = useState(() => new URLSearchParams(location.search).get("q") ?? "");
  // every filter in one row over the picture (Release 241), kept in the address and on this device. Furthest ahead of buy and hold first by default: by checks
  // alone, a strategy 108.5 points behind it led the list (DA-037). Whose: StratLab's own first, so the list isn't empty while few people have published, or only
  // those people published ("Everyone's", owner R15: "in everyone don't show stratlab ones"); no "All" (owner, 7 Nov: "remove the all option")
  const { view, set, reset, changed } = useViewState("library", LIB_VIEW, LIB_ALLOWED);
  const { market, verdict, sort } = view, whose = view.whose as "users" | "official";
  const [busy, setBusy] = useState<string | null>(null);
  const [reasons, setReasons] = useState<Record<string, string>>({});
  const [reporting, setReporting] = useState<{ id: string; reason: string } | null>(null);
  const [taking, setTaking] = useState<LibEntry | null>(null);
  const [again, setAgain] = useState(0);

  useEffect(() => {
    let live = true;       // a slower answer for an earlier search must not replace the one for the search now on screen
    const t = window.setTimeout(() => {
      const p = new URLSearchParams({ q, market, verdict, sort, whose });
      setFailed(false);
      api<{ entries: LibEntry[]; total: number; reasons?: Record<string, string>; markets?: Record<string, number> }>(`/library?${p}`)
        .then((r) => { if (!live) return; setRows(r.entries); setTotal(r.total); setCounts(r.markets); if (r.reasons) setReasons(r.reasons); }).catch((e) => { if (!live) return; setRows([]); setFailed(true); fail(e); });
    }, 200);
    return () => { live = false; window.clearTimeout(t); };
  }, [q, market, verdict, sort, whose, fail, again]);

  const copy = async (e: LibEntry) => {
    setBusy(e.id);
    try {
      const nb = await api<{ id: string }>(`/library/${e.id}/copy`, { method: "POST" });
      await refreshNotebooks();
      notify("Copied into a new notebook. Run an experiment to test it yourself.");
      nav(`/n/${nb.id}`);
    } catch (x) { fail(x); } finally { setBusy(null); }
  };
  const takeDown = async () => {
    const e = taking;
    if (!e) return;
    setTaking(null);
    try { await api(`/library/${e.id}`, { method: "DELETE" }); setRows((r) => r?.filter((x) => x.id !== e.id) ?? r); notify("Taken down."); } catch (x) { fail(x); }
  };
  const sendReport = async () => {
    if (!reporting) return;
    setBusy(reporting.id);
    try {
      const r = await api<{ hidden: boolean }>(`/library/${reporting.id}/report`, { method: "POST", body: { reason: reporting.reason } });
      const id = reporting.id;
      setRows((rs) => r.hidden ? rs?.filter((x) => x.id !== id) ?? rs : rs?.map((x) => x.id === id ? { ...x, reported: true } : x) ?? rs);
      setReporting(null);
      notify(r.hidden ? "Thanks. It's hidden while the site owner takes a look." : "Thanks. The site owner will take a look.");
    } catch (x) { fail(x); } finally { setBusy(null); }
  };
  const choices = marketChoices(counts, rows ?? [], market);
  const filtered = !!(q || market || verdict || view.hold || view.side || view.tf);
  // the intro says whose rules are listed: StratLab's own, or what people published (never promising other people's rules on
  // StratLab's own list, R5O-014)
  const ours = whose === "official";

  const listed = useMemo(() => sift(rows ?? [], view), [rows, view]);
  const tfs = [...new Set((rows ?? []).map((e) => e.tf))].sort((a, b) => Object.keys(TF_NAME).indexOf(a) - Object.keys(TF_NAME).indexOf(b));
  const picks = (o: [string, string][]) => o.map(([value, label]) => ({ value, label }));
  return (
    <div className="k-page">
      <PageHeader eyebrow="Trade · Strategies" title="Strategy library"
        lede={ours ? "Rules StratLab tested itself, each with the result of its checks and its return beside buying and holding. Publish your own from a verdict, and copy any rule to test it yourself: a result here describes the past, not what comes next." : "Rules people using StratLab published from their own experiments, each with the result of its checks and its return beside buying and holding. Copy one and test it yourself: a result here describes the past, not what comes next."}
        info="Rules published from experiments, each with the result its checks gave: the ones that failed are shown as plainly as the ones that passed. Copy any of them into a notebook of your own and re-test it on your market and dates. Publish yours from a verdict: Share verdict → Publish to the library." infoLabel="About the library" />
      <FilterBar label="Find a strategy" changed={changed + (q ? 1 : 0)} onReset={() => { setQ(""); reset(); }}
        count={rows && !failed ? `${listed.length === total ? total : `${listed.length} of ${total}`} strateg${total === 1 ? "y" : "ies"}` : undefined}>
        <label className="k-search lib-search"><Search size={18} /><input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search: RSI, BANKNIFTY, breakout" aria-label="Search the library" /></label>
        {/* only the markets that have strategies, each with how many (MO-5b) */}
        <Pick label="Market" value={market} fallback="" onChange={(v) => set({ market: v })} options={choices} />
        <Pick label="Result" value={verdict} fallback="" onChange={(v) => set({ verdict: v })} options={picks(VERDICTS)} />
        <Pick label="Whose" value={whose} fallback="official" onChange={(v) => set({ whose: v })} options={[{ value: "official", label: "StratLab's own" }, { value: "users", label: "Everyone's" }]} />
        <Pick label="Against holding" value={view.hold} fallback="" onChange={(v) => set({ hold: v })} options={picks(LIB_HOLD)} />
        <Pick label="Trades" value={view.side} fallback="" onChange={(v) => set({ side: v })} options={picks(LIB_SIDE)} />
        <Pick label="Candles" value={view.tf} fallback="" onChange={(v) => set({ tf: v })} options={[{ value: "", label: "Any" }, ...[...new Set([...tfs, ...(view.tf ? [view.tf] : [])])].map((t) => ({ value: t, label: TF_NAME[t] ?? t }))]} />
        <Pick label="Sort by" value={sort} fallback="hold" onChange={(v) => set({ sort: v })} options={SORTS} />
      </FilterBar>
      {rows === null ? <Card><Skeleton label="Opening the library" page /></Card>
        : failed ? <ErrorState title="The library couldn't be opened" action={{ label: "Try again", onClick: () => setAgain((x) => x + 1) }}>Your connection or ours dropped for a moment. Nothing was lost.</ErrorState>
        : listed.length === 0 ? (
          <EmptyState title={filtered ? "Nothing matches that yet." : ours ? "The library is empty so far." : "Nobody has published a strategy yet."}>
            Be the first: run an experiment, then on its verdict choose Share verdict → Publish to the library.
          </EmptyState>
        ) : (
          <>
            <LibraryPicture rows={listed} own={ours} />
            {/* said once for the list, not on every card (DA-037), and why a copy's figures can differ from its card (DA-038) */}
            <p className="k-note" data-testid="lib-list-notes">
              {listed.some(trails) && <>{CHECKS_NOT_HOLD} </>}{LIBRARY_DATES}{listed.some((e) => needs(e)) && <> {COPY_ANY_PLAN}</>} {VS_HOLD_SAID}{listed.some((e) => e.group) && <> {GROUP_HOLD_SAID}</>}
            </p>
            {/* one table on every screen (TABLES EVERYWHERE, owner 4 Nov): the figures in sortable columns, the rules under each row */}
            <LibraryTable key={`${q}|${Object.values(view).join("|")}`} rows={listed}
              actions={(e) => (
                <div className="k-row lib-buttons">
                  <button type="button" className="btn sm" disabled={busy === e.id} onClick={() => copy(e)} aria-label={`Copy and re-test ${strategyName(e)}, ${libMeta(e)}`}>{busy === e.id ? "Copying…" : "Copy"}</button>
                </div>)}
              extra={(e) => (
                <>
                  {e.mine && e.hidden && <p className="k-small k-down">Hidden from others after reports. The site owner will review it; editing and publishing again won't bring it back sooner.</p>}
                  {needs(e) && <span className="k-note" data-testid="lib-needs">{needs(e)}</span>}
                  {reporting?.id === e.id ? (
                    <div className="k-row">
                      <Select label="Why are you reporting this?" small value={reporting.reason} onChange={(v) => setReporting({ id: e.id, reason: v })} options={Object.entries(reasons).map(([k, n]) => ({ value: k, label: n }))} />
                      <button type="button" className="btn sm" disabled={busy === e.id} onClick={sendReport}>{busy === e.id ? "Sending…" : "Send report"}</button>
                      <button type="button" className="btn quiet sm" onClick={() => setReporting(null)}>Cancel</button>
                    </div>
                  ) : (
                    <div className="k-row">
                      {e.mine && <button type="button" className="btn quiet sm danger" onClick={() => setTaking(e)}>Take down</button>}
                      {!e.mine && (e.reported
                        ? <span className="k-note">Reported</span>
                        : <button type="button" className="btn quiet sm" onClick={() => setReporting({ id: e.id, reason: "spam" })}>Report</button>)}
                    </div>
                  )}
                </>)} />
          </>
        )}
      <p className="k-note">Published by StratLab and its users for research and paper trading. Past results don't predict future returns, and nothing here is investment advice.</p>
      {taking && (
        <ConfirmDialog title={`Take "${taking.name}" out of the library?`} confirmLabel="Take it down" onConfirm={takeDown} onClose={() => setTaking(null)}>
          Copies people already made stay theirs.
        </ConfirmDialog>
      )}
    </div>
  );
}
