const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const {execFileSync} = require('node:child_process');
const python = process.env.ARCHGUARD_TEST_PYTHON || (process.platform === 'win32' ? 'python' : 'python3');
const {pullIdentity,selectBuild,analyze,processBuild,reserve} = require('./automation.cjs');
const {publishReview} = require('./forge/src/review');

const repo = 'archguard-ai-pilot/archguard-ai';
const pr = {number:12,head:'a'.repeat(40),base:'b'.repeat(40)};
function insight(job) {
  return {title:'ArchGuard AI · PR #12', reporter:'ArchGuard AI',result:job.result,
    details:'AG87 ' + job.base + ' ' + job.head + '\nSummary',
    link:'https://bitbucket.org/' + repo + '/pipelines/results/' + job.build};
}
function pull(job) {
  const side = hash => ({repository:{full_name:repo},commit:{hash},branch:{name:'main'}});
  return {id:12,state:'OPEN',source:side(job.head),destination:side(job.base)};
}
test('ignores forks, outdated report markers and closed PRs',()=>{
  const input = pull(pr);
  assert.deepEqual(pullIdentity(input),pr);
  assert.equal(pullIdentity({...input,state:'MERGED'}),null);
  input.source.repository.full_name = 'fork/other';
  assert.equal(pullIdentity(input),null);
  const old = insight({...pr,build:10,result:'FAILED'});
  const newer = insight({...pr,base:'c'.repeat(40),build:11,result:'PASSED'});
  assert.equal(selectBuild(pr,[old,newer]),null);
  assert.equal(selectBuild(pr,[old,old]),null);
});

test('75 percent boundary and invalid usage stop before sending',()=>{
  const state = {requests:73};
  reserve(state,100,()=>{});
  assert.equal(state.requests,74);
  assert.throws(()=>reserve(state,100,()=>{}),/75/);
  assert.throws(()=>reserve({},100,()=>{}));
});

test('committed Go + TS sources through mocked Bitbucket and Jira, duplicate and repair',async t=>{
  const dir = fs.mkdtempSync(path.join(os.tmpdir(),'archguard87-'));
  t.after(()=>fs.rmSync(dir,{recursive:true,force:true}));
  const gitDir = path.join(dir,'repo');
  fs.mkdirSync(gitDir);
  const git = (...args)=>execFileSync('git',['-c','user.name=Test','-c','user.email=test@example.invalid',
    '-c','commit.gpgsign=false',...args],{cwd:gitDir,encoding:'utf8',stdio:['ignore','pipe','pipe']}).trim();
  git('init','-b','main');
  for(const root of ['consumers','producers']) fs.cpSync(path.join(__dirname,'examples',root),
    path.join(gitDir,'examples',root),{recursive:true});
  fs.mkdirSync(path.join(gitDir,'contracts'));
  const commit = name=>{
    fs.copyFileSync(path.join(__dirname,'examples',name+'.json'),path.join(gitDir,'contracts/payment.json'));
    git('add','-A'); git('commit','-m',name);
    return git('rev-parse','HEAD');
  };
  const base = commit('published');
  const head = commit('proposed');
  const repaired = commit('published');
  const mirror = path.join(dir,'mirror.git');
  git('init','--bare',mirror);
  fs.cpSync(path.join(gitDir,'.git','objects'),path.join(mirror,'objects'),{recursive:true});
  fs.writeFileSync(path.join(gitDir,'examples/consumers/billing/invoice-handler.ts'),'bad syntax !!!!');
  const catalog = path.join(dir,'teams.json');
  const entries = require('./examples/services.json');
  const ids = new Map();
  for(const entry of Object.values(entries)) {
    if(!ids.has(entry.team)) ids.set(entry.team,'ari:cloud:identity::team/00000000-0000-4000-8000-00000000000'+ids.size);
    entry.teamAri = ids.get(entry.team);
  }
  fs.writeFileSync(catalog,JSON.stringify(entries));
  const issues=[],writes=[];
  const response = data=>({ok:true,status:200,json:async()=>data});
  const ctx={apply:true,approvals:{create:true,notify:true,update:true},approved:new Set(ids.values()),state:{processed:{}},persist:()=>{},current:async()=>true,
    analyze:job=>analyze(job,{python,gitDir:job.build===10 ? gitDir : mirror,catalog,output:path.join(dir,job.build+'.json')}),
    jira:async(endpoint,options)=>{
      const data=options.body && JSON.parse(options.body);
      if(endpoint.endsWith('/search/jql')) return response({issues,isLast:true});
      if(endpoint.endsWith('/project/KAN')) return response({issueTypes:[{id:'7',name:'Task'}]});
      writes.push(options.method);
      if(endpoint.endsWith('/issue')){
        const issue={id:String(issues.length+1),key:'KAN-'+(issues.length+1),fields:data.fields};
        issues.push(issue);
        return response(issue);
      }
      const target=issues.find(i=>endpoint.endsWith('/'+i.key));
      Object.assign(target.fields,data.fields);
      return {ok:true,status:204};
    }};
  const storage=new Map(), comments=[];
  const run = async (hash,build,result,extra={})=>{
    const job={...pr,base,head:hash,build,result};
    const output=path.join(dir,'ci-'+build+'.json');
    if (!fs.existsSync(output)) analyze(job,{python,gitDir:mirror,catalog:path.join(__dirname,'examples/services.json'),output});
    const script = 'import json,sys;from publish_report import report_payload; r=json.load(open(sys.argv[1],encoding="utf8"));p=r["pullRequest"];print(json.dumps(report_payload(r,p["repo"],p["build"],p["number"])))';
    const payload = JSON.parse(execFileSync(python,['-c',script,output],{cwd:__dirname,encoding:'utf8'}));
    const list={repository:'archguard-ai-pilot/archguard-ai',repositoryUuid:'{pilot}',builds:{min:12,max:13},
      pipelineFile:'bitbucket-pipelines.yml'};
    if (build >= 12) await publishReview({repo:'{pilot}',hash,build},{
      report:()=>payload, file:()=>'image: x\n',
      pull:()=>({state:'OPEN',source:{repository:{uuid:'{pilot}'},commit:{hash}},destination:{commit:{hash:base}}}),
      create:(pr,raw)=>{comments.push(raw);return {id:1};},
      update:(pr,id,raw)=>{assert.equal(id,1);comments.push(raw);return {id};}
    },storage,list);
    return processBuild(selectBuild(pullIdentity(pull(job)),[payload]),{...ctx,...extra});
  };
  const preview=await run(head,10,'FAILED',{apply:false});
  assert.equal(preview.changes.length,4);
  const extracted=JSON.parse(fs.readFileSync(path.join(dir,'10.json'),'utf8'));
  assert.equal(extracted.findings[0].consumers[0].line,4);
  assert.equal(extracted.alerts.teams[0].risk,'P1');
  assert.deepEqual(writes,[]);
  await assert.rejects(run(head,11,'FAILED',{current:async()=>false}),/no longer current/);
  assert.deepEqual(writes,[]);
  const failed=await run(head,12,'FAILED');
  assert.equal(failed.keys.length,4);
  assert.match(JSON.stringify(issues[0]),/required/);
  assert.equal((await run(head,12,'FAILED')).status,'skipped');
  assert.equal((await run(repaired,13,'PASSED')).keys.length,4);
  assert.equal(issues.length,4);
  assert.ok(issues.every(i=>i.fields.labels.includes('ag-resolved')));
  assert.equal((await run(head,12,'FAILED')).status,'skipped');
  assert.equal(comments.length,2);
  assert.match(comments[0], /required/);
  assert.match(comments[1], /Resolved/);
  assert.deepEqual(writes,['POST','POST','POST','POST','PUT','PUT','PUT','PUT']);
  if (process.env.ARCHGUARD_LOCAL_DEMO === '1') {
    const folder = path.join(__dirname,'lab-local');
    fs.mkdirSync(folder,{recursive:true});
    fs.writeFileSync(path.join(folder,'automation-demo.json'),JSON.stringify({
      mode:'OFFLINE_SIMULATION', externalWrites:0, preview, failed, comments, issues, writes
    },null,2));
  }
});

test('unknown POST outcome prevents retries, wrong team cannot trigger a write',async()=>{
  const job={...pr,build:1,result:'FAILED'};
  const teamAri='ari:cloud:identity::team/00000000-0000-4000-8000-000000000001';
  const group={teamAri,team:'Billing',risk:'P1',priority:100,services:[{service:'billing',evidence:['currency']}]};
  const report={...job,version:1,pullRequest:{repo,number:12,build:1},findings:[{}],
    architecture:{introduced:[]},alerts:{teams:[group],uncatalogued:[],unassessed:[]}};
  let writes=0;
  const ctx={state:{processed:{}},approved:new Set(),apply:true,approvals:{create:true,notify:true,update:true},analyze:()=>report,
    current:async()=>true,persist:()=>{},jira:async endpoint=>{
      if(endpoint.endsWith('/issue')) {writes++;throw Error('timeout');}
      return {ok:true,status:200,json:async()=>({issues:[],issueTypes:[{id:'1',name:'Task'}]})};
    }};
  await assert.rejects(processBuild(job,ctx),/team/i);
  assert.equal(writes,0);
  ctx.approved.add(teamAri);
  await assert.rejects(processBuild(job,ctx),/timeout/);
  await assert.rejects(processBuild(job,ctx),/is unknown/);
  assert.equal(writes,1);
  await assert.rejects(processBuild({...job,number:13},ctx),/is unclear/, 'another PR waits for a person');
});
