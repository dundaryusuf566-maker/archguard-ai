"""SARIF 2.1.0 output for code scanning (15.0.3).

    python archguard.py ... --json-out report.json --sarif-out archguard.sarif
    python sarif.py report.json archguard.sarif [--gitlab gl-code-quality.json] [--validate]

Two kinds of results are written:

* architecture violations (layer, forbidden link, cycle): rule id, severity and rationale come
  from the v1 policy (``ruleId``, ``severity``, ``rationale``); a legacy policy gets ``AG-LAYER``,
  ``AG-FORBIDDEN`` or ``AG-CYCLE`` and severity "error". The location is the calling line.
* contract findings (a required field removed or made optional): rule ``AG-CONTRACT-REQUIRED``
  with the decision (e.g. ADR-017 §3) in the message; the location is every consumer line that
  reads the field, or the contract file when no consumer reads it.

Paths are written relative to the repository root with forward slashes, which GitHub code
scanning and GitLab require. Every result carries a stable fingerprint so the same problem is not
reported as new on the next run. ``--validate`` checks the file against the official SARIF 2.1.0
JSON schema in tools/schemas (needs: python tools/project.py sarif).
"""
from i18n import tr
import hashlib
import json

from i18n import t
import sys
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parent
SCHEMA = ROOT / "tools" / "schemas" / "sarif-schema-2.1.0.json"
INFO = "https://github.com/dundaryusuf566-maker/archguard-ai"
LEVELS = {"error": "error", "warning": "warning", "info": "note", "note": "note"}
RISK = {"high": "error", "medium": "warning", "low": "note"}
LEGACY = {"layer": "AG-LAYER", "forbidden": "AG-FORBIDDEN", "cycle": "AG-CYCLE"}
CONTRACT_RULE = "AG-CONTRACT-REQUIRED"


def version():
    try:
        return json.loads((ROOT / "package.json").read_text(encoding="utf-8"))["version"]
    except (OSError, ValueError, KeyError):
        return "0.0.0"


def uri(path, base):
    """Repository-relative POSIX path; absolute paths outside ``base`` keep their name only."""
    text = str(path).replace("\\", "/")
    try:
        candidate = Path(path)
        if candidate.is_absolute():
            text = candidate.resolve().relative_to(Path(base).resolve()).as_posix()
    except ValueError:
        text = PurePosixPath(text).name
    return text[2:] if text.startswith("./") else text


def location(path, line, base):
    region = {"startLine": max(1, int(line or 1))}
    return {"physicalLocation": {"artifactLocation": {"uri": uri(path, base), "uriBaseId": "%SRCROOT%"},
                                 "region": region}}


def fingerprint(*parts):
    return hashlib.sha256("\x1f".join(map(str, parts)).encode()).hexdigest()[:32]


def convert(report, base="."):
    rules, results = {}, []

    def rule(identifier, text, level, extra=None):
        if identifier not in rules:
            rules[identifier] = {"id": identifier, "name": identifier.title().replace("-", ""),
                                 "shortDescription": {"text": text[:120]}, "fullDescription": {"text": text},
                                 "defaultConfiguration": {"level": level}, "helpUri": INFO,
                                 "properties": {"tags": ["architecture"], **(extra or {})}}
        return identifier

    for item in report.get("architecture", {}).get("after", {}).get("violations", []):
        kind = item.get("rule", "layer")
        identifier = item.get("ruleId") or LEGACY.get(kind, f"AG-{kind.upper()}")
        rationale = item.get("rationale") or t(f"sarif.rule.{kind if kind in LEGACY else 'other'}")
        level = LEVELS.get(item.get("severity", "error"), "error")
        rule(identifier, rationale, level, {"kind": kind})
        chain = " → ".join(str(part) for part in item.get("path", [item.get("consumer"), item.get("provider")]))
        callers = [e["caller"] for e in item.get("evidence", []) if e.get("caller", {}).get("file")]
        if not callers:
            continue  # GitHub requires a location; a violation without evidence stays in the JSON report
        message = t(f"sarif.msg.{kind if kind in LEGACY else 'other'}", kind=kind, chain=chain, rationale=rationale,
                    layers=" → ".join(str(layer) if layer else "?" for layer in item.get("layers", [])))
        results.append({"ruleId": identifier, "level": level, "message": {"text": message},
                        "locations": [location(c["file"], c.get("line"), base) for c in callers[:10]],
                        "partialFingerprints": {"archguard/v1": fingerprint(identifier, chain, item.get("kind"))},
                        "properties": {"owner": item.get("owner"), "enforcement": item.get("enforcement"),
                                       "services": item.get("path", [])}})
    for item in report.get("findings", []):
        identifier = CONTRACT_RULE
        level = RISK.get(item.get("risk", "high"), "error") if item.get("blocking", True) else "note"
        rule(identifier, t("sarif.rule.contract"), level, {"kind": "contract"})
        change = t(f"sarif.change.{item['change']}") if item.get("change") in ("removed", "optional") else item.get("change")
        decision = item.get("rule") or t("sarif.decision.default")
        readers = [c for c in item.get("consumers", []) if c.get("file")]
        services = sorted({c.get("service") for c in readers if c.get("service")})
        import schema_compat
        if item.get("change") not in schema_compat.LABELS or item["change"] in ("removed", "optional"):
            text = t("sarif.msg.contract", contract=item["contract"], field=item.get("field"), change=change,
                     decision=decision)
        else:
            text = t("sarif.msg.schema", contract=item["contract"], field=item.get("field"),
                     change=schema_compat.label(item["change"]), decision=decision,
                     detail=f" ({item['detail']})" if item.get("detail") else "",
                     breaks=", ".join(tr(schema_compat.DIRECTION[b]) for b in item.get("breaks", [])
                                      if b in schema_compat.DIRECTION) or "—")
        message = (text + " "
                   + (t("sarif.msg.readers", services=", ".join(services)) if readers else t("sarif.msg.noreaders")))
        places = [location(c["file"], c.get("line"), base) for c in readers[:10]] or \
            [location(item.get("path", "contract.json"), 1, base)]
        results.append({"ruleId": identifier, "level": level, "message": {"text": message}, "locations": places,
                        "relatedLocations": [dict(location(item["path"], 1, base), id=1,
                                                  message={"text": t("sarif.related")})] if item.get("path") else [],
                        "partialFingerprints": {"archguard/v1": fingerprint(identifier, item["contract"],
                                                                            item.get("field"), item.get("change"))},
                        "properties": {"decision": decision, "contract": item["contract"], "field": item.get("field")}})
    for entry in results:
        entry["ruleIndex"] = list(rules).index(entry["ruleId"])
        if not entry.get("relatedLocations"):
            entry.pop("relatedLocations", None)
    return {"$schema": "https://json.schemastore.org/sarif-2.1.0.json", "version": "2.1.0",
            "runs": [{"tool": {"driver": {"name": "ArchGuard AI", "semanticVersion": version(),
                                          "informationUri": INFO, "rules": list(rules.values())}},
                      "automationDetails": {"id": "archguard/"},
                      "columnKind": "unicodeCodePoints",
                      "results": results}]}


GITLAB_SEVERITY = {"error": "major", "warning": "minor", "note": "info"}
# GitLab Code Quality report (artifacts:reports:codequality). GitLab publishes no JSON schema for it;
# these are the fields its documentation marks as required.
CODEQUALITY_SCHEMA = {
    "type": "array",
    "items": {"type": "object", "required": ["description", "check_name", "fingerprint", "severity", "location"],
              "properties": {"description": {"type": "string", "minLength": 1},
                             "check_name": {"type": "string", "minLength": 1},
                             "fingerprint": {"type": "string", "minLength": 1},
                             "severity": {"enum": ["info", "minor", "major", "critical", "blocker"]},
                             "location": {"type": "object", "required": ["path", "lines"],
                                          "properties": {"path": {"type": "string", "pattern": "^[^/\\\\]"},
                                                         "lines": {"type": "object", "required": ["begin"],
                                                                   "properties": {"begin": {"type": "integer",
                                                                                            "minimum": 1}}}}}}}}


def codequality(document):
    """The same results as a GitLab Code Quality report, one entry per location."""
    out = []
    for result in document["runs"][0]["results"]:
        for index, place in enumerate(result["locations"]):
            physical = place["physicalLocation"]
            out.append({"description": result["message"]["text"], "check_name": result["ruleId"],
                        "fingerprint": f"{result['partialFingerprints']['archguard/v1']}-{index}",
                        "severity": GITLAB_SEVERITY[result["level"]],
                        "location": {"path": physical["artifactLocation"]["uri"],
                                     "lines": {"begin": physical["region"]["startLine"]}}})
    return out


def validate(document, schema=None):
    """Validate against the official SARIF 2.1.0 schema. Raises ImportError without jsonschema."""
    sys.path.insert(0, str(ROOT / ".ci-bin" / "sarif"))
    try:
        import jsonschema
    finally:
        sys.path.pop(0)
    schema = schema or json.loads(SCHEMA.read_text(encoding="utf-8"))
    validator = jsonschema.Draft4Validator(schema)
    return sorted(f"{'/'.join(map(str, e.absolute_path)) or tr('(kök)')}: {e.message}" for e in validator.iter_errors(document))


def write(report, out, base=".", gitlab=None):
    document = convert(report, base)
    Path(out).write_text(json.dumps(document, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    if gitlab:
        Path(gitlab).write_text(json.dumps(codequality(document), ensure_ascii=False, indent=1) + "\n",
                                encoding="utf-8")
    return document


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    check = "--validate" in args
    args = [a for a in args if a != "--validate"]
    gitlab = None
    if "--gitlab" in args:
        at = args.index("--gitlab")
        gitlab = args[at + 1] if at + 1 < len(args) else None
        args = args[:at] + args[at + 2:]
    if len(args) != 2:
        print(tr('Kullanım: python sarif.py RAPOR.json ÇIKTI.sarif [--gitlab gl-code-quality.json] [--validate]'),
              file=sys.stderr)
        return 2
    try:
        document = write(json.loads(Path(args[0]).read_text(encoding="utf-8")), args[1], ".", gitlab)
    except (OSError, ValueError) as error:
        print(tr('Rapor okunamadı: {0}', error), file=sys.stderr)
        return 2
    count = len(document["runs"][0]["results"])
    print(tr('SARIF 2.1.0 · {0} sonuç · {1}', count, args[1]))
    if check:
        try:
            problems = validate(document)
        except ImportError:
            print(tr('Şema doğrulaması için: python tools/project.py sarif'), file=sys.stderr)
            return 2
        if gitlab:
            problems += ["GitLab · " + p for p in validate(codequality(document), CODEQUALITY_SCHEMA)]
        for line in problems[:20]:
            print("  ✗ " + line)
        print(tr('Şema · ') + (tr('geçerli') if not problems else tr('{0} hata', len(problems))))
        return 0 if not problems else 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
