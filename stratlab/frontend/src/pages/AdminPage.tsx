import { lazy, Suspense, useLayoutEffect, type ComponentType } from "react";
import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import { useApp } from "../lib/app";
import { setAdminCrumb } from "../lib/adminCrumb";
import { useDocTitle } from "../lib/title";
import { Card, PageHeader } from "../components/kit";
import { AccountWait } from "../components/AccountWait";
import { AdminData } from "./admin/AdminContext";
import { AdminHead } from "./admin/AdminHead";
import { AdminMenu } from "./admin/AdminMenu";
import { HomePage } from "./admin/HomePage";
import { groupLabel, moved, pageOf, pagesOf, placeAt, PLACES } from "./admin/places";
import "./admin/admin.css";
import { importWithRetry } from "../lib/lazyRetry";
import { Opening } from "../components/LoadGuard";

const load = <K extends string>(get: () => Promise<Record<K, ComponentType>>, name: K) =>
  lazy(() => importWithRetry(get).then((m) => ({ default: m[name] })));
const users = () => import("./admin/UsersSection"), small = () => import("./admin/pages"), quality = () => import("./admin/QualitySection");
const engines = () => import("./admin/EnginesSection"), kept = () => import("./admin/LibrarySection"), system = () => import("./admin/SystemSection");

/** Each page's view, by its group and path in places.ts (Home is in the first load: it is where Admin opens). */
const VIEWS: Record<string, ComponentType> = {
  "people/users": load(users, "UsersSection"),
  "people/ending": load(small, "EndingPage"),
  "people/tests": load(users, "TestAccountsCard"),
  "people/view-as": load(small, "ViewAsPage"),
  "people/invites": load(small, "InvitesPage"),
  "people/feedback": load(() => import("./admin/FeedbackSection"), "FeedbackSection"),
  "people/leaving": load(() => import("./admin/ExitSurveyPanel"), "ExitSurveyPanel"),
  "people/live": load(() => import("./admin/LivePanel"), "LivePanel"),
  "money/payments": load(() => import("./admin/PaymentsPage"), "PaymentsPage"),
  "money/decks": load(() => import("./admin/DeckPassPanel"), "DeckPassPanel"),
  "money/refunds": load(() => import("./admin/RefundCheckPanel"), "RefundCheckPanel"),
  "money/offers": load(small, "OffersPage"),
  "money/prices": load(() => import("./admin/PricesPanel"), "PricesPanel"),
  "money/invoices": load(small, "InvoicesPage"),
  "posts/emails": load(() => import("./admin/EmailSection"), "EmailSection"),
  "posts/follows": load(() => import("./admin/FollowsPanel"), "FollowsPanel"),
  "posts/signup": load(() => import("./admin/GrowthPanel"), "GrowthPanel"),
  "posts/linkedin": load(() => import("./admin/SocialSection"), "SocialSection"),
  "posts/blog": load(() => import("./admin/BlogPanel"), "BlogPanel"),
  "posts/maker": load(() => import("./admin/MakerPanel"), "MakerPanel"),
  "data/jobs": load(() => import("./admin/JobsPage"), "JobsPage"),
  "data/sources": load(() => import("./admin/SourcesPage"), "SourcesPage"),
  "data/broker": load(() => import("./admin/BrokerPage"), "BrokerPage"),
  "data/holidays": load(small, "HolidaysPage"),
  "data/funds": load(() => import("./admin/FundHousesPanel"), "FundHousesPanel"),
  "data/ipos": load(() => import("./admin/IpoPage"), "IpoPage"),
  "data/customers": load(() => import("./admin/SupplyQueuePanel"), "SupplyQueuePanel"),
  "data/updates": load(() => import("./admin/UpdatesPage"), "UpdatesPage"),
  "decks/month": load(engines, "DecksMonth"),
  "decks/themes": load(() => import("./admin/EngineSwitchPanel"), "EngineSwitchPanel"),
  "decks/companies": load(() => import("./admin/CompanyDeckPanel"), "CompanyDeckPanel"),
  "decks/ask": load(() => import("./admin/AskDeckPanel"), "AskDeckPanel"),
  "decks/rollup": load(engines, "RollupPage"),
  "decks/kept": load(kept, "KeptThemes"),
  "decks/files": load(kept, "KeptFiles"),
  "decks/strangers": load(kept, "Strangers"),
  "decks/results": load(kept, "KeptResults"),
  "decks/rebuild": load(() => import("./admin/PagesRebuildPanel"), "PagesRebuildPanel"),
  "checks/features": load(() => import("./admin/PlatformPanel"), "PlatformPanel"),
  "checks/market": load(quality, "MarketPage"),
  "checks/audit": load(quality, "AuditPage"),
  "checks/notes": load(quality, "NotesPage"),
  "checks/reported": load(quality, "ReportedPage"),
  "checks/rules": load(() => import("./admin/RulesPanel"), "RulesPanel"),
  "system/errors": load(system, "ErrorsPage"),
  "system/ai": load(small, "AIPage"),
  "system/services": load(system, "ServicesPage"),
  "system/storage": load(() => import("./admin/StoragePanel"), "StoragePanel"),
  "system/memory": load(() => import("./admin/MemoryPage"), "MemoryPage"),
  "system/fixed": load(small, "FixedPage"),
  "system/build": load(system, "BuildPage"),
};
/** The pages that write their own words under the title (AdminHead), because they say what the page found. */
const OWN_HEAD = new Set(["money/payments", "data/jobs", "data/sources"]);

function Frame() {
  const { pathname, search, hash } = useLocation();
  const to = moved(pathname, search);
  useDocTitle(`Admin: ${placeAt(pathname)?.label ?? "Home"}`);
  useLayoutEffect(() => {
    const p = placeAt(pathname), page = p && pageOf(p);
    setAdminCrumb(page ? { group: groupLabel(page.group), to: `/admin/${pagesOf(page.group)[0].parts[0].at}`, page: page.label } : null);
  }, [pathname]);
  if (to) return <Navigate to={to + hash} replace />;           // an address from before Release 245
  const here = placeAt(pathname), key = here && `${here.group}/${here.path}`;
  return (
    <div className="adm">{/* each page is one job: its cards are not closed or moved */}
      <AdminMenu />
      <div className="adm-main k-page" data-arrange="off" data-page={key ?? "home"}>
        {here && !OWN_HEAD.has(key!) && <AdminHead />}
        <Suspense fallback={<Card label="Loading"><Opening label={`Opening ${here?.label ?? "Admin"}`} /></Card>}>
          <Routes>
            <Route index element={<HomePage />} />
            {PLACES.flatMap((p) => {
              const at = `${p.group}/${p.path}`, View = VIEWS[at];
              return [<Route key={at} path={at} element={<View />} />, ...(p.sub ? [<Route key={`${at}/${p.sub}`} path={`${at}/${p.sub}`} element={<View />} />] : [])];
            })}
            <Route path="*" element={<Navigate to="/admin" replace />} />
          </Routes>
        </Suspense>
      </div>
    </div>
  );
}

/** Admin: its own area, seven groups of pages (places.ts PAGES), each made of one or more places at /admin/<group>/<place>, each place one job (PLACES). Only site owners get in. */
export function AdminPage() {
  const { me } = useApp();
  if (!me) return <div className="k-page"><PageHeader title="Admin" /><Card label="Opening admin"><AccountWait label="Opening admin" /></Card></div>;
  if (!me.is_admin) return <Navigate to="/" replace />;
  return <AdminData><Frame /></AdminData>;
}
