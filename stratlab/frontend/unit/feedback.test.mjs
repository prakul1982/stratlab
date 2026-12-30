// Help & feedback (owner, 4 Nov): the form's choices and limit are the server's own, the browser is sent in a few words (never the
// whole user-agent string), the labelled button is in the menu's top and the phone's top bar, on Help and in the public footer,
// and Admin has the inbox with new reports counted in "Needs your attention".
// Run: npm run test:unit
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const { FEEDBACK_TYPES, FEEDBACK_MAX, browserLine } = await import("../src/lib/feedback.ts");
const read = (f) => readFileSync(new URL(`../${f}`, import.meta.url), "utf8");
const server = readFileSync(new URL("../../backend/app/feedback.py", import.meta.url), "utf8");

test("the three types and the length limit are the server's own", () => {
  for (const [value, label] of FEEDBACK_TYPES) assert.ok(server.includes(`"${value}": "${label}"`), value);
  assert.deepEqual(FEEDBACK_TYPES.map(([v]) => v), ["broken", "not_working", "idea"]);
  assert.match(server, new RegExp(`MAX_TEXT = ${FEEDBACK_MAX}\\b`));
});

test("the browser goes as a few words: name, major version and system, whatever the browser", () => {
  const cases = [
    ["Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.6723.58 Mobile Safari/537.36", "Chrome 130 on Android"],
    ["Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.5 Mobile/15E148 Safari/604.1", "Safari 17 on iOS"],
    ["Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) CriOS/129.0.6668.69 Mobile/15E148 Safari/604.1", "Chrome 129 on iOS"],
    ["Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36 Edg/130.0.2849.56", "Edge 130 on Windows"],
    ["Mozilla/5.0 (Macintosh; Intel Mac OS X 14.5; rv:131.0) Gecko/20100101 Firefox/131.0", "Firefox 131 on macOS"],
    ["Mozilla/5.0 (Linux; Android 14; SM-S918B) AppleWebKit/537.36 (KHTML, like Gecko) SamsungBrowser/26.0 Chrome/122.0.0.0 Mobile Safari/537.36", "Samsung Internet 26 on Android"],
    ["Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36 OPR/115.0.0.0", "Opera 115 on Linux"],
    ["curl/8.4.0", "A browser on another system"],
  ];
  for (const [ua, want] of cases) {
    const got = browserLine(ua);
    assert.equal(got, want, ua);
    assert.ok(got.length <= 120 && !/Mozilla|AppleWebKit|KHTML|Gecko\//.test(got), "no raw user-agent parts");
  }
});

test("Feedback in the account menu beside Help (owner, 5 Nov), Help, the public footer; one dialog at the root", () => {
  // not in the logo's row or the phone's top bar any more ("put this in accounts section": it crowded the logo)
  assert.doesNotMatch(read("src/components/Shell.tsx"), /FeedbackButton|openFeedback/);
  const menu = read("src/components/SideMenus.tsx");
  const help = menu.indexOf('to="/help"'), fb = menu.indexOf('onClick={done(openFeedback)}><Square icon={Chat} tint="green" />Feedback</button>');          // (changed on purpose, 30 Dec 2026, the pop-ups as approved: each line has its coloured square)
  assert.ok(help > 0 && fb > help && fb < menu.indexOf("Take the tour"), "right after Help, before the tour");
  // the opener, the button and the host ride in the shared file every page downloads; the dialog comes only when opened
  assert.match(read("vite.config.ts"), /\{ name: "common", test: [^\n]*FeedbackOpen/);
  for (const f of ["src/components/LegalLinks.tsx", "src/pages/Login.tsx", "src/pages/AppGates.tsx", "src/components/Shell.tsx", "src/main.tsx", "src/visitor/visitorMain.tsx", "src/components/FeedbackOpen.tsx"])
    assert.doesNotMatch(read(f), /from "(\.\.?\/)+(components\/)?Feedback"/, `${f} imports the dialog itself (not lazily)`);
  // one dialog in each half: the app's with its signed-in request, the public half's with a plain one (no account code for a visitor)
  assert.match(read("src/main.tsx"), /<FeedbackDialog onClose=\{\(\) => setOpen\(false\)\} me=\{!!me\} send=\{\(body\) => api\("\/feedback", \{ method: "POST", body \}\)\} notify=\{notify\} \/>/);
  assert.match(read("src/visitor/visitorMain.tsx"), /<FeedbackDialog onClose=\{\(\) => setOpen\(false\)\} me=\{false\} send=\{\(body\) => publicPost\("\/feedback", body\)\} \/>/);
  // the dialog itself is a lazy download in both halves, drawn only once asked for
  for (const f of ["src/main.tsx", "src/visitor/visitorMain.tsx"]) assert.match(read(f), /const FeedbackDialog = lazy\(/, f);
  assert.doesNotMatch(read("src/components/Feedback.tsx"), /from "\.\.\/lib\/(api|app|supabase)"/);
  assert.doesNotMatch(read("src/components/Feedback.tsx"), /from "\.\/kit"/, "the kit's index pulls the account pieces into a visitor's page");
  assert.match(read("src/components/FeedbackOpen.tsx"), /if \(location\.hash === "#feedback"\) setOpen\(true\);/);      // a link opens it too
  assert.match(read("e2e/ui-lint-world.ts"), /\.\.\.PLACES\.map\(placePath\),[^\n]*"\/help#feedback"\]/);           // the inbox and the dialog are laid out by the checker
  assert.match(read("src/components/LegalLinks.tsx"), /onClick=\{openFeedback\}>Feedback<\/button>/);
  assert.match(read("src/pages/AppGates.tsx"), /name="Report or suggest" onOpen=\{openFeedback\}/);
  // the public Help page's footer has the Feedback link (LegalLinks), so the landing page's download carries no second one
  // sent with the words: the path (no query), version, browser line, screen; nothing else from the page
  const dlg = read("src/components/Feedback.tsx");
  assert.match(dlg, /path: loc\.pathname, version: \(APP_BUILD\.sha \?\? ""\)\.slice\(0, 12\), browser: browserLine\(navigator\.userAgent\), screen: `\$\{innerWidth\}×\$\{innerHeight\}`/);
  assert.doesNotMatch(dlg, /localStorage|access_token|document\.cookie|loc\.search/);
});

test("Admin has the Feedback inbox, and new reports are in Needs your attention", () => {
  // (Release 245: the routes are made from places.ts, each page named in VIEWS)
  assert.match(read("src/pages/admin/places.ts"), /P\("people", "feedback", "Feedback"/);
  assert.match(read("src/pages/AdminPage.tsx"), /"people\/feedback": load\(\(\) => import\("\.\/admin\/FeedbackSection"\), "FeedbackSection"\)/);
  assert.match(read("src/pages/admin/attention.ts"), /if \(sv\.feedback_new\) out\.push\(\{ text: `\$\{plural\(sv\.feedback_new, "new feedback report"\)\} from users\.`, \.\.\.on\("people\/feedback"\)/);
  const inbox = read("src/pages/admin/FeedbackSection.tsx");
  for (const h of ["When", "Type", "What they wrote", "Page", "Plan", "Reply wanted", "Status"]) assert.ok(inbox.includes(`header: "${h}"`), h);
});
