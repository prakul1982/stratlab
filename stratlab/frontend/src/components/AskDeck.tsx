import { useEffect, useId, useState, type FormEvent } from "react";
import { api } from "../lib/api";
import { ApiError } from "../lib/http";
import { seekTo } from "../lib/seekTo";
import { ASK_FOOT, ASK_PATH, ASK_STATUS_PATH, MAX_QUESTION, askBody, askShown, canAsk, citeLabel, sectionAnchor, starters, usageLine,
  type AskAnswer, type AskKind, type AskStatus } from "../lib/askDeck";
import { Dialog, Field, FormActions, FormGrid, usePhone, Working } from "./kit";

/* feat207ask: "Ask this analysis". rel219 (the owner, 24 Dec: "make it a button in panel only for now"): a button among the page's own at the
 * top, opening the question box in front of the page; the last answer is still there when it is opened again. Shown only while the owner has it
 * on (the server says); the answer is the page's own figures and words, each sentence with its section numbers, and the sections listed
 * under it with their period and source (a link scrolls to the section's card). A question asking for a call gets the server's one fixed
 * line; what the server left out of an answer is said. */
/** F8 (Release 225): the button came seconds after its row was drawn, wrapped it, and the page dropped 42 px under the reader. Its place is held
 * from the first moment until the server has said whether it shows (Release 234: by the button itself, not yet pressable, as an unseen one left a
 * hole under a phone's buttons for up to 25 seconds); where it didn't show last time on this device, no place is held. */
const placeKey = (kind: AskKind) => `stratlab.ask.${kind}`;
const showedLast = (kind: AskKind): boolean => { try { return localStorage.getItem(placeKey(kind)) !== "0"; } catch { return true; } };
const remember = (kind: AskKind, showed: boolean) => { try { localStorage.setItem(placeKey(kind), showed ? "1" : "0"); } catch { /* storage off */ } };

export function AskDeck({ kind, region, subject, name, ready = true, onJump }: { kind: AskKind; region: string; subject: string; name: string;
  /** Is the analysis open to this reader? null: not known yet. */
  ready?: boolean | null;
  /** Before a citation takes the reader to its section: the page brings the analysis into view (a company's other tabs hide it). */
  onJump?: (anchor: string) => void }) {
  const [shown, setShown] = useState(false);
  const phone = usePhone();
  const [status, setStatus] = useState<AskStatus | null | undefined>(undefined);      // undefined: not said yet; null: it couldn't be read
  const [place] = useState(() => showedLast(kind));
  const [q, setQ] = useState("");
  const [busy, setBusy] = useState(false);
  const [got, setGot] = useState<AskAnswer | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [asked, setAsked] = useState("");
  const listId = useId();

  useEffect(() => {
    let live = true;
    setStatus(undefined); setGot(null); setError(null); setShown(false);
    if (!ready) return;
    api<AskStatus>(ASK_STATUS_PATH).then((s) => { if (live) setStatus(s); }).catch(() => { if (live) setStatus(null); });
    return () => { live = false; };
  }, [kind, region, subject, ready]);
  const settled = ready === false || (ready === true && status !== undefined);
  const shows = ready === true && askShown(status);
  useEffect(() => { if (settled && status !== null) remember(kind, shows); }, [kind, settled, shows, status]);

  if (!settled && place) return <button type="button" className="btn quiet sm" disabled title="Opens when the full analysis has loaded" data-testid="ask-place">{phone ? "Ask" : "Ask this analysis"}</button>;
  if (!shows) return null;
  if (!askShown(status)) return null;
  const send = async (question: string) => {
    const text = question.trim();
    if (!text || busy) return;
    setBusy(true); setError(null); setAsked(text);
    try {
      const a = await api<AskAnswer>(ASK_PATH, { method: "POST", body: askBody(kind, region, subject, text) });
      setGot(a);
      setStatus({ on: a.on, limit: a.limit, used: a.used, left: a.left, plan: a.plan });
    } catch (e) {
      setGot(null);
      setError(e instanceof ApiError || e instanceof Error ? e.message : "It couldn't be asked just now. Try again in a minute.");
      if (e instanceof ApiError && e.code === "ask_daily_limit") setStatus((s) => (s ? { ...s, left: 0, used: s.limit ?? s.used } : s));
    } finally { setBusy(false); }
  };
  const submit = (e: FormEvent) => { e.preventDefault(); void send(q); };
  const open = canAsk(status);
  const usage = usageLine(status);
  const jump = (id: string) => {
    setShown(false);
    onJump?.(sectionAnchor(id));
    window.setTimeout(() => {            // after the box has closed (focus is back on its button) and the section's tab has opened
      const el = document.getElementById(sectionAnchor(id));
      // F5: a section not drawn yet is drawn next, and the page goes there when it is
      if (!el || el.hasAttribute("data-pending")) { seekTo(sectionAnchor(id)); return; }
      el.scrollIntoView({ behavior: "smooth", block: "start" }); (el.querySelector("h2, h3") as HTMLElement | null)?.focus?.({ preventScroll: true });
    }, 80);
  };

  return (
    <>
    <button type="button" className="btn quiet sm" onClick={() => setShown(true)} aria-haspopup="dialog" aria-label="Ask this analysis" data-testid="ask-open">{phone ? "Ask" : "Ask this analysis"}</button>
    {shown && <Dialog title="Ask this analysis" wide onClose={() => setShown(false)}>
    <div className="k-stack" data-testid="ask-deck">
      {status.limit === 0 ? (
        <p className="k-small" data-testid="ask-deck-plan">Asking questions of an analysis isn't on your plan.</p>
      ) : (
        <>
          <div className="ask-form">
          <FormGrid inline onSubmit={submit} label={`Ask about ${name}`}>
            <Field label="Your question" placeholder={starters(kind)[0]} value={q} maxLength={MAX_QUESTION} disabled={!open || busy}
              onChange={(e) => setQ(e.target.value)} autoComplete="off" data-testid="ask-deck-input" />
            <FormActions>
              <button type="submit" className="btn sm" disabled={!open || busy || !q.trim()} data-testid="ask-deck-send">{busy ? "Asking…" : "Ask"}</button>
            </FormActions>
          </FormGrid>
          </div>
          {!got && !busy && !error && open && (
            <div className="ask-starters" role="group" aria-label="Questions to start from">
              {starters(kind).map((s) => <button key={s} type="button" className="k-chip" onClick={() => { setQ(s); void send(s); }}>{s}</button>)}
            </div>
          )}
        </>
      )}
      <div aria-live="polite" className="ask-out">
        {busy && <Working small label="Reading this analysis for the answer" />}
        {error && <p className="k-small" role="alert" data-testid="ask-deck-error">{error}</p>}
        {got && !busy && (
          <div className="ask-answer" data-testid="ask-deck-answer" data-status={got.status}>
            <p className="k-small k-muted ask-q">“{asked}”</p>
            {got.status === "answered" ? (
              <>
                <p className="k-lede ask-text">
                  {got.sentences.map((s, i) => (
                    <span key={i}>{s.text}{s.cites.map((n) => {
                      const c = got.citations.find((x) => x.n === n);
                      return c ? <a key={n} className="ask-cite" href={`#${sectionAnchor(c.section_id)}`} aria-describedby={`${listId}-${n}`}
                        onClick={(e) => { e.preventDefault(); jump(c.section_id); }}>[{n}]</a> : null;
                    })}{i < got.sentences.length - 1 ? " " : ""}</span>
                  ))}
                </p>
                <ol className="ask-cites" aria-label="Where the answer comes from" data-testid="ask-deck-cites">
                  {got.citations.map((c) => (
                    <li key={c.n} id={`${listId}-${c.n}`}>
                      <a className="link" href={`#${sectionAnchor(c.section_id)}`} onClick={(e) => { e.preventDefault(); jump(c.section_id); }}>{citeLabel(c)}</a>
                    </li>
                  ))}
                </ol>
                {got.missing && <p className="k-small" data-testid="ask-deck-missing">{got.missing}</p>}
                {got.note && <p className="k-note" data-testid="ask-deck-note">{got.note}</p>}
              </>
            ) : (
              <>
                <p className="k-small" data-testid="ask-deck-message">{got.message}</p>
                {got.nearest && (
                  <p className="k-small" data-testid="ask-deck-nearest">The closest it shows, in{" "}
                    <a className="link" href={`#${sectionAnchor(got.nearest.section_id)}`} onClick={(e) => { e.preventDefault(); jump(got.nearest!.section_id); }}>{got.nearest.section}</a>: {got.nearest.line}</p>
                )}
              </>
            )}
          </div>
        )}
      </div>
      <p className="k-note">{ASK_FOOT}{usage && <> <span data-testid="ask-deck-usage">{usage}</span></>}</p>
    </div>
    </Dialog>}
    </>
  );
}
