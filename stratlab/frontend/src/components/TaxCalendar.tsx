import { useEffect, useId, useState } from "react";
import { base, Download } from "./IconsLite";
import { track, type Props } from "../lib/analytics";
import { icsUrl, loadTaxCal, TAX_CAL_GOOGLE_NOTE, TAX_CAL_LABEL, TAX_CAL_LEAD, TAX_CAL_SOURCE, TAX_CAL_TRACK, type TaxCal } from "../lib/taxCal";
import "./taxcal.css";

/* feat207cal: "Add to my calendar" on the tax pages (the advance-tax landing, Tax tools' advance-tax tab). A button that opens a small panel
 * under it: one calendar file with all five dates (Apple Calendar, Outlook and the rest), and a Google Calendar link per date. The dates are
 * asked for when the panel first opens (lib/taxCal.ts). Lightweight on purpose: the tax landing loads it (no app kit, no dialog). Each use is
 * counted with track(): kind open / ics / google, `channel` the page it is on, and the landing's own source words. */

const CalIcon = () => <svg {...base(18)}><rect x="4" y="5" width="16" height="15" rx="2" /><path d="M8 3v4M16 3v4M4 10h16" /></svg>;

type State = { s: "idle" } | { s: "busy" } | { s: "ok"; v: TaxCal } | { s: "error"; m: string };

export function TaxCalendar({ channel, extra, className }: { channel: "landing" | "tools"; extra?: Props; className?: string }) {
  const [open, setOpen] = useState(false);
  const [st, setSt] = useState<State>({ s: "idle" });
  const [tries, setTries] = useState(0);
  const id = useId();
  const props = { ...(extra ?? {}), channel };
  useEffect(() => {
    if (!open) return;
    let live = true;
    setSt({ s: "busy" });
    loadTaxCal().then((v) => { if (live) setSt({ s: "ok", v }); }).catch((e: Error) => { if (live) setSt({ s: "error", m: e.message }); });
    return () => { live = false; };
  }, [open, tries]);
  const toggle = () => {
    if (!open) track(TAX_CAL_TRACK, { ...props, kind: "open" });
    setOpen((o) => !o);
  };
  return (
    <div className={`tcal${className ? ` ${className}` : ""}`} data-testid={`tax-cal-${channel}`}>
      <button type="button" className="btn outline tcal-btn" aria-expanded={open} aria-controls={id} onClick={toggle} data-testid="tax-cal-open">
        <CalIcon />{TAX_CAL_LABEL}
      </button>
      {open && (
        <div className="tcal-panel" id={id} role="region" aria-label="Tax due dates for your calendar">
          <p className="small tcal-lead">{TAX_CAL_LEAD}</p>
          {st.s === "busy" && <p className="small muted tcal-wait" role="status">Loading the dates…</p>}
          {st.s === "error" && (
            <p className="small tcal-err" role="alert">{st.m} <button type="button" className="tcal-retry" onClick={() => setTries((n) => n + 1)}>Try again</button></p>
          )}
          {st.s === "ok" && (<>
            <a className="btn sm tcal-ics" href={icsUrl(st.v)} download={st.v.filename} data-testid="tax-cal-ics"
              onClick={() => track(TAX_CAL_TRACK, { ...props, kind: "ics" })}><Download size={16} />Apple, Outlook and others (.ics file)</a>
            <ul className="tcal-list" aria-label="The dates">
              {st.v.events.map((e) => (
                <li key={e.id} className={`tcal-row tcal-${e.kind}`} data-testid="tax-cal-row">
                  <span className="tcal-when"><b>{e.label}</b><span className="small muted">{e.short}<span className="tcal-fy">{e.fy}</span></span></span>
                  <a className="btn outline sm tcal-g" href={e.google} target="_blank" rel="noopener noreferrer"
                    onClick={() => track(TAX_CAL_TRACK, { ...props, kind: "google" })} aria-label={`Add ${e.label}, ${e.short}, to Google Calendar (opens in a new tab)`}>Google Calendar</a>
                </li>
              ))}
            </ul>
            <p className="small muted tcal-note">{TAX_CAL_GOOGLE_NOTE} {TAX_CAL_SOURCE}</p>
          </>)}
        </div>
      )}
    </div>
  );
}
