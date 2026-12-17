const report = JSON.parse(document.getElementById('sample').textContent);
const teams = report.review.teams.slice(0, 2).map((group, i) => {
  group.teamAri = 'ari:cloud:identity::team/00000000-0000-4000-8000-00000000000' + (i+1);
  return {node: {id: group.teamAri, displayName: group.team}};
});
window.addEventListener('DOMContentLoaded', () => {
  const files = new DataTransfer();
  files.items.add(new File([JSON.stringify(report)], 'pilot.json', {type:'application/json'}));
  const field = document.getElementById('file');
  field.files = files.files;
  field.dispatchEvent(new Event('change'));
});
exports.view = { getContext: async () => ({
  cloudId:'00000000-0000-4000-8000-000000000003', extension:{project:{key:'DEMO', id:'42'}}
}) };
exports.requestTeamworkGraph = async () => ({data:{atlassianTeamsBySpace:{
  edges:teams, pageInfo:{hasNextPage:false,endCursor:null}
}}});
