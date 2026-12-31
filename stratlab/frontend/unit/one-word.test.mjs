// One word for a run (31 Dec 2026, lane T): the button says "Run test", so no screen calls it an experiment. The code's own names
// (types, addresses, fields), the words the search box listens for and the legal pages keep theirs.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readdirSync, readFileSync, statSync } from "node:fs";
import { runLabel } from "../src/lib/runView.ts";

const root = new URL("../src/", import.meta.url).pathname;
const files = (d) => readdirSync(d).flatMap((f) => (statSync(d + f).isDirectory() ? files(`${d}${f}/`) : /\.tsx?$/.test(f) ? [d + f] : []));

test("a run is a 'test' in every sentence, title and label", () => {
  const found = [];
  for (const f of files(root)) {
    if (/content\/legal\.ts$|lib\/nav\.ts$/.test(f)) continue;
    readFileSync(f, "utf8").replace(/\/\*[\s\S]*?\*\//g, "").split("\n").forEach((line, i) => {
      if (/^\s*(\/\/|import |export interface |(const|let) (last|experiments) = |\["experimentsQuota")|words: "/.test(line)) return;
      // a sentence: the word stands beside another plain word, with no code between them
      const said = line.replace(/\s\/\/ .*$/, "").match(/[a-z,.'] (?:[Ee]xperiments?)(?=[ .,"'<`?$]|$)|["`>](?:Experiments?)(?=[ "`<])|experiments? (?=(?:yet|page|and|to|in|of|on|that|which)\b)/);
      if (said && !/=> e|\/\^Experiment|\^\(Experiment/.test(line)) found.push(`${f.slice(root.length)}:${i + 1} ${line.trim().slice(0, 100)}`);
    });
  }
  assert.deepEqual(found, []);
});

test("a label kept before that is said the new way; a typed one is left alone", () => {
  assert.equal(runLabel("Experiment v3"), "Test 3");
  assert.equal(runLabel("Stop loss 2% → 3%"), "Stop loss 2% to 3%");
  assert.equal(runLabel("Experiment with gold"), "Experiment with gold");
});
