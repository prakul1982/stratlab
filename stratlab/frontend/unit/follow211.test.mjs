// follow211: following a company by email, as the pages say it. The kinds, the once-a-morning rule and each plan's number are the server's
// (backend/app/follow_mail.py, plans.py). Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");

test("the sheet's words agree with what the server sends, and come before the button that follows", () => {
  const words = read("src/lib/follows.ts"), server = read("../backend/app/follow_mail.py"), sheet = read("src/components/FollowCompany.tsx");
  assert.match(words, /One email a morning at most, with every company you follow in it\. A morning with nothing new sends nothing\./);
  assert.match(server, /HOURS = \(8, 12\)/);
  for (const kind of ["results", "action", "holders", "rating", "analysis"]) assert.ok(server.includes(`"${kind}"`), kind);
  assert.equal((words.match(/FOLLOW_KINDS: \[string, string\]\[\] = \[([\s\S]*?)\n\];/)?.[1].match(/^\s+\[/gm) ?? []).length, 5);
  assert.ok(sheet.indexOf("FOLLOW_OFTEN}") < sheet.indexOf('data-testid="follow-confirm"'), "how often is said above the Follow button");
  assert.doesNotMatch(words + sheet, /\b(buy|sell|recommend|hurry|limited time)\b/i);
});

test("each plan's number is the server's", () => {
  const plans = read("../backend/app/plans.py");
  assert.deepEqual([...plans.matchAll(/"follows": (\d+)/g)].map((m) => Number(m[1])), [3, 25, 100]);
  assert.deepEqual([...read("src/lib/planCore.ts").matchAll(/follows: (\d+)/g)].map((m) => Number(m[1])), [3, 25, 100]);
});

test("Settings opens on the emails' own link", () => {
  assert.match(read("src/pages/SettingsPage.tsx"), /follows: "notifications"/);
  assert.match(read("src/components/FollowsCard.tsx"), /id="follows"/);
  assert.match(read("../backend/app/email_kit.py"), /MANAGE_FOLLOWS = "\/settings#follows"/);
});
