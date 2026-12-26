import { ViewAsCard } from "../../components/ViewAs";
import { Card, Skeleton } from "../../components/kit";
import { useAdmin } from "./AdminContext";
import { AIPanel } from "./AIPanel";
import { FixesTable, FIX_COLUMNS } from "./Fixes";
import { HolidaysPanel } from "./HolidaysPanel";
import { InvoiceAdminPanel } from "./InvoiceAdminPanel";
import { LaunchOfferPanel } from "./LaunchOfferPanel";
import { OffersPanel, StudentRequests } from "./OffersPanel";
import { AccountsCard, InviteRewards } from "./UsersSection";
import { fixRows } from "./attention";
import { CsvButton } from "../../components/kit";

/* The pages of Admin that are one tool each, given what they need from the area's own data (AdminContext). */

export function EndingPage() { const { showTest } = useAdmin(); return <AccountsCard test={showTest} />; }
export function InvitesPage() { const { reload } = useAdmin(); return <InviteRewards onChanged={() => void reload()} />; }
export const ViewAsPage = () => <ViewAsCard />;
export const OffersPage = () => <><LaunchOfferPanel /><OffersPanel /><StudentRequests /></>;
export const InvoicesPage = () => <InvoiceAdminPanel />;
export function AIPage() { const { reload } = useAdmin(); return <AIPanel onChanged={() => void reload()} />; }

export function HolidaysPage() {
  const { ov, setOv } = useAdmin();
  const c = ov?.server.calendar;
  if (!c) return <Card label="Exchange holidays">{ov ? <p className="k-small k-muted">This server doesn't send the exchange holidays.</p> : <Skeleton label="Loading the exchange holidays" lines={4} />}</Card>;
  return <HolidaysPanel status={c} onSaved={(calendar) => setOv((o) => o && { ...o, server: { ...o.server, calendar } })} />;
}

/** Admin → System → Fixed by itself: what failed, what was tried and what it put right. */
export function FixedPage() {
  const { ov } = useAdmin();
  const rows = fixRows(ov?.server.autofix), now = ov?.server.autofix?.trying.length ?? 0, up = ov?.server.autofix?.escalated.length ?? 0;
  return (
    <Card label="Fixed by itself">
      <div className="viz-headline"><h2>{!ov ? "Reading…" : now ? `${now} being tried again now` : "Nothing is being fixed now"}{up ? `, ${up} waiting for you` : ""}</h2>{rows.length > 0 && <CsvButton name="admin-fixes" label="Automatic fixes" columns={FIX_COLUMNS} rows={rows} />}</div>
      <p className="k-small k-muted">A failed or stuck job runs again by itself up to three times: after 15 minutes, 45 minutes and 2 hours. The exchange holidays are read again and an AI provider is measured again. Only what that can't fix is emailed to you, once for each problem, and listed on Home.</p>
      {ov ? <FixesTable rows={rows} /> : <Skeleton label="Loading" lines={4} />}
    </Card>
  );
}
