// Pilot routing is limited to one Jira project and one Bitbucket repository.
const repo = 'archguard-ai-pilot/archguard-ai';
const teamPattern = /^ari:cloud:identity::team\/([a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12})$/;
const positive = n => Number.isSafeInteger(n) && n > 0;
const plain = value => typeof value === 'string' && value.length > 0 && value.length <= 500 &&
  !/[\x00-\x1f\x7f]/.test(value);
const marker = 'archguard-blast';

function identity(report, project) {
  const pr = report?.pullRequest;
  if (project !== 'KAN' || report?.version !== 1 || pr?.repo !== repo ||
      !positive(pr.build) || !(positive(pr.number) || (pr.number === 0 && pr.demo === true)) ||
      !['PASSED', 'FAILED'].includes(report.result) || !Array.isArray(report.findings) ||
      !Array.isArray(report.alerts?.teams)) throw Error('A valid pilot PR report is needed for KAN.');
  return pr.number === 0 ? 'ag-pilot-demo-86' : 'ag-pilot-pr-' + pr.number;
}

function issueFields(report, group, id, label) {
  const {number, build} = report.pullRequest;
  const risk = group.priority >= 80 ? 'P1' : group.priority >= 50 ? 'P2' : 'P3';
  if (!plain(group.team) || group.team.length > 80 || !positive(group.priority) || group.priority > 100 ||
      !Array.isArray(group.services) || !group.services.length || group.risk !== risk) {
    throw Error('Missing or invalid team priority.');
  }
  const heading = number ? 'PR #' + number : 'TEST 8.6';
  const summary = '[ArchGuard] ' + heading + ' · ' + group.team + ' · ' + risk + ' · Impact analysis';
  const lines = [group.team + ' · ' + group.priority + '/100 · ' + risk,
    number ? 'https://bitbucket.org/' + repo + '/pull-requests/' + number : 'Pilot check · Not a real pull request.',
    'Analysis #' + build];
  for (const row of group.services) {
    if (!plain(row.service) || !Array.isArray(row.evidence) || !row.evidence.length ||
        !row.evidence.every(plain)) throw Error('Missing service evidence.');
    lines.push(row.service + ' · ' + row.evidence.join(' / '));
  }
  if (lines.join('').length > 12000) throw Error('The alert is over the pilot size limit.');
  const description = {type:'doc', version:1, content:lines.map(text =>
    ({type:'paragraph', content:[{type:'text', text}]}))};
  return {summary, description, labels:[marker, label, 'ag-team-' + id, recordKey(number, id),
    'ag-build-' + build, 'ag-' + risk]};
}

// 12.3.4: a stable record id from repository (fixed for the pilot), PR and team. The same three always
// name the same Jira record, whichever worker, retry or analysis build produces it.
function recordKey(number, team) {
  return 'ag-rec-' + (number || 'demo') + '-' + team;
}

// Shared bookkeeping for workers that write the same PR: one holder at a time, the ids it created
// (so a lagging search index cannot hide them), and writes whose outcome is unknown.
function memoryLedger(recent = new Map()) {
  const holders = new Set(), unknown = new Map();
  return {
    acquire(label) {
      if (holders.has(label)) throw Error('Another worker is processing this PR.');
      holders.add(label);
      return () => holders.delete(label);
    },
    known: label => recent.get(label) || new Set(),
    remember(label, id) {
      if (!recent.has(label)) recent.set(label, new Set());
      recent.get(label).add(id);
    },
    unknown: label => unknown.get(label) || [],
    markUnknown(label, key) { unknown.set(label, [...(unknown.get(label) || []), key]); },
    settle(label, key) { unknown.set(label, (unknown.get(label) || []).filter(k => k !== key)); },
  };
}

function plan(report, project, verified, issues) {
  const label = identity(report, project);
  const {build} = report.pullRequest;
  const clean = report.result === 'PASSED';
  const groups = report.alerts.teams;
  if (report.pullRequest.number === 0 && (groups.length > 1 ||
      groups.some(group => group.team !== 'Billing'))) throw Error('The test is only for the Billing team.');
  if (clean && (groups.length || report.findings.length || report.architecture?.introduced?.length ||
      report.alerts.unassessed?.length || report.alerts.uncatalogued?.length)) {
    throw Error('Inconsistent clean report. No records were changed.');
  }
  const previous = new Map();
  for (const issue of issues) {
    const {labels, summary} = issue.fields;
    const teams = labels.filter(l => l.startsWith('ag-team-'));
    const builds = labels.filter(l => /^ag-build-\d+$/.test(l));
    const id = teams[0]?.slice(8);
    if (!/^KAN-\d+$/.test(issue.key) || !labels.includes(label) || !labels.includes(marker) ||
        !summary.startsWith('[ArchGuard] ') || teams.length !== 1 || builds.length !== 1 ||
        !teamPattern.test('ari:cloud:identity::team/' + id) || previous.has(id)) {
      throw Error('The existing Jira records are ambiguous. Review them by hand.');
    }
    const last = Number(builds[0].slice(9));
    if (!positive(last) || last > build) throw Error('The Jira record is newer than this analysis.');
    previous.set(id, {issue, last});
  }
  const actions = [], seen = new Set();
  for (const group of groups) {
    const id = teamPattern.exec(group.teamAri)?.[1];
    if (!id || seen.has(id) || !verified.has(group.teamAri)) throw Error('The team id could not be verified.');
    seen.add(id);
    const prev = previous.get(id);
    const fields = issueFields(report, group, id, label);
    if (prev?.last === build) continue;
    if (prev) fields.labels.push(...prev.issue.fields.labels.filter(l => !l.startsWith('ag-') && l !== marker));
    actions.push({kind:prev ? 'update' : 'create', key:prev?.issue.key, fields});
  }
  // Partial or failed analysis cannot prove that previous exposure has ended.
  if (clean) for (const {issue, last} of previous.values()) {
    if (last === build) continue;
    const labels = issue.fields.labels.filter(l => !l.startsWith('ag-build-'));
    labels.push('ag-build-' + build);
    if (!labels.includes('ag-resolved')) labels.push('ag-resolved');
    actions.push({kind:'resolve', key:issue.key, fields:{labels,
      summary:issue.fields.summary.replace(/ · (?:Impact analysis|Etki analizi)$/, ' · Resolved')}});
  }
  return actions;
}

function jiraClient(request, recent = new Map(), beforeWrite = async () => {}, ledger = memoryLedger(recent)) {
  async function api(path, method = 'GET', body) {
    const response = await request('/rest/api/3/' + path, {method,
      headers:{Accept:'application/json','Content-Type':'application/json'},
      ...(body && {body:JSON.stringify(body)})});
    if (!response.ok) throw Error('Jira ' + method + ' · HTTP ' + response.status);
    return response.status === 204 ? null : response.json();
  }
  async function preview(report, project, verified) {
    const label = identity(report, project);
    const known = [...ledger.known(label)];
    const query = await api('search/jql', 'POST', {
      jql:'project = KAN AND labels = "' + marker + '" AND labels = "' + label + '"',
      fields:['summary','labels'], maxResults:25, ...(known.length && {reconcileIssues:known})
    });
    if (!Array.isArray(query.issues) || query.nextPageToken || query.isLast === false ||
        query.issues.length >= 25 || known.some(id => !query.issues.some(issue => Number(issue.id) === id))) {
      throw Error('The Jira index is not up to date yet, or results are missing. Check again.');
    }
    // A create whose answer never came back: find that record before anything else is written.
    for (const key of ledger.unknown(label)) {
      const found = query.issues.find(issue => issue.fields.labels.includes(key));
      if (!found) throw Error('The outcome of the earlier create is unknown and the record is not visible yet. ' +
        'It was not created again; retry when the Jira index is up to date.');
      ledger.remember(label, Number(found.id));
      ledger.settle(label, key);
    }
    return plan(report, project, verified, query.issues);
  }
  async function sync(report, project, verified, expected, approvals = null) {
    const label = identity(report, project);
    const release = ledger.acquire(label);
    try {
      const actions = await preview(report, project, verified);
      if (JSON.stringify(actions) !== JSON.stringify(expected)) throw Error('The plan changed. Refresh the preview.');
      // 12.3.5: creating a card (which notifies by the project's scheme) and changing one are separate
      // approvals; there is no workflow transition anywhere in this client.
      const missing = new Set();
      for (const action of actions) {
        if (action.kind === 'create' && !(approvals?.create && approvals?.notify)) missing.add('creating and notifying');
        if (action.kind !== 'create' && !approvals?.update) missing.add('updating');
      }
      if (missing.size) throw Error('Approval needed: ' + [...missing].join(', ') + '.');
      let issueType;
      if (actions.some(a => a.kind === 'create')) {
        const info = await api('project/KAN');
        issueType = info.issueTypes?.find(t => !t.subtask && /^(task|görev)$/iu.test(t.name));
        if (!issueType?.id) throw Error('The Task work type was not found in the KAN project.');
      }
      const keys = [];
      for (const action of actions) {
        await beforeWrite(action);
        if (action.kind === 'create') {
          const key = action.fields.labels.find(l => l.startsWith('ag-rec-'));
          ledger.markUnknown(label, key);
          const result = await api('issue', 'POST', {fields:{...action.fields,
            project:{key:project}, issuetype:{id:issueType.id}}});
          if (!positive(Number(result.id)) || !/^KAN-\d+$/.test(result.key)) throw Error('The record could not be verified.');
          ledger.remember(label, Number(result.id));
          ledger.settle(label, key);
          keys.push(result.key);
        } else {
          await api('issue/' + action.key, 'PUT', {fields:action.fields});
          keys.push(action.key);
        }
      }
      return keys;
    } finally {
      release();
    }
  }
  return {preview, sync};
}

module.exports = {identity, plan, jiraClient, memoryLedger, recordKey};
