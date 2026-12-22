// 12.2.1–12.2.4: allowlist matches the manifest; events are checked; the comment rehearsal holds.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { pilot, allowedBuild } = require('../src/allowlist');
const { buildInfo, readReport } = require('../src/review');
const { rehearse } = require('./rehearsal.cjs');

test('the manifest filter repeats the allowlist and is not widened', () => {
  const manifest = fs.readFileSync(path.join(__dirname, '..', 'manifest.yml'), 'utf8');
  const { min, max } = pilot.builds;
  assert.ok(min < 10 && max < 10, 'the manifest character class only holds single digits');
  assert.ok(manifest.includes('/' + pilot.repository.replace(/\./g, '[.]') + '/pipelines/results/[' + min + '-' + max + '](/|$)'));
  assert.ok(manifest.includes("event.repository.uuid == '" + pilot.repositoryUuid + "'"));
  assert.ok(manifest.includes("event.push.ref == '" + pilot.pushBranch + "'"));
  const index = fs.readFileSync(path.join(__dirname, '..', 'src', 'index.js'), 'utf8');
  assert.doesNotMatch(index, /< 5|> 9|'pilot\/currency-contract'/, 'no pilot values left inside the handler');
  assert.deepEqual([4, 5, 9, 10, 7.5].map(b => allowedBuild(b)), [false, true, true, false, false]);
});

test('events outside the repository or build allowlist are dropped', () => {
  const event = (build, uuid = pilot.repositoryUuid, hash = 'a'.repeat(40), state = 'FAILED') => ({
    repository: { uuid }, workspace: { uuid: '{w}' }, buildStatus: { state, commit: { hash },
      url: 'https://bitbucket.org/' + pilot.repository + '/pipelines/results/' + build } });
  assert.equal(buildInfo(event(6)).build, 6);
  for (const dropped of [event(4), event(10), event(6, '{other}'), event(6, undefined, 'xyz'),
    event(6, undefined, undefined, 'INPROGRESS')]) assert.equal(buildInfo(dropped), undefined);
  const lookalike = event(6);
  lookalike.buildStatus.url = 'https://bitbucket.org/archguard-ai-pilotX/archguard-ai/pipelines/results/6';
  assert.equal(buildInfo(lookalike), undefined);
});

test('a report must pin both commits', () => {
  const good = { title: 'ArchGuard AI · PR #3', result: 'FAILED', details: 'AG87 ' + '1'.repeat(40) + ' ' + 'a'.repeat(40) + '\nx' };
  assert.equal(readReport(good).pr, 3);
  for (const bad of [null, { ...good, result: 'UNKNOWN' }, { ...good, details: 'x' }, { ...good, title: 'PR #3' },
    { ...good, details: 'AG87 HEAD HEAD' }]) assert.equal(readReport(bad), null);
});

test('rehearsal: duplicates add nothing, old commits do not overwrite, nothing is sent', async () => {
  const result = await rehearse();
  const reasons = result.steps.map(s => s.action + ':' + s.reason);
  assert.deepEqual(reasons, ['create:failed', 'skip:duplicate', 'update:failed', 'skip:out-of-order',
    'skip:stale-head', 'skip:stale-base', 'update:resolved', 'skip:filtered', 'skip:filtered', 'skip:closed',
    'create:review', 'create:failed', 'update:report-invalid']);
  assert.equal(result.sent, 0);
  assert.equal(result.comments, 3, 'one comment per PR');
  assert.deepEqual([result.requests.POST, result.requests.PUT], [3, 3]);
  assert.equal(result.finalText[12], '**🟢 Resolved**');
  assert.equal(result.finalText[13], '**⚠️ Check pipeline changed**');
  assert.equal(result.finalText[14], '**⚪ Result not verified**');
  for (const step of result.steps.filter(s => s.action === 'skip')) {
    assert.ok(!step.requests.some(r => /^(POST|PUT)/.test(r)), step.note + ' wrote something');
  }
});
