import { useCallback, useEffect, useState } from "react";
import { api } from "../../lib/api";
import { useApp } from "../../lib/app";
import { fmtDate } from "../../lib/format";
import { followLimitLine } from "../../lib/follows";
import { Card, CardHead, DataTable, Field, FormActions, FormGrid, Select, Skeleton, Stat, StatRow, type Column } from "../../components/kit";

type Counts = { sent: number; events: number; errors: number; unsub: number; followed: number };
type FollowDay = Counts & { day: string };
type View = { settings: { on: boolean; daily_max: number }; ceiling: number; email_ready: boolean; limits: { free: number; basic: number; pro: number };
  followers: number; follows: number; companies: number; paused: number; today: FollowDay; month: Counts; days: FollowDay[] };

/** follow211: Admin → Emails and posts → Follow emails (backend app/follow_mail.py): the switch, the day's cap across the site, and counts only; nobody's
 * list of companies is shown. */
export function FollowsPanel() {
  const { notify, fail } = useApp();
  const [v, setV] = useState<View | null>(null);
  const [cap, setCap] = useState("");
  const [busy, setBusy] = useState(false);
  const take = (got: View) => { setV(got); setCap(String(got.settings.daily_max)); };
  const load = useCallback(async () => { try { take(await api<View>("/admin/follows")); } catch (e) { fail(e); } }, [fail]);
  useEffect(() => { void load(); }, [load]);
  const save = async (body: Record<string, unknown>, done: string) => {
    setBusy(true);
    try { take(await api<View>("/admin/follows", { method: "PUT", body })); notify(done); } catch (e) { fail(e); } finally { setBusy(false); }
  };
  const col = (key: keyof Counts, header: string): Column<FollowDay> => ({ key, header, numeric: true, cell: (d) => d[key], sortValue: (d) => d[key] });
  const cols: Column<FollowDay>[] = [{ key: "day", header: "Day", rowHeader: true, cell: (d) => fmtDate(d.day), sortValue: (d) => d.day },
    col("sent", "Emails sent"), col("events", "Events in them"), col("errors", "Errors"), col("unsub", "Unsubscribes"), col("followed", "New follows")];
  return (
    <Card id="admin-follows" label="Follow emails" testId="admin-follows">
      <CardHead title="Follow emails" info="What is new for the companies a person pressed Follow on, one email a morning at most (8 am to noon, India time), read from stored filings with no AI. Off, the Follow button is hidden and nothing is sent; every list is kept. They also stop while the mail service has fewer than 100 sends left for the day."
        actions={v ? <Select label="Follow emails" small value={v.settings.on ? "on" : "off"} disabled={busy} options={[{ value: "off", label: "Off" }, { value: "on", label: "On" }]}
          onChange={(x) => void save({ on: x === "on" }, x === "on" ? "Follow emails are on." : "Follow emails are off. Nobody's list is lost.")} /> : undefined} />
      {!v ? <Skeleton label="Reading the follow emails" lines={4} /> : <>
        {!v.email_ready && <p className="k-small k-warn-text">Email isn't set up on the server, so nothing can be sent and the button is hidden.</p>}
        <StatRow label="Follow emails">
          <Stat label="People following" value={String(v.followers)} note={`${v.paused} more paused their emails`} />
          <Stat label="Companies followed" value={String(v.companies)} note={`${v.follows} follows in all`} />
          <Stat label="Sent today" value={String(v.today.sent)} note={`of ${v.settings.daily_max} a day · ${v.today.errors} error${v.today.errors === 1 ? "" : "s"}`} />
          <Stat label="Last 30 days" value={String(v.month.sent)} note={`${v.month.errors} errors · ${v.month.unsub} unsubscribes`} />
        </StatRow>
        <FormGrid label="The day's cap" onSubmit={(e) => { e.preventDefault(); void save({ daily_max: Number(cap) }, "The day's cap is saved."); }}>
          <Field label="Emails a day, whole site" type="number" min={0} max={v.ceiling} step={1} value={cap} onChange={(e) => setCap(e.target.value)}
            hint={`0 to ${v.ceiling}. Whoever waited longest goes first; the rest the next morning. ${followLimitLine(v.limits)}`} />
          <FormActions><button type="submit" className="btn sm" disabled={busy}>Save the cap</button></FormActions>
        </FormGrid>
        {v.days.length > 0 && <DataTable label="Follow emails by day, newest first" columns={cols} rows={v.days} rowKey={(d) => d.day} stack />}
      </>}
    </Card>
  );
}
