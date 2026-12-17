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
      !Array.isArray(report.alerts?.teams)) throw Error('KAN için geçerli bir pilot PR raporu gerekli.');
  return pr.number === 0 ? 'ag-pilot-demo-86' : 'ag-pilot-pr-' + pr.number;
}

function issueFields(report, group, id, label) {
  const {number, build} = report.pullRequest;
  const risk = group.priority >= 80 ? 'P1' : group.priority >= 50 ? 'P2' : 'P3';
  if (!plain(group.team) || group.team.length > 80 || !positive(group.priority) || group.priority > 100 ||
      !Array.isArray(group.services) || !group.services.length || group.risk !== risk) {
    throw Error('Eksik veya geçersiz takım önceliği.');
  }
  const heading = number ? 'PR #' + number : 'TEST 8.6';
  const summary = '[ArchGuard] ' + heading + ' · ' + group.team + ' · ' + risk + ' · Etki analizi';
  const lines = [group.team + ' · ' + group.priority + '/100 · ' + risk,
    number ? 'https://bitbucket.org/' + repo + '/pull-requests/' + number : 'Pilot doğrulaması · Gerçek PR değildir.',
    'Analiz #' + build];
  for (const row of group.services) {
    if (!plain(row.service) || !Array.isArray(row.evidence) || !row.evidence.length ||
        !row.evidence.every(plain)) throw Error('Eksik servis kanıtı.');
    lines.push(row.service + ' · ' + row.evidence.join(' / '));
  }
  if (lines.join('').length > 12000) throw Error('Uyarı pilot boyut sınırını aşıyor.');
  const description = {type:'doc', version:1, content:lines.map(text =>
    ({type:'paragraph', content:[{type:'text', text}]}))};
  return {summary, description, labels:[marker, label, 'ag-team-' + id, 'ag-build-' + build, 'ag-' + risk]};
}

function plan(report, project, verified, issues) {
  const label = identity(report, project);
  const {build} = report.pullRequest;
  const clean = report.result === 'PASSED';
  const groups = report.alerts.teams;
  if (report.pullRequest.number === 0 && (groups.length > 1 ||
      groups.some(group => group.team !== 'Billing'))) throw Error('Test yalnızca Billing takımı içindir.');
  if (clean && (groups.length || report.findings.length || report.architecture?.introduced?.length ||
      report.alerts.unassessed?.length || report.alerts.uncatalogued?.length)) {
    throw Error('Tutarsız temiz rapor. Kayıtlar değiştirilmedi.');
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
      throw Error('Mevcut Jira kayıtları belirsiz. Elle inceleyin.');
    }
    const last = Number(builds[0].slice(9));
    if (!positive(last) || last > build) throw Error('Jira kaydı bu analizden daha yeni.');
    previous.set(id, {issue, last});
  }
  const actions = [], seen = new Set();
  for (const group of groups) {
    const id = teamPattern.exec(group.teamAri)?.[1];
    if (!id || seen.has(id) || !verified.has(group.teamAri)) throw Error('Takım kimliği doğrulanamadı.');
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
      summary:issue.fields.summary.replace(/ · Etki analizi$/, ' · Çözüldü')}});
  }
  return actions;
}

function jiraClient(request, recent = new Map(), beforeWrite = async () => {}) {
  const pending = new Set();
  async function api(path, method = 'GET', body) {
    const response = await request('/rest/api/3/' + path, {method,
      headers:{Accept:'application/json','Content-Type':'application/json'},
      ...(body && {body:JSON.stringify(body)})});
    if (!response.ok) throw Error('Jira ' + method + ' · HTTP ' + response.status);
    return response.status === 204 ? null : response.json();
  }
  async function preview(report, project, verified) {
    const label = identity(report, project);
    const query = await api('search/jql', 'POST', {
      jql:'project = KAN AND labels = "' + marker + '" AND labels = "' + label + '"',
      fields:['summary','labels'], maxResults:25, ...(recent.has(label) && {reconcileIssues:[...recent.get(label)]})
    });
    if (!Array.isArray(query.issues) || query.nextPageToken || query.isLast === false ||
        query.issues.length >= 25 || [...(recent.get(label) || [])].some(id =>
          !query.issues.some(issue => Number(issue.id) === id))) {
      throw Error('Jira dizini henüz güncel değil veya sonuçlar eksik. Tekrar kontrol edin.');
    }
    return plan(report, project, verified, query.issues);
  }
  async function sync(report, project, verified, expected) {
    const label = identity(report, project);
    if (pending.has(label)) throw Error('Bu PR zaten işleniyor.');
    pending.add(label);
    try {
      const actions = await preview(report, project, verified);
      if (JSON.stringify(actions) !== JSON.stringify(expected)) throw Error('Plan değişti. Önizlemeyi yenileyin.');
      let issueType;
      if (actions.some(a => a.kind === 'create')) {
        const info = await api('project/KAN');
        issueType = info.issueTypes?.find(t => !t.subtask && /^(task|görev)$/iu.test(t.name));
        if (!issueType?.id) throw Error('KAN projesinde Görev iş türü bulunamadı.');
      }
      const keys = [];
      for (const action of actions) {
        await beforeWrite(action);
        if (action.kind === 'create') {
          const result = await api('issue', 'POST', {fields:{...action.fields,
            project:{key:project}, issuetype:{id:issueType.id}}});
          if (!positive(Number(result.id)) || !/^KAN-\d+$/.test(result.key)) throw Error('Kayıt doğrulanamadı.');
          if (!recent.has(label)) recent.set(label, new Set());
          recent.get(label).add(Number(result.id));
          keys.push(result.key);
        } else {
          await api('issue/' + action.key, 'PUT', {fields:action.fields});
          keys.push(action.key);
        }
      }
      return keys;
    } finally {
      pending.delete(label);
    }
  }
  return {preview, sync};
}

module.exports = {identity, plan, jiraClient};
