/* rubric.js — the five-field standard as code. Created 2026-10-25 (v0.3.0).
   Pure functions, no DOM, no bridge: loaded by index.html as a plain script and by
   test/rubric.test.js under node. The brain judges (llm.complete with RUBRIC_PROMPT);
   this file says what to ask, pre-checks what needs no judgment, and parses the answer. */
(function (root, factory) {
  if (typeof module === "object" && module.exports) module.exports = factory();
  else root.Rubric = factory();
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  // One line per criterion. key = the field; test = what "ready" means for it.
  var CRITERIA = [
    { key: "hypothesis", label: "Hypothesis is falsifiable", test: "names what observation would refute it" },
    { key: "prediction", label: "Prediction is quantitative, or binary with a deadline", test: "a number with a threshold, or a yes/no outcome, and a date by which it is judged" },
    { key: "method",     label: "Method is reproducible", test: "steps in order; inputs, data, seeds or parameters named so another person could run it" },
    { key: "result",     label: "Result is stated as measured", test: "what was observed, with the numbers, or the literal words 'not run yet'" },
    { key: "critique",   label: "Critique names at least one weakness", test: "one concrete way the method or the prediction could be wrong" },
  ];

  var RUBRIC_PROMPT =
    "You are this person's brain, acting as the referee of the five-field standard (hypothesis, prediction, method, result, critique). " +
    "Judge the experiment below against exactly these five criteria. Be strict and literal; do not reward intent.\n\n" +
    CRITERIA.map(function (c, i) { return (i + 1) + ". " + c.key + ": " + c.label + " -- pass only if it " + c.test + "."; }).join("\n") + "\n\n" +
    "Rules:\n" +
    "- A hypothesis passes only if the text says, or makes obvious, what result would refute it.\n" +
    "- A prediction passes only if it has a number with a threshold, or a binary outcome, AND a deadline (a date, or 'by the end of the run').\n" +
    "- A method passes only if someone else could repeat it: ordered steps and named inputs (data, seeds, parameters, hardware).\n" +
    "- A result passes if it reports what was measured, or is exactly 'not run yet'. A wish, a plan, or 'it worked' fails.\n" +
    "- A critique passes only if it names at least one specific weakness.\n" +
    "- Do not invent content. Judge only what is written.\n\n" +
    "OUTPUT: strict JSON, no prose, no code fences. Exactly:\n" +
    '{ "hypothesis": {"pass": true|false, "note": string}, "prediction": {...}, "method": {...}, "result": {...}, "critique": {...} }\n' +
    "note = one sentence: what is missing when pass is false, or what satisfied the criterion when true.";

  var NOT_RUN = /^\s*not run yet\.?\s*$/i;

  // Pre-check: the judgments that need no reasoner. Returns a list of {key,label,note} that
  // are missing for sure (empty field). The result field may be the literal "not run yet".
  function precheck(fields) {
    var missing = [];
    CRITERIA.forEach(function (c) {
      var v = String((fields && fields[c.key]) || "").trim();
      if (!v) missing.push({ key: c.key, label: c.label, note: "the field is empty" });
    });
    return missing;
  }

  function extractJson(raw) {
    if (!raw) return null;
    var s = String(raw).trim();
    var fence = s.match(/^```(?:json)?\s*([\s\S]*?)\s*```\s*$/i);
    if (fence) s = fence[1].trim();
    var i = s.indexOf("{"), j = s.lastIndexOf("}");
    if (i < 0 || j <= i) return null;
    try { var o = JSON.parse(s.slice(i, j + 1)); return (o && typeof o === "object") ? o : null; }
    catch (e) { return null; }
  }

  function truthy(v) {
    if (v === true) return true;
    if (typeof v === "string") return /^(true|yes|pass|passed)$/i.test(v.trim());
    return false;
  }

  // parse(raw, fields) -> { ok, ready, checks: [{key,label,pass,note}], missing: [{key,label,note}], error? }
  // raw = the brain's text. fields = the five fields as sent (so "not run yet" always passes result,
  // whatever the model said, and an empty field never passes).
  function parse(raw, fields) {
    var obj = extractJson(raw);
    if (!obj) return { ok: false, ready: false, checks: [], missing: [], error: "unparseable" };
    var checks = [], missing = [];
    CRITERIA.forEach(function (c) {
      var r = obj[c.key];
      var pass = false, note = "";
      if (r && typeof r === "object") { pass = truthy(r.pass); note = String(r.note || "").trim(); }
      else if (typeof r === "boolean" || typeof r === "string") { pass = truthy(r); }
      var v = String((fields && fields[c.key]) || "").trim();
      if (!v) { pass = false; note = "the field is empty"; }
      else if (c.key === "result" && NOT_RUN.test(v)) { pass = true; note = "not run yet (open experiment)"; }
      if (!pass && !note) note = "does not meet the criterion";
      checks.push({ key: c.key, label: c.label, pass: pass, note: note });
      if (!pass) missing.push({ key: c.key, label: c.label, note: note });
    });
    return { ok: true, ready: missing.length === 0, checks: checks, missing: missing };
  }

  // slugify("VQC embedding vs classical: a negative") -> "vqc-embedding-vs-classical-a-negative"
  function slugify(title) {
    var s = String(title || "").toLowerCase()
      .replace(/[‘’'"]/g, "")
      .replace(/[^a-z0-9]+/g, "-")
      .replace(/^-+|-+$/g, "");
    if (s.length > 60) s = s.slice(0, 60).replace(/-+$/g, "");
    return s || "experiment";
  }

  return { CRITERIA: CRITERIA, RUBRIC_PROMPT: RUBRIC_PROMPT, precheck: precheck, parse: parse, slugify: slugify };
});
