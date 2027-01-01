// Release 266 (the owner, 1 Jan: "I don't know why I'm seeing 6 issues"): Needs your attention holds what the owner can do
import { test } from "node:test";
import assert from "node:assert/strict";
import { register } from "node:module";
register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));
const { triage } = await import("../src/pages/admin/attention.ts");
const issue = (id, more = {}) => ({ id, name: id, problem: "3 decks: A (IN)", since: null, to: "/admin/decks", tries: 0, of: 3, next: null, action: "Looked at again at night.", mailed: null, held: false, ...more });
const zai = (up) => [{ name: "zai", label: "Z.ai", configured: true, answering: false, last_error: "glm isn't free for this key (429: Insufficient balance)", result: "failed" },
  { name: "groq", label: "Groq", configured: true, answering: up, last_error: up ? "" : "rejected its key (401)", result: up ? "working" : "failed" }];
const ov = (server) => ({ server: { kite_ready: true, feed_connected: true, feed_started: true, auto_login: { status: "ok", message: "Logged in", at: null }, auto_login_configured: true, ai: zai(true), recent_errors: [], sources: [], billing_enabled: true, calendar: null,
  autofix: { trying: [], escalated: [], history: [] }, ...server }, stats: {} });
const texts = (xs) => xs.map((x) => x.text).join("\n");

test("what the engine or the next update settles is listed apart, and never said to be the owner's", () => {
  const t = triage(ov({ autofix: { trying: [], escalated: [issue("Decks being put right", { ours: true }), issue("A key")], history: [] } }), null, []);
  assert.match(texts(t.auto), /Decks being put right: 3 decks: A \(IN\)\. Looked at again at night\./);
  assert.doesNotMatch(texts(t.owner), /Decks being put right/);
  assert.match(texts(t.owner), /A key: .*Only you can fix this/);
  assert.doesNotMatch(texts(t.auto), /Only you/);
});

test("a provider that wants money for its model is the owner's only when no other answers", () => {
  assert.match(texts(triage(ov({}), null, []).auto), /Z\.ai/);
  assert.doesNotMatch(texts(triage(ov({}), null, []).owner), /Z\.ai/);
  assert.match(texts(triage(ov({ ai: zai(false) }), null, []).owner), /Z\.ai/);
});

test("a changed rate to take up is the owner's; a circular to read into the code isn't", () => {
  const t = triage(ov({ rules_watch: { failing: [], pending: ["Small savings rates"], noted: ["NSE circulars"] } }), null, []);
  assert.match(texts(t.owner), /Small savings rates/);
  assert.match(texts(t.auto), /NSE circulars/);
  assert.doesNotMatch(texts(t.owner), /NSE circulars/);
});
