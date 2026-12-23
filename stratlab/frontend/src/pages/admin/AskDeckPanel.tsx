import { useCallback, useEffect, useState } from "react";
import { api } from "../../lib/api";
import { useApp } from "../../lib/app";
import { fmtDate, fmtDateTime, IST } from "../../lib/format";
import { capsLine, costLine, leftLine, type AskAdmin, type AskDay, type AskRecent } from "../../lib/askDeck";
import { Badge, Card, CardHead, ConfirmDialog, DataTable, Field, FormActions, FormGrid, Select, Skeleton, Stat, StatRow, type Column } from "../../components/kit";

/* feat207ask: Admin → Decks and engines → Ask this analysis (backend app/ask_deck.py). The switch (OFF until the owner turns it on: every question is
 * an AI request, paid when Claude answers), each plan's questions a day and the whole site's (both counted on the server from midnight
 * India time, each within its ceiling), today's use and the last two weeks, and the latest questions with what came of them. */

const OUTCOME: Record<string, string> = { answered: "Answered", unanswerable: "Not in the analysis", refused: "Refused (advice)" };

export function AskDeckPanel() {
  const { notify, fail } = useApp();
  const [v, setV] = useState<AskAdmin | null>(null);
  const [busy, setBusy] = useState(false);
  const [confirm, setConfirm] = useState(false);
  const [caps, setCaps] = useState<Record<string, string>>({});
  const load = useCallback(async () => {
    try {
      const got = await api<AskAdmin>("/admin/ask-deck");
      setV(got);
      setCaps({ free: String(got.settings.caps.free), basic: String(got.settings.caps.basic), pro: String(got.settings.caps.pro), global: String(got.settings.global) });
    } catch (e) { fail(e); }
  }, [fail]);
  useEffect(() => { void load(); }, [load]);
  const save = async (body: Record<string, unknown>, done: string) => {
    setBusy(true);
    try {
      const got = await api<AskAdmin>("/admin/ask-deck", { method: "PUT", body });
      setV(got);
      notify(done);
    } catch (e) { fail(e); } finally { setBusy(false); }
  };
  const fx = v?.usd_inr ?? null;
  const dayCols: Column<AskDay>[] = [
    { key: "d", header: "Day", rowHeader: true, cell: (d) => fmtDate(d.day), sortValue: (d) => d.day },
    { key: "q", header: "Questions", numeric: true, cell: (d) => d.questions ?? 0, sortValue: (d) => d.questions ?? 0 },
    { key: "a", header: "Answered", numeric: true, cell: (d) => d.answered ?? 0, sortValue: (d) => d.answered ?? 0 },
    { key: "u", header: "Not in it", numeric: true, cell: (d) => d.unanswerable ?? 0, sortValue: (d) => d.unanswerable ?? 0 },
    { key: "r", header: "Refused", numeric: true, cell: (d) => d.refused ?? 0, sortValue: (d) => d.refused ?? 0 },
    { key: "p", header: "Free · Basic · Pro", numeric: true, cell: (d) => `${d.by_plan?.free ?? 0} · ${d.by_plan?.basic ?? 0} · ${d.by_plan?.pro ?? 0}`,
      sortValue: (d) => d.questions ?? 0 },
    { key: "l", header: "Left out of answers", wrap: true, cell: (d) => leftLine(d), sortValue: (d) => (d.left_figures ?? 0) + (d.left_advice ?? 0) + (d.left_uncited ?? 0) },
    { key: "c", header: "AI cost", numeric: true, cell: (d) => costLine(d.micros ?? 0, fx), sortValue: (d) => d.micros ?? 0 },
  ];
  const recentCols: Column<AskRecent>[] = [
    { key: "w", header: "When", cell: (r) => fmtDateTime(r.at, { zone: true, tz: IST }), sortValue: (r) => r.at },
    { key: "s", header: "Analysis", wrap: true, cell: (r) => `${r.kind === "company" ? "Company" : "Theme"}: ${r.subject}`, sortValue: (r) => r.subject },
    { key: "q", header: "Question", wrap: true, rowHeader: true, cell: (r) => r.q, sortValue: (r) => r.q },
    { key: "p", header: "Plan", cell: (r) => r.plan[0].toUpperCase() + r.plan.slice(1), sortValue: (r) => r.plan },
    { key: "o", header: "Outcome", cell: (r) => <Badge tone={r.status === "answered" ? "ok" : r.status === "refused" ? "plain" : "warn"} dot={false}>{OUTCOME[r.status] ?? r.status}</Badge>, sortValue: (r) => r.status },
    { key: "c", header: "AI cost", numeric: true, cell: (r) => costLine(r.micros, fx), sortValue: (r) => r.micros },
  ];
  const t = v?.today;
  return (
    <Card id="admin-ask-deck" label="Ask this analysis" testId="admin-ask-deck">
      <CardHead title="Ask this analysis" info="A question box on each company's full analysis and each theme's page. The answer comes only from that page's own figures and words, each sentence tied to its section; a figure the page does not print is left out, and buy, sell, hold or price-target questions get one fixed line with no AI request. Each question is an AI request (paid when Claude answers), so it is off until you turn it on, and each plan and the whole site have a daily number, counted on the server from midnight India time."
        actions={v ? <Select label="Ask this analysis" small value={v.settings.on ? "on" : "off"} disabled={busy}
          options={[{ value: "off", label: "Off" }, { value: "on", label: "On for readers" }]}
          onChange={(x) => (x === "on" ? setConfirm(true) : void save({ on: false }, "Ask this analysis is off. Nobody can ask until you turn it on."))} /> : undefined} />
      {!v ? <Skeleton label="Reading the switch and the use" lines={4} /> : (
        <>
          <p className="k-small" data-testid="admin-ask-deck-state">
            <Badge tone={v.settings.on ? "ok" : "plain"} dot={false}>{v.settings.on ? "On" : "Off"}</Badge> {capsLine(v)}.
          </p>
          <StatRow label="Today">
            <Stat label="Questions today" value={String(t?.questions ?? 0)} note={`${v.site_today} counted of the site's ${v.settings.global}`} />
            <Stat label="Answered" value={String(t?.answered ?? 0)} note={`${t?.unanswerable ?? 0} not in the analysis`} />
            <Stat label="Refused as advice" value={String(t?.refused ?? 0)} note="No AI request, not counted" />
            <Stat label="AI cost today" value={costLine(t?.micros ?? 0, fx)} note="What Claude's answers cost; other providers are free" />
          </StatRow>
          <FormGrid quad label="Questions a day" onSubmit={(e) => {
            e.preventDefault();
            void save({ caps: { free: Number(caps.free), basic: Number(caps.basic), pro: Number(caps.pro) }, global_cap: Number(caps.global) }, "The daily numbers are saved.");
          }}>
            {(["free", "basic", "pro"] as const).map((p) => (
              <Field key={p} label={`${p[0].toUpperCase()}${p.slice(1)} a day`} type="number" min={0} max={v.limits.per_account} step={1} value={caps[p] ?? ""}
                onChange={(e) => setCaps((c) => ({ ...c, [p]: e.target.value }))} hint={`0 to ${v.limits.per_account} each account`} />
            ))}
            <Field label="Whole site a day" type="number" min={0} max={v.limits.global} step={1} value={caps.global ?? ""}
              onChange={(e) => setCaps((c) => ({ ...c, global: e.target.value }))} hint={`0 to ${v.limits.global}, admins included`} />
            <FormActions><button type="submit" className="btn sm" disabled={busy}>Save the daily numbers</button></FormActions>
          </FormGrid>
          {v.days.length > 0 && <DataTable label="The last two weeks, newest first" columns={dayCols} rows={v.days} rowKey={(d) => d.day} stack />}
          {v.recent.length > 0
            ? <DataTable label="Today's latest questions, newest first" columns={recentCols} rows={v.recent} rowKey={(r, i) => `${r.at}-${i}`} stack />
            : <p className="k-note">No question asked today yet.</p>}
        </>
      )}
      {confirm && (
        <ConfirmDialog title="Turn Ask this analysis on for readers?" confirmLabel="Turn it on" busy={busy}
          onConfirm={() => { setConfirm(false); void save({ on: true }, "Ask this analysis is on for readers."); }} onClose={() => setConfirm(false)}>
          Each question is an AI request, paid when Claude answers. Readers get at most their plan's number a day ({v ? capsLine(v) : ""}).
        </ConfirmDialog>
      )}
    </Card>
  );
}
