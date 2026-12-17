"""Read explicit pilot decisions, without executing any page content."""
import base64
import hashlib
import http.client
import json
import os
import re
import tempfile
from pathlib import Path
from html.parser import HTMLParser


PAGE_ID = "65676"
CLOUD_ID = "ea424bf8-af77-473d-87c4-7a4d9314e33b"
PAGE_URL = f"https://archguard-ai-lab.atlassian.net/wiki/spaces/AA/pages/{PAGE_ID}"
SNAPSHOT = Path(__file__).resolve().parent / "lab-local" / "ADR-017.json"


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
        raise ValueError("ADR kaydında yinelenen alan")
    return dict(pairs)


def parse_decision(text):
    entries = [line.strip() for line in text.splitlines() if line.strip().startswith("ARCHGUARD_RULE")]
    if len(entries) != 1 or not entries[0].startswith("ARCHGUARD_RULE "):
        raise ValueError("Sayfada tam bir ARCHGUARD_RULE kaydı bekleniyor")
    rule = json.loads(entries[0].split(" ", 1)[1], object_pairs_hook=unique_fields)
    if (not isinstance(rule, dict) or set(rule) != {"id", "section", "status", "contract", "check", "risk"}
            or not re.fullmatch(r"ADR-[0-9]{3,6}", str(rule["id"]))
            or type(rule["section"]) is not int or rule["section"] < 1
            or not isinstance(rule["contract"], str) or not rule["contract"].strip()
            or rule["check"] != "preserve-required-fields"
            or rule["status"] not in ("pilot", "accepted") or rule["risk"] != "high"):
        raise ValueError("Geçersiz, etkin olmayan veya desteklenmeyen ADR kuralı")
    rule["sha256"] = hashlib.sha256(entries[0].encode()).hexdigest()
    return rule


def page_content(page):
    try:
        if str(page["id"]) != PAGE_ID or page["status"] != "current":
            raise ValueError("Confluence sayfası geçersiz veya güncel değil")
        parser = Paragraphs()
        parser.feed(page["body"]["storage"]["value"])
        parser.close()
        version = page["version"]["number"]
        if type(version) is not int or version < 1:
            raise ValueError("Confluence sürümü geçersiz")
        return version, parser.lines
    except (KeyError, TypeError) as error:
        raise ValueError("Eksik Confluence sayfa yanıtı") from error


def page_decision(page):
    version, lines = page_content(page)
    rule = parse_decision("\n".join(lines))
    if rule["id"] != "ADR-017":
        raise ValueError("Confluence karar kimliği geçersiz")
    return dict(rule, url=PAGE_URL, version=version, source="confluence")


def fetch_decision(email=None, token=None):
    return page_decision(fetch_page(email, token))


def fetch_page(email=None, token=None):
    email = email or os.getenv("CONFLUENCE_EMAIL")
    token = token or os.getenv("CONFLUENCE_API_TOKEN")
    if not email or not token:
        raise ValueError("Canlı ADR için CONFLUENCE_EMAIL ve CONFLUENCE_API_TOKEN gerekli")
    auth = base64.b64encode(f"{email}:{token}".encode()).decode()
    connection = http.client.HTTPSConnection("api.atlassian.com", timeout=12)
    try:
        connection.request("GET", f"/ex/confluence/{CLOUD_ID}/wiki/api/v2/pages/{PAGE_ID}?body-format=storage",
                           headers={"Authorization": "Basic " + auth, "Accept": "application/json"})
        response = connection.getresponse()
        if response.status != 200:
            raise ValueError(f"Confluence sayfası okunamadı (HTTP {response.status})")
        body = response.read(2_000_001)
        if len(body) > 2_000_000:
            raise ValueError("Confluence yanıtı boyut sınırını aşıyor")
        return json.loads(body)
    except http.client.HTTPException as error:
        raise ValueError("Confluence bağlantısı başarısız") from error
    finally:
        connection.close()


def canonical(rule):
    keys = ("id", "section", "status", "contract", "check", "risk")
    return "ARCHGUARD_RULE " + json.dumps({key: rule[key] for key in keys},
                                         ensure_ascii=False, separators=(",", ":"))


def read_snapshot(path=SNAPSHOT):
    record = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_fields)
    if (not isinstance(record, dict) or record.get("page") != PAGE_URL
            or type(record.get("version")) is not int or record["version"] < 1
            or not isinstance(record.get("line"), str)):
        raise ValueError("Geçersiz Confluence kopyası")
    rule = parse_decision(record["line"])
    if rule["id"] != "ADR-017" or rule["sha256"] != record.get("sha256"):
        raise ValueError("ADR-017 kopyası doğrulanamadı")
    return dict(rule, version=record["version"], source="synced", url=PAGE_URL)


def sync_decision(email=None, token=None, path=SNAPSHOT):
    rule = fetch_decision(email, token)
    line = canonical(rule)
    normalized = parse_decision(line)
    record = dict(page=PAGE_URL, version=rule["version"], line=line, sha256=normalized["sha256"])
    path.parent.mkdir(exist_ok=True)
    lock = path.with_suffix(".lock")
    with lock.open("x") as handle:
        try:
            if path.exists():
                previous = read_snapshot(path)
                if previous["version"] > rule["version"]:
                    raise ValueError("Daha eski Confluence sürümü reddedildi")
                if previous["version"] == rule["version"]:
                    if canonical(previous) != line:
                        raise ValueError("Aynı Confluence sürümünde kural değişti")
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
