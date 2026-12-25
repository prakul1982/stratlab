import { stageDaysText } from "../lib/stageDays";
import { SCAN_LIST } from "../lib/scanList";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { SCOPE_OPTIONS } from "../lib/companyScope";
import { useCompanyScope } from "../lib/useCompanyScope";
import { api } from "../lib/api";
import { useApp } from "../lib/app";
import { asOf, dayIn, fmtDate, marketTz, pct, price, safeHref, dateOnceIn } from "../lib/format";
import { eyebrowOf } from "../lib/eyebrow";
import { REGION_NAME, closeLabel, sessionClosed, useRegion, type Region } from "../lib/research";
import { marketState, usSettling } from "../lib/marketHours";
import { useMinute } from "../lib/clock";
import { usePersisted } from "../lib/persist";
import { SectorRows } from "./SectorRows";
import { Behind, BehindPart, CalmHead, FilterBar, HowMade, parseCustom, Pick } from "../components/viz";
import { RegionSwitch } from "../components/Research";
import { rotationFromQuery, rotationQuery, withParams } from "../lib/investUi";
import { homeRegion } from "../lib/homeMarket";
import { scanningText } from "../lib/scanText";
import { Info } from "../components/ui";
import { ConditionList } from "../components/Rules";
import { buildIdea } from "../components/IdeaComposer";
import { mkRef } from "../lib/rules";
import type { Cond } from "../lib/types";
import { STAGES_EXPLAINED } from "../lib/stageNote";
import { SaveButton, SavedList } from "../components/SavedSearches";
import { readSaved } from "../lib/saved";
import { unreadLine, unreadSymbols } from "../lib/filingsText";
import { MARKS, scanNotes } from "../lib/scanNotes";
import { FilingRow, SummaryLine, type FilingItem, type FilingSummary } from "../components/Filings";
import { QUADRANTS, QuadrantTag, RotationChart, useAnimate, type Quadrant, type RotationRow } from "../components/Rotation";
import {
  Badge, Card, CardHead, ChartFrame, CheckField, ChipBar, ConfirmDialog, DataTable, DateField, Delta, EmptyState, ErrorState, Field, FieldGroup, FormGrid, PageHeader, PlanNote, Seg,
  Range, Select, Skeleton, Stat, StatRow, type Column,
} from "../components/kit";

/* ---------- Trend scan: Stage 2 + Supertrend, and the preset rule sets (Basic and up) ---------- */
interface ScanRow {
  id: string; symbol: string; name: string | null; currency: string | null; price: number; chg: number | null;
  stage: number | null; stage_days: number | null; stage_capped?: boolean; st_up: boolean; st_days: number | null; signal: "fresh" | "st_s2" | "stage2" | null;
}
interface ScanOut { kind: "st_s2"; name: string; market: Region; rows: ScanRow[]; missing: string[]; problems: string[]; counts: Record<string, number | null>;
  price_day?: string | null; settling?: boolean;
  /** a 500-stock group's stored matches: how many were checked and matched (DE-003: one layout for every group) */
  stored?: boolean; checked?: number; matches?: number; asked?: number; updated_at?: string | null;
  /** read from the last close while the market's live data is offline (DE-001) */
  last_close?: boolean }
interface PresetRow { symbol: string; name: string | null; currency: string | null; price: number; chg: number | null; as_of: string; days_ago: number; day: string; detail: string }
/** Build your own (UI-CO item 14): the rules a person writes, over the same groups as a preset; at most 5 rules, a match within the last 10 candles. */
const CUSTOM_ID = "custom";
const CUSTOM_SCAN: ScanInfo = { id: CUSTOM_ID, name: "Build your own", text: "", rules: [], within: 1 };
const CUSTOM_RULES = 5, CUSTOM_WITHIN = 10;
interface SavedCustom { id: string; name: string; region: Region; rules: Cond[]; within: number }
const firstRule = (): Cond[] => [{ l: mkRef("price"), op: "gt", r: mkRef("sma") }];
interface PresetOut {
  kind: "preset"; scan: string; scan_name: string; name: string; market: Region; rows: PresetRow[]; matches: number; checked: number; asked?: number; as_of: string | null;
  updated_at?: string | null; stored: boolean; missing: string[]; problems: string[];
  /** read while the market trades: the prices are the last price of the session so far, not a close (RC2A-021) */
  live?: boolean;
  /** a volume rule judged on the last whole session, not the one still going (RC2A-022) */
  basis?: "whole_session";
  /** a person's own rules: each in words, and how many candles back a match may be */
  rules?: string[]; within?: number;
}
interface ScanInfo { id: string; name: string; text: string; rules: string[]; within: number }
interface SetInfo { id: string; name: string; count: number; stored?: boolean; as_of?: string | null }
interface ScanSets { sets: SetInfo[]; alerts: boolean; channels?: string[]; template: unknown; fresh_days: number; scans?: ScanInfo[]; rotation_sets?: { id: string; name: string }[] }

const STAGE_NAME: Record<number, string> = { 1: "Stage 1 · basing", 2: "Stage 2 · advancing", 3: "Stage 3 · topping", 4: "Stage 4 · declining" };
const SIGNAL: Record<string, ["ok" | "plain", string]> = {
  fresh: ["ok", "Fresh Stage 2 + Supertrend"], st_s2: ["ok", "In Stage 2 + Supertrend"], stage2: ["plain", "Stage 2, Supertrend down"],
};
const days = (n: number) => `${n} day${n === 1 ? "" : "s"}`;
// LIVE18B-009: every ready-made scan, as the server lists them, until /research/scan/sets answers (lib/scanList)
const FIRST_SCANS: ScanInfo[] = SCAN_LIST;
const sessions = (n: number, mode?: "live" | "whole") => (n === 0 ? (mode === "live" ? "On today's last price, session still going" : mode === "whole" ? "On the last whole session" : "On the latest close")
  : `${n} session${n === 1 ? "" : "s"} before the ${mode === "live" ? "latest" : mode === "whole" ? "last whole session" : "latest close"}`);

/** "Scanning 50 stocks… 12 s": the scan reports no progress, so the count and the time spent so far. */
function ScanElapsed({ count }: { count?: number }) {
  const [sec, setSec] = useState(0);
  useEffect(() => { const t0 = Date.now(); const id = setInterval(() => setSec(Math.floor((Date.now() - t0) / 1000)), 1000); return () => clearInterval(id); }, []);
  return <>{scanningText(count)} {sec} s</>;
}

/** Said once a scan has run a few seconds: the day's first scan reads every chart, later ones reuse them (R86-005). */
function SlowFirstScan() {
  const [show, setShow] = useState(false);
  useEffect(() => { const id = setTimeout(() => setShow(true), 3000); return () => clearTimeout(id); }, []);
  return show ? <p className="k-note" data-testid="scan-first-slow">The day's first scan of a list reads each stock's daily chart, so a long list can take 20 seconds or more. Scans after that take a second or two.</p> : null;
}

/** How long the rotation can take before the page says it is still working. */
const ROTATION_SLOW_MS = 6000;

/** A gap between two returns in percentage points, signed, two decimals: "+3.27", "−0.40", "0.00" (LIVE5-008). */
export const ptsText = (v: number): string => { const t = Math.abs(v).toFixed(2); return /[1-9]/.test(t) ? `${v > 0 ? "+" : "−"}${t}` : t; };

export function ScanPage() {
  const [region, setRegion] = useRegion();
  const [params, setParams] = useSearchParams();
  const { fail, notify, refreshNotebooks, me, markets } = useApp();
  const nav = useNavigate();
  const [sets, setSets] = useState<ScanSets | null>(null);
  // the groups couldn't be read: said on the page with a Try again, not an empty box and a toast (RC6-005)
  const [setsFailed, setSetsFailed] = useState(false);
  const [setsTry, setSetsTry] = useState(0);
  const [setId, setSetId] = useState(() => params.get("set") || "watchlist");
  const scanId = params.get("scan") || "st_s2";
  // the group the reader chooses is kept in the address (replaced, not pushed), so Back from a stock opens the same group
  // (review 5c); the page's own default leaves the address as it was opened
  const chooseSet = (v: string) => {
    setSetId(v); drop();
    const p = new URLSearchParams(window.location.search); p.set("set", v); setParams(p, { replace: true });
  };
  const [out, setOut] = useState<ScanOut | PresetOut | null>(null);
  const [busy, setBusy] = useState(false);
  // why the last scan didn't run, kept on the page until the next one (R48-002: "market data offline" showed for three
  // seconds and the page went back to its prompt, as if the button did nothing)
  const [scanErr, setScanErr] = useState<string | null>(null);
  // the market's data is offline and no scan can run before it's back: no "Try again" until then (DE-002)
  const [scanOffline, setScanOffline] = useState(false);
  const [only, setOnly] = useState(false);
  const pro = !!me?.plan_info?.features?.scans;
  const scans = [...(sets?.scans?.length ? sets.scans : FIRST_SCANS), CUSTOM_SCAN];
  const scan = scans.find((s) => s.id === scanId) ?? scans[0];
  const custom = scan.id === CUSTOM_ID;
  // the person's own rules: what is being built, the saved ones, and what the server or the box says is wrong with them
  const [conds, setConds] = useState<Cond[]>(firstRule);
  const [within, setWithin] = useState(1);
  const [words, setWords] = useState("");
  const [wordsBusy, setWordsBusy] = useState(false);
  const [rulesNote, setRulesNote] = useState<string | null>(null);
  const [mine, setMine] = useState<SavedCustom[]>([]);
  const [mineName, setMineName] = useState("");
  const [mineId, setMineId] = useState<string | null>(null);
  const [dropping, setDropping] = useState<SavedCustom | null>(null);      // a kept scan's delete, asked first as a screen's is (LIVE10B-021)
  useEffect(() => {
    if (!custom || !pro) return;
    api<{ items: SavedCustom[] }>("/research/scan/custom").then((r) => setMine(r.items)).catch(() => undefined);
  }, [custom, pro]);
  const seq = useRef(0);   // a scan that finishes after the market, set or scan was changed is dropped, and doesn't clear a newer one's "Running"
  /** Forgets the shown result and any scan still running. */
  const drop = () => { seq.current++; setOut(null); setBusy(false); };

  useEffect(() => {
    drop();
    setSetsFailed(false);
    api<ScanSets>(`/research/scan/sets?region=${region}`).then((s) => {
      setSets(s);
      const usable = (x: SetInfo) => (x.id !== "watchlist" && !x.stored) || !!x.count;
      setSetId((cur) => s.sets.some((x) => x.id === cur && usable(x)) ? cur : (s.sets.find(usable)?.id ?? "watchlist"));
    }).catch(() => setSetsFailed(true));
  }, [region, setsTry]);

  const pickScan = (v: string) => {
    const p = new URLSearchParams(params); p.set("scan", v); setParams(p, { replace: true });
    // the 500-stock groups hold the ready-made scans' answers only: one's own rules start on a group they can run over
    if (v === CUSTOM_ID && sets?.sets.find((x) => x.id === setId)?.stored) setSetId(sets.sets.find((x) => !x.stored && x.count > 0)?.id ?? "watchlist");
    drop();
  };
  const runScan = async (e?: React.FormEvent) => {
    e?.preventDefault();
    // a person's own rules are checked here first (the server checks them again): said under the rules' box, never as a failed scan
    if (custom) {
      if (!conds.length) { setRulesNote("Add at least one rule."); return; }
      if (conds.some((c) => c.l.t === "num" && c.r.t === "num")) { setRulesNote("A rule that compares two plain numbers says nothing: put a price or an indicator on one side."); return; }
      setRulesNote(null);
    }
    const n = ++seq.current;
    setBusy(true);
    setScanErr(null);
    try {
      const r = await api<ScanOut | PresetOut>("/research/scan", { method: "POST", body: { region, set: setId, scan: scan.id, ...(custom ? { rules: conds, within } : {}) } });
      if (n === seq.current) setOut(r);
    } catch (err) {
      if (n === seq.current) {
        if (custom && err instanceof Error && ["bad_rules", "custom_group"].includes((err as Error & { code?: string }).code ?? "")) { setOut(null); setRulesNote(err.message); }
        else if (err instanceof Error && err.message) { setOut(null); setScanErr(err.message); setScanOffline((err as Error & { code?: string }).code === "data_offline"); } else fail(err);
      }
    } finally { if (n === seq.current) setBusy(false); }
  };
  /** "Describe it in words": the notebook's own builder reads the words into rules (it is one of the account's AI builds); what it can't read is said under the box. */
  const buildWords = async () => {
    if (!words.trim()) { setRulesNote("Write the rule in a sentence first, like: the price crosses above its 50-day average."); return; }
    setWordsBusy(true); setRulesNote(null);
    try {
      const out = await buildIdea(words.trim(), undefined, { allIndicators: me ? undefined : undefined });
      if (!out.built) { setRulesNote(out.note || "Those words made no rules."); return; }
      const got = out.built.strategy.entry.slice(0, CUSTOM_RULES);
      if (!got.length) { setRulesNote("Those words made no entry rules. Say when the stock should match."); return; }
      setConds(got); setMineId(null);
      setRulesNote(out.built.strategy.entry.length > CUSTOM_RULES ? `Only the first ${CUSTOM_RULES} rules are kept.` : null);
    } catch (e) { setRulesNote((e as Error).message); } finally { setWordsBusy(false); }
  };
  const saveMine = async () => {
    if (!mineName.trim()) { setRulesNote("Give the scan a name to keep it."); return; }
    try {
      const r = await api<{ items: SavedCustom[] }>("/research/scan/custom", { method: "PUT", body: { name: mineName.trim(), region, rules: conds, within, id: mineId ?? undefined } });
      setMine(r.items); setRulesNote(null); notify(`Kept “${mineName.trim()}”.`);
      if (!mineId) setMineId(r.items[r.items.length - 1]?.id ?? null);
    } catch (e) { if (e instanceof Error && e.message) setRulesNote(e.message); else fail(e); }
  };
  const dropMine = async (id: string) => {
    try { const r = await api<{ items: SavedCustom[] }>(`/research/scan/custom/${id}`, { method: "DELETE" }); setMine(r.items); if (mineId === id) { setMineId(null); setMineName(""); } } catch (e) { fail(e); }
  };
  const loadMine = (id: string) => {
    const x = mine.find((m) => m.id === id);
    if (!x) { setMineId(null); return; }
    setConds(x.rules); setWithin(x.within); setMineName(x.name); setMineId(x.id); setRulesNote(null); drop();
    if (x.region !== region) setRegion(x.region);
  };
  const toggleAlerts = async () => {
    if (!sets) return;
    try {
      const r = await api<{ alerts: boolean; channels?: string[] }>("/research/scan/alerts", { method: "PUT", body: { on: !sets.alerts } });
      setSets({ ...sets, alerts: r.alerts, channels: r.channels ?? sets.channels });
      // said both ways, and that it can't reach anyone yet when no phone, Telegram or email is set up (DE-008)
      const none = r.alerts && r.channels && r.channels.length === 0;
      notify(r.alerts ? (none ? "Stage 2 + Supertrend alert on. Set up a phone, Telegram or a confirmed email in Settings for it to reach you."
        : "Stage 2 + Supertrend alert on: a message after each close when a watchlist stock newly meets both.") : "Stage 2 + Supertrend alert off.");
    } catch (e) { fail(e); }
  };
  const testIt = async () => {
    if (!out || out.kind !== "st_s2" || !sets) return;
    const members = out.rows.map((r) => ({ id: r.id, symbol: r.symbol }));
    if (members.length < 2) { notify("A group test needs at least two stocks."); return; }
    try {
      const nb = await api<{ id: string }>("/notebooks", { method: "POST", body: {
        name: `Stage 2 + Supertrend on ${out.name}`.slice(0, 80), question: "Does Stage 2 + Supertrend work on this group?",
        strategy: sets.template, group: { id: setId, name: out.name.slice(0, 60), market: region, members: members.slice(0, 50), maxOpen: 5 } } });
      await refreshNotebooks();
      nav(`/n/${nb.id}`);
    } catch (e) { fail(e); }
  };

  const cur = sets?.sets.find((s) => s.id === setId);
  const emptyWatch = !!cur && cur.id === "watchlist" && !cur.count;
  const notRead = !!cur && !!cur.stored && !cur.count;
  const st2 = out?.kind === "st_s2" ? out : null;
  const preset = out?.kind === "preset" ? out : null;
  const rows = (st2?.rows ?? []).filter((r) => !only || r.signal === "fresh" || r.signal === "st_s2");
  const link = (symbol: string) => `/research/${region}/${encodeURIComponent(symbol)}`;
  return (
    <div className="k-page">
      <PageHeader eyebrow={eyebrowOf("/research/scan")} title="Trend scan"
        lede="Which stocks match a chart rule right now. Each match is a fact about the chart on a date, not advice."
        asOf={dateOnceIn(!busy, preset?.as_of)} asOfTz={marketTz(region)} info="The rules: Stage 2 with the Supertrend up, a 52-week high breakout, a golden cross, an RSI bounce, a volume surge, a Bollinger squeeze breakout, a stock near its 52-week low, or a pullback in an uptrend. Or build your own from up to five rules." infoLabel="Which rules" />
      {setsFailed && <div className="k-toolbar"><RegionSwitch region={region} setRegion={setRegion} /></div>}
      {!pro && me && <PlanNote>The trend scans and the Stage 2 + Supertrend alert are on the Basic plan.</PlanNote>}
      {setsFailed ? <Card><ErrorState title="The groups to scan couldn't be loaded" action={{ label: "Try again", onClick: () => setSetsTry((n) => n + 1) }}>They couldn't be read just now.</ErrorState></Card> : <Card>
        <CardHead title="Scan a group" />
        {/* FORMS SWEEP (site89b, the Search filings form's layout of site87): the market toggle floated above the card and Scan sat small and
            alone at the bottom left under a full-width box. One form: its top row is the market, the group and Scan, their boxes on one line;
            then the chart rule, its rules, and the alert; on a phone one column, the rules filling each line */}
        <form className="k-sform" aria-label="Scan a group" onSubmit={runScan}>
          <div className="k-sform-row k-sform-top">
            <div className="k-sform-market"><span className="k-sform-lab" aria-hidden="true">Market</span><RegionSwitch region={region} setRegion={setRegion} /></div>
            <Field label="Group to scan">
              {(id) => <Select id={id} value={setId} onChange={chooseSet}
                options={(sets?.sets ?? []).map((s) => ({ value: s.id, label: custom && s.stored ? `${s.name} (ready-made scans only)` : s.stored && !s.count ? `${s.name} (read after the close)` : `${s.name} (${s.count}${!s.stored && s.as_of ? `, list of ${s.as_of}` : ""})`, disabled: ((s.id === "watchlist" || !!s.stored) && !s.count) || (custom && !!s.stored) }))} />}
            </Field>
            <button className="btn k-sform-go" disabled={busy || !pro || !cur?.count}>{busy ? scanningText(cur?.count) : "Scan"}</button>
          </div>
          <FieldGroup label="Chart rule" info={<>Each scan is a short list of chart rules, all of which must hold. Pick one to read its rules below.</>}>
            <ChipBar label="Scan rule sets" wrap value={scan.id} onChange={pickScan} options={scans.map((s) => ({ value: s.id, label: s.name }))} />
          </FieldGroup>
          {custom && (
            <div className="k-field wide" data-testid="scan-custom">
              <p className="k-small">Write your own chart rules. Every rule must hold, and a stock matches when they all held on any of the last few candles. Click a word in a rule to change it.</p>
              <ConditionList conds={conds} onChange={(c) => { setConds(c); setMineId(null); }} max={CUSTOM_RULES} />
              <Field label="Counts as a match when the rules held on">
                {(id) => <Select id={id} label="Counts as a match when the rules held on" value={within} onChange={(v) => setWithin(Number(v))}
                  options={Array.from({ length: CUSTOM_WITHIN }, (_, i) => ({ value: i + 1, label: i === 0 ? "the latest candle" : `any of the last ${i + 1} candles` }))} />}
              </Field>
              <Field label="Or describe it in words" hint="Read into rules by the same builder as a notebook's. It counts as one of your AI builds, and you can edit the rules after.">
                {(id, tie) => (
                  <div className="k-row ts-words">
                    <input id={id} {...tie} className="k-input" value={words} maxLength={300} placeholder="Like: volume above twice its 20-day average and the price above yesterday's"
                      onChange={(e) => setWords(e.target.value)} />
                    <button type="button" className="btn quiet sm" disabled={wordsBusy} onClick={() => void buildWords()}>{wordsBusy ? "Reading…" : "Make rules"}</button>
                  </div>)}
              </Field>
              {rulesNote && <p className="k-field-msg bad" role="alert" data-testid="custom-error">{rulesNote}</p>}
              <div className="k-row">
                <Field label="Keep this scan as" hint={`You can keep up to 10. Pick one below to run it again.`}>
                  {(id) => <input id={id} className="k-input" value={mineName} maxLength={60} placeholder="Like: Volume breakout" onChange={(e) => setMineName(e.target.value)} />}
                </Field>
                <button type="button" className="btn quiet sm" disabled={!pro} onClick={() => void saveMine()}>{mineId ? "Update" : "Keep it"}</button>
              </div>
              {mine.length > 0 && (
                <DataTable label="Your scans" rows={mine} rowKey={(m) => m.id} stack={false}
                  columns={[{ key: "n", header: "Your scans", rowHeader: true, cell: (m) => <button type="button" className="link link-btn" aria-pressed={mineId === m.id} onClick={() => loadMine(m.id)}>{m.name}</button> },
                    { key: "r", header: "Rules", cell: (m) => `${m.rules.length} rule${m.rules.length === 1 ? "" : "s"}, ${m.within === 1 ? "latest candle" : `last ${m.within} candles`}` },
                    { key: "m", header: "Market", cell: (m) => (m.region === "US" ? "US" : "India") },
                    { key: "x", header: "", action: true, cell: (m) => <button type="button" className="btn quiet sm" aria-label={`Delete ${m.name}`} onClick={() => setDropping(m)}>Delete</button> }]} />
              )}
            </div>
          )}
          {scan.text && (
            <div className="k-field wide" data-testid="scan-rule">
              <p className="k-small">{scan.text}</p>
              {scan.rules.length > 0 && <p className="k-note">Rules: {scan.rules.join("; ")}. {scan.within === 1 ? "Counts as a match when it held on the latest candle." : `Counts as a match when it held on any of the last ${scan.within} candles.`}</p>}
            </div>
          )}
          {sets && scan.id === "st_s2" && (
            <div className="k-sform-foot">
              <CheckField checked={sets.alerts} disabled={!pro} onChange={toggleAlerts}
                label={<>Alert me after each close when a watchlist stock newly meets both (Stage 2 + Supertrend)
                  <Info>{"Checked once a day after the market closes, for the stocks in your watchlist. Sent by phone notification, Telegram or email, whichever you set up in Settings."}</Info></>} />
            </div>
          )}
          {sets && scan.id === "st_s2" && sets.alerts && sets.channels && sets.channels.length === 0 && (
            <p className="k-note k-field wide" data-testid="scan-alert-nowhere">The alert is on, but nothing is set up to reach you: add a phone, Telegram or a confirmed email in <Link className="link" to="/settings#notifications">Settings</Link>.</p>
          )}
        </form>
      </Card>}
      {emptyWatch && <Card compact><EmptyState title={`Your ${REGION_NAME[region]} watchlist is empty`} action={{ label: "Find a company", to: `/research?region=${region}` }}>Press Watch on company pages to add stocks, or scan a ready-made group.</EmptyState></Card>}
      {notRead && <Card compact><EmptyState title={`${cur?.name} hasn't been read yet`}>This group is worked out once a day after the market closes. Scan a smaller group meanwhile.</EmptyState></Card>}
      {scanErr && !busy && <ErrorState title="The scan didn't run" action={scanOffline ? undefined : { label: "Try again", onClick: () => void runScan() }}>{scanErr}</ErrorState>}
      {/* (VR1-101: no "Pick a scan and a group, then press Scan" line: the card above says it) */}
      {busy && <Card><p className="k-small k-muted" role="status" data-testid="scan-progress"><ScanElapsed count={cur?.count} /></p><SlowFirstScan /><Skeleton label="Reading each stock's daily chart" lines={4} /></Card>}
      {preset && !busy && (
        <Card>
          <CardHead title={`${preset.scan_name}: ${preset.name}`} info={preset.stored
            ? `Worked out once a day after the close from each stock's daily candles${preset.updated_at ? `; last read ${asOf(preset.updated_at, { tz: marketTz(region) })}` : ""}.`
            : "Read now from each stock's daily candles."} />
          <StatRow>
            <Stat label="Match the rule" value={String(preset.matches)} note={preset.as_of ? `as of ${asOf(preset.as_of, { tz: marketTz(region) })}` : undefined} />
            <Stat label="Stocks checked" value={preset.asked && preset.asked > preset.checked ? `${preset.checked} of ${preset.asked}` : String(preset.checked)}
              note={`${preset.stored ? "read after the close" : "read just now"}${preset.asked && preset.asked > preset.checked ? ` · ${preset.asked - preset.checked} skipped, named below` : ""}`} />
          </StatRow>
          {preset.rules && <p className="k-note" data-testid="custom-rules-said">Rules: {preset.rules.join("; ")}. {preset.within === 1 ? "A match is a stock where they held on the latest candle." : `A match is a stock where they held on any of the last ${preset.within} candles.`}</p>}
          {preset.basis === "whole_session" && <p className="k-note" data-testid="scan-whole-session">The session is still going. A volume rule holds a whole day's volume against an average, so it is judged on the last whole session; today's volume so far is not compared.</p>}
          {preset.live && !preset.basis && <p className="k-note" data-testid="scan-live-note">The session is still going: each price is the last price so far, not a close.</p>}
          {(() => {
            // LIVE14B-009: the special-sessions bracket said once under the table, its mark on each row it applies to
            const said = scanNotes(preset.rows.map((r) => r.detail));
            const rows = preset.rows.map((r, i) => ({ ...r, detail: said.details[i] ?? r.detail }));
            return <>
          <DataTable csv={`scan ${preset.name}`} stack label={`${preset.name}: ${preset.scan_name}`} rows={rows} rowKey={(r) => r.symbol} empty="No stock matches this rule right now."
            columns={[
              { key: "s", header: "Stock", rowHeader: true, wrap: true, cell: (r) => (
                <><Link className="link" to={link(r.symbol)}><b>{r.symbol}</b></Link>
                  {r.name && r.name !== r.symbol && <span className="k-sub-line">{r.name}</span>}</>) },   // (no "Deep dive →" under every row: the name is the link, LIVE1A-032)
              { key: "p", header: "Price", numeric: true, cell: (r) => (
                <>{price(r.price, r.currency ?? (region === "IN" ? "INR" : "USD"))}{r.chg != null && <span className="k-sub-line"><Delta value={r.chg}>{pct(r.chg, 2)}</Delta></span>}</>) },
              { key: "m", header: preset.scan === CUSTOM_ID ? "Matches your rules" : `Matches ${scan.name.toLowerCase()}`, wrap: true, lead: true, cell: (r) => <>{asOf(r.day)}<span className="k-sub-line">{sessions(r.days_ago, preset.basis ? "whole" : preset.live ? "live" : undefined)}</span></> },
              { key: "d", header: "The numbers", wrap: true, cell: (r) => r.detail || "–" },
            ]} />
          {said.notes.map((n, i) => <p key={n} className="k-note" data-testid="scan-sessions-note">{MARKS[i]} {n}</p>)}
            </>;
          })()}
          {preset.matches > preset.rows.length && <p className="k-note">Showing the first {preset.rows.length} of {preset.matches.toLocaleString("en-IN")} matches, the most recent first.</p>}
          {(preset.missing.length > 0 || preset.problems.length > 0) && <p className="k-note">Skipped: {[...preset.missing, ...preset.problems].join(" · ")}</p>}
        </Card>
      )}
      {st2 && !busy && (
        <Card>
          <CardHead title={st2.name} actions={<>
            <CheckField label="Only Stage 2 + Supertrend" checked={only} onChange={setOnly} />
            <button className="btn quiet sm" onClick={testIt}>Backtest Stage 2 + Supertrend on this group</button></>} />
          {(() => {
            // the session the prices are of: "Last close, 9 Oct", or still settling just after the close (R13-005, R13-007)
            const m = markets.find((x) => x.id === region);
            const today = new Date().toLocaleDateString("en-CA", { timeZone: marketTz(region) });
            const shut = sessionClosed(st2.price_day, today, !!m && marketState(m).open);
            const label = shut || st2.settling ? closeLabel(st2.price_day, { settling: st2.settling, dayText: (d) => fmtDate(d, { year: false }) }) : null;
            return label && <p className="k-note" data-testid="scan-price-day">Prices: {label}{st2.stored && st2.updated_at ? ` · worked out after the close, ${asOf(st2.updated_at, { tz: marketTz(region) })}` : ""}</p>;
          })()}
          {st2.last_close && <p className="k-note" data-testid="scan-last-close">{REGION_NAME[region]}'s live market data is offline, so this scan read each stock's daily candles up to the last close{st2.price_day ? `, ${fmtDate(st2.price_day, { year: false })}` : ""}.</p>}
          <StatRow>
            {st2.counts.fresh == null
              ? <Stat label="In Stage 2 + Supertrend" value={String(st2.matches ?? st2.rows.length)} note="the fresh and already split comes with the next close's run" />
              : <>
                <Stat label="Fresh Stage 2 + Supertrend" value={String(st2.counts.fresh)} note={`Supertrend turned up in the last ${sets?.fresh_days ?? 5} days`} />
                <Stat label="Already in Stage 2 + Supertrend" value={String(st2.counts.st_s2 ?? 0)} />
              </>}
            {st2.counts.stage2 != null && <Stat label="In Stage 2 only" value={String(st2.counts.stage2)} />}
            <Stat label="Stocks checked" value={(st2.checked ?? (st2.rows.length + st2.problems.length + st2.missing.length)).toLocaleString("en-IN")}
              note={st2.stored ? "read after the close; matches only are kept" : st2.problems.length + st2.missing.length ? `${st2.problems.length + st2.missing.length} skipped, named below` : "read just now"} />
          </StatRow>
          <DataTable csv={`scan ${st2.name}`} stack label={`${st2.name}: stage and Supertrend`} rows={rows} rowKey={(r) => r.id} empty="Nothing matches right now."
            columns={[
              { key: "s", header: "Stock", rowHeader: true, wrap: true, cell: (r) => (
                <><Link className="link" to={link(r.symbol)}><b>{r.symbol}</b></Link>
                  {r.name && r.name !== r.symbol && <span className="k-sub-line">{r.name}</span>}</>) },   // (no "Deep dive →" under every row: the name is the link, LIVE1A-032)
              { key: "p", header: "Price", numeric: true, cell: (r) => (
                <>{price(r.price, r.currency ?? (region === "IN" ? "INR" : "USD"))}{r.chg != null && <span className="k-sub-line"><Delta value={r.chg}>{pct(r.chg, 2)}</Delta></span>}</>) },
              { key: "st", header: "Stage", info: STAGES_EXPLAINED, cell: (r) => <>{r.stage ? STAGE_NAME[r.stage] : "–"}{r.stage_days ? <span className="k-sub-line">{stageDaysText(r.stage_days, r.stage_capped)}</span> : null}</> },
              { key: "sp", header: "Supertrend", cell: (r) => <>{r.st_up ? "Up" : "Down"}{r.st_days != null && <span className="k-sub-line">for {days(r.st_days)}</span>}</> },
              { key: "sg", header: "Signal", lead: true, cell: (r) => (r.signal ? <Badge tone={SIGNAL[r.signal][0]} dot={false}>{SIGNAL[r.signal][1]}</Badge> : <span className="k-muted">–</span>) },
            ]} />
          {(st2.missing.length > 0 || st2.problems.length > 0) && <p className="k-note">Skipped: {[...st2.missing, ...st2.problems].join(" · ")}</p>}
        </Card>
      )}
      <p className="k-note inv-text">
        {/* (VR1-101: "a match says the rule held" is the card's own Rules line, so the footnote doesn't say it twice) */}
        {/* (VR3-004: the scan's sentence and its Rules line already give the 150-day average, Supertrend 10 and 3×; only what they leave out is here) */}
        {scan.id === "st_s2" ? "A rising average is one whose 20-day slope is up. " : ""}
        Past signals don't predict future returns, and nothing here is investment advice.
      </p>
      {dropping && <ConfirmDialog title={`Delete "${dropping.name}"?`} confirmLabel="Delete scan" onClose={() => setDropping(null)}
        onConfirm={() => { const id = dropping.id; setDropping(null); void dropMine(id); }}>
        Its rules go with it. This can't be undone.
      </ConfirmDialog>}
    </div>
  );
}

interface RotationOut {
  name: string; market: Region; benchmark: string; interval: "weekly" | "daily"; tail: number;
  rows: RotationRow[]; skipped: string[]; as_of: string | null; parent: { symbol: string; name: string } | null;
  /** the last answer, kept while the market's data is offline (nights and weekends) */
  kept?: boolean;
  /** an older copy served while the chart is worked out again to the latest close (LIVE12A-003): the page reads it again shortly */
  updating?: boolean;
}

/** How soon, and how many times, a chart served while it is being brought to the latest close is read again (LIVE12A-003). */
export const ROTATION_RECHECK_MS = 8000;
export const ROTATION_RECHECKS = 6;

/** The four quadrants, said once behind the table's (i) (they were four run-on sentences above the chart). */
export const QUADRANT_INFO = "Leading: stronger than the benchmark and still gaining. Improving: weaker, but picking up. Weakening: stronger, but losing pace. Lagging: weaker and still slipping. Most move clockwise through the four.";

/** What the Strength and Momentum numbers are in (DE-019: "100 = its usual level" read as a percentage). */
export const ROTATION_UNITS = "Not a percentage. 100 is the ratio's own average of the last 14 candles; each point above or below is one usual swing (a standard deviation) of that ratio. 102.79 is about 2.8 swings above its average.";

const ARROW = (deg: number | null) => deg == null ? "–" : ["→", "↗", "↑", "↖", "←", "↙", "↓", "↘"][Math.round(((deg + 360) % 360) / 45) % 8];

/** Sector rotation: two whole views under one switch (Release 241, owner): every company of each sector in rows, and the rotation map with its trails, its
 * table and its ticks. The rows open first; an address that names a set, a candle size or a trail is the map's. */
export function RotationPage() {
  const [region, setRegion] = useRegion();
  const [params, setParams] = useSearchParams();
  const [kept, setKept] = usePersisted<string | null>("stratlab.view.sectors.which", null);
  const asked = params.get("view");
  const map = asked === "map" || (asked !== "rows" && (["set", "iv", "trail", "from"].some((k) => params.has(k)) || kept === "map"));
  const show = (v: string) => {
    setKept(v);
    setParams((p) => { const n = new URLSearchParams(p); n.set("view", v); if (v === "rows") for (const k of ["set", "iv", "trail", "from"]) n.delete(k); return n; }, { replace: true, preventScrollReset: true });
  };
  // the map's own address may be plain (every setting at its default): it says which view it is, so a change of setting never leaves it
  useEffect(() => { if (map && asked !== "map") setParams((p) => { const n = new URLSearchParams(p); n.set("view", "map"); return n; }, { replace: true, preventScrollReset: true }); }, [map, asked, setParams]);
  const [day, setDay] = useState<string | null>(null);
  const top = <span data-testid="rot-top"><Seg label="View" value={map ? "map" : "rows"} onChange={show} options={[{ value: "rows", label: "Every company" }, { value: "map", label: "Rotation map" }]} /></span>;
  if (map) return <RotationMap region={region} setRegion={setRegion} top={top} />;
  return (
    <div className="k-page">
      <CalmHead eyebrow={eyebrowOf("/research/rotation")} title="Sector rotation" asOf={day} asOfPending={!day} asOfLabel="Closes up to" asOfTz={marketTz(region)}>
        {top}<RegionSwitch region={region} setRegion={(r) => setRegion(r, (q) => { for (const k of ["u", "min", "sec", "q"]) q.delete(k); })} />
      </CalmHead>
      <SectorRows key={region} region={region} onDay={setDay} />
    </div>
  );
}

function RotationMap({ region, setRegion, top }: { region: Region; setRegion: ReturnType<typeof useRegion>[1]; top: ReactNode }) {
  const { fail, markets } = useApp();
  const now = useMinute();
  // the group (or the sector drilled into), the candle size and the trail are kept in the address (replaced, not
  // pushed), so Back from a stock returns to the same chart (review 5c)
  const [params, setParams] = useSearchParams();
  const [start] = useState(() => rotationFromQuery(params));
  const [sets, setSets] = useState<ScanSets | null>(null);
  const [setId, setSetId] = useState(start.set);
  const [backTo, setBackTo] = useState<string | null>(start.from);  // the set a sector's stocks were opened from
  const [interval, setIv] = useState<"weekly" | "daily">(start.interval);
  const [tail, setTail] = useState(start.tail);
  const [askTail, setAskTail] = useState(start.tail);
  const [picked, setPicked] = useState<Set<string> | null>(null);   // null = the default set (main sectors)
  const [focus, setFocus] = useState<string | null>(null);          // the slider settles before it asks the server
  const [quad, setQuad] = useState<Quadrant | "all">("all");          // the table's filter, with each quadrant's count (MOOD-1)
  const [sort, setSort] = useState<{ key: string; desc: boolean } | null>(null);
  const [out, setOut] = useState<RotationOut | null>(null);
  const [busy, setBusy] = useState(false);
  const [tries, setTries] = useState(0);
  const [failed, setFailed] = useState<string | null>(null);
  // a trail of N weeks is N + 1 points (DE-018); a copy kept before that has N
  const [step, animate] = useAnimate(out ? Math.max(1, ...out.rows.map((r) => r.points.length)) : tail);

  useEffect(() => {
    api<ScanSets>(`/research/scan/sets?region=${region}`).then(setSets).catch(fail);
  }, [region, fail]);

  useEffect(() => {
    const t = window.setTimeout(() => setAskTail(tail), 250);
    return () => window.clearTimeout(t);
  }, [tail]);

  // a read that takes a while says so (R66-002: 13 s of skeleton on the first view after the close, the day's closes being
  // read for every member before the answer is kept)
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    let live = true;
    setBusy(true); setFailed(null); setSlow(false);
    const late = window.setTimeout(() => { if (live) setSlow(true); }, ROTATION_SLOW_MS);
    api<RotationOut>(`/research/rotation?region=${region}&set=${encodeURIComponent(setId)}&interval=${interval}&tail=${askTail}`)
      .then((r) => { if (live) setOut(r); }).catch((e) => { if (live) { setOut(null); setFailed((e as Error).message); } })
      .finally(() => { window.clearTimeout(late); if (live) { setBusy(false); setSlow(false); } });
    return () => { live = false; window.clearTimeout(late); };
  }, [region, setId, interval, askTail, tries]);

  // LIVE12A-003: an older copy came while the chart is brought to the latest close: read it again quietly until the new one is in
  const [rechecks, setRechecks] = useState(0);
  useEffect(() => { setRechecks(0); }, [region, setId, interval, askTail, tries]);
  useEffect(() => {
    if (!out?.updating || rechecks >= ROTATION_RECHECKS) return;
    let live = true;
    const t = window.setTimeout(() => {
      api<RotationOut>(`/research/rotation?region=${region}&set=${encodeURIComponent(setId)}&interval=${interval}&tail=${askTail}`)
        .then((r) => { if (live) { setOut(r); setRechecks((n) => n + 1); } }).catch(() => { if (live) setRechecks(ROTATION_RECHECKS); });
    }, ROTATION_RECHECK_MS);
    return () => { live = false; window.clearTimeout(t); };
  }, [out, rechecks, region, setId, interval, askTail]);

  useEffect(() => { setPicked(null); setMost(null); setFocus(null); setQuad("all"); }, [region, setId]);
  useEffect(() => {
    const next = withParams(params, rotationQuery({ set: setId, from: backTo, interval, tail: askTail }));
    if (next !== params) setParams(next, { replace: true });
  }, [setId, backTo, interval, askTail, params, setParams]);

  const groups = (sets?.sets ?? []).filter((s) => s.count >= 2);
  const indexSets = sets?.rotation_sets ?? [{ id: "sectors", name: region === "IN" ? "NSE sector indices" : "S&P 500 sectors" }];
  const isIndex = indexSets.some((x) => x.id === setId);
  const drilled = setId.startsWith("sector:");
  const openStocks = (r: RotationRow) => { setBackTo(setId); setSetId(`sector:${r.symbol}`); };
  const all = out?.rows ?? [];
  // the chart opens on the main sectors, and when they are more than six, the five furthest from the centre: twelve trails criss-crossed into a
  // tangle nobody could follow (LIVE1A-034). The table ticks more.
  const mainRows = all.filter((r) => r.core !== false);
  const far = (r: RotationRow) => Math.hypot(r.x - 100, r.y - 100);
  const defaultIds = new Set((mainRows.length > 6 ? [...mainRows].sort((a, b) => far(b) - far(a)).slice(0, 5) : mainRows).map((r) => r.id));
  const isOn = (r: RotationRow) => (picked ? picked.has(r.id) : defaultIds.has(r.id));
  const rows = all.filter(isOn);
  // what is drawn, as one choice over the chart: the main ones, every one, none, the reader's own number of the furthest out, or the table's own ticks
  const [most, setMost] = useState<string | null>(null);
  const drawnAs = picked === null ? "main" : most ?? (picked.size === 0 ? "none" : rows.length === all.length ? "all" : "own");
  const drawThese = (x: string) => {
    const n = parseCustom(x);
    setMost(n?.kind === "number" ? x : null);
    if (n?.kind === "number") setPicked(new Set([...all].sort((a, b) => far(b) - far(a)).slice(0, n.n).map((r) => r.id)));
    else if (x !== "own") setPicked(x === "main" ? null : new Set(x === "all" ? all.map((r) => r.id) : []));
    if (x === "none") setFocus(null);
  };
  const toggle = (r: RotationRow) => {
    setMost(null);
    const next = new Set(all.filter(isOn).map((x) => x.id));
    if (next.has(r.id)) { next.delete(r.id); if (focus === r.id) setFocus(null); } else next.add(r.id);
    setPicked(next);
  };
  // the table's own counts, which add up to every one in the set (no "and 7 more": every one is a row)
  const counts = Object.fromEntries(QUADRANTS.map((q) => [q.id, all.filter((r) => r.quadrant === q.id).length])) as Record<Quadrant, number>;
  const entered = (r: RotationRow) => r.quadrant === "leading" && !!r.moved && r.moved !== "leading";
  const unit = interval === "weekly" ? "week" : "day";
  const ago = out ? `${out.tail} ${unit}${out.tail === 1 ? "" : "s"} ago` : "";
  // just after the US close the last candle is today's provisional close, as the company pages and tiles say (R89-002)
  const provisional = region === "US" && !!out?.as_of && out.as_of.slice(0, 10) === dayIn(now, marketTz("US"))
    && usSettling(markets.find((m) => m.id === "US"), new Date(now));
  const listed = all.filter((r) => quad === "all" || r.quadrant === quad);
  const qOrder = (r: RotationRow) => QUADRANTS.findIndex((x) => x.id === r.quadrant);
  const by: Record<string, (r: RotationRow) => number | string | null> = { n: (r) => r.name.toLowerCase(), q: qOrder, x: (r) => r.x, y: (r) => r.y, w1: (r) => r.ret?.w1 ?? null, m1: (r) => r.ret?.m1 ?? null, m3: (r) => r.ret?.m3 ?? null };
  const rowsShown = !sort ? listed : [...listed].sort((a, b) => {
    const f = by[sort.key], x = f(a), y = f(b);
    if (x == null || y == null) return x == null ? (y == null ? 0 : 1) : -1;          // no value goes last, either way
    return (x < y ? -1 : x > y ? 1 : 0) * (sort.desc ? -1 : 1);
  });
  const onSort = (key: string) => setSort((cur) => (cur?.key === key ? (cur.desc ? null : { key, desc: true }) : { key, desc: key !== "n" && key !== "q" }));
  // the table's "select all" (owner, 5 Nov): ticks or clears every row the quadrant filter shows, leaving the others as they are
  const shownOn = listed.filter(isOn).length;
  const tickShown = (on: boolean) => {
    setMost(null);
    const next = new Set(all.filter(isOn).map((x) => x.id));
    for (const r of listed) { if (on) next.add(r.id); else next.delete(r.id); }
    if (!on && focus && !next.has(focus)) setFocus(null);
    setPicked(next);
  };
  const quadName = quad === "all" ? "" : ` ${QUADRANTS.find((x) => x.id === quad)?.name ?? ""}`;
  // a new set (or candle size or trail) on its way: the chart and the table dim under the kit's loading bar instead of standing as they were
  const stale = busy && !!out;
  const cols: Column<RotationRow>[] = [
      { key: "n", header: isIndex ? "Index" : "Stock", rowHeader: true, wrap: true, sortable: true, cell: (r) => (isIndex
        ? <span className="rot-name"><label className="k-tap"><input type="checkbox" checked={isOn(r)} onChange={() => toggle(r)} aria-label={`Show ${r.name} on the chart`} /></label>
            <span>{isOn(r) ? <button className="link" onClick={() => setFocus(focus === r.id ? null : r.id)}>{r.name}</button> : r.name}
              {/* under the name, not beside it: a button in every row made the table wider than its card and the 3M column went off the edge */}
              {/* LIVE4-011: an index without a stocks list has nothing under its name; the note under the table says so once ("No stocks list" ×13) */}
              {(r.stocks ?? 0) > 0 && <button className="link k-sub-line" onClick={() => openStocks(r)} title={`Its ${r.stocks} main stocks against the ${r.name} index`}>Stocks →</button>}</span></span>
        : <span className="rot-name"><label className="k-tap"><input type="checkbox" checked={isOn(r)} onChange={() => toggle(r)} aria-label={`Show ${r.name} on the chart`} /></label>
            <Link className="link" to={`/research/${region}/${encodeURIComponent(r.name)}`}>{r.name}</Link></span>) },
      // LIVE4-011: where it was a trail ago is a line under where it is now (it was a column of its own repeating "→ now", and the 3M
      // column ran past the card at 1440)
      { key: "q", header: "Quadrant", sortable: true, wrap: true, cell: (r) => (
        <span className="rot-quad"><QuadrantTag q={r.quadrant} />
          {r.moved && <span className="k-sub-line" data-testid="rot-was">{r.moved === r.quadrant ? `Same as ${ago}` : <>From {QUADRANTS.find((x) => x.id === r.moved)?.name ?? r.moved}, {ago}</>}</span>}
          {entered(r) && <Badge tone="ok">Entered Leading</Badge>}</span>) },
      { key: "x", header: "Strength", numeric: true, sortable: true, info: ROTATION_UNITS, cell: (r) => r.x.toFixed(2) },
      // its heading (the way the dot moved in the last step) is the arrow beside the momentum: a column of its own made the table wider than the page
      { key: "y", header: "Momentum", numeric: true, sortable: true, cell: (r) => <>{r.y.toFixed(2)} <span className="k-muted" title="The way it moved in the last step" aria-label={r.heading == null ? "no move" : `heading ${Math.round(r.heading)} degrees`}>{ARROW(r.heading)}</span></> },
      // LIVE5-008: a return over the benchmark's is a gap in percentage points ("+3.27 pts"), not a percent of anything
      ...(["w1", "m1", "m3"] as const).map((k) => ({ key: k, header: { w1: "1W, pts", m1: "1M, pts", m3: "3M, pts" }[k], csvHeader: { w1: "1W vs the benchmark (pts)", m1: "1M vs the benchmark (pts)", m3: "3M vs the benchmark (pts)" }[k],
        cardLabel: { w1: "1 week vs the benchmark, pts", m1: "1 month vs the benchmark, pts", m3: "3 months vs the benchmark, pts" }[k],
        numeric: true, sortable: true, csv: (r: RotationRow) => r.ret?.[k] ?? null, cell: (r: RotationRow) => (r.ret?.[k] == null ? "–" : <Delta value={r.ret[k]!}>{ptsText(r.ret[k]!)}</Delta>) })),
  ];
  return (
    <div className="k-page">
      <CalmHead eyebrow={eyebrowOf("/research/rotation")} title="Sector rotation" asOf={out?.as_of} asOfPending={!out && !failed}
        asOfLabel={provisional ? "Provisional closes (prints still settling) up to" : "Closes up to"} asOfTz={marketTz(region)}>
        {top}<RegionSwitch region={region} setRegion={(r) => { setRegion(r); setSetId("sectors"); setBackTo(null); }} />
      </CalmHead>
      <FilterBar label="What to show" end={<>
        {drilled && <button type="button" className="btn quiet sm" onClick={() => { setSetId(backTo ?? "sectors"); setBackTo(null); }}>Back to {indexSets.find((x) => x.id === (backTo ?? "sectors"))?.name ?? "sectors"}</button>}
        <button type="button" className="btn quiet sm" disabled={!out || busy || step !== null || (out?.tail ?? 1) < 2} onClick={animate}>{step !== null ? "Playing…" : "Animate"}</button></>}>
        <Pick label="What to compare" value={setId} onChange={(x) => { setSetId(x); setBackTo(null); }} options={[...indexSets.map((x) => ({ value: x.id, label: x.name, group: "Indices" })), ...groups.map((x) => ({ value: x.id, label: `${x.name} (${x.count})`, group: "Stocks" })),
          ...(drilled ? [{ value: setId, label: out?.name ?? "A sector's stocks", group: "Stocks" }] : [])]} />
        <Pick label="Candle size" value={interval} fallback="weekly" onChange={(x) => setIv(x as "weekly" | "daily")} options={[{ value: "weekly", label: "Weekly" }, { value: "daily", label: "Daily" }]} testId="rot-candle" />
        {/* every length the map can draw is on the slider, so it needs no "Custom…" */}
        <label className="rot-trail"><span className="viz-pick-k">Trail</span><Range label="Trail" min={1} max={12} value={tail} onChange={setTail} valueText={`${tail} ${unit}${tail === 1 ? "" : "s"}`} testId="rot-trail" /></label>
        {all.length > 0 && <Pick label="On the chart" value={drawnAs} fallback="main" onChange={drawThese} testId="rot-drawn" custom={{ kind: "number", unit: "furthest out", min: 1, max: all.length, step: 1 }}
          options={[{ value: "main", label: mainRows.length > 6 ? "The 5 furthest out" : isIndex ? "The main sectors" : "The main stocks" }, { value: "all", label: `All ${all.length}` }, { value: "none", label: "None" }, ...(drawnAs === "own" ? [{ value: "own", label: `${rows.length} ticked in the table` }] : [])]} />}
      </FilterBar>
      {failed && <ErrorState title="The rotation couldn't be worked out" action={{ label: "Try again", onClick: () => setTries((n) => n + 1) }}>{failed}</ErrorState>}
      {/* LIVE5-008: the chart's place is held while it is worked out (CLS 0.25: the chart and the header's date arrived and moved the page) */}
      {busy && !out && !failed && <Card><Skeleton label="Comparing each one with the market" lines={4} page />
        {slow && <p className="k-small k-muted" role="status" data-testid="rotation-slow">Still working: the first look after the close reads the day's closes for every member. It can take up to a minute, and the answer is kept for the next visit.</p>}</Card>}
      {out && (
        <ChartFrame title={`${out.name} vs ${out.benchmark}`} busy={stale ? "Comparing each one with the market" : undefined}
          // the four-box key under the title names the same four tags with their counts: the legend is only for a chart with no key (VR3-018)
          actions={rows.length > 0 ? undefined : <div className="rot-legend" role="group" aria-label="Legend">{QUADRANTS.map((q) => <span key={q.id} title={q.says}><QuadrantTag q={q.id} /></span>)}</div>}
          footer={all.length > 0 ? <p className="k-note">Each dot is where it is now; the faint line is where it came from. Hover or tap a dot, or a name in the table, to follow one. The ticks in the table choose what is drawn.</p> : undefined}>
          <div className="k-stack">
            <span className="k-small k-muted" data-testid="rot-count">{rows.length === all.length ? `All ${all.length}` : `${rows.length} of ${all.length}`} on the chart · {out.interval === "weekly" ? "weekly" : "daily"} closes{out.as_of ? ` to ${fmtDate(out.as_of)}` : ""}{step !== null ? ` · replaying ${step === 1 ? `from ${out.tail} ${unit}${out.tail === 1 ? "" : "s"} ago` : `${unit} ${step - 1} of ${out.tail}`}` : ""}{out.kept ? " · kept from the last close; it updates when the market reopens" : ""}{out.updating && !out.kept ? " · being brought to the latest close" : ""}</span>
            {rows.length === 0 ? <EmptyState title={all.length ? "Nothing is ticked" : "Not enough price history to draw this yet"}>{all.length ? "Choose what is on the chart above, or tick a few in the table below." : "It fills in as more closes are stored."}</EmptyState>
              : <RotationChart rows={rows} benchmark={out.benchmark} step={step} focus={focus} onFocus={setFocus} />}
            {picked === null && mainRows.length > 6 && rows.length > 0 && <p className="k-note" data-testid="rot-default-note">Drawn: the {rows.length} furthest from the centre of {mainRows.length} main {isIndex ? "indices" : "stocks"}. Tick more in the table below.</p>}
          </div>
        </ChartFrame>
      )}
      {/* the chart first (owner, 31 Oct: "the map should be up"), then the table of every one, a closed row with the same ticks (MOOD-1, the calm rule) */}
      {out && <Behind page="rotation" rows={[
        all.length > 0 && { id: "table", testId: "rot-table", name: isIndex ? "Every index" : "Every stock", count: all.length, what: "its quadrant, strength, momentum and its return against the benchmark; the ticks choose what the chart draws",
          csv: { name: "sector rotation", label: "Where each one stands", columns: cols, rows: rowsShown },
          body: () => (
            <BehindPart label="Where each one stands" testId={stale ? "rot-stale" : undefined}>
              <ChipBar label="Show quadrant" value={quad} onChange={(v) => setQuad(v as Quadrant | "all")}
                options={[{ value: "all", label: `All ${all.length}` }, ...QUADRANTS.map((x) => ({ value: x.id, label: `${x.name} ${counts[x.id]}` }))]} />
              <DataTable stack label="Where each one stands" rows={rowsShown} columns={cols}
                selectAll={{ on: shownOn === 0 ? false : shownOn === listed.length ? true : "mixed", set: tickShown,
                  label: `Show all ${listed.length}${quadName} on the chart` }} rowKey={(r) => r.id} rowAttrs={(r) => ({ className: focus === r.id ? "rot-row on" : "rot-row" })}
                sort={{ key: sort?.key ?? "", desc: sort?.desc ?? false, onSort }} empty="None in this quadrant." />
          <p className="k-note">1W, 1M and 3M: how much more (or less) each returned than {out.benchmark} over the last 5, 21 and 63 sessions, in percentage points (pts): a sector up 10.4% against the benchmark's 7.1% is +3.3 pts. Heading, the arrow beside Momentum, is the way its dot moved in the last {unit} (the trail's last step): → stronger, ← weaker, ↑ gaining pace, ↓ losing pace, and the diagonals both at once. {counts.leading + counts.improving + counts.weakening + counts.lagging === all.length ? `All ${all.length} are listed.` : ""}</p>
          {isIndex && (() => { const none = all.filter((r) => !(r.stocks ?? 0)).length; return none > 0
            ? <p className="k-note" data-testid="rot-no-stocks">{none === all.length ? `No list of main stocks is kept for these ${all.length} indices, so they have no Stocks → link.` : `${none} of these ${all.length} have no list of main stocks kept here, so no Stocks → link.`}</p> : null; })()}
          {out.skipped.length > 0 && <p className="k-note">Skipped (not enough history or not available): {out.skipped.join(" · ")}</p>}
            </BehindPart>) },
        { id: "made", name: "How these figures are made", what: "strength, momentum and the four quadrants", body: () => (
          <HowMade>
            <p>Where each sector (or stock) stands against the market, and which way it's moving. Right of centre = stronger than the benchmark; above centre = gaining pace.</p>
            <p>{QUADRANT_INFO}</p>
            <p>
        {drilled && out?.parent ? `Here each stock is measured against the ${out.parent.name} index itself, so Leading means it's beating its own sector. These are the sector's largest stocks, not its full official list. ` : ""}
        Strength: each one's price divided by {drilled && out?.parent ? `the ${out.parent.name} index` : region === "IN" ? "the Nifty 500" : "the S&P 500"}, against that ratio's own average of the last 14 {unit}s, counted in its usual {unit}-to-{unit} swings (standard deviations): 100 is the average, 101 one usual swing above it. So 102.79 means about 2.8 usual swings above its own average, not 2.79% stronger. Momentum: the same measure for the change in that strength. StratLab's own calculation.
            </p>
          </HowMade>) },
      ]} />}
      <p className="k-note">StratLab's own calculation. Where something sits today doesn't predict where it goes next, and nothing here is investment advice.</p>
    </div>
  );
}

interface FilingsOverview {
  rows: { symbol: string; summary: FilingSummary; flags: FilingItem[]; stale?: boolean; stored?: boolean; as_of?: string | null }[];
  problems: string[]; days: number; alerts: boolean; send_at: string;
  /** companies still being read when the answer went: asked again once, a few seconds later (DE-032) */
  reading?: string[];
}
/** How long the watchlist's red flags wait before asking again for the companies still being read. */
export const FILINGS_REREAD_MS = 6000;
interface AllItem { id: string; symbol: string; company: string | null; at: string; category: string; label: string; severity: "red" | "amber" | "info"; subject: string; url: string | null; copies?: number }
interface FlagType { id: string; label: string; severity: "red" | "amber"; count: number }
interface AllOut {
  region: Region; scope: "all" | "mine"; items: AllItem[]; total: number; page: number; pages: number; size: number; from: string; to: string; flag: string;
  companies: number; types: FlagType[]; as_of: string | null; updated_at: string | null; covers: string; note: string; watchlist: number | null;
}

const RANGES = [{ value: "7", label: "Last 7 days" }, { value: "30", label: "Last 30 days" }, { value: "90", label: "Last 90 days" }, { value: "365", label: "Last year" }];
const isoDay = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
const daysBack = (n: number) => { const d = new Date(); d.setDate(d.getDate() - n); return isoDay(d); };

/** India watchlist: each company's last 3 months in one card, with the evening message switch. */
function WatchlistFilings({ pro }: { pro: boolean }) {
  const { fail, notify } = useApp();
  const [data, setData] = useState<FilingsOverview | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [tries, setTries] = useState(0);

  const reread = useRef(false);
  useEffect(() => {
    if (!pro) return;
    setBusy(true); setError(null);
    api<FilingsOverview>("/research/filings").then(setData).catch((e) => setError((e as Error).message)).finally(() => setBusy(false));
  }, [pro, tries]);
  // the companies the exchange was slow on keep being read behind the answer: one more look picks them up (DE-032)
  useEffect(() => {
    if (!data?.reading?.length || reread.current) return;
    reread.current = true;
    const t = window.setTimeout(() => setTries((n) => n + 1), FILINGS_REREAD_MS);
    return () => window.clearTimeout(t);
  }, [data]);

  const toggleAlerts = async () => {
    if (!data) return;
    try {
      const r = await api<{ alerts: boolean }>("/research/filings/alerts", { method: "PUT", body: { on: !data.alerts } });
      setData({ ...data, alerts: r.alerts });
      notify(r.alerts ? `You'll get a message each evening (${data.send_at} IST) when a stock you hold or watch files a red flag.` : "Filing alerts off.");
    } catch (e) { fail(e); }
  };

  return (
    <>
      {data && (
        <Card>
          <CheckField checked={data.alerts} onChange={toggleAlerts}
            label={<>Message me each evening when a stock I hold or watch files a red flag or something to look closer at
              <Info>{`Checked once a day at ${data.send_at} IST, for the Indian stocks in your holdings and your watchlist. Sent by phone notification, Telegram or email, whichever you set up in Settings.`}</Info></>} />
        </Card>
      )}
      {busy && <Card><Skeleton label="Reading each company's filings" lines={4} /><p className="k-note">Every company is read at once and this takes a few seconds. One that is slow to answer is left out for now, and said so below.</p></Card>}
      {error && <ErrorState title="The filings couldn't be read" action={{ label: "Try again", onClick: () => setTries((n) => n + 1) }}>{error}</ErrorState>}
      {data && !busy && (data.rows.length === 0 && data.problems.length === 0
        ? <Card><EmptyState title="No Indian stocks held or watched yet" action={{ label: "Find a company", to: "/research?region=IN" }}>Add your holdings, or open a company and press Watch: their filings show up here.</EmptyState></Card>
        : (
          <>
            {data.rows.map((r) => (
              <Card key={r.symbol}>
                <CardHead title={<Link className="link" to={`/research/IN/${encodeURIComponent(r.symbol)}#filings`}>{r.symbol}</Link>}
                  actions={<>{r.stale && <Badge tone="plain">Last read, not refreshed</Badge>}{r.stored && <Badge tone="plain">From the evening's read{r.as_of ? ` (${asOf(r.as_of)})` : ""}</Badge>}<Link className="btn quiet sm" to={`/research/IN/${encodeURIComponent(r.symbol)}/deep`}>Deep dive →</Link></>} />
                {/* a row kept from the last good read says so before its counts: "0 red flags" under a company that was not read just now was a false all-clear (LIVE1A-039) */}
                {r.stale && <span className="k-small k-muted" data-testid="filings-not-refreshed">Not checked just now: the exchange's list didn't answer. What follows is from the last read, and may be missing newer filings.</span>}
                <SummaryLine s={r.summary} to={`/research/IN/${encodeURIComponent(r.symbol)}#filings`} rowsHaveFundRaise={!!r.summary.fund_raise_last && r.flags.some((i) => i.at.slice(0, 10) === r.summary.fund_raise_last!.slice(0, 10))} />
                {r.flags.length > 0 ? <div className="inv-rows">{r.flags.map((i) => <FilingRow key={i.id} i={i} />)}</div>
                  /* the summary above already says "0 red flags, 0 to look closer at": only a company whose list came back empty
                   * although it counted some says it here, so a clean card is not told twice (VR3-003) */
                  : r.summary.red + r.summary.amber > 0 && <span className="k-small k-muted">Nothing flagged in the last {data.days} days.</span>}
              </Card>
            ))}
            {data.problems.length > 0 && (() => {
              const shown = new Set(data.rows.filter((r) => r.stored).map((r) => r.symbol));
              const left = unreadSymbols(data.problems).filter((x) => !shown.has(x));
              return (
                <p className="k-note" data-testid="filings-unread">
                  {left.length > 0 && <>{unreadLine(left)} </>}
                  {shown.size > 0 && <>{[...shown].join(", ")}: the company's own list didn't answer just now, so {shown.size === 1 ? "its row shows" : "their rows show"} the red flags from the evening's read of every company. </>}
                  <button type="button" className="btn quiet sm" onClick={() => setTries((n) => n + 1)}>Try again</button></p>
              );
            })()}
          </>
        ))}
    </>
  );
}

/** The stored red-flag filings of every company (or the user's watchlist in the US), newest first, paged, with the type,
 * date and company filters. Everything in the address, so a filtered list can be shared. */
function AllFilings({ region, scope, pro }: { region: Region; scope: "all" | "mine"; pro: boolean }) {
  const [params, setParams] = useSearchParams();
  const [data, setData] = useState<AllOut | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [tries, setTries] = useState(0);
  const flag = params.get("flag") ?? "";
  const range = params.get("range") ?? "90";
  const frmP = params.get("frm") ?? "";
  const toP = params.get("to") ?? "";
  const qP = params.get("q") ?? "";
  const [text, setText] = useState(qP);
  // AUTO-LOAD (site87, owner: "why do we have double scrolls, then next page, worst UI"): one block sized to the screen, its rows scrolling
  // inside it, the server's next 25 asked for on their own as the reader nears its end; no Next page
  const [items, setItems] = useState<AllOut["items"]>([]);
  const [pageAt, setPageAt] = useState(1);
  const [loadingMore, setLoadingMore] = useState(false);

  const setParam = (changes: Record<string, string | null>, keepPage = false) => {
    const p = new URLSearchParams(params);
    for (const [k, v] of Object.entries(changes)) { if (v) p.set(k, v); else p.delete(k); }
    if (!keepPage && !("page" in changes)) p.delete("page");
    setParams(p, { replace: true });
  };
  useEffect(() => { if (!qP) setText(""); }, [qP]);          // the filters were reset (another market): so is the box
  useEffect(() => {
    const t = setTimeout(() => { if (text !== qP) setParam({ q: text.trim() || null }); }, 300);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [text]);

  const custom = range === "custom";
  const frm = custom ? frmP : daysBack(Number(range) || 90);
  const to = custom ? toP : "";
  useEffect(() => {
    if (!pro) return;
    let live = true;
    setError(null);
    const qs = new URLSearchParams({ region, scope, flag, frm, to, q: qP, page: "1", size: "25" });
    api<AllOut>(`/research/redflags?${qs}`).then((x) => { if (live) { setData(x); setItems(x.items); setPageAt(1); } }).catch((e) => live && setError((e as Error).message));
    return () => { live = false; };
  }, [pro, region, scope, flag, frm, to, qP, tries]);
  const filterKey = `${region}|${scope}|${flag}|${frm}|${to}|${qP}|${tries}`;
  // rel104: the scroll's end can fire twice before the busy state re-renders (CI asked for page 2 twice, then had no page 3): a ref holds the
  // load in flight and the page reached, so a second call while one runs asks for nothing
  const inFlight = useRef(false), pageRef = useRef(pageAt);
  pageRef.current = pageAt;
  const loadMore = () => {
    if (!data || inFlight.current || pageRef.current >= data.pages) return;
    const at = filterKey, next = pageRef.current + 1;
    inFlight.current = true;
    setLoadingMore(true);
    const qs = new URLSearchParams({ region, scope, flag, frm, to, q: qP, page: String(next), size: "25" });
    api<AllOut>(`/research/redflags?${qs}`)
      .then((x) => { if (at !== keyRef.current) return; setItems((cur) => { const seen = new Set(cur.map((r) => r.id)); return [...cur, ...x.items.filter((r) => !seen.has(r.id))]; }); pageRef.current = next; setPageAt(next); })
      .catch(() => undefined).finally(() => { inFlight.current = false; setLoadingMore(false); });
  };
  const keyRef = useRef(filterKey);
  keyRef.current = filterKey;

  if (!pro) return null;
  const noun = scope === "mine" ? "of your stocks" : "across companies";
  // R19: the filters as the address keeps them, and a name that says what they are ("India red flags · Pledges · Last 30 days")
  const saveParams = { region, view: scope, flag, range, frm: custom ? frmP : "", to: custom ? toP : "", q: qP.trim() };
  const flagName = flag ? flag.split(",").map((id) => data?.types.find((t) => t.id === id)?.label ?? id).join(", ") : "All types";
  const rangeName = custom ? `${frmP || "…"} to ${toP || "today"}` : RANGES.find((x) => x.value === range)?.label ?? `Last ${range} days`;
  const saveName = [`${REGION_NAME[region]} red flags`, flagName, rangeName, qP.trim()].filter(Boolean).join(" · ");
  return (
    <>
      <Card>
        <CardHead title={scope === "mine" ? "Your stocks' red flags" : "Red flags across companies"}
          info={data ? <>{data.covers}. {data.as_of ? `Read through ${asOf(data.as_of, { tz: marketTz(region) })}. ` : ""}Filings are read once a day in the evening, so today's may not be in yet.</> : undefined}
          actions={<SaveButton kind="filings" label="Save these filters" name={saveName} params={saveParams} snap={() => readSaved({ kind: "filings", params: saveParams })} />} />
        <FieldGroup label="Type of flag" wide>
          <ChipBar label="Flag types" value={flag} onChange={(v) => setParam({ flag: v || null })}
            options={[{ value: "", label: "All types" }, ...(data?.types ?? []).map((t) => ({ value: t.id, label: `${t.label} · ${t.count}` }))]} />
        </FieldGroup>
        <FieldGroup label="Dates" wide>
          <ChipBar label="Date range" value={range} onChange={(v) => setParam({ range: v === "90" ? null : v, frm: null, to: null })}
            options={[...RANGES, { value: "custom", label: "Pick dates" }]} />
        </FieldGroup>
        <FormGrid label="Filter the filings" onSubmit={(e) => e.preventDefault()}>
          {custom && <DateField label="From" value={frmP} max={isoDay(new Date())} onChange={(d) => setParam({ frm: d || null })} />}
          {custom && <DateField label="To" value={toP} max={isoDay(new Date())} onChange={(d) => setParam({ to: d || null })} />}
          <Field label="Find a company" optional placeholder={region === "IN" ? "Like RELIANCE or Tata" : "Like AAPL or Apple"} value={text}
            onChange={(e) => setText(e.target.value)} autoComplete="off" />
        </FormGrid>
      </Card>
      {error && <ErrorState title="The red flags couldn't be read" action={{ label: "Try again", onClick: () => setTries((n) => n + 1) }}>{error}</ErrorState>}
      {!data && !error && <Card><Skeleton label="Opening the stored filings" lines={4} /></Card>}
      {data && (
        scope === "mine" && data.watchlist === 0 ? (
          <Card><EmptyState title={`No ${REGION_NAME[region]} stocks yet`} action={{ label: "Find a company", to: `/research?region=${region}` }}>Open a company and press Watch, or add your holdings: their red flags show up here.</EmptyState></Card>
        ) : (
          <Card>
            <CardHead title={`${data.total.toLocaleString("en-IN")} filing${data.total === 1 ? "" : "s"} ${noun}`}
              actions={<span className="k-small k-muted">{data.companies.toLocaleString("en-IN")} compan{data.companies === 1 ? "y" : "ies"} · {asOf(data.from)} to {asOf(data.to)}</span>} />
            <DataTable csv="red-flag filings" stack label="Red-flag filings, newest first" rows={items} rowKey={(r) => r.id} empty="Nothing matches these filters."
              more={{ total: data.pages > pageAt ? Math.max(data.total, items.length + 1) : items.length, load: loadMore, busy: loadingMore, noun: "filings" }}
              columns={[
                { key: "d", header: "Filed", cell: (r) => asOf(r.at.slice(0, 10)) ?? "–" },
                { key: "c", header: "Company", rowHeader: true, wrap: true, cell: (r) => (
                  <><Link className="link" to={`/research/${region}/${encodeURIComponent(r.symbol)}#filings`}><b>{r.symbol}</b></Link>
                    {r.company && r.company !== r.symbol && <span className="k-sub-line">{r.company}</span>}</>) },
                { key: "f", header: "Flag", wrap: true, lead: true, cell: (r) => <Badge tone={r.severity === "red" ? "warn" : "plain"} dot={false}>{r.severity === "red" ? "⚑ " : ""}{r.label}</Badge> },
                { key: "s", header: "The filing", wrap: true, cell: (r) => (
                  <>{r.subject}{(r.copies ?? 1) > 1 && <span className="k-note"> · listed {r.copies} times by the exchange</span>}{r.url && <span className="k-sub-line"><a className="link" href={safeHref(r.url)} target="_blank" rel="noopener noreferrer">Open the filing ↗</a></span>}</>) },
              ]} />
          </Card>
        )
      )}
    </>
  );
}

export function FilingsPage() {
  const { me } = useApp();
  const pro = !!me?.plan_info?.features?.filings;
  // opens on the reader's own market (India for an India reader), not the market a company was last looked up in;
  // a market picked here stays in the address (R7O-003)
  const [region, setRegion] = useRegion(homeRegion());
  const [params, setParams] = useSearchParams();
  // which companies: the page's own choice in the address, else the account's (lib/companyScope: every company unless it said otherwise)
  const [view, setView] = useCompanyScope("view");
  const pickView = (v: string) => setView(v, (p) => p.delete("page"));
  const pickRegion = (r: Region) => { setRegion(r); const p = new URLSearchParams(params); p.set("region", r); for (const k of ["flag", "page", "q", "frm", "to", "range"]) p.delete(k); setParams(p, { replace: true }); };

  return (
    <div className="k-page">
      <PageHeader eyebrow={eyebrowOf("/research/filings")} title="Filings and red flags"
        lede={region === "IN" ? "What companies told the exchange that is worth a closer read: fund raises, pledges, resignations, defaults." : "What S&P 500 companies told the SEC in a Form 8-K that is worth a closer read: bankruptcy, delisting, auditor and officer changes."}
        info={region === "IN"
          ? "Fund raises (QIP, preferential, rights, warrants), promoter pledges, auditor and director resignations, defaults, regulator action and rating downgrades. The last 3 months of the stocks you hold and watch, or the latest from every company."
          : "Bankruptcy, a delisting notice, a change of auditor, financial statements that can no longer be relied on, and director or officer changes. Your stocks (watchlist, holdings, notebooks and paper sessions), or the latest from every S&P 500 company."} infoLabel="What counts" />
      <div className="k-toolbar">
        <RegionSwitch region={region} setRegion={pickRegion} />
        <Seg label="Which companies" value={view} onChange={pickView} options={SCOPE_OPTIONS} />
      </div>
      {!pro && me && <PlanNote>Red flags for your whole watchlist, with an evening alert, and the latest red flags across every company are on the Basic plan. Each company's own page shows its red flags on every plan.</PlanNote>}
      {pro && <SavedList kind="filings" id="saved-filings" title="Your saved filters" />}
      {view === "mine" && region === "IN" ? <WatchlistFilings pro={pro} /> : <AllFilings region={region} scope={view} pro={pro} />}
      <p className="k-note inv-text">
        {region === "IN"
          ? "From the companies' own filings with the exchange. Labels come from fixed keyword rules; a label is a reason to read the filing, not a verdict on the company, and nothing here is investment advice."
          : "From the Form 8-K items companies file with the SEC. The label names the item; it is a reason to read the filing, not a verdict on the company, and nothing here is investment advice."}
      </p>
    </div>
  );
}
