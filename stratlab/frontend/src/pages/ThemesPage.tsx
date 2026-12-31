import { useEffect, useMemo, useRef, useState } from "react";
import { useLocation, useSearchParams } from "react-router-dom";
import { useApp } from "../lib/app";
import { fmtDate, marketTz, writtenAt } from "../lib/format";
import { eyebrowOf } from "../lib/eyebrow";
import { THEME_IDEAS, researchApi, useRegion, type SectorAI } from "../lib/research";
import { DIVE_UPDATING, mapStamp, olderNote, partWait, shortTheme, themeApi, type Business, type Dive, type LibraryTheme, type Listing, type NewsRow, type Prices, type ThemeYears } from "../lib/theme";
import { sameDive } from "../lib/themeFormat";
import { StoredNote, StoredStamp, useStoredRefresh } from "../components/StoredStamp";
import { RegionSwitch } from "../components/Research";
import { ShareResearchButton } from "../components/ShareResearch";
import { isV2, KnownIssuesNote, ThemeDownloads } from "../components/ThemeDive";
import { HeatmapLink, ThemeCard, ThemeFigures, themeLine } from "../components/theme/ThemeCard";
import { ThemeMade } from "../components/theme/ThemeMade";
import { ThemeUnder } from "../components/theme/ThemeUnder";
import { asOfLine } from "../components/theme/DocSpecView";
import { planNote } from "../components/theme/docspec";
import { boxOfThemeLink, partSections } from "../lib/themePage";
import { seekTo } from "../lib/seekTo";
import { Box } from "../components/kit/blocks";
import { ThemeBoxes, ThemeHolds } from "../components/theme/ThemeBoxes";
import { themeRows } from "../lib/themeBoxes";
import { countedPrices, members as countedOf } from "../lib/themeCard";
import { AskDeck } from "../components/AskDeck";
import { SaveButton, SavedList } from "../components/SavedSearches";
import { themeReady, themeSnap } from "../lib/savedSnap";
import { Badge, Card, ErrorState, Notice, Working } from "../components/kit";
import { CalmHead, useOpenRow } from "../components/viz";
import { DEMERGER_LINE } from "../components/DemergerNote";
import { foreignTheme, ideasBeside, sameByName, twinNames, type Market } from "../lib/themeMarket";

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
/** the page's name for the boxes the reader opened (components/viz Behind) */
const PAGE = "theme";

export function ThemesPage() {
  const [region, setRegion] = useRegion();
  const [params, setParams] = useSearchParams();
  const { me } = useApp();
  const q = params.get("q") ?? "";
  const [text, setText] = useState("");       // what is typed for the next theme: the open one is the page's title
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
    setError(null); if (!o.refresh && !o.keep) { setR(null); setDive(null); setPrices(null); setNews(null); setBiz(null); setIpos(null); setCome({}); setShownFor(""); }
    try { const out = await researchApi.sector(region, theme, !!o.refresh); if (mine === seq.current) setR(out); }
    catch (e) { if (mine === seq.current) setError((e as Error).message); }
    finally { if (mine === seq.current) setBusy(false); }
  };
  useEffect(() => {
    setText("");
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
      setDive((was) => sameDive(was, d) ? was : d);          // speed260: a page only looked at again ("checking") stays as it stands: nothing is drawn or asked again
      if (d.updating && ++diveTries <= DIVE_TRIES) diveTimer = setTimeout(() => getDive(false), DIVE_EVERY_MS);
      else if (d.checking && ++diveTries <= DIVE_TRIES) diveTimer = setTimeout(() => getDive(false), DIVE_EVERY_MS);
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
  // the deck's sections by part; a link to a section, or to a card the page had before its boxes, opens the box it stands in
  const sections = useMemo(() => partSections(dive?.layers ?? [], v2Dive?.docspec_web.sections ?? []), [dive, v2Dive]);
  const { hash } = useLocation(), part = decodeURIComponent(hash.slice(1)), openRow = useOpenRow(PAGE), linked = show && dive ? boxOfThemeLink(part, sections) : null;
  // opening a box writes the address anew, without the part the link named, so the search for that part lives on until the next link or theme
  const seeking = useRef<() => void>(undefined);
  useEffect(() => { if (!part || !show) return; if (linked) openRow(linked); seeking.current?.(); seeking.current = seekTo(part); }, [linked, part, show]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => () => { seeking.current?.(); seeking.current = undefined; }, [id]);
  const model = v2Dive ? asOfLine(v2Dive.docspec_web, "Figures from the theme's model") : null, plan = v2Dive ? planNote(v2Dive) : null, older = r ? olderNote(r.older, fmtDate) : null;
  const saved = <SavedList kind="theme" id="saved-themes" title="Your saved themes" />, fresh = busy || rf.busy;
  const boxes = <ThemeBoxes rows={library.items && themeRows(items, library.years, shortTheme)} day={library.years?.day ?? null} typed={text.trim()} failed={library.failed} onPick={go} onAgain={library.again} />;
  const ideas = library.items || library.failed ? ideasBeside(THEME_IDEAS[region], items, region, shortTheme) : [];
  return (
    <div className="k-page">
      {q ? (
        <div className={show || error ? "theme-title" : "theme-title wait"} data-testid="theme-title">
          <CalmHead title={r && show ? r.sector || q : q} label="Theme" lede={show ? themeLine(dive, shownPrices) : undefined}
            info={show ? "The listed companies of this industry, part by part, from their own reports and the market's prices. Facts, not advice." : undefined} infoLabel="About this page">
            {/* the theme's own actions in one line: see it as a map (L4), share it, keep it, questions about it (feat207ask, only while the owner has it on) */}
            {r && show && <div className="k-row" data-testid="theme-actions">
              {r.value_chain.some((v) => v.companies.length > 0) && <HeatmapLink q={q} region={region} />}
              {themeReady(r) && <ShareResearchButton kind="theme" region={region} target={q} label="this theme" />}
              <SaveButton kind="theme" label="Save theme" name={r.sector || q} params={{ q, region }} snap={() => (themeReady(r) ? themeSnap(r) : null)} />
              {v2Dive && <AskDeck kind="theme" region={region} subject={q} name={q} />}
            </div>}
          </CalmHead>
        </div>
      ) : (
        /* owner, 18 Nov ("fix ui dude"): one line under the title; how a theme is mapped is behind the (i) */
        <CalmHead eyebrow={eyebrowOf("/research/themes")} title="Pick an industry, see every company in it"
          lede="Each theme opens with its parts, its companies and their numbers." infoLabel="How a theme is mapped" info={HOW_MAPPED} />
      )}
      <ThemeBox region={region} setRegion={switchMarket} text={text} setText={setText} current={q} busy={busy} items={items} ideas={ideas} onGo={go} />
      {/* the redesign (30 Dec 2026): every ready theme as a box; with a theme open the first of them stand in the box above and the rest in "More themes", so the theme comes first */}
      {!q && boxes}
      {/* R19: the themes the person saved, each with when it was last read, Open, Update (what changed since), Rename and Remove */}
      {!q && saved}
      {!q && <ThemeHolds />}
      {error && <ErrorState title="The theme couldn't be mapped" action={{ label: "Try again", onClick: () => run(q, { refresh: true }) }}>{error}</ErrorState>}
      {q && !show && !error && (
        <Card testId="theme-loading"><Working label={working && !r?.generated_at
          ? "Mapping this theme for the first time. It can take a minute or two, and opens here whole."
          : `Loading ${q}: its companies, figures, news and prices`} /></Card>
      )}
      {r && show && (
        <>
          {/* the owner's approved page (30 Dec 2026): how it did against the index with every company as a circle, six figures, what the theme is, its files, what it is made of, its
              companies part by part, and a box for everything else */}
          {/* e2e198: while the map is written, the Working bar says so; "no company has figures" is for after */}
          {!(working && dive?.members === 0) && <ThemeCard dive={dive} prices={shownPrices} busy={pricesBusy} region={region} />}
          {dive && <ThemeFigures dive={dive} prices={shownPrices} region={region} />}
          <Box title="What this theme is" testId="theme-about" tools={<StoredStamp at={null} tz={marketTz(region)} busy={fresh} onRefresh={refresh} />}>
            <div className="theme-section">
              {(r.intro || r.summary) && <p className="theme-words" data-testid={r.intro ? "theme-intro" : undefined}>{r.intro || r.summary}</p>}
              {/* LIVE13A-020 (LIVE12A-021): after a colon the phrase keeps its own capital ("converges on Leading-edge…" read as a typo) */}
              {r.core && <p className="k-small">The point everything converges on: <b>{r.core}</b>.</p>}
              <div className="theme-stamps">
                {r.generated_at > 0 && <p className="k-note" data-testid="stored-at">{mapStamp(r.generated_at, r.older?.at ?? r.checked_at, writtenAt(r.generated_at, marketTz(region)), fmtDate, marketTz(region))}</p>}
                {model && <p className="k-note" data-testid="theme-v2-asof">{model}</p>}
              </div>
              <StoredNote busy={rf.busy} state={rf.state} at={r.generated_at > 0 ? r.generated_at : null} tz={marketTz(region)} />
              {/* serve170: the version served has known issues (the server's list; P0 findings only): said at the top, listed on request */}
              <KnownIssuesNote dive={dive} />
              {older && <p className="k-note" data-testid="theme-older">{older}</p>}
              {plan && <p className="k-note" data-testid="theme-v2-plan">{plan}</p>}
              {pending && stopped && <p className="k-note" data-testid="theme-still-checking">Some of this theme's checks are still running. Refresh to see them.</p>}
              {dive?.updating && <p className="k-note" data-testid="theme-dive-updating">{DIVE_UPDATING}</p>}
              {!v2Dive && dive?.figures && dive.figures.of > dive.figures.shown && <p className="k-note">The figures below are for {dive.figures.shown} of the theme's {dive.figures.of.toLocaleString("en-IN")} companies: every one the map names, then the largest of the rest by market value.</p>}
              {!v2Dive && biz && !biz.allowed && dive?.region === "IN" && <p className="k-note">Operating figures that companies file between results (monthly sales, output, traffic) are on the Basic plan.</p>}
            </div>
          </Box>
          {/* Release 231 (the owner, 25 Dec): the files as cards on the page, each saying what it is, not behind a Download button */}
          <ThemeDownloads r={r} dive={dive} region={region} theme={q} />
          {r.ai?.state === "failed" && (
            <Notice tone="warn" action={{ label: "Try again", onClick: () => run(q, { keep: true }) }}>
              The theme's layers couldn't be finished just now. The companies below are the exchange's own classification.
            </Notice>
          )}
          {diveError && <ErrorState title="The theme's numbers couldn't be loaded" action={{ label: "Try again", onClick: () => run(q, { keep: true }) }}>{diveError}</ErrorState>}
          <div className="k-view" data-testid={v2Dive ? "theme-v2" : undefined}>
            {dive && <ThemeMade key={`made-${id}`} page={PAGE} dive={dive} sections={sections} biz={biz} />}
            <ThemeUnder key={id} page={PAGE} r={r} dive={dive} web={v2Dive} parts={sections} prices={shownPrices} pricesBusy={pricesBusy} news={news} newsBusy={newsBusy} ipos={ipos} biz={biz} theme={q} region={region}
            more={<div className="theme-section">{boxes}<ThemeIdeas ideas={ideas} onGo={go} />{saved}</div>}
            made={<><p className="k-note">{HOW_MAPPED}</p><p className="k-note">{DEMERGER_LINE}</p><p className="k-note">The text on this page that describes how a layer or sub-theme works is written by AI from general knowledge, with no figures. Every company of the theme's official industries is listed, whatever the AI says; a company the AI added from another industry is kept only while its own description doesn't show otherwise, with its words shown where they confirm the work. Every figure is from the companies' reported numbers or stored pages, with its year and basis.</p></>} />
          </div>
          {/* on every theme with figures (owner, 7 Nov: "did you remove the blog button for me too?": it showed only when the figures were notable); the
              page's very last row (R217, the owner, 24 Dec), under everything a reader sees */}
          {me?.is_admin && dive && dive.members > 0 && (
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

const HOW_MAPPED = "Every listed company the exchange classifies in the theme's industries is in it; the AI maps them along the chain and adds companies from other industries, each checked against its own description. The margins, growth and prices beside them are worked out from reported figures.";
/** How many names stand beside the search while a theme is open. */
const TRIES = 5;

/** The search for a theme: the market switch, the box and "Map it" on one row. On the chooser the ideas this market's ready themes don't already show stand under it (never the same
 *  theme twice, never the other market's; site87); with a theme open, a few names to go to next, or those that match what is typed. */
function ThemeBox({ region, setRegion, text, setText, current, busy, items, ideas, onGo }: { items: LibraryTheme[]; /** the library has answered: an idea it already holds is never offered first */ ideas: string[]; region: "IN" | "US"; setRegion: (r: "IN" | "US") => void; text: string;
  setText: (t: string) => void; current: string; busy: boolean; onGo: (t: string) => void }) {
  const others = items.filter((i) => i.name.toLowerCase() !== current.trim().toLowerCase()).map((i) => ({ name: shortTheme(i.name), full: i.name }));
  const tries = [...others, ...ideas.map((t) => ({ name: t, full: t }))].slice(0, TRIES);
  return (
    <Card className={current && tries.length === 0 ? "theme-box wait" : "theme-box"}>
      <div className={current ? "theme-open" : "theme-section"}>
        <form className="theme-map" aria-label="Map a theme" onSubmit={(e) => { e.preventDefault(); if (text.trim()) return onGo(text); document.getElementById("theme-q")?.focus(); }}>
          <RegionSwitch region={region} setRegion={setRegion} />
          <div className="theme-field">
            <label htmlFor="theme-q" className="sr-only">Theme</label>
            <input id="theme-q" className="k-input" required title="Type a sector or a trend first" value={text} onChange={(e) => setText(e.target.value)}
              placeholder={current ? "Map another theme or sector" : region === "IN" ? "Any sector or trend, like defence or railways" : "Any sector or trend, like data centers"} />
            <button className="btn" disabled={busy}>{busy ? "Mapping…" : "Map it"}</button>
          </div>
        </form>
        {current && tries.length > 0 && <div className="theme-tries" data-testid="theme-tries"><span className="k-small k-muted">{text.trim() ? "Ready" : "Try"}</span>
          {tries.map((t) => <button key={t.full} type="button" className="theme-chip idea" aria-label={t.name === t.full ? undefined : `${t.name}, ${t.full}`} onClick={() => onGo(t.full)}>{t.name}</button>)}</div>}
        {!current && <ThemeIdeas ideas={ideas} onGo={onGo} />}
      </div>
    </Card>
  );
}
const ThemeIdeas = ({ ideas, onGo }: { ideas: string[]; onGo: (t: string) => void }) => (ideas.length === 0 ? null : (
  <div className="k-row theme-ideas" data-testid="theme-ideas"><span className="k-small k-muted">New ideas to map</span>
    {ideas.map((t) => <button key={t} type="button" className="theme-chip idea" onClick={() => onGo(t)}>{t}</button>)}</div>));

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
