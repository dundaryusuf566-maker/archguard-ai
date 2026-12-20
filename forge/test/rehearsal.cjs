// 12.2.4 rehearsal: replay recorded-style Bitbucket events against the review handler with a fake
// client. Nothing is sent; every request the handler would make is recorded with its target.
//   node forge/test/rehearsal.cjs      → lab-local/pr-rehearsal.json
const fs = require('node:fs');
const path = require('node:path');
const { buildInfo, publishReview } = require('../src/review');
const { pilot } = require('../src/allowlist');

const H = c => c.repeat(40);
const A = H('a'), B = H('b'), C = H('c'), D = H('d'), E = H('e'), M = H('1'), N = H('2');
const OTHER = '{00000000-0000-0000-0000-000000000000}';

function event(build, hash, state = 'FAILED', repo = pilot.repositoryUuid) {
  return { repository: { uuid: repo }, workspace: { uuid: '{workspace}' },
    buildStatus: { state, commit: { hash },
      url: 'https://bitbucket.org/' + pilot.repository + '/pipelines/results/' + build } };
}

function report(pr, base, head, result, extra = '') {
  return { title: 'ArchGuard AI · PR #' + pr, result,
    details: 'AG87 ' + base + ' ' + head + '\nPolitika · architecture.json · sha256:0123456789ab\n' +
      (result === 'FAILED' ? 'Yüksek risk · 1 bulgu · currency kaldırıldı' : 'Sözleşme kontrolünde ihlal bulunmadı.') + extra };
}

function world() {
  const pipeline = 'image: atlassian/default-image:5\n';
  const state = {
    reports: {}, pulls: {}, files: { [A]: pipeline, [B]: pipeline, [C]: pipeline, [E]: pipeline, [M]: pipeline,
      [N]: pipeline, [D]: pipeline + '# PR edit\n' },
    commits: {}, requests: [], comments: {}, nextId: 1,
  };
  const pull = (id, head, base, status = 'OPEN') => {
    state.pulls[id] = { id, state: status, source: { commit: { hash: head }, repository: { uuid: pilot.repositoryUuid } },
      destination: { commit: { hash: base } } };
    state.commits[head] = [id];
  };
  const client = job => ({
    report() { state.requests.push(['GET', 'commit/' + job.hash.slice(0, 8) + '/reports/archguard-' + job.build]);
      return state.reports[job.build + ':' + job.hash] || null; },
    pull(pr) { state.requests.push(['GET', 'pullrequests/' + pr]); return state.pulls[pr] || null; },
    pullsForCommit() { state.requests.push(['GET', 'commit/' + job.hash.slice(0, 8) + '/pullrequests']);
      return state.commits[job.hash] || []; },
    file(commit, name) { state.requests.push(['GET', 'src/' + commit.slice(0, 8) + '/' + name]); return state.files[commit]; },
    create(pr, raw) { state.requests.push(['POST', 'pullrequests/' + pr + '/comments']);
      const id = state.nextId++; state.comments[id] = { pr, raw }; return { id }; },
    update(pr, id, raw) { state.requests.push(['PUT', 'pullrequests/' + pr + '/comments/' + id]);
      state.comments[id] = { pr, raw }; return { id }; },
  });
  return { state, pull, client };
}

async function rehearse() {
  const { state, pull, client } = world();
  const storage = new Map();
  const store = { get: k => storage.get(k), set: (k, v) => storage.set(k, v) };
  const steps = [];
  async function deliver(note, raw) {
    const job = buildInfo(raw);
    const before = state.requests.length;
    const outcome = job ? await publishReview(job, client(job), store) : { action: 'skip', reason: 'filtered' };
    steps.push({ note, build: Number(/(\d+)$/.exec(raw.buildStatus.url)[1]), ...outcome,
      requests: state.requests.slice(before).map(r => r.join(' ')) });
  }
  pull(12, A, M);
  state.reports['6:' + A] = report(12, M, A, 'FAILED');
  await deliver('PR #12 açıldı, ilk derleme', event(6, A));
  await deliver('aynı olay ikinci kez geldi', event(6, A));
  pull(12, B, M);
  state.reports['7:' + B] = report(12, M, B, 'FAILED');
  await deliver('yeni commit, sorun sürüyor', event(7, B));
  state.reports['5:' + B] = report(12, M, B, 'PASSED');
  await deliver('eski derleme geç geldi (sıra değişti)', event(5, B, 'SUCCESSFUL'));
  await deliver('eski commit için geç olay', event(6, A));
  pull(12, B, N);
  state.reports['8:' + B] = report(12, M, B, 'PASSED');
  await deliver('hedef dal ilerledi, rapor eski hedefe göre', event(8, B, 'SUCCESSFUL'));
  pull(12, C, N);
  state.reports['9:' + C] = report(12, N, C, 'PASSED');
  await deliver('düzeltme commit\'i doğrulandı', event(9, C, 'SUCCESSFUL'));
  state.reports['10:' + C] = report(12, N, C, 'PASSED');
  await deliver('izin listesi dışındaki derleme', event(10, C, 'SUCCESSFUL'));
  await deliver('başka depodan olay', event(9, C, 'SUCCESSFUL', OTHER));
  pull(12, C, N, 'MERGED');
  state.reports['9:' + C] = report(12, N, C, 'PASSED');
  await deliver('PR birleştirildikten sonra olay', event(9, C, 'SUCCESSFUL'));
  pull(13, D, M);
  state.reports['5:' + D] = report(13, M, D, 'PASSED');
  await deliver('PR #13 denetim hattı dosyasını değiştiriyor', event(5, D, 'SUCCESSFUL'));
  pull(14, E, M);
  state.reports['6:' + E] = report(14, M, E, 'FAILED');
  await deliver('PR #14 ilk derleme', event(6, E));
  await deliver('PR #14 raporu eksik', event(7, E));
  const count = method => state.requests.filter(r => r[0] === method).length;
  const finalText = Object.fromEntries(Object.values(state.comments).map(c => [c.pr, c.raw.split('\n\n')[1]]));
  return { version: 1, sent: 0, steps, requests: { total: state.requests.length, GET: count('GET'),
    POST: count('POST'), PUT: count('PUT') }, comments: Object.keys(state.comments).length, finalText };
}

module.exports = { rehearse };

if (require.main === module) {
  rehearse().then(result => {
    for (const step of result.steps) console.log(`  ${step.action.padEnd(6)} ${step.reason.padEnd(16)} #${step.build} · ${step.note}`);
    console.log(`İstek · ${result.requests.total} (GET ${result.requests.GET}, POST ${result.requests.POST}, PUT ${result.requests.PUT}) · gönderilen 0 · yorum ${result.comments}`);
    const out = path.join(__dirname, '..', '..', 'lab-local', 'pr-rehearsal.json');
    fs.mkdirSync(path.dirname(out), { recursive: true });
    fs.writeFileSync(out, JSON.stringify(result, null, 1) + '\n');
    console.log('Sonuç · ' + path.relative(path.join(__dirname, '..', '..'), out));
  });
}
