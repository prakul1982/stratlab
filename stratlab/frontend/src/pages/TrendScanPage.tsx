import { sectorName } from "../lib/sectorName";
import { useEffect, useMemo, useRef, useState } from "react";
import { TrendWords } from "../components/TrendWords";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { api } from "../lib/api";
import { useApp } from "../lib/app";
import { useMinute } from "../lib/clock";
import { eyebrowOf } from "../lib/eyebrow";
import { asOf, dateOnceIn, fmtDate, marketTz, pct, price } from "../lib/format";
import { marketState } from "../lib/marketHours";
import { usePersisted } from "../lib/persist";
import { REGION_NAME, closeLabel, screenCap, sessionClosed, useRegion, type Region } from "../lib/research";
import { mkRef } from "../lib/rules";
import { SCAN_LIST } from "../lib/scanList";
import { scanningText } from "../lib/scanText";
import { stageDaysText } from "../lib/stageDays";
import { STAGES_EXPLAINED } from "../lib/stageNote";
import { alertScans, bestMatch, COLOUR, countsOf, dotTone, filterRows, HELD, kindOf, matchAgo, orderRows, ORDER, OWN, saidOnce, SCAN_FILTERS, SCAN_PAGE, shortRule, SHOW, toldOf, withOwn, type GridOut, type GridRow, type ScanInfo } from "../lib/trendScan";
import type { Cond } from "../lib/types";
import { TYPED, useViewState } from "../lib/viewState";
import { buildIdea } from "../components/IdeaComposer";
import { Plus } from "../components/Icons";
import { RegionSwitch } from "../components/Research";
import { ConditionList } from "../components/Rules";
import { Badge, Card, ConfirmDialog, CsvButton, DataTable, Delta, EmptyState, ErrorState, Field, PlanNote, Select, Signed, Spark, usePhone, type Column } from "../components/kit";
import { BehindPart, CalmHead, ColumnPick, filterChips, FilterBar, FindBox, HowMade, Key, Pick, PictureWait, PopButton, RuleGrid, shownColumns, ViewControls, type GridCol } from "../components/viz";
import "./trendScan.css";
import { Figures } from "../components/invest/Figures";
import { TradeBoxes } from "../components/trade/TradeBoxes";
import { Box, FactBoxes, SlimRow, Tag, type Tint } from "../components/kit/blocks";
import { DEMERGER_LINE } from "../components/DemergerNote";

const RULE_TINT: Record<ReturnType<typeof kindOf>, Tint> = { up: "green", gold: "gold", down: "red", blue: "blue" };

/* /research/scan (Release 249, page 70): the eight ready-made chart rules down, a group's companies across, a dot where one meets the other. The answers come from the read
 * made after each close, so they are here at once; a group of up to 100 can have its charts read as they stand. A person's own rules run over the same groups and stand as
 * one more line. Under the picture: the alert for the watchlist, the figures, the companies and the rules. A match is a fact about the chart on a date, never advice. */

interface OwnOut { scan: string; name: string; rows: { symbol: string; name: string | null; currency: string | null; price: number; chg: number | null; as_of: string; days_ago: number; day: string; detail: string }[]; matches: number; checked: number;
  as_of: string | null; missing: string[]; problems: string[]; live?: boolean; basis?: "whole_session"; rules?: string[]; within?: number }
interface SetInfo { id: string; name: string; count: number; stored?: boolean; as_of?: string | null }
interface ScanSets { sets: SetInfo[]; alerts: boolean; alert_rules?: string[]; channels?: string[]; template: unknown; fresh_days: number; scans?: ScanInfo[]; /** the scans the person keeps for this market, each with an alert of its own to turn on */ own?: { id: string; name: string }[] }
interface SavedCustom { id: string; name: string; region: Region; rules: Cond[]; within: number }

const RULES = 5, WITHIN = 10;        // the most rules of one's own, and how many candles back they may have held
const firstRule = (): Cond[] => [{ l: mkRef("price"), op: "gt", r: mkRef("sma") }];
const STAGE_NAME: Record<number, string> = { 1: "Stage 1 · basing", 2: "Stage 2 · advancing", 3: "Stage 3 · topping", 4: "Stage 4 · declining" };
// what the Stage and the Supertrend say together: in the download, and in the list, where the two are said beside it
const SIGNAL: Record<string, ["ok" | "plain", string, string]> = { fresh: ["ok", "Fresh Stage 2 + Supertrend", "Fresh"], st_s2: ["ok", "In Stage 2 + Supertrend", "Already in it"], stage2: ["plain", "Stage 2, Supertrend down", "Stage 2 only"] };
const days = (n: number) => `${n} day${n === 1 ? "" : "s"}`, codeOf = (e: unknown) => (e as Error & { code?: string }).code ?? "";
const counts = (within: number) => (within === 1 ? "The latest close" : `Any of the last ${within} closes`);

/** "Scanning 50 stocks… 12 s": the scan reports no progress, so the count and the time spent so far; and, after a few seconds, why the day's first one takes longer (R86-005). */
function Scanning({ count }: { count?: number }) {
  const [sec, setSec] = useState(0);
  useEffect(() => { const t0 = Date.now(), id = setInterval(() => setSec(Math.floor((Date.now() - t0) / 1000)), 1000); return () => clearInterval(id); }, []);
  if (sec < 1) return null;
  return <p className="k-note" role="status" data-testid="scan-progress">{scanningText(count)} {sec} s.{sec >= 3 && <span data-testid="scan-first-slow"> The day's first scan of a list reads each stock's daily chart, so a long list can take 20 seconds or more. Scans after that take a second or two.</span>}</p>;
}

export function ScanPage() {
  const phone = usePhone(), nav = useNavigate(), [region, setRegion] = useRegion(), [params] = useSearchParams();
  const { fail, notify, refreshNotebooks, me, markets } = useApp();
  useMinute();
  // until the account is read, the page stands as it did the last time on this device, so nothing moves when the plan is known
  const [paid, setPaid] = usePersisted<boolean>("stratlab.scan.paid", true), known = me ? !!me.plan_info?.features?.scans : null, pro = known ?? paid;
  useEffect(() => { if (known != null) setPaid(known); }, [known, setPaid]);
  const { view: f, set, reset } = useViewState("scan", { ...SCAN_PAGE, set: "" }, { scan: ["", ...SCAN_LIST.map((s) => s.id), OWN], held: [...HELD.map((o) => o.value), TYPED], show: SHOW.map((o) => o.value), ord: ORDER.map((o) => o.value), col: COLOUR.map((o) => o.value) }, ["q", "scan"]);
  // the groups are one market's: the moment the other is picked they are nobody's, so no group of the old market is ever asked of the new one (it was: a 404 on each switch)
  const [held, setHeld] = useState<{ of: string; sets: ScanSets } | null>(null), sets = held?.of === region ? held.sets : null, setSets = (x: ScanSets | null) => setHeld(x && { of: region, sets: x });
  const [setsFailed, setSetsFailed] = useState(false), [setsTry, setSetsTry] = useState(0);        // the groups couldn't be read: said with a Try again (RC6-005)
  const [out, setOut] = useState<GridOut | null>(null), [busy, setBusy] = useState(false), [err, setErr] = useState<{ text: string; code: string } | null>(null);
  const [own, setOwn] = useState<OwnOut | null>(null), [alertRule, setAlertRule] = useState("st_s2");
  const [building, setBuilding] = useState(params.get("scan") === OWN);

  useEffect(() => {
    let on = true;
    setSets(null); setSetsFailed(false);
    api<ScanSets>(`/research/scan/sets?region=${region}`).then((s) => on && setSets(s)).catch(() => on && setSetsFailed(true));
    return () => { on = false; };
  }, [region, setsTry]);
  const usable = (x: SetInfo) => x.count > 0, asked = sets?.sets.find((x) => x.id === f.set), cur = asked && (usable(asked) || asked.stored) ? asked : sets?.sets.find(usable), group = cur?.id ?? "";
  const emptyWatch = !!sets && (f.set === "watchlist" || !sets.sets.some(usable)) && !sets.sets.find((x) => x.id === "watchlist")?.count;

  const seq = useRef(0);             // an answer that comes after the market or the group was changed is dropped
  const read = (now = false) => {
    if (!known || !group) return;
    const n = ++seq.current;
    setBusy(true); setErr(null);
    api<GridOut>(`/research/scan/grid?region=${region}&set=${encodeURIComponent(group)}${now ? "&now=true" : ""}`).then((x) => { if (n === seq.current) setOut(x); })
      .catch((e) => { if (n === seq.current) { setOut(null); setErr({ text: (e as Error).message || "The scan couldn't be read just now.", code: codeOf(e) }); } }).finally(() => { if (n === seq.current) setBusy(false); });
  };
  useEffect(() => { setOut(null); setOwn(null); read(); return () => { seq.current++; }; }, [region, group, known]); // eslint-disable-line react-hooks/exhaustive-deps

  const scans = sets?.scans?.length ? sets.scans : SCAN_LIST, picked = f.scan === OWN && !own ? "" : f.scan, scan = scans.find((s) => s.id === picked), view = { ...f, scan: picked };
  const lines = useMemo(() => [...(own ? [{ id: OWN, name: "Your own rules" }] : []), ...scans], [own, scans]), ids = useMemo(() => lines.map((l) => l.id), [lines]);
  const all = useMemo(() => saidOnce(withOwn(out?.rows ?? [], own?.rows ?? null)), [out, own]);
  const rows = useMemo(() => orderRows(filterRows(all.rows, view), ids, view), [all, f, picked, ids]); // eslint-disable-line react-hooks/exhaustive-deps
  const n = useMemo(() => countsOf(rows, ids), [rows, ids]), everyone = useMemo(() => filterRows(all.rows, { ...f, scan: "", show: "all" }), [all, f]), told = useMemo(() => toldOf(everyone), [everyone]), nameOf = (id: string) => shortRule(lines.find((l) => l.id === id)?.name ?? id);
  const money = (r: GridRow, v: number) => price(v, r.currency ?? (region === "IN" ? "INR" : "USD"));
  const cols = useMemo(() => rows.filter((r) => f.show === "all" || Object.keys(r.matches).length).map((r): GridCol => ({ id: r.symbol, short: r.symbol, name: r.name && r.name !== r.symbol ? `${r.name} (${r.symbol})` : r.symbol, href: `/research/${region}/${encodeURIComponent(r.symbol)}`,
    on: Object.fromEntries(Object.keys(r.matches).map((id) => [id, dotTone(r, id, f.col)])),
    facts: [...Object.entries(r.matches).map(([id, m]) => `${nameOf(id)}, ${fmtDate(m[1], { year: false })}`), ...(Object.keys(r.matches).length ? [] : ["Meets none of the rules"]), `${money(r, r.price)}${r.chg == null ? "" : `, ${pct(r.chg, 2)} on the day`}`] })), [rows, f.col, f.show, region]); // eslint-disable-line react-hooks/exhaustive-deps
  const sectors = useMemo(() => { const c = new Map<string, number>(); for (const r of all.rows) c.set(sectorName(r.sector), (c.get(sectorName(r.sector)) ?? 0) + 1); return [...c].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])); }, [all]);

  const RULE = [{ value: "", label: "All eight" }, ...scans.map((s) => ({ value: s.id, label: s.name })), { value: OWN, label: "Your own rules" }], SEC = [{ value: "", label: "Any" }, ...sectors.map(([s, c]) => ({ value: s, label: `${s} ${c}` }))];
  const GROUP = (sets?.sets ?? []).filter((s) => usable(s) || s.id === group).map((s) => ({ value: s.id, label: `${s.name}, ${s.count || "not read yet"}` }));
  const pickRule = (v: string) => { set({ scan: v }); if (v === OWN && !own) setBuilding(true); };
  const off = (k: (typeof SCAN_FILTERS)[number]) => () => set({ [k]: "" }), clear = () => reset([...SCAN_FILTERS]);
  const chips = filterChips([{ label: "Rule", value: picked, options: RULE, onRemove: off("scan") }, { label: "Held on", value: f.held, options: HELD, unit: "sessions", onRemove: off("held") }, { label: "Sector", value: f.sec, onRemove: off("sec") }, { label: "Find", value: f.q, onRemove: off("q") }]);

  const testIt = async () => {
    if (!out || !sets) return;
    const members = (out.stored && out.checked > 100 ? out.rows.filter((r) => r.matches.st_s2) : out.rows).map((r) => ({ symbol: r.symbol }));
    if (members.length < 2) { notify("A group test needs at least two stocks."); return; }
    try {
      const nb = await api<{ id: string }>("/notebooks", { method: "POST", body: { name: `Stage 2 + Supertrend on ${out.name}`.slice(0, 80), question: "Does Stage 2 + Supertrend work on this group?", strategy: sets.template,
        group: { id: group, name: out.name.slice(0, 60), market: region, members: members.slice(0, 50), maxOpen: 5 } } });
      await refreshNotebooks();
      nav(`/n/${nb.id}`);
    } catch (e) { fail(e); }
  };
  const alertable = alertScans(scans, sets?.own), alertPick = alertable.some((s) => s.id === alertRule) ? alertRule : "st_s2", alertOn = !!sets?.alert_rules?.includes(alertPick);
  const toggleAlert = async () => {
    if (!sets) return;
    try {
      const r = await api<{ alerts: boolean; alert_rules: string[]; channels?: string[] }>("/research/scan/alerts", { method: "PUT", body: { on: !alertOn, rule: alertPick } });
      setSets({ ...sets, alerts: r.alerts, alert_rules: r.alert_rules, channels: r.channels ?? sets.channels });
      const name = alertable.find((s) => s.id === alertPick)?.name ?? "", now = r.alert_rules.includes(alertPick), none = now && r.channels && r.channels.length === 0;      // said both ways, and that it can't reach anyone yet (DE-008)
      notify(now ? (none ? `${name} alert on. Set up a phone, Telegram or a confirmed email in Settings for it to reach you.` : `${name} alert on: a message after each close when a watchlist stock newly matches.`) : `${name} alert off.`);
    } catch (e) { fail(e); }
  };

  const best = (r: GridRow) => bestMatch(r, picked), st2 = picked === "st_s2";
  const move = (v: number | null | undefined) => (v == null ? <span className="k-muted">–</span> : <Signed value={v}>{pct(v, 1)}</Signed>);
  const table: Column<GridRow>[] = [
    { key: "s", header: "Company", rowHeader: true, wrap: true, csv: (r) => r.symbol, sortValue: (r) => r.symbol, cell: (r) => <><Link className="link" to={`/research/${region}/${encodeURIComponent(r.symbol)}`}><b>{r.symbol}</b></Link>{r.name && r.name !== r.symbol && <span className="k-sub-line">{r.name}</span>}</> },
    { key: "r", header: "Rules met", wrap: true, lead: true, csv: (r) => Object.keys(r.matches).map(nameOf).join("; "), sortValue: (r) => Object.keys(r.matches).length, cell: (r) => <span className="ts-met">{ids.filter((id) => r.matches[id]).map((id) => <Tag key={id} tint={RULE_TINT[kindOf(id)]}>{nameOf(id)}</Tag>)}{!ids.some((id) => r.matches[id]) && <span className="k-muted">None</span>}</span> },
    { key: "m", header: "Matched on", tight: false, csv: (r) => best(r)?.m[1] ?? null, sortValue: (r) => best(r)?.m[1] ?? null, cell: (r) => { const b = best(r); return b ? <>{asOf(b.m[1])}<span className="k-sub-line">{matchAgo(b.m[0], b.id, { live: out?.live, own: own?.live, whole: !!out?.whole_session && picked === "volume_surge" })}</span></> : "–"; } },
    { key: "p", header: "Price", numeric: true, csv: (r) => r.price, sortValue: (r) => r.price, cell: (r) => <>{money(r, r.price)}{r.chg != null && <span className="k-sub-line"><Delta value={r.chg}>{pct(r.chg, 2)}</Delta></span>}</> },
    { key: "hi", header: "Under its high", numeric: true, tight: false, csvHeader: "Price vs 52-week high (%)", csv: (r) => r.from_high ?? null, sortValue: (r) => r.from_high ?? null, cell: (r) => move(r.from_high) },
    { key: "ma", header: "Over 200-day", numeric: true, tight: false, csvHeader: "Price vs 200-day average (%)", csv: (r) => r.over_200 ?? null, sortValue: (r) => r.over_200 ?? null, cell: (r) => move(r.over_200) },
    { key: "v", header: "Volume", numeric: true, tight: false, csvHeader: "Volume (times its 20-session average)", csv: (r) => r.vol_x ?? null, sortValue: (r) => r.vol_x ?? null, cell: (r) => (r.vol_x == null ? "–" : `${r.vol_x.toFixed(1)}×`) },
    { key: "y", header: "1 year", numeric: true, tight: false, csvHeader: "Change over a year (%)", csv: (r) => r.chg_1y ?? null, sortValue: (r) => r.chg_1y ?? null, cell: (r) => move(r.chg_1y) },
    { key: "l", header: "Past year", narrow: false, sortable: false, csv: () => null, cell: (r) => (r.line?.length ? <span className="hold-year"><Spark values={r.line} height={24} tone={r.line[r.line.length - 1] >= r.line[0] ? "up" : "down"} label={`${r.symbol}, the past year${r.chg_1y == null ? "" : `: ${pct(r.chg_1y, 1)}`}`} /></span> : "–") },
    { key: "st", header: "Stage", tight: false, info: STAGES_EXPLAINED, csv: (r) => r.stage ?? null, sortValue: (r) => r.stage ?? null, cell: (r) => <>{r.stage ? STAGE_NAME[r.stage] : "–"}{r.stage_days ? <span className="k-sub-line">{stageDaysText(r.stage_days, !!r.stage_capped)}</span> : null}</> },
    { key: "sp", header: "Supertrend", tight: false, csv: (r) => (r.st_up == null ? null : r.st_up ? "Up" : "Down"), sortValue: (r) => (r.st_up == null ? null : (r.st_up ? 1 : -1) * (r.st_days ?? 0)), cell: (r) => (r.st_up == null ? "–" : <>{r.st_up ? "Up" : "Down"}{r.st_days != null && <span className="k-sub-line">for {days(r.st_days)}</span>}</>) },
    { key: "sg", header: "Signal", csv: (r) => (r.signal ? SIGNAL[r.signal][1] : null), sortValue: (r) => r.signal ?? null, cell: (r) => (r.signal ? <Badge tone={SIGNAL[r.signal][0]} dot={false}>{SIGNAL[r.signal][2]}</Badge> : <span className="k-muted">–</span>) },
    { key: "d", header: "The numbers", wrap: true, sortable: false, csv: (r) => Object.entries(r.matches).map(([id, m]) => `${nameOf(id)}: ${m[2]}`).join("; "), cell: (r) => (picked ? r.matches[picked]?.[2] : ids.filter((id) => r.matches[id]).map((id) => r.matches[id][2]).join("; ")) || "–" },
    { key: "sec", header: "Sector", wrap: true, csv: (r) => sectorName(r.industry, r.sector), sortValue: (r) => sectorName(r.industry, r.sector), cell: (r) => sectorName(r.industry, r.sector) },
    { key: "cap", header: "Market value", numeric: true, csvHeader: region === "US" ? "Market value ($ million)" : "Market value (₹ cr)", csv: (r) => r.market_cap ?? null, sortValue: (r) => r.market_cap ?? null, cell: (r) => (r.market_cap == null ? "–" : screenCap(r.market_cap, region)) },
  ];
  // one rule picked: its own figures come in and the general ones wait in "Columns"
  const extra = st2 ? ["m", "hi", "ma", "v", "y", "l", "d", "sec", "cap"] : picked ? ["ma", "v", "y", "l", "st", "sp", "sg", "sec", "cap"] : ["m", "st", "sp", "sg", "d", "sec", "cap"];

  // the session the prices are of: "Last close, 9 Oct", or still settling just after the close (R13-005, R13-007)
  const m = markets.find((x) => x.id === region), today = new Date().toLocaleDateString("en-CA", { timeZone: marketTz(region) }), shut = sessionClosed(out?.as_of, today, !!m && marketState(m).open);
  const label = out && (shut || out.settling) ? closeLabel(out.as_of, { settling: out.settling, dayText: (d) => fmtDate(d, { year: false }) }) : null;
  const fig = (x: number) => (out ? String(x) : "–");
  const skipped = out ? [...out.missing, ...out.problems, ...(own?.missing ?? []), ...(own?.problems ?? []).filter((p) => !out.problems.includes(p))] : [], high = lines.length * (phone ? 42 : 30) + ((phone && f.set !== "watchlist") || (cur?.stored ?? /500$/.test(f.set)) ? 32 : 94), small = !!cur && !cur.stored;

  const eight = (<DataTable stack label="The eight rules" rows={scans} rowKey={(s) => s.id} rowAttrs={(s) => ({ "data-rule": s.id, "data-kind": kindOf(s.id) })} columns={[
      { key: "n", header: "Rule", rowHeader: true, sortable: false, cell: (s) => (pro ? <button type="button" className="link link-btn" aria-pressed={picked === s.id} onClick={() => { pickRule(s.id); window.scrollTo({ top: 0 }); }}>{s.name}</button> : <b>{s.name}</b>) },
      { key: "t", header: "What it finds", wrap: true, sortable: false, cell: (s) => s.text },
      { key: "r", header: "As a rule", wrap: true, narrow: false, sortable: false, cell: (s) => s.rules.join("; ") },
      { key: "w", header: "Held on", wrap: true, sortable: false, cell: (s) => counts(s.within) },
      ...(pro && !err && !setsFailed ? [{ key: "c", header: "Match now", numeric: true, sortable: false, cell: (s: ScanInfo) => (out ? out.counts[s.id] ?? 0 : "–") }] : [])]} />);

  return (
    <div className="k-page ts-page">
      <CalmHead eyebrow={eyebrowOf("/research/scan")} title="Trend scan" asOf={dateOnceIn(!pro || setsFailed || !!err || (!!sets && !group) || !!out, out?.as_of)} asOfTz={marketTz(region)}
        lede={out?.live ? "Companies that meet one of eight chart rules as they stand now." : "Companies that meet one of eight chart rules at the last close."}
        infoLabel="Which rules" info={<><p>The rules: Stage 2 with the Supertrend up, a 52-week high breakout, a golden cross, an RSI bounce, a volume surge, a Bollinger squeeze breakout, a stock near its 52-week low, or a pullback in an uptrend. Or build your own from up to five rules. Each match is a fact about the chart on a date, not advice.</p><TrendWords /></>}>
        <RegionSwitch region={region} setRegion={(r) => { set({ set: "", sec: "" }); setRegion(r); }} short />
        {pro && !setsFailed && <>
          <button type="button" className="btn quiet" disabled={!small || busy} title={small ? undefined : "This group is read once a day, after the close"} onClick={() => read(true)}>Scan now</button>
          <PopButton label="Build your own rule" text="Build your own rule" icon={<Plus size={16} />} filled wide="form" at={[building, setBuilding]} testId="scan-build">
            <OwnRules region={region} setRegion={setRegion} sets={sets?.sets ?? []} group={group} onRan={(r, at) => { setOwn(r); set({ scan: OWN, ...(at !== group ? { set: at } : {}) }); setBuilding(false); }}
              onKept={(all) => { if (sets) setSets({ ...sets, own: all.filter((x) => x.region === region), alert_rules: sets.alert_rules?.filter((id) => !sets.own?.some((o) => o.id === id) || all.some((x) => x.id === id)) }); }} />
          </PopButton></>}
      </CalmHead>

      {known === false && <PlanNote>The trend scans and the Stage 2 + Supertrend alert are on the Basic plan.</PlanNote>}
      {pro && (setsFailed ? <Card><ErrorState title="The groups to scan couldn't be loaded" action={{ label: "Try again", onClick: () => setSetsTry((x) => x + 1) }}>They couldn't be read just now.</ErrorState></Card> : <>
        <FilterBar onReset={clear} chips={chips}>
          <FindBox label="Find a company" value={f.q} onChange={(q) => set({ q })} />
          <Pick label="Group" value={group} onChange={(v) => set({ set: v, sec: "" })} options={GROUP.length ? GROUP : [{ value: "", label: "NIFTY 50 stocks, 50" }]} disabled={!sets} testId="scan-group" />
          <Pick label="Rule" value={picked} fallback="" onChange={pickRule} options={RULE} testId="scan-rule-pick" />
          <Pick label="Held on" value={f.held} fallback="" onChange={(x) => set({ held: x })} options={HELD} custom={{ kind: "range", unit: "sessions", min: 1, max: WITHIN }} testId="scan-held" />
          <Pick label="Sector" value={f.sec} fallback="" onChange={(x) => set({ sec: x })} options={SEC} />
        </FilterBar>

        {emptyWatch && <Card compact><EmptyState title={`Your ${REGION_NAME[region]} watchlist is empty`} action={{ label: "Find a company", to: `/research?region=${region}` }}>Press Watch on company pages to add stocks, or scan a ready-made group.</EmptyState></Card>}
        {err && !busy ? (err.code === "not_stored" ? <Card compact><EmptyState title={`${cur?.name ?? "This group"} hasn't been read yet`}>This group is worked out once a day after the market closes. Scan a smaller group meanwhile.</EmptyState></Card>
          : <ErrorState title="The scan didn't run" action={err.code === "data_offline" ? undefined : { label: "Try again", onClick: () => read() }}>{err.text}</ErrorState>) : <>
          <Figures label="The scan in figures" figures={[
            { label: "Meet a rule", icon: "check" as const, tint: "green" as const, value: fig(told.any), note: !out ? `of ${cur?.count ?? 50} read` : f.sec || f.q ? `of the ${everyone.length} picked` : `of ${out.checked.toLocaleString("en-IN")}${out.asked > out.checked ? ` read, ${out.asked} asked` : " read"}`, testId: "scan-any" }, { label: "Two rules or more", icon: "list" as const, tint: "blue" as const, value: fig(told.two), note: "at once", testId: "scan-two" },
            ...(told.fresh == null ? [{ label: "In Stage 2 + Supertrend", icon: "upload" as const, tint: "green" as const, value: fig(told.both), note: "fresh or already, from the next close" }] : [{ label: "Fresh Stage 2 + Supertrend", icon: "upload" as const, tint: "green" as const, value: fig(told.fresh), note: `turned up in the last ${sets?.fresh_days ?? 5} days` }, { label: "Already in it", icon: "line" as const, tint: "teal" as const, value: fig(told.already ?? 0), note: "Stage 2 + Supertrend" }]),
            { label: "In Stage 2 only", icon: "pulse" as const, tint: "orange" as const, value: told.stage2 == null ? "–" : fig(told.stage2), note: "the Supertrend is down" }]} />
          <Box label="Which rule each company meets" testId="scan-picture" title={picked ? `${lines.find((l) => l.id === picked)?.name}${out ? `: ${out.name}` : ""}` : "Rules down, companies across"} note="a dot is a match at the last close" tools={
            <ViewControls label="How the picture is drawn">
              <Pick label="Show" value={f.show} fallback="hit" onChange={(x) => set({ show: x })} options={SHOW} />
              <Pick label="Order" value={f.ord} fallback="rule" onChange={(x) => set({ ord: x })} options={ORDER} />
              <Pick label="Colour by" value={f.col} fallback="kind" onChange={(x) => set({ col: x })} options={COLOUR} />
            </ViewControls>}>
          <div className={`ts-picture${busy && out ? " ts-busy" : ""}`} aria-busy={busy || undefined}>
            {scan && <p className="k-small" data-testid="scan-rule">{scan.text} <span className="k-muted">{scan.within === 1 ? "Counts as a match when it held on the latest close." : `Counts as a match when it held on any of the last ${scan.within} closes.`}</span></p>}
            {own?.rules && (picked === OWN || !picked) && <p className="k-small" data-testid="custom-rules-said">Your own rules: {own.rules.join("; ")}. <span className="k-muted">{own.within === 1 ? "A match is a stock where they held on the latest candle." : `A match is a stock where they held on any of the last ${own.within} candles.`}{own.live && !out?.live ? " The session is still going, so today's candle is the last price so far, not a close." : ""}</span></p>}
            {!out ? <div className="ts-wait"><PictureWait high={high} label="Reading which rules each company meets" />{busy && <Scanning count={cur?.count} />}</div>
              : !cols.length ? <EmptyState title="No company matches this now" action={chips.length ? { label: "Clear filters", onClick: clear } : undefined}>{chips.length ? "Try another rule, or fewer filters." : `None of the ${out.checked} companies read meets any of the rules.`}</EmptyState>
              : <RuleGrid testId="scan-grid" lines={lines.map((l) => ({ id: l.id, name: l.name, count: n[l.id] ?? 0 }))} cols={cols} label={`${cols.length} companies and the rules each meets: ${lines.map((l) => `${l.name} ${n[l.id] ?? 0}`).join(", ")}. The list below has every one.`} />}
            <div className="ts-key">
              <Key items={[...(f.col === "when" ? [{ tone: "blue" as const, text: "Matched on the latest close" }, { tone: "sand" as const, text: "A session or more before it" }] : f.col === "year" ? [{ tone: "up" as const, text: "Up over the past year" }, { tone: "down" as const, text: "Down over it" }] : [{ tone: "up" as const, text: "Strength" }, { tone: "gold" as const, text: "A turn or a pause" }, { tone: "down" as const, text: "Weakness" }]), ...(own && f.col === "kind" ? [{ tone: "blue" as const, text: "Your own rules" }] : [])]} />
              <p className="k-note">A match is a fact about the chart{out?.as_of ? ` on ${fmtDate(out.as_of, { year: false })}` : " at the last close"}. It says nothing about what comes next. Press a dot for its company.</p>
            </div>
            {out && busy && <Scanning count={cur?.count} />}
          </div>
          </Box>
          <div className="ts-alert" role="group" aria-label="The watchlist alert">
            <SlimRow icon="bell" tint="orange" name="Tell me when a watchlist share newly matches" actions={<>
              <Pick label="Rule" value={alertPick} onChange={setAlertRule} options={alertable.map((s) => ({ value: s.id, label: sets?.alert_rules?.includes(s.id) ? `${s.name} (on)` : s.name }))} testId="scan-alert-rule" />
              <button type="button" className="btn quiet sm" aria-pressed={alertOn} disabled={!sets} onClick={() => void toggleAlert()} data-testid="scan-alert">{alertOn ? "Turn off" : "Turn on"}</button></>}>after each close, on your phone, Telegram or email</SlimRow>
            {!!sets?.alert_rules?.length && sets.channels?.length === 0 && <p className="k-note" data-testid="scan-alert-nowhere">The alert is on, but nothing is set up to reach you: add a phone, Telegram or a confirmed email in <Link className="link" to="/settings#notifications">Settings</Link>.</p>}
          </div>
        </>}
      </>)}

      {/* the grey lines are a card of their own: the companies take its place, they are not that card grown longer */}
      {/* the grey lines stand as tall as the list that takes their place: on a phone its buttons and its scrolling box too */}
      {pro && !err && !setsFailed && <Box key={out ? "in" : "wait"} id="scan-companies" testId="scan-companies" title={picked ? `Match ${picked === OWN ? "your own rules" : nameOf(picked)}` : f.show === "all" ? "The companies" : "Companies that match a rule"} note={out ? <span data-testid="scan-n">{rows.length}</span> : undefined}
        tools={out && <><button type="button" className="btn quiet sm" onClick={() => void testIt()}>Backtest Stage 2 + Supertrend on this group</button><ColumnPick all={table} value={f.cols} extra={extra} onChange={(x) => set({ cols: x })} />
          <CsvButton name={`scan ${out.name}`} label="The companies" columns={table.filter((c) => c.key !== "l")} rows={rows} /></>}>
        {!out ? <PictureWait high={phone ? 844 : 560} lines={8} label="Reading the companies" /> : <>
              {(label || out.updated_at) && <p className="k-note" data-testid="scan-price-day">{label ? `Prices: ${label}` : ""}{label && out.updated_at ? " · " : ""}{out.updated_at ? `worked out after the close, ${asOf(out.updated_at, { tz: marketTz(region) })}` : ""}</p>}
              {out.last_close && <p className="k-note" data-testid="scan-last-close">{REGION_NAME[region]}'s live market data is offline, so this scan read the stocks the daily run doesn't cover from their daily candles up to the last close{out.as_of ? `, ${fmtDate(out.as_of, { year: false })}` : ""}.</p>}
              {out.live && <p className="k-note" data-testid="scan-live-note">The session is still going: each price is the last price so far, not a close. A volume rule holds a whole day's volume against an average, so it is judged on the last whole session.</p>}
              <DataTable stack label={`${out.name}: ${picked ? lines.find((l) => l.id === picked)?.name : "the rules each company meets"}`} columns={shownColumns(table, f.cols, extra)} rows={rows} rowKey={(r) => r.symbol} rowAttrs={(r) => ({ "data-scan-stock": r.symbol })} empty="No stock matches this rule right now." />
              {all.notes.map((x) => <p key={x} className="k-note" data-testid="scan-sessions-note">{x}</p>)}
              {skipped.length > 0 && <p className="k-note">Skipped: {skipped.join(" · ")}</p>}
              {cur?.as_of && !cur.stored && <p className="k-note">{cur.name}: the list of {cur.as_of}.</p>}</>}
      </Box>}

      {/* with no plan for the scans the rules themselves are the page, so they stand open */}
      {!pro && <Box id="scan-rules" testId="scan-rules" title="The eight rules" note="what each one looks for">{eight}</Box>}
      <TradeBoxes page="scan" label="More about the trend scan" rows={[
        pro && { id: "scan-rules", testId: "scan-rules", icon: "list", tint: "blue", name: "The eight rules", what: "what each one looks for, in plain words", body: () => (
          <BehindPart label="The eight rules">
            {eight}
          </BehindPart>) },
        { id: "scan-made", icon: "doc", tint: "grey", name: "How these figures are made", what: "worked out after each close", body: () => (
          <HowMade><FactBoxes label="How these figures are made" facts={[
            { icon: "check", tint: "green", name: "A rule", text: "Each rule is a short list of conditions on a stock's daily candles, all of which must hold." },
            { icon: "clock", tint: "blue", name: "When they are read", text: "The largest 500 companies of each market are read once a day after the close; a company outside them has its own chart read when its group is scanned. \"Scan now\" reads the charts of a group of up to 100 as they stand." },
            { icon: "percent", tint: "gold", name: "The columns", text: "Under its high is the price against the highest of the past year, volume the last day's against its average of the 20 sessions before, and over 200-day the last close against the average of the last 200. A rising average is one whose 20-day slope is up." },
            { icon: "split", tint: "green", name: "A business split off", text: DEMERGER_LINE },
            { icon: "warn", tint: "orange", name: "Not advice", text: "Past signals don't predict future returns, and nothing here is investment advice." }]} /></HowMade>) }]} />
    </div>
  );
}

/** "Build your own": up to five rules, all of which must hold, over a small group; kept on the account to run again. The rules are checked here, then by the server, and what is wrong with them is said under them. */
function OwnRules({ region, setRegion, sets, group, onRan, onKept }: { region: Region; setRegion: (r: Region) => void; sets: SetInfo[]; group: string; onRan: (r: OwnOut, group: string) => void; /** the scans kept now, after one is kept or deleted: each can have its alert */ onKept: (all: SavedCustom[]) => void }) {
  const { fail, notify } = useApp();
  const small = sets.filter((x) => !x.stored && x.count > 0), [at, setAt] = useState(""), on = small.find((x) => x.id === (at || group)) ?? small[0];
  const [conds, setConds] = useState<Cond[]>(kept.conds), [within, setWithin] = useState(kept.within), [words, setWords] = useState(""), [wordsBusy, setWordsBusy] = useState(false), [note, setNote] = useState<string | null>(null), [busy, setBusy] = useState(false);
  const [mine, setMine] = useState<SavedCustom[]>([]), [name, setName] = useState(""), [mineId, setMineId] = useState<string | null>(null), [dropping, setDropping] = useState<SavedCustom | null>(null);      // a kept scan's delete, asked first as a screen's is (LIVE10B-021)
  useEffect(() => { kept = { conds, within }; }, [conds, within]);
  useEffect(() => { api<{ items: SavedCustom[] }>("/research/scan/custom").then((r) => setMine(r.items)).catch(() => undefined); }, []);
  const run = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!conds.length) { setNote("Add at least one rule."); return; }
    if (conds.some((c) => c.l.t === "num" && c.r.t === "num")) { setNote("A rule that compares two plain numbers says nothing: put a price or an indicator on one side."); return; }
    if (!on) { setNote("There is no group to run them on yet."); return; }
    setNote(null); setBusy(true);
    try { onRan(await api<OwnOut>("/research/scan", { method: "POST", body: { region, set: on.id, scan: OWN, rules: conds, within } }), on.id); }
    catch (x) { setNote((x as Error).message || "The scan couldn't run just now."); } finally { setBusy(false); }
  };
  /** "Describe it in words": the notebook's own builder reads the words into rules (it is one of the account's AI builds); what it can't read is said under the box. */
  const build = async () => {
    if (!words.trim()) { setNote("Write the rule in a sentence first, like: the price crosses above its 50-day average."); return; }
    setWordsBusy(true); setNote(null);
    try {
      const got = await buildIdea(words.trim());
      if (!got.built) { setNote(got.note || "Those words made no rules."); return; }
      const entry = got.built.strategy.entry;
      if (!entry.length) { setNote("Those words made no entry rules. Say when the stock should match."); return; }
      setConds(entry.slice(0, RULES)); setMineId(null); setNote(entry.length > RULES ? `Only the first ${RULES} rules are kept.` : null);
    } catch (e) { setNote((e as Error).message); } finally { setWordsBusy(false); }
  };
  const save = async () => {
    if (!name.trim()) { setNote("Give the scan a name to keep it."); return; }
    try {
      const r = await api<{ items: SavedCustom[] }>("/research/scan/custom", { method: "PUT", body: { name: name.trim(), region, rules: conds, within, id: mineId ?? undefined } });
      setMine(r.items); onKept(r.items); setNote(null); notify(`Kept “${name.trim()}”.`);
      if (!mineId) setMineId(r.items[r.items.length - 1]?.id ?? null);
    } catch (e) { if (e instanceof Error && e.message) setNote(e.message); else fail(e); }
  };
  const drop = async (id: string) => { try { const r = await api<{ items: SavedCustom[] }>(`/research/scan/custom/${id}`, { method: "DELETE" }); setMine(r.items); onKept(r.items); if (mineId === id) { setMineId(null); setName(""); } } catch (e) { fail(e); } };
  const load = (x: SavedCustom) => { setConds(x.rules); setWithin(x.within); setName(x.name); setMineId(x.id); setNote(null); if (x.region !== region) { kept = { conds: x.rules, within: x.within }; setRegion(x.region); } };
  return (
    <form className="ts-own" onSubmit={run} data-testid="scan-custom" aria-label="Build your own rule">
      <p className="k-small">Write your own chart rules. Every rule must hold, and a stock matches when they all held on any of the last few candles. Click a word in a rule to change it.</p>
      <ConditionList conds={conds} onChange={(c) => { setConds(c); setMineId(null); }} max={RULES} />
      <div className="ts-two">
        <Field label="Counts as a match when the rules held on">
          {(id) => <Select id={id} label="Counts as a match when the rules held on" value={within} onChange={(v) => setWithin(Number(v))} options={Array.from({ length: WITHIN }, (_, i) => ({ value: i + 1, label: i === 0 ? "the latest candle" : `any of the last ${i + 1} candles` }))} />}
        </Field>
        <Field label="Run them on" hint="Your watchlist or a ready-made group. The 500-company groups are read once a day for the ready-made rules only.">
          {(id, tie) => <Select id={id} {...tie} label="Run them on" value={on?.id ?? ""} onChange={setAt} options={small.map((s) => ({ value: s.id, label: `${s.name} (${s.count})` }))} />}
        </Field>
      </div>
      <Field label="Or describe it in words" hint="Read into rules by the same builder as a notebook's. It counts as one of your AI builds, and you can edit the rules after.">
        {(id, tie) => (
          <div className="k-row ts-words">
            <input id={id} {...tie} className="k-input" value={words} maxLength={300} placeholder="Like: volume above twice its 20-day average and the price above yesterday's" onChange={(e) => setWords(e.target.value)} />
            <button type="button" className="btn quiet sm" disabled={wordsBusy} onClick={() => void build()}>{wordsBusy ? "Reading…" : "Make rules"}</button>
          </div>)}
      </Field>
      {note && <p className="k-field-msg bad" role="alert" data-testid="custom-error">{note}</p>}
      <Field label="Keep this scan as" hint="You can keep up to 10. Pick one below to run it again, or turn on its alert on this page.">
        {(id, tie) => (
          <div className="k-row ts-words">
            <input id={id} {...tie} className="k-input" value={name} maxLength={60} placeholder="Like: Volume breakout" onChange={(e) => setName(e.target.value)} />
            <button type="button" className="btn quiet sm" onClick={() => void save()}>{mineId ? "Update" : "Keep it"}</button>
          </div>)}
      </Field>
      {mine.length > 0 && (
        <DataTable label="Your scans" rows={mine} rowKey={(x) => x.id} stack={false}
          columns={[{ key: "n", header: "Your scans", rowHeader: true, cell: (x) => <button type="button" className="link link-btn" aria-pressed={mineId === x.id} onClick={() => load(x)}>{x.name}</button> },
            { key: "r", header: "Rules", cell: (x) => `${x.rules.length} rule${x.rules.length === 1 ? "" : "s"}, ${x.within === 1 ? "latest candle" : `last ${x.within} candles`}` },
            { key: "m", header: "Market", cell: (x) => (x.region === "US" ? "US" : "India") },
            { key: "x", header: "", action: true, cell: (x) => <button type="button" className="btn quiet sm" aria-label={`Delete ${x.name}`} onClick={() => setDropping(x)}>Delete</button> }]} />)}
      <button className="btn ts-run" disabled={busy || !on}>{busy ? scanningText(on?.count) : "Run these rules"}</button>
      {dropping && <ConfirmDialog title={`Delete "${dropping.name}"?`} confirmLabel="Delete scan" onClose={() => setDropping(null)} onConfirm={() => { const id = dropping.id; setDropping(null); void drop(id); }}>
        Its rules go with it, and its alert if that is on. This can't be undone.
      </ConfirmDialog>}
    </form>
  );
}
let kept: { conds: Cond[]; within: number } = { conds: firstRule(), within: 1 };       // the rules being written stay when the box is shut and opened again
