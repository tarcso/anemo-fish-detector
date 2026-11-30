import type { Detection } from "./library.mjs";

export function filterDetections(detections: Detection[], threshold: number, trackId: number | null): Detection[];
export function visibleAt(detections: Detection[], time: number): Detection[];
export function summarizeDetections(detections: Detection[], duration: number): {
  unique_track_count: number;
  max_n: number;
  presence_intervals: [number, number][];
};
export function skipTarget(detections: Detection[], time: number, duration: number): number | null;
export function formatElapsed(seconds: number): string;
