import { test } from 'node:test';
import { strict as assert } from 'node:assert';
import { validateVideo } from '../lib/upload.mjs';

test('rejects unsupported, oversized and long videos', () => {
  assert.match(validateVideo({type: 'image/png', size: 1}, 1), /format/i);
  assert.match(validateVideo({type: 'video/mp4', size: 250 * 1024 * 1024 + 1}, 1), /size/i);
  assert.match(validateVideo({type: 'video/mp4', size: 1}, 61), /60/);
  assert.equal(validateVideo({type: 'video/mp4', size: 1}, 60), null);
});
