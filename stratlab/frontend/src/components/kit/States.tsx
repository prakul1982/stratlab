import { useEffect, useState, type ReactNode } from "react";
import { SLOW_LOAD_MS, SLOW_LOAD_NOTE } from "../../lib/phoneFit";
import { Link } from "react-router-dom";

export type StateAction = { label: string; onClick?: () => void; to?: string };

const Action = ({ a, quiet = false }: { a: StateAction; quiet?: boolean }) => {
  const cls = quiet ? "btn quiet sm" : "btn sm";
  return a.to ? <Link className={cls} to={a.to}>{a.label}</Link> : <button type="button" className={cls} onClick={a.onClick}>{a.label}</button>;
};

/** Nothing here yet: a calm box that says what it is and what to do next (an optional button). `also`: a second way to start,
 * as a quiet button beside the first, not a link inside the sentence (LIVE3-022: Paper's options route was a link in the text). */
export function EmptyState({ title, children, action, also, icon }: { title: string; children?: ReactNode; action?: StateAction; also?: StateAction; icon?: ReactNode }) {
  return (
    <div className="k-state">
      <div className="ic" aria-hidden="true"><svg viewBox="0 0 24 24">{icon ?? <path d="M4 7h16M4 12h16M4 17h10" />}</svg></div>
      <b>{title}</b>
      {children && <p>{children}</p>}
      {action && also ? <div className="k-row k-state-acts"><Action a={action} /><Action a={also} quiet /></div> : action && <Action a={action} />}
    </div>
  );
}

/** Something could not be read: the same box with an orange edge, announced to screen readers. Say what happened in plain
 * words and what happens next; offer "Try again" when trying again can help. */
export function ErrorState({ title, children, action }: { title: string; children?: ReactNode; action?: StateAction }) {
  return (
    <div className="k-state error" role="alert">
      <div className="ic" aria-hidden="true"><svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="9" /><path d="M12 8v5M12 16.5v.5" /></svg></div>
      <b>{title}</b>
      {children && <p>{children}</p>}
      {action && <Action a={action} />}
    </div>
  );
}

/** A card whose read gave nothing to draw, from `unread(e)` (lib/http): a read that failed says so with Try again; one the server answered with "there is
 * none" (a US company that files no statements) says `none` and offers no button, since asking again gives the same answer (31 Dec 2026). */
export function ReadFailed({ title, none, why, again }: { title: string; none: string; why: { text: string; none: boolean }; again: () => void }) {
  return why.none ? <EmptyState title={none}>{why.text}</EmptyState> : <ErrorState title={title} action={{ label: "Try again", onClick: again }}>{why.text}</ErrorState>;
}

/** A card's placeholder while it loads: a few shimmering lines and a caption saying what is loading. A load that takes more than
 * SLOW_LOAD_MS says so, whichever card it is (RC7-008: 112 of the 115 placeholders sat on the same shimmer for as long as the server
 * took, with nothing said after 10 s); with `onRetry` it also offers a Retry (R25-005: a first visit of the day waited 10 s with
 * nothing to do). */
export function Skeleton({ label, lines = 4, onRetry, slowAfter = SLOW_LOAD_MS, page = false }: { label: string; lines?: number; onRetry?: () => void; slowAfter?: number;
  /** It stands for the page's main list, with more of the page under it: it holds the screen so nothing below moves (LIVE3-012). */
  page?: boolean }) {
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    setSlow(false);
    const t = window.setTimeout(() => setSlow(true), slowAfter);
    return () => window.clearTimeout(t);
  }, [slowAfter, label]);
const widths = [40, 100, 85, 60, 92, 70];
  return (
    <div className={page ? "k-skel-box k-skel-page" : "k-skel-box"} role="status" aria-busy="true" aria-label={label}>
      {/* the moving bar first: grey lines alone left people unsure whether anything was happening (owner, 5 Nov) */}
      <span className="k-working-bar" aria-hidden="true"><span /></span>
      {Array.from({ length: lines }, (_, i) => <span key={i} className="k-skel" style={{ width: `${widths[i % widths.length]}%` }} />)}
      <span className="k-stat-d">{label}…</span>
      {slow && (onRetry
        ? <span className="k-row" data-testid="skel-slow"><span className="k-stat-d">{SLOW_LOAD_NOTE}</span><button type="button" className="btn sm" onClick={() => { setSlow(false); onRetry(); }}>Retry</button></span>
        : <span className="k-stat-d" data-testid="skel-slow">{SLOW_LOAD_NOTE}</span>)}
    </div>
  );
}

/** Something is being prepared and the page fills in on its own (owner, 5 Nov: "everywhere we need processing time just a nice animated
 * loading bar, don't show exact warnings or issues"): a moving bar and one short line, never the internals of what is still running. */
export function Working({ label, small = false, inline = false }: { label: string; small?: boolean;
  /** In a table cell or a line of text: the bar alone, short, with the label for screen readers and as its tooltip (owner, 5 Nov: a
   *  results row's columns read "Reading" for minutes) */
  inline?: boolean }) {
  if (inline) {
    return (
      <span className="k-working inline" role="status" title={label} data-testid="cell-working">
        <span className="k-working-bar" aria-hidden="true"><span /></span>
        <span className="sr-only">{label}</span>
      </span>
    );
  }
  return (
    <div className={`k-working${small ? " sm" : ""}`} role="status" aria-live="polite">
      <span className="k-working-bar" aria-hidden="true"><span /></span>
      <span className="k-working-text">{label}</span>
    </div>
  );
}
