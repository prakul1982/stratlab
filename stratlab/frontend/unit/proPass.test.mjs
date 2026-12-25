/* A private Pro link: ?pass=CODE is kept until sign-in, taken out of the address, and answered in plain words (lib/share.ts). */
import test from "node:test";
import assert from "node:assert/strict";

const store = new Map();
globalThis.localStorage = { getItem: (k) => store.get(k) ?? null, setItem: (k, v) => store.set(k, v), removeItem: (k) => store.delete(k) };
const at = (href) => {
  globalThis.location = Object.assign(new URL(href), {});
  globalThis.history = { state: null, replaceState: (_s, _t, to) => { globalThis.shown = to; } };
};
at("https://stratlab.studio/");
const { capturePass, keptPass, dropPass, passLine } = await import("../src/lib/share.ts");
const { welcomed } = await import("../src/lib/passWelcome.ts");

test("the code is kept until it is dropped, and leaves the address", () => {
  at("https://stratlab.studio/research/themes?q=defence&pass=acme-0123456789abcdef");
  capturePass();
  assert.equal(globalThis.shown, "/research/themes?q=defence");
  assert.equal(keptPass(), "acme-0123456789abcdef");
  assert.equal(keptPass(), "acme-0123456789abcdef");
  dropPass();
  assert.equal(keptPass(), null);
});

test("something that is no code is not kept", () => {
  at("https://stratlab.studio/?pass=<script>");
  capturePass();
  assert.equal(keptPass(), null);
});

test("each answer has its words", () => {
  assert.equal(passLine({ status: "paying" }), "This account already has Pro.");
  for (const status of ["full", "ended", "bad_code"]) assert.match(passLine({ status }), /Pro link/);
});

test("only an answer that switched Pro on gets the big welcome", () => {
  assert.deepEqual(welcomed({ status: "given", until: "x", label: "Acme team" }), { label: "Acme team", until: "x" });
  assert.deepEqual(welcomed({ status: "already", until: "x" }), { label: "", until: "x" });
  for (const status of ["given", "paying", "full", "ended", "bad_code"]) assert.equal(welcomed({ status }), null);
});
