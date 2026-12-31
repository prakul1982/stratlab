import { useEffect, useRef, useState, type ReactNode } from "react";
import { api } from "../lib/api";
import { Link, useLocation, useNavigate, useParams } from "react-router-dom";
import { useApp } from "../lib/app";
import { followNames, riskForCurrency } from "../lib/rules";
import { rangeProblem } from "../lib/validate";
import type { Group, GroupMember, Instrument, LiveRow, Market, Notebook } from "../lib/types";
import { LIMITS } from "../lib/plans";
import { parseCsv, saveUpload, type Candle } from "../lib/upload";
import { backSaid, kindsOf, marketBoxes, PLACE, shareOf, watched } from "../lib/marketPick";
import { money, TF_NAME } from "../lib/format";
import { getLists } from "../lib/watchApi";
import { InstrumentSearch } from "../components/InstrumentSearch";
import { SurvBadges } from "../components/Surveillance";
import { EmptyState, Field, FormGrid, Notice, Seg, Select, Skeleton, usePhone } from "../components/kit";
import { Box, BoxRow, FactBoxes, KeptBox } from "../components/kit/blocks";
import { PickBoxes } from "../components/trade/PickBoxes";
import { TradeBoxes } from "../components/trade/TradeBoxes";
import { CalmHead } from "../components/viz";
import { Info } from "../components/ui";
import { HELP } from "../lib/help";
import { INDIA_FEED, offlineLine, searchableNow, storedDailyLine } from "../lib/dataBack";
import { NotebookProblem, useNotebook } from "./NotebookPage";
import "./trade/trade.css";
import "./market.css";
import { scrollBehavior } from "../lib/motion";

/* /n/:id/market: pick the market and instrument a notebook tests on, or a group, or your own CSV (the overhaul, picture 109). A pick waits in the last row until "Use this market" is
 * pressed, so a wrong press changes nothing. */

function localHours(m: Market): string {
  if (!m.hours) return "Your own session hours";
  if (!m.hours.open || !m.hours.close) return m.hours.days;
  // show the session in the viewer's own time zone
  const today = new Date();
  const toLocal = (hm: string) => {
    const [h, mi] = hm.split(":").map(Number);
    const guess = Date.UTC(today.getUTCFullYear(), today.getUTCMonth(), today.getUTCDate(), h, mi);
    const parts = new Intl.DateTimeFormat("en-US", { timeZone: m.tz, year: "numeric", month: "numeric", day: "numeric",
      hour: "numeric", minute: "numeric", hourCycle: "h23" }).formatToParts(new Date(guess));
    const get = (t: string) => +(parts.find((p) => p.type === t)?.value ?? 0);
    const shown = Date.UTC(get("year"), get("month") - 1, get("day"), get("hour"), get("minute"));
    const instant = guess - (shown - guess);   // the moment the market's clock reads h:mi
    return new Date(instant).toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit", hour12: false });
  };
  return `${toLocal(m.hours.open)}–${toLocal(m.hours.close)} your time, ${m.hours.days}`;
}

type Preset = { id: string; name: string; market: string; symbols: string[]; count: number; as_of?: string };

/** The last row: what is picked, with the way back and the page's one filled button. */
function UseRow({ picked, line, old, nb, children }: { picked: string | null; line: ReactNode; /** what the notebook tests on now */ old: string | null; nb: Notebook; children?: ReactNode }) {
  return (
    <BoxRow testId="market-use" icon={picked ? "check" : "search"} tint={picked ? "green" : "grey"} name={picked ?? (old ? `This notebook tests on ${old}` : "Nothing picked yet")}
      actions={<><Link className="btn outline" to={`/n/${nb.id}`}>{old ? "Keep the old market" : "Back to the notebook"}</Link>{children}</>}>{picked ? line : "Press a name above, then use it here"}</BoxRow>
  );
}

/** One market: search it for a share, a coin or a future, or test on a group of them: a ready-made list, the person's own watchlist, or their own picks. */
function FromMarket({ nb, market, kinds, boxes, old, choose, onDone }: { nb: Notebook; market: Market; kinds?: string[]; /** the markets to pick from, over the search */ boxes: ReactNode; old: string | null;
  choose: (i: Instrument) => Promise<void>; onDone: () => void }) {
  const { fail, notify, refreshNotebooks, me } = useApp(), phone = usePhone(), group = market.status === "live";
  const [inst, setInst] = useState<Instrument | null>(null);
  const [presets, setPresets] = useState<Preset[]>([]), [mine, setMine] = useState<GroupMember[]>([]);
  const current = nb.group && nb.group.market === market.id ? nb.group : null;
  const [pick, setPick] = useState<string | null>(current ? current.id : null);
  const [custom, setCustom] = useState<GroupMember[]>(current?.id === "custom" ? current.members : []);
  const [name, setName] = useState(current?.id === "custom" ? current.name : "My group");
  const [maxOpen, setMaxOpen] = useState(current?.maxOpen ?? 10);
  const [busy, setBusy] = useState(false);
  useEffect(() => { if (group) api<Preset[]>(`/groups?market=${market.id}`).then(setPresets).catch(() => setPresets([])); }, [market.id, group]);
  useEffect(() => { if (group) getLists().then((a) => setMine(watched(a.lists, market.id))).catch(() => undefined); }, [market.id, group]);
  useEffect(() => {
    if (location.hash !== "#group") return;
    const t = window.setTimeout(() => document.querySelector('[data-section="group-h"]')?.scrollIntoView({ behavior: scrollBehavior(), block: "start" }), 300);
    return () => window.clearTimeout(t);
  }, [presets]);
  const preset = presets.find((p) => p.id === pick);
  const members: GroupMember[] = pick === "custom" ? custom : pick === "watchlist" ? mine : preset ? preset.symbols.map((symbol) => ({ symbol })) : [];
  const noun = market.id === "CRYPTO" ? "coins" : market.id === "FX" || market.id === "CDS" ? "pairs" : market.id === "MCX" || market.id === "CMDTY" ? "commodities" : "stocks";
  const said = noun === "stocks" ? "shares" : noun, one = noun === "commodities" ? "commodity" : said.slice(0, -1);

  // the box keeps what is typed: a number out of range is said with the range, not put back without a word (Release 226, trader 13)
  const [openText, setOpenText] = useState<string | null>(null);
  const openWrong = openText != null && !!rangeProblem(openText, { min: 1, max: members.length, whole: true });
  const overCap = me?.plan_info.group_size != null && members.length > me.plan_info.group_size;
  // the most of the pot one trade may take is a rule of the notebook ("Max capital per trade"): set here too, because a group shares one pot
  const r = nb.strategy.risk, fixed = r.sizing === "capital" && r.perTrade ? r.perTrade : null;
  const [eachText, setEachText] = useState(String(r.maxAlloc));
  const eachWrong = rangeProblem(eachText, { min: 1, max: 100 }), each = eachWrong ? r.maxAlloc : Number(eachText), open = Math.max(1, Math.min(maxOpen, members.length || maxOpen));

  const save = async () => {
    if (openWrong || eachWrong) return;
    if (members.length < 2) { notify(`Add at least two ${said} to the group.`); return; }
    setBusy(true);
    try {
      const g: Group = { id: pick === "watchlist" ? "custom" : pick ?? "custom", name: pick === "custom" ? (name.trim() || "My group") : pick === "watchlist" ? "My watchlist" : preset!.name, market: market.id,
        maxOpen: Math.max(1, Math.min(maxOpen, members.length)), members };
      // a name the notebook was given follows what it now tests on (trader 12)
      const f = followNames(nb, { ...nb, group: g }), sized = each !== r.maxAlloc ? { ...nb.strategy, risk: { ...r, maxAlloc: each } } : null;
      await api(`/notebooks/${nb.id}`, { method: "PUT", body: { group: g, ...(sized ? { strategy: sized } : {}),
        ...(f.name ? { name: f.name, strategy: { ...(sized ?? nb.strategy), name: f.strategyName } } : {}), ...(f.question ? { question: f.question } : {}) } });
      await refreshNotebooks();
      onDone();
    } catch (e) { fail(e); } finally { setBusy(false); }
  };
  const use = async () => { setBusy(true); try { await choose(inst!); } finally { setBusy(false); } };
  const take = (id: string) => { setInst(null); setPick(id); }, days = market.max_days?.[nb.strategy.tf];
  const chips = (own: boolean) => (
    <div className="chip-row" role="group" aria-label={`The ${members.length} ${said} in this group`} tabIndex={0}>
      {members.map((m) => (
        <span key={m.id ?? m.symbol} className="pill">{m.symbol}{market.id === "IN" && <> <SurvBadges region="IN" symbol={m.symbol} plain /></>}{own &&
          <button type="button" className="chip-x" aria-label={`Remove ${m.symbol}`} onClick={() => setCustom(custom.filter((x) => x !== m))}>×</button>}</span>
      ))}
    </div>);
  const groupName = pick === "custom" ? name.trim() || "My group" : pick === "watchlist" ? "Your watchlist" : preset?.name.replace(/ stocks$/, "");

  return (
    <>
      <KeptBox id="market" name="Market" title="A market" note="press one" tools={<Info label="About markets">{HELP.markets} The same rules run on any market: prices, trading hours, currency and costs switch to match it.</Info>}>
        {boxes}
        <div className="mk-find">
          <InstrumentSearch key={(kinds ?? []).join()} market={market} kinds={kinds} placeholder={kinds ? "Search an index: NIFTY 50, NIFTY Bank" : undefined} label={kinds ? "Search Indian indices" : undefined} picked={inst?.symbol ?? null} autoFocus={!phone}
            onPick={(i) => { setInst(i); setPick(null); }} />
          {/* LIVE11B-013: offline overnight, a daily test still runs on the stored daily closes */}
          {market.status === "offline" && <p className="k-note" data-testid="stored-daily-note">{storedDailyLine(market.name, me?.data_note)}</p>}
          <p className="k-note">{market.name}: {market.what} · {localHours(market)} · Costs: {market.costs}</p>
        </div>
      </KeptBox>
      {group && (
        <div className="mk-two">
          <KeptBox id="group-h" name="Test on a group" title={`Or a group of ${said}`} note="one rule, many" tools={<Info label="About groups">{HELP.groupPick}</Info>}>
            <PickBoxes label="Group" value={pick ?? ""} onChange={take} options={[...presets.map((p, i) => ({ value: p.id, name: p.name.replace(/ stocks$/, ""), icon: i % 2 ? "bank" as const : "building" as const, tint: i % 2 ? "green" as const : "blue" as const, line: `${p.count} ${said}` })),
              mine.length > 1 && { value: "watchlist", name: "Your watchlist", icon: "star", tint: "purple", line: `${mine.length} ${said}` }, { value: "custom", name: "Build my own", icon: "sliders", tint: "grey", line: "Pick up to 50" }]} />
            {pick === "custom" && (
              <div className="k-stack" data-testid="group-own">
                <FormGrid label="Group name">
                  <Field label="Group name" maxLength={60} value={name} onChange={(e) => setName(e.target.value)} />
                </FormGrid>
                <InstrumentSearch market={market} compact label={`Add a ${one} to the group`} onPick={(i) => {
                  if (custom.length >= 50) { notify("A group can hold up to 50."); return; }
                  if (!custom.some((m) => m.id === i.id)) setCustom([...custom, { id: i.id, symbol: i.symbol }]);
                }} />
                {members.length > 0 && chips(true)}
              </div>
            )}
          </KeptBox>
          <KeptBox id="limits" name="Group limits" note="only for a group" testId="group-limits">
            <FormGrid label="Group limits" onSubmit={(e) => { e.preventDefault(); if (pick) void save(); }}>
              <Field label="Most open at once" type="number" min={1} max={members.length || 50} value={openText ?? String(open)}
                error={openText == null || !members.length ? null : rangeProblem(openText, { min: 1, max: members.length, whole: true })}
                onChange={(e) => { setOpenText(e.target.value); if (!rangeProblem(e.target.value, { min: 1, max: members.length || 50, whole: true })) setMaxOpen(Number(e.target.value)); }} />
              {fixed == null && <Field label="Most money in each" unit="%" type="number" min={1} max={100} value={eachText} error={eachWrong} onChange={(e) => setEachText(e.target.value)} />}
            </FormGrid>
            {/* as the engine sizes it: an equal share of the pot for each place, or the rules' own most in one trade where that is less */}
            <p className="k-note" data-testid="group-money">{fixed != null ? `Your rules put ${money(fixed, market.currency ?? "INR", 0)} in each trade.`
              : `Each trade gets at most ${shareOf(open, each)}% of the money${each * open > 100 ? `: an equal share of the pot for ${open} trades` : ""}${(r.leverage ?? 1) > 1 ? `, times your leverage of ${r.leverage}` : ""}.`} All of them share one pot of capital.</p>
            <p className="k-note">For a portfolio, size trades by <b>fixed capital per trade</b> in the rules' costs and position size, so each position gets its share.</p>
          </KeptBox>
        </div>
      )}
      <div className="mk-use">
        <UseRow nb={nb} old={old} picked={inst ? `${inst.symbol}, ${PLACE[market.id]?.name ?? market.name}` : members.length ? `${groupName}, ${members.length} ${said}` : null}
          line={inst ? <>{TF_NAME[nb.strategy.tf] ?? nb.strategy.tf} candles{days ? `, up to ${backSaid(days)} back` : ""}{(market.id === "IN" || market.id === "US") && (inst.type === "EQ" || inst.type === "ETF") ? ". Prices are adjusted for splits and bonuses" : ""}</>
            : <>The same rules on each of them, at most {open} open at once</>}>
          {inst ? <button type="button" className="btn" disabled={busy} onClick={() => void use()}>{busy ? "Saving…" : "Use this market"}</button>
            /* a group over the plan's size can't be run, so the button is off and points at the note that says why (R76-001: "Test on these 50 stocks" stayed pressable on Free under the "needs Pro" line) */
            : members.length > 0 && <button type="button" className="btn" onClick={() => void save()} disabled={busy || overCap || openWrong} aria-describedby={overCap ? "group-cap-note" : undefined}
              title={overCap ? `Your ${me!.plan_info.name} plan tests up to ${me!.plan_info.group_size} ${said} in a group` : undefined}>{busy ? "Saving…" : "Use this group"}</button>}
        </UseRow>
        {/* the plan's cap said here, before the press, with the plan that goes higher (R51-003: a 50-stock NIFTY group on Free said nothing until "Test on these 50 stocks" was refused) */}
        {!inst && overCap && (
          <p className="k-note" id="group-cap-note" data-testid="group-cap-note">Your {me!.plan_info.name} plan tests up to {me!.plan_info.group_size} {said} in a group, so {members.length > LIMITS.pro.group_size ? "pick a smaller group, or build your own." : <>this one
            needs {members.length <= LIMITS.basic.group_size ? `Basic (up to ${LIMITS.basic.group_size})` : `Pro (up to ${LIMITS.pro.group_size})`}, or a smaller group of your own.
            {" "}<Link className="link" to="/plans">See plans</Link></>}</p>)}
      </div>
      {group && <TradeBoxes page="test-market" label="More on groups" rows={[
        members.length > 0 && pick !== "custom" && { id: "members", icon: "list", tint: "blue", name: `The ${said} in the group`, count: members.length, what: preset?.as_of ? `The index's members as of ${preset.as_of}` : `What ${groupName} holds now`, body: () => <>
          {/* a ready-made list says how current it is: the index's members after its latest announced change (R51-004) */}
          {preset?.as_of && <p className="k-note" data-testid="group-as-of">The index's members as of {preset.as_of}, after its latest announced change.</p>}{chips(false)}</> },
        { id: "how", icon: "layers", tint: "grey", name: "How a group is tested", what: "One pot of capital, one limit on open trades", body: () => <FactBoxes label="How a group is tested" cols={2} facts={[
          { icon: "coins", tint: "gold", name: "One pot of capital", text: `The same rules run on every ${one} in the group at once, sharing one pot, like a real intraday or momentum book.` },
          { icon: "layers", tint: "blue", name: "A limit on open trades", text: "When that many are open, a new signal is passed over until one closes." },
          { icon: "shield", tint: "red", name: "One daily loss cap", text: "It counts the whole group, not each trade by itself." },
          { icon: "list", tint: "grey", name: "What is no longer listed", text: "It is skipped, and named in the result." }]} /> }]} />}
    </>
  );
}

export function MarketPage() {
  const { id } = useParams();
  const nav = useNavigate();
  const { markets, notify, me } = useApp();
  const { nb, patch, flush, problem, reload } = useNotebook(id);
  const [sel, setSel] = useState<string | null>(null), file = useRef<HTMLInputElement>(null);
  const [upload, setUpload] = useState<{ bars: Candle[]; skipped: number; file: string } | null>(null);
  const [upName, setUpName] = useState("");
  const [upCur, setUpCur] = useState("USD");
  const [upStep, setUpStep] = useState(1);
  const loc = useLocation();
  // a paper session already running this notebook's rules: it keeps trading what it started on whatever is picked here,
  // so that is said before a new pick (DP1-017: a running session stayed on the old instrument without a word)
  const [live, setLive] = useState<LiveRow | null>(null);
  useEffect(() => {
    if (!nb?.id) return;
    let on = true;
    const instId = nb.instrument && "id" in nb.instrument ? nb.instrument.id : null;
    api<LiveRow[]>("/live/sessions").then((rows) => {
      if (on) setLive(rows.find((r) => r.status === "running" && r.name === nb.name && (!instId || r.instrument?.id === instId)) ?? null);
    }).catch(() => undefined);
    return () => { on = false; };
  }, [nb?.id]);   // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (!nb || sel) return;
    const asked = (loc.state as { market?: string } | null)?.market;
    const current = nb.instrument && "market" in nb.instrument ? nb.instrument.market : null;
    setSel(asked || current || markets.find((m) => m.status === "live" && m.id !== "CSV")?.id || "CRYPTO");
  }, [nb, markets, sel, loc.state]);

  if (!nb && problem) return <NotebookProblem problem={problem} retry={reload} />;
  if (!nb) return <div className="k-page"><CalmHead title="Where do you want to test it?" lede="Pick a market, a group, or bring your own prices" /><Box label="Market"><Skeleton label="Opening markets" /></Box></div>;
  // "Indian indices" is India with only its indices searched
  const market = markets.find((m) => m.id === (sel === "INDEX" ? "IN" : sel));
  const old = nb.group ? nb.group.name : nb.instrument && "symbol" in nb.instrument ? nb.instrument.symbol ?? null : null;

  const choose = async (i: Instrument) => {
    patch({ instrument: i, instrumentId: i.id, strategy: { ...nb.strategy, risk: riskForCurrency(nb.strategy.risk, i.currency, { market: i.market, type: i.type, tf: nb.strategy.tf }) } }, true);
    if (await flush(true)) nav(`/n/${nb.id}`);      // a save that failed stays here, said, to be tried again
  };

  const onFile = async (f: File | undefined) => {
    if (!f) return;
    try {
      const parsed = parseCsv(await f.text());
      setUpload({ ...parsed, file: f.name });
      setUpName(f.name.replace(/\.(csv|txt)$/i, "").slice(0, 60));
    } catch (e) { notify((e as Error).message); }
  };

  const useUpload = async () => {
    if (!upload) return;
    const name = upName.trim() || "Uploaded data";
    saveUpload(nb.id, { name, currency: upCur, step: upStep, bars: upload.bars });
    patch({ instrument: { id: "CSV:upload", symbol: name, market: "CSV", currency: upCur }, instrumentId: `CSV:${name}` }, true);
    if (await flush(true)) nav(`/n/${nb.id}`);      // a save that failed stays here, said, to be tried again
  };

  const live1 = live?.instrument?.symbol, boxes = <PickBoxes label="Market" testId="market-boxes" value={sel ?? ""} onChange={setSel} options={marketBoxes(markets)} />;
  const from = market && searchableNow(market) && market.id !== "CSV";
  return (
    <div className="k-page market-page">
      <CalmHead label="Change market" title="Where do you want to test it?" lede={<>For <Link to={`/n/${nb.id}`} className="link">{nb.name}</Link>. Pick a market, a group, or bring your own prices</>} />
      {live && (
        <div data-testid="market-live-note">
          <Notice tone="warn" role="note" action={{ label: "Open the session", to: `/paper/${live.id}` }}>
            A paper session is running these rules on {live1 ?? "what this notebook tested on"}. A new pick here changes what the notebook tests, not the session: it keeps trading {live1 ?? "the old one"} until you stop it. To paper trade the new pick, stop that session and start one from the notebook.
          </Notice>
        </div>
      )}
      {market && searchableNow(market) && market.id !== "CSV" && (
        <FromMarket key={market.id} nb={nb} market={market} kinds={kindsOf(sel)} boxes={boxes} old={old} choose={choose} onDone={() => nav(`/n/${nb.id}`)} />
      )}
      {!from && (
        <KeptBox id="market" name="Market" title="A market" note="press one" tools={<Info label="About markets">{HELP.markets} The same rules run on any market: prices, trading hours, currency and costs switch to match it.</Info>}>
          {boxes}
          {market && market.status === "soon" && (
            <EmptyState title={`${market.name} is coming soon`} action={{ label: "Use your own data", onClick: () => setSel("CSV") }}>
              We're connecting a data source for {market.name}. Meanwhile, you can export candles from any charting site as a CSV and test on them with your own data.
            </EmptyState>
          )}
          {market && market.status === "offline" && (
            // India's data comes back with the daily data login, at the time the top banner gives, and no promise of a few minutes (DA-004)
            <Notice tone="warn">{INDIA_FEED.has(market.id) ? offlineLine(market.name, me?.data_note) : `Market data for ${market.name} is offline right now. Try again later.`}</Notice>
          )}
        </KeptBox>
      )}

      {market?.id === "CSV" && (<>
        <KeptBox id="upload" name="Upload candles" title="Upload candles as a CSV" note="any market" tools={<Info label="What should the file look like?">{HELP.csv}</Info>}>
          <FactBoxes label="What the file holds" cols={2} facts={[
            { icon: "grid", tint: "blue", name: "The first row is headings", text: <><span className="k-mono">date, open, high, low, close, volume</span>, any candle size, with dates as 2026-10-28 or 28-10-2026.</> },
            { icon: "doc", tint: "green", name: "From anywhere", text: "Exports from charting sites, broker apps and Excel work as they are: commas or semicolons between the columns, and extra columns (an adjusted close, say) are ignored." }]} />
          <p className="k-note">{market.what} · {localHours(market)} · Costs: {market.costs}</p>
          <BoxRow dashed icon="upload" tint="blue" name={upload ? upload.file : "No file yet"} actions={<><button type="button" className="btn outline" onClick={() => file.current?.click()}>Choose a CSV file</button>
            <input ref={file} type="file" accept=".csv,text/csv,.txt" className="sr-only" tabIndex={-1} aria-label="Choose a CSV file of candles" onChange={(e) => onFile(e.target.files?.[0])} /></>}>
            {upload ? <><b>{upload.bars.length.toLocaleString("en-IN")} candles</b> from {new Date(upload.bars[0].t).toLocaleDateString("en-GB")} to {new Date(upload.bars[upload.bars.length - 1].t).toLocaleDateString("en-GB")}{upload.skipped ? `, ${upload.skipped} rows skipped` : ""}</>
              : "The file stays in this browser; only the candles are sent for each test"}</BoxRow>
          {upload && (
            <FormGrid label="About your data" onSubmit={(e) => { e.preventDefault(); void useUpload(); }}>
              <Field label="Name" maxLength={60} value={upName} onChange={(e) => setUpName(e.target.value)} />
              <Field label="Currency">{(fid) => <Select id={fid} value={upCur} onChange={setUpCur} options={["USD", "INR", "EUR", "GBP", "JPY", "USDT"].map((c) => ({ value: c, label: c }))} />}</Field>
              <div className="mk-qty"><span className="k-row">Quantities <Info label="About quantities">{HELP.quantities}</Info></span>
                <Seg label="Quantities" value={String(upStep)} onChange={(v) => setUpStep(+v)} options={[{ value: "1", label: "Whole shares or lots" }, { value: "0.0001", label: "Fractions" }]} /></div>
            </FormGrid>
          )}
        </KeptBox>
        <UseRow nb={nb} old={old} picked={upload ? `${upName.trim() || "Uploaded data"}, your own candles` : null} line={upload ? "The file stays in this browser; only the candles are sent for each test" : ""}>
          {upload && <button type="button" className="btn" onClick={() => void useUpload()}>Use this market</button>}
        </UseRow>
      </>)}
    </div>
  );
}
