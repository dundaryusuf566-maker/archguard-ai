"""Publish a commit-specific Code Insights report through the Pipelines proxy."""

from i18n import tr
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
        lines = lines[:7] + [tr("Diğer mimari bulgular JSON raporunda.")]
    if not findings:
        lines.append(tr('Sözleşme kontrolünde ihlal bulunmadı.'))
    else:
        services = {hit["service"] for item in findings for hit in item["consumers"]}
        lines.append(tr('Yüksek risk · {0} bulgu · {1} tespit edilen tüketici servis', len(findings), len(services)))
    if review:
        lines.extend(review_lines(review))
    for item in findings:
        lines.append(f"{item['contract']} · {item['path']}")
        if item.get("protocol"):
            lines.append(f"{item['rule']} · {item['change']}. {item['repair']['manual']}")
            continue
        if item["change"] == "deleted":
            lines.append(tr('Yayımlanmış sözleşme silindi. Mevcut sürümü geri yükleyin.'))
            continue
        if item["change"] in ("removed", "optional"):
            change = tr("kaldırıldı") if item["change"] == "removed" else tr("isteğe bağlı oldu")
            lines.append(tr('{0} · {1} {2}. Alanı zorunlu tutun veya yeni sürüm yayımlayın.', item['rule'], item['field'], change))
        else:
            import schema_compat
            detail = f" ({item['detail']})" if item.get("detail") else ""
            lines.append(f"{item['rule']} · {schema_compat.label(item['change'])}: {item['field']}{detail}")
        repair = item.get("repair")
        if repair:
            if "manual" in repair:
                lines.append(repair["manual"])
            elif repair["restore"]:
                lines.append(tr('Öneri · Yayımlanmış {0} tanımını geri yükleyip required listesine ekleyin.', repair['type']))
            else:
                lines.append(tr('Öneri · Tanımı koruyup alanı required listesine ekleyin.'))
        decision = item.get("decision", {})
        if decision.get("source") == "confluence":
            lines.append(tr('Confluence · sürüm {0} · {1}', decision['version'], decision['url']))
        elif decision.get("source") == "synced":
            stale = tr(" · son eşitleme başarısız") if decision.get("stale") else ""
            lines.append(tr('Confluence · yerel kopya · sürüm {0}{1}', decision['version'], stale))
        elif decision.get("source") in ("snapshot", "local"):
            lines.append(tr('Karar kaynağı · yerel kopya'))
        for role, key in ((tr("Üretici"), "producers"), (tr("Tüketici"), "consumers")):
            for hit in item[key]:
                lines.append(f"{role} · {hit['service']} · {hit['file']}:{hit['line']}")
        for chain in item.get("impact", {}).get("potential", {}).values():
            lines.append(tr('Olası dolaylı etki ({0}. derece) · ', len(chain)) + " -> ".join(chain))
        for edge in item.get("impact", {}).get("edges", []):
            source, target = edge["publisher"], edge["subscriber"]
            lines.append(f"{source['topic']} · {source['file']}:{source['line']} -> "
                         f"{target['file']}:{target['line']}")
    text = "\n".join(lines)
    return text if len(text) <= 1800 else text[:1750] + "\n" + tr("Devamı JSON raporunda.")


HEX40 = re.compile(r"[0-9a-f]{40}")


def validate_report(report):
    """A missing or damaged report is never published as a pass (12.2.3)."""
    if not isinstance(report, dict):
        raise ValueError(tr('Rapor bir JSON nesnesi değil'))
    if report.get("result") not in ("PASSED", "FAILED"):
        raise ValueError(tr('Rapor sonucu PASSED veya FAILED değil'))
    for key in ("base", "head"):
        if not isinstance(report.get(key), str) or not HEX40.fullmatch(report[key]):
            raise ValueError(tr('Rapordaki {0} commit kimliği geçersiz', key))
    if not isinstance(report.get("findings"), list):
        raise ValueError(tr('Rapordaki bulgu listesi eksik'))
    policy = report.get("policy")
    if not isinstance(policy, dict) or not policy.get("id") or not str(policy.get("digest", "")).startswith("sha256:"):
        raise ValueError(tr('Raporda karar veren mimari politika kimliği yok'))
    if report["result"] == "PASSED" and report["findings"]:
        raise ValueError(tr('Bulgusu olan rapor geçti olarak işaretlenmiş'))
    return report


def policy_line(policy):
    version = tr(" · sürüm {0}", policy["version"]) if "version" in policy else ""
    return tr("Politika · {0}{1} · {2}", policy["id"], version, policy["digest"][:19])


def report_payload(report, repo, build, pr):
    validate_report(report)
    return {
        "title": f"ArchGuard AI · PR #{pr}", "report_type": "TEST", "reporter": "ArchGuard AI",
        "result": report["result"],
        "details": (f"AG87 {report['base']} {report['head']}\n" + policy_line(report["policy"]) + "\n"
                    # the policy line is the second line; drop the architecture summary's own copy
                    + "\n".join(line for line in summary(report["findings"], report.get("review"),
                                                          report.get("architecture")).splitlines()
                                 if not line.startswith(tr("Politika ·")))),
        "link": f"https://bitbucket.org/{repo}/pipelines/results/{build}",
    }


def publish(report, env):
    for key, variable in (("head", "BITBUCKET_COMMIT"), ("base", "BITBUCKET_PR_DESTINATION_COMMIT")):
        revision = git(".", "rev-parse", "--verify", "--end-of-options", env[variable] + "^{commit}")
        if report[key] != revision.decode().strip():
            raise ValueError(tr('{0} raporla eşleşmiyor', variable))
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
        print(tr('Rapor yayımlanmadı: {0}', error), file=sys.stderr)
        sys.exit(2)
    publish(document, os.environ)
