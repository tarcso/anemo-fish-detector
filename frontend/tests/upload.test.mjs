import { test } from 'node:test';
import { strict as assert } from 'node:assert';
import { readFileSync } from 'node:fs';
import { validateVideo } from '../lib/upload.mjs';

test('rejects unsupported, oversized and long videos', () => {
  assert.match(validateVideo({type: 'image/png', size: 1}, 1), /format/i);
  assert.match(validateVideo({type: 'video/mp4', size: 250 * 1024 * 1024 + 1}, 1), /size/i);
  assert.match(validateVideo({type: 'video/mp4', size: 1}, 70.01), /70 seconds/);
  assert.equal(validateVideo({type: 'video/mp4', size: 1}, 60), null);
  assert.equal(validateVideo({type: 'video/mp4', size: 1}, 60.04), null);
  assert.equal(validateVideo({type: 'video/mp4', size: 1}, 70), null);
});

test('upload instructions match the 70-second limit', () => {
  const component = readFileSync(new URL('../components/video-upload.tsx', import.meta.url), 'utf8');
  assert.match(component, /up to 70 seconds and 250 MiB/);
});
