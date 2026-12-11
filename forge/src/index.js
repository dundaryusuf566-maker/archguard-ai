import api, { route } from '@forge/api';
import { Queue } from '@forge/events';
import { kvs } from '@forge/kvs';
import { buildInfo, publishReview } from './review';
import { reserve } from './budget';

const queue = new Queue({ key: 'archguard-reviews' });

export async function receive(event) {
  const job = buildInfo(event);
  console.info('Build event', event.buildStatus?.state, job?.build || 'ignored');
  if (job) {
    await queue.push({ body: job, concurrency: { key: 'reviews', limit: 1 } });
  }
}

async function request(path, method = 'GET', raw) {
  const options = { method };
  if (raw) {
    options.headers = { 'Content-Type': 'application/json' };
    options.body = JSON.stringify({ content: { raw } });
  }
  const response = await api.asApp().requestBitbucket(path, options);
  if (response.status === 404 && method !== 'POST') return null;
  if (!response.ok) throw new Error('Bitbucket ' + method + ' HTTP ' + response.status);
  return response.json();
}

export async function review({ body }) {
  if (!(await reserve(kvs))) {
    console.info('Review stopped at pilot budget');
    return;
  }
  const { workspace, repo, hash, build } = body;
  const client = {
    report: () => request(route`/2.0/repositories/${workspace}/${repo}/commit/${hash}/reports/archguard-${build}`),
    pull: pr => request(route`/2.0/repositories/${workspace}/${repo}/pullrequests/${pr}`),
    create: (pr, raw) => request(route`/2.0/repositories/${workspace}/${repo}/pullrequests/${pr}/comments`, 'POST', raw),
    update: (pr, id, raw) => request(route`/2.0/repositories/${workspace}/${repo}/pullrequests/${pr}/comments/${id}`, 'PUT', raw),
  };
  await publishReview(body, client, kvs);
  console.info('Review processed', build);
}
