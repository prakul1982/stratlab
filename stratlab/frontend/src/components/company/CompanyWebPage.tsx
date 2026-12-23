import { useEffect, useMemo, useState } from "react";
import { api } from "../../lib/api";
import { useApp } from "../../lib/app";
import { heldDeck } from "../../lib/deckPass";
import { askLine, assumesGrid, noteHeading, webPath, webState, type CompanyWeb, type Grid, type ResultsNote } from "../../lib/companyPage";
import { resultDay } from "../../lib/resultDay";
import { safeHref } from "../../lib/format";
import { Card, CardHead, Working } from "../kit";
import { DocSpecView } from "../theme/DocSpecView";
import { AskDeck } from "../AskDeck";
import { knownIssues, type DocSection } from "../theme/docspec";

/* cdeck4b (company plan 2.1 and 6.1, phase 4): the company deck's facts on the company page, while the company is on the engine's v2 mode
 * (the server says; otherwise nothing here shows and the page is as it is today). The deck's own sections from the same model (the server
 * checks the page against the deck: one figure, one string), "What changed since the last deck" first, the results-day note above them
 * when one is kept, and under "What the price assumes" (drawn only for its audience, admin by default) two sliders that pick a discount
 * rate and an exit multiple of the server's own grid. Nothing is counted on the page until the reader opens it when the server asks
 * (its plan's monthly decks): then it counts as the company's deck this month, once. */

export function AssumesSliders({ grid }: { grid: Grid }) {
  const [rate, setRate] = useState(Math.floor(grid.rates.length / 2));
  const [mult, setMult] = useState(Math.floor(grid.multiples.length / 2));
  const value = grid.cell(rate, mult);
  // deep206web (the live page: two sliders glued to their labels on one ragged line, the answer a plain sentence under them): each input
  // is a field of its own (its name, its value, the slider across, the grid's lowest and highest under its ends), side by side on a
  // desktop, and the answer stands as the figure it is
  const field = (name: string, opts: string[], at: number, set: (i: number) => void) => (
    <label className="cw-slider">
      <span className="cw-slider-head"><span>{name}</span><strong className="te-num">{opts[at]}</strong></span>
      <input type="range" min={0} max={opts.length - 1} step={1} value={at} aria-label={name} onChange={(e) => set(Number(e.target.value))} />
      <span className="cw-slider-ends" aria-hidden="true"><span>{opts[0]}</span><span>{opts[opts.length - 1]}</span></span>
    </label>
  );
  return (
    <div className="te-block" data-testid="assumes-sliders">
      <h3 className="te-block-title">Try other inputs</h3>
      <div className="cw-sliders">
        {field("Discount rate", grid.rates, rate, setRate)}
        {field("Exit multiple", grid.multiples, mult, setMult)}
        <p className="cw-pick" role="status" data-testid="assumes-pick">
          {value ? <><span className="cw-pick-k">Growth a year for ten years the price needs at these inputs</span><strong className="te-num cw-pick-v">{value}</strong></> : "No figure for these inputs."}
        </p>
      </div>
      <p className="k-note">{grid.note}</p>
    </div>
  );
}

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

export function CompanyWebPage({ region, symbol, name }: { region: "IN" | "US"; symbol: string; name: string }) {
  const { me } = useApp();
  const bought = !!heldDeck(me, region, symbol);      // follow211: bought while the page is open, it is asked for again and shows
  const [web, setWeb] = useState<CompanyWeb | null>(null);
  const [opening, setOpening] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = async (open = false) => {
    const res = await api<Response>(webPath(symbol, region, open), { raw: true });
    const got = (await res.json()) as CompanyWeb;
    if (res.status === 202) return { ...got, preparing: true };
    return got;
  };

  useEffect(() => {
    let live = true;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const tick = async (tries: number) => {
      try {
        const got = await load(false);
        if (!live) return;
        setWeb(got);
        if (got.preparing && tries < 12) timer = setTimeout(() => { void tick(tries + 1); }, Math.min(30, Math.max(3, Number(got.retry_after) || 10)) * 1000);
      } catch { if (live) setWeb(null); }        // the page as it is today: nothing of this shows
    };
    setWeb(null);
    void tick(0);
    return () => { live = false; if (timer) clearTimeout(timer); };
  }, [symbol, region, bought]);    // eslint-disable-line react-hooks/exhaustive-deps

  const grid = useMemo(() => assumesGrid(web?.docspec_web), [web]);
  const state = webState(web);
  if (state === "none" || state === "locked") return null;      // a plan without company decks: the deck button says where they are
  if (state === "preparing") return <Working small label={web?.message || `Preparing ${name}'s full analysis from its filings`} />;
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
  const after = (s: DocSection) => (grid && (s.kind === "assumes" || s.id === "assumes") ? <AssumesSliders grid={grid} /> : null);
  return (
    <section className="co-web" aria-label={`${name}: the full analysis`} data-testid="company-web">
      {issues && (
        <Card id="co-known-issues" label="Known issues" testId="company-v2-issues">
          <CardHead title={issues.title} />
          <p className="k-small">{issues.intro}</p>
          <ul className="k-list">{issues.items.map((x, i) => <li key={i}>{x.what}{x.where ? ` (${x.where})` : ""}</li>)}</ul>
        </Card>
      )}
      {web?.results_note && <ResultsNoteCard note={web.results_note} />}
      {/* feat207ask: questions about this analysis, answered from its own figures (shown only while the owner has it on) */}
      <AskDeck kind="company" region={region} subject={symbol} name={name} />
      <DocSpecView spec={web!.docspec_web!} scenes={web!.scenes} region={region} subject="company" after={after} />
    </section>
  );
}
