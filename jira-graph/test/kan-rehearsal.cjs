// 12.3.5: the 15 December Billing pilot (KAN-1), repeated locally against a fake Jira.
//   node jira-graph/test/kan-rehearsal.cjs        → lab-local/kan-rehearsal.json
// Creating a real card (and the notifications the project sends for it), updating it and any workflow
// transition are separate decisions; this client has no transition call at all.
const fs = require('node:fs');
const path = require('node:path');
const { plan, jiraClient } = require('../src/alerts.cjs');

const teamAri = 'ari:cloud:identity::team/00000000-0000-4000-8000-000000000001';
const verified = new Map([[teamAri, 'Billing']]);
const billing = {teamAri, team:'Billing', priority:100, risk:'P1',
  services:[{service:'billing', evidence:['urn:archguard:PaymentCompleted:v1 · currency · direct']}]};
const demo = (build, clean = false) => ({version:1, result:clean ? 'PASSED' : 'FAILED', findings:clean ? [] : [{}],
  pullRequest:{repo:'archguard-ai-pilot/archguard-ai', number:0, demo:true, build},
  alerts:{teams:clean ? [] : [billing], unassessed:[], uncatalogued:[]}});

async function rehearse() {
  const issues = [], calls = [];
  const request = async (endpoint, options) => {
    const body = options.body && JSON.parse(options.body);
    calls.push(options.method + ' ' + endpoint.replace('/rest/api/3/', ''));
    const ok = value => ({ok:true, status:200, json:async () => value});
    if (endpoint.endsWith('/search/jql')) return ok({isLast:true, issues});
    if (endpoint.endsWith('/project/KAN')) return ok({issueTypes:[{id:'10001', name:'Task'}]});
    if (endpoint.endsWith('/issue')) {
      const issue = {id:'10' + (issues.length + 1), key:'KAN-' + (issues.length + 1),
        fields:{...body.fields, status:'To Do'}};
      issues.push(issue);
      return ok(issue);
    }
    const issue = issues.find(i => endpoint.endsWith('/' + i.key));
    Object.assign(issue.fields, body.fields);
    return {ok:true, status:204};
  };
  const client = jiraClient(request);
  const steps = [];
  const step = (note, outcome, actions = []) => steps.push({note, outcome,
    actions:actions.map(a => a.kind + (a.key ? ' ' + a.key : ''))});
  let actions = await client.preview(demo(1), 'KAN', verified);
  step('Billing report previewed', 'waiting for approval', actions);
  try { await client.sync(demo(1), 'KAN', verified, actions, null); }
  catch (error) { step('sending without approval tried', 'refused: no approval'); }
  const created = await client.sync(demo(1), 'KAN', verified, actions, {create:true, notify:true});
  step('creating and notifying approved', 'created ' + created[0]);
  actions = await client.preview(demo(1), 'KAN', verified);
  step('same report previewed again', actions.length ? 'has actions' : 'no action', actions);
  actions = await client.preview(demo(2, true), 'KAN', verified);
  const resolved = await client.sync(demo(2, true), 'KAN', verified, actions, {update:true});
  step('fixed analysis, update approved', 'updated ' + resolved[0], actions);
  actions = await client.preview(demo(2, true), 'KAN', verified);
  step('same clean analysis previewed again', actions.length ? 'has actions' : 'no action', actions);
  const final = issues[0].fields;
  return {version:1, sent:0, steps, requests:calls.length, writes:calls.filter(c => !c.startsWith('GET') && !c.includes('search')).length,
    transitions:calls.filter(c => c.includes('transitions')).length,
    final:{summary:final.summary, labels:final.labels, status:final.status},
    approvals:{create:'creating a card and notifying by the notification scheme of the project', update:'card title and labels',
      transition:'none: the client has no workflow transition'}};
}

module.exports = { rehearse };

if (require.main === module) {
  rehearse().then(result => {
    for (const s of result.steps) console.log(`  ${s.outcome.padEnd(22)} · ${s.note}`);
    console.log(`Final state · ${result.final.summary} · status ${result.final.status} · transitions ${result.transitions} · sent ${result.sent}`);
    const out = path.join(__dirname, '..', '..', 'lab-local', 'kan-rehearsal.json');
    fs.mkdirSync(path.dirname(out), {recursive:true});
    fs.writeFileSync(out, JSON.stringify(result, null, 1) + '\n');
  });
}
