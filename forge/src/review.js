const prefix = '### 🛡️ ArchGuard AI';

function buildInfo(event) {
  const status = event.buildStatus;
  if (!['FAILED', 'SUCCESSFUL'].includes(status?.state)) return;
  const match = /^https:\/\/bitbucket\.org\/archguard-ai-pilot\/archguard-ai\/pipelines\/results\/(\d+)(?:[/?#]|$)/.exec(status.url);
  if (!match || !/^(?:[a-f0-9]{12}|[a-f0-9]{40})$/.test(status.commit?.hash)) return;
  return {
    workspace: event.workspace.uuid,
    repo: event.repository.uuid,
    hash: status.commit.hash,
    build: Number(match[1]),
  };
}

async function publishReview(job, client, storage) {
  const report = await client.report();
  if (!report || !['PASSED', 'FAILED'].includes(report.result)) return;
  const match = /^ArchGuard AI · PR #(\d+)$/.exec(report.title);
  if (!match || typeof report.details !== 'string') return;
  const pr = Number(match[1]);
  const key = 'review-' + job.repo.replace(/[{}]/g, '') + '-' + pr;
  const previous = await storage.get(key);
  if (previous && previous.build >= job.build) return;
  const pull = await client.pull(pr);
  const sourceHash = pull?.source?.commit?.hash || '';
  if (!/^(?:[a-f0-9]{12}|[a-f0-9]{40})$/.test(sourceHash)) return;
  if (pull.state !== 'OPEN' || !(sourceHash.startsWith(job.hash) || job.hash.startsWith(sourceHash)) ||
      pull.source.repository?.uuid !== job.repo) return;

  const failed = report.result === 'FAILED';
  let title = failed ? '🔴 Yüksek risk' : '🟢 Denetim geçti';
  if (!failed && previous?.failed) title = '🟢 Çözüldü';
  // Indent untrusted report lines as a Markdown code block.
  const details = report.details.split(/\r\n?|\n/).map(line => '    ' + line).join('\n');
  const url = 'https://bitbucket.org/archguard-ai-pilot/archguard-ai/pipelines/results/' + job.build;
  const raw = [prefix, '**' + title + '**', details,
    '[Denetim #' + job.build + '](' + url + ') · ' + job.hash.slice(0, 8)].join('\n\n');
  let comment;
  if (previous?.id) comment = await client.update(pr, previous.id, raw);
  if (!comment) comment = await client.create(pr, raw);
  await storage.set(key, { id: comment.id, build: job.build, failed });
}

module.exports = { buildInfo, publishReview };
