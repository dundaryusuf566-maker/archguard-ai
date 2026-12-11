// One pilot installation. Reserve a pessimistic cost before each serialized job.
// These are local reservations, not readings from Atlassian's billing system.
const free = { gbSeconds: 200000, readBytes: 100000000, writeBytes: 100000000, logBytes: 1000000000 };
const reservation = { gbSeconds: 100, readBytes: 100000, writeBytes: 100000, logBytes: 1000000 };
const threshold = 0.75;
const key = 'archguard-budget-v1';

async function reserve(storage) {
  const previous = await storage.get(key);
  const next = {};
  for (const [resource, allowance] of Object.entries(free)) {
    const used = previous === undefined ? 0 : previous?.[resource];
    if (!Number.isSafeInteger(used) || used < 0) return false;
    next[resource] = used + reservation[resource];
    if (next[resource] >= allowance * threshold) return false;
  }
  await storage.set(key, next);
  return true;
}

module.exports = { reserve };
