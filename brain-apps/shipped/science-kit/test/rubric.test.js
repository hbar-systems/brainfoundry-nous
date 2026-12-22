// Tests for rubric.js (2026-10-25). Run: node test/rubric.test.js
"use strict";
const assert = require("assert");
const Rubric = require("../rubric.js");

const full = {
  hypothesis: "If the VQC embedding carries structure, test MAE falls below the linear baseline; above it refutes the claim.",
  prediction: "VQC test MAE < 0.634 eV by 2026-06-01.",
  method: "QM9 subset 5000, 40 epochs, Adam 1e-3, seeds 0,1,2; swap only the embedding layer.",
  result: "0.717 +/- 0.024 eV, worse than the baseline.",
  critique: "Single scale (5000 molecules); the bottleneck confound dominates.",
};

let n = 0;
function t(name, fn) { fn(); n++; console.log("ok - " + name); }

t("precheck: full entry has nothing missing", () => {
  assert.deepStrictEqual(Rubric.precheck(full), []);
});
t("precheck: empty fields are missing", () => {
  const m = Rubric.precheck({ hypothesis: "x" });
  assert.deepStrictEqual(m.map((x) => x.key), ["prediction", "method", "result", "critique"]);
});
t("parse: all pass -> ready", () => {
  const raw = JSON.stringify({
    hypothesis: { pass: true, note: "refutation named" }, prediction: { pass: true, note: "number and date" },
    method: { pass: true, note: "seeds named" }, result: { pass: true, note: "measured" }, critique: { pass: true, note: "confound named" },
  });
  const r = Rubric.parse(raw, full);
  assert.strictEqual(r.ok, true); assert.strictEqual(r.ready, true); assert.deepStrictEqual(r.missing, []);
  assert.strictEqual(r.checks.length, 5);
});
t("parse: one fail -> not ready, lists what is missing", () => {
  const raw = "```json\n" + JSON.stringify({
    hypothesis: { pass: true, note: "" }, prediction: { pass: false, note: "no deadline" },
    method: { pass: true }, result: { pass: true }, critique: { pass: true },
  }) + "\n```";
  const r = Rubric.parse(raw, full);
  assert.strictEqual(r.ready, false);
  assert.deepStrictEqual(r.missing.map((x) => x.key), ["prediction"]);
  assert.strictEqual(r.missing[0].note, "no deadline");
});
t("parse: 'not run yet' result passes even if the model failed it", () => {
  const fields = Object.assign({}, full, { result: "not run yet" });
  const raw = JSON.stringify({ hypothesis: { pass: true }, prediction: { pass: true }, method: { pass: true }, result: { pass: false, note: "no numbers" }, critique: { pass: true } });
  const r = Rubric.parse(raw, fields);
  assert.strictEqual(r.ready, true);
});
t("parse: an empty field never passes, whatever the model says", () => {
  const fields = Object.assign({}, full, { critique: "" });
  const raw = JSON.stringify({ hypothesis: { pass: true }, prediction: { pass: true }, method: { pass: true }, result: { pass: true }, critique: { pass: true, note: "fine" } });
  const r = Rubric.parse(raw, fields);
  assert.strictEqual(r.ready, false);
  assert.deepStrictEqual(r.missing.map((x) => x.key), ["critique"]);
  assert.strictEqual(r.missing[0].note, "the field is empty");
});
t("parse: prose with an embedded object, string booleans", () => {
  const raw = 'Here you go: {"hypothesis":"pass","prediction":"true","method":"yes","result":"pass","critique":"false"} done.';
  const r = Rubric.parse(raw, full);
  assert.strictEqual(r.ok, true); assert.strictEqual(r.ready, false);
  assert.deepStrictEqual(r.missing.map((x) => x.key), ["critique"]);
});
t("parse: garbage -> ok false, not ready", () => {
  const r = Rubric.parse("I cannot judge this.", full);
  assert.strictEqual(r.ok, false); assert.strictEqual(r.ready, false); assert.strictEqual(r.error, "unparseable");
});
t("slugify", () => {
  assert.strictEqual(Rubric.slugify("VQC Embedding vs Classical: a Confound-Controlled Negative"), "vqc-embedding-vs-classical-a-confound-controlled-negative");
  assert.strictEqual(Rubric.slugify(""), "experiment");
  assert.ok(Rubric.slugify("x".repeat(100)).length <= 60);
});
t("prompt names all five criteria", () => {
  for (const c of Rubric.CRITERIA) assert.ok(Rubric.RUBRIC_PROMPT.includes(c.key + ": " + c.label));
});
console.log("1.." + n);
