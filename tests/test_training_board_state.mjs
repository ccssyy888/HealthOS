import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';

const source = await readFile(new URL('../desktop/training-board/lib/state.js', import.meta.url), 'utf8');
const { initialState, updateState } = await import(`data:text/javascript;base64,${Buffer.from(source).toString('base64')}`);
const snapshot = { schema_version: 1, ok: true, calendar: Array(7).fill({}), groups: [], read_at: 'fixture' };
const ready = updateState({ output: JSON.stringify(snapshot) }, initialState);
assert.deepEqual(ready.summary, snapshot);
assert.equal(ready.warning, null);
for (const event of [
  { error: new Error('temporary command error') },
  { output: '{"ok":' },
  { output: JSON.stringify({ schema_version: 1, ok: false, error: '文件暂不可读' }) },
  { output: JSON.stringify({ schema_version: 1, ok: true, calendar: [], groups: [] }) },
]) {
  const failed = updateState(event, ready);
  assert.equal(failed.summary, ready.summary, 'Failed refresh must preserve the successful snapshot');
  assert.ok(failed.warning);
}
const failedOnLoad = updateState({ error: new Error('unavailable') }, initialState);
assert.equal(failedOnLoad.summary, null);
assert.ok(failedOnLoad.warning);
const recovered = updateState({ output: JSON.stringify(snapshot) }, failedOnLoad);
assert.deepEqual(recovered.summary, snapshot);
assert.equal(recovered.warning, null);
console.log('Desktop board state: success, preserved snapshot, initial failure, and recovery passed.');
