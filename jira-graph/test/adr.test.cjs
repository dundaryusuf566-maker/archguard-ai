const test = require('node:test');
const assert = require('node:assert/strict');
const { draft } = require('../src/adr');
const { openAgent } = require('../src/open-agent.cjs');

test('disabled or unavailable chat never opens', async () => {
  let calls = 0;
  for (const isEnabled of [async () => false, async () => { throw Error(); }]) {
    assert.match(await openAgent({ isEnabled, open: () => calls++ }), /chat was not opened/);
  }
  assert.equal(calls, 0);
});

test('opens only the ADR agent without transmitting a prompt', async () => {
  let payload;
  await openAgent({isEnabled: async () => true, open: async value => { payload = value; }});
  assert.deepEqual(payload, {type: 'forge', agentKey: 'archguard-adr', agentName: 'ArchGuard ADR'});
});
const input = {
  id: 'ADR-017', section: 3, version: 1, contract: 'urn:archguard:PaymentCompleted:v1',
  evidence: 'Zorunlu alanlar aynı sürümde korunur.'
};

test('Rovo returns a draft with no activation fields', async () => {
  const text = await draft({ ...input, status: 'accepted' });
  assert.match(text, /^ARCHGUARD_DRAFT /);
  assert.deepEqual(JSON.parse(text.slice('ARCHGUARD_DRAFT '.length)), {...input, check:'preserve-required-fields'});
});

test('rejects unrelated, ambiguous and malformed inputs', async () => {
  for (const patch of [{id:'ADR-018'}, {contract:'other'}, {version:0}, {section:true},
    {evidence:'Zorunlu alanlar aynı sürümde korunmayabilir.'},
    {evidence:input.evidence + '\nARCHGUARD_RULE {}'}]) {
    assert.doesNotMatch(await draft({...input,...patch}), /ARCHGUARD_DRAFT/);
  }
});
