import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useApp } from "../lib/app";
import { fmtDate, marketTz, writtenAt } from "../lib/format";
import { eyebrowOf } from "../lib/eyebrow";
import { THEME_IDEAS, researchApi, useRegion, type SectorAI } from "../lib/research";
import { bizFor, DIVE_UPDATING, LIBRARY_HEAD, libraryLabel, mapStamp, olderNote, partWait, shortTheme, themeApi, type Business, type Dive, type LibraryTheme, type Listing, type NewsRow, type Prices, type ThemeYears } from "../lib/theme";
import { StoredNote, StoredStamp, useStoredRefresh } from "../components/StoredStamp";
import { RegionSwitch } from "../components/Research";
import { ShareResearchButton } from "../components/ShareResearch";
import { ThemeLinksCard } from "../components/ThemeLinks";
import { ChainCard, ClaimsCard, isV2, KnownIssuesNote, LayerCard, ListingsCard, MembersCard, NewsCard, NumbersCards, SubThemesCard, ThemeDownloads, ThemeV2, V2_LATER, V2LiveCards, v2Nav } from "../components/ThemeDive";
import { HeatmapLink, ThemeCard } from "../components/theme/ThemeCard";
import { ThemeBoxes, ThemeHolds } from "../components/theme/ThemeBoxes";
import { themeRows } from "../lib/themeBoxes";
import { PartByPart } from "../components/theme/PartByPart";
import { countedPrices, members as countedOf } from "../lib/themeCard";
import { AskDeck } from "../components/AskDeck";
import { SaveButton, SavedList } from "../components/SavedSearches";
import { themeReady, themeSnap } from "../lib/savedSnap";
import { Badge, Card, CardHead, CardNote, DataTable, ErrorState, Notice, PageNav, Working } from "../components/kit";
import { CalmHead } from "../components/viz";
import { watchSize } from "../lib/resize";
import { foreignTheme, ideasBeside, sameByName, twinNames, type Market } from "../lib/themeMarket";
import { emptyLayerLines, fundName, themeFunds } from "../lib/themeFormat";

/* ================= Themes: a theme deep dive =================
 * Who is in the theme: every company the exchange classifies in its official industries, sorted into layers by AI, with the AI's additions
 * from other industries checked company by company (THEMES); then the numbers worked out from the figures the app already
 * holds: the whole chain in one table, margins by layer, the sub-themes' companies, the latest news and the theme as a whole. The AI writes
 * no figure; a company is shown only where its own description says it does the work. */
const PRICE_TRIES = 12;      // 20 companies are read a minute: a theme that counts 30 is whole before the page stops asking
const PRICE_EVERY_MS = 8000;
const LISTING_TRIES = 8;
const DIVE_TRIES = 6;              // LIVE10A-008: asks for a dive being read again behind the page, 20 s apart
const DIVE_EVERY_MS = 20_000;
const FIRST_TRIES = 60;            // us211: asks for a theme's first page while it is made, the server's few seconds apart (some minutes at most)
// a map whose AI parts are still being written behind it is asked again on its own, every 5 s for 90 s, then the page stops asking
// (THEMES item 6; LIVE3-001: the base shows at once, the AI's layers, explanations and checks fill in after)
const CHECK_TRIES = 18;
const CHECK_EVERY_MS = 5000;
// r66e (LIVE12A-002): a theme served from its read under an earlier version of the checks is asked for again, gently, while it is checked again
const OLDER_TRIES = 12;
const OLDER_EVERY_MS = 30_000;
// R211 (the owner, 24 Dec: a new theme showed the exchange's whole list, then the tailwinds, with a loading bar somewhere below): one bar and
// nothing else until the map, the figures, the news, the listings and the first prices are in, then the page at once. A slow news or price
// source holds it for EXTRAS_MS after the figures at most
const EXTRAS_MS = 8000;
const NEWS_AGAIN_MS = 12_000;
const EXTRAS = ["news", "listings", "prices"];

export function ThemesPage() {
  const [region, setRegion] = useRegion();
  const [params, setParams] = useSearchParams();
  const { me } = useApp();
  const q = params.get("q") ?? "";
  const [text, setText] = useState(q);
  const [r, setR] = useState<SectorAI | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [dive, setDive] = useState<Dive | null>(null);
  const [diveError, setDiveError] = useState<string | null>(null);
  const [prices, setPrices] = useState<Prices | null>(null);
  const [pricesBusy, setPricesBusy] = useState(false);
  const [news, setNews] = useState<NewsRow[] | null>(null);
  const [newsBusy, setNewsBusy] = useState(false);
  const [biz, setBiz] = useState<Business | null>(null);
  const [ipos, setIpos] = useState<{ items: Listing[]; checked: boolean; pending?: boolean } | null>(null);
  const [draft, setDraft] = useState<string | null>(null);
  const [come, setCome] = useState<Record<string, boolean>>({});      // which of EXTRAS have answered (or failed) for this theme
  const came = (k: string) => setCome((c) => (c[k] ? c : { ...c, [k]: true }));
  const [whole, setWhole] = useState(false);                       // the engine's page has all its sections on the screen (F5)
  const [shownFor, setShownFor] = useState("");                     // the theme whose page is on the screen: it stays while it is read again
  const ahead = useRef<{ id: string; got: Promise<Dive | null> } | null>(null);      // the figures asked for beside the map (S4)
  const seq = useRef(0);   // a late answer for an earlier theme or market is ignored, and doesn't clear "Mapping…" for the newer one
  const rf = useStoredRefresh();
  const refreshed = useRef(false);  // after a Refresh, the figures are worked out again too (the company figures other themes share)
  const refresh = () => {
    const mine = ++seq.current;
    tries.current = 0; setStopped(false); refreshed.current = true;
    rf.run(async () => { const out = await researchApi.sector(region, q, true); if (mine === seq.current) setR(out); return out; });
  };
  const run = async (theme: string, o: { refresh?: boolean; keep?: boolean } = {}) => {
    if (!theme.trim()) return;
    const mine = ++seq.current;
    if (o.refresh) { tries.current = 0; setStopped(false); }   // Refresh asks again from the start
    if (!o.keep) setBusy(true);           // a quiet re-ask while the AI fills in doesn't turn the buttons to "Mapping…" every 5 s
    setError(null); if (!o.refresh && !o.keep) { setR(null); setDive(null); setPrices(null); setNews(null); setBiz(null); setIpos(null); setCome({}); setShownFor(""); setWhole(false); }
    try { const out = await researchApi.sector(region, theme, !!o.refresh); if (mine === seq.current) setR(out); }
    catch (e) { if (mine === seq.current) setError((e as Error).message); }
    finally { if (mine === seq.current) setBusy(false); }
  };
  useEffect(() => {
    setText(q);
    // site87: an old link to one market's country-named theme under the other market is never mapped there (the API refuses it too)
    if (q && foreignTheme(q, region)) { seq.current++; setR(null); setBusy(false); setDive(null); setError(`“${q}” is a theme of ${region === "US" ? "India" : "the US"}, so it isn't mapped in ${region === "US" ? "the US" : "India"}. Pick a theme of this market.`); return; }
    if (q) {
      run(q);
      // S4 (Release 225): its figures are asked for beside its map, not once that is in (0.4 s on a desktop, 1.4 s on a phone before they were
      // even asked for); a theme that isn't mapped yet is asked again when it is, as before
      ahead.current = { id: `${region}|${q}`, got: themeApi.diveKept(region, q).then((d) => (partWait(d) ? null : d)).catch(() => null) };
    }
    else { seq.current++; setR(null); setError(null); setBusy(false); setDive(null); }
    /* eslint-disable-next-line react-hooks/exhaustive-deps */
  }, [q, region]);
  // site87 (owner: India's "India defence" open, then "$ United States" mapped "India defence" in the US): a market switch closes the open
  // theme back to the chooser, then opens the other market's own theme of the same name only if its library has one ("Defence" →
  // "Aerospace and defense"); never one naming the other country
  const at = useRef(region);
  at.current = region;
  const library = useLibrary(region, text), items = (library.items ?? []).filter((i) => !foreignTheme(i.name, region));
  const switchMarket = (to: Market) => {
    if (to === region) return;
    const open = q;
    setText("");
    setRegion(to, (p) => p.delete("q"));
    if (!open) return;
    void (async () => {
      for (const name of twinNames(open, to)) {
        try {
          const hit = sameByName((await themeApi.suggest(to, name)).items, name);
          if (!hit || at.current !== to || foreignTheme(hit.name, to)) continue;
          const p = new URLSearchParams(window.location.search);
          if (p.get("q")) return;                 // the reader has picked a theme meanwhile
          p.set("region", to); p.set("q", hit.name); setParams(p, { replace: true });
          return;
        } catch { /* the library couldn't be read: stay on the chooser */ }
      }
    })();
  };

  // the numbers load beside the map: each card fills when its own read is in
  const key = r ? `${q}|${region}|${r.generated_at}|${r.placements?.placed ?? 0}|${r.placements?.pending ?? 0}|${r.older ? "older" : ""}` : "";
  useEffect(() => {
    if (!r || !q) return;
    let live = true;
    // the shown numbers stay while the theme is read again (owner, 7 Nov: "it was vanishing all the data for a sec and then bringing it
    // all back"); a new theme or market clears them in run()
    setDiveError(null);
    const again = refreshed.current; refreshed.current = false;
    // LIVE10A-008: a kept dive behind a newer close comes at once marked "updating" while the server reads the new one; the page asks
    // again a few times, quietly, and takes the new one when it is in
    let newsTimer: ReturnType<typeof setTimeout> | undefined;
    let diveTimer: ReturnType<typeof setTimeout> | undefined, diveTries = 0, firstTries = 0;
    const first = !again && ahead.current?.id === `${region}|${q}` ? ahead.current.got : null;
    ahead.current = null;
    const getDive = (fresh: boolean, asked: Promise<Dive | null> | null = null): Promise<void> => (asked ?? Promise.resolve(null)).then((got) => got ?? themeApi.dive(region, q, fresh)).then((d) => {
      if (!live) return;
      if (partWait(d)) {
        if (++firstTries > FIRST_TRIES) { setDiveError("This theme's figures are still being worked out. Try again in a few minutes."); return; }
        diveTimer = setTimeout(() => getDive(false), Math.min(30, Math.max(3, Number(d.retry_after) || 8)) * 1000);
        return;
      }
      setDive(d);
      if (d.updating && ++diveTries <= DIVE_TRIES) diveTimer = setTimeout(() => getDive(false), DIVE_EVERY_MS);
    }).catch((e) => { if (live && !diveTries) setDiveError((e as Error).message); });
    getDive(again, first);
    setNewsBusy(true); themeApi.news(region, q).then((n) => {
      if (!live) return;
      setNews(n.items);
      // Release 236: a list of an earlier day is shown at once and today's asked for a little later, quietly
      if (n.updating) newsTimer = setTimeout(() => { themeApi.news(region, q).then((x) => { if (live) setNews(x.items); }).catch(() => undefined); }, NEWS_AGAIN_MS);
    }).catch(() => live && setNews(null)).finally(() => { if (live) { setNewsBusy(false); came("news"); } });
    themeApi.business(region, q).then((b) => live && setBiz(b)).catch(() => live && setBiz(null));
    // LIVE7A-007: the server matches new listings beside the request and answers "pending" meanwhile; the page asks again a few times
    let ipoTimer: ReturnType<typeof setTimeout> | undefined, ipoTries = 0;
    const listings = () => themeApi.listings(region, q).then((l) => {
      if (!live) return;
      came("listings");
      // LIVE9A-022: still matching after the last ask: said as not checked, never "Loading the issues…" left on the page
      if (l.pending && ipoTries + 1 >= LISTING_TRIES) { setIpos({ items: [], checked: false }); return; }
      setIpos(l);
      if (l.pending && ++ipoTries < LISTING_TRIES) ipoTimer = setTimeout(listings, PRICE_EVERY_MS);
    }).catch(() => { if (live) { came("listings"); setIpos({ items: [], checked: false }); } });
    listings();
    return () => { live = false; if (ipoTimer) clearTimeout(ipoTimer); if (diveTimer) clearTimeout(diveTimer); if (newsTimer) clearTimeout(newsTimer); setNewsBusy(false); };
    /* eslint-disable-next-line react-hooks/exhaustive-deps */
  }, [key]);
  // prices: read at a gentle pace on the server; asked again while some companies are still waiting
  useEffect(() => {
    if (!dive || !q || dive.members === 0) { setPrices(null); setPricesBusy(false); if (dive) came("prices"); return; }
    let live = true, tries = 0, timer: ReturnType<typeof setTimeout> | undefined;
    const asked = countedOf(dive).sort((a, b) => (b.cap ?? 0) - (a.cap ?? 0)).slice(0, 100).map((c) => c.symbol);
    // busy while a read is out or another is coming: the bar stops when the page stops asking, even with some prices still not read
    // (owner, 7 Nov: "after finishing it's still loading")
    // LIVE10A-008: the bar shows for the first read only; the companies still waiting are asked for again quietly and the note under the
    // table says how many are not read yet ("Reading the rest of the companies' price histories…" stayed on Semiconductors and Automotive)
    const go = () => {
      if (!tries) setPricesBusy(true);
      themeApi.prices(region, q, asked).then((p) => {
        if (!live) return;
        came("prices");
        setPrices(p);
        setPricesBusy(false);
        if (p.pending > 0 && ++tries < PRICE_TRIES) timer = setTimeout(go, PRICE_EVERY_MS);
      }).catch(() => { if (live) { setPricesBusy(false); came("prices"); } });
    };
    go();
    return () => { live = false; if (timer) clearTimeout(timer); setPricesBusy(false); };
    /* eslint-disable-next-line react-hooks/exhaustive-deps */
  }, [dive]);

  const go = (t: string) => { if (!t.trim()) return; const p = new URLSearchParams(params); p.set("q", t); p.set("region", region); setParams(p); };
  const pl = r?.placements;
  const working = r?.ai?.state === "working";
  const pending = working || (!!pl && !pl.checked && (pl.pending > 0 || pl.industries_by === "pending"));
  const tries = useRef(0);
  const [stopped, setStopped] = useState(false);       // the page asked CHECK_TRIES times and stopped: no bar that never ends
  useEffect(() => { tries.current = 0; setStopped(false); }, [q, region]);
  useEffect(() => {
    if (!pending) return;
    if (tries.current >= CHECK_TRIES) { setStopped(true); return; }
    const t = setTimeout(() => { tries.current++; run(q, { keep: true }); }, CHECK_EVERY_MS);
    return () => clearTimeout(t);
    /* eslint-disable-next-line react-hooks/exhaustive-deps */
  }, [pending, r]);
  const olderTries = useRef(0);
  useEffect(() => { olderTries.current = 0; }, [q, region]);
  useEffect(() => {
    if (!r?.older?.rechecking || olderTries.current >= OLDER_TRIES) return;
    const t = setTimeout(() => { olderTries.current++; run(q, { keep: true }); }, OLDER_EVERY_MS);
    return () => clearTimeout(t);
    /* eslint-disable-next-line react-hooks/exhaustive-deps */
  }, [r]);
  const draftIt = async () => {
    setDraft("Drafting…");
    try { const d = await themeApi.draft(region, q); setDraft(d.result === "nothing notable" || d.result === "too few figures" ? "The theme needs two layers with margin figures for a post." : d.slug ? `Draft saved (${d.result}). It is hidden: read it under Admin, Blog, and publish it there if it is right.` : `Not drafted: ${d.problem ?? d.result}.`); }
    catch (e) { setDraft((e as Error).message); }
  };
  /* e2e198 (rm199 serves the engine's page for every theme): while the AI map is still being written, the engine's model has no layer and
   * counts no company, so its page would read "0 companies counted" in place of the exchange's own companies of the theme (LIVE3-001: they
   * show within seconds, the map fills in after). Until the map is in, a page that counts no company gives way to the companies list. */
  const v2Dive = isV2(dive) && !(working && dive.members === 0) ? dive : null;
  const id = `${region}|${q}`;
  const mapped = !!r && (!pending || stopped || r.ai?.state === "failed" || (!!v2Dive && v2Dive.members > 0));
  const ready = mapped && (!!diveError || (!!dive && EXTRAS.every((k) => come[k])));
  useEffect(() => { if (ready) setShownFor(id); }, [ready, id]);
  const hasDive = !!dive;
  useEffect(() => {
    if (!hasDive) return;
    const t = setTimeout(() => EXTRAS.forEach(came), EXTRAS_MS);
    return () => clearTimeout(t);
  }, [hasDive, id]);
  const show = !!r && (ready || shownFor === id);
  // every price summary on the page is of the companies the theme counts (lib/themeCard)
  const shownPrices = useMemo(() => countedPrices(prices, dive), [prices, dive]);
  // F5: the engine's page is drawn in pieces (components/theme/usePieces); what stands under it (news, today's prices, new listings) comes when
  // its last section is in, so nothing on the page is pushed down and the one loading bar is the page's end until then
  const below = !v2Dive || whole;
  // LIVE6-017: the section links sit at the top, under the theme's head, not halfway down the page after the companies
  // r2c: a theme the engine serves as a v2 page links to the page's own sections
  const nav = r && v2Dive ? v2Nav(v2Dive) : r ? [
    { id: "theme-members", label: "Companies" },
    ...(dive && dive.members > 0 ? [{ id: "theme-chain", label: "The chain" }] : []), ...(dive?.layers.some((l) => l.companies.length > 0) ? [{ id: "layer-0", label: "Layers" }] : []), ...(dive?.subs.length ? [{ id: "theme-subs", label: "Sub-themes" }] : []),
    ...(r.tailwinds.length + r.risks.length > 0 ? [{ id: "theme-claims", label: "Tailwinds and risks" }] : []), ...(dive ? [{ id: "theme-news", label: "Latest" }] : []),
    ...(dive && dive.members > 0 ? [{ id: "numbers-size", label: "The theme in numbers" }, { id: "numbers-leaders", label: "Every company" }] : []),
  ] : [];
  return (
    <div className="k-page">
      {/* owner, 18 Nov ("fix ui dude"): one line under the title; how a theme is mapped is behind the (i) */}
      <CalmHead eyebrow={eyebrowOf("/research/themes")} title="Pick an industry, see every company in it"
        lede="Each theme opens with its parts, its companies and their numbers." infoLabel="How a theme is mapped"
        info="Every listed company the exchange classifies in the theme's industries is in it; the AI maps them along the chain and adds companies from other industries, each checked against its own description. The margins, growth and prices beside them are worked out from reported figures." />
      <ThemeBox region={region} setRegion={switchMarket} text={text} setText={setText} current={q} busy={busy} items={items} ready={!!library.items || library.failed} onGo={go} />
      {/* the redesign (30 Dec 2026): every ready theme as a box; with a theme open they are the short row of chips in the box above, so the theme comes first */}
      {!q && <ThemeBoxes rows={library.items && themeRows(items, library.years, shortTheme)} day={library.years?.day ?? null} typed={text.trim()} failed={library.failed} onPick={go} onAgain={library.again} />}
      {/* R19: the themes the person saved, each with when it was last read, Open, Update (what changed since), Rename and Remove */}
      <SavedList kind="theme" id="saved-themes" title="Your saved themes" />
      {!q && <ThemeHolds />}
      {error && <ErrorState title="The theme couldn't be mapped" action={{ label: "Try again", onClick: () => run(q, { refresh: true }) }}>{error}</ErrorState>}
      {q && !show && !error && (
        <Card testId="theme-loading"><Working label={working && !r?.generated_at
          ? "Mapping this theme for the first time. It can take a minute or two, and opens here whole."
          : `Loading ${q}: its companies, figures, news and prices`} /></Card>
      )}
      {r && show && (
        <>
          {/* Release 241 (the owner's pick, 26 Dec): the theme's name and what it is, its buttons beside them, how fresh it is, then one card: how it did
              against the index, every company as a circle, what it is made of, its figures and its files */}
          <div className="viz-title theme-title" data-testid="theme-title">
            <h2 className="theme-name">{r.sector}</h2>
            {/* the theme's own actions in one line: questions about it (feat207ask, only while the owner has it on), keep it, share it, see it as a map (L4) */}
            <div className="k-row" data-testid="theme-actions">
              {v2Dive && <AskDeck kind="theme" region={region} subject={q} name={q} />}
              <SaveButton kind="theme" label="Save theme" name={r.sector || q} params={{ q, region }} snap={() => (themeReady(r) ? themeSnap(r) : null)} />
              {r.value_chain.some((v) => v.companies.length > 0) && <HeatmapLink q={q} region={region} />}
              {themeReady(r) && <ShareResearchButton kind="theme" region={region} target={q} label="this theme" />}
            </div>
            <div className="k-stack theme-about">
              {(r.intro || r.summary) && <p className="k-lede" data-testid={r.intro ? "theme-intro" : undefined}>{r.intro || r.summary}</p>}
              {/* LIVE13A-020 (LIVE12A-021): after a colon the phrase keeps its own capital ("converges on Leading-edge…" read as a typo) */}
              {r.core && <p className="k-small">The point everything converges on: <b>{r.core}</b>.</p>}
            </div>
            <div className="viz-title-foot">
              <StoredStamp at={r.generated_at > 0 ? r.generated_at : null} tz={marketTz(region)} busy={busy || rf.busy} onRefresh={refresh}
                label={mapStamp(r.generated_at > 0 ? r.generated_at : null, r.older?.at ?? r.checked_at, writtenAt(r.generated_at, marketTz(region)), fmtDate, marketTz(region))} />
              <StoredNote busy={rf.busy} state={rf.state} at={r.generated_at > 0 ? r.generated_at : null} tz={marketTz(region)} />
              {/* serve170: the version served has known issues (the server's list; P0 findings only): said at the top, listed on request */}
              <KnownIssuesNote dive={dive} />
              {olderNote(r.older, fmtDate) && <p className="k-note" data-testid="theme-older">{olderNote(r.older, fmtDate)}</p>}
            </div>
          </div>
          <ThemeCard dive={dive} prices={shownPrices} busy={pricesBusy} region={region}
            /* Release 231 (the owner, 25 Dec): the files as cards on the page, each saying what it is, not behind a Download button */
            files={<ThemeDownloads r={r} dive={dive} region={region} theme={q} />} />
          {(themeFunds(r.etfs).funds.length > 0 || themeFunds(r.etfs).broad > 0) && (
            <Card testId="theme-funds">
              {themeFunds(r.etfs).funds.length > 0 && <>
                <CardHead title="Funds that track the theme" />
                <DataTable label="Funds that track the theme" columns={[
                  { key: "t", header: "Fund", rowHeader: true, cell: (e: (typeof r.etfs)[number]) => <Link className="link" to={`/research/${region}/${encodeURIComponent(e.ticker)}`}><b>{e.ticker}</b></Link> },
                  { key: "n", header: "Name", wrap: true, cell: (e) => fundName(e.name) }]} rows={themeFunds(r.etfs).funds} rowKey={(e) => e.ticker} />
              </>}
              {/* LIVE11A-011: a whole-market index fund is not offered as a theme's fund; said once */}
              {themeFunds(r.etfs).broad > 0 && <p className="k-note" data-testid="theme-funds-broad">{themeFunds(r.etfs).broad === 1 ? "A fund that tracks the whole market is left out: it holds far more than this theme." : `${themeFunds(r.etfs).broad} funds that track the whole market are left out: they hold far more than this theme.`}</p>}
            </Card>
          )}
          {pending && stopped && <p className="k-note" data-testid="theme-still-checking">Some of this theme's checks are still running. Refresh to see them.</p>}
          {r.ai?.state === "failed" && (
            <Notice tone="warn" action={{ label: "Try again", onClick: () => run(q, { keep: true }) }}>
              The theme's layers couldn't be finished just now. The companies below are the exchange's own classification.
            </Notice>
          )}
          {nav.length > 1 && <PageNav items={nav} />}
          {/* web246 (the owner's pick 46): every company in its part, with the filters and the table; what the page had below its card stands below this */}
          {dive && <PartByPart key={id} r={r} dive={dive} prices={shownPrices} region={region} theme={q} />}
          {!v2Dive && <MembersCard r={r} region={region} dive={dive} />}
          {diveError && <ErrorState title="The theme's numbers couldn't be loaded" action={{ label: "Try again", onClick: () => run(q, { keep: true }) }}>{diveError}</ErrorState>}
          {dive && (
            <>
              {dive.updating && <p className="k-note" data-testid="theme-dive-updating">{DIVE_UPDATING}</p>}
              {/* r2c: the theme engine's v2 page, when the server sent one, in place of the v1 cards from here to the sub-themes */}
              {v2Dive ? <ThemeV2 dive={v2Dive} later={V2_LATER} onWhole={setWhole} /> : <>
              {dive.members === 0 ? (working ? null :          /* e2e198: while the map is written, the Working bar says so; this line is for after */
                <Card><p className="k-small">No company in this theme has stored figures yet: none is in an official industry of the theme, and none the map named has a description that shows it does the work. Try a more specific theme.</p></Card>
              ) : <ChainCard dive={dive} />}
              {dive.figures && dive.figures.of > dive.figures.shown && <p className="k-note">The figures below are for {dive.figures.shown} of the theme's {dive.figures.of.toLocaleString("en-IN")} companies: every one the map names, then the largest of the rest by market value.</p>}
              {biz && !biz.allowed && dive.region === "IN" && <p className="k-note">Operating figures that companies file between results (monthly sales, output, traffic) are on the Basic plan.</p>}
              {/* LIVE9A-022: a layer with no listed company is named in one line, not a card of its own that says it is empty */}
              {dive.layers.filter((l) => l.companies.length > 0).map((l, i) => <LayerCard key={l.layer} layer={l} i={i} region={dive.region} business={bizFor(biz, l)} />)}
              {emptyLayerLines(dive.layers).map((t) => <p key={t} className="k-note" data-testid="layers-empty">{t}</p>)}
              <SubThemesCard dive={dive} business={biz} />
              </>}
              {below && <ThemeLinksCard region={dive.region} theme={q} />}
            </>
          )}
          {!v2Dive && <ClaimsCard tailwinds={r.tailwinds} risks={r.risks} />}
          {dive && below && <NewsCard items={news} loading={newsBusy} />}
          {v2Dive && below && <V2LiveCards dive={v2Dive} prices={shownPrices} pricesBusy={pricesBusy} />}
          {dive && v2Dive && below && <ListingsCard items={ipos && ipos.checked ? ipos.items : null} checked={(ipos?.checked || ipos?.pending) ?? true} region={dive.region} />}
          {dive && !v2Dive && dive.members > 0 && (
            <>
              <h2 className="k-section-title" id="theme-numbers">The theme in numbers</h2>
              <p className="k-note">Reported figures from each company's stored page{dive.as_of ? `, prices to the ${fmtDate(dive.as_of)} close${dive.as_of_older ? ` (${dive.as_of_older.toLocaleString("en-IN")} ${dive.as_of_older === 1 ? "company" : "companies"} at an earlier close)` : ""}` : ""}; the sections below say what each is on.</p>
              <NumbersCards dive={dive} prices={shownPrices} pricesBusy={pricesBusy} />
              <ListingsCard items={ipos && ipos.checked ? ipos.items : null} checked={(ipos?.checked || ipos?.pending) ?? true} region={dive.region} />
            </>
          )}
          {below && <CardNote summary="About this page"><p>The text on this page that describes how a layer or sub-theme works is written by AI from general knowledge, with no figures. Every company of the theme's official industries is listed, whatever the AI says; a company the AI added from another industry is kept only while its own description doesn't show otherwise, with its words shown where they confirm the work. Every figure is from the companies' reported numbers or stored pages, with its year and basis.</p></CardNote>}
          {/* on every theme with figures (owner, 7 Nov: "did you remove the blog button for me too?": it showed only when the figures were notable); the
              page's very last row (R217, the owner, 24 Dec), under everything a reader sees */}
          {me?.is_admin && dive && below && dive.members > 0 && (
            <div className="k-row" data-testid="theme-blog">
              <Badge tone="plain">Only you see this</Badge>
              <span className="k-small k-muted">{draft ?? (dive.notable.length > 0
                ? "The figures show something notable. A draft post can be made from them; it stays hidden until you publish it."
                : "A draft post can be made from this theme's figures; it stays hidden until you publish it.")}</span>
              <button type="button" className="btn quiet sm" onClick={draftIt} disabled={draft === "Drafting…"}>Draft a blog post</button>
            </div>
          )}
        </>
      )}
    </div>
  );
}

/** The theme box (owner, 18 Nov: "fix ui dude"): the market switch, the box and "Map it" on one row; under it the market's ready themes as
 *  compact chips, A to Z, each with the day its map was updated inside it (site87, owner: 31 equal heavy pills, a "Fewer themes" button and a
 *  tooltip over the next row); then the ideas this market's chips don't already show (never the same theme twice, never the other market's). */
function ThemeBox({ region, setRegion, text, setText, current, busy, items, ready, onGo }: { items: LibraryTheme[]; /** the library has answered: an idea it already holds is never offered first */ ready: boolean; region: "IN" | "US"; setRegion: (r: "IN" | "US") => void; text: string;
  setText: (t: string) => void; current: string; busy: boolean; onGo: (t: string) => void }) {
  const matching = items.filter((i) => i.name.toLowerCase() !== current.trim().toLowerCase());
  const ideas = ready ? ideasBeside(THEME_IDEAS[region], items, region, shortTheme) : [];
  return (
    <Card className="theme-box">
      <form className="theme-map" aria-label="Map a theme" onSubmit={(e) => { e.preventDefault(); onGo(text); }}>
        <RegionSwitch region={region} setRegion={setRegion} />
        <div className="theme-field">
          <label htmlFor="theme-q" className="sr-only">Theme</label>
          <input id="theme-q" className="k-input" value={text} onChange={(e) => setText(e.target.value)}
            placeholder={region === "IN" ? "Any sector or trend, like defence or railways" : "Any sector or trend, like data centers"} />
          <button className="btn" disabled={busy}>{busy ? "Mapping…" : "Map it"}</button>
        </div>
      </form>
      {current && <ReadyGrid items={matching} onPick={onGo} />}
      {ideas.length > 0 && (
        <div className="k-row theme-ideas" data-testid="theme-ideas"><span className="k-small k-muted">New ideas to map</span>
          {ideas.map((t) => <button key={t} type="button" className="theme-chip idea" onClick={() => onGo(t)}>{t}</button>)}</div>
      )}
    </Card>
  );
}

/** The shared library: themes StratLab has mapped and kept once for everyone that match what's typed, so a search for one of them opens
 *  at once (R19). Not this account's reading history, so it is headed "Ready to open" with the date the map was updated (LIVE6-012).
 *  Signed-in only, as the page is; nothing shows until there is one. */
function useLibrary(region: "IN" | "US", typed: string) {
  const [got, setGot] = useState<{ region: string; items: LibraryTheme[] | null; failed: boolean }>({ region, items: null, failed: false });
  const [years, setYears] = useState<{ region: string; is: ThemeYears } | null>(null), [n, setN] = useState(0);
  useEffect(() => {
    let live = true;
    const t = setTimeout(() => {
      themeApi.suggest(region, typed.trim()).then((x) => live && setGot({ region, items: x.items.filter((i) => !i.region || i.region === region), failed: false }))
        .catch(() => live && setGot({ region, items: null, failed: true }));
    }, typed ? 250 : 0);
    return () => { live = false; clearTimeout(t); };
  }, [region, typed, n]);
  // what each theme's middle company did over a year: asked for beside them, so the themes never wait for their bars
  useEffect(() => { let live = true; themeApi.years(region).then((is) => live && setYears({ region, is })).catch(() => undefined); return () => { live = false; }; }, [region, n]);
  const mine = got.region === region;      // site87: never a moment of the other market's themes after a switch
  return { items: mine ? got.items : null, failed: mine && got.failed, years: years?.region === region ? years.is : null, again: () => setN((k) => k + 1) };
}

/** Lines of chips the ready area shows before it scrolls inside itself (it scrolls only when that hides three lines or more). */
const READY_LINES = 3;

/** Ready to open: every ready theme of the market as a compact chip, A to Z: its short name only, no date (site88; its full name in the
 *  chip's accessible name, no hover box over the next chips). Past READY_LINES lines the area scrolls inside
 *  itself, so no "All N themes" / "Fewer themes" button (site87, owner: no show-more control on any list). */
function ReadyGrid({ items, onPick }: { items: LibraryTheme[]; onPick: (t: string) => void }) {
  const grid = useRef<HTMLDivElement>(null);
  const [over, setOver] = useState(false);
  const sorted = [...items].sort((a, b) => shortTheme(a.name).localeCompare(shortTheme(b.name)));
  useLayoutEffect(() => {
    const el = grid.current;
    if (!el) return;
    const look = () => {
      el.style.maxHeight = "";
      const kids = Array.from(el.children) as HTMLElement[];
      const tops = Array.from(new Set(kids.map((k) => Math.round(k.offsetTop)))).sort((a, b) => a - b);
      const cut = tops.length - READY_LINES >= 3 ? tops[READY_LINES] : null;
      el.toggleAttribute("data-over", cut != null);
      if (cut != null) el.style.maxHeight = `${cut - 4}px`;
      el.toggleAttribute("data-more", cut != null && el.scrollHeight - el.clientHeight - el.scrollTop > 2);
      setOver(cut != null);
    };
    look();
    const more = () => el.toggleAttribute("data-more", el.hasAttribute("data-over") && el.scrollHeight - el.clientHeight - el.scrollTop > 2);
    el.addEventListener("scroll", more, { passive: true });
    const stop = watchSize(el.parentElement ?? el, look);
    return () => { stop(); el.removeEventListener("scroll", more); };
  }, [sorted.length]);
  if (!items.length) return null;
  return (
    <div className="theme-already" data-testid="theme-already">
      <span className="k-small k-muted" id="theme-ready-head">{LIBRARY_HEAD}</span>
      <div className="theme-ready" ref={grid} role={over ? "region" : undefined} aria-labelledby={over ? "theme-ready-head" : undefined} tabIndex={over ? 0 : undefined}>
        {/* site88 (owner, "Cement 13 Nov"): no date on the chips at all, the name only; the theme's own page keeps its dates */}
        {sorted.map((i) => {
          return (
            <button key={i.q} type="button" className="theme-chip" aria-label={libraryLabel(i, false)} onClick={() => onPick(i.name)}>
              <span className="theme-chip-name">{shortTheme(i.name)}</span>
            </button>
          );
        })}
      </div>
    </div>
  );
}
