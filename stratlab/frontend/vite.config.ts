import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import { publicFonts } from "./scripts/publicFonts.mjs";
import { rewriteProxy } from "./scripts/rewriteProxy.mjs";
import { seoPages } from "./scripts/seoPages.mjs";
import { buildStamp } from "./scripts/buildStamp.mjs";

// Production forwards /stocks, /sitemap.xml, /sitemaps, /v and /c to the API (vercel.json); `vite` and `vite preview` do the
// same, to the API the app is pointed at (scripts/rewriteProxy.mjs). Those API pages use the site's fonts at /fonts
// (scripts/publicFonts.mjs).
const forwarded = rewriteProxy();

// Release 235: `vite preview` (the browser tests' web server; production is served by Caddy) keeps an idle connection as long as the tests' API does
// (tests/visual_server.py, 120 s). Node's default closes it after 5 s, and a test's own request sent at that moment was lost ("read ECONNRESET").
const keepConnections = { name: "keep-connections", configurePreviewServer: (s: { httpServer: unknown }) => { (s.httpServer as { keepAliveTimeout: number }).keepAliveTimeout = 120_000; } };

export default defineConfig({
  plugins: [react(), publicFonts(), seoPages(), keepConnections],
  // which build this bundle is (Admin → System shows it beside the server's: R24-009)
  define: { __APP_BUILD__: JSON.stringify(buildStamp()) },
  server: { proxy: forwarded },
  preview: { proxy: forwarded },
  build: {
    outDir: "dist",
    sourcemap: false,
    rolldownOptions: {
      // (30 Dec 2026) the shared blocks have no work of their own when loaded: a page that draws a card and a tag doesn't download the calendars, the bars and the tables
      // the same list of blocks names (their stylesheet, imported by the list itself, still comes)
      treeshake: { moduleSideEffects: (id: string) => !/src[\\/]components[\\/]kit[\\/]blocks[\\/](?!index)[^\\/]+\.tsx?$/.test(id) },
      output: {
        // boot178: no file's name says "sentry": ad blockers and Brave stop any address with it in, and the error reporter's file was
        // stopped that way (the page never drew). Its files are named "monitor" below; this catches a name that would say it anyway
        chunkFileNames: (c) => `assets/${c.name.replace(/sentry/gi, "monitor")}-[hash].js`,
        // the libraries every page needs get their own files: they rarely change, so browsers keep them across releases
        codeSplitting: {
          groups: [
            // (speed260: how a read waits out a release, on its own: a visitor's page downloads it only when a read found nobody, and never the account's code with it)
            { name: "reach", priority: 3, test: /src[\\/]lib[\\/]reach\.ts$/ },
            { name: "react", test: /node_modules[\\/](react|react-dom|react-router|react-router-dom|scheduler)[\\/]/ },
            { name: "auth", test: /node_modules[\\/](@supabase|tslib)[\\/]/ },
            // small pieces nearly every page uses, in one file instead of many tiny ones
            // what the entry point reads before anything else: no imports, so it stays out of the account code
            // ...and the bundler's own helper that preloads a lazy page's files (LIVE12A-013): grouped by default with the first library to
            // use it, React, so the entry waited for React's 260 kB before it could even ask for the landing's code
            { name: "boot", priority: 1, test: /src[\\/]lib[\\/](entry|config|http|returnTo)\.ts$|vite[\\/]preload-helper/ },
            // (the public pages use them too: none of them may import the account code below)
            // the consent banner and its settings too (ADS-1): every page draws it, so it rides in this file rather than adding its own
            // (conv101: not the app's icons: the public pages' three are components/IconsLite, here, so the landing page doesn't download the rest,
            // and /library none of its own files more)
            // (Release 225: the tab titles and the 64-byte key of Market Watch's launcher too, which had become files of their own)
            // (Release 253: the payments' pause too, 3 kB every page reads: as two files of its own it took /library past its limit)
            { name: "common", test: /src[\\/](lib[\\/](brand|titleLite|watchKey|format|marketHours|rotating|lazyRetry|ads|adsConfig|track|payPause)|components[\\/](IconsLite|Logo|ui|Tracking|FeedbackOpen|LegalLinks|PaymentsPaused))\.tsx?$/ },
            // the plans' prices and feature lists (14 kB) are the landing page's and the app's, not a policy page's: apart from this file they stay out of its download (R5V-020)
            // the plan cards' part (names, prices, limits, the cards' lines) is all the landing page downloads; the comparison table's rows
            // (plans.ts) are loaded by the app, the Plans page and the landing page's comparison fold (Release 43: the landing budget)
            // (conv101: with the plans' trust and cancel lines, content/trust, which the landing page and the Plans page share)
            { name: "planCore", test: /src[\\/](lib[\\/]planCore|content[\\/]trust)\.ts$/ },
            { name: "plans", test: /src[\\/]lib[\\/]plans\.ts$/ },
            // the signed-in app's own start-up: server calls with a login, and the account state. A visitor never downloads it
            // the two kit pieces that read the account (a plan note, the company picker): apart from the rest of the kit, which the public pages use
            // the two the landing page uses (the billing switch and the sign-in panel), on their own so the landing page stays small
            { name: "kit-lite", includeDependenciesRecursively: false, test: /src[\\/](components[\\/]kit[\\/](Seg|Dialog)\.tsx|lib[\\/]focusTrap\.ts)$/ },
            // (30 Dec 2026, the overhaul: the plain blocks, a card, a row, a tile, an icon and their sums, with nothing of the opening boxes' movement, the sections'
            // controls or the tables behind them: a public page that draws a card downloads these alone)
            // (the card, the tag, the plain rows, the icons and the even rows apart from the tiles, the bars and the lists: the landing page draws only these)
            { name: "card", priority: 2, includeDependenciesRecursively: false, test: /src[\\/](components[\\/](kit[\\/]blocks[\\/](card|icons|even|index)|pub[\\/]PubBoxes)\.tsx?|lib[\\/]scrollRows\.ts)$/ },
            { name: "boxes", priority: 1, includeDependenciesRecursively: false, test: /src[\\/](components[\\/]kit[\\/]blocks[\\/](parts|colours|sums|Bars)\.tsx?)$/ },
            // (30 Dec 2026: the library's own small pieces in two files, not eight, which the trade pages read too: a visitor's /library asks for fewer than 25 files (R8V-013))
            { name: "library", includeDependenciesRecursively: false, test: /src[\\/](components[\\/]LibraryBits\.tsx|lib[\\/](libraryList|libraryText|termMeanings)\.ts)$/ },
            { name: "rules", includeDependenciesRecursively: false, test: /src[\\/]lib[\\/](rules|tradeUi)\.ts$/ },
            // (and the two small helpers of the landing page's picture of the rules, which must not bring the library's own files with them)
            { name: "marks", priority: 2, includeDependenciesRecursively: false, test: /src[\\/]lib[\\/](ruleMarks|scatter)\.ts$/ },
            // the kit pieces the public pages draw (the library, a shared verdict, the policies, the sign-in gate), on their
            // own: in the rest of the kit's file they brought the sign-in library and the account code with them, some
            // forty files and 100 kB a visitor's /library waited for (R8V-013); the market chips and the card's details fold are here too (MO-5)
            // (30 Dec 2026: and the note under a test over a demerger, which the library and a verdict draw and the landing page doesn't)
            // (31 Dec 2026: and a menu's own behaviour, which the landing page has no use for)
            // (and the order a table keeps in the address: as a file of its own it made /library twenty-five)
            { name: "kit-public", includeDependenciesRecursively: false, test: /src[\\/](components[\\/]kit[\\/]popover\.ts|lib[\\/](csvDownload|intervals|popPlace|boxPlace|kept)\.ts|components[\\/]DemergerNote\.tsx|components[\\/]kit[\\/](Badge|Card|ChipBar|DataTable|FactTable|Disclosure|Stat|States|Form|PageHeader|LinkCard|Signed|Spark|Section|ReportFigure|ScrollList|FilterSheet)\.tsx|components[\\/]kit[\\/]barSlot\.ts|lib[\\/](noOrphan|lede|sections|persist|lockSlot|resize|scrollRows)\.ts)$/ },
            { name: "kit", includeDependenciesRecursively: false, test: /src[\\/](components[\\/]kit[\\/](?!index|Notice|StockPicker|Seg|Dialog|barSlot|popover)[^\\/]+\.tsx?|lib[\\/]dateInput\.ts)$/ },
            // Market Watch's launcher: the signed-in app has it in its first download, a visitor only when they press the button
            { name: "markets", includeDependenciesRecursively: false, test: /src[\\/](components[\\/]watch[\\/]Launcher\.tsx|lib[\\/]watchLayout\.ts)$/ },
            { name: "kit-account", includeDependenciesRecursively: false, test: /src[\\/]components[\\/]kit[\\/](Notice|StockPicker)\.tsx$/ },
            // boot178: the error reporter (lib/sentry, its filter) and the SDK it downloads: optional files, each its own lazy chunk; public/boot.js
            // knows them by this name and never reloads or says "Couldn't load StratLab" when one of them doesn't download
            { name: "monitor", includeDependenciesRecursively: false, test: /src[\\/]lib[\\/]sentry(Filter)?\.ts$/ },
            { name: "monitor-sdk", test: /node_modules[\\/]@sentry(-internal)?[\\/]/ },
            // S3 (Release 225): small pieces of the app's own frame that a page or two use as well: since a page's file is asked for beside the app's
            // (lib/pageFiles), each became a file of its own, a dozen requests more on a first load
            { name: "frame", includeDependenciesRecursively: false, test: /src[\\/](lib[\\/](lockText|tourMenu|menuSpace|calendarShow|exitSurvey|clock)|components[\\/](ViewAs|AccountWait|Onboarding))\.tsx?$/ },
            { name: "account", includeDependenciesRecursively: false, test: /src[\\/](lib[\\/](api|app|reach)|components[\\/]CompanySearch)\.tsx?$/ },
          ],
        },
      },
    },
  },
});
