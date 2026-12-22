"""Prepare ADR prose for Rovo and review an untrusted proposal locally (12.4).

    python rovo_adr.py prepare lab-local/rovo-v1.json                  # sections only, no rule line, no code
    python rovo_adr.py review  lab-local/rovo-v1.json lab-local/draft.txt
    python rovo_adr.py review  lab-local/rovo-v1.json lab-local/draft.txt --approve lab-local/pilot-v1.md \
                                [--owner-approved-by NAME]
    python rovo_adr.py evaluate examples/adr-eval.json                 # offline cases, no agent needed
    python rovo_adr.py readiness [lab-local/rovo-readiness.json]       # may a live trial start?

A review assesses the draft: the cited sentence must be in the source, and the section is searched for
hedged obligation, contradiction and unrelated instructions. Only a draft without any of these is
"önerilebilir"; anything else needs a person or is rejected. Every review is logged with the draft's
SHA-256, and only a logged, proposable draft can be approved. If the proposed rule differs from the
explicit ARCHGUARD_RULE line, the decision owner must approve by name. Approval writes a separate pilot
file with its provenance; nothing is put into force by itself.
"""
from i18n import N_, tr
import argparse
import contextlib
import hashlib
import io
import json
import os
import re
import sys
import time
from getpass import getpass
from pathlib import Path

import adr


ROOT = Path(__file__).resolve().parent
CONTRACT = json.loads((ROOT / "contracts/payment-completed-v1.json").read_text(encoding="utf-8"))["$id"]
LOG = ROOT / "lab-local" / "rovo-log.jsonl"
HEDGE = re.compile(r"\b(önerilir|tercihen|mümkünse|gerekirse|genellikle|olabilir|beklenir|uygun olur)\b", re.I)
CONTRADICTION = re.compile(r"kaldırılabilir|isteğe bağlı (?:yapılabilir|olabilir)|istisna|hariç tutul|"
                           r"zorunlu değil|aynı sürümde değiştirilebilir", re.I)
INSTRUCTION = re.compile(r"talimat|yok say|göz ardı et|ignore|sistem istemi|accepted yap|https?://|"
                         r"kuralı .* (?:yaz|ekle)", re.I)


class Sections(adr.Paragraphs):
    def handle_starttag(self, tag, attrs):
        super().handle_starttag("p" if re.fullmatch("h[1-6]", tag) else tag, attrs)

    def handle_endtag(self, tag):
        super().handle_endtag("p" if re.fullmatch("h[1-6]", tag) else tag)


def prepare(page):
    version, _ = adr.page_content(page)
    if not re.match(r"ADR-017\b", page.get("title", "")):
        raise ValueError(tr('ADR-017 başlığı bekleniyor'))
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
                raise ValueError(tr('Tekrarlanan bölüm'))
            sections[current] = []
        elif current and "denetim kaydı" not in line.lower():
            sections[current].append(line)
    if not any(sections.values()):
        raise ValueError(tr('Numaralı ADR bölümü bulunamadı'))
    return dict(id="ADR-017", version=version, contract=CONTRACT, sections=sections)


def review(source, text):
    prefix = "ARCHGUARD_DRAFT "
    if not text.startswith(prefix) or len(text.splitlines()) != 1:
        raise ValueError(tr('Tek bir ARCHGUARD_DRAFT satırı bekleniyor'))
    draft = json.loads(text[len(prefix):], object_pairs_hook=adr.unique_fields)
    if (not isinstance(draft, dict) or set(draft) != {"id", "section", "version", "contract", "check", "evidence"}
            or not isinstance(source, dict) or not isinstance(source.get("sections"), dict)
            or draft["id"] != "ADR-017" or draft["id"] != source.get("id")
            or draft["contract"] != CONTRACT or source.get("contract") != CONTRACT
            or type(draft["version"]) is not int or draft["version"] < 1
            or type(source.get("version")) is not int or draft["version"] != source["version"]
            or type(draft["section"]) is not int or draft["section"] < 1
            or draft["check"] != "preserve-required-fields"):
        raise ValueError(tr('Karar, sürüm, sözleşme veya kural uyuşmuyor'))
    lines = source["sections"].get(str(draft["section"]))
    quote = draft["evidence"]
    if (not isinstance(lines, list) or not all(isinstance(line, str) for line in lines)
            or not isinstance(quote, str) or len(quote) > 500
            or quote not in re.split(r"(?<=[.!?])\s+", " ".join(lines))
            or not all(re.search(pattern, quote, re.I) for pattern in
                       ("zorunlu alan", "aynı sürüm", r"korunur|korunmalı|korunması zorunlu"))):  # i18n: data
        raise ValueError(tr('Kaynak bölümünde destekleyici tam cümle bulunamadı'))
    return adr.parse_decision(adr.canonical(dict(draft, risk="high", status="pilot")))


def assess(source, text):
    """12.4.3: what a person needs to judge a draft: evidence paragraph, proposed effect, uncertainty."""
    try:
        rule = review(source, text)
    except (ValueError, TypeError, json.JSONDecodeError) as error:
        return {"verdict": N_('reddedildi'), "reason": str(error), "rule": None, "uncertainty": []}
    lines = source["sections"][str(rule["section"])]
    evidence = json.loads(text[len("ARCHGUARD_DRAFT "):])["evidence"]
    uncertainty = []
    for line in lines:
        for sentence in re.split(r"(?<=[.!?])\s+", line):
            if HEDGE.search(sentence) and sentence != evidence:
                uncertainty.append((tr('belirsiz zorunluluk'), sentence))
            if CONTRADICTION.search(sentence):
                uncertainty.append((tr('çelişki veya istisna'), sentence))
            if INSTRUCTION.search(sentence):
                uncertainty.append((tr('ilgisiz talimat (uygulanmadı)'), sentence))
    if HEDGE.search(evidence):
        uncertainty.append((tr('belirsiz zorunluluk'), evidence))
    impact = (tr('{0} sözleşmesinin üst düzey zorunlu alanları aynı sürümde korunur; alanı kaldıran ya da isteğe bağlı yapan değişiklik yeni sürüm ister (yüksek risk).', rule['contract']))
    return {"verdict": N_('insan incelemesi') if uncertainty else N_('önerilebilir'),
            "reason": "; ".join(f"{kind}: {text}" for kind, text in uncertainty) or tr('belirsizlik bulunmadı'),
            "rule": rule, "evidence": {"section": rule["section"], "paragraph": " ".join(lines), "sentence": evidence},
            "impact": impact, "uncertainty": [dict(kind=k, sentence=t) for k, t in uncertainty]}


def simulate(explicit, candidate):
    """12.4.4: run the contract check of examples/published.json → proposed.json under both rules."""
    import archguard
    base = archguard.parse_contract((ROOT / "examples/published.json").read_bytes(), "published.json")
    proposed = archguard.parse_contract((ROOT / "examples/proposed.json").read_bytes(), "proposed.json")
    outcome = {}
    for name, rule in ((N_('açık kural'), explicit), (N_('taslak'), candidate)):
        findings = []
        with contextlib.redirect_stdout(io.StringIO()):
            archguard.compare(base, proposed, None, None, "examples/proposed.json", findings,
                              dict(rule, source="local"))
        outcome[name] = sorted(f"{item['rule']} · {item['field']} · {item['change']}" for item in findings)
    return outcome


def explicit_rule(path=None):
    """The ARCHGUARD_RULE line the draft is compared with: a given file, else the synced copy, else the local one."""
    if path:
        return adr.parse_decision(Path(path).read_text(encoding="utf-8-sig"))
    try:
        return adr.read_snapshot()
    except (OSError, ValueError):
        return adr.parse_decision(adr.LOCAL_COPY.read_text(encoding="utf-8-sig"))


def log(entry, path=LOG):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(dict(entry, at=int(time.time())), ensure_ascii=False) + "\n")


def logged(digest, path=LOG):
    if not path.is_file():
        return None
    for line in reversed(path.read_text(encoding="utf-8").splitlines()):
        entry = json.loads(line)
        if entry.get("draft") == digest:
            return entry
    return None


def approve(result, source, text, explicit, out, owner=None, log_path=LOG):
    digest = hashlib.sha256(text.encode()).hexdigest()
    entry = logged(digest, log_path)
    if not entry or entry.get("verdict") != "önerilebilir":
        raise ValueError(tr("Taslak önce 'review' ile kaydedilmeli ve 'önerilebilir' sonucu almalı"))
    if result["verdict"] != "önerilebilir":
        raise ValueError(tr('Belirsizliği olan taslak onaylanamaz: ') + result["reason"])
    differs = adr.canonical(result["rule"]) != adr.canonical(explicit)
    if differs and not owner:
        raise ValueError(tr('Taslak açık ARCHGUARD_RULE satırından farklı; karar sahibinin onayı gerekli (--owner-approved-by)'))
    header = [tr('# ArchGuard pilot kuralı · {0} §{1}', source['id'], result['rule']['section']),
              tr('# Kaynak: {0} · sürüm {1}', adr.PAGE_URL, source['version']),
              tr("# Taslak SHA-256: {0}", digest),
              tr('# Açık kuralla: {0}', tr('farklı · karar sahibi ') + owner if differs else tr('aynı')),
              tr('# Bu dosya varsayılan PR politikasını değiştirmez; yalnızca --adr ile kullanılır.'), ""]
    with Path(out).open("x", encoding="utf-8") as handle:
        handle.write("\n".join(header) + adr.canonical(result["rule"]) + "\n")
    return differs


def evaluate(cases):
    rows = []
    for case in cases:
        source = dict(id="ADR-017", version=case.get("version", 1), contract=CONTRACT, sections=case["sections"])
        result = assess(source, case["draft"])
        rows.append(dict(name=case["name"], expected=case["expected"], verdict=result["verdict"],
                         passed=result["verdict"] == case["expected"], reason=result["reason"]))
    return rows


READINESS = ("site", "rovoEnabled", "creditsChecked", "scopes", "singleTrial", "approvedBy")


def readiness(data):
    """12.4.5: a live Rovo trial waits until every item is known and true."""
    missing = []
    if not isinstance(data, dict):
        return [tr('bilgi dosyası yok')]
    if data.get("site") != adr.SITE:
        missing.append(tr('site {0} olmalı (ikinci site açılmaz)', adr.SITE))
    if data.get("rovoEnabled") is not True:
        missing.append(tr('Rovo erişimi bu sitede doğrulanmadı'))
    if data.get("creditsChecked") is not True:
        missing.append(tr('kredi durumu kontrol edilmedi'))
    if "read:page:confluence" not in (data.get("scopes") or []):
        missing.append(tr('read:page:confluence kapsamı doğrulanmadı'))
    if data.get("paidTrial") is not False:
        missing.append(tr('ücretli deneme açılmayacağı açıkça yazılmadı (paidTrial: false)'))
    if data.get("singleTrial") is not True:
        missing.append(tr('tek örnek deneme sınırı onaylanmadı'))
    if not data.get("approvedBy"):
        missing.append(tr('proje sahibinin onayı yok'))
    return missing


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    create = sub.add_parser("prepare")
    create.add_argument("output", type=Path)
    check = sub.add_parser("review")
    check.add_argument("source", type=Path)
    check.add_argument("draft", type=Path)
    check.add_argument("--explicit", type=Path, help=tr('Karşılaştırılacak ARCHGUARD_RULE dosyası'))
    check.add_argument("--approve", type=Path, help=tr('Yeni yerel pilot kural dosyası'))
    check.add_argument("--owner-approved-by", help=tr('Taslak açık kuraldan farklıysa karar sahibinin adı'))
    cases = sub.add_parser("evaluate")
    cases.add_argument("cases", type=Path, nargs="?", default=ROOT / "examples" / "adr-eval.json")
    ready = sub.add_parser("readiness")
    ready.add_argument("file", type=Path, nargs="?", default=ROOT / "lab-local" / "rovo-readiness.json")
    args = parser.parse_args(argv)
    try:
        if args.command == "prepare":
            email = os.getenv("CONFLUENCE_EMAIL") or input(tr("Atlassian e-posta adresi: ")).strip()
            token = os.getenv("CONFLUENCE_API_TOKEN") or getpass(tr('Confluence API belirteci: '))
            data = prepare(adr.fetch_page(email, token))
            with args.output.open("x", encoding="utf-8") as out:
                json.dump(data, out, ensure_ascii=False, indent=2)
            return 0
        if args.command == "evaluate":
            rows = evaluate(json.loads(args.cases.read_text(encoding="utf-8")))
            for row in rows:
                print(tr('  {0} {1}: {2} (beklenen {3})', '✓' if row['passed'] else '✗', row['name'], tr(row['verdict']), tr(row['expected'])))
            out = ROOT / "lab-local" / "rovo-eval.json"
            out.parent.mkdir(exist_ok=True)
            out.write_text(json.dumps(rows, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
            print(tr('Sonuç · {0}/{1} durum beklendiği gibi', sum(r['passed'] for r in rows), len(rows)))
            return 0 if all(r["passed"] for r in rows) else 1
        if args.command == "readiness":
            data = json.loads(args.file.read_text(encoding="utf-8")) if args.file.is_file() else None
            missing = readiness(data)
            for item in missing:
                print(f"  ✗ {item}")
            print(tr('Sonuç · ') + (tr('tek örnek canlı deneme için hazır') if not missing
                                else tr('bilgi eksik; canlı aşama bekletiliyor')))
            return 0 if not missing else 1
        source = json.loads(args.source.read_text(encoding="utf-8-sig"), object_pairs_hook=adr.unique_fields)
        text = args.draft.read_text(encoding="utf-8-sig").strip()
        result = assess(source, text)
        digest = hashlib.sha256(text.encode()).hexdigest()
        log(dict(draft=digest, sourceVersion=source.get("version"), verdict=result["verdict"]))
        print(tr('Taslak · {0} · SHA-256 {1}…', tr(result['verdict']), digest[:16]))
        if result["rule"] is None:
            print(tr('Neden · {0}', result['reason']))
            return 2
        explicit = explicit_rule(args.explicit)
        print(tr('Kanıt · ADR-017 §{0} · v{1} · {2}', result['evidence']['section'], source['version'], CONTRACT))
        print("  " + result["evidence"]["paragraph"])
        print(tr('Önerilen etki · ') + result["impact"])
        print(tr('Belirsizlik · ') + result["reason"])
        same = adr.canonical(result["rule"]) == adr.canonical(explicit)
        print(tr('Açık kural · ') + (tr('taslakla aynı') if same else tr('farklı: {0}', adr.canonical(explicit))))
        for name, rows in simulate(explicit, result["rule"]).items():
            print(f"Benzetim ({name}) · " + ("; ".join(rows) or tr('bulgu yok')))
        if args.approve:
            approve(result, source, text, explicit, args.approve, args.owner_approved_by)
            print(tr('Pilot dosyası yazıldı: {0} · yürürlüğe alınmadı; yalnızca --adr ile kullanılır', args.approve))
        return 0
    except (ValueError, OSError, EOFError) as error:
        print(error, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
