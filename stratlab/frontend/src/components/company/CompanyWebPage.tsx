import { useCallback, useEffect, useMemo, useState } from "react";
import { api } from "../../lib/api";
import { useApp } from "../../lib/app";
import { heldDeck } from "../../lib/deckPass";
import { askLine, noteHeading, webAskIn, webNote, webPath, webState, type CompanyWeb, type ResultsNote, type WebState } from "../../lib/companyPage";
import { assumesOf } from "../../lib/priceAssumes";
import { AssumesTool } from "./AssumesTool";
import { resultDay } from "../../lib/resultDay";
import { safeHref } from "../../lib/format";
import { Card, CardHead, PlanNote, Working } from "../kit";
import { companyDeckLock } from "../../lib/account";
import { DeckPassDialog, DeckPassHeld, useDeckPass } from "../DeckPass";
import { SampleDeckLink } from "../SampleDeck";
import { DocSpecView } from "../theme/DocSpecView";
import { knownIssues, type DocSection } from "../theme/docspec";

/* cdeck4b (company plan 2.1 and 6.1, phase 4): the company deck's facts on the company page, while the company is on the engine's v2 mode
 * (the server says; otherwise nothing here shows and the page is as it is today). The deck's own sections from the same model (the server
 * checks the page against the deck: one figure, one string), the results-day note above them
 * when one is kept, and under "What the price assumes" (drawn only for its audience, admin by default) the grid's inputs open
 * to the reader (AssumesTool, R211). Nothing is counted on the page until the reader opens it when the server asks
 * (its plan's monthly decks): then it counts as the company's deck this month, once. */

export function ResultsNoteCard({ note }: { note: ResultsNote }) {
  const lines = (note.lines ?? []).filter((x) => typeof x === "string" && x.trim());
  const ai = note.card?.summary?.text;
  const href = safeHref(note.filing?.url);
  return (
    <Card id="co-results-note" label="Results-day note" testId="results-note">
      <CardHead title={noteHeading(note, resultDay)} />
      {ai && <p className="k-lede">{ai} <span className="k-small k-muted">(written by AI from the facts below; it states no figure)</span></p>}
      {lines.length > 0 && <ul className="k-list">{lines.map((l, i) => <li key={i}>{l}</li>)}</ul>}
      {href && <p className="k-small"><a className="link" href={href} target="_blank" rel="noopener noreferrer">{note.filing?.title || "The results filing"} ↗</a></p>}
      <p className="k-note">From the company's filings and stored figures. Not investment advice.</p>
    </Card>
  );
}

/** On a plan with no company decks: what the rest of the analysis is, a sample of it, and (while decks are sold) this one company's for one payment. */
function LockedAnalysis({ region, symbol, name }: { region: "IN" | "US"; symbol: string; name: string }) {
  const pass = useDeckPass(region, symbol);
  const [offer, setOffer] = useState(false);
  return (
    <Card testId="company-web-locked">
      <CardHead title="The whole analysis, chart by chart" />
      <PlanNote plan="basic">{`${name}'s full analysis comes with the plans that make company decks: ten years in charts, its industry's own measures, peers, valuation, ownership and what the filings show.`}</PlanNote>
      <div className="k-row">
        {pass && <button type="button" className="btn quiet sm" aria-haspopup="dialog" onClick={() => setOffer(true)} data-testid="deck-pass-open">Only this company: ₹{pass.price}</button>}
        <SampleDeckLink className="btn quiet sm" label="Sample deck" />
      </div>
      {offer && <DeckPassDialog region={region} symbol={symbol} name={name} source="deep_dive" why={companyDeckLock()} onClose={() => setOffer(false)} />}
    </Card>
  );
}

export function CompanyWebPage({ region, symbol, name, onState, show = true, onWhole }: { region: "IN" | "US"; symbol: string; name: string;
  /** Where the analysis stands for this reader ("wait" until the server has said): the page's "Ask this analysis" button and the parts under it
   *  go with it. */
  onState?: (state: WebState | "wait") => void;
  /** F6: false until the reader first opens the analysis: it is asked for with the page (the owner wants it ready), but not drawn behind a closed
   *  view (about 5,000 elements in one go held a phone for 1.9 s on the overview). `onWhole`: when its last section is drawn. */
  show?: boolean; onWhole?: (whole: boolean) => void }) {
  const { me } = useApp();
  const bought = !!heldDeck(me, region, symbol);      // follow211: bought while the page is open, it is asked for again and shows
  const [web, setWeb] = useState<CompanyWeb | null>(null);
  const [opening, setOpening] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [asked, setAsked] = useState(false);          // R211: the server has answered once: a tab that is opened says what it waits for or why it is empty

  const [late, setLate] = useState(false);            // invest236: past its first dozen asks, a build still running says so in words
  const [again, setAgain] = useState(false);          // the page will ask once more on its own

  const load = async (open = false) => {
    const res = await api<Response>(webPath(symbol, region, open), { raw: true });
    const got = (await res.json()) as CompanyWeb;
    if (res.status === 202) return { ...got, preparing: true };
    return got;
  };

  useEffect(() => {
    let live = true;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const tick = async (asks: number, slow: number) => {
      let got: CompanyWeb | null = null;
      try { got = await load(false); } catch { got = null; }
      if (!live) return;
      const fast = !!got?.preparing && asks < 12;
      const wait = webAskIn(got, asks, slow);
      setWeb(got); setAsked(true); setLate(!fast); setAgain(wait != null);
      if (wait != null) timer = setTimeout(() => { void tick(asks + 1, fast ? slow : slow + 1); }, wait * 1000);
    };
    setWeb(null); setAsked(false); setLate(false); setAgain(false);
    void tick(0, 0);
    return () => { live = false; if (timer) clearTimeout(timer); };
  }, [symbol, region, bought]);    // eslint-disable-line react-hooks/exhaustive-deps

  const tool = useMemo(() => assumesOf(web?.docspec_web), [web]);
  const state = webState(web);
  const stands = asked ? state : "wait";
  useEffect(() => { onState?.(stands); }, [stands, symbol]);    // eslint-disable-line react-hooks/exhaustive-deps
  const after = useCallback((s: DocSection) => (tool && (s.kind === "assumes" || s.id === "assumes") ? <AssumesTool key={symbol} of={tool} /> : null), [tool, symbol]);
  if (!show) return null;
  if (!asked || (state === "preparing" && !late)) return <Card><Working label={web?.message || `Preparing ${name}'s full analysis from its filings`} /></Card>;
  if (state === "locked") return <LockedAnalysis region={region} symbol={symbol} name={name} />;
  if (state === "none" || state === "preparing") return <Card><CardHead title="Full analysis" /><p className="k-small" role="status" data-testid="company-web-none">{webNote(name, web, again)}</p></Card>;
  if (state === "ask") {
    const open = async () => {
      setOpening(true); setError(null);
      try { setWeb(await load(true)); } catch (e) { setError((e as Error)?.message || "It could not be opened just now. Try again in a minute."); }
      finally { setOpening(false); }
    };
    return (
      <Card id="co-full" label="Full analysis" testId="company-v2-ask">
        <CardHead title={`${name}: the full analysis`} />
        <p className="k-small">{askLine(name)}</p>
        <button type="button" className="btn sm" disabled={opening} onClick={() => { void open(); }} data-testid="company-v2-open">
          {opening ? "Opening…" : "Open it here"}
        </button>
        {error && <span className="k-small k-muted" role="status">{error}</span>}
      </Card>
    );
  }
  const issues = knownIssues({ known_issues: web?.known_issues });
  return (
    <section className="co-web" aria-label={`${name}: the full analysis`} data-testid="company-web">
      {issues && (
        <Card id="co-known-issues" label="Known issues" testId="company-v2-issues">
          <CardHead title={issues.title} />
          <p className="k-small">{issues.intro}</p>
          <ul className="k-list">{issues.items.map((x, i) => <li key={i}>{x.what}{x.where ? ` (${x.where})` : ""}</li>)}</ul>
        </Card>
      )}
      <DeckPassHeld region={region} symbol={symbol} />
      {web?.results_note && <ResultsNoteCard note={web.results_note} />}
      <DocSpecView spec={web!.docspec_web!} scenes={web!.scenes} region={region} subject="company" after={after} onWhole={onWhole} />
    </section>
  );
}
