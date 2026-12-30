import { lazy, StrictMode, Suspense, useCallback, useEffect, useLayoutEffect, useState, type ComponentType, type ReactNode } from "react";
import { guardThisPage } from "./lib/addressGuard";
import { callEnded, callStarted } from "./lib/inflight";
import { titleFor } from "./lib/title";
import { createRoot } from "react-dom/client";
import { useFeedbackOpen } from "./components/FeedbackOpen";
import { FigureReports } from "./components/FigureReportHost";
import { BrowserRouter, Link, Navigate, Route, Routes, useLocation, useNavigate } from "react-router-dom";
import { AppProvider, sessionUnconfirmed, useApp } from "./lib/app";
import { api } from "./lib/api";
import { pricingAgain } from "./lib/currency";
import { takeNext } from "./lib/returnTo";
import { isPublicForAll } from "./lib/entry";
import { applySeo, seoFor } from "./lib/seo";
import { pageview } from "./lib/analytics";
import { Shell } from "./components/Shell";
import { openTour } from "./components/Onboarding";
import { PageLock } from "./components/PageLock";
import { ViewAsBanner } from "./components/ViewAs";
import { Toast } from "./components/Toast";
import { PaymentsPausedHost } from "./components/PaymentsPaused";
import { UpdateBanner } from "./components/UpdateBanner";
import { Tracking } from "./components/Tracking";
import { VisitorApp } from "./visitor/VisitorApp";
import { LoadFailed, LoadGuard, Opening as OpeningSpinner, PageBoundary } from "./components/LoadGuard";
import { BootFrame } from "./components/BootFrame";
import { AccountRetry, AccountWait } from "./components/AccountWait";
import { SPACE_HOMES } from "./lib/spaces";
import { endsAt, endsAtShort } from "./lib/offer";
import { importWithRetry } from "./lib/lazyRetry";
import { FILES } from "./lib/pageFiles";
import { closedLine, nextOpenAt, reconnectAt } from "./lib/dataBack";
import type { Market } from "./lib/types";

// LIVE19B-003: the app's code is running, so it asks its own first reads: public/early.js, when it arrives after this (a cold launch: live it came
// at 9.8-10.2 s, after the app's own calls), asks nothing (it asked /public/data-online, /notebooks, /markets and Trade's strip a second time)
(window as unknown as { __stratlabApp?: number }).__stratlabApp = Date.now();

// every page loads when it's opened, so the first visit only downloads the page it shows
// A page whose file has already arrived (another page of the same file was opened: the company page after Research) is drawn at once,
// with no loading bar in between: page moves are not transitions (see BrowserRouter below), so a lazy page that waits even a moment
// would flash the bar and draw two headings. The choice is made once per visit to the page, so it is never swapped while open.
const arrived = new Map<() => Promise<unknown>, Record<string, ComponentType>>();
const page = <K extends string>(load: () => Promise<Record<K, ComponentType>>, name: K): ComponentType => {
  const Lazy = lazy(() => importWithRetry(load).then((m) => { arrived.set(load, m); return { default: m[name] as ComponentType }; }));
  return function Page() {
    const [Ready] = useState<ComponentType | null>(() => arrived.get(load)?.[name] ?? null);
    return Ready ? <Ready /> : <Lazy />;
  };
};
/** LIVE18B-010: while the app or the page is opening, counted as a call out (lib/inflight), so the analytics question (components/Tracking,
 * which waits for the page's calls) never comes beside "Opening…": no call is out while the code downloads or the sign-in is renewed, and
 * live it came at 6.8 s and the page's content then pushed it down (CLS 0.094). */
function HoldAsk() {
  useEffect(() => { callStarted(); return callEnded; }, []);
  return null;
}
/** The app's "Opening…" (components/LoadGuard), holding the analytics question while it shows (HoldAsk). */
function Opening(p: { label?: string }) {
  return <><OpeningSpinner {...p} /><HoldAsk /></>;
}
const SpaceHome = page(FILES.spaceHomes, "SpaceHome");
const TradeHome = page(FILES.spaceHomes, "TradeHome");
const MineHome = page(FILES.mineHome, "MineHome");
const GroupPage = page(FILES.navPages, "GroupPage");
const FeaturesPage = page(FILES.navPages, "FeaturesPage");
const InvestHome = page(FILES.spaceHomes, "InvestHome");
const MoneyHome = page(FILES.moneyHome, "MoneyHome");
const NotebooksHome = page(FILES.notebooksPage, "NotebooksHome");
const NewNotebook = page(FILES.home, "NewNotebook");
// signed in but not allowed (Admin for someone else) and Help; the pages for a visitor are in visitor/VisitorApp.tsx
const NoAccess = lazy(() => importWithRetry(FILES.appGates).then((m) => ({ default: m.NoAccess })));
const HelpPage = page(FILES.appGates, "HelpPage");
const NotFound = lazy(() => importWithRetry(() => import("./pages/Gate")).then((m) => ({ default: m.NotFound })));
const NotebookPage = page(FILES.notebookPage, "NotebookPage");
const ExperimentPage = page(FILES.experimentPage, "ExperimentPage");
const MarketPage = page(FILES.marketPage, "MarketPage");
const OptionsPage = page(FILES.optionsPage, "OptionsPage");
const PositioningPage = page(FILES.positioningPage, "PositioningPage");
const ImportPage = page(FILES.importPage, "ImportPage");
const OptionsBacktest = page(FILES.optionsBacktest, "OptionsBacktest");
const OptionsSession = page(FILES.optionsSession, "OptionsSession");
const PaperPage = page(FILES.paperPage, "PaperPage");
const ReplayPage = page(FILES.replayPage, "ReplayPage");
const SignalsPage = page(FILES.signalsPage, "SignalsPage");
const PlansPage = page(FILES.plansPage, "PlansPage");
const AccountPage = page(FILES.accountPage, "AccountPage");
// Account and Settings step 3a: the pages that used to be sections of Account
const SettingsPage = page(FILES.settingsPage, "SettingsPage");
const AssistantPage = page(FILES.assistantPage, "AssistantPage");
const AppPage = page(FILES.appPage, "AppPage");
const InvitePage = page(FILES.invitePage, "InvitePage");
const AdminPage = page(FILES.adminPage, "AdminPage");
const LibraryPage = page(FILES.libraryPage, "LibraryPage");
const CompareExperiments = page(FILES.compareExperiments, "CompareExperiments");
const ResearchHome = page(FILES.research, "ResearchHome");
const ThemesPage = page(FILES.research, "ThemesPage");
const PulsePage = page(FILES.research, "PulsePage");
const ComparePage = page(FILES.research, "ComparePage");
const CompareDeckPage = page(FILES.compareDeck, "CompareDeckPage");
const WatchlistPage = page(FILES.watchlistPage, "WatchlistPage");
const ScanPage = page(FILES.research, "ScanPage");
const DeepDivePage = page(FILES.deepDive, "DeepDivePage");
const InvestorHomePage = page(FILES.investorHome, "InvestorHomePage");
const HoldingsPage = page(FILES.holdingsPage, "HoldingsPage");
const MutualFundsPage = page(FILES.mutualFundsPage, "MutualFundsPage");
const TaxReportPage = page(FILES.taxReportPage, "TaxReportPage");
const TaxToolsPage = page(FILES.taxToolsPage, "TaxToolsPage");
const UsTaxPage = page(FILES.usTaxPage, "UsTaxPage");
const ItrExportPage = page(FILES.itrExportPage, "ItrExportPage");
const SipTestPage = page(FILES.sipTestPage, "SipTestPage");
const RatesPage = page(FILES.ratesPage, "RatesPage");
const NewsPage = page(FILES.newsPage, "NewsPage");
const RotationPage = page(FILES.research, "RotationPage");
const FilingsPage = page(FILES.research, "FilingsPage");
const ResultsPage = page(FILES.research, "ResultsPage");
const CorpActionsPage = page(FILES.corpActionsPage, "CorpActionsPage");
const CompanyPage = page(FILES.research, "CompanyPage");
const AlertsPage = page(FILES.alertsPage, "AlertsPage");
const ScreensPage = page(FILES.screens, "ScreensPage");
const BreadthPage = page(FILES.breadthPage, "BreadthPage");
const HeatmapPage = page(FILES.heatmapPage, "HeatmapPage");
const MoversPage = page(FILES.moversPage, "MoversPage");
const EtfGapsPage = page(FILES.etfGapsPage, "EtfGapsPage");
const FundsPage = page(FILES.fundsPage, "FundsPage");       // feat207mf: mutual funds, one fund at a time
const FundPage = page(FILES.fundPage, "FundPage");
const HoldersPage = page(FILES.holdersPage, "HoldersPage");
const EarningsCallsPage = page(FILES.earningsCallsPage, "EarningsCallsPage");
const BusinessGroupsPage = page(FILES.businessGroupsPage, "BusinessGroupsPage");
const BusinessGroupPage = page(FILES.businessGroupsPage, "BusinessGroupPage");
const DocSearchPage = page(FILES.docSearchPage, "DocSearchPage");   // search inside filings (lane b1)
const BizUpdatesPage = page(FILES.bizUpdatesPage, "BizUpdatesPage");
const NetWorthPage = page(FILES.netWorthPage, "NetWorthPage");
const JournalPage = page(FILES.journalPage, "JournalPage");
const FoChangesPage = page(FILES.foChangesPage, "FoChangesPage");
const ClosingAuctionPage = page(FILES.closingAuctionPage, "ClosingAuctionPage");
const StockFuturesPage = page(FILES.stockFuturesPage, "StockFuturesPage");
const StockLendingPage = page(FILES.stockLendingPage, "StockLendingPage");
const MarginFundingPage = page(FILES.marginFundingPage, "MarginFundingPage");
const IposPage = page(FILES.iposPage, "IposPage");
const IpoPage = page(FILES.ipoPage, "IpoPage");
const ChartPage = page(FILES.chartPage, "ChartPage");
// IA-1: the one Calendar's "All dates" and Market today's Flows
const CalendarPage = page(FILES.calendarPage, "CalendarPage");
const FlowsPage = page(FILES.flowsPage, "FlowsPage");
const DevKit = page(FILES.devKit, "DevKit");   // /dev/kit: the design kit on one page (dev builds and admins only)

/** Indian data is offline: say why in plain words, on one short line. On a weekend or holiday that's expected, not a
 * fault: the line says when the market opens again, not when the data login runs (DD-006, DC-002, DP2-036). */
function DataBanner({ note, market }: { note: { closed: "weekend" | "holiday" | null; back_at: string | null } | null; market?: Market }) {
  // the day and the time in India, where the login happens, and in the reader's own clock when that is another zone
  // (R46-011: "02:30 your time" on a Saturday was Monday's; R48-003: "your time" was UTC and never said IST); the market
  // picker and the questions about an idea say it from the same place (DA-004)
  const back = reconnectAt(note);
  if (note?.closed) {
    const line = closedLine(note.closed, nextOpenAt(market));
    return (
      <div className="banner data-banner" role="status">
        <span><span className="banner-full">{line.full}</span><span className="banner-short">{line.short}</span></span>
      </div>
    );
  }
  // LIVE11A-028: the normal overnight state in a quiet note, not the alarm colour (the orange stays for a login that didn't complete)
  if (back) return <div className="banner data-banner calm" role="status"><span>Indian price data reconnects on {back}, before the market opens.</span></div>;
  return (
    <div className="banner data-banner" role="status">
      <span>Indian market data is offline: today's data login hasn't completed.</span>
      <Link to="/settings#check" className="btn sm quiet">Run a connection check</Link>
    </div>
  );
}

/** The launch offer: every Pro feature free for everyone until a date. Dismissed per offer. */
function PromoBanner({ until }: { until: string }) {
  const key = `stratlab.promo.seen.${until.slice(0, 10)}`;
  const [hidden, setHidden] = useState(() => { try { return localStorage.getItem(key) === "1"; } catch { return false; } });
  if (hidden) return null;
  const day = endsAt(until);
  return (
    <div className="banner promo-banner">
      <span className="promo-text"><b>Launch offer:</b> <span className="promo-full">every Pro feature is free for everyone until {day}.<span className="promo-more"> After that, your plan's limits apply again.</span></span><span className="promo-short">Pro free until {endsAtShort(until)}</span></span>
      <span className="k-row promo-actions"><Link className="btn sm promo-plans" to="/plans">See plans</Link>
      <button type="button" className="btn sm quiet promo-got" aria-label="Dismiss" onClick={() => { try { localStorage.setItem(key, "1"); } catch { /* storage off */ } setHidden(true); }}>
        <span className="promo-got-text">Got it</span><span className="promo-x" aria-hidden="true">×</span>
      </button></span>
    </div>
  );
}

/** A page only the site's team opens: anyone else is told so, not sent home in silence. */
function AdminOnly({ what, children }: { what: string; children: ReactNode }) {
  const { me } = useApp();
  if (!me) return <div className="k-page"><AccountWait label="Checking access" /></div>;
  return me.is_admin ? <>{children}</> : <NoAccess what={what} email={me.email} />;
}

/** A moved address: its query and hash go along (/pricing?plan=pro#faq keeps both). */
function Redirect({ to }: { to: string }) {
  const { search, hash } = useLocation();
  return <Navigate to={{ pathname: to, search, hash }} replace />;
}

/** /tour (Instinct, 2 Nov: "/tour 404s but the tour starts from Help"): Home, with the short tour open over it. */
function TourRoute() {
  const nav = useNavigate();
  useEffect(() => {
    nav("/", { replace: true });
    // after Home has drawn, so the tour points at its controls (Onboarding, in the Shell, is already listening)
    const t = window.setTimeout(openTour, 0);
    return () => window.clearTimeout(t);
  }, [nav]);
  return null;
}

function Routed() {
  const { session, ready, dataOffline, dataNote, dataKnown, meError, me, markets } = useApp();
  const loc = useLocation();
  const nav = useNavigate();
  useEffect(() => { pageview(loc.pathname); }, [loc.pathname]);    // usage analytics: off without a key
  // back from Google sign-in: open the page the visitor started on (lib/returnTo.ts keeps it to StratLab's own pages)
  const signedIn = !!session;
  useEffect(() => {
    if (!signedIn) return;
    const next = takeNext();
    if (next) nav(next, { replace: true });
  }, [signedIn, nav]);
  // the pages anyone sees the same way (the policies, a shared verdict, a library strategy) and a visitor's pages: the landing
  // page, "Sign in to see …" on an app address, else Not found (visitor/VisitorApp.tsx titles and describes them)
  const everyone = isPublicForAll(loc.pathname);
  useEffect(() => { if (ready && session && !everyone) applySeo({ ...seoFor(loc.pathname, "account"), index: false }); }, [ready, session, everyone, loc.pathname]);
  // the page's own title from the first frame, while the sign-in is read and the page's code downloads (R8O-009: the tab
  // had no useful title for 2 s on /research/rotation and /admin/system); a visitor's pages set their own
  useLayoutEffect(() => { if (!everyone && (!ready || session)) document.title = titleFor(loc.pathname); }, [everyone, ready, session, loc.pathname]);
  // the analytics question comes first in the page's order, so the keyboard and a screen reader meet it before a hundred controls
  // (A11Y-2: it was the 127th Tab stop); signed in, the Shell draws it in the first row of its page column (LIVE7B-006)
  if (everyone) return <><VisitorApp userId={session?.user.id} /><Tracking /></>;
  if (!ready) return <><BootFrame><h1 className="sr-only">Opening StratLab</h1><Opening label="Opening StratLab" /></BootFrame><Tracking /></>;
  // a saved sign-in the sign-in service didn't answer for is not "signed out": say it couldn't load, offer Reload (R20-002)
  if (!session && sessionUnconfirmed(ready, session)) return <><main><LoadFailed what="your account" /></main><Tracking /></>;
  if (!session) return <><VisitorApp /><Tracking /></>;
  // the data status first (a moment at most, asked for beside the sign-in check): the offline line is then drawn with the page, never
  // pushed in over it a second later (LIVE11B-004)
  if (!dataKnown) return <><BootFrame><h1 className="sr-only">Opening StratLab</h1><Opening label="Opening StratLab" /></BootFrame><Tracking /></>;
  return (
    <Shell ask={<Tracking />}>
      <ViewAsBanner />{/* the owner is viewing the app as another plan: on every page until it is turned off */}
      {meError && <div className="banner" role="alert"><span>StratLab couldn't load your account: {meError}</span><AccountRetry /></div>}
      {dataOffline && !meError && <DataBanner note={me ? me.data_note ?? null : dataNote} market={markets.find((m) => m.id === "IN")} />}
      {me?.promo && loc.pathname !== "/" && loc.pathname !== "/plans" && !SPACE_HOMES.includes(loc.pathname) && <PromoBanner until={me.promo.until} />}{/* those show a countdown */}
      <PageLock />{/* a paid feature this plan lacks: said at the top, honestly (the server refuses it either way) */}
      {/* a page whose code is still on its way still has its one heading (axe page-has-heading-one, R7O-010) */}
      {/* a page that fails while it runs says so in its own place; only a failed download is a download message (R7T-011) */}
      <PageBoundary at={loc.pathname}>
      <Suspense fallback={<><h1 className="sr-only">Opening the page</h1><Opening /></>}>
      <Routes>
        <Route path="/" element={<SpaceHome />} />
        <Route path="/mine" element={<MineHome />} />
        <Route path="/all" element={<Redirect to="/mine" />} />
        {/* CX2: a "home" address typed or kept from elsewhere opens My space, not "Page not found" */}
        <Route path="/home" element={<Redirect to="/mine" />} />
        <Route path="/features" element={<FeaturesPage />} />
        {/* the landing page's own addresses, signed in: nothing to sign in to, so home; "about" is what the features page tells */}
        <Route path="/login" element={<Redirect to="/" />} />
        <Route path="/signup" element={<Redirect to="/" />} />
        <Route path="/about" element={<Redirect to="/features" />} />
        <Route path="/start" element={<Redirect to="/" />} />
        {/* tax122: the advance-tax landing is for visitors; signed in, the tax report is where the file goes */}
        <Route path="/tax" element={<Redirect to="/tax-report" />} />
        <Route path="/tax/advance-tax" element={<Redirect to="/tax-report" />} />
        <Route path="/trade/g/:group" element={<GroupPage />} />
        <Route path="/invest/g/:group" element={<GroupPage />} />
        <Route path="/money/g/:group" element={<GroupPage />} />
        <Route path="/trade" element={<TradeHome />} />
        <Route path="/invest" element={<InvestHome />} />
        <Route path="/money" element={<MoneyHome />} />
        <Route path="/notebooks" element={<NotebooksHome />} />
        <Route path="/new" element={<NewNotebook />} />
        <Route path="/n/:id" element={<NotebookPage />} />
        <Route path="/n/:id/market" element={<MarketPage />} />
        <Route path="/n/:id/compare" element={<CompareExperiments />} />
        <Route path="/n/:id/e/:v" element={<ExperimentPage />} />
        <Route path="/import" element={<ImportPage />} />
        <Route path="/library" element={<LibraryPage />} />
        <Route path="/options" element={<OptionsPage />} />
        <Route path="/trade/positioning" element={<PositioningPage />} />
        <Route path="/trade/positioning/stocks" element={<StockFuturesPage />} />
        <Route path="/options/backtest" element={<OptionsBacktest />} />
        <Route path="/options/s/:sid" element={<OptionsSession />} />
        <Route path="/paper" element={<PaperPage />} />
        <Route path="/paper/:sid" element={<PaperPage />} />
        <Route path="/trade/journal" element={<JournalPage />} />
        <Route path="/trade/fo-changes" element={<FoChangesPage />} />
        <Route path="/trade/closing-auction" element={<ClosingAuctionPage />} />
        <Route path="/trade/replay" element={<ReplayPage />} />
        <Route path="/trade/signals" element={<SignalsPage />} />
        <Route path="/trade/signals/:sid" element={<SignalsPage />} />
        {/* cal94: the one Calendar's two old addresses are two of its filters (lib/calendarShow) */}
        <Route path="/trade/events" element={<CalendarPage />} />
        <Route path="/plans" element={<PlansPage />} />
        {/* the landing page's addresses, signed in: Plans is the pricing page inside the app, Help has its own page */}
        <Route path="/pricing" element={<Redirect to="/plans" />} />
        {["/mutual-funds", "/funds"].map((p) => <Route key={p} path={p} element={<Redirect to="/invest/funds" />} />)}
        <Route path="/upgrade" element={<Redirect to="/plans" />} />
        <Route path="/help" element={<HelpPage />} />
        <Route path="/tour" element={<TourRoute />} />
        <Route path="/faq" element={<Redirect to="/help" />} />
        <Route path="/account" element={<AccountPage />} />
        {/* Account and Settings step 3a: new routes */}
        <Route path="/settings" element={<SettingsPage />} />
        <Route path="/assistant" element={<AssistantPage />} />
        <Route path="/app" element={<AppPage />} />
        <Route path="/invite" element={<InvitePage />} />
        <Route path="/admin/*" element={<AdminOnly what="The admin pages"><AdminPage /></AdminOnly>} />
        <Route path="/news" element={<NewsPage />} />
        <Route path="/holdings" element={<HoldingsPage />} />
        <Route path="/tax-report" element={<TaxReportPage />} />
        <Route path="/money/net-worth" element={<NetWorthPage />} />
        <Route path="/money/mutual-funds" element={<MutualFundsPage />} />
        <Route path="/money/tax-tools" element={<TaxToolsPage />} />
        <Route path="/money/calendar" element={<CalendarPage />} />
        <Route path="/money/us-tax" element={<UsTaxPage />} />
        <Route path="/money/itr" element={<ItrExportPage />} />
        <Route path="/money/sip-test" element={<SipTestPage />} />
        <Route path="/money/rates" element={<RatesPage />} />
        <Route path="/alerts" element={<AlertsPage />} />
        <Route path="/research" element={<ResearchHome />} />
        <Route path="/research/themes" element={<ThemesPage />} />
        <Route path="/research/pulse" element={<PulsePage />} />
        <Route path="/research/compare" element={<ComparePage />} />
        <Route path="/research/compare/deck" element={<CompareDeckPage />} />
        <Route path="/research/watchlist" element={<WatchlistPage />} />
        <Route path="/research/scan" element={<ScanPage />} />
        {/* "Scans" was a row of tabs: its pages are now Find stocks and Market view, so the old address opens the first scan */}
        <Route path="/research/scans" element={<Redirect to="/research/scan" />} />
        <Route path="/scans" element={<Redirect to="/research/scan" />} />
        <Route path="/watchlist" element={<Redirect to="/research/watchlist" />} />
        <Route path="/research/screens" element={<ScreensPage />} />
        <Route path="/research/rotation" element={<RotationPage />} />
        <Route path="/invest/breadth" element={<BreadthPage />} />
        <Route path="/invest/heatmap" element={<HeatmapPage />} />
        <Route path="/invest/movers" element={<MoversPage />} />
        <Route path="/invest/etf-gaps" element={<EtfGapsPage />} />
        <Route path="/invest/funds" element={<FundsPage />} />
        <Route path="/invest/funds/:id" element={<FundPage />} />
        <Route path="/invest/holders" element={<HoldersPage />} />
        <Route path="/invest/groups" element={<BusinessGroupsPage />} />
        <Route path="/invest/groups/:slug" element={<BusinessGroupPage />} />
        <Route path="/invest/business-updates" element={<BizUpdatesPage />} />
        <Route path="/invest/stock-lending" element={<StockLendingPage />} />
        <Route path="/invest/margin-funding" element={<MarginFundingPage />} />
        <Route path="/invest/ipos" element={<IposPage />} />
        <Route path="/invest/ipos/:id" element={<IpoPage />} />
        <Route path="/calendar" element={<CalendarPage />} />
        <Route path="/invest/flows" element={<FlowsPage />} />
        <Route path="/dev/kit" element={import.meta.env.DEV ? <DevKit /> : <AdminOnly what="The design kit"><DevKit /></AdminOnly>} />
        <Route path="/chart/:market/:symbol" element={<ChartPage />} />
        <Route path="/research/filings" element={<FilingsPage />} />
        <Route path="/research/search" element={<DocSearchPage />} />
        <Route path="/research/results" element={<ResultsPage />} />
        <Route path="/research/corporate-actions" element={<CorpActionsPage />} />
        <Route path="/research/earnings-calls" element={<EarningsCallsPage />} />
        <Route path="/research/IN/:symbol/deep" element={<DeepDivePage />} />
        <Route path="/research/US/:symbol/deep" element={<DeepDivePage />} />
        <Route path="/research/investor" element={<InvestorHomePage />} />
        <Route path="/research/:region/:symbol" element={<CompanyPage />} />
        <Route path="*" element={<NotFound signedIn />} />
      </Routes>
      </Suspense>
      </PageBoundary>
    </Shell>
  );
}

/** Help & feedback in the signed-in app: its own request (with the sign-in) and its toast. */
const FeedbackDialog = lazy(() => importWithRetry(() => import("./components/Feedback")));
function AppFeedback() {
  const { me, notify } = useApp();
  const [open, setOpen] = useFeedbackOpen();
  return open ? <Suspense fallback={null}><FeedbackDialog onClose={() => setOpen(false)} me={!!me} send={(body) => api("/feedback", { method: "POST", body })} notify={notify} /></Suspense> : null;
}

/** The payments-paused notice, over any page; opening it reads the account (or the public prices) again (lib/payPause.ts). */
function AppPaymentsPaused() {
  const { me, refreshMe } = useApp();
  return <PaymentsPausedHost onOpen={() => void (me ? refreshMe() : pricingAgain().catch(() => undefined))} />;
}

function App() {
  const nav = useNavigate();
  const goToPlans = useCallback(() => nav("/plans"), [nav]);
  return (
    <AppProvider goToPlans={goToPlans}>
      <Routed />
      {/* Help & feedback: one dialog for every page, signed in or not (owner, 4 Nov) */}
      <AppFeedback />
      <AppPaymentsPaused />
      {/* "Report an error in this figure" and the note when one is fixed (owner, 12 Nov) */}
      <FigureReports />
      <Toast />
      {/* upd174: an open tab offers a Reload once StratLab has been released again */}
      <UpdateBanner />
    </AppProvider>
  );
}

/** Draw the signed-in app (or the first moment of it, before the sign-in check is back). The entry point (entry.tsx) calls this. */
export function startApp(root: HTMLElement) {
  // without the config the app can't tell who is signed in: never draw it as signed out
  if (!window.STRATLAB_CONFIG?.SUPABASE_URL) { window.__stratlabShowLoadError?.(); return; }
  // (the account itself was asked for at the start, beside the app's code: entry.tsx, lib/accountEarly.ts, LIVE13B-004)
  // (and the first page's own file, by its address: entry.tsx, lib/pageFiles.ts)
  guardThisPage();
  createRoot(root).render(
    <StrictMode>
      <LoadGuard>
        {/* every move to another page shows at once (owner, 7 Nov: "the single click is still not working ... i still have to click multiple
            times"): as a transition (the router's default) the old page stayed on screen, with nothing moving, until the new page's code
            had arrived, so a first click looked like it did nothing. Now the page's loading bar shows the moment it is clicked. */}
        <BrowserRouter useTransitions={false}>
          <App />
        </BrowserRouter>
      </LoadGuard>
    </StrictMode>,
  );
}
