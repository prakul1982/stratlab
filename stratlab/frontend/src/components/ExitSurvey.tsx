import { useId, useState } from "react";
import { QUESTION, REASONS, TEXT_LABEL, TEXT_MAX, WITH_TEXT, wordsFor, type Reason } from "../lib/exitSurvey";
import "./exitsurvey.css";

/* feat207cal: "What stopped you?" One tap answers (Too expensive, Didn't trust the data, Just exploring); "Missing a feature" and "Other" open
 * a short box for a few words, sent with Send. Skip closes it. `send` does the sending (signed in, or with the delete's ticket); a failure is let
 * go with a thank-you all the same, as the answer is optional and nothing waits on it. */
export const KEPT_NOTE = "Kept with your account id only: no email or name.";
export function ExitSurvey({ send, onDone, lede, note = KEPT_NOTE, testId = "exit-survey", headingLevel = 3 }: {
  send: (reason: Reason, text: string) => Promise<unknown>; onDone: () => void; lede?: string; note?: string; testId?: string; headingLevel?: 2 | 3;
}) {
  const [reason, setReason] = useState<Reason | null>(null);
  const [text, setText] = useState("");
  const [state, setState] = useState<"ask" | "busy" | "done">("ask");
  const id = useId();
  const H = headingLevel === 2 ? "h2" : "h3";
  const go = async (r: Reason, words: string) => {
    setState("busy");
    try { await send(r, wordsFor(r, words)); } catch { /* optional: never in the way */ }
    setState("done");
  };
  const pick = (r: Reason) => {
    setReason(r);
    if (!WITH_TEXT.includes(r)) void go(r, "");
  };
  if (state === "done") {
    return (
      <div className="xs xs-done" data-testid={testId} role="status">
        <p className="xs-thanks"><b>Thanks.</b> That helps us decide what to build and fix next.</p>
        <button type="button" className="btn quiet sm" onClick={onDone}>Close</button>
      </div>
    );
  }
  return (
    <div className="xs" data-testid={testId} role="group" aria-labelledby={`${id}-q`}>
      <div className="xs-head">
        <H className="xs-q" id={`${id}-q`}>{QUESTION}</H>
        <span className="small muted">{lede ?? "One tap, optional."}</span>
      </div>
      <div className="xs-opts" role="radiogroup" aria-labelledby={`${id}-q`}>
        {REASONS.map((o) => (
          <button key={o.value} type="button" role="radio" aria-checked={reason === o.value} className="k-chip xs-opt" disabled={state === "busy"}
            onClick={() => pick(o.value)}>{o.label}</button>
        ))}
      </div>
      {reason && WITH_TEXT.includes(reason) && (
        <form className="xs-more" onSubmit={(e) => { e.preventDefault(); void go(reason, text); }}>
          <label className="xs-fld"><span className="small">{TEXT_LABEL[reason as "feature" | "other"]}</span>
            <input value={text} onChange={(e) => setText(e.target.value)} maxLength={TEXT_MAX} autoComplete="off" autoFocus disabled={state === "busy"}
              placeholder={reason === "feature" ? "e.g. options backtests" : ""} data-testid="exit-survey-text" /></label>
          <button type="submit" className="btn sm" disabled={state === "busy"}>{state === "busy" ? "Sending…" : "Send"}</button>
        </form>
      )}
      <div className="xs-go">
        <button type="button" className="btn quiet sm" onClick={onDone} disabled={state === "busy"}>Skip</button>
        <span className="small muted">{note}</span>
      </div>
    </div>
  );
}
