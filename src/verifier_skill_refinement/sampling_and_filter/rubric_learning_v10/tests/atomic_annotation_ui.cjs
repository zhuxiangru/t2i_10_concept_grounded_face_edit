/* Execute the generated page with DOM/storage stand-ins. Covers Q rendering,
 * state transitions and progress validation; does not assert browser layout. */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const html = fs.readFileSync(process.argv[2], "utf8");
const code = html.match(/<script>([\s\S]*?)<\/script>/)[1];
class Element {
  constructor() {
    this.options = []; this.value = ""; this.innerHTML = ""; this.textContent = "";
    this.listeners = {}; this.dataset = {};
    this.classList = {toggle() {}, contains() {return false;}};
  }
  addEventListener(name, fn) {this.listeners[name] = fn;}
  querySelectorAll() {return [];}
}
const elements = new Map();
const get = id => {
  if (!elements.has(id)) elements.set(id, new Element());
  return elements.get(id);
};
const storage = new Map();
const context = vm.createContext({
  document: {getElementById: get, querySelectorAll() {return [];}, createElement() {return new Element();}},
  localStorage: {getItem: key => storage.get(key), setItem: (key, value) => storage.set(key, value)},
  location: {protocol: "http:"}, window: {addEventListener() {}}, URL, Blob,
});
vm.runInContext(code, context);
const evaluate = source => vm.runInContext(source, context);
assert.match(get("questionList").innerHTML, /Smile naturally\?/);
assert.match(get("questionList").innerHTML, /&lt;\/script&gt;/);
assert.match(get("questionList").innerHTML, /M · 需要改变/);
assert.match(get("questionList").innerHTML, /质量用途：E \/ P；硬门槛（correctness_hard_gate）：false/);
assert.match(get("questionList").innerHTML, /硬门槛（correctness_hard_gate）：true/);
assert.doesNotMatch(get("questionList").innerHTML, /用途：H/);
assert.doesNotMatch(get("questionList").innerHTML, /undefined/);

const change = get("questionList").listeners.change;
change({target: {tagName: "SELECT", value: "pass", dataset: {field: "status"},
  closest() {return {dataset: {questionId: "aq_01_smile"}};}}});
evaluate('setField("aq_01_smile", "reason", "The smile is visible"); toggleEvidence("aq_01_smile", "target", true)');
const exported = JSON.parse(evaluate("JSON.stringify(backup())"));
assert.equal(exported.schema_version, 3);
assert.equal(exported.records.length, 4);
const row = exported.records[0];
assert.equal(row.annotation_complete, true);
assert.equal(row.status, "pass");
assert.equal(row.score, null);
assert.deepEqual(row.hep_usage, {correctness_hard_gate: false, edit_visual_quality: true, preserve_quality: true});
assert.equal(exported.records[2].status, null); // The other candidate stays unlabelled.
assert.equal(row.expectation, undefined);
assert.equal(row.main_dp, undefined);
evaluate("validateRecords(parseRecords(JSON.stringify(backup())).records)");
assert.throws(() => evaluate('const changed = backup().records; changed[0].description = "Different"; validateRecords(changed)'));
assert.throws(() => evaluate('const changedMode = backup().records; changedMode[0].requirement_mode = "keep"; validateRecords(changedMode)'));
assert.throws(() => evaluate('const changedHep = JSON.parse(JSON.stringify(backup().records)); changedHep[0].hep_usage.correctness_hard_gate = true; validateRecords(changedHep)'));
assert.throws(() => evaluate('parseRecords(JSON.stringify({...backup(), schema_version: 2}))'));
assert.throws(() => evaluate('parseRecords(JSON.stringify({...backup(), dataset_signature: "another"}))'));
assert.equal(storage.size, 1);
console.log("Atomic annotation rendering, state and progress roundtrip passed");
