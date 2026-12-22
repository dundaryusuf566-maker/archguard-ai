import { requestTeamworkGraph, requestJira, view, rovo } from '@forge/bridge';
import { identity, jiraClient } from './alerts.cjs';
import { openAgent } from './open-agent.cjs';
import { linkedTeams, impactRows, teamMatch, verifyCatalog } from './graph';

const el = id => document.getElementById(id);
el('adr-open').onclick = async () => {
  el('adr-open').disabled = true;
  el('adr-status').textContent = 'Checking Rovo access…';
  try {
    el('adr-status').textContent = await openAgent(rovo);
  } finally {
    el('adr-open').disabled = false;
  }
};
let directory = null;
let report = null;
const client = jiraClient(requestJira);
let proposal;
function clearPlan() {
  proposal = null;
  el('apply-alerts').hidden = true;
  el('changes').replaceChildren();
  el('alert-status').textContent = '';
}
function renderAlerts() {
  clearPlan();
  el('alerts').hidden = true;
  el('alert-rows').replaceChildren();
  if (!Array.isArray(report?.alerts?.teams)) return;
  for (const group of report.alerts.teams) {
    const card = add(el('alert-rows'), 'article', '');
    add(card, 'strong', group.risk + ' · ' + (group.team || 'Unknown team') + ' · ' + group.priority + '/100');
    for (const row of group.services) add(card,'p',row.service + ' · ' + row.evidence.join(' / '));
  }
  let eligible = false;
  try {
    identity(report,'KAN');
    eligible = report.alerts.teams.every(t => t.teamAri) &&
      (report.alerts.teams.length > 0 || report.result === 'PASSED');
  } catch { /* Local reports are preview only. */ }
  el('alert-info').textContent = eligible
    ? 'The preview checks the team links and the KAN records. Applying writes the impact summary of the selected report to Jira.'
    : 'Local preview · Sending needs the pilot PR details and team ids that can be verified.';
  el('preview-alerts').hidden = !eligible;
  el('alerts').hidden = false;
}

async function processAlerts(apply) {
  const snapshot = report, expected = proposal;
  clearPlan();
  if (apply && !expected) return;
  const controls = ['file','import','verify','load','lookup','preview-alerts','apply-alerts'];
  for (const id of controls) el(id).disabled = true;
  try {
    const context = await view.getContext();
    const project = context.extension.project.key;
    identity(snapshot, project);
    el('alert-status').textContent = 'Checking the KAN records…';
    const verified = snapshot.alerts.teams.length
      ? await verifyCatalog(context, {review:{teams:snapshot.alerts.teams}}, requestTeamworkGraph)
      : new Map();
    if (apply) {
      // Pressing apply after the listed preview is the approval for exactly these kinds of change.
      const keys = await client.sync(snapshot, project, verified, expected, {create:true, notify:true, update:true});
      el('alert-status').textContent = 'Jira updated · ' + keys.join(', ');
    } else {
      proposal = await client.preview(snapshot, project, verified);
      el('alert-status').textContent = proposal.length ? 'Actions waiting for approval · ' + proposal.length : 'No change is needed.';
      for (const action of proposal) {
        const title = {create:'Create',update:'Update',resolve:'Mark as resolved'}[action.kind];
        add(el('changes'),'p',title + ' · ' + (action.key || 'KAN') + ' · ' + action.fields.summary);
      }
      if (proposal.some(action => action.kind === 'create')) {
        add(el('changes'),'p','New cards send notifications by the KAN project’s notification scheme. The workflow status does not change.');
      }
      el('apply-alerts').hidden = !proposal.length;
    }
  } catch (error) {
    el('alert-status').textContent = 'Stopped. Preview again. ' + error.message;
  } finally {
    for (const id of controls) el(id).disabled = false;
  }
}
el('preview-alerts').onclick = () => processAlerts(false);
el('apply-alerts').onclick = () => processAlerts(true);
function add(parent, tag, text) {
  const node = document.createElement(tag);
  node.textContent = text;
  parent.append(node);
  return node;
}
function render() {
  clearPlan();
  el('alerts').hidden = true;
  el('rows').replaceChildren();
  el('check').hidden = true;
  if (!report) return;
  try {
    const teams = directory || new Map();
    const rows = impactRows(report, teams);
    renderAlerts();
    el('check').hidden = ![...(report.review.sources || []), ...report.review.teams].some(t => t.teamAri);
    el('message').textContent = rows.length ? rows.length + (rows.length === 1 ? ' consumer service' : ' consumer services') + ' · By review priority'
      : report.findings.length ? 'The service impact could not be determined.' : 'No contract violation found.';
    if (report.architecture) {
      const {before, after, introduced, resolved, existing} = report.architecture;
      const card = add(el('rows'), 'article', '');
      const score = snapshot => snapshot.score === null ? 'Not measurable' : snapshot.score + '/100';
      add(card, 'strong', 'Architecture compliance · ' + (before ? score(before) + ' → ' : '') + score(after));
      add(card, 'small', after.dependencies + ' dependencies · ' + after.noncompliant + ' noncompliant');
      if (before) add(card, 'p', introduced.length + ' new · ' + existing + ' existing · ' + resolved.length + ' resolved violations');
      const labels = {layer:'Layer violation', forbidden:'Forbidden dependency', cycle:'Cycle', unmapped:'Undefined service'};
      for (const item of introduced ?? after.violations) {
        const evidence = item.evidence[0];
        const site = evidence.caller ?? evidence.subscriber;
        add(card, 'p', labels[item.rule] + ' · ' + item.path.join(' → ') + ' · ' + (item.kind || 'event') + ' · ' + item.topic);
        add(card, 'small', site.file + ':' + site.line);
      }
      for (const db of after.databases || []) {
        if (db.services.length < 2) continue;
        add(card, 'p', 'Shared PostgreSQL · ' + db.services.join(', '));
        for (const site of db.evidence) add(card, 'small', site.file + ':' + site.line);
      }
    }
    for (const source of report.review.sources || []) {
      const match = teamMatch(source, teams);
      const card = add(el('rows'), 'article', '');
      add(card, 'strong', 'Source · ' + source.service);
      add(card, 'small', match.team + ' · ' + (directory ? match.status : 'Catalog · Not queried'));
    }
    for (const row of rows) {
      const card = add(el('rows'), 'article', '');
      add(card, 'strong', row.service + ' · ' + row.score + '/100');
      add(card, 'small', row.team + ' · ' + (directory ? row.status : 'Catalog · Not queried'));
      add(card, 'p', row.degree === 1 ? 'Direct impact' : 'Possible impact · degree ' + row.degree);
      for (const path of row.paths) add(card, 'p', path);
    }
  } catch {
    el('rows').replaceChildren();
    el('check').hidden = true;
    el('message').textContent = 'Choose an ArchGuard JSON report made with a catalog.';
  }
}

async function checkTeams(byCatalog, input = report) {
  el('import').disabled = true;
  el('lookup').disabled = el('verify').disabled = el('file').disabled = el('load').disabled = true;
  directory = null;
  el('teams').replaceChildren();
  el('directory').hidden = true;
  el('status').textContent = 'Querying the project teams…';
  render();
  try {
    const context = await view.getContext();
    directory = byCatalog ? await verifyCatalog(context, input, requestTeamworkGraph)
      : await linkedTeams(context, requestTeamworkGraph);
    for (const [id, name] of directory) {
      const li = add(el('teams'), 'li', name === id ? '' : name + ' · ');
      add(li, 'code', id);
    }
    el('directory').hidden = !directory.size;
    el('status').textContent = context.extension.project.key
      + (byCatalog ? ' · Verified catalog teams ' : ' · Visible teams ') + directory.size;
  } catch (error) {
    el('status').textContent = 'The teams could not be verified. ' + error.message;
  } finally {
    render();
    el('import').disabled = false;
    el('lookup').disabled = el('verify').disabled = el('file').disabled = el('load').disabled = false;
  }
}
el('load').onclick = () => checkTeams(false);
el('verify').onclick = () => checkTeams(true);
el('lookup').onclick = () => {
  const teams = el('manual').querySelector('textarea').value.trim().split(/\s+/)
    .filter(Boolean).map(teamAri => ({teamAri}));
  return checkTeams(true, {review:{teams}});
};

async function loadReport(read) {
  report = null;
  directory = null;
  el('teams').replaceChildren();
  el('directory').hidden = true;
  el('status').textContent = 'No query yet.';
  render();
  el('message').textContent = '';
  el('load').disabled = el('lookup').disabled = el('import').disabled = el('file').disabled = true;
  try {
    report = JSON.parse(await read());
    if (!report) throw Error();
    render();
  } catch {
    el('message').textContent = 'The JSON file could not be read.';
  } finally {
    el('load').disabled = el('lookup').disabled = el('import').disabled = el('file').disabled = false;
  }
}
el('file').onchange = () => {
  const file = el('file').files[0];
  if (file) return loadReport(() => file.text());
};
el('import').onclick = () => {
  el('file').value = '';
  return loadReport(() => el('json').value);
};
