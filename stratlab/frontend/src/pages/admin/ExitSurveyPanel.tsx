import { useCallback, useEffect, useState } from "react";
import { api } from "../../lib/api";
import { fmtDateTime, IST, dateOnly } from "../../lib/format";
import { Card, CardHead, DataTable, EmptyState, ErrorState, Skeleton, type Column } from "../../components/kit";

/* feat207cal: Admin → People → Feedback → Exit survey. "What stopped you?" answers (after a cancel, after a delete, on leaving Plans): the count of each
 * reason by week for the last 12 weeks, where they were asked, and the recent few words people wrote. StratLab's own accounts are left out
 * (and counted apart). Backend: GET /admin/exit-survey (app/exit_survey.py). */

type Reason = "price" | "feature" | "trust" | "exploring" | "other";
type Report = {
  reasons: Record<Reason, string>; where: Record<string, string>;
  weeks: { week: string; counts: Record<Reason, number>; total: number }[];
  totals: Record<Reason, number>; total: number; by_where: Record<string, Record<Reason, number>>;
  recent: { at: string; where: string; reason: Reason; plan: string; text: string }[]; own_left_out: number;
  rules: { plans_secs: number; plans_every_days: number; per_day: number; keep_days: number };
};
const KEYS: Reason[] = ["price", "feature", "trust", "exploring", "other"];
type WeekRow = Report["weeks"][number];
type Recent = Report["recent"][number];

export function ExitSurveyPanel() {
  const [r, setR] = useState<Report | null>(null);
  const [failed, setFailed] = useState(false);
  const load = useCallback(async () => {
    setFailed(false);
    try { setR(await api<Report>("/admin/exit-survey")); } catch { setFailed(true); }
  }, []);
  useEffect(() => { void load(); }, [load]);
  if (!r) return <Card label="Exit survey">{failed ? <ErrorState title="The exit survey couldn't be read" action={{ label: "Try again", onClick: () => void load() }} /> : <Skeleton label="Loading the exit survey" lines={3} />}</Card>;
  const weekCols: Column<WeekRow>[] = [
    { key: "week", header: "Week of", rowHeader: true, cell: (w) => dateOnly(w.week), sortValue: (w) => w.week },
    ...KEYS.map((k) => ({ key: k, header: r.reasons[k], numeric: true, cell: (w: WeekRow) => w.counts[k] || "–", sortValue: (w: WeekRow) => w.counts[k] })),
    { key: "total", header: "All", numeric: true, cell: (w) => <b>{w.total}</b>, sortValue: (w) => w.total },
  ];
  const whereRows = Object.keys(r.where).map((k) => ({ k, name: r.where[k], counts: r.by_where[k] ?? ({} as Record<Reason, number>) }));
  const whereCols: Column<(typeof whereRows)[number]>[] = [
    { key: "name", header: "Asked when", rowHeader: true, cell: (x) => x.name },
    ...KEYS.map((k) => ({ key: k, header: r.reasons[k], numeric: true, cell: (x: (typeof whereRows)[number]) => x.counts[k] || "–", sortValue: (x: (typeof whereRows)[number]) => x.counts[k] ?? 0 })),
    { key: "all", header: "All", numeric: true, cell: (x) => <b>{KEYS.reduce((n, k) => n + (x.counts[k] ?? 0), 0)}</b>, sortValue: (x) => KEYS.reduce((n, k) => n + (x.counts[k] ?? 0), 0) },
  ];
  const recentCols: Column<Recent>[] = [
    { key: "text", header: "What they wrote", rowHeader: true, wrap: true, lead: true, cell: (x) => x.text },
    { key: "reason", header: "Reason", cell: (x) => r.reasons[x.reason] ?? x.reason },
    { key: "where", header: "Asked when", cell: (x) => r.where[x.where] ?? x.where },
    { key: "plan", header: "Plan", cell: (x) => ({ free: "Free", basic: "Basic", pro: "Pro" } as Record<string, string>)[x.plan] ?? x.plan },
    { key: "at", header: "When", cell: (x) => fmtDateTime(x.at, { zone: true, tz: IST }), sortValue: (x) => x.at },
  ];
  return (
    <Card testId="admin-exit-survey" label="Exit survey">
      <CardHead title={`Exit survey: ${r.total} answer${r.total === 1 ? "" : "s"} in 12 weeks`}
        info={`"What stopped you?", asked after a cancel, after an account is deleted, and once in ${r.rules.plans_every_days} days on a device when a signed-in Free account leaves Plans after ${r.rules.plans_secs} seconds without starting a checkout. Optional, one tap. Kept: the reason, a few cleaned words for "Missing a feature" and "Other", where it was asked and the plan, with the account id only (none after a delete). At most ${r.rules.per_day} answers a day for the site; kept ${Math.round(r.rules.keep_days / 365)} years.`} />
      <p className="k-small k-muted" data-testid="exit-survey-own">{r.own_left_out ? `${r.own_left_out} answer${r.own_left_out === 1 ? "" : "s"} from StratLab's own accounts left out.` : "StratLab's own accounts are left out of these counts."}</p>
      {r.total === 0
        ? <EmptyState title="No answers yet">Answers show here by week once people cancel, delete their account or leave Plans and answer.</EmptyState>
        : <>
          <DataTable label="Exit survey answers by week" rows={r.weeks} rowKey={(w) => w.week} columns={weekCols} />
          <DataTable label="Exit survey answers by where they were asked" rows={whereRows} rowKey={(x) => x.k} columns={whereCols} />
        </>}
      <h3 className="k-sub">Recent words</h3>
      {r.recent.length
        ? <DataTable label="Exit survey: the words people wrote" rows={r.recent} rowKey={(x, i) => `${x.at}-${i}`} columns={recentCols} stack />
        : <p className="k-small k-muted">No words yet: they come with "Missing a feature" and "Other".</p>}
    </Card>
  );
}
