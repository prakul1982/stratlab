import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { alertsApi, CHANNEL_NAME, type RuleAlert } from "../lib/alerts";
import { useApp } from "../lib/app";
import { dayName } from "../lib/dateInput";
import { ago } from "../lib/format";
import { ruleAlertBlock, ruleAlertChoices, ruleLine, type RuleOn } from "../lib/ruleAlert";
import type { Notebook } from "../lib/types";
import { Bell } from "./Icons";
import { CheckField, Field, Notice, Select } from "./kit";
import { Modal } from "./ui";

/** "Alert me" on a notebook: a message when its own buy or sell rules are met at a day's close (Release 240, the owner's
 * pick). The alert keeps the rules it was set with, so an edit here is said and taken over only when asked. */
export function RuleAlertButton({ nb, inst, group, save }: { nb: Notebook; inst: { market?: string; fno?: boolean | null } | null; group: boolean; save: () => Promise<boolean> }) {
  const { fail, notify } = useApp();
  const [open, setOpen] = useState(false);
  const [mine, setMine] = useState<RuleAlert | null>(null);
  const [changed, setChanged] = useState(false);
  const [on, setOn] = useState<RuleOn>("either");
  const [repeat, setRepeat] = useState(true);
  const [busy, setBusy] = useState(false);
  const block = ruleAlertBlock(nb.strategy, inst, group);
  const iid = nb.instrument && "id" in nb.instrument ? nb.instrument.id : null;

  const take = (a: RuleAlert | null, stale = false) => { setMine(a); setChanged(stale); if (a) { setOn(a.op); setRepeat(a.repeat); } };
  // the alert this notebook has on what it tests now; read again when the box opens, after the edits on screen are saved
  useEffect(() => {
    let live = true;
    alertsApi.rule(nb.id).then((r) => { if (live) take(r.alert, r.changed); }).catch(() => undefined);
    return () => { live = false; };
  }, [nb.id, iid]);

  const show = async () => {
    setOpen(true);
    if (!(await save())) return;
    try { const r = await alertsApi.rule(nb.id); take(r.alert, r.changed); } catch { /* the last answer stays */ }
  };
  const choices = ruleAlertChoices(nb.strategy);
  const picked = choices.some((c) => c.value === on) ? on : choices[0].value;
  const isOn = mine?.status === "active";

  const set = async () => {
    setBusy(true);
    try {
      if (!(await save())) { notify("The rules couldn't be saved, so no alert was set. Try again in a moment."); return; }
      const r = await alertsApi.setRule({ notebook: nb.id, on: picked, repeat });
      take(r.alert);
      setOpen(false);
      const to = r.channels.map((c) => CHANNEL_NAME[c] ?? c).join(", ");
      notify([`Alert set. Next check: after the close on ${dayName(r.next)}.`, r.note, to ? "" : "Nothing is set up to send it yet, so it will show on your Alerts page only."].filter(Boolean).join(" "));
    } catch (e) { fail(e); } finally { setBusy(false); }
  };
  const off = async () => {
    if (!mine) return;
    setBusy(true);
    try { await alertsApi.remove(mine.id); take(null); setOpen(false); notify("Alert turned off."); } catch (e) { fail(e); } finally { setBusy(false); }
  };

  return (
    <>
      <button type="button" className="btn quiet sm" onClick={() => void show()} disabled={!!block && !mine} title={block?.long} data-testid="rule-alert">
        <Bell size={17} />{isOn ? "Alert on" : `Alert me${block && !mine ? ` (${block.short})` : ""}`}
      </button>
      {open && (
        <Modal title={isOn ? "Your alert on these rules" : "Alert me on these rules"} onClose={() => setOpen(false)}>
          <div className="k-stack" data-testid="rule-alert-box">
            {block ? <Notice tone="warn">{block.long}</Notice> : <>
              <p className="k-small">A message when your rules go from not met to met at a day's close on {nb.instrument && "symbol" in nb.instrument ? nb.instrument.symbol : "it"}. They are checked once a day, after the official closing price is in.</p>
              <Field label="What to watch">{(id) => <Select id={id} value={picked} onChange={(v) => setOn(v as RuleOn)} options={choices} />}</Field>
              <CheckField label="Keep it on after it goes off" checked={repeat} onChange={setRepeat} />
              {changed && <Notice role="status">The rules here have changed since you set this alert. It still watches the earlier ones until you press Use these rules.</Notice>}
            </>}
            {mine && mine.rule.lines.length > 0 && (
              <div className="k-stack k-tight">
                <b className="k-small">{changed ? "It watches the earlier rules" : isOn ? "It watches" : "It watched"}</b>
                {mine.rule.lines.map((l) => <span key={l.side} className="k-small k-any">{ruleLine(l)}</span>)}
                {mine.last_text && <span className="k-small k-muted k-any">Last: {mine.last_text}{mine.triggered_at ? ` · ${ago(mine.triggered_at)}` : ""}</span>}
              </div>
            )}
            <p className="k-note">A stop loss, target or time limit closes a trade, not a rule, so it isn't watched. It counts as one of your plan's stock alerts, and it reports a fact, not advice. <Link className="link" to="/alerts">All your alerts</Link></p>
            <div className="k-row">
              {!block && <button type="button" className="btn" disabled={busy} onClick={() => void set()}>{!isOn ? "Set alert" : changed ? "Use these rules" : "Save changes"}</button>}
              {mine && <button type="button" className="btn quiet" disabled={busy} onClick={() => void off()}>{isOn ? "Turn off" : "Remove it"}</button>}
            </div>
          </div>
        </Modal>
      )}
    </>
  );
}
