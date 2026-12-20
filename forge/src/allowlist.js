// Pilot allowlist (12.2.1). The data that used to sit inside the handlers lives here, in one place.
// Builds 5–9 were the pilot's test builds; the range is NOT widened for new pull requests by
// itself: a build outside it is ignored until someone edits this file and the manifest filter.
// forge/test/events.test.cjs checks that the manifest filter repeats exactly these values.
const pilot = {
  repository: 'archguard-ai-pilot/archguard-ai',
  repositoryUuid: '{df0fef00-7637-4566-aad8-b1dfdceb4763}',
  pushBranch: 'pilot/currency-contract',
  builds: { min: 5, max: 9 },
  pipelineFile: 'bitbucket-pipelines.yml',
};

function allowedBuild(build, list = pilot) {
  return Number.isSafeInteger(build) && build >= list.builds.min && build <= list.builds.max;
}

module.exports = { pilot, allowedBuild };
