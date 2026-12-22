"""Replay GitHub and GitLab pull request events against an in-memory provider (15.0.1).

    python tools/pr_rehearsal.py

Nothing is sent: the provider is a fake that records every request. The rehearsal shows that each
PR gets exactly one comment, that duplicate, late, stale and foreign events change nothing, that
a bad webhook signature or token is refused, and that a damaged report never reads as a pass.
The result goes to lab-local/pr-provider-rehearsal.json.
"""
__import__("sys").path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))  # i18n is in the project root
from i18n import tr
import hashlib
import hmac
import json
import socket
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pr_review  # noqa: E402
from pr_review import Pull, Refused  # noqa: E402

OUT = ROOT / "lab-local" / "pr-provider-rehearsal.json"
H1, H2, B1, B2 = ("1" * 40, "2" * 40, "a" * 40, "b" * 40)
ALLOW = {"github": {"repository": "acme/shop", "id": 11}, "gitlab": {"repository": "acme/shop", "id": 22}}
FAILED = {"result": "FAILED", "findings": [], "architecture": None}
PASSED = {"result": "PASSED", "findings": [], "architecture": None}


class Fake:
    def __init__(self, provider, repo_id):
        self.prs, self.notes, self.requests, self.next, self.authors = {}, {}, [], 1, {}
        self.provider, self.repo_id = provider, repo_id
        self.author = "archguard-bot"

    def open(self, number, head, base, state="open", source=None):
        self.prs[number] = Pull(self.provider, self.repo_id, "acme/shop", number, head, base, state,
                                source or self.repo_id)

    def pull(self, number):
        self.requests.append(("GET", "pull", number))
        return self.prs.get(number)

    def comments(self, number):
        self.requests.append(("GET", "comments", number))
        return [dict(id=i, body=b, author=self.authors.get(i, self.author)) for i, (n, b) in self.notes.items()
                if n == number]

    def create(self, number, text):
        self.requests.append(("POST", "comment", number))
        self.notes[self.next] = (number, text)
        self.next += 1

    def update(self, number, comment, text):
        self.requests.append(("PATCH", "comment", comment))
        self.notes[comment] = (number, text)


def github_payload(number, head, base, repo_id=11, name="acme/shop", action="synchronize"):
    return {"action": action, "repository": {"id": repo_id, "full_name": name},
            "pull_request": {"number": number, "state": "open", "head": {"sha": head, "repo": {"id": repo_id}},
                             "base": {"sha": base}}}


def gitlab_payload(iid, head, base, project=22):
    return {"object_kind": "merge_request", "project": {"id": project, "path_with_namespace": "acme/shop"},
            "object_attributes": {"iid": iid, "state": "opened", "last_commit": {"id": head},
                                  "diff_base_sha": base, "source_project_id": project}}


def blocked(*_args, **_kwargs):
    raise OSError(tr('prova: ağ erişimi kapalı'))


def run():
    rows = []
    original = socket.socket.connect
    socket.socket.connect = blocked
    try:
        gh, gl = Fake("github", 11), Fake("gitlab", 22)
        secret = "prova-sırrı"  # i18n: data

        def event(name, expect, action):
            try:
                result = action()
            except Refused as error:
                result = dict(action="refused", reason=str(error))
            ok = (result["action"], result["reason"]) == expect
            rows.append(dict(event=name, expected=list(expect), actual=[result["action"], result["reason"]], passed=ok))
            print(f"  {'✓' if ok else '✗'} {name} · {result['action']} · {result['reason']}")

        def github(payload, report, run_id, signature=True):
            body = json.dumps(payload).encode()
            header = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
            if not pr_review.verify_github(secret, body, header if signature else header[:-1] + "0"):
                raise Refused("signature")
            return pr_review.publish(pr_review.github_event(payload, ALLOW), report, gh, run_id)

        gh.open(7, H1, B1)
        # Someone else pastes a marker claiming a far later run; it must not block or be edited.
        gh.notes[gh.next], gh.authors[gh.next] = (7, f"<!-- archguard:v1 head={H1} base={B1} run=999 state=passed -->"), "mallory"
        gh.next += 1
        event(tr('GitHub · PR açıldı, risk var'), ("create", "failed"), lambda: github(github_payload(7, H1, B1, action="opened"), FAILED, 100))
        event(tr('GitHub · aynı teslimat ikinci kez'), ("skip", "duplicate"), lambda: github(github_payload(7, H1, B1), FAILED, 100))
        event(tr('GitHub · imzası bozuk teslimat'), ("refused", "signature"), lambda: github(github_payload(7, H1, B1), FAILED, 101, False))
        gh.open(7, H2, B1)
        event(tr("GitHub · eski commit'in geç gelen sonucu"), ("skip", "stale-head"), lambda: github(github_payload(7, H1, B1), PASSED, 101))
        event(tr('GitHub · yeni commit düzeltti'), ("update", "resolved"), lambda: github(github_payload(7, H2, B1), PASSED, 102))
        event(tr('GitHub · sırası karışmış eski çalıştırma'), ("skip", "out-of-order"), lambda: github(github_payload(7, H2, B1), FAILED, 101))
        event(tr('GitHub · rapor bozuk (aynı commit)'), ("update", "unknown"), lambda: github(github_payload(7, H2, B1), None, 103))
        gh.open(7, H2, B2)
        event(tr('GitHub · hedef dal ilerledi'), ("skip", "stale-base"), lambda: github(github_payload(7, H2, B1), PASSED, 104))
        event(tr('GitHub · başka depo'), ("refused", "repository"), lambda: github(github_payload(7, H2, B2, repo_id=99, name="evil/shop"), PASSED, 105))
        event(tr('GitHub · aynı ad, farklı kimlik'), ("refused", "repository"), lambda: github(github_payload(7, H2, B2, repo_id=12), PASSED, 105))
        gh.open(8, H1, B1)
        event(tr('GitHub · rapor bozuk, önceki yorum yok'), ("skip", "report-invalid"), lambda: github(github_payload(8, H1, B1), None, 106))
        gh.open(9, H1, B1, source=55)
        event(tr('GitHub · çataldan gelen PR'), ("skip", "other-repository"), lambda: github(github_payload(9, H1, B1), FAILED, 107))
        gh.open(7, H2, B2, state="closed")
        event(tr('GitHub · PR kapandı'), ("skip", "closed"), lambda: github(github_payload(7, H2, B2), FAILED, 108))

        def gitlab(payload, report, run_id, token=secret):
            if not pr_review.verify_gitlab(secret, token):
                raise Refused("token")
            return pr_review.publish(pr_review.gitlab_event(payload, ALLOW), report, gl, run_id)

        gl.open(3, H1, B1)
        event(tr('GitLab · MR açıldı, risk var'), ("create", "failed"), lambda: gitlab(gitlab_payload(3, H1, B1), FAILED, 5))
        event(tr('GitLab · aynı teslimat ikinci kez'), ("skip", "duplicate"), lambda: gitlab(gitlab_payload(3, H1, B1), FAILED, 5))
        event(tr('GitLab · yanlış belirteç'), ("refused", "token"), lambda: gitlab(gitlab_payload(3, H1, B1), PASSED, 6, "yanlış"))  # i18n: data
        gl.open(3, H2, B1)
        event(tr('GitLab · yeni commit düzeltti'), ("update", "resolved"), lambda: gitlab(gitlab_payload(3, H2, B1), PASSED, 6))
        event(tr('GitLab · kısa commit kimliği'), ("refused", "commit"), lambda: gitlab(gitlab_payload(3, H2[:12], B1), PASSED, 7))
    finally:
        socket.socket.connect = original
    writes = [r for f in (gh, gl) for r in f.requests if r[0] != "GET"]
    comments = {"github": sum(1 for i, (n, _) in gh.notes.items() if n == 7 and i not in gh.authors),
                "gitlab": len(gl.notes)}
    untouched = all(gh.notes[i][1].endswith("run=999 state=passed -->") for i in gh.authors)
    report = dict(version=1, at=int(time.time()), events=rows, passed=all(r["passed"] for r in rows),
                  writes=len(writes), creates=sum(1 for r in writes if r[0] == "POST"),
                  commentsPerPr=comments, sent=0)
    report["passed"] = report["passed"] and comments == {"github": 1, "gitlab": 1} and untouched
    report["foreignMarkerUntouched"] = untouched
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(tr('Sonuç · {0}/{1} olay beklendiği gibi · PR başına yorum GitHub {2}, GitLab {3} · gönderilen 0', sum(r['passed'] for r in rows), len(rows), comments['github'], comments['gitlab']))
    return report


if __name__ == "__main__":
    sys.exit(0 if run()["passed"] else 1)
