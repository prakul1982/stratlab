import { useEffect, useState } from "react";
import { api } from "../../lib/api";
import { useApp } from "../../lib/app";
import { ago, safeHref, dateOnly, fmtDate } from "../../lib/format";
import { Card, CardHead, DataTable, ErrorState, Light, Skeleton, type Column } from "../../components/kit";

type Rule = { id: string; area: string; name: string; value: string; where: string; source: string; since: string | null };
type Area = { area: string; label: string; reviewed: string; days: number; due: boolean; passed: { date: string; what: string }[]; next: { date: string; what: string } | null };
type Pending = { at: string; why: string; was?: string | null; now?: string; uses?: string | null; items?: { date: string; subject: string; url: string }[];
  /** the value as "Use this" would take it up; absent when the rule can only be changed in the code */ use?: unknown };
/** A rate taken up from Admin in place of the one typed in the code; `auto`: only the quarter's dates moved, no rate changed. */
type InUse = { shown: string; was: string | null; at: string; auto: boolean; from: string | null };
/** `used`: what reads the value, in plain words; `unit`: its unit ("dollars a million on sells"); `note`: a line of
 * explanation (DJ-029: "SEC fee rate 20.6" with no unit, code paths in the owner's page) */
type Source = { id: string; name: string; area: string; url: string; where: string; used?: string | null; unit?: string; note?: string | null; checked: string | null; shown: string | null;
  expected: string | null; error: string | null; fails: number; pending: Pending | null; in_use?: InUse | null };
type Rules = { rules: Rule[]; areas: Area[]; stale_days: number; watch: { sources: Source[]; last_run: string | null };
  check: { state: "pass" | "warn"; detail: string } };

/** Every hard-coded rate and rule, when each area was last checked against its official source, and what the daily
 * watch of those sources found. A changed rate waits here for "Use this" (Go back undoes it); only a quarter with every rate unchanged moves on
 * by itself, and a rule with no button is changed in the code and marked seen here. */
export function RulesPanel() {
  const { fail, notify } = useApp();
  const [r, setR] = useState<Rules | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [failed, setFailed] = useState(false);
  const [tries, setTries] = useState(0);
  useEffect(() => { setFailed(false); api<Rules>("/admin/rules").then(setR).catch(() => setFailed(true)); }, [tries]);
  const go = async (key: string, path: string, done?: string) => {
    setBusy(key);
    try { setR(await api<Rules>(path, { method: "POST" })); if (done) notify(done); } catch (e) { fail(e); } finally { setBusy(null); }
  };
  if (!r) return <Card label="Rates and rules">{failed ? <ErrorState title="The rates and rules couldn't be read" action={{ label: "Try again", onClick: () => setTries((n) => n + 1) }} /> : <Skeleton label="Loading the rates and rules" />}</Card>;
  const label = Object.fromEntries(r.areas.map((a) => [a.area, a.label]));
  // an area whose official source hasn't been read for three mornings or more can't be called OK (R56-006)
  const unread = new Set(r.watch.sources.filter((s) => s.error && s.fails >= 3).map((s) => s.area));
  const areas: Column<Area>[] = [
    { key: "a", header: "Area", rowHeader: true, cell: (a) => a.label },
    { key: "r", header: "Last reviewed", cell: (a) => <>{dateOnly(a.reviewed)} <span className="k-muted">({a.days} days)</span></> },
    { key: "n", header: "Next known change", wrap: true, cell: (a) => (a.next ? <>{dateOnly(a.next.date)} <span className="k-muted">· {a.next.what}</span></> : "–") },
    { key: "s", header: "Status", wrap: true, cell: (a) => (
      <span className="k-stack"><Light state={a.due || unread.has(a.area) ? "warn" : "ok"} word={a.due ? "Review" : unread.has(a.area) ? "Source unread" : "OK"} />
        {a.passed.length > 0 && <span className="k-note k-muted">since: {a.passed.map((p) => p.what).join("; ")}</span>}</span>) },
  ];
  const rules: Column<Rule>[] = [
    { key: "n", header: "Rule", rowHeader: true, wrap: true, cell: (x) => <span className="k-stack"><b>{x.name}</b><span className="k-note k-muted">{label[x.area]}</span></span> },
    { key: "v", header: "Value", wrap: true, cell: (x) => x.value },
    { key: "s", header: "Since", cell: (x) => (x.since ? (x.since.length === 10 ? dateOnly(x.since) : x.since) : "–") },
    { key: "so", header: "Source", wrap: true, cell: (x) => <span className="k-note k-muted adm-cell">{x.source}</span> },
  ];
  return (
    <Card testId="rules-panel" label="Rates and rules">
      <CardHead title="Rates and rules"
        info={`Tax slabs, STT, exchange fees, interest rates and contract rules StratLab uses, with the day each area was last checked against its official source. An area needs a review after ${r.stale_days} days, or when a day it is known to change has passed (1 April, each quarter's small-savings rates, the SEC's fiscal year). The official sources that can be read by a program are read every morning; a change is emailed to you and shown here. Nothing that changes a figure is applied by itself: where a rate offers Use this, pressing it takes the new value up at once, and Go back returns to the one before.`}
        actions={<button type="button" className="btn sm" disabled={busy === "run"} onClick={() => go("run", "/admin/rules/watch/run", "Sources read.")}>{busy === "run" ? "Reading the sources…" : "Read the sources now"}</button>} />
      <p className="k-small"><Light state={r.check.state === "pass" ? "ok" : "warn"} word={r.check.state === "pass" ? "OK" : "Review"} /> {r.check.detail}</p>
      <DataTable label="Rule areas" rows={r.areas} rowKey={(a) => a.area} columns={areas} />

      <h3 className="adm-sub">Official sources, read every morning{r.watch.last_run ? ` (last ${ago(r.watch.last_run)})` : ""}</h3>
      <div className="k-stack">
        {r.watch.sources.map((s) => (
          <div key={s.id} className="k-stack">
            <p className="k-row k-small">
              <Light state={s.pending ? "bad" : s.error ? "warn" : s.checked ? "ok" : "warn"} word={s.pending ? "Changed" : s.error ? "Unread" : s.checked ? "Same" : "Not read yet"} />
              <b>{s.name}</b>
              <span className="k-muted">{s.error ? `${s.error}${s.fails > 1 ? ` (${s.fails} days running)` : ""}` : s.shown ? `${s.shown}${s.unit ?? ""}` : ""}{s.expected && !s.pending ? ` · StratLab uses ${s.expected}${s.unit ?? ""}` : ""}</span>
              <a className="link" href={safeHref(s.url)} target="_blank" rel="noreferrer">Source</a>
            </p>
            {(s.used || s.note) && <p className="k-note k-muted">{[s.used && `Used for: ${s.used}.`, s.note].filter(Boolean).join(" ")}</p>}
            {s.in_use && (
              <div className="k-row k-small">
                <span>{s.in_use.auto ? "New quarter, every rate unchanged: the dates moved on by themselves" : `Taken up by you, in place of ${s.in_use.was ?? "the value in the code"}`} <span className="k-muted">({ago(s.in_use.at)})</span></span>
                <button type="button" className="btn quiet sm" disabled={busy === s.id} onClick={() => go(s.id, `/admin/rules/watch/${s.id}/back`, "Back to the value in the code.")}>Go back</button>
              </div>
            )}
            {s.pending && (
              <div className="k-row k-small">
                <span>{s.pending.items ? s.pending.items.map((c) => `${fmtDate(c.date)}: ${c.subject}`).join(" · ")
                  : `${s.pending.why}: now ${s.pending.now}${s.pending.uses ? `, StratLab uses ${s.pending.uses}` : s.pending.was ? `, was ${s.pending.was}` : ""}`} <span className="k-muted">({s.used ?? "for the record"}, {ago(s.pending.at)})</span></span>
                {!!s.pending.use && <button type="button" className="btn sm" disabled={busy === s.id} onClick={() => go(s.id, `/admin/rules/watch/${s.id}/use`, "In use now.")}>Use this</button>}
                <button type="button" className="btn quiet sm" disabled={busy === s.id} onClick={() => go(s.id, `/admin/rules/watch/${s.id}/seen`, "Marked seen.")}>Mark seen</button>
              </div>
            )}
          </div>
        ))}
      </div>

      {/* site87 (owner: no "Show all N" on any list): every rule, the table a block sized to the screen that scrolls inside itself */}
      <h3 className="k-sub">All {r.rules.length} rules</h3>
      <DataTable label="All rules" rows={r.rules} rowKey={(x) => x.id} columns={rules} />
    </Card>
  );
}
