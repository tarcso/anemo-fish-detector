import { test } from "node:test";
import { strict as assert } from "node:assert";
import { filterDetections, formatElapsed, summarizeDetections, visibleAt, skipTarget } from "../lib/analysis.mjs";

const detections = [
  { time: 0, confidence: 0.9, track_id: 1, box: [0.1, 0.1, 0.4, 0.4] },
  { time: 0, confidence: 0.8, track_id: 2, box: [0.5, 0.5, 0.8, 0.8] },
  { time: 0.2, confidence: 0.9, track_id: 1, box: [0.1, 0.1, 0.4, 0.4] },
  { time: 5, confidence: 0.7, track_id: 3, box: [0.1, 0.1, 0.4, 0.4] },
  { time: 6, confidence: 0.2, track_id: 4, box: [0.1, 0.1, 0.4, 0.4] },
];

test("confidence and track selection update synchronized boxes and counts", () => {
  const confident = filterDetections(detections, 0.5, null);
  assert.equal(visibleAt(confident, 0.1).length, 2);
  assert.equal(visibleAt(confident, 0.21).filter((d) => d.track_id === 1).length, 1);
  assert.equal(visibleAt(confident, 0.21).find((d) => d.track_id === 1)?.time, 0.2);
  assert.equal(visibleAt(confident, 2).length, 0);
  assert.deepEqual(summarizeDetections(confident, 8), {
    unique_track_count: 3, max_n: 2, presence_intervals: [[0, 0.4], [5, 5.2]],
  });
  const selected = filterDetections(detections, 0.5, 1);
  assert.equal(visibleAt(selected, 0.1).length, 1);
  assert.equal(summarizeDetections(selected, 8).unique_track_count, 1);
});

test("skip appears only for a three-second fish-free stretch with later activity", () => {
  const confident = filterDetections(detections, 0.5, null);
  assert.equal(skipTarget(confident, 0, 8), null);
  assert.equal(skipTarget(confident, 0.1, 8), null);
  assert.equal(skipTarget(confident.filter((d) => d.time !== 0.2), 0.1, 8), null);
  assert.equal(skipTarget(confident, 1, 8), 4.5);
  assert.equal(skipTarget(confident, 3, 8), null);
  assert.equal(skipTarget(confident, 5.5, 8), null);
  assert.equal(skipTarget([], 0, 8), null);
});

test("analysis wait time displays elapsed minutes and seconds", () => {
  assert.equal(formatElapsed(0), "0:00");
  assert.equal(formatElapsed(61), "1:01");
  assert.equal(formatElapsed(600), "10:00");
});
