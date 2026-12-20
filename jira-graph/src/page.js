import { requestTeamworkGraph, requestJira, view, rovo } from '@forge/bridge';
import { identity, jiraClient } from './alerts.cjs';
import { openAgent } from './open-agent.cjs';
import { linkedTeams, impactRows, teamMatch, verifyCatalog } from './graph';

const el = id => document.getElementById(id);
el('adr-open').onclick = async () => {
  el('adr-open').disabled = true;
  el('adr-status').textContent = 'Rovo erişimi kontrol ediliyor…';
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
    add(card, 'strong', group.risk + ' · ' + (group.team || 'Ekip bilinmiyor') + ' · ' + group.priority + '/100');
    for (const row of group.services) add(card,'p',row.service + ' · ' + row.evidence.join(' / '));
  }
  let eligible = false;
  try {
    identity(report,'KAN');
    eligible = report.alerts.teams.every(t => t.teamAri) &&
      (report.alerts.teams.length > 0 || report.result === 'PASSED');
  } catch { /* Local reports are preview only. */ }
  el('alert-info').textContent = eligible
    ? 'Önizleme takım bağlantılarını ve KAN kayıtlarını kontrol eder. Uygulama seçilen rapordaki etki özetini Jira’ya yazar.'
    : 'Yerel önizleme · Gönderim için pilot PR bilgisi ve doğrulanabilir takım kimlikleri gerekir.';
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
    el('alert-status').textContent = 'KAN kayıtları kontrol ediliyor…';
    const verified = snapshot.alerts.teams.length
      ? await verifyCatalog(context, {review:{teams:snapshot.alerts.teams}}, requestTeamworkGraph)
      : new Map();
    if (apply) {
      // Pressing apply after the listed preview is the approval for exactly these kinds of change.
      const keys = await client.sync(snapshot, project, verified, expected, {create:true, notify:true, update:true});
      el('alert-status').textContent = 'Jira güncellendi · ' + keys.join(', ');
    } else {
      proposal = await client.preview(snapshot, project, verified);
      el('alert-status').textContent = proposal.length ? 'Onay bekleyen işlem · ' + proposal.length : 'Değişiklik gerekmiyor.';
      for (const action of proposal) {
        const title = {create:'Oluştur',update:'Güncelle',resolve:'Çözüldü olarak işaretle'}[action.kind];
        add(el('changes'),'p',title + ' · ' + (action.key || 'KAN') + ' · ' + action.fields.summary);
      }
      if (proposal.some(action => action.kind === 'create')) {
        add(el('changes'),'p','Yeni kartlar KAN projesinin bildirim şemasına göre bildirim gönderir. İş akışı durumu değişmez.');
      }
      el('apply-alerts').hidden = !proposal.length;
    }
  } catch (error) {
    el('alert-status').textContent = 'İşlem durdu. Yeniden önizleyin. ' + error.message;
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
    el('message').textContent = rows.length ? rows.length + ' tüketici servis · İnceleme önceliğine göre'
      : report.findings.length ? 'Servis etkisi belirlenemedi.' : 'Sözleşme ihlali bulunamadı.';
    if (report.architecture) {
      const {before, after, introduced, resolved, existing} = report.architecture;
      const card = add(el('rows'), 'article', '');
      const score = snapshot => snapshot.score === null ? 'Ölçülemedi' : snapshot.score + '/100';
      add(card, 'strong', 'Mimari uyum · ' + (before ? score(before) + ' → ' : '') + score(after));
      add(card, 'small', after.dependencies + ' bağlantı · ' + after.noncompliant + ' uyumsuz');
      if (before) add(card, 'p', introduced.length + ' yeni · ' + existing + ' mevcut · ' + resolved.length + ' çözülen ihlal');
      const labels = {layer:'Katman ihlali', forbidden:'Yasaklı bağımlılık', cycle:'Döngü', unmapped:'Tanımsız servis'};
      for (const item of introduced ?? after.violations) {
        const evidence = item.evidence[0];
        const site = evidence.caller ?? evidence.subscriber;
        add(card, 'p', labels[item.rule] + ' · ' + item.path.join(' → ') + ' · ' + (item.kind || 'event') + ' · ' + item.topic);
        add(card, 'small', site.file + ':' + site.line);
      }
      for (const db of after.databases || []) {
        if (db.services.length < 2) continue;
        add(card, 'p', 'Ortak PostgreSQL · ' + db.services.join(', '));
        for (const site of db.evidence) add(card, 'small', site.file + ':' + site.line);
      }
    }
    for (const source of report.review.sources || []) {
      const match = teamMatch(source, teams);
      const card = add(el('rows'), 'article', '');
      add(card, 'strong', 'Kaynak · ' + source.service);
      add(card, 'small', match.team + ' · ' + (directory ? match.status : 'Katalog · Sorgulanmadı'));
    }
    for (const row of rows) {
      const card = add(el('rows'), 'article', '');
      add(card, 'strong', row.service + ' · ' + row.score + '/100');
      add(card, 'small', row.team + ' · ' + (directory ? row.status : 'Katalog · Sorgulanmadı'));
      add(card, 'p', row.degree === 1 ? 'Doğrudan etki' : 'Olası etki · ' + row.degree + '. derece');
      for (const path of row.paths) add(card, 'p', path);
    }
  } catch {
    el('rows').replaceChildren();
    el('check').hidden = true;
    el('message').textContent = 'Katalogla üretilmiş bir ArchGuard JSON raporu seçin.';
  }
}

async function checkTeams(byCatalog, input = report) {
  el('import').disabled = true;
  el('lookup').disabled = el('verify').disabled = el('file').disabled = el('load').disabled = true;
  directory = null;
  el('teams').replaceChildren();
  el('directory').hidden = true;
  el('status').textContent = 'Proje ekipleri sorgulanıyor…';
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
      + (byCatalog ? ' · Doğrulanan katalog ekibi ' : ' · Görülebilen ekip sayısı ') + directory.size;
  } catch (error) {
    el('status').textContent = 'Ekipler doğrulanamadı. ' + error.message;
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
  el('status').textContent = 'Henüz sorgu yapılmadı.';
  render();
  el('message').textContent = '';
  el('load').disabled = el('lookup').disabled = el('import').disabled = el('file').disabled = true;
  try {
    report = JSON.parse(await read());
    if (!report) throw Error();
    render();
  } catch {
    el('message').textContent = 'JSON dosyası okunamadı.';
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
