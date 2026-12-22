const test = require('node:test');
const assert = require('node:assert/strict');
const { buildInfo, publishReview } = require('../src/review');
const { reserve } = require('../src/budget');

test('stop before any reservation reaches 75%, reject corrupt counters', async () => {
  const storage = new Map();
  assert.equal(await reserve(storage), true);
  const [usage] = storage.values();
  for (const [key, limit] of Object.entries({
    gbSeconds: 150000, readBytes: 75000000, writeBytes: 75000000, logBytes: 750000000,
  })) {
    const current = { ...usage, [key]: limit - usage[key] };
    assert.equal(await reserve({ get: () => current }), false);
  }
  assert.equal(await reserve({ get: () => ({}) }), false);
});

test('one PR comment survives duplicate, stale and corrected builds', async () => {
  const { pilot } = require('../src/allowlist');
  const hash = 'a'.repeat(40);
  const base = '1'.repeat(40);
  const job = buildInfo({
    repository: { uuid: pilot.repositoryUuid }, workspace: { uuid: '{workspace}' },
    buildStatus: { state: 'FAILED', commit: { hash },
      url: 'https://bitbucket.org/archguard-ai-pilot/archguard-ai/pipelines/results/6' },
  });
  const storage = new Map();
  const writes = [];
  const pins = head => 'AG87 ' + base + ' ' + head + '\n';
  const report = { title: 'ArchGuard AI · PR #1', result: 'FAILED', details: pins(hash) + 'currency' };
  const pull = { state: 'OPEN', source: { commit: { hash: hash.slice(0, 12) }, repository: { uuid: job.repo } },
    destination: { commit: { hash: base } } };
  const client = {
    report: () => report, pull: () => pull, file: () => 'image: x\n',
    create(pr, raw) { writes.push({ pr, raw }); return { id: 42 }; },
    update(pr, id, raw) { writes.push({ pr, id, raw }); return { id }; },
  };
  await publishReview(job, client, storage);
  await publishReview(job, client, storage);
  assert.equal(writes.length, 1);
  assert.match(writes[0].raw, /currency/);
  pull.source.commit.hash = 'b'.repeat(40);
  await publishReview({ ...job, build: 7 }, client, storage);
  report.result = 'PASSED';
  report.details = pins('b'.repeat(40)) + 'Mevcut zorunlu alanlar korundu.';
  await publishReview({ ...job, hash: pull.source.commit.hash, build: 5 }, client, storage);
  assert.equal(writes.length, 1, 'an older build does not overwrite a newer verdict');
  await publishReview({ ...job, hash: pull.source.commit.hash, build: 8 }, client, storage);
  assert.equal(writes.length, 2);
  assert.equal(writes[1].id, 42);
  assert.match(writes[1].raw, /Resolved/);
});
