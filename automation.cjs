// Trusted checkout only. Never run this worker from a PR-controlled pipeline.
const fs = require('node:fs');
const path = require('node:path');
const {execFileSync} = require('node:child_process');
const {jiraClient, identity, memoryLedger} = require('./jira-graph/src/alerts.cjs');

const repo = 'archguard-ai-pilot/archguard-ai';
const origin = 'https://bitbucket.org/' + repo + '.git';
const site = 'ea424bf8-af77-473d-87c4-7a4d9314e33b';
const home = path.join(__dirname, 'lab-local');
const positive = n => Number.isSafeInteger(n) && n > 0;
const sha = s => typeof s === 'string' && /^[0-9a-f]{40}$/.test(s);
const check = (ok, message) => { if (!ok) throw Error(message); };

function pullIdentity(pull) {
  if (!positive(pull?.id) || pull.state !== 'OPEN' || pull.destination?.branch?.name !== 'main' ||
      [pull.source, pull.destination].some(side => side?.repository?.full_name !== repo ||
        !sha(side?.commit?.hash))) return null;
  return {number:pull.id, head:pull.source.commit.hash, base:pull.destination.commit.hash};
}

function selectBuild(pr, reports) {
  const prefix = 'https://bitbucket.org/' + repo + '/pipelines/results/';
  const matches = [];
  for (const r of reports) {
    if (r.reporter !== 'ArchGuard AI' || r.title !== 'ArchGuard AI · PR #' + pr.number ||
        typeof r.link !== 'string' || !r.link.startsWith(prefix)) continue;
    const build = Number(r.link.slice(prefix.length));
    if (positive(build) && r.link === prefix + build) matches.push({...r,build});
  }
  matches.sort((a,b) => b.build - a.build);
  const latest = matches[0];
  if (!latest || matches[1]?.build === latest.build ||
      !['FAILED','PASSED'].includes(latest.result) ||
      !latest.details?.startsWith('AG87 ' + pr.base + ' ' + pr.head + '\n')) return null;
  return {...pr,build:latest.build,result:latest.result};
}

function analyze(job, {gitDir, catalog, output, python = 'python', pythonRoot, javaRoot, csharpRoot, rustRoot, apiRoot}) {
  const env = {BITBUCKET_PR_ID:String(job.number), BITBUCKET_BUILD_NUMBER:String(job.build),
    BITBUCKET_REPO_FULL_NAME:repo, PYTHONIOENCODING:'utf-8', PYTHONUTF8:'1'};
  for (const name of ['PATH','SystemRoot','TEMP','TMP','HOME','USERPROFILE','PATHEXT','LOCALAPPDATA','JAVA_HOME']) {
    if (process.env[name]) env[name] = process.env[name];
  }
  const args = ['archguard.py','pr','--repo',gitDir,'--base',job.base,'--head',job.head,
    '--consumers','examples/consumers','--producers','examples/producers',
    '--catalog',catalog,'--architecture','examples/architecture.json','--json-out',output];
  check(!fs.existsSync(output),'The analysis output already exists.');
  if (apiRoot) args.push('--api-root', apiRoot);
  if (rustRoot) args.push('--rust-root', rustRoot);
  if (csharpRoot) args.push('--csharp-root', csharpRoot);
  if (javaRoot) args.push('--java-root', javaRoot);
  if (pythonRoot) args.push('--python-root', pythonRoot);
  const run = require('node:child_process').spawnSync(python,args,
    {cwd:__dirname,env,timeout:120000,windowsHide:true});
  check([0,1].includes(run.status),'The source analysis could not be completed.');
  const report = JSON.parse(fs.readFileSync(output,'utf8'));
  check(report.result === (run.status ? 'FAILED' : 'PASSED'), 'The analysis result is inconsistent.');
  return report;
}

async function processBuild(job, ctx) {
  const {state, approved, persist, current, apply} = ctx;
  const id = String(job.number);
  check(positive(job.number) && positive(job.build) && sha(job.head) && sha(job.base), 'The PR id is invalid.');
  const prev = state.processed[id];
  if (prev && prev.build >= job.build) return {status:'skipped'};
  // A write whose answer never came: only the same PR may continue, and an unknown create is first
  // looked up by its stable record label (12.3.4). Anything else stays stopped for a person.
  check(!state.inflight || (state.inflight.pr === job.number && (state.inflight.kind !== 'create' || state.inflight.rec)),
    'The earlier write is unclear. Compare Jira with the local record.');
  const report = await ctx.analyze(job);
  const label = identity(report,'KAN');
  check(report.head === job.head && report.base === job.base && report.result === job.result &&
    report.pullRequest.number === job.number && report.pullRequest.build === job.build &&
    Array.isArray(report.architecture?.introduced) &&
    Boolean(report.findings.length || report.architecture.introduced.length) === (job.result === 'FAILED'),
    'The commit, PR, build or result does not match.');
  const {teams,uncatalogued,unassessed} = report.alerts;
  check(!uncatalogued.length && !unassessed.length && teams.length <= 5 &&
    (job.result === 'PASSED' || teams.length), 'Eksik etki analizi. Elle inceleyin.');
  const recent = new Map([[label,new Set(prev?.ids || [])]]);
  const ledger = memoryLedger(recent);
  if (state.inflight?.kind === 'create') ledger.markUnknown(label, state.inflight.rec);
  const client = jiraClient(ctx.jira, recent, async action => {
    check(await current(job), 'The PR was updated. Stopped.');
    state.inflight = {pr:job.number,build:job.build,kind:action.kind,key:action.key,
      rec:action.fields.labels.find(l=>l.startsWith('ag-rec-'))};
    persist();
  }, ledger);
  const actions = await client.preview(report,'KAN',approved);
  for (const action of actions) {
    const team = action.fields.labels.find(l=>l.startsWith('ag-team-')).slice(8);
    check(approved.has('ari:cloud:identity::team/' + team), 'The target team is not on the allowlist.');
  }
  const changes = actions.map(a=>({action:a.kind,summary:a.fields.summary,key:a.key}));
  if (!apply) return {status:'preview',changes};
  check(await current(job), 'The PR is no longer current.');
  const keys = actions.length ? await client.sync(report,'KAN',approved,actions,ctx.approvals) : [];
  state.processed[id] = {build:job.build,head:job.head,ids:[...recent.get(label)]};
  state.inflight = null;
  persist();
  return {status:'processed',keys,changes};
}

function reserve(state, limit, persist) {
  check(positive(limit) && Number.isSafeInteger(state.requests) && state.requests >= 0 &&
    state.requests + 1 < limit * 0.75, 'The local request budget is at its 75% limit or invalid.');
  state.requests++;
  persist();
}

module.exports = {pullIdentity,selectBuild,analyze,processBuild,reserve};

async function main() {
  const flags = process.argv.slice(2);
  check(flags.every(s=>['--watch','--apply'].includes(s)), 'Options: --watch --apply');
  const apply = flags.includes('--apply');
  const config = JSON.parse(fs.readFileSync(path.join(home,'automation.json'),'utf8'));
  check(config.repo === repo && config.project === 'KAN' && config.cloudId === site &&
    Array.isArray(config.teams) && config.teams.length > 0 && config.teams.length <= 5 &&
    (!apply || config.enableWrites === true), 'The pilot settings or the write permission is missing.');
  // 12.3.5: card creation (with the notifications it sends) and card updates are approved separately.
  const approvals = config.approvals || {};
  check(!apply || ['create','notify','update'].every(k => approvals[k] === undefined || typeof approvals[k] === 'boolean'),
    'approvals must hold true/false for create, notify and update.');
  const approved = new Set(config.teams);
  function auth(name) {
    const email = process.env[name + '_EMAIL'], token = process.env[name + '_API_TOKEN'];
    check(email && token, name + ' credentials are needed.');
    return 'Basic ' + Buffer.from(email + ':' + token).toString('base64');
  }
  const bbAuth = auth('BITBUCKET'), jiraAuth = auth('JIRA');
  const file = path.join(home,'automation-state.json');
  const lock = file + '.lock';
  fs.closeSync(fs.openSync(lock,'wx',0o600));
  try {
    const state = fs.existsSync(file) ? JSON.parse(fs.readFileSync(file,'utf8')) :
      {requests:0,processed:{},inflight:null};
    check(state.processed && typeof state.processed === 'object' && !Array.isArray(state.processed) &&
      !state.inflight,'The local record is missing or the outcome of a write is unclear.');
    function persist() {
      fs.writeFileSync(file + '.tmp',JSON.stringify(state,null,2),{mode:0o600});
      fs.renameSync(file + '.tmp',file);
    }
    const take = () => reserve(state,config.requestLimit,persist);
    async function request(url, authorization, options = {}) {
      take();
      return fetch(url,{...options,redirect:'error',signal:AbortSignal.timeout(20000),
        headers:{...options.headers,Authorization:authorization,Accept:'application/json'}});
    }
    async function bitbucket(endpoint) {
      const response = await request('https://api.bitbucket.org/2.0/repositories/' + repo + endpoint,bbAuth);
      check(response.ok,'Bitbucket HTTP ' + response.status);
      return response.json();
    }
    async function list(endpoint) {
      const items = [];
      for (let page = 1; page <= 5; page++) {
        const batch = await bitbucket(endpoint + (endpoint.includes('?')?'&':'?') + 'pagelen=50&page=' + page);
        check(Array.isArray(batch.values),'Incomplete Bitbucket list response.');
        items.push(...batch.values);
        if (!batch.next) return items;
      }
      throw Error('The pilot page limit was exceeded.');
    }
    const latest = async pr => selectBuild(pr,await list('/commit/' + pr.head + '/reports'));
    const current = async job => {
      const pr = pullIdentity(await bitbucket('/pullrequests/' + job.number));
      if (!pr || pr.number !== job.number || pr.head !== job.head || pr.base !== job.base) return false;
      const found = await latest(pr);
      return found?.build === job.build && found.result === job.result;
    };
    const jira = (endpoint, options) => {
      check(apply || endpoint === '/rest/api/3/search/jql','Writing is forbidden in a preview.');
      return request('https://api.atlassian.com/ex/jira/' + site + endpoint,jiraAuth,options);
    };
    const gitDir = path.join(home,'automation.git');
    function git(args) {
      const env = {...process.env,GIT_TERMINAL_PROMPT:'0',GCM_INTERACTIVE:'Never'};
      for (const key of Object.keys(env)) if (/TOKEN|SECRET|PASSWORD/i.test(key)) delete env[key];
      execFileSync('git',args,{env,timeout:90000,windowsHide:true,stdio:'ignore'});
    }
    function inspect(job) {
      if (!fs.existsSync(gitDir)) git(['init','--bare',gitDir]);
      take();
      git(['-C',gitDir,'fetch','--no-tags','--no-recurse-submodules',origin,job.base,job.head]);
      const output = path.join(home,'pr-' + job.number + '-' + job.build + '-' + Date.now() + '.json');
      return analyze(job,{gitDir,output,catalog:path.join(home,'services.json'),
        python:config.python || 'python',pythonRoot:config.pythonRoot,javaRoot:config.javaRoot,csharpRoot:config.csharpRoot,rustRoot:config.rustRoot,apiRoot:config.apiRoot});
    }
    do {
      for (const item of await list('/pullrequests?state=OPEN')) {
        const pr = pullIdentity(item);
        if (!pr) continue;
        const job = await latest(pr);
        if (!job) continue;
        const result = await processBuild(job,{state,persist,approved,current,apply,approvals,jira,analyze:inspect});
        console.log(JSON.stringify({pr:pr.number,build:job.build,...result}));
      }
      console.log('Local request counter',state.requests,'/',config.requestLimit);
      if (!flags.includes('--watch')) break;
      await new Promise(resolve=>setTimeout(resolve,300000));
    } while (true);
  } finally {
    fs.unlinkSync(lock);
  }
}

if (require.main === module) main().catch(error => {
  console.error('Otomasyon durdu ·',error.message);
  process.exitCode = 2;
});
