import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../lib/api";
import { useApp } from "../lib/app";
import { COPY_ANY_PLAN, copyNeeds } from "../lib/rules";
import { LIMITS } from "../lib/plans";
import { GROUP_HOLD_SAID, VS_HOLD_SAID } from "../lib/termMeanings";
import { LibraryTable, libMeta, marketChoices, shownStats, strategyName, trails, VERDICTS, type LibEntry, CHECKS_NOT_HOLD } from "../components/LibraryBits";
import { LibraryFigures, LibraryPicture } from "../components/LibraryPicture";
import { Card, ConfirmDialog, CsvButton, EmptyState, ErrorState, Seg, Select, Skeleton, type Column } from "../components/kit";
import { CalmHead, FilterBar, filterChips, FindBox, holdsOf, Pick } from "../components/viz";
import { TF_NAME } from "../lib/format";
import { LIB_FALL, LIB_HOLD, LIB_MADE, LIB_SIDE, LIB_YEARS, libFacts, madeTrades, sift, worstFall, yearsTested } from "../lib/libraryPicture";
import { TYPED, useViewState } from "../lib/viewState";
import { LIBRARY_DATES } from "../lib/libraryText";
import "./trade/trade.css";

const LIB_VIEW = { market: "", verdict: "", whose: "official", hold: "", side: "", tf: "", fall: "", made: "", years: "", show: "picture", sort: "hold" };
const LIB_ALLOWED = { verdict: VERDICTS.map(([v]) => v), whose: ["official", "users"], hold: [...LIB_HOLD.map(([v]) => v), TYPED], fall: [...LIB_FALL.map(([v]) => v), TYPED], made: [...LIB_MADE.map(([v]) => v), TYPED], years: [...LIB_YEARS.map(([v]) => v), TYPED], show: ["picture", "list"], side: LIB_SIDE.map(([v]) => v), sort: ["hold", "best", "new", "copied"] } as const;
const SORTS = [{ value: "hold", label: "Most points vs buy and hold" }, { value: "best", label: "Most checks passed" }, { value: "new", label: "Newest" }, { value: "copied", label: "Most copied" }];
const WHOSE = [{ value: "official", label: "StratLab's own" }, { value: "users", label: "Everyone's" }];
const SHOW = [{ value: "picture", label: "Picture" }, { value: "list", label: "List" }];
/** what "Clear" puts back: the filters, not the order or whether the rules are drawn or listed */
const LIB_FILTERS: (keyof typeof LIB_VIEW)[] = ["market", "verdict", "whose", "hold", "side", "tf", "fall", "made", "years"];
const fig = (v: (e: LibEntry) => number | null | undefined) => (e: LibEntry) => { const x = v(e); return x == null ? "" : Math.round(x * 100) / 100; };
/** the list as a file: every figure its rows and their details show */
const LIB_CSV: Column<LibEntry>[] = [
  { key: "name", header: "Strategy", cell: () => null, csv: strategyName }, { key: "by", header: "By", cell: () => null, csv: (e) => e.author }, { key: "market", header: "Market", cell: () => null, csv: libMeta },
  { key: "side", header: "Direction", cell: () => null, csv: (e) => LIB_SIDE.find(([v]) => v === (e.side || "long"))?.[1] ?? e.side },
  { key: "from", header: "Tested from", cell: () => null, csv: (e) => e.range?.from?.slice(0, 10) ?? "" }, { key: "to", header: "Tested to", cell: () => null, csv: (e) => e.range?.to?.slice(0, 10) ?? "" },
  { key: "ret", header: "After costs, %", cell: () => null, csv: fig((e) => shownStats(e).ret) }, { key: "bh", header: "Buy and hold, %", cell: () => null, csv: fig((e) => e.stats.buy_hold) },
  { key: "gap", header: "Against buy and hold, points", cell: () => null, csv: fig((e) => e.vs_hold?.gap) }, { key: "mdd", header: "Worst fall, %", cell: () => null, csv: fig((e) => shownStats(e).mdd) },
  { key: "hmdd", header: "Buy and hold's worst fall, %", cell: () => null, csv: fig((e) => e.stats.hold_mdd) }, { key: "unseen", header: "Unseen period, %", cell: () => null, csv: fig((e) => shownStats(e).unseen) },
  { key: "trades", header: "Trades", cell: () => null, csv: fig(madeTrades) }, { key: "checks", header: "Checks", cell: () => null, csv: (e) => e.verdict.label ?? e.verdict.headline }, { key: "copies", header: "Copied", cell: () => null, csv: (e) => e.copies },
];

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
  const { view, set, reset } = useViewState("library", LIB_VIEW, LIB_ALLOWED);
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
      notify("Copied into a new notebook. Run a test to see it for yourself.");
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
  const filtered = !!(q || market || verdict || view.hold || view.side || view.tf || view.fall || view.made || view.years);
  // the intro says whose rules are listed: StratLab's own, or what people published (never promising other people's rules on
  // StratLab's own list, R5O-014)
  const ours = whose === "official";

  const listed = useMemo(() => sift(rows ?? [], view), [rows, view]);
  const tfs = [...new Set((rows ?? []).map((e) => e.tf))].sort((a, b) => Object.keys(TF_NAME).indexOf(a) - Object.keys(TF_NAME).indexOf(b));
  const picks = (o: [string, string][]) => o.map(([value, label]) => ({ value, label }));
  const candles = [{ value: "", label: "Any" }, ...[...new Set([...tfs, ...(view.tf ? [view.tf] : [])])].map((t) => ({ value: t, label: TF_NAME[t] ?? t }))], all = rows ?? [], list = view.show === "list";
  const chips = filterChips([
    { label: "Search", value: q, onRemove: () => setQ("") },
    { label: "Market", value: market, options: choices, onRemove: () => set({ market: "" }) },
    { label: "Result", value: verdict, options: picks(VERDICTS), onRemove: () => set({ verdict: "" }) },
    { label: "Whose", value: whose, fallback: "official", options: WHOSE, onRemove: () => set({ whose: "official" }) },
    { label: "Against holding", value: view.hold, options: picks(LIB_HOLD), unit: "points", onRemove: () => set({ hold: "" }) },
    { label: "Direction", value: view.side, options: picks(LIB_SIDE), onRemove: () => set({ side: "" }) },
    { label: "Candles", value: view.tf, options: candles, onRemove: () => set({ tf: "" }) },
    { label: "Worst fall", value: view.fall, options: picks(LIB_FALL), unit: "%", onRemove: () => set({ fall: "" }) },
    { label: "Trades made", value: view.made, options: picks(LIB_MADE), unit: "trades", onRemove: () => set({ made: "" }) },
    { label: "Tested over", value: view.years, options: picks(LIB_YEARS), unit: "years", onRemove: () => set({ years: "" }) },
  ]);
  const f = useMemo(() => libFacts(listed), [listed]);
  const never = f.n > f.compared ? `, and ${f.n - f.compared} never traded` : "";
  const beat = !rows || failed || !listed.length ? undefined : `${!f.compared ? "No results to compare yet." : f.ahead ? `${f.ahead} of ${f.n} beat simply holding${never}.` : f.compared === 1 ? "This rule didn't beat simply holding." : `None of the ${f.n} beat simply holding${never}.`} Copy any of them and change it.`;
  // what a copy needs stands under its button, before the press (31 Dec 2026: at the end of the row's details, a Free account copied the rule and only then read it)
  const copyIt = (e: LibEntry, long?: boolean) => <><button type="button" className={long ? "btn sm" : "btn quiet sm"} disabled={busy === e.id} onClick={() => copy(e)} aria-label={`Copy and re-test ${strategyName(e)}, ${libMeta(e)}`}>{busy === e.id ? "Copying…" : long ? "Copy and change it" : "Copy"}</button>{needs(e) && <span className="k-note lib-needs" data-testid="lib-needs">{long ? needs(e) : needs(e)!.split(":")[0]}</span>}</>;
  /** its plan note, and the report form or Take down: at the end of a row's details, in the picture and in the list */
  const extra = (e: LibEntry) => (
    <>
      {e.mine && e.hidden && <p className="k-small k-down">Hidden from others after reports. The site owner will review it; editing and publishing again won't bring it back sooner.</p>}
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
    </>);
  const intro = ours ? "Rules StratLab tested itself, each with the result of its checks and its return beside buying and holding. Publish your own from a verdict, and copy any rule to test it yourself: a result here describes the past, not what comes next." : "Rules people using StratLab published from their own tests, each with the result of its checks and its return beside buying and holding. Copy one and test it yourself: a result here describes the past, not what comes next.";
  return (
    <div className="k-page">
      <CalmHead eyebrow="Trade · Strategies" title={ours ? "Well-known rules, honestly tested" : "Rules people have published"} label="Strategy library" lede={beat} infoLabel="About the library"
        info={<><p>{intro}</p><p>The rules whose checks failed are shown as plainly as the ones that passed. Publish yours from a verdict: Share verdict → Publish to the library.</p>
          {/* said once for the list, not on every card (DA-037), and why a copy's figures can differ from its card (DA-038) */}
          <p data-testid="lib-list-notes">
            {listed.some(trails) && <>{CHECKS_NOT_HOLD} </>}{LIBRARY_DATES}{listed.some((e) => needs(e)) && <> {COPY_ANY_PLAN}</>} {VS_HOLD_SAID}{listed.some((e) => e.group) && <> {GROUP_HOLD_SAID}</>}
          </p></>} />
      <FilterBar label="Find a strategy" chips={chips} onReset={() => { setQ(""); reset(LIB_FILTERS); }}
        moreSet={[view.hold, view.side, view.tf, view.fall, view.made, view.years].filter(Boolean).length}
        more={[
          { name: "The rule", children: <>
            <Pick label="Direction" value={view.side} fallback="" onChange={(v) => set({ side: v })} options={picks(LIB_SIDE)} />
            <Pick label="Candles" value={view.tf} fallback="" onChange={(v) => set({ tf: v })} options={candles} /></> },
          { name: "Its test", children: <>
            <Pick label="Against holding" value={view.hold} fallback="" onChange={(v) => set({ hold: v })} options={picks(LIB_HOLD)} custom={{ kind: "range", unit: "points", ...holdsOf(all.map((e) => e.vs_hold?.gap)) }} />
            <Pick label="Worst fall" value={view.fall} fallback="" onChange={(v) => set({ fall: v })} options={picks(LIB_FALL)} custom={{ kind: "range", unit: "%", ...holdsOf(all.map(worstFall)) }} />
            <Pick label="Trades made" value={view.made} fallback="" onChange={(v) => set({ made: v })} options={picks(LIB_MADE)} custom={{ kind: "range", unit: "trades", step: 1, ...holdsOf(all.map(madeTrades)) }} />
            <Pick label="Tested over" value={view.years} fallback="" onChange={(v) => set({ years: v })} options={picks(LIB_YEARS)} custom={{ kind: "range", unit: "years", ...holdsOf(all.map(yearsTested)) }} /></> },
        ]}>
        <FindBox label="Search the library" value={q} onChange={setQ} />
        {/* only the markets that have strategies, each with how many (MO-5b) */}
        <Pick label="Market" value={market} fallback="" onChange={(v) => set({ market: v })} options={choices} />
        <Pick label="Result" value={verdict} fallback="" onChange={(v) => set({ verdict: v })} options={picks([["", "Any"], ...VERDICTS.slice(1)])} />
        <Pick label="Whose" value={whose} fallback="official" onChange={(v) => set({ whose: v })} options={WHOSE} />
      </FilterBar>
      {rows === null ? <Card><Skeleton label="Opening the library" page /></Card>
        : failed ? <ErrorState title="The library couldn't be opened" action={{ label: "Try again", onClick: () => setAgain((x) => x + 1) }}>Your connection or ours dropped for a moment. Nothing was lost.</ErrorState>
        : listed.length === 0 ? (
          <EmptyState title={filtered ? "Nothing matches that yet." : ours ? "The library is empty so far." : "Nobody has published a strategy yet."}>
            Be the first: run a test, then on its verdict choose Share verdict → Publish to the library.
          </EmptyState>
        ) : (
          <>
            <LibraryFigures rows={listed} />
            <LibraryPicture rows={listed} extra={extra} actions={(e) => copyIt(e, true)}
              note={<span role="status">{listed.length === total ? total : `${listed.length} of ${total}`} rule{total === 1 ? "" : "s"}{sort === "hold" && listed.length > 1 ? ", best first" : ""}</span>} tools={<>
                <Pick label="Sort by" value={sort} fallback="hold" onChange={(v) => set({ sort: v })} options={SORTS} />
                <Seg label="Show the strategies as" value={view.show} options={SHOW} onChange={(show) => set({ show })} />
                <CsvButton name="strategy library" label="Strategies" columns={LIB_CSV} rows={listed} /></>}>
              {/* one table on every screen (TABLES EVERYWHERE, owner 4 Nov): the figures in sortable columns, the rules under each row */}
              {list ? <LibraryTable key={`${q}|${Object.values(view).join("|")}`} rows={listed} actions={(e) => <div className="k-row lib-buttons">{copyIt(e)}</div>} extra={extra} /> : null}
            </LibraryPicture>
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
