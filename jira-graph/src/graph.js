// Only Jira context and a pagination cursor go to Atlassian. Keep the PR report local.
const query = `query ArchGuard_ProjectTeams($spaceAri: ID!, $after: String) {
  atlassianTeamsBySpace(spaceAri: $spaceAri, first: 25, after: $after) {
    edges { node { ... on AtlassianTeam { id } } }
    pageInfo { hasNextPage endCursor }
  }
}`;

function graphError(error) {
  const message = String(error?.message || error || '');
  const code = error?.extensions?.code;
  const label = typeof code === 'string' && /^[A-Z_0-9]{2,48}$/.test(code) ? code : 'Graph';
  if (/permission|forbidden|scope|unauthori[sz]ed|access denied|403|401/i.test(message)) {
    if (/teamsV2.*403/i.test(message)) return Error('The Atlassian team service refused access (403).');
    return Error(label + ' · Check the project and team read permissions.');
  }
  if (/first.*must not exceed/i.test(message)) return Error('The Graph page size limit was exceeded.');
  if (/429|rate limit/i.test(message)) return Error('The Graph query limit was reached.');
  return Error(label + ' · The request could not be completed.');
}

function projectAri(context) {
  const cloud = context?.cloudId;
  const project = context?.extension?.project?.id;
  if (!/^[a-f0-9]{8}(-[a-f0-9]{4}){3}-[a-f0-9]{12}$/i.test(cloud) || !/^[0-9]+$/.test(project)) {
    throw Error('The Jira project context was not found.');
  }
  return 'ari:cloud:jira:' + cloud + ':project/' + project;
}

async function linkedTeams(context, request) {
  const spaceAri = projectAri(context);
  const teams = new Map();
  const cursors = new Set();
  let after = null;
  for (let page = 0; page < 5; page++) {
    let response;
    try {
      response = await request(query, {spaceAri, after});
    } catch (error) {
      throw graphError(error?.errors?.[0] || error);
    }
    if (response?.errors?.length) throw graphError(response.errors[0]);
    const result = response?.data?.atlassianTeamsBySpace;
    if (!Array.isArray(result?.edges)
        || typeof result.pageInfo?.hasNextPage !== 'boolean') {
      throw Error('Incomplete Teamwork Graph response.');
    }
    for (const edge of result.edges) {
      const node = edge?.node;
      if (typeof node?.id !== 'string' || !node.id) throw Error('The team id could not be read.');
      teams.set(node.id, node.displayName || node.id);
    }
    if (!result.pageInfo.hasNextPage) return teams;
    after = result.pageInfo.endCursor;
    if (typeof after !== 'string' || !after || cursors.has(after)) break;
    cursors.add(after);
  }
  throw Error('The team list could not be completed.');
}

function teamMatch(entry, teams) {
  const linked = entry.teamAri && teams.has(entry.teamAri);
  const name = linked && teams.get(entry.teamAri);
  return {
    team: (name !== entry.teamAri && name) || entry.team || 'Unknown',
    status: linked ? 'Linked to the project' : entry.teamAri ? 'Link not verified' : 'Catalog only',
  };
}

function impactRows(report, teams) {
  if (report?.version !== 1 || !Array.isArray(report.review?.teams) || !Array.isArray(report.findings)) {
    throw Error('An ArchGuard JSON report with a catalog is needed.');
  }
  const rows = [];
  for (const group of report.review.teams) {
    for (const item of group.services) {
      const paths = new Set();
      for (const finding of report.findings) {
        const impact = finding.impact;
        if (!impact || !Object.hasOwn(impact.degree, item.service)) continue;
        const chain = impact.degree[item.service] === 1 ? [item.service] : impact.potential[item.service];
        const sources = new Set(impact.edges.filter(e => e.subscriber.service === chain[0])
          .map(e => e.publisher.service));
        for (const source of sources.size ? sources : [finding.contract]) {
          paths.add([source, ...chain].join(' → '));
        }
      }
      rows.push({
        service: item.service, ...teamMatch(group, teams),
        score: item.score, degree: item.degree, paths: [...paths],
      });
    }
  }
  return rows.sort((a,b) => b.score - a.score);
}

const spacesQuery = `query ArchGuard_TeamSpaces($teamAri: ID!) {
  spacesByAtlassianTeam(teamAri: $teamAri, first: 25) {
    edges { node { __typename ... on JiraSpace { id } } }
    pageInfo { hasNextPage }
  }
}`;

async function verifyCatalog(context, report, request) {
  const project = projectAri(context);
  const ids = new Set([...report.review.sources || [], ...report.review.teams]
    .map(row => row.teamAri).filter(id => id !== undefined));
  if (!ids.size || ids.size > 5 || [...ids].some(id => typeof id !== 'string'
    || !/^ari:cloud:identity::team\/[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/.test(id))) {
    throw Error('The pilot check needs 1–5 valid team ids.');
  }
  const verified = new Map();
  for (const teamAri of ids) {
    let response;
    try {
      response = await request(spacesQuery, {teamAri});
    } catch (error) {
      throw graphError(error);
    }
    if (response?.errors?.length) throw graphError(response.errors[0]);
    const result = response?.data?.spacesByAtlassianTeam;
    if (!Array.isArray(result?.edges) || typeof result.pageInfo?.hasNextPage !== 'boolean') {
      throw Error('Incomplete project response.');
    }
    if (result.edges.some(e => e?.node?.__typename === 'JiraSpace' && e.node.id === project)) {
      verified.set(teamAri, teamAri);
    } else if (result.pageInfo.hasNextPage) throw Error('The project list could not be completed.');
  }
  return verified;
}

module.exports = { linkedTeams, impactRows, teamMatch, verifyCatalog };
