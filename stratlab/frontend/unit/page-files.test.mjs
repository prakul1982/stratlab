// S3 (Release 225): one list of which file holds each page and which page an address opens (src/lib/pageFiles.ts). The app draws from it and the
// entry point asks for the first page's file with it, so the two can't differ: the screener's address used to bring the whole Research page.
// Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { MOVED, PAGE_AT, pageFile } from "../src/lib/pageFiles.ts";

const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");
const main = read("src/main.tsx");
const pages = new Map([...main.matchAll(/^const (\w+) = page\(FILES\.(\w+), "\w+"\);/gm)].map((m) => [m[1], m[2]]));
const routes = [...main.matchAll(/<Route path="([^"]+)" element=\{(.*?)\} \/>/g)].map((m) => [m[1], m[2]]);

test("every route's address gives the file of the page the app draws there, and no other", () => {
  assert.ok(routes.length > 95 && pages.size > 70, `${routes.length} routes, ${pages.size} pages`);
  let checked = 0;
  for (const [path, el] of routes) {
    if (path === "*") continue;
    const to = /<Redirect to="([^"]+)"/.exec(el)?.[1] ?? (/TourRoute/.test(el) ? "/" : null);
    if (to) { assert.equal(MOVED[path], to, path); assert.ok(pageFile(path), path); continue; }
    const page = [...el.matchAll(/<(\w+) \/>/g)].map((m) => pages.get(m[1])).find(Boolean);
    assert.ok(page, `${path}: ${el}`);
    const address = path.replace(":region/:symbol", "IN/TCS").replace(/:\w+/g, "x1").replace("/*", "/system");
    assert.equal(pageFile(address), page, address);
    assert.equal(pageFile(`${address}/`.replace("//", "/")), page, "with a slash at its end");
    checked++;
  }
  assert.equal(checked, PAGE_AT.length, "no address in the list that isn't a route");
});

test("the pages under /research that aren't Research's file don't bring it", () => {
  assert.equal(pageFile("/research/screens"), "screens");
  assert.equal(pageFile("/research/search"), "docSearchPage");
  assert.equal(pageFile("/research/corporate-actions"), "corpActionsPage");
  assert.equal(pageFile("/research/earnings-calls"), "earningsCallsPage");
  assert.equal(pageFile("/research/compare/deck"), "compareDeck");
  assert.equal(pageFile("/research/US/MSFT"), "research");
  assert.equal(pageFile("/admin"), "adminPage");
  assert.equal(pageFile("/home"), "mineHome");
  assert.equal(pageFile("/no/such/page/here"), null);
});

test("the entry point asks for it beside the app, for a signed-in visit only, and no other list is kept", () => {
  assert.match(read("src/entry.tsx"), /if \(account\) import\("\.\/lib\/pageFiles"\)\.then\(\(m\) => m\.warmPage\(path\)\)/);
  assert.doesNotMatch(main, /firstPage|warmFirstPage|import\("\.\/pages\/(?!Gate")/);
});
