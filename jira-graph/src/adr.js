// Read-only Rovo action. Inputs are model output, never authoritative policy.
exports.draft = async (payload = {}) => {
  const { id, section, version, contract, evidence } = payload || {};
  if (id !== 'ADR-017' || contract !== 'urn:archguard:PaymentCompleted:v1' ||
      !Number.isSafeInteger(section) || section < 1 ||
      !Number.isSafeInteger(version) || version < 1 ||
      typeof evidence !== 'string' || evidence.length > 500 ||
      /[\x00-\x1f<>]|ARCHGUARD_|https?:/iu.test(evidence) ||
      !/zorunlu alan/iu.test(evidence) || !/aynı sürüm/iu.test(evidence) ||
      !/korunur|korunmalı|korunması zorunlu/iu.test(evidence)) {
    return 'Desteklenen bir karar için yeterli kanıt bulunamadı.';
  }
  return 'ARCHGUARD_DRAFT ' + JSON.stringify({
    id, section, version, contract, evidence, check: 'preserve-required-fields'
  });
};
