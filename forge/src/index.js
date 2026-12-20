import api, { route } from '@forge/api';
import { Queue } from '@forge/events';
import { kvs } from '@forge/kvs';
import { buildInfo, publishReview } from './review';
import { reserve } from './budget';
import { pilot, allowedBuild } from './allowlist';

const queue = new Queue({ key: 'archguard-reviews' });

export async function receive(event) {
  if (event.push?.ref === pilot.pushBranch && event.repository?.uuid === pilot.repositoryUuid &&
      /^[a-f0-9]{40}$/.test(event.push.after)) {
    console.info('Checking pilot push', event.push.after.slice(0, 12));
    await queue.push({ body: { workspace: event.workspace.uuid, repo: event.repository.uuid,
      hash: event.push.after, attempt: 1 }, delayInSeconds: 60, concurrency: { key: 'reviews', limit: 1 } });
    return;
  }
  const job = buildInfo(event);
  console.info('Build event', event.buildStatus?.state, job?.build || 'ignored');
  if (job) {
    await queue.push({ body: job, concurrency: { key: 'reviews', limit: 1 } });
  }
}

async function request(path, method = 'GET', raw, text = false) {
  const options = { method };
  if (raw) {
    options.headers = { 'Content-Type': 'application/json' };
    options.body = JSON.stringify({ content: { raw } });
  }
  const response = await api.asApp().requestBitbucket(path, options);
  if (response.status === 404 && method !== 'POST') return null;
  if (!response.ok) throw new Error('Bitbucket ' + method + ' HTTP ' + response.status);
  return text ? response.text() : response.json();
}

export async function review({ body }) {
  if (!(await reserve(kvs))) {
    console.info('Review stopped at pilot budget');
    return;
  }
  const { workspace, repo, hash } = body;
  let build = body.build;
  if (!build) {
    const response = await request(route`/2.0/repositories/${workspace}/${repo}/commit/${hash}/statuses`);
    const pipeline = response?.values.find(s => s.key === 'prs:**:main');
    const number = /^https:\/\/bitbucket\.org\/archguard-ai-pilot\/archguard-ai\/pipelines\/results\/(\d+)\/?$/.exec(pipeline?.url);
    if (number && !allowedBuild(+number[1])) return;
    if (!number || !['FAILED', 'SUCCESSFUL'].includes(pipeline.state)) {
      if (body.attempt < 4) await queue.push({ body: { ...body, attempt: body.attempt + 1 },
        delayInSeconds: 60, concurrency: { key: 'reviews', limit: 1 } });
      return;
    }
    build = Number(number[1]);
  }
  const client = {
    report: () => request(route`/2.0/repositories/${workspace}/${repo}/commit/${hash}/reports/archguard-${build}`),
    pull: pr => request(route`/2.0/repositories/${workspace}/${repo}/pullrequests/${pr}`),
    create: (pr, raw) => request(route`/2.0/repositories/${workspace}/${repo}/pullrequests/${pr}/comments`, 'POST', raw),
    update: (pr, id, raw) => request(route`/2.0/repositories/${workspace}/${repo}/pullrequests/${pr}/comments/${id}`, 'PUT', raw),
    pullsForCommit: async () => ((await request(route`/2.0/repositories/${workspace}/${repo}/commit/${hash}/pullrequests`))
      ?.values || []).map(pull => pull.id),
    file: (commit, path) => request(route`/2.0/repositories/${workspace}/${repo}/src/${commit}/${path}`, 'GET', null, true),
  };
  const outcome = await publishReview({ ...body, build }, client, kvs);
  console.info('Review processed', build, outcome.action, outcome.reason);
}
