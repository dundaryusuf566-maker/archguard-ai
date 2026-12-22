"""One review comment per pull request on GitHub and GitLab (15.0.1).

    python pr_review.py github --event "$GITHUB_EVENT_PATH" --report archguard.json --run "$GITHUB_RUN_ID"
    python pr_review.py gitlab --report archguard.json --run "$CI_PIPELINE_ID"      # inside a GitLab MR pipeline

Both providers go through the same steps, carried over from the Bitbucket/Forge flow (12.2):

1. The event is accepted only for the allowlisted repository (examples/review-targets.json), by
   numeric id *and* name, and only with full 40-character commit ids. A webhook delivery is
   checked with its signature first (GitHub: X-Hub-Signature-256 HMAC; GitLab: X-Gitlab-Token).
2. The pull request is read again from the provider. A closed PR, another source repository, a
   head or base that moved since the analysis (stale) gets no comment.
3. Exactly one comment per PR, found by a hidden marker. A later run updates it; the same run
   again (duplicate delivery) or an older run (out of order) changes nothing.
4. A missing or damaged report is never a pass: an existing verdict for the same head is marked
   unverified.

Writing is off unless ARCHGUARD_COMMENT=1. Without it the command prints what it would do.
"""
from i18n import t, tr
import argparse
import hashlib
import hmac
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TARGETS = ROOT / "examples" / "review-targets.json"
SHA = re.compile(r"^[0-9a-f]{40}$")
MARK = re.compile(r"<!-- archguard:v1 head=([0-9a-f]{40}) base=([0-9a-f]{40}) run=(\d+) state=(\w+) -->")


class Refused(ValueError):
    """The event or the report is not one this tool acts on."""


@dataclass
class Pull:
    provider: str
    repo_id: int
    repo: str
    number: int
    head: str
    base: str
    state: str = "open"
    source_repo_id: int = 0


# -- 1. events
def verify_github(secret, body, header):
    """X-Hub-Signature-256: 'sha256=' + HMAC-SHA256(secret, raw body)."""
    if not secret or not header or not header.startswith("sha256="):
        return False
    expected = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, header)


def verify_gitlab(secret, header):
    return bool(secret) and bool(header) and hmac.compare_digest(secret.encode(), header.encode())


def targets(path=TARGETS):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def allowed(provider, repo_id, repo, allow):
    entry = allow.get(provider) or {}
    return bool(entry.get("id")) and entry["id"] == repo_id and entry.get("repository") == repo


def github_event(payload, allow):
    pr = payload.get("pull_request") or {}
    repo = payload.get("repository") or {}
    if payload.get("action") not in ("opened", "synchronize", "reopened", "closed"):
        raise Refused("action")
    pull = Pull("github", repo.get("id"), repo.get("full_name"), pr.get("number"), pr.get("head", {}).get("sha", ""),
                pr.get("base", {}).get("sha", ""), "open" if pr.get("state") == "open" else "closed",
                (pr.get("head", {}).get("repo") or {}).get("id", 0))
    return check(pull, allow)


def gitlab_event(payload, allow):
    """A merge_request webhook body, or the same fields built from GitLab CI variables."""
    attrs = payload.get("object_attributes") or {}
    project = payload.get("project") or {}
    if payload.get("object_kind") != "merge_request":
        raise Refused("action")
    state = {"opened": "open", "reopened": "open"}.get(attrs.get("state"), "closed")
    pull = Pull("gitlab", project.get("id"), project.get("path_with_namespace"), attrs.get("iid"),
                (attrs.get("last_commit") or {}).get("id", ""), attrs.get("diff_base_sha", ""), state,
                attrs.get("source_project_id", 0))
    return check(pull, allow)


def check(pull, allow):
    if not allowed(pull.provider, pull.repo_id, pull.repo, allow):
        raise Refused("repository")
    if not isinstance(pull.number, int) or pull.number < 1:
        raise Refused("number")
    if not SHA.match(pull.head or "") or not SHA.match(pull.base or ""):
        raise Refused("commit")
    return pull


def gitlab_ci_event(env):
    return {"object_kind": "merge_request",
            "project": {"id": int(env["CI_PROJECT_ID"]), "path_with_namespace": env["CI_PROJECT_PATH"]},
            "object_attributes": {"iid": int(env["CI_MERGE_REQUEST_IID"]), "state": "opened",
                                  "last_commit": {"id": env["CI_COMMIT_SHA"]},
                                  "diff_base_sha": env["CI_MERGE_REQUEST_DIFF_BASE_SHA"],
                                  "source_project_id": int(env.get("CI_MERGE_REQUEST_SOURCE_PROJECT_ID", 0))}}


# -- 2/3. one comment
SHOWN = 15  # findings written out; the rest stay in the JSON report


def span(value):
    """Text from the report (field, file and service names come from the pull request) as one inline code span:
    no Markdown, HTML, link or @mention inside it can take effect."""
    text = re.sub(r"[\x00-\x1f\x7f\u2028\u2029]+", " ", str(value)).replace("`", "'").strip()
    return f"`{text[:300]}`" if text else ""


def plain(value):
    """A sentence from the report (advice) or a team name: characters Markdown, HTML or mentions act on are escaped."""
    text = re.sub(r"[\x00-\x1f\x7f\u2028\u2029]+", " ", str(value)).strip()[:600]
    return re.sub(r"([\\`*_{}\[\]<>()#|~!])", r"\\\1", text).replace("&", "&amp;").replace("@", "@\u200b")


def place(pull, hit):
    """file:line, linked to the exact commit that was checked."""
    text = f"{hit.get('file', '?')}:{hit.get('line', '?')}"
    if not isinstance(hit.get("line"), int) or not re.fullmatch(r"[\w.-]+(/[\w.-]+)+", pull.repo or ""):
        return span(text)
    path = urllib.parse.quote(str(hit["file"]), safe="/")
    if pull.provider == "gitlab":
        server = os.environ.get("CI_SERVER_URL", "https://gitlab.com").rstrip("/")
        return f"[{span(text)}]({server}/{pull.repo}/-/blob/{pull.head}/{path}#L{hit['line']})"
    server = os.environ.get("GITHUB_SERVER_URL", "https://github.com").rstrip("/")
    return f"[{span(text)}]({server}/{pull.repo}/blob/{pull.head}/{path}#L{hit['line']})"


def finding_lines(number, item, pull):
    import schema_compat
    change = str(item.get("change", ""))
    name = item.get("field") or item.get("path") or item.get("contract", "?")
    label = schema_compat.label(change) if change in schema_compat.LABELS else (
        tr("Sözleşme silindi") if change == "deleted" else plain(change))
    detail = f" ({span(item['detail'])})" if item.get("detail") else ""
    lines = [f"**{number}. {span(name)} · {label}**{detail}", ""]
    sides = [tr(schema_compat.DIRECTION[b]) for b in item.get("breaks") or [] if b in schema_compat.DIRECTION]
    where = f"{span(item.get('contract', '?'))} · {plain(item.get('rule', ''))}"
    lines.append("- " + where + (f" · {', '.join(sides)}" if sides else ""))
    if item.get("blocking") is False:
        lines.append("- " + tr("Yalnızca bilgi: {0} kipi bu değişikliği geçirir.", plain(item.get("mode", ""))))
    readers = item.get("consumers") or []
    if readers:
        shown = ", ".join(f"{span(hit.get('service', '?'))} {place(pull, hit)}" for hit in readers[:10])
        lines.append("- " + tr("Okuyan: {0}", shown) + (f" (+{len(readers) - 10})" if len(readers) > 10 else ""))
    indirect = [chain[-1] for chain in ((item.get("impact") or {}).get("potential") or {}).values() if chain]
    if indirect:
        lines.append("- " + tr("Olası dolaylı etki: {0}", ", ".join(span(name) for name in indirect[:10])))
    advice = (item.get("repair") or {}).get("manual")
    if advice:
        lines.append("- " + tr("Ne yapılmalı: {0}", plain(advice)))
    return lines + [""]


def report_lines(report, pull):
    import erosion
    findings = report.get("findings", [])
    risk = {"high": 0, "medium": 1, "low": 2}
    order = sorted(findings, key=lambda f: (f.get("blocking") is False, risk.get(f.get("risk"), 1),
                                            -len({c.get("service") for c in f.get("consumers") or []})))
    lines = []
    if not findings:
        lines += [tr("Sözleşme kontrolünde ihlal bulunmadı."), ""]
    for number, item in enumerate(order[:SHOWN], 1):
        lines += finding_lines(number, item, pull)
    if len(order) > SHOWN:
        lines += [tr("{0} bulgu daha var; tamamı JSON raporunda.", len(order) - SHOWN), ""]
    teams = (report.get("review") or {}).get("teams") or []
    if teams:
        names = " → ".join(f"{plain(team['team'])} ({', '.join(span(s['service']) for s in team['services'])}, "
                           f"{team['priority']}/100)" for team in teams[:10])
        lines += [tr("Önce haber verilecek ekipler: {0}", names), ""]
    if report.get("architecture"):
        # An indented block: report text in it stays text.
        architecture = [re.sub(r"[\r\n]+", " ", line)[:400] for line in erosion.lines(report["architecture"])]
        lines += ["    " + line for line in architecture[:12]]
        if len(architecture) > 12:
            lines.append("    " + tr("Diğer mimari bulgular JSON raporunda."))
    return lines


def body(state, report, pull, run):
    text = t("pr.invalid") if report is None else "\n".join(report_lines(report, pull)).strip("\n")
    findings = (report or {}).get("findings", [])
    services = {hit.get("service") for item in findings for hit in item.get("consumers") or []}
    count = " · " + tr("{0} bulgu, {1} servis okuyor", len(findings), len(services)) if findings else ""
    return "\n\n".join([f"<!-- archguard:v1 head={pull.head} base={pull.base} run={run} state={state} -->",
                        "### 🛡️ ArchGuard AI", "**" + t(f"pr.title.{state}") + "**" + count, text,
                        t("pr.footer", run=run, head=pull.head[:8], base=pull.base[:8])])


def marker(text):
    # Only at the very start: report lines quoted further down can never pose as a marker.
    match = MARK.match(text or "")
    if not match:
        return None
    return dict(head=match[1], base=match[2], run=int(match[3]), state=match[4])


def read_report(path):
    try:
        report = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(report, dict) or report.get("result") not in ("PASSED", "FAILED"):
        return None
    return report


def publish(pull, report, client, run, write=True):
    """Returns {action, reason}; action is create, update or skip."""
    current = client.pull(pull.number)
    if not current or current.state != "open":
        return dict(action="skip", reason="closed")
    if current.source_repo_id and current.source_repo_id != pull.repo_id:
        return dict(action="skip", reason="other-repository")
    if current.head != pull.head:
        return dict(action="skip", reason="stale-head")
    if current.base != pull.base:
        return dict(action="skip", reason="stale-base")
    # Only comments written by this tool's own account count; anyone can paste a marker.
    mine = [c for c in client.comments(pull.number) if c.get("author") == client.author and marker(c["body"])]
    previous = mine[0] if mine else None
    seen = marker(previous["body"]) if previous else None
    if seen and seen["run"] == run:
        return dict(action="skip", reason="duplicate")
    if seen and seen["run"] > run:
        return dict(action="skip", reason="out-of-order")
    if report is None:
        if not seen or seen["head"] != pull.head:
            return dict(action="skip", reason="report-invalid")
        state = "unknown"
    elif report["result"] == "FAILED":
        state = "failed"
    else:
        state = "resolved" if seen and seen["state"] == "failed" else "passed"
    text = body(state, report, pull, run)
    if not write:
        return dict(action="dry-run", reason=state, body=text)
    if previous:
        client.update(pull.number, previous["id"], text)
        return dict(action="update", reason=state)
    client.create(pull.number, text)
    return dict(action="create", reason=state)


# -- provider clients (standard library only)
class Http:
    def __init__(self, base, headers):
        self.base, self.headers = base.rstrip("/"), headers

    def call(self, method, path, data=None):
        request = urllib.request.Request(self.base + path, method=method, headers=dict(self.headers),
                                         data=json.dumps(data).encode() if data is not None else None)
        if data is not None:
            request.add_header("Content-Type", "application/json")
        with urllib.request.urlopen(request, timeout=30) as response:
            raw = response.read()
        return json.loads(raw) if raw else None


class GitHub(Http):
    def __init__(self, repo, token, api="https://api.github.com"):
        super().__init__(api, {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
                               "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "archguard-ai"})
        self.repo = repo
        self.author = os.environ.get("ARCHGUARD_COMMENT_AUTHOR", "github-actions[bot]")

    def pull(self, number):
        data = self.call("GET", f"/repos/{self.repo}/pulls/{number}")
        return Pull("github", data["base"]["repo"]["id"], self.repo, number, data["head"]["sha"],
                    data["base"]["sha"], data["state"], (data["head"].get("repo") or {}).get("id", 0))

    def comments(self, number):
        rows = self.call("GET", f"/repos/{self.repo}/issues/{number}/comments?per_page=100") or []
        return [dict(id=row["id"], body=row.get("body") or "", author=(row.get("user") or {}).get("login"))
                for row in rows]

    def create(self, number, text):
        return self.call("POST", f"/repos/{self.repo}/issues/{number}/comments", {"body": text})

    def update(self, number, comment, text):
        return self.call("PATCH", f"/repos/{self.repo}/issues/comments/{comment}", {"body": text})


class GitLab(Http):
    def __init__(self, project_id, token, api):
        super().__init__(api, {"PRIVATE-TOKEN": token, "User-Agent": "archguard-ai"})
        self.project = project_id
        self._author = None

    @property
    def author(self):
        if self._author is None:
            self._author = (self.call("GET", "/user") or {}).get("username")
        return self._author

    def pull(self, number):
        data = self.call("GET", f"/projects/{self.project}/merge_requests/{number}")
        refs = data.get("diff_refs") or {}
        return Pull("gitlab", self.project, "", number, data.get("sha", ""), refs.get("base_sha", ""),
                    "open" if data.get("state") == "opened" else "closed", data.get("source_project_id", 0))

    def comments(self, number):
        rows = self.call("GET", f"/projects/{self.project}/merge_requests/{number}/notes?per_page=100") or []
        return [dict(id=row["id"], body=row.get("body") or "", author=(row.get("author") or {}).get("username"))
                for row in rows if not row.get("system")]

    def create(self, number, text):
        return self.call("POST", f"/projects/{self.project}/merge_requests/{number}/notes", {"body": text})

    def update(self, number, comment, text):
        return self.call("PUT", f"/projects/{self.project}/merge_requests/{number}/notes/{comment}", {"body": text})


def main(argv=None, env=None):
    env = os.environ if env is None else env
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("provider", choices=["github", "gitlab"])
    parser.add_argument("--event", type=Path, help=tr('GitHub olay dosyası (GITHUB_EVENT_PATH)'))
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--run", type=int, required=True)
    parser.add_argument("--targets", type=Path, default=TARGETS)
    args = parser.parse_args(argv)
    write = env.get("ARCHGUARD_COMMENT") == "1"
    try:
        allow = targets(args.targets)
        if args.provider == "github":
            payload = json.loads(args.event.read_text(encoding="utf-8"))
            pull = github_event(payload, allow)
            if env.get("GITHUB_REPOSITORY_ID") and int(env["GITHUB_REPOSITORY_ID"]) != pull.repo_id:
                raise Refused("repository")
            client = GitHub(pull.repo, env.get("GITHUB_TOKEN", ""), env.get("GITHUB_API_URL", "https://api.github.com"))
        else:
            pull = gitlab_event(gitlab_ci_event(env), allow)
            client = GitLab(pull.repo_id, env.get("ARCHGUARD_GITLAB_TOKEN", ""), env["CI_API_V4_URL"])
        if pull.state != "open":
            print(t("pr.closed"))
            return 0
        result = publish(pull, read_report(args.report), client, args.run, write)
    except Refused as error:
        print(t("pr.refused", reason=error))
        return 0
    except (KeyError, ValueError, OSError, urllib.error.URLError) as error:
        print(t("pr.error", error=error), file=sys.stderr)
        return 2
    if result["action"] == "dry-run":
        print(t("pr.dryrun") + "\n" + result["body"])
    else:
        print(t("pr.done", action=result["action"], reason=result["reason"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
