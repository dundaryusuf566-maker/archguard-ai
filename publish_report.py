"""Publish a commit-specific Code Insights report through the Pipelines proxy."""

import http.client
import json
import os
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
            lines.append(f"Confluence · yerel kopya · sürüm {decision['version']}")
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


def report_payload(report, repo, build, pr):
    return {
        "title": f"ArchGuard AI · PR #{pr}", "report_type": "TEST", "reporter": "ArchGuard AI",
        "result": report["result"],
        "details": (f"AG87 {report['base']} {report['head']}\n"
                    + summary(report["findings"], report.get("review"), report.get("architecture"))),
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
    publish(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")), os.environ)
