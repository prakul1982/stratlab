// Lane social104 (owner, 2 Dec: "its posting on my personal ac from which i made the page not on the stratlab page … dont post from my ac"):
// Admin → Social's LinkedIn card is the StratLab Company Page's: the setup steps until its own app's keys are set, "pick the page" when the
// sign-in administers several, the old personal sign-in shown as not used for posting, the next post with its image.
// Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { register } from "node:module";
import { readFileSync } from "node:fs";

register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));
const { netState, pageSteps, RESULT, DAY_SHORT } = await import("../src/pages/admin/socialState.ts");
const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");

const CB = "https://stratlab-production-ca25.up.railway.app/admin/social/linkedin-page/callback";
const li = (over = {}) => ({ key: "linkedin", name: "LinkedIn", configured: true, connected: false, enabled: false, expires_at: null, days_left: null,
  problem: null, failed: null, vars: ["LINKEDIN_PAGE_CLIENT_ID", "LINKEDIN_PAGE_CLIENT_SECRET"], callback: CB, scopes: "w_organization_social rw_organization_admin",
  account: null, connected_at: null, renews: false, next: null, next_note: null, days: [0, 2, 4], schedule: "9:40 AM India time, Monday, Wednesday and Friday",
  signed_in: false, page: null, pages: [], legacy: null, ...over });

test("until the page's own LinkedIn app is set up, the card says posts go only as the Company Page and lists the owner's steps", () => {
  const s = netState(li({ configured: false }));
  assert.equal(s.word, "Not set up");
  assert.match(s.detail, /only as the StratLab Company Page/);
  assert.match(s.detail, /LINKEDIN_PAGE_CLIENT_ID and LINKEDIN_PAGE_CLIENT_SECRET/);
  const steps = pageSteps(CB, ["LINKEDIN_PAGE_CLIENT_ID", "LINKEDIN_PAGE_CLIENT_SECRET"]);
  assert.match(steps[0], /Create app: a NEW app, with the StratLab Company Page/);
  assert.match(steps[1], /Products → Community Management API → Request access/);
  assert.match(steps[1], /only product on this app/);
  assert.ok(steps[2].endsWith(CB) && /Auth → Authorized redirect URLs/.test(steps[2]));
  assert.match(steps[3], /Railway .*LINKEDIN_PAGE_CLIENT_ID.*LINKEDIN_PAGE_CLIENT_SECRET/);
});

test("signed in with several pages: pick the page, nothing posts until then; connected: posting as the Company Page, never a person", () => {
  const pick = netState(li({ signed_in: true, pages: [{ id: "1", name: "Old Shop" }, { id: "2", name: "StratLab" }] }));
  assert.equal(pick.word, "Pick the page");
  assert.match(pick.detail, /Nothing posts until one is picked/);
  const off = netState(li());
  assert.match(off.detail, /never posts as your own profile/);
  const on = netState(li({ signed_in: true, connected: true, enabled: true, page: { id: "2", name: "StratLab" }, account: "StratLab", days_left: 50,
    expires_at: "2027-01-20T04:00:00+00:00", connected_at: "2026-12-02T04:00:00+00:00" }));
  assert.equal(on.word, "Posting");
  assert.match(on.detail, /^Posting as the Company Page StratLab/);
  assert.match(RESULT.pick_page, /pick the StratLab page/);
  assert.match(RESULT.no_page, /isn't an administrator of any Company Page/);
  assert.deepEqual(DAY_SHORT, ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]);
});

test("the card shows the old personal sign-in as not used, the page picker, the days and the next post's image", () => {
  const page = read("src/pages/admin/SocialSection.tsx");
  assert.match(page, /Old personal sign-in — not used for posting/);
  assert.match(page, /\/admin\/social\/linkedin\/legacy\/disconnect/);
  assert.match(page, /\/admin\/social\/linkedin\/page/);
  assert.match(page, /className="adm-post-img" src=\{n\.next!\.image\}/);
  assert.match(page, /body: \{ days \}/);
  assert.doesNotMatch(page + read("src/pages/admin/socialState.ts"), /urn:li:person|access_token|refresh_token|localStorage/);
});
