import { readFileSync } from "node:fs";
import { test } from "node:test";
import { strict as assert } from "node:assert";
import ts from "typescript";

const source = ts.createSourceFile(
  "video-library.tsx",
  readFileSync(new URL("../components/video-library.tsx", import.meta.url), "utf8"),
  ts.ScriptTarget.Latest,
  true,
  ts.ScriptKind.TSX,
);

function elements(tag, text) {
  const found = [];
  function visit(node) {
    if (ts.isJsxElement(node) && node.openingElement.tagName.getText(source) === tag && node.getText(source).includes(text)) found.push(node);
    ts.forEachChild(node, visit);
  }
  visit(source);
  return found;
}

function nearestDiv(node) {
  for (let parent = node.parent; parent; parent = parent.parent) {
    if (ts.isJsxElement(parent) && parent.openingElement.tagName.getText(source) === "div") return parent;
  }
  return null;
}

test("Skip to Action sits next to the fish track selector", () => {
  const [trackSelector] = elements("label", "Fish track");
  const [skipButton] = elements("button", "Skip to Action");
  assert.ok(trackSelector && skipButton);
  assert.ok(nearestDiv(skipButton) === nearestDiv(trackSelector), "button and selector should share the controls row");
});

test("each video row has an accessible open/close control instead of a Play button", () => {
  const [toggle] = elements("button", "Close video");
  assert.ok(toggle, "missing open/close control");
  assert.match(toggle.getText(source), /Open video/);
  assert.match(toggle.openingElement.getText(source), /aria-expanded=/);
  assert.match(toggle.openingElement.getText(source), /toggleVideo\(video\.id\)/);
});

test("closing or switching a video pauses playback immediately", () => {
  const component = source.getText(source);
  const toggle = component.slice(component.indexOf("async function toggleVideo"), component.indexOf("async function analyze"));
  assert.match(toggle, /if \(!user \|\| deletingId\) return;\s*videoRef\.current\?\.pause\(\);\s*if \(playing\?\.id === id\)/);
});

test("library rows show saved analysis status before opening a video", () => {
  const [badge] = elements("span", "Not analyzed");
  const [toggle] = elements("button", "Open video");
  assert.ok(badge && toggle);
  assert.match(badge.getText(source), /analyses\[video\.id\] \|\| video\.has_analysis \? "Analyzed" : "Not analyzed"/);
  assert.ok(badge.pos < toggle.pos, "status must be visible in the collapsed row");
});

test("only the running analysis shows an estimated wait and ticking elapsed time", () => {
  const component = source.getText(source);
  assert.match(component, /setAnalyzing\(id\);\s*setAnalysisStartedAt\(Date\.now\(\)\);\s*setElapsedSeconds\(0\)/);
  assert.match(component, /if \(!analyzing\) return;[\s\S]*?window\.setInterval\([\s\S]*?window\.clearInterval\(timer\)/);
  const [estimate] = elements("p", "Estimated wait");
  assert.ok(estimate, "missing estimated wait while analyzing");
  assert.match(estimate.getText(source), /Estimated wait: up to about 10 minutes/);
  assert.match(estimate.getText(source), /formatElapsed\(elapsedSeconds\)/);
  assert.match(component, /analyzing === video\.id && <p aria-live="off"/);
});

test("a video can be deleted with its detections only after confirmation", () => {
  const [button] = elements("button", "Delete video");
  assert.ok(button, "missing delete control");
  assert.match(button.openingElement.getText(source), /disabled=\{analyzing !== null \|\| deletingId !== null\}/);
  assert.match(button.openingElement.getText(source), /removeVideo\(video\)/);
  const component = source.getText(source);
  assert.match(component, /window\.confirm\(`Delete \$\{video\.filename\} and its detections\? This cannot be undone in the app\.`\)/);
  assert.match(component, /await deleteVideo\(api, await user\.getIdToken\(\), video\.id\)/);
  assert.match(component, /deletedIds\.current\.add\(video\.id\)/);
  assert.match(component, /videoRef\.current\?\.pause\(\)/);
});

test("other actions are disabled while deletion is pending", () => {
  const [open] = elements("button", "Open video");
  const [analyze] = elements("button", "Analyze");
  assert.ok(open && analyze);
  assert.match(open.openingElement.getText(source), /disabled=\{deletingId !== null\}/);
  assert.match(analyze.openingElement.getText(source), /disabled=\{analyzing !== null \|\| deletingId !== null \|\| video\.analysis_status === "running"\}/);
});
