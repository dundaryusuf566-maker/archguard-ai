"""Read explicit pilot decisions, without executing any page content."""
from i18n import N_, tr
import base64
import hashlib
import http.client
import json
import os
import re
import tempfile
import time
from pathlib import Path
from html.parser import HTMLParser


# 12.4.1: the only source the pilot reads. One site, one space, one page, one rule schema.
SITE = "archguard-ai-lab.atlassian.net"
SPACE_KEY = "AA"
PAGE_ID = "65676"
PAGE_TITLE = "ADR-017"
CLOUD_ID = "ea424bf8-af77-473d-87c4-7a4d9314e33b"
PAGE_URL = f"https://{SITE}/wiki/spaces/{SPACE_KEY}/pages/{PAGE_ID}"
RULE_SCHEMA = 1  # ARCHGUARD_RULE with exactly id, section, status, contract, check, risk
ROOT = Path(__file__).resolve().parent
LOCAL_COPY = ROOT / "examples" / "ADR-017.md"
SNAPSHOT = ROOT / "lab-local" / "ADR-017.json"
SOURCE_KINDS = {
    "snapshot": N_("Yerel Markdown kopyası (examples/ADR-017.md; Confluence ile eşitlenmez)"),
    "local": N_("Yerel karar dosyası (--adr)"),
    "synced": N_("Eşitlenmiş Confluence kopyası"),
    "confluence": N_("Canlı okunan Confluence sayfası"),
}


class Paragraphs(HTMLParser):
    def __init__(self):
        super().__init__()
        self.lines = []
        self.parts = None

    def handle_starttag(self, tag, attrs):
        if tag == "p":
            self.parts = []

    def handle_data(self, data):
        if self.parts is not None:
            self.parts.append(data)

    def handle_endtag(self, tag):
        if tag == "p" and self.parts is not None:
            self.lines.append("".join(self.parts))
            self.parts = None


def unique_fields(pairs):
    if len(dict(pairs)) != len(pairs):
        raise ValueError(tr('ADR kaydında yinelenen alan'))
    return dict(pairs)


def parse_decision(text):
    entries = [line.strip() for line in text.splitlines() if line.strip().startswith("ARCHGUARD_RULE")]
    if len(entries) != 1 or not entries[0].startswith("ARCHGUARD_RULE "):
        raise ValueError(tr('Sayfada tam bir ARCHGUARD_RULE kaydı bekleniyor'))
    rule = json.loads(entries[0].split(" ", 1)[1], object_pairs_hook=unique_fields)
    if (not isinstance(rule, dict) or set(rule) != {"id", "section", "status", "contract", "check", "risk"}
            or not re.fullmatch(r"ADR-[0-9]{3,6}", str(rule["id"]))
            or type(rule["section"]) is not int or rule["section"] < 1
            or not isinstance(rule["contract"], str) or not rule["contract"].strip()
            or rule["check"] != "preserve-required-fields"
            or rule["status"] not in ("pilot", "accepted") or rule["risk"] != "high"):
        raise ValueError(tr('Geçersiz, etkin olmayan veya desteklenmeyen ADR kuralı'))
    rule["sha256"] = hashlib.sha256(entries[0].encode()).hexdigest()
    return rule


def page_content(page):
    try:
        if str(page["id"]) != PAGE_ID or page["status"] != "current":
            raise ValueError(tr('Confluence sayfası geçersiz veya güncel değil'))
        parser = Paragraphs()
        parser.feed(page["body"]["storage"]["value"])
        parser.close()
        version = page["version"]["number"]
        if type(version) is not int or version < 1:
            raise ValueError(tr('Confluence sürümü geçersiz'))
        return version, parser.lines
    except (KeyError, TypeError) as error:
        raise ValueError(tr('Eksik Confluence sayfa yanıtı')) from error


def page_decision(page):
    version, lines = page_content(page)
    rule = parse_decision("\n".join(lines))
    if rule["id"] != "ADR-017":
        raise ValueError(tr('Confluence karar kimliği geçersiz'))
    return dict(rule, url=PAGE_URL, version=version, source="confluence")


def fetch_decision(email=None, token=None):
    return page_decision(fetch_page(email, token))


def check_scope(page):
    """Refuse a page from another space, or with another title, even if the id matches (12.4.1)."""
    webui = str((page.get("_links") or {}).get("webui", ""))
    if f"/spaces/{SPACE_KEY}/pages/{PAGE_ID}" not in webui:
        raise ValueError(tr('Sayfa izin verilen {0} alanında değil', SPACE_KEY))
    if not str(page.get("title", "")).startswith(PAGE_TITLE):
        raise ValueError(tr('Sayfa başlığı {0} ile başlamıyor', PAGE_TITLE))
    return page


def fetch_page(email=None, token=None):
    email = email or os.getenv("CONFLUENCE_EMAIL")
    token = token or os.getenv("CONFLUENCE_API_TOKEN")
    if not email or not token:
        raise ValueError(tr('Canlı ADR için CONFLUENCE_EMAIL ve CONFLUENCE_API_TOKEN gerekli'))
    auth = base64.b64encode(f"{email}:{token}".encode()).decode()
    connection = http.client.HTTPSConnection("api.atlassian.com", timeout=12)
    try:
        connection.request("GET", f"/ex/confluence/{CLOUD_ID}/wiki/api/v2/pages/{PAGE_ID}?body-format=storage",
                           headers={"Authorization": "Basic " + auth, "Accept": "application/json"})
        response = connection.getresponse()
        if response.status != 200:
            raise ValueError(tr('Confluence sayfası okunamadı (HTTP {0})', response.status))
        body = response.read(2_000_001)
        if len(body) > 2_000_000:
            raise ValueError(tr('Confluence yanıtı boyut sınırını aşıyor'))
        return check_scope(json.loads(body))
    except http.client.HTTPException as error:
        raise ValueError(tr('Confluence bağlantısı başarısız')) from error
    finally:
        connection.close()


def canonical(rule):
    keys = ("id", "section", "status", "contract", "check", "risk")
    return "ARCHGUARD_RULE " + json.dumps({key: rule[key] for key in keys},
                                         ensure_ascii=False, separators=(",", ":"))


def failure_marker(path=SNAPSHOT):
    return path.with_name(path.stem + ".sync-failed.json")


def read_snapshot(path=SNAPSHOT):
    record = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_fields)
    if (not isinstance(record, dict) or record.get("page") != PAGE_URL
            or type(record.get("version")) is not int or record["version"] < 1
            or not isinstance(record.get("line"), str)):
        raise ValueError(tr('Geçersiz Confluence kopyası'))
    rule = parse_decision(record["line"])
    if rule["id"] != "ADR-017" or rule["sha256"] != record.get("sha256"):
        raise ValueError(tr('ADR-017 kopyası doğrulanamadı'))
    result = dict(rule, version=record["version"], source="synced", url=PAGE_URL)
    if isinstance(record.get("syncedAt"), int):
        result["syncedAt"] = record["syncedAt"]
    marker = failure_marker(path)
    if marker.is_file():
        # 12.4.2: after a failed sync the previous copy is still the last verified one, but not "current".
        failed = json.loads(marker.read_text(encoding="utf-8"))
        result["stale"] = {"failedAt": failed.get("at"), "reason": failed.get("reason", "")}
    return result


def describe(decision):
    """Which of the three sources a decision came from, in words (12.4.1)."""
    text = tr(SOURCE_KINDS.get(decision.get("source"), N_("Bilinmeyen kaynak")))
    if decision.get("source") in ("synced", "confluence"):
        text += tr(' · sayfa {0} · sürüm {1}', PAGE_ID, decision['version'])
    if decision.get("syncedAt"):
        text += tr(' · eşitlendi ') + time.strftime("%Y-%m-%d %H:%M", time.localtime(decision["syncedAt"]))
    if decision.get("stale"):
        text += tr(' · son eşitleme başarısız; bu kopya güncel olmayabilir')
    return text


def sync_decision(email=None, token=None, path=SNAPSHOT):
    """Refresh the synced copy. A failure is recorded, so the old copy is never shown as current."""
    marker = failure_marker(path)
    try:
        result = _sync(email, token, path)
    except (ValueError, OSError) as error:
        path.parent.mkdir(exist_ok=True)
        # The reason is our own message; it never holds the token.
        marker.write_text(json.dumps({"at": int(time.time()), "reason": str(error)[:200]}, ensure_ascii=False),
                          encoding="utf-8")
        raise
    marker.unlink(missing_ok=True)
    return result


def _sync(email, token, path):
    rule = fetch_decision(email, token)
    line = canonical(rule)
    normalized = parse_decision(line)
    record = dict(page=PAGE_URL, version=rule["version"], line=line, sha256=normalized["sha256"],
                  syncedAt=int(time.time()))
    path.parent.mkdir(exist_ok=True)
    lock = path.with_suffix(".lock")
    with lock.open("x") as handle:
        try:
            if path.exists():
                previous = read_snapshot(path)
                if previous["version"] > rule["version"]:
                    raise ValueError(tr('Daha eski Confluence sürümü reddedildi'))
                if previous["version"] == rule["version"]:
                    if canonical(previous) != line:
                        raise ValueError(tr('Aynı Confluence sürümünde kural değişti'))
                    previous.pop("stale", None)
                    return previous, False
            with tempfile.NamedTemporaryFile(dir=path.parent, delete=False, mode="w", encoding="utf-8") as tmp:
                temp = Path(tmp.name)
                json.dump(record, tmp, ensure_ascii=False, indent=2)
            try:
                saved = read_snapshot(temp)
                temp.replace(path)
                return saved, True
            finally:
                temp.unlink(missing_ok=True)
        finally:
            handle.close()
            lock.unlink()


def sources(live=False, email=None, token=None):
    """The three sources side by side: local Markdown, synced copy and (on request) the live page."""
    rows = []
    try:
        rule = parse_decision(LOCAL_COPY.read_text(encoding="utf-8-sig"))
        rows.append(dict(kind="snapshot", label=tr(SOURCE_KINDS["snapshot"]), version=None, sha256=rule["sha256"]))
    except (OSError, ValueError) as error:
        rows.append(dict(kind="snapshot", label=tr(SOURCE_KINDS["snapshot"]), error=str(error)))
    try:
        rule = read_snapshot()
        rows.append(dict(kind="synced", label=describe(rule), version=rule["version"], sha256=rule["sha256"],
                         stale=bool(rule.get("stale"))))
    except FileNotFoundError:
        rows.append(dict(kind="synced", label=tr(SOURCE_KINDS["synced"]), error=tr("henüz eşitlenmedi")))
    except ValueError as error:
        rows.append(dict(kind="synced", label=tr(SOURCE_KINDS["synced"]), error=str(error)))
    if live:
        try:
            rule = fetch_decision(email, token)
            rows.append(dict(kind="confluence", label=describe(rule), version=rule["version"], sha256=rule["sha256"]))
        except ValueError as error:
            rows.append(dict(kind="confluence", label=tr(SOURCE_KINDS["confluence"]), error=str(error)))
    found = [row["sha256"] for row in rows if "sha256" in row]
    return {"rows": rows, "compared": len(found), "agree": len(found) > 1 and len(set(found)) == 1}


if __name__ == "__main__":
    import sys
    if sys.argv[1:2] != ["sources"]:
        print(tr('Kullanım: python adr.py sources [--live]'), file=sys.stderr)
        sys.exit(2)
    result = sources(live="--live" in sys.argv)
    for row in result["rows"]:
        detail = row.get("error") or tr('kural özeti {0}', row['sha256'][:12])
        print(f"  {row['label']} · {detail}")
    if result["compared"] < 2:
        print(tr('Sonuç · karşılaştırılacak ikinci kaynak yok'))
    else:
        print(tr('Sonuç · ') + (tr('kaynaklardaki kural aynı') if result["agree"]
                            else tr('kaynaklar farklı; analiz raporu hangisinin kullanıldığını yazar')))
