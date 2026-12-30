// Release 236 (a customer from another rule builder): a demerger said beside every result, and a stop StratLab added said wherever a stop is
// shown as a rule. One shared piece each; these fail when a page stops using it.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync, statSync } from "node:fs";
import { register } from "node:module";

register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));
const R = await import("../src/lib/rules.ts");
const O = await import("../src/lib/options.ts");
const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");
const files = (dir) => readdirSync(new URL(`../${dir}`, import.meta.url)).flatMap((f) => {
  const p = `${dir}/${f}`;
  return statSync(new URL(`../${p}`, import.meta.url)).isDirectory() ? files(p) : /\.tsx?$/.test(f) ? [p] : [];
});

const s = { text: "Buy RELIANCE when RSI drops below 30, sell when it goes back above 55", risk: { sl: 2, tgt: 0 } };
const gaps = { mentioned: ["exit", "instrument"], notes: [], answered: {} };

test("a stop the idea didn't set is StratLab's until the person sets or removes it, before and after a test", () => {
  assert.equal(R.stopIsDefault(s, gaps), true);
  assert.equal(R.stopIsDefault(s, null), false);                                            // rules written by hand or copied
  assert.equal(R.stopIsDefault({ ...s, text: "Buy at RSI 30 with a 2% stop loss" }, gaps), false);
  assert.equal(R.stopIsDefault({ ...s, risk: { ...s.risk, sl: 0 } }, gaps), false);
  assert.match(R.addedStop(s.risk), /^StratLab added the 2% stop: your idea didn't set one\./);
  const page = read("src/pages/NotebookPage.tsx");
  assert.match(page, /defaultStop=\{stopIsDefault\(s, gaps\)\}/);
  assert.doesNotMatch(page, /defaultStop=\{[^}]*experiments\.length/);                       // it vanished with the first test
});

test("removing or changing it makes it the person's own, and rebuilding from new words asks the new words", () => {
  const off = R.stopChosen(s, { ...s, risk: { ...s.risk, sl: 0 } }, gaps);
  assert.equal(off.answered.sl, "No stop loss");
  const five = R.stopChosen(s, { ...s, risk: { ...s.risk, sl: 5 } }, gaps);
  assert.equal(five.answered.sl, "5% stop");
  assert.equal(R.stopIsDefault({ ...s, risk: { ...s.risk, sl: 5 } }, five), false);
  assert.equal(R.stopChosen(s, { ...s, entry: [] }, gaps), null);                            // another rule changed: still StratLab's
  const again = R.rebuiltGaps({ mentioned: ["sl", "tf"], answered: { sl: "3% stop", tf: "Daily" } }, { mentioned: ["exit"] });
  assert.deepEqual([again.mentioned, again.answered], [["tf", "exit"], { tf: "Daily" }]);
  assert.equal(R.rebuiltGaps(null, gaps), gaps);                                             // closed questions: the new words' answers are kept
});

test("the builder has one button to remove it, and paper and options say it too", () => {
  const rules = read("src/components/Rules.tsx");
  assert.match(rules, /data-testid="remove-default-stop"\s+onClick=\{\(\) => \{ setRisk\(\{ sl: 0 \}\)/);
  assert.match(rules, /\{addedStop\(r\)\}/);
  // (changed on purpose, 30 Dec, the overhaul the owner approved 29 Dec: a session's rules are a component the group's page shares)
  assert.match(read("src/pages/PaperPage.tsx"), /<SessionRules s=\{s\} cur=\{cur\} stopDefault=\{snap\.instrument\.stopDefault\}/);
  assert.match(read("src/components/paper/SessionRules.tsx"), /stopDefault && s\.risk\.sl > 0 && [^\n]*addedStop\(s\.risk\)/);
  assert.match(read("src/pages/OptionsPage.tsx"), /s\.signal\?\.stopDefault && [^\n]*addedStop\(/);
  assert.equal(O.signalFrom({ id: "n", name: "x", strategy: s, gaps }, null, "2026-01-01").stopDefault, true);
  assert.equal(O.signalFrom({ id: "n", name: "x", strategy: s }, null, "2026-01-01").stopDefault, undefined);
  // every place that starts a paper session from rules says whose stop it is, and search keeps what the words didn't say
  for (const f of files("src")) for (const line of read(f).split("\n"))
    if (/"\/live\/(sessions|groups)", \{ method: "POST", body: \{ strategy/.test(line)) assert.match(line, /stopDefault: stopIsDefault\(/, f);
  assert.match(read("src/components/SearchPalette.tsx"), /gaps: fitGaps\(b\.gaps\)/);
});

test("every page that shows a result's headline shows its demerger note", () => {
  const shown = ["src/pages/ExperimentPage.tsx", "src/pages/CompareExperiments.tsx", "src/pages/PublicVerdict.tsx", "src/pages/PublicLibrary.tsx",
    "src/pages/ScreenBacktest.tsx", "src/components/GuestTry.tsx", "src/components/LibraryBits.tsx", "src/pages/trade/ReplayPage.tsx"];
  for (const f of shown) assert.match(read(f), /<DemergerNote note=/, f);
  assert.equal(read("src/components/GuestTry.tsx").match(/<DemergerNote note=/g).length, 2);    // the first-visit try-out and the landing's
  for (const f of ["src/pages/NotebookPage.tsx", "src/components/LibraryBits.tsx"]) assert.match(read(f), /<DemergerFlag note=/, f);
  // beside the headline, not under the chart
  const page = read("src/pages/ExperimentPage.tsx");
  assert.ok(page.indexOf("<DemergerNote") > page.indexOf('aria-label="The verdict"') && page.indexOf("<DemergerNote") < page.indexOf("<RunPicture"));
  // a page that prints a verdict's headline large is on the list, or shows no share's own prices (an options test, the person's own trades)
  const heads = files("src").filter((f) => f.endsWith(".tsx") && /className=\{`verdict-head /.test(read(f)));
  assert.deepEqual(heads.filter((f) => !shown.includes(f)).sort(), ["src/components/test/OptPicture.tsx", "src/pages/trade/JournalPage.tsx"]);
});

// ---- point 4: paper options are same-day only, said wherever they are offered ----
const offers = [/options? paper trading/i, /paper trad(?:e|ing)[^.!?]{0,60}\boptions?\b/i, /\boptions?\b[^.!?]{0,60}paper trad(?:e|ed|ing)/i, /live paper trading/i];
test("every place that sells paper options says they are same-day only", () => {
  // one sentence at a time, in every file that sells the product: the plans, the home page, the questions, help, the search's features and imports
  const files = ["src/lib/planCore.ts", "src/lib/planFeatures.ts", "src/lib/plans.ts", "src/lib/help.ts", "src/lib/features.ts", "src/pages/Login.tsx", "src/pages/ImportPage.tsx",
    "src/content/faq.ts", "src/content/separateTools.ts"];
  for (const f of files) {
    const text = read(f);
    assert.ok(/same-day only|\$\{SAME_DAY\}/.test(text), `${f} never says it`);
  }
  // the two files the plan cards and the table are built from: every line that sells paper options carries the shared words
  for (const f of ["src/lib/planCore.ts", "src/lib/planFeatures.ts", "src/lib/plans.ts"]) {
    for (const line of read(f).split("\n").filter((l) => !/^\s*(\/\/|\*|\/\*)/.test(l) && offers.some((r) => r.test(l)) && /options (?:at set|paper)|paper options|and options/i.test(l)))
      assert.match(line, /\$\{SAME_DAY\}/, `${f}: ${line.trim().slice(0, 140)}`);
  }
  assert.match(read("src/components/OptionPicture.tsx"), /Same-day only: every trade opens and closes on one market day/);
});

// ---- point 3: a group of shares runs three of the four checks, so no page says every test or every library strategy ran four ----
test("no page says a group's strategy went through four checks", () => {
  for (const f of ["src/content/seo.ts", "src/content/about.ts", "src/lib/intro.ts", "src/lib/help.ts", "src/pages/PublicLibrary.tsx", "src/pages/Login.tsx"]) {
    const text = read(f).replace(/^\s*(?:\/\/|\*|\/\*).*$/gm, "");
    assert.doesNotMatch(text, /Every test ends in a verdict with four|(?:through|same test and|own backtest and|result of) four checks|runs four honesty checks/, f);
  }
});
