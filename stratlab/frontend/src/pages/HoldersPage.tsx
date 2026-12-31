import { useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api, ApiError } from "../lib/api";
import { eyebrowOf } from "../lib/eyebrow";
import { ChangeText, isQuarterEnd, quarterEnd, shares } from "../components/NamedHolders";
import { useRegion, type Region } from "../lib/research";
import { RegionSwitch } from "../components/Research";
import { asOf, ET, fmtDate, safeHref, dateOnceIn, minus } from "../lib/format";
import { LockedPreview } from "../components/LockedPreview";
import { useAutoPages } from "../lib/autoPages";
import { useApp } from "../lib/app";
import type { DocPicture } from "../lib/docSearch";
import { SHOWS, timeline } from "../lib/docPicture";
import { CompanyPop } from "../components/CompanyPop";
import { ACROSS, CHANGES, filersOf, HOLD_VIEW, holderDots, holderKind, holderRow, holderSums, money, pickRows, pts, quarterName, quartersOf, sectorsOf, SHOW, sinceText, SIZED, STAKES, stakesOf, TINTED, UP, US_VIEW, yearText, type HoldingRow } from "../lib/holdersView";
import { screenCap } from "../lib/research";
import { TYPED, useViewState } from "../lib/viewState";
import { Behind, BehindPart, CalmHead, ColumnPick, filterChips, FilterBar, HowMade, Key, Lead, NameBars, Pick, PictureWait, Scatter, Spread, shownColumns, StackCols, ViewControls } from "../components/viz";
import { Badge, Card, CsvButton, DataTable, EmptyState, ErrorState, PlanNote, Signed, Suggest, usePhone, type Column, type SuggestItem } from "../components/kit";
import "./holders.css";
import { Figures } from "../components/invest/Figures";
import { EvenGrid } from "../components/invest/EvenGrid";
import { BoxRow, DateTile } from "../components/kit/blocks";

/* Named holders across companies: search a name in every company's latest shareholding pattern (holders above 1%),
 * pick the spellings that are the same holder, see each company alphabetically with the change since the quarter
 * before, and follow the holder for a message when a new quarter's filing changes their list. Facts as filed: nobody
 * is ranked or called anything. Names are suggested as you type, from the same search the Search button runs. */

interface NameGroup { label: string; companies: number; names: { key: string; name: string; companies: number }[] }
interface Follow { id: string; label: string; names: string[]; created_at: string }
interface Coverage { companies: number; latest_quarter: string | null; queued: number }
interface SearchAnswer { q: string; groups: NameGroup[]; coverage: Coverage; follows: Follow[]; note: string; popular?: { label: string; companies: number }[] }
interface Holdings { rows: HoldingRow[]; count: number; dropped: number; new: number; renamed?: number; keys: string[]; coverage: Coverage; note: string }

const companies = (n: number) => `${n} compan${n === 1 ? "y" : "ies"}`;

/** Names that match what is typed: each group of spellings that look like one holder, with how many companies name it. */
async function holderNames(q: string): Promise<SuggestItem[]> {
  const a = await api<SearchAnswer>(`/invest/holders?q=${encodeURIComponent(q)}`);
  return a.groups.map((g) => ({ key: g.label, label: g.label, note: `${companies(g.companies)}${g.names.length > 1 ? ` · ${g.names.length} spellings` : ""}` }));
}

const KIND_ICON = { fund: { icon: "wallet", tint: "blue" }, body: { icon: "bank", tint: "orange" }, person: { icon: "person", tint: "purple" } } as const;
const drawing = (name: string) => KIND_ICON[holderKind(name)];
/** How many companies each followed holder is in, and what changed: "62 companies, 4 new in the quarter". The first eight; a box without it still opens. */
function useFollowed(follows: Follow[]): Record<string, string> {
  const [said, setSaid] = useState<Record<string, string>>({}), key = follows.map((x) => x.id).join(" ");
  useEffect(() => {
    let live = true;
    for (const x of follows.slice(0, 8)) if (!said[x.id]) api<Holdings>("/invest/holders/holdings", { method: "POST", body: { names: x.names } }).then((h) => {
      const cut = h.rows.filter((r) => r.change === "down").length, more = [h.new && `${h.new} new`, cut && `${cut} cut`, h.dropped && `${h.dropped} below 1% or out`].filter(Boolean).slice(0, 2).join(", ");
      if (live) setSaid((s) => ({ ...s, [x.id]: `${companies(h.count)}${more ? `, ${more} in the quarter` : ", no change in the quarter"}` }));
    }).catch(() => undefined);
    return () => { live = false; };
  }, [key]);   // eslint-disable-line react-hooks/exhaustive-deps
  return said;
}

/** Named holders: India's (every company's shareholding pattern) or the US's (13D and 13G filings above 5%). */
export function HoldersPage() {
  const [region, setRegion] = useRegion();
  const market = <RegionSwitch region={region} setRegion={setRegion} short />;
  return region === "US" ? <UsHolders market={market} /> : <IndiaHolders market={market} />;
}

function IndiaHolders({ market }: { market: React.ReactNode }) {
  const [params, setParams] = useSearchParams();
  const q = params.get("q") ?? "";
  const [text, setText] = useState(q);
  const [ans, setAns] = useState<SearchAnswer | null>(null);
  const [error, setError] = useState<string | null>(null);
  // the search's own first read failed (not a later action): Try again reads it, where Dismiss would leave a page with nothing on it (RC6-006)
  const [readFailed, setReadFailed] = useState(false);
  const [tries, setTries] = useState(0);
  const [locked, setLocked] = useState(false);
  const [busy, setBusy] = useState(false);
  const [group, setGroup] = useState<NameGroup | null>(null);
  const [picked, setPicked] = useState<string[]>([]);
  const [hold, setHold] = useState<Holdings | null>(null);
  const { view: f, set, reset } = useViewState("holders", HOLD_VIEW, { show: SHOW.map((x) => x.value), change: CHANGES.map((x) => x.value), stake: [...STAKES.map((x) => x.value), TYPED],
    x: ACROSS.map((x) => x.value), y: UP.map((x) => x.value), size: SIZED.map((x) => x.value), tint: TINTED.map((x) => x.value) }, ["change", "sector", "stake", "quarter"]);
  const [follows, setFollows] = useState<Follow[]>([]);
  // feat108: opened from a public investor page (/investors/in/<slug>): that person's spellings, and following asks for every new filing
  const investor = params.get("investor") ?? "";
  const [fromPage, setFromPage] = useState<string | null>(null);
  // the plan says it's locked: nothing is asked that the server would refuse (DP1-019)
  const { me } = useApp();
  const off = me?.plan_info.features?.holders === false;

  useEffect(() => {
    if (!investor || off || !me || !/^[a-z0-9-]{1,80}$/.test(investor)) return;
    let live = true;
    api<{ slug: string; label: string; names: string[]; companies: number; page: string }>(`/invest/investors/${investor}`)
      .then((p) => {
        if (!live) return;
        setFromPage(p.page);
        setGroup({ label: p.label, companies: p.companies, names: p.names.map((k) => ({ key: k, name: k, companies: 0 })) });
        setPicked(p.names);
      })
      .catch((e) => live && setError((e as Error).message));
    return () => { live = false; };
  }, [investor, off, !!me]);   // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (off) { setLocked(true); return; }
    // not before the plan is known: a Free account's first read went out ahead of it and was refused, a 402 in the console (LIVE1A-043)
    if (!me) return;
    let live = true;
    setBusy(true); setError(null); setReadFailed(false); setGroup(null); setHold(null);
    api<SearchAnswer>(`/invest/holders${q ? `?q=${encodeURIComponent(q)}` : ""}`)
      .then((a) => {
        if (!live) return;
        setAns(a); setFollows(a.follows);
        const exact = a.groups.find((g) => g.label.toLowerCase() === q.toLowerCase());     // a name picked from the suggestions
        if (a.groups.length === 1) choose(a.groups[0]); else if (exact) choose(exact);
      })
      .catch((e) => { if (!live) return; if ((e as ApiError).status === 402) setLocked(true); else { setError((e as Error).message); setReadFailed(true); } })
      .finally(() => live && setBusy(false));
    return () => { live = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [q, off, tries, !!me]);

  useEffect(() => {
    if (!picked.length) { setHold(null); return; }
    let live = true;
    api<Holdings>("/invest/holders/holdings", { method: "POST", body: { names: picked } })
      .then((h) => live && setHold(h)).catch((e) => live && setError((e as Error).message));
    return () => { live = false; };
  }, [picked]);

  function choose(g: NameGroup) { setGroup(g); setPicked(g.names.map((n) => n.key)); }
  const go = (value: string) => {
    const v = value.trim();
    if (v.length < 3) { setError("Type at least three letters of the holder's name."); return; }
    const p = new URLSearchParams(params); p.set("q", v); setParams(p);
  };
  const search = (e: React.FormEvent) => { e.preventDefault(); go(text); };
  const toggle = (k: string) => setPicked((p) => (p.includes(k) ? p.filter((x) => x !== k) : [...p, k]));
  const following = follows.find((f) => picked.length && f.names.length === picked.length && f.names.every((n) => picked.includes(n)));
  const follow = async () => {
    if (!group) return;
    try {
      const r = await api<{ follows: Follow[] }>("/invest/holders/follow", { method: "PUT", body: { label: group.label, names: picked, every: !!fromPage } });
      setFollows(r.follows);
    } catch (e) { setError((e as Error).message); }
  };
  const unfollow = async (id: string) => {
    try { setFollows((await api<{ follows: Follow[] }>(`/invest/holders/follow/${id}`, { method: "DELETE" })).follows); } catch (e) { setError((e as Error).message); }
  };
  const openFollow = (f: Follow) => { setGroup({ label: f.label, companies: 0, names: f.names.map((k) => ({ key: k, name: k, companies: 0 })) }); setPicked(f.names); };
  const shut = locked || off, all = hold?.rows ?? [], rows = pickRows(all, f), sums = holderSums(all);
  const phone = usePhone();
  const dots = useMemo(() => holderDots(rows, f), [hold, f]);   // eslint-disable-line react-hooks/exhaustive-deps
  const drawn = dots.length >= 3;                                 // two circles say less than their bars
  const sectors = sectorsOf(all).map((v) => ({ value: v, label: v })), quarters = quartersOf(all).map((v) => ({ value: v, label: quarterName(v) }));
  const chips = filterChips([{ label: "Show", value: f.show, fallback: "all", options: SHOW, onRemove: () => set({ show: "all" }) }, { label: "Change", value: f.change, options: CHANGES, onRemove: () => set({ change: "" }) },
    { label: "Stake", value: f.stake, options: STAKES, unit: "%", onRemove: () => set({ stake: "" }) }, { label: "Sector", value: f.sector, options: sectors, onRemove: () => set({ sector: "" }) },
    { label: "Quarter", value: f.quarter, options: quarters, onRemove: () => set({ quarter: "" }) }]);
  const clear = () => reset(["show", "change", "sector", "stake", "quarter"]);
  const wait = !shut && !error && ((busy && !ans) || (!!investor && !group && !q) || (!!group && picked.length > 0 && !hold));
  const asks = !!(q || investor || group);                       // a name is asked for, so the filters stand in their place from the first frame
  const n = group?.names.length ?? 0, on = group?.names.filter((x) => picked.includes(x.key)).length ?? 0;
  const across = ACROSS.find((x) => x.value === f.x)!.label, up = UP.find((x) => x.value === f.y)!.label;
  const cols: Column<HoldingRow>[] = [
    { key: "c", header: "Company", rowHeader: true, wrap: true, csv: (r) => `${r.symbol}, ${r.company}`, cell: (r) => (
      <><Link className="link" to={`/research/IN/${encodeURIComponent(r.symbol)}`}><b>{r.symbol}</b></Link>
        <span className="k-sub-line holder-name">{r.company}</span>
        <span className="k-sub-line">{r.group === "promoter" ? "Promoter group · " : ""}{r.kind}</span>
        {r.renamed && <span className="k-sub-line">filed as {r.names.join(", ")}; last quarter as {(r.prev_names ?? []).join(", ")}</span>}</>) },
    { key: "s", header: "Shares", numeric: true, cell: (r) => (r.shares == null ? "–" : shares(r.shares)) },
    { key: "p", header: "Stake", numeric: true, cell: (r) => (r.pct == null ? "–" : `${r.pct.toFixed(2)}%`) },
    { key: "ch", header: "Since last quarter", numeric: true, cell: (r) => <><ChangeText c={r.change} d={r.pct_change} />{r.prev_pct != null && r.change !== "same" && <span className="k-sub-line">was {r.prev_pct.toFixed(2)}%</span>}</> },
    { key: "w", header: "Worth now", numeric: true, sortValue: (r) => r.value ?? null, csv: (r) => r.value ?? "", cell: (r) => money(r.value) },
    { key: "y", header: "Share, 1 year", numeric: true, sortValue: (r) => r.chg_1y ?? null, csv: (r) => r.chg_1y ?? "", cell: (r) => (r.chg_1y == null ? "–" : <Signed value={r.chg_1y}>{yearText(r.chg_1y)}</Signed>) },
    { key: "sec", header: "Sector", wrap: true, csv: (r) => r.sector ?? "", cell: (r) => r.sector ?? <span className="k-muted">–</span> },
    { key: "q", header: "Quarter", cell: (r) => <><span className="nowrap">{isQuarterEnd(r.quarter) ? quarterEnd(r.quarter) : `As of ${quarterEnd(r.quarter)}`}</span>{r.url && <span className="k-sub-line"><a className="link" href={safeHref(r.url)} target="_blank" rel="noopener noreferrer">Filing ↗</a></span>}</> },
    { key: "prev", header: "Quarter before", numeric: true, cell: (r) => (r.prev_pct == null ? "–" : `${r.prev_pct.toFixed(2)}%`) },
    { key: "cap", header: "Company’s value", numeric: true, sortValue: (r) => r.cap ?? null, csv: (r) => r.cap ?? "", cell: (r) => (r.cap == null ? "–" : screenCap(r.cap, "IN")) },
    { key: "at", header: "Filed", sortValue: (r) => r.filed, csv: (r) => r.filed ?? "", cell: (r) => (r.filed ? fmtDate(r.filed.slice(0, 10)) : "–") },
  ];
  const EXTRA = ["prev", "cap", "at"];
  const nameCols: Column<NameGroup>[] = [
    { key: "h", header: "Holder", rowHeader: true, wrap: true, csv: (g) => g.label, cell: (g) => <button className={`link-btn${group?.label === g.label ? " on" : ""}`} onClick={() => choose(g)}>{g.label}</button> },
    { key: "n", header: "Companies", numeric: true, cell: (g) => g.companies.toLocaleString("en-IN") },
    { key: "s", header: "Spellings", numeric: true, cell: (g) => g.names.length.toLocaleString("en-IN") },
  ];
  // every list has its file, the first one too (31 Dec 2026): the holders named in the most companies, whether it stands first on the page or behind its line
  const mostNamed = { name: "holders named in the most companies", label: "Holders named in the most companies", columns: [
    { key: "h", header: "Holder", csv: (p) => p.label, cell: (p) => p.label }, { key: "n", header: "Companies", numeric: true, csv: (p) => p.companies, cell: (p) => p.companies }] as Column<{ label: string; companies: number }>[] };
  const popular = ans?.popular ?? [], seek = (label: string) => { setText(label); go(label); };
  /** Follow from the list: the name's own spellings are looked up first, as a search does. */
  const [asking, setAsking] = useState<string | null>(null);
  const followName = async (label: string) => {
    setAsking(label);
    try {
      const got = await api<SearchAnswer>(`/invest/holders?q=${encodeURIComponent(label)}`), g = got.groups.find((x) => x.label === label) ?? got.groups[0];
      if (!g) { setError("That name wasn't found."); return; }
      setFollows((await api<{ follows: Follow[] }>("/invest/holders/follow", { method: "PUT", body: { label: g.label, names: g.names.map((n) => n.key) } })).follows);
    } catch (e) { setError((e as Error).message); } finally { setAsking(null); }
  };
  const counts = useFollowed(follows);
  const followed = (
    <><EvenGrid cols={3} label="Holders you follow">
      {[...follows.map((x) => <BoxRow key={x.id} {...drawing(x.label)} name={x.label} onOpen={() => openFollow(x)}
        actions={<button className="btn quiet sm" aria-label={`Stop following ${x.label}`} onClick={() => unfollow(x.id)}>Stop</button>}>{counts[x.id] ?? "every spelling you ticked"}</BoxRow>),
        <BoxRow key="+" dashed icon="search" tint="grey" name="Search to follow another" onOpen={() => document.querySelector<HTMLInputElement>(".holder-search input")?.focus()} />]}
      </EvenGrid>
      <p className="k-note">You get a message when a company's new shareholding filing changes a followed holder's line: new above 1%, more or fewer shares, or no longer listed.</p></>);
  const line = useMemo(() => holderRow(rows, f, (v) => (f.x === "pct" ? `${v}%` : f.x === "cap" ? screenCap(v, "IN") : money(v))), [hold, f]);   // eslint-disable-line react-hooks/exhaustive-deps
  const papers = rows.filter((r) => r.url && r.filed).sort((a, b) => b.filed!.localeCompare(a.filed!) || a.symbol.localeCompare(b.symbol));

  return (
    <div className="k-page holders-page">
      <CalmHead eyebrow={eyebrowOf("/invest/holders")} title="Named holders"
        lede="Every holder above 1%, named by the companies themselves each quarter. Search a name to see all its companies."
        asOf={dateOnceIn(ans ?? error, ans?.coverage.latest_quarter)} asOfPending={!shut && !ans && !error} asOfLabel="Filings up to the quarter to"
        info={<>Every quarter, each listed company names its promoter group and every public holder above 1% in its shareholding pattern.{ans && <> {ans.coverage.companies.toLocaleString("en-IN")} companies read{ans.coverage.queued > 0 && <>; {ans.coverage.queued.toLocaleString("en-IN")} more filings being read</>}. {ans.note}</>}</>}
        infoLabel="Where the names come from">
        {market}
        {group && !shut && (following ? <span className="k-row tight"><Badge tone="plain">Following</Badge><button className="btn quiet sm" onClick={() => unfollow(following.id)}>Stop following</button></span>
          : <button className="btn quiet sm" onClick={follow} disabled={!picked.length}>Follow this holder</button>)}
      </CalmHead>

      {shut ? (
        <>
          <PlanNote>Searching a holder across companies and following one is on the Basic plan. Each company page shows its own named holders for everyone.</PlanNote>
          <LockedPreview title="Named holders" actions={false} points={[
            "Search a fund, a promoter group or a person and see every company that names them above 1%.",
            "What changed since the quarter before in each of those companies: bought, sold, new or gone.",
            "Follow a holder for a message when a new shareholding pattern changes their stake.",
            "For US companies, the latest 13D and 13G filings across every company.",
          ]} />
        </>
      ) : (
        <>
          {/* the button beside the box, so the open list of names never covers it (DF-019) */}
          <form className="holder-search" role="search" aria-label="Search a holder" onSubmit={search}>
            <Suggest label="Holder's name" value={q} placeholder="A fund or a person" load={holderNames} onText={setText} onPick={(s) => seek(s.label)} />
            <button className="btn" type="submit" disabled={busy}>Search</button>
          </form>
          {asks && <FilterBar onReset={clear} chips={chips}>
            <Pick label="Show" value={f.show} fallback="all" disabled={!hold} onChange={(v) => set({ show: v })} options={SHOW} />
            <Pick label="Change" value={f.change} fallback="" disabled={!hold} onChange={(v) => set({ change: v })} options={CHANGES} />
            <Pick label="Stake" value={f.stake} fallback="" disabled={!hold} onChange={(v) => set({ stake: v })} options={STAKES} custom={{ kind: "range", unit: "%", min: 0, max: 100 }} />
            <Pick label="Sector" value={f.sector} fallback="" disabled={!hold} onChange={(v) => set({ sector: v })} options={[{ value: "", label: "Any" }, ...sectors]} />
            <Pick label="Quarter" value={f.quarter} fallback="" disabled={!hold} onChange={(v) => set({ quarter: v })} options={[{ value: "", label: "Each one’s latest" }, ...quarters]} />
          </FilterBar>}
          {error && (readFailed
            ? <ErrorState title="Named holders couldn't be read" action={{ label: "Try again", onClick: () => setTries((n) => n + 1) }}>{error}</ErrorState>
            : <ErrorState title="That didn't work" action={{ label: "Dismiss", onClick: () => setError(null) }}>{error}</ErrorState>)}
          {asks && !error && <Lead testId="holder-count" ready={!wait && !hold}>{hold && <>Listed in {hold.count} compan{hold.count === 1 ? "y" : "ies"}{hold.new > 0 && <> · new in {hold.new}</>}{hold.dropped > 0 && <> · no longer listed in {hold.dropped}</>}
            {!!hold.renamed && <> · filed under another name in {hold.renamed}</>}{chips.length > 0 && <> · {rows.length} shown</>}</>}</Lead>}

          {wait ? <Card className="viz-card" label="Named holders"><PictureWait high={asks ? (phone ? 640 : 560) : 330} label="Searching the shareholding filings" /></Card>
            : group ? (
              <Card id="holder" className="viz-card inv-board" label={`${group.label}'s holdings`}>
                <div className="viz-part">
                  <div className="viz-headline"><h2>{group.label}</h2>{hold && <span className="k-note">{companies(rows.length)}</span>}
                    {hold && (drawn || rows.filter((r) => r.pct != null).length >= 3) && <ViewControls>
                      {n > 1 && <Link className="btn quiet sm" to={{ search: params.toString(), hash: "spellings" }}>Spellings counted, {on}</Link>}
                      <Pick label="Across" value={f.x} fallback="pct" onChange={(v) => set({ x: v })} options={ACROSS} />
                      <Pick label="Up" value={f.y} fallback="row" onChange={(v) => set({ y: v })} options={UP} />
                      <Pick label="Size by" value={f.size} fallback="value" onChange={(v) => set({ size: v })} options={SIZED} />
                      <Pick label="Colour by" value={f.tint} fallback="change" onChange={(v) => set({ tint: v })} options={TINTED} />
                    </ViewControls>}</div>
                  {fromPage && <p className="k-note" data-testid="holder-from-page">From the public page of this holder: following sends a message on each new shareholding filing that lists them above 1%, with the stake and its change. <a className="link" href={fromPage}>The public page</a></p>}
                  {!picked.length ? <EmptyState title="Tick at least one spelling">Every spelling of this holder is unticked, under “Spellings counted as this holder”.</EmptyState>
                    : !hold ? null : !rows.length ? <EmptyState title="No company matches these filters" action={chips.length ? { label: "Clear filters", onClick: clear } : undefined}>{hold.rows.length ? "Every company of this holder is left out by them." : "No company names this holder in its latest filings."}</EmptyState>
                    : drawn ? <>
                      {f.y === "row" ? <Spread testId="holder-picture" label={`${group.label}: each company along one line, by ${across.toLowerCase()}`} {...line} height={phone ? 250 : 270} big={34} small={6} />
                        : <div className="hold-pic"><Scatter dots={dots} testId="holder-picture" label={`${group.label}: each company by ${across.toLowerCase()} and ${up.toLowerCase()}`}
                        x={{ label: across, fmt: f.x === "pct" ? (v) => `${v}%` : f.x === "cap" ? (v) => screenCap(v, "IN") : money, log: true }} y={{ label: up, fmt: f.y === "move" ? pts : (v) => minus(`${v > 0 ? "+" : ""}${v}%`), zero: true }} /></div>}
                      <Key items={f.tint === "year" ? [{ tone: "up", text: "Up over a year" }, { tone: "down", text: "Down over a year" }]
                        : [...(dots.some((d) => d.tone === "s1") ? [{ tone: f.y === "row" ? "sand" as const : "blue" as const, text: "The same" }] : []), ...(dots.some((d) => d.tone === "up") ? [{ tone: "up" as const, text: "New or more shares" }] : []), ...(dots.some((d) => d.tone === "down") ? [{ tone: "down" as const, text: "Fewer shares" }] : [])]}>
                        {f.y === "row" ? `${across} along the line${f.size === "none" ? "" : "; a larger circle is a larger " + (f.size === "cap" ? "company" : "stake in money")}.` : `${across} across, ${up.toLowerCase()} up.`}{dots.length < sums.held && ` ${dots.length} of ${sums.held} drawn, ${f.y === "row" ? "the ones with that figure" : "the ones with both figures"}.`}</Key></>
                    : <><NameBars testId="holder-stakes" label="The stake in each company" rows={rows.filter((r) => r.pct != null).sort((a, b) => b.pct! - a.pct!).slice(0, 12).map((r) => ({ id: r.symbol, name: r.company, n: r.pct!, text: `${r.pct!.toFixed(2)}%`, title: `${r.company}: ${r.pct!.toFixed(2)}%, ${sinceText(r)}` }))} />
                      <p className="k-note">The stake in each company{rows.length > 12 ? ", the 12 largest" : ""}. {dots.length ? `Only ${dots.length} of them ha${dots.length === 1 ? "s" : "ve"}` : "None of them has"} both figures a circle needs, so this shows the stakes alone.</p></>}
                </div>
                {hold && hold.rows.length > 0 && <Figures label={`${group.label} in figures`} figures={[
                  { label: "Companies above 1%", value: sums.held.toLocaleString("en-IN"), note: `${hold.coverage.companies.toLocaleString("en-IN")} companies read` },
                  ...(sums.priced ? [{ label: "Worth", value: money(sums.worth), note: `${sums.priced === sums.held ? "all of them" : `the ${sums.priced} with a price`}${sums.at ? `, ${fmtDate(sums.at)} ${sums.live ? "price" : "close"}` : ""}` }] : []),
                  { label: "New or more shares", value: String(sums.fresh + sums.more), note: sums.fresh ? `${sums.fresh} new above 1%` : "none new above 1%" },
                  { label: "Fewer shares", value: String(sums.cut), note: sums.most ? `at most ${pts(sums.most).replace("−", "")}` : "since the quarter before" },
                  { label: "Below 1% or out", value: String(sums.gone.length), note: sums.gone.length ? sums.gone.slice(0, 2).join(", ") + (sums.gone.length > 2 ? ` and ${sums.gone.length - 2} more` : "") : "since the quarter before" },
                ]} />}
              </Card>)
            : ans && q ? (ans.groups.length === 0 ? <Card><EmptyState title="No holder found">No holder above 1% by that name in the filings read so far.</EmptyState></Card>
              : <Card className="viz-card inv-board" label="Names found"><div className="viz-part"><div className="viz-headline"><h2>{ans.groups.length} names match</h2><span className="k-note">Press one to see its companies</span></div>
                  <NameBars testId="holder-names" label="Names found, by how many companies name them" onPick={(label) => choose(ans.groups.find((g) => g.label === label)!)}
                    rows={ans.groups.slice(0, 12).map((g) => ({ id: g.label, name: g.label, n: g.companies, title: `${g.label}: ${companies(g.companies)}${g.names.length > 1 ? `, ${g.names.length} spellings` : ""}` }))} /></div></Card>)
            : null}
          {!wait && ans && !asks && (popular.length > 0 || follows.length > 0) && (
            <Card className="viz-card inv-board" label="Holders to open">
              {follows.length > 0 && <section className="viz-part" aria-label="Holders you follow"><div className="viz-headline"><h2>Holders you follow</h2><span className="k-note">{follows.length}</span></div>{followed}</section>}
              {popular.length > 0 && <div className="viz-part"><div className="viz-headline"><h2>Named in the most companies</h2><span className="k-note">shareholding filings{ans.coverage.latest_quarter && `, quarter to ${fmtDate(ans.coverage.latest_quarter)}`}</span><CsvButton {...mostNamed} rows={popular} /></div>
                <NameBars testId="holder-popular" label="Named in the most companies" onPick={seek} rows={popular.map((p) => ({ id: p.label, name: p.label, n: p.companies, text: companies(p.companies), title: `${p.label}: ${companies(p.companies)}`, icon: [drawing(p.label).icon, drawing(p.label).tint],
                  act: follows.some((x) => x.label === p.label) ? <Badge tone="plain">Following</Badge> : <button className="btn quiet sm" disabled={asking != null} aria-label={`Follow ${p.label}`} onClick={() => followName(p.label)}>Follow</button> }))} /></div>}
            </Card>)}

          {ans && <Behind page="holders" rows={[
            !!group && !!hold && { id: "companies", testId: "holder-companies", open: "wide", icon: "list", tint: "blue", name: "Every company, with the stake", tab: "Companies", count: rows.length, what: "every company that names this holder, with its stake and the filing",
              csv: rows.length ? { name: "companies where the holder is named", label: "Companies where the holder is named", columns: shownColumns(cols, f.cols, EXTRA), rows } : null,
              body: () => <BehindPart label="Companies where the holder is named" tools={<ColumnPick all={cols} value={f.cols} onChange={(v) => set({ cols: v })} extra={EXTRA} />}>
                <DataTable stack label="Companies where the holder is named" rows={rows} rowKey={(r) => r.symbol} rowAttrs={(r) => ({ "data-company": r.symbol })} columns={shownColumns(cols, f.cols, EXTRA)} empty="No company matches these filters." />
                <p className="k-note">Companies in alphabetical order. Holdings above 1% only, at each quarter's end, as the company filed them; a holder below 1% isn't named.</p></BehindPart> },
            !!group && papers.length > 0 && { id: "papers", testId: "holder-papers", icon: "news", tint: "orange", name: "Its filings", count: papers.length, what: "the newest first, each opens at the exchange",
              body: () => <BehindPart label="Its filings"><EvenGrid cols={2}>{papers.map((r) => <BoxRow key={r.symbol} lead={<DateTile date={r.filed!.slice(0, 10)} tint="blue" />} name={r.company} value={r.pct == null ? "–" : `${r.pct.toFixed(2)}%`} under={sinceText(r)}
                actions={<a className="btn quiet sm" href={safeHref(r.url)} target="_blank" rel="noopener noreferrer" aria-label={`Open the filing of ${r.company}`}>Filing</a>}>{isQuarterEnd(r.quarter) ? `quarter to ${fmtDate(r.quarter)}` : `as of ${fmtDate(r.quarter)}`}</BoxRow>)}</EvenGrid></BehindPart> },
            !!q && ans.groups.length > 0 && { id: "names", testId: "holder-found", icon: "search", tint: "purple", name: "Names found", count: ans.groups.length, what: "every name that matches what you typed",
              csv: { name: "holders found", label: "Holders found", columns: nameCols, rows: ans.groups },
              body: () => <BehindPart label="Names found"><DataTable stack label="Holders found" rows={ans.groups} rowKey={(g) => g.label} rowAttrs={(g) => ({ "data-holder-group": g.label })} columns={nameCols} empty="No holder found." /></BehindPart> },
            // site88 (owner: "what is this UI": one tick box a row and "N companies" wrapping in a narrow column): one closed line, "N spellings counted as this holder", opening a
            // compact table: a tick box column, the spelling on one line (cut with …, the whole of it on hover) and its companies at the right
            !!group && n > 1 && { id: "spellings", testId: "holder-spellings", icon: "sliders", tint: "grey", name: "Spellings counted as this holder", tab: "Spellings", count: n, what: "tick or untick each one",
              body: () => <BehindPart label="Spellings counted as this holder"><div className="holder-spellings"><p className="k-note">{on === n ? `${n} spellings counted as this holder` : `${on} of ${n} spellings counted as this holder`}. Untick any that's someone else.</p>
                <DataTable label="Spellings counted as this holder" stack={false} rows={group.names} rowKey={(x) => x.key} rowAttrs={(x) => ({ "data-spelling": x.key })}
                  selectAll={{ on: on === n ? true : on === 0 ? false : "mixed", set: (every) => setPicked(every ? group.names.map((x) => x.key) : []), label: "Count every spelling" }}
                  columns={[
                    { key: "Counted", header: "", sortable: false, csv: null, cell: (x) => (
                      <label className="k-tap holder-tick"><input type="checkbox" checked={picked.includes(x.key)} onChange={() => toggle(x.key)} aria-label={`Count ${x.name}`} /></label>) },
                    { key: "s", header: "Spelling", rowHeader: true, cell: (x) => <span className="holder-spelling" title={x.name}>{x.name}</span> },
                    { key: "c", header: "Companies", numeric: true, cell: (x) => (x.companies > 0 ? x.companies.toLocaleString("en-IN") : "–") },
                  ]} /></div></BehindPart> },
            asks && popular.length > 0 && { id: "popular", testId: "holder-popular", icon: "building", tint: "blue", name: "Named in the most companies", tab: "Most named", count: popular.length, what: "a press searches the name", csv: { ...mostNamed, rows: popular },
              body: () => <BehindPart label="Named in the most companies"><div className="hold-popular">{popular.map((p) => <button key={p.label} type="button" className="chip" title={p.label} onClick={() => seek(p.label)}><span className="chip-name">{p.label}</span> <span className="k-muted">{p.companies.toLocaleString("en-IN")}</span></button>)}</div></BehindPart> },
            asks && follows.length > 0 && { id: "follows", testId: "holder-follows", icon: "bell", tint: "orange", name: "Holders you follow", tab: "You follow", count: follows.length, what: "open one, or stop following it", body: () => <BehindPart label="Holders you follow">{followed}</BehindPart> },
            { id: "made", name: "How these figures are made", what: "where the names come from, and what is counted", body: () => <HowMade>
              <p className="k-note">{ans.note}</p>
              <p className="k-note">{ans.coverage.companies.toLocaleString("en-IN")} companies read{ans.coverage.queued > 0 ? `; ${ans.coverage.queued.toLocaleString("en-IN")} more filings being read` : ""}. Names that look like one holder are counted together; the spellings can be unticked one by one.</p>
              <p className="k-note">Worth is the shares filed at the quarter’s end at the company’s last close, so it moves with the price. A company we hold no price for has its filed figures only. Facts as each company filed them, not advice.</p></HowMade> },
          ]} />}
        </>
      )}
    </div>
  );
}

interface UsItem {
  id: string; symbol: string; company: string | null; at: string; form: string; kind: "13D" | "13G"; amendment: boolean; label: string; url: string;
  holder: string | null; pct: number | null; shares: number | null; read: boolean; others?: number;
}
interface UsOut { region: Region; symbol: string; items: UsItem[]; total: number; page: number; pages: number; form: string; as_of: string | null; updated_at: string | null; unread: number; note: string; holder?: string; newest?: string | null; /** every filing in short, for the picture */ picture?: DocPicture }
const FORMS = [{ value: "", label: "13D and 13G" }, { value: "13D", label: "13D · active" }, { value: "13G", label: "13G · passive" }];

/** US holders above 5%: the Schedule 13D and 13G filings of one company (any plan) or of every S&P 500 company (Basic and
 * up), newest first. Facts as the filer's cover page states them. */
function UsHolders({ market }: { market: React.ReactNode }) {
  const [params, setParams] = useSearchParams();
  const symbol = (params.get("symbol") ?? "").toUpperCase();
  const form = params.get("form") ?? "";
  const page = 1;                 // site87: the next pages load on their own as the reader nears the block's end (useAutoPages)
  const holder = params.get("holder") ?? "";
  const [holderText, setHolderText] = useState(holder);
  useEffect(() => { setHolderText(holder); }, [holder]);
  const { view: f, set } = useViewState("holders-us", US_VIEW, { show: SHOWS.map((x) => x.value), tint: ["kind"] });
  const { fail } = useApp(), phone = usePhone();
  const [holderErr, setHolderErr] = useState<string | null>(null);
  const [data, setData] = useState<UsOut | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [locked, setLocked] = useState(false);
  const [tries, setTries] = useState(0);
  const setParam = (changes: Record<string, string | null>, keepPage = false) => {
    const p = new URLSearchParams(params);
    for (const [k, v] of Object.entries(changes)) { if (v) p.set(k, v); else p.delete(k); }
    if (!keepPage) p.delete("page");
    setParams(p, { replace: true });
  };

  useEffect(() => {
    let live = true;
    setError(null); setLocked(false);
    const qs = new URLSearchParams({ symbol, form, page: String(page), size: "25", picture: "1", ...(holder ? { holder } : {}) });
    api<UsOut>(`/research/holders-us?${qs}`).then((x) => live && setData(x))
      .catch((e) => { if (!live) return; if ((e as ApiError).status === 402) { setLocked(true); setData(null); } else setError((e as Error).message); });
    return () => { live = false; };
  }, [symbol, form, page, holder, tries]);
  const pages = useAutoPages(data, (n) => api<UsOut>(`/research/holders-us?${new URLSearchParams({ symbol, form, page: String(n), size: "25", ...(holder ? { holder } : {}) })}`));
  const findHolder = (e: React.FormEvent) => {
    e.preventDefault();
    const v = holderText.trim();
    if (v && v.length < 3) { setHolderErr("Type at least three letters of the holder's name."); return; }
    setHolderErr(null); setParam({ holder: v || null });
  };
  /** Every filing that meets the filters, for the file. */
  const every = async () => {
    try {
      const got: UsItem[] = [];
      for (let n = 1, of = 1; n <= of; n++) { const x = await api<UsOut>(`/research/holders-us?${new URLSearchParams({ symbol, form, page: String(n), size: "100", ...(holder ? { holder } : {}) })}`); of = x.pages; got.push(...x.items); }
      return got;
    } catch (e) { fail(e); throw e; }
  };
  const p = data?.picture?.docs.length ? data.picture : null;
  const t = useMemo(() => (p ? timeline(p, { show: f.show, tint: "kind", count: "documents" }, [{ id: "13D", label: "13D, an active stake" }, { id: "13G", label: "13G, a passive one" }]) : null), [p, f.show]);
  const side = useMemo(() => (!p ? [] : symbol ? stakesOf(p, "holder").map((r) => ({ id: r.id, name: r.name, n: r.pct, text: `${r.pct.toFixed(2)}%`, title: `${r.name}: ${r.pct.toFixed(2)}%, filed ${fmtDate(r.at)}` }))
    : holder ? stakesOf(p, "company").map((r) => ({ id: r.id, name: r.name, n: r.pct, text: `${r.pct.toFixed(2)}%`, title: `${r.name}: ${r.pct.toFixed(2)}%, filed ${fmtDate(r.at)}` }))
    : filersOf(p).map((r) => ({ id: r.name, name: r.name, n: r.n, title: `${r.name}: ${r.n} filing${r.n === 1 ? "" : "s"}. Press to see them all.` }))), [p, symbol, holder]);
  const chips = [...(holder ? [{ label: "Holder", value: holder, onRemove: () => { setHolderText(""); setParam({ holder: null }); } }] : []), ...(symbol ? [{ label: "Company", value: symbol, onRemove: () => setParam({ symbol: null }) }] : []),
    ...filterChips([{ label: "Kind of filing", value: form, options: FORMS, onRemove: () => setParam({ form: null }) }])];
  const clear = () => { setHolderText(""); setHolderErr(null); setParam({ holder: null, symbol: null, form: null }); };
  const count = data ? `${data.total.toLocaleString("en-IN")} filing${data.total === 1 ? "" : "s"}${symbol ? ` for ${symbol}` : " across companies"}${holder ? ` by holders named like “${holder}”` : ""}` : "";
  const cols: Column<UsItem>[] = [
    { key: "d", header: "Filed", csv: (r) => r.at.slice(0, 10), cell: (r) => asOf(r.at, { tz: ET }) ?? "–" },
    { key: "c", header: "Company", rowHeader: true, wrap: true, csv: (r) => (r.company ? `${r.symbol}, ${r.company}` : r.symbol), cell: (r) => (
      <><Link className="link" to={`/research/US/${encodeURIComponent(r.symbol)}`}><b>{r.symbol}</b></Link>
        {r.company && <span className="k-sub-line">{r.company}</span>}</>) },
    { key: "h", header: "Holder", wrap: true, csv: (r) => r.holder ?? "", cell: (r) => (
      r.holder ? <>{r.holder}{!!r.others && <span className="k-sub-line">and {r.others} other reporting person{r.others === 1 ? "" : "s"} on the cover</span>}</>
        : <span className="k-muted">{r.read ? "Name not in the cover page" : "Not read yet: open the filing"}</span>) },
    // an amendment can report a stake that has fallen to 5% or below: that is the holder saying it is out (or nearly),
    // not a wrong figure on a page about 5% holders (R50-005)
    { key: "p", header: "Share of the class", numeric: true, csv: (r) => r.pct ?? "", cell: (r) => (r.pct == null ? "–"
      : <>{`${r.pct.toFixed(2)}%`}{r.pct <= 5 && r.amendment && <span className="k-sub-line">at or below 5%: the stake has fallen under the filing level</span>}</>) },
    { key: "f", header: "Filing", wrap: true, csv: (r) => r.label, cell: (r) => <>{r.label}<span className="k-sub-line"><a className="link" href={safeHref(r.url)} target="_blank" rel="noopener noreferrer">Open the filing ↗</a></span></> },
    { key: "u", header: "The filing", csvOnly: true, cell: (r) => r.url },
    { key: "n", header: "Shares", numeric: true, csv: (r) => r.shares ?? "", cell: (r) => (r.shares == null ? "–" : shares(r.shares)) },
  ];
  const EXTRA = ["n"];
  const rules = "Anyone who holds more than 5% of a US company's shares files a Schedule 13D (an active stake) or 13G (a passive one), and an amendment when it changes.";
  return (
    <div className="k-page holders-page">
      {/* what this tab really is: the 13D and 13G filings about S&P 500 companies, not India's 1% lists (DF-018) */}
      <CalmHead eyebrow={eyebrowOf("/invest/holders")} title="US holders above 5%: S&P 500 companies"
        lede="Who reported holding more than 5% of an S&P 500 company. Look up a company, or a holder across companies."
        asOf={dateOnceIn(data ?? error, data?.as_of)} asOfPending={!data && !error && !locked} asOfLabel="Filings read through" asOfTz={ET} info={data ? <>Anyone who holds more than 5% of a US company's shares files a Schedule 13D (an active stake) or 13G (a passive one), and an amendment when it changes. US holders below 5% aren't named in any filing, so there is no 1% list as for India. {data.note} Names and percentages are read from each filing's cover page{data.unread > 0 ? `; ${data.unread} of these filings are still waiting to be read` : ""}.</> : undefined} infoLabel="Where the names come from">
        {market}
      </CalmHead>
      {/* the holder first, as on the India tab: the box at the top of a "holders" page searches a holder, not a company (RC2B, DF-018) */}
      <form className="holder-search" role="search" aria-label="Find a holder" onSubmit={findHolder}>
        <label className="hold-words"><svg width="17" height="17" viewBox="0 0 24 24" aria-hidden="true"><circle cx="11" cy="11" r="6.5" /><path d="M16 16l4.5 4.5" /></svg>
          <input type="search" aria-label="Holder's name" aria-invalid={holderErr ? true : undefined} aria-describedby={holderErr ? "holder-err" : undefined} placeholder="A fund or a person, like Vanguard" value={holderText} maxLength={60} onChange={(e) => { setHolderText(e.target.value); setHolderErr(null); }} /></label>
        <button className="btn" type="submit">Search</button>
        {holderErr && <span id="holder-err" className="k-field-error" role="alert">{holderErr}</span>}
      </form>
      <FilterBar onReset={clear} chips={chips}>
        <CompanyPop label="Company" testId="holders-company" market="US" said={symbol || "All"} on={!!symbol} onPick={(s) => setParam({ symbol: s })} />
        <Pick label="Kind of filing" value={form} fallback="" onChange={(v) => setParam({ form: v || null })} options={FORMS} />
      </FilterBar>
      {locked && <PlanNote>The latest 13D and 13G filings across every company are on the Basic plan. Pick a company above to see its own, on every plan.</PlanNote>}
      {error && <ErrorState title="The filings couldn't be read" action={{ label: "Try again", onClick: () => setTries((n) => n + 1) }}>{error}</ErrorState>}
      {!locked && !error && <Lead testId="us-holders-count">{data ? <>{count}.{data.updated_at ? ` Read ${asOf(data.updated_at, { tz: ET })}` : ""}{data.newest ? `, the newest filed ${fmtDate(data.newest)}` : ""}.</> : " "}</Lead>}
      {!data && !error && !locked && <Card className="viz-card" label="13D and 13G filings"><PictureWait high={phone ? 640 : 360} label="Opening the stored filings" /></Card>}
      {data && !p && <Card><EmptyState title="No filing to draw" action={chips.length ? { label: "Clear filters", onClick: clear } : undefined}>{holder ? "No holder by that name in the filings read so far." : symbol ? `No 13D or 13G filing found for ${symbol} in the last 13 months.` : "No filings stored yet."}</EmptyState></Card>}
      {data && p && t && <Card className="viz-card inv-board" label="13D and 13G filings">
        <div className="viz-sides">
          <div className="viz-part">
            <div className="viz-headline"><h2>Filings, {t.show} by {t.show}</h2><ViewControls><Pick label="Show" value={f.show} fallback="month" onChange={(v) => set({ show: v })} options={SHOWS} /></ViewControls></div>
            <StackCols testId="us-holders-picture" cols={t.cols} names={Object.fromEntries(t.parts.map((x) => [x.id, x.name]))} noun={["filing", "filings"]} label={`13D and 13G filings in each ${t.show}`} />
            <Key items={t.parts.map((x) => ({ tone: x.tone, text: `${x.name} ${x.n.toLocaleString("en-IN")}`, shape: "bar" as const }))} />
          </div>
          <div className="viz-part">
            <div className="viz-headline"><h2>{symbol ? `Who holds ${symbol}` : holder ? "Its largest stakes" : "Who files most"}</h2></div>
            {side.length ? <NameBars testId="us-holders-side" label={symbol || holder ? "Share of the class, as last filed" : "Holders by how many filings they made"} rows={side.slice(0, 7)} onPick={(id) => (symbol || holder ? setParam(symbol ? { holder: id } : { symbol: id }) : setParam({ holder: id }))} />
              : <p className="k-note">No cover page has been read for these filings yet.</p>}
            {(symbol || holder) && side.length > 0 && <p className="k-note">Share of the class, as last filed.</p>}
          </div>
        </div>
      </Card>}
      {data && <Behind page="holders-us" rows={[
        { id: "filings", testId: "us-holders-list", icon: "doc", tint: "blue", open: "wide", name: "Every filing", tab: "Filings", count: data.total, what: "every one, newest first, with the document",
          csv: pages.rows.length ? { name: "holders above 5 percent", label: "13D and 13G filings", columns: shownColumns(cols, f.cols, EXTRA), rows: pages.rows, all: every } : null,
          body: () => <BehindPart label="13D and 13G filings" tools={<ColumnPick all={cols} value={f.cols} onChange={(v) => set({ cols: v })} extra={EXTRA} />}>
            {holder && data.unread > 0 && <p className="k-note">Only filings whose cover page has been read can be found by holder: {data.unread.toLocaleString("en-IN")} {data.unread === 1 ? "is" : "are"} still waiting to be read.</p>}
            <DataTable stack label="13D and 13G filings, newest first" rows={pages.rows} rowKey={(r) => r.id} columns={shownColumns(cols, f.cols, EXTRA)}
              more={{ total: pages.done ? pages.rows.length : Math.max(data.total, pages.rows.length + 1), load: pages.load, busy: pages.busy, noun: "filings" }} empty={symbol ? `No 13D or 13G filing found for ${symbol} in the last 13 months.` : "No filings stored yet."} /></BehindPart> },
        { id: "made", name: "How these figures are made", what: "who files, when, and what the kinds mean", body: () => <HowMade>
          <p className="k-note">{rules} A 13D is filed by an investor who may want to influence the company; a 13G by one that holds a stake without that aim. An amendment updates an earlier filing; one at or below 5% reports that the stake has fallen under the level that needs these filings.</p>
          <p className="k-note">{data.note}</p>
          {data.unread > 0 && <p className="k-note">{data.unread.toLocaleString("en-IN")} {data.unread === 1 ? "filing’s cover is" : "filings’ covers are"} still to be read; a holder is named once it has been.</p>}</HowMade> },
      ]} />}
      <p className="k-note inv-text">Facts as the filers’ cover pages state them. Not advice.</p>
    </div>
  );
}
