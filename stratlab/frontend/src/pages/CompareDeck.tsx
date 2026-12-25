import { useEffect, useState } from "react";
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
import { CMP_ALLOWED, CMP_VIEW, ComparePicture, PickedCompany } from "../components/ComparePicture";
import { FilterBar, Pick } from "../components/viz";
import { useViewState } from "../lib/viewState";
import { Card, CardHead, ErrorState, Field, Notice, PageHeader, PlanNote, StockPicker, Working } from "../components/kit";
import { DocSpecView } from "../components/theme/DocSpecView";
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

  return (
    <div className="k-page" data-testid="compare-deck-page">
      <PageHeader eyebrow={eyebrowOf("/research/compare")} title="Compare companies, page by page"
        lede="Two to four companies side by side: size and growth, margins, returns, their industry's own measures, balance sheet, cash, valuation, ownership and flags, from each company's filings. As a page here, and as one deck to download." />
      <FilterBar label="What is compared" changed={changed} onReset={reset} count={`${syms.length} of ${MOST} companies`}>
        <Pick label="Market" value={region} onChange={(v) => { if (v !== region) setSyms([], v === "US" ? "US" : "IN"); }} options={[{ value: "IN", label: "India" }, { value: "US", label: "United States" }]} />
      </FilterBar>
      {/* the picture (Release 241, owner: "never a ready pair": boxes to put companies in, and a quiet question mark in the picture's place until two are picked) */}
      <Card label="The companies" className="viz-hero" testId="compare-picture">
        <ComparePicture region={region} syms={syms} view={view} set={set} head={(cs) => (
          <div className="cmp-boxes" data-testid="compare-picks" data-n={Math.max(2, Math.min(MOST, syms.length + (syms.length > 1 ? 1 : 0)))}>
            {syms.map((s, i) => <PickedCompany key={s} region={region} sym={s} c={cs[i]} tone={i} onRemove={() => setSyms(withoutSymbol(syms, s))} />)}
            {syms.length < MOST && Array.from({ length: Math.max(1, LEAST - syms.length) }, (_, k) => (
              <Field key={`${syms.length}-${k}`} label={syms.length >= LEAST ? "Add a company" : syms.length + k ? "Second company" : "First company"}>
                {(id) => <StockPicker id={id} market={region} clearOnPick listedOnly placeholder="Name or symbol" onPick={(s) => setSyms(withSymbol(syms, s))} />}
              </Field>))}
          </div>)} />
        <div className="cmp-more">
          {syms.length >= LEAST && (
            <div className="k-row cmpd-files">
              <button type="button" className="btn sm" disabled={making != null} onClick={() => { void file("pdf"); }} data-testid="compare-pdf"
                title={locked ? companyDeckLock() : "The whole comparison as a PDF"}><Download size={16} />{making === "pdf" ? "Making the PDF…" : "Download PDF"}</button>
              <button type="button" className="btn quiet sm" disabled={making != null} onClick={() => { void file("pptx"); }} data-testid="compare-pptx"
                title={locked ? companyDeckLock() : "The whole comparison as a PowerPoint"}><Download size={16} />{making === "pptx" ? "Making the PowerPoint…" : "PowerPoint"}</button>
              <span className="k-small k-muted">One deck of the month, in either format.</span>
            </div>
          )}
          <p className="k-small" data-testid="compare-to-two">
            <Link className="link" to={`/research/compare?region=${region}${syms[0] ? `&a=${encodeURIComponent(syms[0])}` : ""}${syms[1] ? `&b=${encodeURIComponent(syms[1])}` : ""}`}>
              Two companies with an AI read of where they differ</Link>
          </p>
          {making && fileNote && <Working small label={fileNote} />}
          {!making && fileNote && <p className="k-small k-muted" role="status">{fileNote}</p>}
        </div>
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
      {!error && state === "page" && (
        <section aria-label={`${said}: the comparison`} data-testid="compare-web">
          {web?.warning && <Notice tone="warn" top={false} label="Different industries">{web.warning}</Notice>}
          <DocSpecView spec={web!.docspec_web!} scenes={web!.scenes} region={region} subject="compare" />
        </section>
      )}
    </div>
  );
}
