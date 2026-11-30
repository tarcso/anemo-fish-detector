export function validateVideo(file, duration) {
  if (!['video/mp4', 'video/quicktime', 'video/webm'].includes(file.type)) return 'Unsupported format. Choose MP4, MOV, or WebM.';
  if (file.size <= 0 || file.size > 250 * 1024 * 1024) return 'File size must be between 1 byte and 250 MiB.';
  if (!Number.isFinite(duration) || duration <= 0 || duration > 70) return 'Video duration must be at most 70 seconds.';
  return null;
}
