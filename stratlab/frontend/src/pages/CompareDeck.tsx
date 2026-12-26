import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { api } from "../lib/api";
import { useApp } from "../lib/app";
import { companyDeckLock } from "../lib/account";
import { deckFileName } from "../lib/deckName";
import { deckWhenReady, DeckNotReady } from "../lib/deckReady";
import { download } from "../lib/share";
import { eyebrowOf } from "../lib/eyebrow";
import {
  askLine, comparePage, compareState, deckPath, deckTitle, LEAST, MOST, namesSaid, parseSymbols, webPath, withoutSymbol, withSymbol, type CompareWeb,
} from "../lib/compareDeck";
import { CMP_ALLOWED, CMP_VIEW, ComparePicture, compareTables, PickedCompany, useComparison } from "../components/ComparePicture";
import { Behind, BehindPart, CalmHead, FilterBar, HowMade, Pick, PopButton, SpanPick } from "../components/viz";
import { offeredRanges } from "../lib/range";
import { useViewState } from "../lib/viewState";
import { Card, CardHead, ErrorState, Field, Notice, PlanNote, StockPicker, Working } from "../components/kit";
import { asOfLine, DocSpecView, omittedLine } from "../components/theme/DocSpecView";
import { headlineSpans } from "../components/theme/docspec";
import { Download } from "../components/Icons";

/* feat207cmp: /research/compare/deck: two to four companies of one market side by side, from each company's own model (the company deck's
 * figures, as its deck prints them). The picks live in the address (?symbols=TCS,INFY), so a company page's or the screener's "Compare"
 * opens it with its companies in. The same deck downloads as a PDF or a PowerPoint (one deck of the month, either format), and shows here as
 * a web page drawn with the company page's own charts. Companies of different industries are compared with a warning, never refused. */

export function CompareDeckPage() {
  const { me, refreshMe } = useApp();
  const [params] = useSearchParams();
  const region: "IN" | "US" = params.get("region") === "US" ? "US" : "IN";
  const syms = parseSymbols(params.get("symbols"));
  const key = `${region}:${syms.join(",")}`;
  const { view, set, reset, changed } = useViewState("compare", CMP_VIEW, CMP_ALLOWED);
  const cmp = useComparison(region, syms, view), spans = useMemo(() => offeredRanges(cmp.held), [cmp.held]), two = syms.length >= LEAST;
  const [web, setWeb] = useState<CompareWeb | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [opening, setOpening] = useState(false);
  const [making, setMaking] = useState<"pdf" | "pptx" | null>(null);
  const [fileNote, setFileNote] = useState<string | null>(null);
  const kinds = me?.plan_info?.deck_kinds ?? ["company", "theme"];
  const locked = !kinds.includes("company");

  // the picks in the address as the company page's and the screener's links write them ("symbols=TCS,INFY", the commas plain)
  const nav = useNavigate();
  const setSyms = (next: string[], r: "IN" | "US" = region) => nav(comparePage(r, next), { replace: true });

  const load = async (open = false): Promise<CompareWeb> => {
    const res = await api<Response>(webPath(region, syms, open), { raw: true });
    const got = (await res.json()) as CompareWeb & { detail?: { message?: string } };
    if (res.status === 202) return { ...got, preparing: true };
    if (!res.ok) throw new Error(got.detail?.message || "The comparison couldn't be shown just now.");
    return got;
  };

  useEffect(() => {
    let live = true;
    let timer: ReturnType<typeof setTimeout> | undefined;
    setWeb(null); setError(null); setFileNote(null);
    if (syms.length < LEAST) return;
    const tick = async (tries: number) => {
      try {
        const got = await load(false);
        if (!live) return;
        setWeb(got);
        if (got.preparing && tries < 20) timer = setTimeout(() => { void tick(tries + 1); }, Math.min(30, Math.max(3, Number(got.retry_after) || 10)) * 1000);
      } catch (e) { if (live) setError((e as Error)?.message || "The comparison couldn't be shown just now."); }
    };
    void tick(0);
    return () => { live = false; if (timer) clearTimeout(timer); };
  }, [key]);    // eslint-disable-line react-hooks/exhaustive-deps

  const state = compareState(syms, web);
  const names = (web?.header?.names ?? {}) as Record<string, string>;
  const said = namesSaid(syms.map((s) => names[s] ?? s));

  const file = async (format: "pdf" | "pptx") => {
    if (locked) { setFileNote(companyDeckLock()); return; }
    setMaking(format); setFileNote(null);
    try {
      const blob = await deckWhenReady(() => api<Response>(deckPath(region, syms, format), { raw: true }),
        { onWait: () => setFileNote("Preparing the comparison: building each company's figures from its filings") });
      download(blob, deckFileName(deckTitle(syms), format));
      setFileNote(null);
      void refreshMe();
    } catch (e) {
      setFileNote(e instanceof DeckNotReady ? "The comparison is still being prepared from the companies' filings. Try again in a few minutes."
        : (e as Error)?.message || "The deck could not be made just now. Try again in a minute.");
    } finally { setMaking(null); }
  };

  const open = async () => {
    setOpening(true); setError(null);
    try { setWeb(await load(true)); } catch (e) { setError((e as Error)?.message || "It could not be opened just now. Try again in a minute."); }
    finally { setOpening(false); }
  };

  const spec = !error && state === "page" ? web!.docspec_web! : null;
  return (
    <div className="k-page" data-testid="compare-deck-page">
      {/* the calm rule (Release 241): the title and the page's two buttons on one line, one row of choices, the picture, and everything else a closed row under it */}
      <CalmHead eyebrow={eyebrowOf("/research/compare")} title="Compare companies" infoLabel="About this page"
        info="Two to four companies side by side: size and growth, margins, returns, their industry's own measures, balance sheet, cash, valuation, ownership and flags, from each company's filings. As a page here, and as one deck to download.">
        <span data-testid="compare-to-two"><Link className="btn quiet" title="Two companies with an AI read of where they differ" to={`/research/compare?region=${region}${syms[0] ? `&a=${encodeURIComponent(syms[0])}` : ""}${syms[1] ? `&b=${encodeURIComponent(syms[1])}` : ""}`}>
          Two, with an AI read</Link></span>
        {two && (
          <PopButton label="Download the comparison" text={making ? "Making it…" : "Download"} icon={<Download size={16} />} filled={state !== "ask"} testId="compare-download">
            <p className="k-small">The whole comparison as one deck. One deck of the month, in either format.</p>
            <div className="k-row">
              <button type="button" className="btn quiet sm" disabled={making != null} onClick={() => { void file("pdf"); }} data-testid="compare-pdf"
                title={locked ? companyDeckLock() : "The whole comparison as a PDF"}>{making === "pdf" ? "Making the PDF…" : "PDF"}</button>
              <button type="button" className="btn quiet sm" disabled={making != null} onClick={() => { void file("pptx"); }} data-testid="compare-pptx"
                title={locked ? companyDeckLock() : "The whole comparison as a PowerPoint"}>{making === "pptx" ? "Making the PowerPoint…" : "PowerPoint"}</button>
            </div>
          </PopButton>)}
      </CalmHead>
      {making && fileNote && <Working small label={fileNote} />}
      {!making && fileNote && <p className="k-small k-muted" role="status">{fileNote}</p>}
      <FilterBar label="What is compared" changed={changed} onReset={reset}>
        <Pick label="Market" value={region} onChange={(v) => { if (v !== region) setSyms([], v === "US" ? "US" : "IN"); }} options={[{ value: "IN", label: "India" }, { value: "US", label: "United States" }]} />
        {two && <Pick label="Figures" value={cmp.which} fallback="main" onChange={(v) => set({ show: v })} options={[{ value: "main", label: "The main ones" }, { value: "all", label: cmp.rows.length ? `Every one (${cmp.rows.length})` : "Every one" }, ...cmp.groups.map((g) => ({ value: g, label: g, group: "One section" }))]} />}
        {two && <Pick label="Order" value={view.order} fallback="page" onChange={(v) => set({ order: v })} options={[{ value: "page", label: "As on a company's page" }, { value: "gap", label: "Widest gap first" }]} />}
        {two && <SpanPick label="Share price over" times={cmp.held} options={spans} value={cmp.held.length ? cmp.over : view.over} fallback={cmp.held.length && cmp.over !== view.over ? cmp.over : "1y"} onChange={(v) => set({ over: v })} />}
      </FilterBar>
      {/* the picture (owner: "never a ready pair": boxes to put companies in, and a quiet question mark in the picture's place until two are picked) */}
      <Card label="The companies" className="viz-hero" testId="compare-picture">
        <ComparePicture syms={syms} view={view} c={cmp} head={(
          <div className="cmp-boxes" data-testid="compare-picks" data-n={Math.max(2, Math.min(MOST, syms.length + (syms.length > 1 ? 1 : 0)))}>
            {syms.map((s, i) => { const c = cmp.companies[i]; return <PickedCompany key={s} region={region} sym={s} c={c === "none" ? null : c} tone={i} onRemove={() => setSyms(withoutSymbol(syms, s))} />; })}
            {syms.length < MOST && Array.from({ length: Math.max(1, LEAST - syms.length) }, (_, k) => (
              <Field key={`${syms.length}-${k}`} label={syms.length >= LEAST ? `Add a company, ${syms.length} of ${MOST} in` : syms.length + k ? "Second company" : "First company"}>
                {(id) => <StockPicker id={id} market={region} clearOnPick listedOnly placeholder="Name or symbol" onPick={(s) => setSyms(withSymbol(syms, s))} />}
              </Field>))}
          </div>)} />
      </Card>

      {error && <ErrorState title="The companies couldn't be compared">{error}</ErrorState>}
      {!error && state === "preparing" && <Working label={web?.message || `Preparing the comparison of ${said} from their filings`} />}
      {!error && state === "locked" && <PlanNote plan="basic">{companyDeckLock()}</PlanNote>}
      {!error && state === "ask" && (
        <Card label="Open the comparison" testId="compare-ask">
          <CardHead title={`${said}: the comparison`} />
          <p className="k-small">{askLine(said)}</p>
          <button type="button" className="btn sm" disabled={opening} onClick={() => { void open(); }} data-testid="compare-open">{opening ? "Opening…" : "Open it here"}</button>
        </Card>
      )}
      {!error && state === "unavailable" && <ErrorState title="The companies couldn't be compared">{web?.message || "The comparison couldn't be shown just now. Try again in a few minutes."}</ErrorState>}
      {spec && web?.warning && <Notice tone="warn" top={false} label="Different industries">{web.warning}</Notice>}
      {two && (
        <div data-testid={spec ? "compare-web" : undefined}>
          <Behind page="compare" all={!!spec} rows={[
            ...compareTables(cmp, syms),
            ...(spec?.sections ?? []).map((s) => ({ id: `page-${s.id}`, name: s.id === "cover" && spec!.sections.some((o) => o !== s && o.title === s.title) ? "In short" : s.title || s.id, what: headlineSpans(s).map((x) => x.text).join("").replace(s.title || s.id, "") || undefined,
              body: () => <BehindPart label={s.title || s.id}><div className="cmp-page"><DocSpecView spec={spec!} scenes={web!.scenes} region={region} subject="compare" only={s.id} /></div></BehindPart> })),
            { id: "made", name: "How these figures are made", what: "each company's own filings, and the closes of the days all of them traded", body: () => (
              <HowMade>
                <p>{(spec && asOfLine(spec, "Figures from each company's filings")) ?? "Figures from each company's filings, as on its own page."}</p>
                <p>A row's longest bar is its largest figure and the others are drawn against it. Share prices start together at 0% on the first day all of them traded, and each day after is the change since then.</p>
                {spec && omittedLine(spec, "comparison") && <p>{omittedLine(spec, "comparison")}</p>}
              </HowMade>) },
          ]} />
        </div>)}
      {two && <p className="k-note">{spec ? `${asOfLine(spec, "Figures from each company's filings") ?? "Figures from each company's filings."} ` : ""}Facts, not advice.</p>}
    </div>
  );
}
