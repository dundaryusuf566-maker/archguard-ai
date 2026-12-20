"""Publish a commit-specific Code Insights report through the Pipelines proxy."""

import http.client
import json
import os
import re
import sys
from pathlib import Path

from archguard import git
import erosion
from ownership import review_lines


def summary(findings, review=None, architecture=None):
    lines = list(erosion.lines(architecture)) if architecture else []
    if len(lines) > 7:
        lines = lines[:7] + ["Diğer mimari bulgular JSON raporunda."]
    if not findings:
        lines.append("Sözleşme kontrolünde ihlal bulunmadı.")
    else:
        services = {hit["service"] for item in findings for hit in item["consumers"]}
        lines.append(f"Yüksek risk · {len(findings)} bulgu · {len(services)} tespit edilen tüketici servis")
    if review:
        lines.extend(review_lines(review))
    for item in findings:
        lines.append(f"{item['contract']} · {item['path']}")
        if item.get("protocol"):
            lines.append(f"{item['rule']} · {item['change']}. {item['repair']['manual']}")
            continue
        if item["change"] == "deleted":
            lines.append("Yayımlanmış sözleşme silindi. Mevcut sürümü geri yükleyin.")
            continue
        change = "kaldırıldı" if item["change"] == "removed" else "isteğe bağlı oldu"
        lines.append(f"{item['rule']} · {item['field']} {change}. Alanı zorunlu tutun veya yeni sürüm yayımlayın.")
        repair = item.get("repair")
        if repair:
            if "manual" in repair:
                lines.append(repair["manual"])
            elif repair["restore"]:
                lines.append(f"Öneri · Yayımlanmış {repair['type']} tanımını geri yükleyip required listesine ekleyin.")
            else:
                lines.append("Öneri · Tanımı koruyup alanı required listesine ekleyin.")
        decision = item.get("decision", {})
        if decision.get("source") == "confluence":
            lines.append(f"Confluence · sürüm {decision['version']} · {decision['url']}")
        elif decision.get("source") == "synced":
            stale = " · son eşitleme başarısız" if decision.get("stale") else ""
            lines.append(f"Confluence · yerel kopya · sürüm {decision['version']}{stale}")
        elif decision.get("source") in ("snapshot", "local"):
            lines.append("Karar kaynağı · yerel kopya")
        for role, key in (("Üretici", "producers"), ("Tüketici", "consumers")):
            for hit in item[key]:
                lines.append(f"{role} · {hit['service']} · {hit['file']}:{hit['line']}")
        for chain in item.get("impact", {}).get("potential", {}).values():
            lines.append(f"Olası dolaylı etki ({len(chain)}. derece) · " + " -> ".join(chain))
        for edge in item.get("impact", {}).get("edges", []):
            source, target = edge["publisher"], edge["subscriber"]
            lines.append(f"{source['topic']} · {source['file']}:{source['line']} -> "
                         f"{target['file']}:{target['line']}")
    text = "\n".join(lines)
    return text if len(text) <= 1800 else text[:1750] + "\nDevamı JSON raporunda."


HEX40 = re.compile(r"[0-9a-f]{40}")


def validate_report(report):
    """A missing or damaged report is never published as a pass (12.2.3)."""
    if not isinstance(report, dict):
        raise ValueError("Rapor bir JSON nesnesi değil")
    if report.get("result") not in ("PASSED", "FAILED"):
        raise ValueError("Rapor sonucu PASSED veya FAILED değil")
    for key in ("base", "head"):
        if not isinstance(report.get(key), str) or not HEX40.fullmatch(report[key]):
            raise ValueError(f"Rapordaki {key} commit kimliği geçersiz")
    if not isinstance(report.get("findings"), list):
        raise ValueError("Rapordaki bulgu listesi eksik")
    policy = report.get("policy")
    if not isinstance(policy, dict) or not policy.get("id") or not str(policy.get("digest", "")).startswith("sha256:"):
        raise ValueError("Raporda karar veren mimari politika kimliği yok")
    if report["result"] == "PASSED" and report["findings"]:
        raise ValueError("Bulgusu olan rapor geçti olarak işaretlenmiş")
    return report


def policy_line(policy):
    version = f" · sürüm {policy['version']}" if "version" in policy else ""
    return f"Politika · {policy['id']}{version} · {policy['digest'][:19]}"


def report_payload(report, repo, build, pr):
    validate_report(report)
    return {
        "title": f"ArchGuard AI · PR #{pr}", "report_type": "TEST", "reporter": "ArchGuard AI",
        "result": report["result"],
        "details": (f"AG87 {report['base']} {report['head']}\n" + policy_line(report["policy"]) + "\n"
                    # the policy line is the second line; drop the architecture summary's own copy
                    + "\n".join(line for line in summary(report["findings"], report.get("review"),
                                                          report.get("architecture")).splitlines()
                                 if not line.startswith("Politika ·"))),
        "link": f"https://bitbucket.org/{repo}/pipelines/results/{build}",
    }


def publish(report, env):
    for key, variable in (("head", "BITBUCKET_COMMIT"), ("base", "BITBUCKET_PR_DESTINATION_COMMIT")):
        revision = git(".", "rev-parse", "--verify", "--end-of-options", env[variable] + "^{commit}")
        if report[key] != revision.decode().strip():
            raise ValueError(f"{variable} raporla eşleşmiyor")
    repo = env["BITBUCKET_REPO_FULL_NAME"]
    build = int(env["BITBUCKET_BUILD_NUMBER"])
    pr = int(env["BITBUCKET_PR_ID"])
    payload = report_payload(report, repo, build, pr)
    url = f"http://api.bitbucket.org/2.0/repositories/{repo}/commit/{report['head']}/reports/archguard-{build}"
    connection = http.client.HTTPConnection("localhost", 29418, timeout=20)
    try:
        connection.request("PUT", url, json.dumps(payload), {"Content-Type": "application/json"})
        response = connection.getresponse()
        if not 200 <= response.status < 300:
            raise RuntimeError(f"Code Insights HTTP {response.status}: {response.read(500)!r}")
        print(f"ArchGuard Code Insights · PR #{pr} · {response.status}")
    finally:
        connection.close()


if __name__ == "__main__":
    try:
        document = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
        validate_report(document)
    except (OSError, ValueError) as error:
        print(f"Rapor yayımlanmadı: {error}", file=sys.stderr)
        sys.exit(2)
    publish(document, os.environ)
