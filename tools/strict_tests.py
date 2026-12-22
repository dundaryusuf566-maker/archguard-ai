"""Run the Python test suite and treat every skipped test as a failure (stage 12.0.3).

A test that is skipped because a tool or parser is missing has not proved anything.
`python tools/project.py check --strict` uses this runner. A skip can be accepted
on purpose with --allow-skip TEXT, which matches the skip reason.
"""
__import__("sys").path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))  # i18n is in the project root
from i18n import tr
import argparse
import json
import os
import platform
import sys
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--allow-skip", action="append", default=[], metavar="TEXT",
                        help=tr('Bu metni içeren atlama nedenlerini kabul et'))
    args = parser.parse_args(argv)
    # The tests check the Turkish messages (the text in the code); the summary below stays in the user's language.
    shown = os.environ.get("ARCHGUARD_LANG")
    os.environ["ARCHGUARD_LANG"] = "tr"
    try:
        suite = unittest.defaultTestLoader.discover(str(ROOT), pattern="test_*.py", top_level_dir=str(ROOT))
        result = unittest.TextTestRunner(verbosity=1).run(suite)
    finally:
        if shown is None:
            os.environ.pop("ARCHGUARD_LANG", None)
        else:
            os.environ["ARCHGUARD_LANG"] = shown
    refused = [(test, reason) for test, reason in result.skipped
               if not any(allowed in reason for allowed in args.allow_skip)]
    for test, reason in refused:
        print(tr('ATLANDI (başarısız sayıldı) · {0} · {1}', test.id(), reason))
    accepted = len(result.skipped) - len(refused)
    print(tr('Katı test · {0} test · {1} hata · {2} kabul edilmeyen atlama · {3} kabul edilen atlama', result.testsRun, len(result.failures) + len(result.errors), len(refused), accepted))
    passed = result.wasSuccessful() and not refused
    summary = dict(at=time.strftime("%Y-%m-%dT%H:%M:%S"), python=platform.python_version(),
                   platform=platform.platform(), tests=result.testsRun, passed=passed,
                   failures=[dict(test=test.id(), detail=text.strip().splitlines()[-1]) for test, text in result.failures],
                   errors=[dict(test=test.id(), detail=text.strip().splitlines()[-1]) for test, text in result.errors],
                   refusedSkips=[dict(test=test.id(), reason=reason) for test, reason in refused],
                   acceptedSkips=[dict(test=test.id(), reason=reason) for test, reason in result.skipped
                                  if (test, reason) not in refused])
    out = ROOT / "lab-local" / "strict-tests.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(summary, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
