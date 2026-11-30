export function filterDetections(detections, threshold, trackId) {
  return detections.filter((d) => d.confidence >= threshold && (trackId === null || d.track_id === trackId));
}

export function visibleAt(detections, time) {
  const recent = detections.filter((d) => time >= d.time && time < d.time + 0.25);
  const latest = Math.max(...recent.map((d) => d.time));
  return recent.filter((d) => d.time === latest);
}

export function summarizeDetections(detections, duration) {
  const times = [...new Set(detections.map((d) => d.time))].sort((a, b) => a - b);
  const presence_intervals = [];
  for (const time of times) {
    const end = Math.round(Math.min(duration, time + 0.2) * 1000) / 1000;
    const previous = presence_intervals.at(-1);
    if (previous && time - previous[1] <= 0.1) previous[1] = end;
    else presence_intervals.push([time, end]);
  }
  return {
    unique_track_count: new Set(detections.map((d) => d.track_id).filter((id) => id !== null)).size,
    max_n: Math.max(0, ...times.map((time) => detections.filter((d) => d.time === time).length)),
    presence_intervals,
  };
}

export function skipTarget(detections, time, duration) {
  if (visibleAt(detections, time).length) return null;
  const next = detections.map((d) => d.time).filter((t) => t >= time).sort((a, b) => a - b)[0];
  if (next === undefined || next >= duration || next - time < 3) return null;
  return Math.max(time, next - 0.5);
}

export function formatElapsed(seconds) {
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
}
