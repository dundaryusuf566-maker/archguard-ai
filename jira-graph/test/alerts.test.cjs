const {test} = require('node:test');
const assert = require('node:assert/strict');
const {plan, jiraClient} = require('../src/alerts.cjs');
const teamAri = 'ari:cloud:identity::team/00000000-0000-4000-8000-000000000001';
const verified = new Map([[teamAri, 'Billing']]);
const billing = {teamAri, team:'Billing', priority:100, risk:'P1',
  services:[{service:'billing', evidence:['currency']}, {service:'invoice', evidence:['currency']}]};
const report = (build, clean=false) => ({
  version:1, result:clean ? 'PASSED' : 'FAILED', findings:clean ? [] : [{}],
  pullRequest:{repo:'archguard-ai-pilot/archguard-ai', number:1, build},
  alerts:{teams:clean ? [] : [billing], unassessed:[], uncatalogued:[]}
});
function previous() {
  const [created] = plan(report(1), 'KAN', verified, []);
  return {key:'KAN-12', fields:created.fields};
}
test('pilot demo uses a separate label and only one Billing alert', () => {
  const demo = report(1);
  Object.assign(demo.pullRequest, {number:0, demo:true});
  const [created] = plan(demo,'KAN',verified,[]);
  assert.ok(created.fields.labels.includes('ag-pilot-demo-86'));
  assert.match(created.fields.summary,/TEST 8\.6/);
  const issue = {key:'KAN-1',fields:created.fields};
  assert.deepEqual(plan(demo,'KAN',verified,[issue]),[]);
  const clean = report(2,true);
  clean.pullRequest = {...demo.pullRequest,build:2};
  const [resolved] = plan(clean,'KAN',new Map(),[issue]);
  assert.match(resolved.fields.summary,/Resolved$/);
  assert.ok(resolved.fields.labels.includes('ag-resolved'));
  assert.equal(resolved.fields.status,undefined);
  demo.alerts.teams = [{...billing,team:'Accounting'}];
  assert.throws(()=>plan(demo,'KAN',verified,[]),/Billing/);
  demo.alerts.teams = [billing,billing];
  assert.throws(()=>plan(demo,'KAN',verified,[]),/Billing/);
});
test('one issue per team with service evidence, duplicate build ignored', () => {
  const issue = previous();
  assert.match(issue.fields.summary,/P1/);
  assert.match(JSON.stringify(issue.fields.description), /invoice/);
  assert.deepEqual(plan(report(1), 'KAN', verified, [issue]), []);
  const [change] = plan(report(2), 'KAN', verified, [issue]);
  assert.equal(change.kind,'update');
  assert.equal(change.key,'KAN-12');
});
test('clean build marks existing record, old results cannot reopen it', () => {
  const issue = previous();
  issue.fields.labels.push('manual');
  const [action] = plan(report(3,true),'KAN',verified,[issue]);
  assert.equal(action.kind,'resolve');
  assert.ok(action.fields.labels.includes('manual'));
  Object.assign(issue.fields,action.fields);
  assert.deepEqual(plan(report(3,true),'KAN',verified,[issue]),[]);
  assert.throws(()=>plan(report(2),'KAN',verified,[issue]));
  const [newRisk] = plan(report(4),'KAN',verified,[issue]);
  assert.ok(!newRisk.fields.labels.includes('ag-resolved'));
});
test('unverified team, wrong project, ambiguous issues and contradictory results fail closed', () => {
  assert.throws(()=>plan(report(1),'KAN',new Map(),[]));
  assert.throws(()=>plan(report(1),'OTHER',verified,[]));
  assert.throws(()=>plan(report(2),'KAN',verified,[previous(),previous()]));
  assert.throws(()=>plan({...report(2),result:'PASSED'},'KAN',verified,[previous()]));
  assert.deepEqual(plan({...report(2),alerts:{teams:[]}},'KAN',verified,[previous()]),[]);
});

test('Jira transport creates one record, reconciles and resolves without changing status', async () => {
  const issues = [], writes = [];
  let visible = true;
  const client = jiraClient(async (path, options) => {
    const data = options.body && JSON.parse(options.body);
    const response = value => ({ok:true,status:200,json:async()=>value});
    if (path.endsWith('/search/jql')) {
      if (issues.length) assert.deepEqual(data.reconcileIssues,[123]);
      return response({issues:visible ? issues : [],isLast:true});
    }
    if (path.endsWith('/project/KAN')) return response({issueTypes:[{id:'1',name:'Görev'}]});
    writes.push(options.method);
    if (path.endsWith('/issue')) {
      issues.push({id:'123',key:'KAN-42',fields:data.fields});
      return response(issues[0]);
    }
    assert.equal(path,'/rest/api/3/issue/KAN-42');
    assert.deepEqual(Object.keys(data.fields).sort(),['labels','summary']);
    Object.assign(issues[0].fields,data.fields);
    return {ok:true,status:204};
  });
  const preview = r => client.preview(r,'KAN',verified);
  const apply = async r => client.sync(r,'KAN',verified,await preview(r),{create:true,notify:true,update:true});
  assert.deepEqual(await apply(report(1)),['KAN-42']);
  visible = false;
  await assert.rejects(preview(report(1)),/index/);
  visible = true;
  assert.deepEqual(await apply(report(1)),[]);
  assert.deepEqual(await apply(report(2,true)),['KAN-42']);
  assert.deepEqual(writes,['POST','PUT']);
  assert.match(issues[0].fields.summary,/Resolved/);
});

test('failed Jira search never creates an issue', async () => {
  const client = jiraClient(async path => {
    assert.match(path,/search\/jql$/);
    return {ok:false,status:429};
  });
  await assert.rejects(client.sync(report(1),'KAN',verified,[]),/429/);
});
