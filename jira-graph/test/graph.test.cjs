const test = require('node:test');
const assert = require('node:assert/strict');
const { linkedTeams, impactRows, verifyCatalog, teamMatch } = require('../src/graph');

const context = {cloudId: '00000000-0000-4000-8000-000000000001', extension: {project: {id: '42'}}};
const ari = 'ari:cloud:identity::team/00000000-0000-4000-8000-000000000002';
test('catalog verification sends each ID once and compares exact Jira project', async () => {
  const entry = {team: 'Lab', teamAri: ari};
  const report = {review:{sources:[entry],teams:[entry]}};
  let calls = 0;
  const verified = await verifyCatalog(context,report,async (_,variables) => {
    calls++;
    assert.deepEqual(variables,{teamAri:ari});
    return {data:{spacesByAtlassianTeam:{pageInfo:{hasNextPage:false},edges:[
      {node:{__typename:'JiraSpace',id:'ari:cloud:jira:'+context.cloudId+':project/42'}}
    ]}}};
  });
  assert.equal(calls,1);
  assert.equal(teamMatch(entry, verified).status,'Linked to the project');
  await assert.rejects(verifyCatalog(context,report,async()=>({errors:[{message:'403'}]})));
  await assert.rejects(verifyCatalog(context,{review:{teams:[{teamAri:'invalid'}]}},null), /valid team/);
});
const page = (nodes, next = null) => ({data: {atlassianTeamsBySpace: {
  edges: nodes.map(node => ({node})), pageInfo: {hasNextPage: next !== null, endCursor: next},
}}});

test('curated query sends only current project ARI and cursor, deduplicates by ID', async () => {
  let calls = 0;
  const team = {id: ari, displayName: 'Faturalama'};
  const teams = await linkedTeams(context, async (query, variables) => {
    assert.match(query, /atlassianTeamsBySpace/);
    assert.match(query, /first: 25,/);
    assert.doesNotMatch(query, /displayName/);
    assert.deepEqual(variables, {spaceAri: 'ari:cloud:jira:' + context.cloudId + ':project/42',
      after: calls ? 'next' : null});
    return ++calls === 1 ? page([team], 'next') : page([team]);
  });
  assert.equal(calls, 2);
  assert.deepEqual([...teams], [[ari, 'Faturalama']]);
});

test('page limit errors are explicit and do not leak raw server messages', async () => {
  await assert.rejects(linkedTeams(context, async () => ({
    errors: [{message: "The 'first' argument must not exceed 25"}]
  })), {message: 'The Graph page size limit was exceeded.'});
});

test('invalid context cannot trigger requests', async () => {
  let called = false;
  await assert.rejects(linkedTeams({}, () => {called = true;}), /context/);
  assert.equal(called, false);
});

test('partial and malformed results never confirm membership', async () => {
  for (const response of [null, page([null]), {...page([]), errors: [{message: 'denied'}]}]) {
    await assert.rejects(linkedTeams(context, async () => response));
  }
  await assert.rejects(linkedTeams(context, async () => page([], 'same')), /could not be completed/);
  assert.equal((await linkedTeams(context, async () => page([]))).size, 0);
});

test('identical labels cannot produce a match, linked IDs retain the impact path', () => {
  const report = {version: 1, findings: [{contract: 'PaymentCompleted', impact: {
    degree: {billing: 1, invoice: 2}, potential: {invoice: ['billing','invoice']},
    edges: [{publisher: {service: 'payments'}, subscriber: {service: 'billing'}}],
  }}], review: {teams: [
    {team: 'Billing', services: [{service: 'billing', score: 100, degree: 1}]},
    {team: 'Old', teamAri: ari, services: [{service: 'invoice', score: 55, degree: 2}]},
  ]}};
  const [direct, indirect] = impactRows(report, new Map([[ari, 'Billing']]));
  assert.equal(direct.status, 'Catalog only');
  assert.equal(indirect.status, 'Linked to the project');
  assert.equal(indirect.team, 'Billing');
  assert.deepEqual(indirect.paths, ['payments → billing → invoice']);
  assert.equal(impactRows(report, new Map())[1].status, 'Link not verified');
  assert.throws(() => impactRows({version: 1}, new Map()));
});
