exports.openAgent = async function openAgent(rovo) {
  try {
    if (await rovo.isEnabled() !== true) {
      return 'Rovo is not available in this Jira session. The chat was not opened.';
    }
  } catch {
    return 'Rovo access could not be verified through Jira. The chat was not opened.';
  }
  try {
    await rovo.open({type: 'forge', agentKey: 'archguard-adr', agentName: 'ArchGuard ADR'});
    return 'Check that ArchGuard ADR is selected in the chat that opened. No text has been sent yet.';
  } catch {
    return 'Rovo is available, but the ArchGuard ADR chat could not be opened.';
  }
};
