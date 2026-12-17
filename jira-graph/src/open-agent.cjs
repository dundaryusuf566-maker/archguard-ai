exports.openAgent = async function openAgent(rovo) {
  try {
    if (await rovo.isEnabled() !== true) {
      return 'Bu Jira oturumunda Rovo kullanılamıyor. Sohbet açılmadı.';
    }
  } catch {
    return 'Jira üzerinden Rovo erişimi doğrulanamadı. Sohbet açılmadı.';
  }
  try {
    await rovo.open({type: 'forge', agentKey: 'archguard-adr', agentName: 'ArchGuard ADR'});
    return 'Açılan sohbette ArchGuard ADR seçimini kontrol edin. Henüz metin gönderilmedi.';
  } catch {
    return 'Rovo erişimi açık ancak ArchGuard ADR sohbeti açılamadı.';
  }
};
