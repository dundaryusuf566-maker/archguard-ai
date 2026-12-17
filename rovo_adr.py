"""Prepare ADR prose for Rovo and review an untrusted proposal locally."""
import argparse
import json
import os
import re
import sys
from getpass import getpass
from pathlib import Path

import adr


ROOT = Path(__file__).resolve().parent
CONTRACT = json.loads((ROOT / "contracts/payment-completed-v1.json").read_text(encoding="utf-8"))["$id"]


class Sections(adr.Paragraphs):
    def handle_starttag(self, tag, attrs):
        super().handle_starttag("p" if re.fullmatch("h[1-6]", tag) else tag, attrs)

    def handle_endtag(self, tag):
        super().handle_endtag("p" if re.fullmatch("h[1-6]", tag) else tag)


def prepare(page):
    version, _ = adr.page_content(page)
    if not re.match(r"ADR-017\b", page.get("title", "")):
        raise ValueError("ADR-017 başlığı bekleniyor")
    parser = Sections()
    parser.feed(page["body"]["storage"]["value"])
    parser.close()
    sections = {}
    current = None
    for line in parser.lines:
        line = " ".join(line.split())
        if "ARCHGUARD_" in line or not line:
            continue
        heading = re.match(r"^§\s*(\d+)\b", line)
        if heading:
            current = heading[1]
            if current in sections:
                raise ValueError("Tekrarlanan bölüm")
            sections[current] = []
        elif current and "denetim kaydı" not in line.lower():
            sections[current].append(line)
    if not any(sections.values()):
        raise ValueError("Numaralı ADR bölümü bulunamadı")
    return dict(id="ADR-017", version=version, contract=CONTRACT, sections=sections)


def review(source, text):
    prefix = "ARCHGUARD_DRAFT "
    if not text.startswith(prefix) or len(text.splitlines()) != 1:
        raise ValueError("Tek bir ARCHGUARD_DRAFT satırı bekleniyor")
    draft = json.loads(text[len(prefix):], object_pairs_hook=adr.unique_fields)
    if (not isinstance(draft, dict) or set(draft) != {"id", "section", "version", "contract", "check", "evidence"}
            or not isinstance(source, dict) or not isinstance(source.get("sections"), dict)
            or draft["id"] != "ADR-017" or draft["id"] != source.get("id")
            or draft["contract"] != CONTRACT or source.get("contract") != CONTRACT
            or type(draft["version"]) is not int or draft["version"] < 1
            or type(source.get("version")) is not int or draft["version"] != source["version"]
            or type(draft["section"]) is not int or draft["section"] < 1
            or draft["check"] != "preserve-required-fields"):
        raise ValueError("Karar, sürüm, sözleşme veya kural uyuşmuyor")
    lines = source["sections"].get(str(draft["section"]))
    quote = draft["evidence"]
    if (not isinstance(lines, list) or not all(isinstance(line, str) for line in lines)
            or not isinstance(quote, str) or len(quote) > 500
            or quote not in re.split(r"(?<=[.!?])\s+", " ".join(lines))
            or not all(re.search(pattern, quote, re.I) for pattern in
                       ("zorunlu alan", "aynı sürüm", r"korunur|korunmalı|korunması zorunlu"))):
        raise ValueError("Kaynak bölümünde destekleyici tam cümle bulunamadı")
    return adr.parse_decision(adr.canonical(dict(draft, risk="high", status="pilot")))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    create = sub.add_parser("prepare")
    create.add_argument("output", type=Path)
    check = sub.add_parser("review")
    check.add_argument("source", type=Path)
    check.add_argument("draft", type=Path)
    check.add_argument("--approve", type=Path, help="Yeni yerel pilot kural dosyası")
    args = parser.parse_args()
    try:
        if args.command == "prepare":
            email = os.getenv("CONFLUENCE_EMAIL") or input("Atlassian e-posta adresi: ").strip()
            token = os.getenv("CONFLUENCE_API_TOKEN") or getpass("Confluence API belirteci: ")
            data = prepare(adr.fetch_page(email, token))
            with args.output.open("x", encoding="utf-8") as out:
                json.dump(data, out, ensure_ascii=False, indent=2)
            return 0
        source = json.loads(args.source.read_text(encoding="utf-8-sig"), object_pairs_hook=adr.unique_fields)
        rule = review(source, args.draft.read_text(encoding="utf-8-sig").strip())
        print(f"ADR-017 §{rule['section']} · v{source['version']} · {CONTRACT}")
        print(*source["sections"][str(rule["section"])], sep="\n")
        print("Pilot önerisi · zorunlu alanları koru · yüksek risk")
        if args.approve:
            with args.approve.open("x", encoding="utf-8") as out:
                out.write(adr.canonical(rule) + "\n")
        return 0
    except (ValueError, OSError, EOFError) as error:
        print(error, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
