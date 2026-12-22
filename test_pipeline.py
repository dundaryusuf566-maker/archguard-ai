"""12.2.3: in a pull request the verdict comes from the destination commit's analyzer, policy and catalog."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TEXT = (ROOT / "bitbucket-pipelines.yml").read_text(encoding="utf-8").replace("\r\n", "\n")


class PipelineTest(unittest.TestCase):
    def test_pr_check_runs_trusted_code(self):
        check = TEXT.split("name: ArchGuard architecture contract check", 1)[1]
        self.assertIn('git archive "$BITBUCKET_PR_DESTINATION_COMMIT" | tar -x -C "$TRUSTED"', check)
        self.assertIn('python3 "$TRUSTED/archguard.py" pr', check)
        self.assertIn('python3 "$TRUSTED/publish_report.py" archguard.json', check)
        self.assertIn('--architecture "$TRUSTED/${ARCHGUARD_POLICY:-examples/architecture.json}"', check)
        self.assertIn('--catalog "$TRUSTED/${ARCHGUARD_CATALOG:-examples/services.json}"', check)
        self.assertIn('cp .ci-bin/archguard-go-trusted "$TRUSTED/.ci-bin/archguard-go"', check)
        # nothing in the deciding step runs from the PR's own checkout
        self.assertEqual(re.findall(r"python3 (?!\"\$TRUSTED/)\S+", check), [])
        self.assertNotIn("chmod +x .ci-bin/archguard-go\n", check)
        self.assertIn('--base "$BITBUCKET_PR_DESTINATION_COMMIT"', check)
        self.assertIn('--head "$BITBUCKET_COMMIT"', check)
        self.assertIn('if [ "${ARCHGUARD_PUBLISH_REPORT:-0}" = 1 ]', check)

    def test_analyzer_builds_the_trusted_binary_from_the_destination(self):
        analyzer = TEXT.split("- step: &analyzer", 1)[1].split("- step: &quality", 1)[0]
        self.assertIn('git archive "$BITBUCKET_PR_DESTINATION_COMMIT" go-producer', analyzer)
        self.assertIn("-o .ci-bin/archguard-go-trusted", analyzer)
        self.assertIn("- .ci-bin/archguard-go-trusted", analyzer)


if __name__ == "__main__":
    unittest.main()
