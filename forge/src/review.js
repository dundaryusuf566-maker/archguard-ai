const { pilot, allowedBuild } = require('./allowlist');

const prefix = '### 🛡️ ArchGuard AI';
const HASH = /^(?:[a-f0-9]{12}|[a-f0-9]{40})$/;
const same = (a, b) => typeof a === 'string' && typeof b === 'string' && HASH.test(a) && HASH.test(b) &&
  (a.startsWith(b) || b.startsWith(a));

function resultsUrl(list) {
  const escaped = list.repository.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  return new RegExp('^https://bitbucket\\.org/' + escaped + '/pipelines/results/(\\d+)(?:[/?#]|$)');
}

// 12.2.2: an event is accepted only for the allowlisted repository and builds.
function buildInfo(event, list = pilot) {
  const status = event.buildStatus;
  if (!['FAILED', 'SUCCESSFUL'].includes(status?.state)) return;
  const match = resultsUrl(list).exec(status.url || '');
  if (!match || !HASH.test(status.commit?.hash || '')) return;
  if (event.repository?.uuid !== list.repositoryUuid || !allowedBuild(Number(match[1]), list)) return;
  return { workspace: event.workspace.uuid, repo: event.repository.uuid, hash: status.commit.hash,
    build: Number(match[1]) };
}

// The first line of a published report pins the two commits it was computed on: "AG87 <base> <head>".
function readReport(report) {
  if (!report || !['PASSED', 'FAILED'].includes(report.result) || typeof report.details !== 'string') return null;
  const title = /^ArchGuard AI · PR #(\d+)$/.exec(report.title || '');
  const pins = /^AG87 ([a-f0-9]{40}) ([a-f0-9]{40})(?:\r?\n|$)/.exec(report.details);
  if (!title || !pins) return null;
  return { pr: Number(title[1]), base: pins[1], head: pins[2], failed: report.result === 'FAILED',
    details: report.details.slice(pins[0].length) };
}

function comment(state, body, job, list) {
  const titles = { failed: '🔴 Yüksek risk', passed: '🟢 Denetim geçti', resolved: '🟢 Çözüldü',
    unknown: '⚪ Sonuç doğrulanamadı', review: '⚠️ Denetim hattı değişti' };
  // Indent untrusted report lines as a Markdown code block.
  const text = body.split(/\r\n?|\n/).map(line => '    ' + line).join('\n');
  const url = 'https://bitbucket.org/' + list.repository + '/pipelines/results/' + job.build;
  return [prefix, '**' + titles[state] + '**', text, '[Denetim #' + job.build + '](' + url + ') · ' +
    job.hash.slice(0, 8)].join('\n\n');
}

const key = (repo, pr) => 'review-' + repo.replace(/[{}]/g, '') + '-' + pr;

async function write(client, storage, pr, previous, raw, record) {
  let posted;
  if (previous?.id) posted = await client.update(pr, previous.id, raw);
  if (!posted) posted = await client.create(pr, raw);
  await storage.set(key(record.repo, pr), { ...record, id: posted.id });
  return previous?.id ? 'update' : 'create';
}

// One comment per PR: created on the first accepted build, updated by later ones, closed when fixed.
// Returns what it did and why, so a rehearsal can replay events without sending anything.
async function publishReview(job, client, storage, list = pilot) {
  if (job.repo !== list.repositoryUuid) return { action: 'skip', reason: 'repository' };
  if (!allowedBuild(job.build, list)) return { action: 'skip', reason: 'not-allowlisted' };
  const report = readReport(await client.report());
  if (!report) {
    // A missing or damaged report is never a pass. Mark an earlier verdict for this commit as unverified.
    const prs = (await client.pullsForCommit?.()) || [];
    for (const pr of prs) {
      const previous = await storage.get(key(job.repo, pr));
      const pull = await client.pull(pr);
      if (!previous?.id || previous.build >= job.build || pull?.state !== 'OPEN' ||
          !same(pull.source?.commit?.hash, job.hash)) continue;
      const raw = comment('unknown', 'Rapor eksik ya da bozuk; denetim geçmiş sayılmadı.', job, list);
      await write(client, storage, pr, previous, raw, { repo: job.repo, build: job.build, failed: previous.failed,
        state: 'unknown' });
      return { action: 'update', reason: 'report-invalid', pr };
    }
    return { action: 'skip', reason: 'report-invalid' };
  }
  const pr = report.pr;
  const pull = await client.pull(pr);
  if (pull?.state !== 'OPEN') return { action: 'skip', reason: 'closed', pr };
  if (pull.source?.repository?.uuid !== job.repo) return { action: 'skip', reason: 'other-repository', pr };
  const sourceHash = pull.source?.commit?.hash;
  if (!same(sourceHash, job.hash) || !same(report.head, job.hash)) return { action: 'skip', reason: 'stale-head', pr };
  if (!same(pull.destination?.commit?.hash, report.base)) return { action: 'skip', reason: 'stale-base', pr };
  const previous = await storage.get(key(job.repo, pr));
  if (previous && previous.build === job.build) return { action: 'skip', reason: 'duplicate', pr };
  if (previous && previous.build > job.build) return { action: 'skip', reason: 'out-of-order', pr };
  // The PR's own pipeline file decides what ran; if the PR changes it, its report is not taken at its word.
  const [mine, theirs] = await Promise.all([client.file?.(job.hash, list.pipelineFile),
    client.file?.(pull.destination.commit.hash, list.pipelineFile)]);
  let state = report.failed ? 'failed' : (previous?.failed ? 'resolved' : 'passed');
  let body = report.details;
  if (typeof mine !== 'string' || typeof theirs !== 'string' || mine !== theirs) {
    state = 'review';
    body = 'Bu PR ' + list.pipelineFile + ' dosyasını değiştiriyor ya da dosya okunamadı. ' +
      'Raporun sonucu otomatik kabul edilmedi; denetim hattı değişikliğini bir yönetici incelemeli.';
  }
  const action = await write(client, storage, pr, previous, comment(state, body, job, list),
    { repo: job.repo, build: job.build, failed: state === 'failed' || (state === 'review' && !!previous?.failed),
      state });
  return { action, reason: state, pr };
}

module.exports = { buildInfo, publishReview, readReport };
