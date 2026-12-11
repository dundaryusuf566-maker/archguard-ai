const test = require('node:test');
const assert = require('node:assert/strict');
const { buildInfo, publishReview } = require('../src/review');

test('one PR comment survives duplicate, stale and corrected builds', async () => {
  const hash = 'a'.repeat(40);
  const job = buildInfo({
    repository: { uuid: '{repo}' }, workspace: { uuid: '{workspace}' },
    buildStatus: { state: 'FAILED', commit: { hash },
      url: 'https://bitbucket.org/archguard-ai-pilot/archguard-ai/pipelines/results/3' },
  });
  const storage = new Map();
  const writes = [];
  const report = { title: 'ArchGuard AI · PR #1', result: 'FAILED', details: 'currency' };
  const pull = { state: 'OPEN', source: { commit: { hash }, repository: { uuid: job.repo } } };
  const client = {
    report: () => report, pull: () => pull,
    create(pr, raw) { writes.push({ pr, raw }); return { id: 42 }; },
    update(pr, id, raw) { writes.push({ pr, id, raw }); return { id }; },
  };
  await publishReview(job, client, storage);
  await publishReview(job, client, storage);
  assert.equal(writes.length, 1);
  assert.match(writes[0].raw, /currency/);
  pull.source.commit.hash = 'b'.repeat(40);
  await publishReview({ ...job, build: 5 }, client, storage);
  report.result = 'PASSED';
  report.details = 'Mevcut zorunlu alanlar korundu.';
  await publishReview({ ...job, hash: pull.source.commit.hash, build: 4 }, client, storage);
  assert.equal(writes.length, 2);
  assert.equal(writes[1].id, 42);
  assert.match(writes[1].raw, /Çözüldü/);
});
