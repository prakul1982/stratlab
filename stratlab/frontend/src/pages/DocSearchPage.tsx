import { homeRegion } from "../lib/homeMarket";
import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api, ApiError } from "../lib/api";
import { useApp } from "../lib/app";
import { eyebrowOf } from "../lib/eyebrow";
import { fmtDate, safeHref } from "../lib/format";
import { download as saveFile } from "../lib/share";
import { RegionSwitch } from "../components/Research";
import { bySector, COUNTS, DOC_VIEW, FILED, filedDays, filedValue, SHOWS, timeline, TINTS, whoSays, type WhoRow } from "../lib/docPicture";
import { readSaved, useSaved } from "../lib/saved";
import { useViewState } from "../lib/viewState";
import { CompanyPop } from "../components/CompanyPop";
import { SaveButton, SavedList } from "../components/SavedSearches";
import { Behind, BehindPart, CalmHead, filterChips, FilterBar, HowMade, Key, Lead, NameBars, parseCustom, Pick, PickMany, PictureWait, StackCols, ViewControls } from "../components/viz";
import { apiPath, lockedFilters, MATCHES, planLine, readQuery, snippetParts, matchSaid, totalLine, whereLine, writeQuery,
  type DocAnswer, type DocHit, type DocQuery, type DocRegion, type DocStatus } from "../lib/docSearch";
import { Badge, Card, CsvIcon, DataTable, EmptyState, ErrorState, PlanNote, ScrollList, Skeleton, Suggest, type Column, type SuggestItem } from "../components/kit";
import { IconSquare, type IconName, type Tint } from "../components/kit/blocks";
import { Figures } from "../components/invest/Figures";
import { useEvenPairs } from "../lib/evenPairs";
import "./docsearch.css";

/* Search inside filings and call transcripts: words or a phrase found in the companies' own documents (NIFTY 500 call
 * transcripts and investor presentations, S&P 500 annual reports and earnings releases), each hit a short extract with the
 * match marked and a link to the filed copy at its page. Signed-in only; the plan decides how many hits and which filters
 * (backend plans.DOC_SEARCH). web246 (the owner's pick 51): where the words are said first, quarter by quarter, by whom and in which
 * sectors, then every extract in the company's own words under it. Facts only: the companies' own words, in date or match order, never ranked as good or bad. */

const EXAMPLES = ["order book", "capacity utilisation", "\"price hike\"", "capex guidance"];

/** One extract, its matched words marked: text nodes only (snippetParts), never HTML from a document. */
function Extract({ html }: { html: string }) {
  return <p className="ds-extract">{snippetParts(html).map((p, i) => (p.hit ? <mark key={i}>{p.text}</mark> : <span key={i}>{p.text}</span>))}</p>;
}

function Hit({ h }: { h: DocHit }) {
  const [icon, tint] = kindLook(`${h.kind} ${h.kind_label}`);
  return (
    <li className="ds-hit" data-hit={h.id}>
      <IconSquare icon={icon} tint={tint} size={38} />
      <div className="ds-from">
        <Link className="link ds-co" to={`/research/${h.region}/${encodeURIComponent(h.symbol)}`}><b>{h.company}</b></Link>
        <span>{h.symbol} · {h.kind_label} · filed {fmtDate(h.filed_at)}</span>
        <span className="ds-title">{h.title}</span>
        <span>{whereLine(h)}</span>
        {h.ocr && <Badge tone="plain" dot={false}>Read from a scan</Badge>}
      </div>
      <span className="ds-open">{h.url ? <a className="btn quiet sm" href={safeHref(h.url)} target="_blank" rel="noopener noreferrer">
          {h.page ? `Open at page ${h.page}` : "Open the filed copy"} ↗<span className="sr-only"> ({h.company}, {h.title}, opens in a new tab)</span></a> : null}</span>
      <blockquote className="ds-quote" aria-label={`Extract from ${h.company}'s ${h.kind_label.toLowerCase()}`}>
        {h.snippet.map((x, i) => <Extract key={i} html={x} />)}
      </blockquote>
    </li>
  );
}

const themeNames = (region: DocRegion) => async (q: string): Promise<SuggestItem[]> => {
  const r = await api<{ items: { name: string; q: string; members?: number }[] }>(`/theme-library/suggest?region=${region}&q=${encodeURIComponent(q)}`);
  return r.items.map((t) => ({ key: t.q, label: t.name, note: t.members ? `${t.members} companies` : undefined }));
};

const isoDay = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
const num = (n: number) => n.toLocaleString("en-IN"), many = (label: string) => `${label.toLowerCase()}s`;
const chev = <svg width="10" height="6" viewBox="0 0 10 6" aria-hidden="true"><path d="M1 1l4 4 4-4" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" /></svg>;
const TOP = 10, SECTOR_TINT = ["orange", "blue", "green", "purple", "gold", "teal"] as const;
/** A kind of document's drawing: a call is what was said, a presentation a set of pages, a report a book of figures. */
const kindLook = (k: string): [IconName, Tint] => (/transcript|call/i.test(k) ? ["people", "blue"] : /present/i.test(k) ? ["layers", "purple"] : /annual|10-?k/i.test(k) ? ["doc", "orange"] : ["doc", "teal"]);

export function DocSearchPage() {
  const { me, notify, fail } = useApp();
  const [params, setParams] = useSearchParams();
  const query = useMemo(() => readQuery(params, homeRegion()), [params]);
  const { view, set: setView } = useViewState("docs", DOC_VIEW, { show: SHOWS.map((x) => x.value), tint: TINTS.map((x) => x.value), count: COUNTS.map((x) => x.value) });
  const [words, setWords] = useState(query.q);
  const [status, setStatus] = useState<DocStatus | null>(null);
  const [ans, setAns] = useState<DocAnswer | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [tries, setTries] = useState(0);
  const [getting, setGetting] = useState(false);
  const filters = status?.limits.filters ?? me?.plan_info.features?.doc_search ?? false;
  const canExport = status?.limits.export ?? me?.plan_info.features?.doc_search_all ?? false;
  const dropped = filters ? [] : lockedFilters(query);
  // what is asked for, without how it is drawn: a change of the picture alone never searches again
  const asked = apiPath(query, filters);

  useEffect(() => { setWords(query.q); }, [query.q]);
  // AUTO-LOAD (site87, owner: no Next page): the results are one block sized to the screen; the next page of hits comes on its own as the
  // reader nears the block's end
  const [extra, setExtra] = useState<{ page: number; hits: DocHit[] }>({ page: 0, hits: [] });
  const [moreBusy, setMoreBusy] = useState(false);
  useEffect(() => { setExtra({ page: 0, hits: [] }); }, [ans]);
  const hits = ans ? [...ans.hits, ...extra.hits.filter((h) => !ans.hits.some((x) => x.id === h.id))] : [];
  const atPage = ans ? Math.max(ans.page, extra.page) : 0;
  const loadMore = () => {
    if (!ans || moreBusy || atPage >= ans.pages) return;
    const for_ = ans;
    setMoreBusy(true);
    api<DocAnswer>(apiPath({ ...query, page: atPage + 1 }, filters))
      .then((a) => setExtra((cur) => (for_ !== ansRef.current ? cur : { page: a.page, hits: [...cur.hits, ...a.hits] })))
      .catch(() => undefined).finally(() => setMoreBusy(false));
  };
  const ansRef = useRef(ans);
  ansRef.current = ans;
  useEffect(() => {
    let live = true;
    api<DocStatus>("/research/docs/status").then((s) => live && setStatus(s)).catch(() => undefined);
    return () => { live = false; };
  }, []);
  useEffect(() => {
    if (!query.q.trim() || !me) { setAns(null); setError(null); return; }
    let live = true;
    setBusy(true); setError(null);
    api<DocAnswer>(`${asked}${filters ? "&picture=1" : ""}`)
      .then((a) => live && setAns(a))
      .catch((e) => { if (live) { setAns(null); setError((e as ApiError).message); } })
      .finally(() => live && setBusy(false));
    return () => { live = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [asked, tries, !!me]);

  /** A search or a filter in the address; how the picture is drawn, and the rows that are open, stay as they are. */
  const go = (patch: Partial<DocQuery>) => {
    const p = writeQuery({ ...query, q: words.trim() ? words : query.q, page: 1, ...patch }, homeRegion());
    for (const k of [...Object.keys(DOC_VIEW), "open"]) { const v = params.get(k); if (v) p.set(k, v); }
    setParams(p, { preventScrollReset: true });
  };
  const submit = (e: React.FormEvent) => { e.preventDefault(); if (words.trim()) go({ q: words }); };
  const setRegion = (r: DocRegion) => go({ region: r, symbols: [], sectors: [], kinds: [], theme: "" });
  const flip = (list: string[], v: string) => (list.includes(v) ? list.filter((x) => x !== v) : [...list, v]);
  const csv = async () => {
    setGetting(true);
    try {
      const r = await api<Response>(apiPath(query, true, "/research/docs/export"), { raw: true });
      saveFile(await r.blob(), `stratlab-filings-${query.q.trim().toLowerCase().replace(/[^a-z0-9]+/g, "-").slice(0, 40) || "search"}.csv`);
      notify("Downloaded the results as a CSV.");
    } catch (e) { fail(e); } finally { setGetting(false); }
  };

  const today = isoDay(new Date()), IN = query.region === "IN";
  const cov = status?.coverage[query.region];
  const kinds = status?.kinds[query.region] ?? [], kindName = (id: string) => kinds.find((k) => k.id === id)?.label ?? id;
  const kindOptions = kinds.map((k) => ({ value: k.id, label: k.label })), sectorOptions = (status?.sectors[query.region] ?? []).map((x) => ({ value: x, label: x }));
  const covers = status?.covers[query.region];
  const read = cov ? `Read so far: ${num(cov.documents)} documents of ${num(cov.companies)} companies${cov.newest ? `, the newest filed ${fmtDate(cov.newest)}` : ""}.` : "";
  const how = 'Quotes find the exact phrase; -word leaves a word out; "or" finds either word.';
  const filed = filedValue(query.from, query.to, today, cov?.oldest ?? "");
  const said = IN ? "call transcripts, presentations and annual reports" : "annual reports and earnings releases";
  const clear = { symbols: [], kinds: [], sectors: [], theme: "", from: "", to: "", match: "" };
  const chips = filterChips([{ label: "Match", value: query.match, options: MATCHES, onRemove: () => go({ match: "" }) },
    ...(filters ? [{ label: "Kind", value: query.kinds.map(kindName), onRemove: () => go({ kinds: [] }) }, { label: "Sector", value: query.sectors, onRemove: () => go({ sectors: [] }) },
      { label: "Filed", value: filed, options: FILED, onRemove: () => go({ from: "", to: "" }) }, { label: "Theme", value: query.theme, onRemove: () => go({ theme: "" }) }] : [])]);
  const allChips = [...query.symbols.map((x) => ({ label: x, value: "", onRemove: () => go({ symbols: query.symbols.filter((y) => y !== x) }) })), ...chips];
  const saved = useSaved("docs", !!me);
  const saveParams = { region: query.region, q: query.q, symbols: query.symbols.join(","), sector: query.sectors.join(","), kind: query.kinds.join(","), theme: query.theme, from: query.from, to: query.to, match: query.match };

  const p = ans?.picture?.docs.length ? ans.picture : null;
  const t = useMemo(() => (p ? timeline(p, view, kinds.map((k) => ({ ...k, label: `${k.label}s` }))) : null), [p, view.show, view.tint, view.count, status]);   // eslint-disable-line react-hooks/exhaustive-deps
  const who = useMemo(() => (p ? whoSays(p, view.count) : []), [p, view.count]);
  const sectors = useMemo(() => (p ? bySector(p, view.count) : []), [p, view.count]);
  const places = view.count !== "documents", unit: [string, string] = places ? ["place", "places"] : ["document", "documents"], n = (r: WhoRow) => (places ? r.places : r.documents);
  const whoSay = (r: WhoRow) => `${r.name}: ${num(r.places)} ${r.places === 1 ? "place" : "places"} in ${num(r.documents)} ${r.documents === 1 ? "document" : "documents"}, the newest filed ${fmtDate(r.newest)}`;
  const whoCols: Column<WhoRow>[] = [
    { key: "c", header: "Company", rowHeader: true, wrap: true, csv: (r) => `${r.symbol}, ${r.name}`, cell: (r) => <><Link className="link" to={`/research/${query.region}/${encodeURIComponent(r.symbol)}`}><b>{r.name}</b></Link><span className="k-sub-line">{r.symbol}</span></> },
    { key: "p", header: "Places", numeric: true, sortValue: (r) => r.places, cell: (r) => num(r.places), csv: (r) => r.places },
    { key: "d", header: "Documents", numeric: true, sortValue: (r) => r.documents, cell: (r) => num(r.documents), csv: (r) => r.documents },
    { key: "n", header: "Newest filed", sortValue: (r) => r.newest, cell: (r) => fmtDate(r.newest), csv: (r) => r.newest },
  ];
  const got = Object.entries(ans?.facets.kinds ?? {}), found = !!ans?.ready && ans.total > 0;
  const ofKinds = got.length > 1 ? `: ${got.map(([k, x]) => `${num(x)} ${x === 1 ? kindName(k).toLowerCase() : many(kindName(k))}`).join(", ")}` : "";
  const newest = !!ans && (ans.by_date || query.sort === "new");
  const start = !query.q.trim(), last = who.reduce<WhoRow | null>((a, r) => (!a || r.newest > a.newest ? r : a), null);
  useEvenPairs();
  return (
    <div className="k-page ds-page">
      <CalmHead eyebrow={eyebrowOf("/research/search")} title="Search inside filings" infoLabel="What is searched" info={covers ? <>{covers} {read} {status?.note}</> : undefined}
        lede={cov ? `Words inside ${num(cov.documents)} ${said} of ${num(cov.companies)} companies.` : `Words inside the ${said} companies filed.`}>
        <RegionSwitch region={query.region} setRegion={setRegion} short />
        {!start && <SaveButton kind="docs" label="Save this search" name={[`“${query.q.trim()}”`, ...allChips.map((c) => c.value || c.label)].join(" · ").slice(0, 80)} params={saveParams} snap={() => readSaved({ kind: "docs", params: saveParams })} />}
      </CalmHead>
      <form className="ds-form" role="search" aria-label="Search the documents" onSubmit={submit}>
        <label className="ds-words"><svg width="17" height="17" viewBox="0 0 24 24" aria-hidden="true"><circle cx="11" cy="11" r="6.5" /><path d="M16 16l4.5 4.5" /></svg>
          <input type="search" aria-label="Words or a phrase" title={how} placeholder={'Words or a phrase, like "order book"'} value={words} maxLength={200} onChange={(e) => setWords(e.target.value)} /></label>
        <button className="btn ds-go" type="submit" disabled={!words.trim()}>Search</button>
      </form>
      {!start && <div className="ds-try" role="group" aria-label="Other words to try">{EXAMPLES.filter((x) => x !== query.q.trim()).slice(0, 3).map((x) => <button key={x} type="button" className="chip" onClick={() => { setWords(x); go({ q: x }); }}>{x}</button>)}</div>}
      <FilterBar onReset={() => go(clear)} chips={allChips} moreSet={filters && query.theme ? 1 : 0} more={[{ name: "Companies of a theme", children: !filters
        ? <span className="viz-pick" data-off=""><span className="viz-pick-k">Theme</span><span className="viz-pick-v">Any</span>{chev}</span>
        : <div className="ds-theme"><Suggest key={`${query.region}${query.theme}`} label="Theme" value={query.theme} minChars={2} placeholder="Like defence or semiconductors" load={themeNames(query.region)} onPick={(x) => go({ theme: x.key })} onSubmit={(x) => go({ theme: x.trim() })} empty="No mapped theme by that name." /></div> }]}>
        <CompanyPop label="Companies" testId="ds-companies" market={query.region} hint="Up to 20. Pick one at a time." on={query.symbols.length > 0} said={query.symbols.length === 1 ? query.symbols[0] : String(query.symbols.length || (cov ? `All ${num(cov.companies)}` : "All"))}
          onPick={(s) => { if (!query.symbols.includes(s) && query.symbols.length < 20) go({ symbols: [...query.symbols, s] }); }} />
        <PickMany label="Kind" all={kinds.length ? `All ${kinds.length}` : "All"} options={kindOptions} on={query.kinds} onChange={(v) => go({ kinds: v })} disabled={!filters} testId="ds-kinds" />
        <PickMany label="Sector" all="All" options={sectorOptions} on={query.sectors} onChange={(v) => go({ sectors: v })} disabled={!filters} testId="ds-sectors" />
        <Pick label="Filed" value={filters ? filed : ""} fallback="" disabled={!filters} options={[{ value: "", label: "Any time" }, ...FILED]} custom={{ kind: "dates", min: cov?.oldest ?? undefined, max: today }}
          onChange={(v) => { const c = parseCustom(v); go(c?.kind === "dates" ? { from: c.from, to: c.to } : filedDays(v, today)); }} />
        <Pick label="Match" value={query.match} fallback="" options={MATCHES} onChange={(v) => go({ match: v })} />
      </FilterBar>
      {!filters && me && <PlanNote>Where the words are said, quarter by quarter, every result, and filters by sector, theme, kind of document and date are on the Basic plan. Free searches by company and shows the first 3 results.</PlanNote>}
      {dropped.length > 0 && <p className="k-note ds-dropped" role="status">Searched without the {dropped.join(", ")} filter{dropped.length > 1 ? "s" : ""}: filters beyond the company are on the Basic plan.</p>}

      {start ? (
        <Card label="Results" id="results">
          <EmptyState title="Search inside the filed documents">
            Type a word or a phrase above. Try:{" "}
            {EXAMPLES.map((x, i) => <span key={x}>{i > 0 && ", "}<button type="button" className="link-btn" onClick={() => go({ q: x })}>{x}</button></span>)}.
          </EmptyState>
        </Card>
      ) : error ? (
        <Card label="Results" id="results"><ErrorState title="The search didn't work" action={{ label: "Try again", onClick: () => setTries((x) => x + 1) }}>{error}</ErrorState></Card>
      ) : !ans ? (<><Lead testId="ds-count">{" "}</Lead>
        {filters ? <Card className="viz-card" label="Results" id="results"><PictureWait high={680} label="Searching the documents" /></Card> : <Card label="Results" id="results"><Skeleton label="Searching the documents" lines={5} /></Card>}</>
      ) : !ans.ready ? (
        <Card label="Results" id="results"><EmptyState title="The documents aren't searchable yet">The search index is being set up. Documents are read each night; try again later.</EmptyState></Card>
      ) : ans.total === 0 ? (
        <Card label="Results" id="results">
          <EmptyState title={`No document mentions “${ans.q}”`} action={allChips.length ? { label: "Clear filters", onClick: () => go(clear) } : undefined}>
            {allChips.length ? "Try without some of the filters, or other words." : "Try other words, or fewer of them."}
            {ans.floor ? ` Documents filed since ${fmtDate(ans.floor)} were searched.` : ""}
          </EmptyState>
        </Card>
      ) : (
        <>
          <Lead ready testId="ds-count">{totalLine(ans.total, ans.more)} mention “{query.q.trim()}”{matchSaid(query.q, query.match)}{ofKinds}.{ans.floor ? ` Filed since ${fmtDate(ans.floor)}.` : ""}</Lead>
          <Card className="viz-card inv-board" label="Results" id="results" aria-busy={busy || undefined}>
            {p && t && <>
              {who.length > 0 && <Figures label="The search in figures" cols={4} testId="ds-figs" figures={[
                { label: "Companies that say it", value: num(who.length), note: cov ? `of ${num(cov.companies)}` : undefined, icon: "building", tint: "blue" },
                { label: "Places that say it", value: num(p.places), note: `in ${num(p.docs.length)} ${p.docs.length === 1 ? "document" : "documents"}`, icon: "list", tint: "purple" },
                { label: "Says it most", value: who[0].symbol, note: `${num(n(who[0]))} ${n(who[0]) === 1 ? unit[0] : unit[1]}`, icon: "upload", tint: "orange" },
                { label: "Newest", value: fmtDate(last!.newest), note: last!.name, icon: "calendar", tint: "green" }]} />}
              <div className="even-pair">
                <div className="viz-part">
                  <div className="viz-headline"><h2>Who says it most</h2><span className="k-note">Press one to search it alone</span></div>
                  <NameBars testId="ds-who" label="Who says it most" onPick={(s) => go({ symbols: flip(query.symbols, s).slice(0, 20) })} rows={who.slice(0, TOP).map((r) => ({ id: r.symbol, name: r.name, n: n(r), title: `${whoSay(r)}. Press to search ${query.symbols.includes(r.symbol) ? "every company" : "this company only"}.`, on: query.symbols.includes(r.symbol) }))} />
                </div>
                {(sectors.length > 1 || query.sectors.length > 0) && <div className="viz-part">
                  <div className="viz-headline"><h2>By sector</h2><span className="k-note">Press one to filter</span></div>
                  <NameBars testId="ds-by-sector" label="By sector" onPick={(x) => go({ sectors: flip(query.sectors, x) })} rows={sectors.map((x, i) => ({ id: x.name, name: x.name, n: x.n, tint: SECTOR_TINT[i] ?? "grey", title: `${x.name}: ${num(x.n)} ${x.n === 1 ? unit[0] : unit[1]}`, on: query.sectors.includes(x.name) }))} />
                </div>}
              </div>
              <div className="viz-part">
                  <div className="viz-headline"><h2>{places ? `${num(p.places)} ${p.places === 1 ? "place says" : "places say"} it` : `${num(p.docs.length)} ${p.docs.length === 1 ? "document says" : "documents say"} it`}, {t.show === "month" ? "month by month" : t.show === "year" ? "year by year" : "quarter by quarter"}</h2>
                    <ViewControls label="How the words are counted">
                      <Pick label="Show" value={view.show} fallback="quarter" onChange={(v) => setView({ show: v })} options={SHOWS} />
                      <Pick label="Colour by" value={view.tint} fallback="kind" onChange={(v) => setView({ tint: v })} options={TINTS} />
                      <Pick label="Count" value={view.count} fallback="places" onChange={(v) => setView({ count: v })} options={COUNTS} />
                    </ViewControls></div>
                  <StackCols testId="ds-picture" cols={t.cols} names={Object.fromEntries(t.parts.map((x) => [x.id, x.name]))} noun={unit} label={`Where the words are said: ${unit[1]} filed in each ${t.show}`} />
                  <Key items={t.parts.map((x) => ({ tone: x.tone, text: `${x.name} ${num(x.n)}`, shape: "bar" as const }))} />
                  {ans.more && <p className="k-note">{ans.by_date ? "So many documents hold these words that the newest 400 places are counted." : "The best 400 matches are counted."} Another word or a filter narrows them.</p>}
                </div>
            </>}
            <div className="viz-part">
              <div className="viz-headline"><h2>Extracts, {newest ? "newest first" : "best matches first"}</h2><span className="k-note">in the companies’ own words</span>
                <ViewControls label="The extracts">
                  <Pick label="Order" value={ans.by_date ? "new" : query.sort} fallback="" disabled={ans.by_date} onChange={(v) => go({ sort: v })} options={[{ value: "", label: "Best matches" }, { value: "new", label: "Newest first" }]} />
                  {canExport && <CsvIcon says="Download CSV: every extract" title="Download every extract as a CSV file, to open in a spreadsheet" onClick={csv} busy={getting}>{getting ? "Downloading…" : "All extracts (CSV)"}</CsvIcon>}
                </ViewControls></div>
              {ans.by_date && <p className="k-note">So many documents match that they’re shown newest first; add words or a filter to narrow them.</p>}
              <ScrollList label={`Results for ${ans.q}`} testId="ds-hits-box" onEnd={atPage < ans.pages ? loadMore : undefined}>
                <ol className="ds-hits" aria-label={`Results for ${ans.q}`}>{hits.map((h) => <Hit key={h.id} h={h} />)}</ol>
              </ScrollList>
              {ans.pages > 1 && <p className="k-note" aria-live="polite" data-testid="k-loaded">Loaded {num(hits.length)} of {num(ans.total)} documents{moreBusy ? "; loading more…" : atPage < ans.pages ? "; more load as you scroll" : ""}.</p>}
              {ans.locked > 0 && <p className="k-note">Free shows the first {ans.hits.length} of the {totalLine(ans.total, ans.more).toLowerCase()} found.</p>}
            </div>
          </Card>
        </>
      )}
      <Behind page="docs" rows={[
        found && who.length > 0 && { id: "who", testId: "ds-who-row", icon: "building", tint: "blue", name: "Every company that says it", count: who.length, what: "how often, in how many documents, and when last",
          csv: canExport ? { name: "companies that say it", label: "Companies that say it", columns: whoCols, rows: who } : null,
          body: () => <BehindPart label="Every company that says it"><DataTable stack label="Companies that say it, most first" rows={who} rowKey={(r) => r.symbol} columns={whoCols} empty="No company." /></BehindPart> },
        !!saved.items?.length && { id: "saved", testId: "ds-saved", icon: "list", tint: "purple", name: "Your saved searches", count: saved.items.length, what: "open one, or read it again and see what changed", body: () => <SavedList kind="docs" id="saved-docs" title="Your saved searches" bare /> },
        { id: "made", name: "How this search works", what: "what is searched, how to write a search, and what is counted", body: () => <HowMade>
          {covers && <p className="k-note">{covers} {read}</p>}
          <p className="k-note">{how} “The exact phrase” and “Any of the words” do the same for you.</p>
          <p className="k-note">A place is one passage of a document, about a page, that holds the words. A document counts in the quarter it was filed.</p>
          {status?.note && <p className="k-note">{status.note}{ans?.ready ? ` ${planLine(ans.limits)}` : ""}</p>}</HowMade> },
      ]} />
      <p className="k-note inv-text">The companies’ own words, from the documents they filed. Not advice.</p>
    </div>
  );
}
