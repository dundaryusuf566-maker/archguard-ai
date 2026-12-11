"""Publish a commit-specific Code Insights report through the Pipelines proxy."""

import http.client
import json
import os
import sys
from pathlib import Path

from archguard import git


def summary(findings):
    if not findings:
        return "ADR-017 §3 kontrolünde ihlal bulunmadı."
    services = {hit["service"] for item in findings for hit in item["consumers"]}
    lines = [f"Yüksek risk · {len(findings)} bulgu · {len(services)} tespit edilen tüketici servis"]
    for item in findings:
        lines.append(f"{item['contract']} · {item['path']}")
        if item["change"] == "deleted":
            lines.append("Yayımlanmış sözleşme silindi. Mevcut sürümü geri yükleyin.")
            continue
        change = "kaldırıldı" if item["change"] == "removed" else "isteğe bağlı oldu"
        lines.append(f"{item['rule']} · {item['field']} {change}. Alanı zorunlu tutun veya yeni sürüm yayımlayın.")
        for role, key in (("Üretici", "producers"), ("Tüketici", "consumers")):
            for hit in item[key]:
                lines.append(f"{role} · {hit['service']} · {hit['file']}:{hit['line']}")
    text = "\n".join(lines)
    return text if len(text) <= 1800 else text[:1750] + "\nDevamı JSON raporunda."


def publish(report, env):
    for key, variable in (("head", "BITBUCKET_COMMIT"), ("base", "BITBUCKET_PR_DESTINATION_COMMIT")):
        revision = git(".", "rev-parse", "--verify", "--end-of-options", env[variable] + "^{commit}")
        if report[key] != revision.decode().strip():
            raise ValueError(f"{variable} raporla eşleşmiyor")
    repo = env["BITBUCKET_REPO_FULL_NAME"]
    build = int(env["BITBUCKET_BUILD_NUMBER"])
    pr = int(env["BITBUCKET_PR_ID"])
    payload = {
        "title": f"ArchGuard AI · PR #{pr}", "report_type": "TEST", "reporter": "ArchGuard AI",
        "result": report["result"], "details": summary(report["findings"]),
        "link": f"https://bitbucket.org/{repo}/pipelines/results/{build}",
    }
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
