// 12.3.2, 12.3.4, 12.3.5: Graph pages and permissions, stable record ids, two workers, lost answers,
// separate approvals and no workflow transitions.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { plan, jiraClient, memoryLedger, recordKey } = require('../src/alerts.cjs');
const { linkedTeams, verifyCatalog, impactRows } = require('../src/graph');
const { rehearse } = require('./kan-rehearsal.cjs');

const teamAri = 'ari:cloud:identity::team/00000000-0000-4000-8000-000000000001';
const verified = new Map([[teamAri, 'Billing']]);
const group = {teamAri, team:'Billing', priority:100, risk:'P1', services:[{service:'billing', evidence:['currency']}]};
const report = build => ({version:1, result:'FAILED', findings:[{}],
  pullRequest:{repo:'archguard-ai-pilot/archguard-ai', number:7, build},
  alerts:{teams:[group], unassessed:[], uncatalogued:[]}});
const yes = {create:true, notify:true, update:true};
const context = {cloudId:'00000000-0000-4000-8000-000000000001', extension:{project:{id:'42'}}};

function fakeJira({lagging = false} = {}) {
  const issues = [], calls = [];
  let failNextCreate = false;
  const jira = {
    issues, calls, lag: lagging,
    failCreate() { failNextCreate = true; },
    async request(endpoint, options) {
      const body = options.body && JSON.parse(options.body);
      calls.push(options.method + ' ' + endpoint.replace('/rest/api/3/', ''));
      const ok = value => ({ok:true, status:200, json:async () => value});
      if (endpoint.endsWith('/search/jql')) {
        const ids = new Set(body.reconcileIssues || []);
        return ok({isLast:true, issues:issues.filter(i => !jira.lag || ids.has(Number(i.id)))});
      }
      if (endpoint.endsWith('/project/KAN')) return ok({issueTypes:[{id:'1', name:'Task'}]});
      if (endpoint.includes('/transitions')) throw Error('transition must never be called');
      if (endpoint.endsWith('/issue')) {
        const issue = {id:String(issues.length + 1), key:'KAN-' + (issues.length + 1), fields:{...body.fields, status:'To Do'}};
        issues.push(issue);
        if (failNextCreate) { failNextCreate = false; throw Error('timeout'); }   // created, answer lost
        return ok(issue);
      }
      const issue = issues.find(i => endpoint.endsWith('/' + i.key));
      Object.assign(issue.fields, body.fields);
      return {ok:true, status:204};
    },
  };
  return jira;
}

test('the record id is stable for repository, PR and team', () => {
  const [first] = plan(report(1), 'KAN', verified, []);
  const [again] = plan(report(5), 'KAN', verified, []);
  const key = recordKey(7, '00000000-0000-4000-8000-000000000001');
  assert.equal(key, 'ag-rec-7-00000000-0000-4000-8000-000000000001');
  assert.ok(first.fields.labels.includes(key) && again.fields.labels.includes(key));
});

test('two workers on one PR: one writes, the other waits and then sees the record despite a lagging index', async () => {
  const jira = fakeJira({lagging:true});
  const shared = memoryLedger();
  const a = jiraClient(jira.request, undefined, async () => {}, shared);
  const b = jiraClient(jira.request, undefined, async () => {}, shared);
  const expected = await a.preview(report(1), 'KAN', verified);
  const release = shared.acquire('ag-pilot-pr-7');            // a is in the middle of writing
  await assert.rejects(b.sync(report(1), 'KAN', verified, expected, yes), /başka bir çalışan/);
  release();
  assert.deepEqual(await a.sync(report(1), 'KAN', verified, expected, yes), ['KAN-1']);
  assert.deepEqual(await b.preview(report(1), 'KAN', verified), [], 'b sees the record through the shared ids');
  const separate = jiraClient(jira.request);                   // a third process without the shared ledger
  const blind = await separate.preview(report(1), 'KAN', verified);
  assert.equal(blind[0].kind, 'create', 'without shared ids a lagging index would hide the record');
  assert.equal(jira.issues.length, 1);
});

test('a create whose answer is lost is reconciled before anything is written again', async () => {
  const jira = fakeJira({lagging:true});
  const ledger = memoryLedger();
  const client = jiraClient(jira.request, undefined, async () => {}, ledger);
  const expected = await client.preview(report(1), 'KAN', verified);
  jira.failCreate();
  await assert.rejects(client.sync(report(1), 'KAN', verified, expected, yes), /timeout/);
  await assert.rejects(client.preview(report(1), 'KAN', verified), /sonucu bilinmiyor/, 'index still lagging');
  jira.lag = false;
  assert.deepEqual(await client.preview(report(1), 'KAN', verified), [], 'found by its record id, not created again');
  assert.equal(jira.issues.length, 1);
  assert.equal(jira.calls.filter(c => c === 'POST issue').length, 1);
});

test('creating and updating cards need their own approvals; no transition exists', async () => {
  const jira = fakeJira();
  const client = jiraClient(jira.request);
  const expected = await client.preview(report(1), 'KAN', verified);
  await assert.rejects(client.sync(report(1), 'KAN', verified, expected, null), /kart oluşturma ve bildirim/);
  await assert.rejects(client.sync(report(1), 'KAN', verified, expected, {create:true}), /bildirim/);
  assert.equal(jira.issues.length, 0);
  await client.sync(report(1), 'KAN', verified, expected, {create:true, notify:true});
  const update = await client.preview(report(2), 'KAN', verified);
  await assert.rejects(client.sync(report(2), 'KAN', verified, update, {create:true, notify:true}), /güncelleme/);
  const source = fs.readFileSync(path.join(__dirname, '..', 'src', 'alerts.cjs'), 'utf8');
  assert.doesNotMatch(source, /transitions/);
});

test('Graph: pages are followed, loops and permission errors stop, same names stay apart, nothing is written', async () => {
  const other = 'ari:cloud:identity::team/00000000-0000-4000-8000-000000000009';
  const pages = {null:[{id:teamAri, displayName:'Billing'}], c1:[{id:other, displayName:'Billing'}]};
  const teams = await linkedTeams(context, async (q, v) => ({data:{atlassianTeamsBySpace:{
    edges:pages[v.after].map(node => ({node})), pageInfo:{hasNextPage:v.after === null, endCursor:'c1'}}}}));
  assert.deepEqual([...teams.keys()], [teamAri, other], 'two teams with one name, kept by id');
  await assert.rejects(linkedTeams(context, async () => ({data:{atlassianTeamsBySpace:{
    edges:[], pageInfo:{hasNextPage:true, endCursor:'same'}}}})), /tamamlanamadı/);
  await assert.rejects(linkedTeams(context, async () => { throw {message:'teamsV2 403 Forbidden'}; }), /403/);
  await assert.rejects(verifyCatalog(context, {review:{teams:[{teamAri}]}}, async () => ({data:{}})), /Eksik/);
  const rows = impactRows({version:1, findings:[], review:{teams:[
    {team:'Billing', teamAri, services:[]}, {team:'Billing', teamAri:other, services:[]}]}}, new Map([[teamAri, 'Billing']]));
  assert.deepEqual(rows, []);
  const graph = fs.readFileSync(path.join(__dirname, '..', 'src', 'graph.js'), 'utf8');
  assert.doesNotMatch(graph, /mutation/i, 'Graph is only read; relations are never assumed written');
});

test('KAN rehearsal repeats the Billing pilot locally', async () => {
  const result = await rehearse();
  assert.deepEqual(result.steps.map(s => s.outcome), ['onay bekliyor', 'reddedildi: onay yok', 'oluşturuldu KAN-1',
    'işlem yok', 'güncellendi KAN-1', 'işlem yok']);
  assert.equal(result.final.status, 'To Do', 'resolving never moves the workflow');
  assert.ok(result.final.labels.includes('ag-resolved') && /Çözüldü$/.test(result.final.summary));
  assert.equal(result.transitions, 0);
  assert.equal(result.sent, 0);
});
