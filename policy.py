"""Versioned architecture policies (stage 11.5).

* Schema ``archguard.policy/v1``: every rule has a stable id, rationale, severity,
  owner, enforcement and an optional ADR link. ``upgrade`` converts the legacy
  ``layers/allows/forbidden`` file without changing analysis results.
* ``merge`` combines organization, team and repository policies. Conflicts at the
  same precedence are rejected and a lower scope cannot silently relax a mandatory
  rule from a higher scope. The effective document records where each decision
  came from.
* ``PolicyStore`` keeps draft, approved and active versions with content digests,
  approvers and an append-only audit log. A draft built on an outdated active
  version cannot be activated; ``rollback`` restores the previous active version.
* ``preview`` scans once and compares the active and a candidate policy on the
  same sources, per service and team, without writing anything (11.5.4).
* Time-limited ``exceptions`` need an owner, a reason and an expiry date. Expired
  exceptions stop applying automatically (11.5.5).
"""
import argparse
import contextlib
import copy
import hashlib
import json
import os
import re
import sys
from datetime import date, datetime, timezone
from pathlib import Path

import identity

SCHEMA = "archguard.policy/v1"
LEVELS = ("organization", "team", "repository")
RANK = {level: rank for rank, level in enumerate(LEVELS)}
SEVERITIES = ("info", "warning", "error", "critical")
ENFORCEMENT = ("mandatory", "advisory")
CHECKS = {"layer": "AG-LAYER", "cycle": "AG-CYCLE", "unmapped": "AG-UNMAPPED"}
SECTIONS = ("layers", "allows", "modules", "hosts")
TOP = {"schema", "id", "scope", "title", "defaults", "locked", "layers", "allows", "rules",
       "checks", "modules", "hosts", "exceptions", "origin"}
RULE_KEYS = {"id", "type", "from", "to", "severity", "rationale", "owner", "adr", "enforcement", "disabled"}
META_KEYS = {"id", "severity", "rationale", "owner", "adr", "enforcement"}
TEXT_KEYS = ("rationale", "owner", "adr")
ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
EXCEPTION_KEYS = {"id", "rule", "consumer", "provider", "kind", "topic", "owner", "expires", "reason", "ticket"}
DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")
today = date.today  # replaced in tests


class PolicyError(ValueError):
    """Invalid policy document or forbidden policy operation."""


class Unauthorized(PolicyError):
    pass


class StaleDraft(PolicyError):
    pass


class PolicyBusy(PolicyError):
    pass


def canonical(document):
    return json.dumps(document, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def content_digest(document):
    """Digest of the decisions, independent of where the document was exported from."""
    body = {k: v for k, v in document.items() if k != "origin"}
    return "sha256:" + hashlib.sha256(canonical(body)).hexdigest()


def is_versioned(document):
    return isinstance(document, dict) and "schema" in document


def _text(value):
    return isinstance(value, str) and value.strip() == value and bool(value)


# --------------------------------------------------------------------------- schema

def validate_document(document, *, complete=True):
    """Check a v1 document. ``complete`` also requires a usable layer model."""
    name = document.get("id", "?") if isinstance(document, dict) else "?"

    def fail(message):
        raise PolicyError(f"Politika {name}: {message}")

    if not isinstance(document, dict):
        fail("JSON nesnesi olmalı")
    if document.get("schema") != SCHEMA:
        fail(f"desteklenmeyen şema {document.get('schema')!r}; beklenen {SCHEMA}")
    unknown = set(document) - TOP
    if unknown:
        fail("bilinmeyen alan: " + ", ".join(sorted(unknown)))
    if not isinstance(document.get("id"), str) or not ID.match(document["id"]):
        fail("kimlik harf veya rakamla başlamalı ve yalnızca harf, rakam, . _ : - içermeli")
    scope = document.get("scope")
    if (not isinstance(scope, dict) or set(scope) != {"level", "name"}
            or scope["level"] not in LEVELS or not _text(scope["name"])):
        fail("scope alanı level (" + ", ".join(LEVELS) + ") ve name içermeli")
    if "title" in document and not _text(document["title"]):
        fail("title boş olamaz")
    defaults = document.get("defaults", {})
    if (not isinstance(defaults, dict) or set(defaults) - {"severity", "owner"}
            or defaults.get("severity", "error") not in SEVERITIES
            or ("owner" in defaults and not _text(defaults["owner"]))):
        fail("defaults yalnızca geçerli severity ve owner içerebilir")
    locked = document.get("locked", [])
    if (not isinstance(locked, list) or len(set(locked)) != len(locked)
            or any(item not in SECTIONS for item in locked)):
        fail("locked yalnızca " + ", ".join(SECTIONS) + " bölümlerini içerebilir")
    for section in SECTIONS:
        mapping = document.get(section, {})
        if not isinstance(mapping, dict) or any(not _text(key) for key in mapping):
            fail(f"{section} geçerli bir eşleme olmalı")
        for key, value in mapping.items():
            if section == "allows":
                if (not isinstance(value, list) or len(set(value)) != len(value)
                        or any(not _text(item) for item in value)):
                    fail(f"allows.{key} benzersiz katman adlarından oluşan bir liste olmalı")
            elif not _text(value):
                fail(f"{section}.{key} boş olmayan bir servis veya katman adı olmalı")
    seen = set()
    rules = document.get("rules", [])
    if not isinstance(rules, list):
        fail("rules bir liste olmalı")
    for rule in rules:
        if not isinstance(rule, dict) or set(rule) - RULE_KEYS or not {"id", "type", "from", "to"} <= set(rule):
            fail("her kural id, type, from ve to içermeli; bilinmeyen alan kabul edilmez")
        _meta_valid(rule, fail)
        if rule["type"] != "forbidden":
            fail(f"{rule['id']}: desteklenen kural türü yalnızca forbidden")
        if not _text(rule["from"]) or not _text(rule["to"]) or rule["from"] == rule["to"]:
            fail(f"{rule['id']}: from ve to farklı servisler olmalı")
        if "disabled" in rule and not isinstance(rule["disabled"], bool):
            fail(f"{rule['id']}: disabled true veya false olmalı")
        if rule["id"] in seen:
            fail(f"yinelenen kural kimliği {rule['id']}")
        seen.add(rule["id"])
    checks = document.get("checks", {})
    if not isinstance(checks, dict) or set(checks) - set(CHECKS):
        fail("checks yalnızca " + ", ".join(CHECKS) + " denetimlerini içerebilir")
    for check, meta in checks.items():
        if not isinstance(meta, dict) or set(meta) - META_KEYS:
            fail(f"checks.{check} yalnızca " + ", ".join(sorted(META_KEYS)) + " içerebilir")
        _meta_valid(dict(meta, id=meta.get("id", CHECKS[check])), fail)
        identifier = meta.get("id", CHECKS[check])
        if identifier in seen:
            fail(f"yinelenen kural kimliği {identifier}")
        seen.add(identifier)
    exceptions = document.get("exceptions", [])
    if not isinstance(exceptions, list):
        fail("exceptions bir liste olmalı")
    names = set()
    for item in exceptions:
        if (not isinstance(item, dict) or set(item) - EXCEPTION_KEYS
                or not {"id", "rule", "consumer", "provider", "owner", "expires", "reason"} <= set(item)):
            fail("her istisna id, rule, consumer, provider, owner, expires ve reason içermeli")
        if not isinstance(item["id"], str) or not ID.match(item["id"]) or item["id"] in names:
            fail(f"geçersiz veya yinelenen istisna kimliği {item.get('id')!r}")
        names.add(item["id"])
        if any(not _text(item[key]) for key in item):
            fail(f"istisna {item['id']}: alanlar boş olamaz")
        if not DAY.match(item["expires"]):
            fail(f"istisna {item['id']}: expires YYYY-AA-GG biçiminde olmalı")
        try:
            date.fromisoformat(item["expires"])
        except ValueError:
            fail(f"istisna {item['id']}: geçersiz bitiş tarihi {item['expires']}")
    if "origin" in document and not isinstance(document["origin"], dict):
        fail("origin bir nesne olmalı")
    if complete:
        known = ({rule["id"] for rule in rules if not rule.get("disabled")}
                 | {checks.get(check, {}).get("id", identifier) for check, identifier in CHECKS.items()})
        for item in exceptions:
            if item["rule"] not in known:
                fail(f"istisna {item['id']}: etkin kural bulunamadı {item['rule']}")
        if not document.get("layers"):
            fail("en az bir servis katmanı gerekli")
        import erosion  # local import: erosion imports this module
        try:
            erosion.validate_engine(to_engine(document))
        except ValueError as error:
            fail(str(error))
    return document


def _meta_valid(item, fail):
    if not isinstance(item.get("id"), str) or not ID.match(item["id"]):
        fail(f"geçersiz kural kimliği {item.get('id')!r}")
    if item.get("severity", "error") not in SEVERITIES:
        fail(f"{item['id']}: severity " + "/".join(SEVERITIES) + " olmalı")
    if item.get("enforcement", "mandatory") not in ENFORCEMENT:
        fail(f"{item['id']}: enforcement " + "/".join(ENFORCEMENT) + " olmalı")
    for key in TEXT_KEYS:
        if key in item and not _text(item[key]):
            fail(f"{item['id']}: {key} boş olamaz")


def _rule_id(source, target, taken):
    clean = [re.sub(r"[^A-Za-z0-9._-]", "_", part) for part in (source, target)]
    base = f"AG-FORBID-{clean[0]}-{clean[1]}"
    identifier, number = base, 2
    while identifier in taken:
        identifier, number = f"{base}-{number}", number + 1
    taken.add(identifier)
    return identifier


def upgrade(legacy, *, policy_id="organization-default", name="default", owner=None, adr=None):
    """Convert a legacy ``layers/allows/forbidden`` policy to schema v1."""
    if is_versioned(legacy):
        return validate_document(copy.deepcopy(legacy))
    import erosion
    erosion.validate_engine(legacy)
    taken, rules, pairs = set(CHECKS.values()), [], set()
    for source, target in legacy["forbidden"]:
        if (source, target) in pairs:
            continue
        pairs.add((source, target))
        rule = {"id": _rule_id(source, target, taken), "type": "forbidden", "from": source, "to": target,
                "severity": "error", "enforcement": "mandatory"}
        if adr:
            rule["adr"] = adr
        rules.append(rule)
    document = {"schema": SCHEMA, "id": policy_id, "scope": {"level": "organization", "name": name}}
    if owner:
        document["defaults"] = {"owner": owner}
    document.update(layers=dict(legacy["layers"]), allows={k: list(v) for k, v in legacy["allows"].items()},
                    rules=rules)
    for key in ("modules", "hosts"):
        if key in legacy:
            document[key] = dict(legacy[key])
    return validate_document(document)


def to_engine(document):
    """Legacy view used by the analysis engine. Disabled rules are not enforced."""
    if not is_versioned(document):
        return document
    engine = {"layers": dict(document.get("layers", {})),
              "allows": {k: list(v) for k, v in document.get("allows", {}).items()},
              "forbidden": [[rule["from"], rule["to"]] for rule in document.get("rules", [])
                            if rule["type"] == "forbidden" and not rule.get("disabled")]}
    for key in ("modules", "hosts"):
        if key in document:
            engine[key] = dict(document[key])
    return engine


def _materialize(item, defaults, fallback_id=None):
    out = dict(item)
    if fallback_id and "id" not in out:
        out["id"] = fallback_id
    out.setdefault("severity", defaults.get("severity", "error"))
    out.setdefault("enforcement", "mandatory")
    if "owner" not in out and defaults.get("owner"):
        out["owner"] = defaults["owner"]
    return out


def annotations(document):
    """Rule metadata for findings: {("forbidden", consumer, provider) | check: metadata}."""
    defaults = document.get("defaults", {})
    result = {}
    for rule in document.get("rules", []):
        if not rule.get("disabled"):
            result.setdefault(("forbidden", rule["from"], rule["to"]), _finding_meta(_materialize(rule, defaults)))
    for check, identifier in CHECKS.items():
        result[check] = _finding_meta(_materialize(document.get("checks", {}).get(check, {}), defaults, identifier))
    return result


def _finding_meta(rule):
    meta = {"ruleId": rule["id"], "severity": rule["severity"], "enforcement": rule["enforcement"]}
    meta.update({key: rule[key] for key in TEXT_KEYS if key in rule})
    return meta


def stamp(document):
    """Identity of the policy a report was produced with."""
    origin = document.get("origin", {})
    result = {"id": document["id"], "schema": SCHEMA,
              "scope": f"{document['scope']['level']}:{document['scope']['name']}",
              "digest": content_digest(document)}
    if "version" in origin:
        result["version"] = origin["version"]
    if "merged" in origin:
        result["inputs"] = [dict(id=item["id"], digest=item["digest"]) for item in origin["merged"]]
    return result


def _matches(item, violation):
    return (item["rule"] == violation.get("ruleId") and item["consumer"] == violation["consumer"]
            and item["provider"] == violation["provider"] and item.get("kind", violation["kind"]) == violation["kind"]
            and item.get("topic", violation["topic"]) == violation["topic"])


def apply_exceptions(document, result, on=None):
    """Move violations covered by a valid exception to ``waived``; expired ones keep failing."""
    exceptions = document.get("exceptions", [])
    if not exceptions:
        return result
    on = on or today()
    valid = [item for item in exceptions if date.fromisoformat(item["expires"]) >= on]
    expired = [item for item in exceptions if date.fromisoformat(item["expires"]) < on]
    kept, waived, used = [], [], set()
    for violation in result["violations"]:
        hit = next((item for item in valid if _matches(item, violation)), None)
        if hit is not None:
            used.add(hit["id"])
            waived.append(dict(violation, exception={k: hit[k] for k in ("id", "owner", "expires", "reason", "ticket")
                                                     if k in hit}))
            continue
        old = next((item for item in expired if _matches(item, violation)), None)
        if old is not None:
            violation["expiredException"] = {k: old[k] for k in ("id", "owner", "expires")}
        kept.append(violation)
    result.update(violations=kept, waived=waived, expiredExceptions=sorted(item["id"] for item in expired),
                  unusedExceptions=sorted(item["id"] for item in valid if item["id"] not in used))
    return result


def _key(violation):
    return violation["rule"], violation["consumer"], violation["provider"], violation["kind"], violation["topic"]


def preview(scans, current, candidate, catalog=None):
    """Compare two policies on the same scanned sources. Nothing is written."""
    import erosion
    if current is None:
        current = {"layers": {}, "allows": {}, "forbidden": []}
    before = erosion.inspect(copy.deepcopy(scans), current) if current.get("layers") else None
    after = erosion.inspect(copy.deepcopy(scans), candidate)
    old = {_key(v): v for v in (before or {"violations": []})["violations"]}
    new = {_key(v): v for v in after["violations"]}
    newly_waived = {_key(v): v for v in after.get("waived", [])}
    introduced = [new[k] for k in sorted(new.keys() - old.keys())]
    waived = [newly_waived[k] for k in sorted(newly_waived.keys() & old.keys())]
    resolved = [old[k] for k in sorted(old.keys() - new.keys() - newly_waived.keys())]
    unchanged = sorted(old.keys() & new.keys())
    changes = []
    for k in unchanged:
        if (old[k].get("ruleId"), old[k].get("severity")) != (new[k].get("ruleId"), new[k].get("severity")):
            changes.append(dict(rule=k[0], consumer=k[1], provider=k[2], kind=k[3], topic=k[4],
                                before=dict(ruleId=old[k].get("ruleId"), severity=old[k].get("severity")),
                                after=dict(ruleId=new[k].get("ruleId"), severity=new[k].get("severity"))))
    services, teams = {}, {}
    for group, items in (("introduced", introduced), ("resolved", resolved), ("waived", waived)):
        for violation in items:
            service = violation["consumer"]
            team = (catalog or {}).get(service, {}).get("team", "Sahipsiz")
            for table, name in ((services, service), (teams, team)):
                table.setdefault(name, {"introduced": 0, "resolved": 0, "waived": 0})[group] += 1
    return {"current": stamp(current) if is_versioned(current) else None, "candidate": stamp(candidate),
            "score": {"current": before["score"] if before else None, "candidate": after["score"]},
            "introduced": introduced, "resolved": resolved, "waived": waived, "unchanged": len(unchanged),
            "severityChanges": changes, "services": dict(sorted(services.items())),
            "teams": dict(sorted(teams.items())), "expiredExceptions": after.get("expiredExceptions", [])}


def preview_lines(result):
    def name(item):
        if item is None:
            return "politika yok"
        return item["id"] + (f" sürüm {item['version']}" if "version" in item else "") + f" ({item['digest'][:19]})"
    score = lambda value: "ölçülemedi" if value is None else f"{value:g}/100"
    yield f"Politika önizlemesi · {name(result['current'])} -> {name(result['candidate'])}"
    yield f"Mimari uyum · {score(result['score']['current'])} -> {score(result['score']['candidate'])}"
    yield (f"Yeni {len(result['introduced'])} · Kapanan {len(result['resolved'])} · İstisnaya alınan "
           f"{len(result['waived'])} · Değişmeyen {result['unchanged']} · Önemi değişen {len(result['severityChanges'])}")
    for team, counts in result["teams"].items():
        yield f"Takım {team} · yeni {counts['introduced']} · kapanan {counts['resolved']} · istisna {counts['waived']}"
    for label, items in (("Yeni", result["introduced"]), ("Kapanan", result["resolved"]), ("İstisna", result["waived"])):
        for item in items:
            yield (f"{label} · {item.get('ruleId', item['rule'])} · {item['consumer']} -> {item['provider']} · "
                   f"{item['kind']} · {item['topic']}")
    for item in result["expiredExceptions"]:
        yield f"Süresi dolmuş istisna · {item}"


# --------------------------------------------------------------------------- scope merge

def _relaxations(old, new):
    reasons = []
    if (new["type"], new["from"], new["to"]) != (old["type"], old["from"], old["to"]):
        reasons.append("kapsadığı bağlantı değişti")
    if new.get("disabled") and not old.get("disabled"):
        reasons.append("devre dışı bırakıldı")
    if new["enforcement"] == "advisory" and old["enforcement"] == "mandatory":
        reasons.append("zorunluluk tavsiyeye indirildi")
    if SEVERITIES.index(new["severity"]) < SEVERITIES.index(old["severity"]):
        reasons.append(f"önem {old['severity']} -> {new['severity']} düşürüldü")
    return reasons


def merge(documents):
    """Effective policy for the most specific scope, with provenance in ``origin``."""
    if not documents:
        raise PolicyError("Birleştirilecek politika yok")
    for document in documents:
        validate_document(document, complete=False)
    names = [document["id"] for document in documents]
    if len(set(names)) != len(names):
        raise PolicyError("Aynı politika kimliği birden fazla kez verildi")
    ordered = sorted(documents, key=lambda d: RANK[d["scope"]["level"]])
    rank = lambda document: RANK[document["scope"]["level"]]
    label = lambda document: f"{document['id']} ({document['scope']['level']})"
    sections = {section: {} for section in SECTIONS}
    owners, locks, sources = {}, {}, {}
    rules, rule_owner = {}, {}
    checks, check_owner = {}, {}
    exceptions, exception_owner = {}, {}
    for document in ordered:
        defaults = document.get("defaults", {})
        for section in SECTIONS:
            for key, value in document.get(section, {}).items():
                previous = owners.get((section, key))
                if previous is not None:
                    old = sections[section][key]
                    if old == value:
                        continue
                    if rank(previous) == rank(document):
                        raise PolicyError(f"Çakışma: {section}.{key} için {label(previous)} ve {label(document)} "
                                          "aynı öncelikte farklı değer veriyor")
                    narrowing = section == "allows" and set(value) <= set(old)
                    if section == "layers":
                        layer_rule = checks.get("layer")
                        if layer_rule is None or layer_rule["enforcement"] == "mandatory":
                            raise PolicyError(f"{label(document)}: {key} servisinin katmanı {label(previous)} "
                                              f"tarafından {old} olarak belirlendi; zorunlu katman kuralı "
                                              "alt kapsamda değiştirilemez")
                    locker = locks.get(section)
                    if locker is not None and rank(locker) < rank(document) and not narrowing:
                        raise PolicyError(f"{label(document)}: {section}.{key} {label(locker)} tarafından kilitlendi; "
                                          "alt kapsam yalnızca yeni anahtar ekleyebilir"
                                          + (" veya izinleri daraltabilir" if section == "allows" else ""))
                    if section == "allows" and not narrowing:
                        layer_rule = checks.get("layer")
                        if layer_rule is None or layer_rule["enforcement"] == "mandatory":
                            added = ", ".join(sorted(set(value) - set(old)))
                            raise PolicyError(f"{label(document)}: allows.{key} için yeni izin ({added}) "
                                              f"{label(previous)} katman kuralını gevşetir; kural zorunlu")
                sections[section][key] = copy.deepcopy(value)
                owners[(section, key)] = document
                sources.setdefault(f"{section}.{key}", []).append(document["id"])
        for check, identifier in CHECKS.items():
            if check not in document.get("checks", {}) and check in checks:
                continue
            new = _materialize(document.get("checks", {}).get(check, {}), defaults, identifier)
            old = checks.get(check)
            if old is not None and new != old:
                if rank(check_owner[check]) == rank(document):
                    raise PolicyError(f"Çakışma: checks.{check} için {label(check_owner[check])} ve {label(document)}")
                if new["id"] != old["id"]:
                    raise PolicyError(f"{label(document)}: checks.{check} kimliği değiştirilemez")
                if old["enforcement"] == "mandatory":
                    reasons = _relaxations(dict(old, type="check", **{"from": "", "to": ""}),
                                           dict(new, type="check", **{"from": "", "to": ""}))
                    if reasons:
                        raise PolicyError(f"{label(document)}: zorunlu {old['id']} gevşetilemez ({', '.join(reasons)})")
                new = {**{k: old[k] for k in TEXT_KEYS if k in old}, **new}
            if old is None or new != old:
                checks[check] = new
                check_owner[check] = document
                if old is not None or check in document.get("checks", {}):
                    sources.setdefault(f"checks.{check}", []).append(document["id"])
        for rule in document.get("rules", []):
            new = _materialize(rule, defaults)
            old = rules.get(rule["id"])
            if old is not None:
                if new == old:
                    continue
                if rank(rule_owner[rule["id"]]) == rank(document):
                    raise PolicyError(f"Çakışma: {rule['id']} kuralı {label(rule_owner[rule['id']])} ve "
                                      f"{label(document)} içinde farklı tanımlı")
                if old["enforcement"] == "mandatory":
                    reasons = _relaxations(old, new)
                    if reasons:
                        raise PolicyError(f"{label(document)}: {label(rule_owner[rule['id']])} içindeki zorunlu "
                                          f"{rule['id']} kuralı gevşetilemez ({', '.join(reasons)})")
                new = {**{k: old[k] for k in TEXT_KEYS if k in old}, **new}
            rules[rule["id"]] = new
            rule_owner[rule["id"]] = document
            sources.setdefault(f"rules.{rule['id']}", []).append(document["id"])
        for section in document.get("locked", []):
            locks.setdefault(section, document)
        for item in document.get("exceptions", []):
            if item["id"] in exceptions:
                raise PolicyError(f"Çakışma: {item['id']} istisnası {label(exception_owner[item['id']])} ve "
                                  f"{label(document)} içinde tanımlı")
            exceptions[item["id"]] = copy.deepcopy(item)
            exception_owner[item["id"]] = document
            sources[f"exceptions.{item['id']}"] = [document["id"]]
    for identifier, item in exceptions.items():
        holder = exception_owner[identifier]
        if item["rule"] in rules:
            target, owner_doc = rules[item["rule"]], rule_owner[item["rule"]]
        else:
            check = next((c for c, meta in checks.items() if meta["id"] == item["rule"]), None)
            target, owner_doc = (checks[check], check_owner[check]) if check else (None, None)
        if target is not None and target["enforcement"] == "mandatory" and rank(holder) > rank(owner_doc):
            raise PolicyError(f"{label(holder)}: {identifier} istisnası {label(owner_doc)} içindeki zorunlu "
                              f"{item['rule']} kuralını gevşetir; istisnayı kuralın kapsamında onaylatın")
    specific = ordered[-1]
    effective = {"schema": SCHEMA, "id": f"effective:{specific['id']}", "scope": dict(specific["scope"])}
    if "title" in specific:
        effective["title"] = specific["title"]
    if locks:
        effective["locked"] = sorted(locks)
    for section in SECTIONS:
        if sections[section] or section in ("layers", "allows"):
            effective[section] = sections[section]
    effective["rules"] = [rules[key] for key in rules]
    effective["checks"] = {check: {k: v for k, v in meta.items()} for check, meta in checks.items()}
    if exceptions:
        effective["exceptions"] = list(exceptions.values())
    effective["origin"] = {"merged": [dict(id=d["id"], level=d["scope"]["level"], name=d["scope"]["name"],
                                           digest=content_digest(d)) for d in ordered],
                           "sources": sources}
    return validate_document(effective)


def explain(effective, key):
    """Which input documents decided ``key`` (for example ``rules.AG-FORBID-a-b``)."""
    return effective.get("origin", {}).get("sources", {}).get(key, [])


# --------------------------------------------------------------------------- version history

CURRENT = object()


class PolicyStore:
    """File based policy history: drafts, approvals and atomic activation.

    HEAD.json is the single commit point; every activation rewrites it atomically.
    Version files never change after approval, so a tampered file is detected by
    its digest.
    """

    def __init__(self, root, *, approvers=(), activators=None, clock=None):
        self.root = Path(root)
        self.approvers = frozenset(approvers)
        self.activators = frozenset(self.approvers if activators is None else activators)
        self.clock = clock or (lambda: datetime.now(timezone.utc).isoformat(timespec="seconds"))
        # Set by the command line for a store bound to an organization: how the actor was authenticated.
        self.context = {}
        (self.root / "versions").mkdir(parents=True, exist_ok=True)

    # -- low level
    def _path(self, number):
        return self.root / "versions" / f"{number:06d}.json"

    @staticmethod
    def _load(path):
        return json.loads(path.read_text(encoding="utf-8"))

    @staticmethod
    def _write(path, data):
        temporary = path.with_name(f"{path.name}.{os.getpid()}.tmp")
        temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        os.replace(temporary, path)

    @contextlib.contextmanager
    def _locked(self):
        lock = self.root / ".lock"
        try:
            handle = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            raise PolicyBusy(f"Politika deposu başka bir işlem tarafından kullanılıyor: {lock}") from None
        try:
            os.write(handle, str(os.getpid()).encode())
            os.close(handle)
            yield
        finally:
            lock.unlink()

    def _audit(self, action, version, actor, **extra):
        entry = dict(at=self.clock(), action=action, version=version, actor=actor, **self.context, **extra)
        with open(self.root / "audit.jsonl", "a", encoding="utf-8") as log:
            log.write(json.dumps(entry, ensure_ascii=False, sort_keys=True) + "\n")

    def _who(self, role):
        return {f"{role}Auth": dict(self.context)} if self.context else {}

    def head(self):
        path = self.root / "HEAD.json"
        return self._load(path) if path.exists() else {"active": None, "activations": []}

    def numbers(self):
        return sorted(int(path.stem) for path in (self.root / "versions").glob("*.json"))

    def record(self, number):
        path = self._path(number)
        if not path.exists():
            raise PolicyError(f"Politika sürümü bulunamadı: {number}")
        record = self._load(path)
        if content_digest(record["document"]) != record["digest"]:
            raise PolicyError(f"Sürüm {number} kayıttan sonra değiştirilmiş; özet eşleşmiyor")
        if "approvedDigest" in record and record["approvedDigest"] != record["digest"]:
            raise PolicyError(f"Sürüm {number} onaydan sonra değiştirilmiş")
        return record

    def state(self, number, head=None):
        head = head or self.head()
        if head["active"] == number:
            return "active"
        if any(item["version"] == number for item in head["activations"]):
            return "superseded"
        return "approved" if "approvedBy" in self._load(self._path(number)) else "draft"

    # -- operations
    def create_draft(self, document, author, *, base=CURRENT):
        if not _text(author):
            raise Unauthorized("Taslak için yazar gerekli")
        validate_document(document, complete=False)
        day = date.fromisoformat(self.clock()[:10])
        stale = [item["id"] for item in document.get("exceptions", []) if date.fromisoformat(item["expires"]) < day]
        if stale:
            raise PolicyError("Süresi dolmuş istisna yeni taslağa eklenemez: " + ", ".join(stale))
        with self._locked():
            numbers = self.numbers()
            if numbers:
                first = self._load(self._path(numbers[0]))["policyId"]
                if document["id"] != first:
                    raise PolicyError(f"Bu depo {first} politikasını tutuyor, {document['id']} değil")
            head = self.head()
            number = (numbers[-1] if numbers else 0) + 1
            record = {"version": number, "policyId": document["id"], "digest": content_digest(document),
                      "createdAt": self.clock(), "author": author, **self._who("author"),
                      "base": head["active"] if base is CURRENT else base,
                      "document": copy.deepcopy(document)}
            self._write(self._path(number), record)
            self._audit("draft", number, author, digest=record["digest"], base=record["base"])
        return self.summary(number)

    def approve(self, number, approver, note=None):
        with self._locked():
            record = self.record(number)
            if self.state(number) != "draft":
                raise PolicyError(f"Sürüm {number} taslak değil")
            if approver == record["author"]:
                raise Unauthorized("Taslağı hazırlayan kişi kendi taslağını onaylayamaz")
            if approver not in self.approvers:
                raise Unauthorized(f"{approver} politika onaylama yetkisine sahip değil")
            record.update(approvedBy=approver, approvedAt=self.clock(), approvedDigest=record["digest"],
                          **self._who("approver"))
            if note:
                record["approvalNote"] = note
            self._write(self._path(number), record)
            self._audit("approve", number, approver, digest=record["digest"])
        return self.summary(number)

    def activate(self, number, actor):
        with self._locked():
            record = self.record(number)
            head = self.head()
            state = self.state(number, head)
            if state != "approved":
                raise PolicyError(f"Sürüm {number} yürürlüğe alınamaz: durum {state}")
            if actor not in self.activators:
                raise Unauthorized(f"{actor} politika yayınlama yetkisine sahip değil")
            if record["base"] != head["active"]:
                raise StaleDraft(f"Sürüm {number}, {record['base']} temel alınarak hazırlandı; yürürlükteki sürüm "
                                 f"{head['active']}. Taslağı güncel sürümden yeniden oluşturun.")
            previous = head["active"]
            head = {"active": number, "policyId": record["policyId"], "digest": record["digest"],
                    "activations": head["activations"] + [dict(version=number, at=self.clock(), by=actor,
                                                               previous=previous)]}
            self._write(self.root / "HEAD.json", head)
            self._audit("activate", number, actor, digest=record["digest"], previous=previous)
        return self.summary(number)

    def rollback(self, actor, reason):
        """Return to the version that was active before the current one, in one atomic step."""
        if not _text(reason):
            raise PolicyError("Geri alma için gerekçe gerekli")
        with self._locked():
            if actor not in self.activators:
                raise Unauthorized(f"{actor} politika geri alma yetkisine sahip değil")
            head = self.head()
            current = head["active"]
            forward = [item for item in head["activations"] if item["version"] == current and not item.get("rollback")]
            target = forward[-1]["previous"] if forward else None
            if current is None or target is None:
                raise PolicyError("Geri dönülecek önceki sürüm yok")
            record = self.record(target)
            head = {"active": target, "policyId": record["policyId"], "digest": record["digest"],
                    "activations": head["activations"] + [dict(version=target, at=self.clock(), by=actor,
                                                               previous=current, rollback=True, reason=reason)]}
            self._write(self.root / "HEAD.json", head)
            self._audit("rollback", target, actor, digest=record["digest"], previous=current, reason=reason)
        return self.summary(target)

    def preview(self, number, scans, catalog=None):
        """Active policy versus version ``number`` on the same sources. Read only."""
        return preview(scans, self.active(), self.export(number), catalog)

    # -- queries
    def summary(self, number):
        record = self.record(number)
        keys = ("version", "policyId", "digest", "createdAt", "author", "base", "approvedBy", "approvedAt")
        return dict({k: record[k] for k in keys if k in record}, state=self.state(number))

    def history(self):
        return [self.summary(number) for number in self.numbers()]

    def active(self):
        number = self.head()["active"]
        return None if number is None else self.export(number)

    def export(self, number):
        record = self.record(number)
        document = copy.deepcopy(record["document"])
        document["origin"] = dict(document.get("origin", {}), version=number, digest=record["digest"],
                                  **{k: record[k] for k in ("approvedBy", "approvedAt") if k in record})
        return document

    def audit(self):
        path = self.root / "audit.jsonl"
        if not path.exists():
            return []
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


# --------------------------------------------------------------------------- command line

def _read(path):
    from archguard import unique_keys
    return json.loads(Path(path).read_text(encoding="utf-8-sig"), object_pairs_hook=unique_keys)


def _emit(data, out):
    text = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    if out:
        Path(out).write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)


def main(argv=None):
    parser = argparse.ArgumentParser(description="ArchGuard sürümlü mimari politikaları")
    commands = parser.add_subparsers(dest="command", required=True)
    up = commands.add_parser("upgrade", help="Eski politika dosyasını v1 şemasına dönüştür")
    up.add_argument("legacy", type=Path)
    up.add_argument("--id", default="organization-default")
    up.add_argument("--name", default="default")
    up.add_argument("--owner")
    up.add_argument("--adr")
    up.add_argument("--out", type=Path)
    check = commands.add_parser("validate", help="Politikayı doğrula")
    check.add_argument("policy", type=Path)
    check.add_argument("--partial", action="store_true", help="Yalnızca kapsam katmanı, tam model değil")
    combine = commands.add_parser("merge", help="Kuruluş, takım ve depo politikalarını birleştir")
    combine.add_argument("policies", type=Path, nargs="+")
    combine.add_argument("--out", type=Path)
    combine.add_argument("--explain", action="append", default=[], metavar="ANAHTAR")
    store = commands.add_parser("store", help="Politika sürüm geçmişi")
    store.add_argument("root", type=Path)
    store.add_argument("--approvers", default="", help="Virgülle ayrılmış onaylayıcılar (yalnızca bağlanmamış depo)")
    actions = store.add_subparsers(dest="action", required=True)
    tie = actions.add_parser("bind", help="Depoyu bir kuruluşa bağla; sonra kişi ve rol oturumdan alınır")
    tie.add_argument("customer")
    tie.add_argument("org")
    tie.add_argument("--replace", action="store_true",
                     help="Yayıncı anahtarı değişti: ARCHGUARD_PREVIOUS_ISSUER_KEY eski, ARCHGUARD_ISSUER_KEY yeni")
    draft = actions.add_parser("draft")
    draft.add_argument("policy", type=Path)
    draft.add_argument("--author", help="Yalnızca bağlanmamış depo")
    for name in ("approve", "activate"):
        action = actions.add_parser(name)
        action.add_argument("version", type=int)
        action.add_argument("--actor", help="Yalnızca bağlanmamış depo")
    back = actions.add_parser("rollback")
    back.add_argument("--actor", help="Yalnızca bağlanmamış depo")
    back.add_argument("--reason", required=True)
    actions.add_parser("history")
    export = actions.add_parser("export")
    export.add_argument("version", type=int, nargs="?")
    export.add_argument("--out", type=Path)
    view = commands.add_parser("preview", help="Aynı kaynakları yürürlükteki ve aday politikayla karşılaştır")
    view.add_argument("--candidate", type=Path, help="Aday politika dosyası")
    view.add_argument("--current", type=Path, help="Yürürlükteki politika dosyası")
    view.add_argument("--store", type=Path, help="Politika deposu; --version ile aday sürüm seçilir")
    view.add_argument("--version", type=int)
    view.add_argument("--repo", type=Path, default=Path("."))
    view.add_argument("--revision", help="Kaynakları bu Git sürümünden oku (çalışma ağacına dokunmaz)")
    for option in ("consumers", "producers", "python-root", "java-root", "csharp-root", "rust-root"):
        view.add_argument("--" + option, type=Path)
    view.add_argument("--catalog", type=Path)
    view.add_argument("--events-config", type=Path, help="Go, Python ve TypeScript için olay SDK yapılandırması")
    view.add_argument("--json-out", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == "upgrade":
            _emit(upgrade(_read(args.legacy), policy_id=args.id, name=args.name, owner=args.owner, adr=args.adr),
                  args.out)
        elif args.command == "validate":
            document = _read(args.policy)
            if not is_versioned(document):
                document = upgrade(document)
                print("Eski biçim geçerli; v1 karşılığı da doğrulandı.")
            validate_document(document, complete=not args.partial)
            print(f"Geçerli · {document['id']} · {content_digest(document)}")
        elif args.command == "merge":
            effective = merge([_read(path) for path in args.policies])
            _emit(effective, args.out)
            for key in args.explain:
                print(f"{key} <- {' -> '.join(explain(effective, key)) or 'tanımsız'}", file=sys.stderr)
        elif args.command == "preview":
            return _preview_command(args)
        else:
            repo, actor = _store_for(args)
            if repo is None:
                return 0
            if args.action == "draft":
                _emit(repo.create_draft(_read(args.policy), actor), None)
            elif args.action == "approve":
                _emit(repo.approve(args.version, actor), None)
            elif args.action == "activate":
                _emit(repo.activate(args.version, actor), None)
            elif args.action == "rollback":
                _emit(repo.rollback(actor, args.reason), None)
            elif args.action == "history":
                _emit(repo.history(), None)
            else:
                document = repo.export(args.version) if args.version else repo.active()
                if document is None:
                    raise PolicyError("Yürürlükte politika yok")
                _emit(document, args.out)
    except identity.Denied as error:
        print(f"Erişim reddedildi: {error}", file=sys.stderr)
        return 2
    except ImportError:
        print("Kimlik doğrulaması için python tools/project.py security çalıştırın.", file=sys.stderr)
        return 2
    except (PolicyError, ValueError, OSError) as error:
        print(f"Hata: {error}", file=sys.stderr)
        return 2
    return 0


MUTATING = ("draft", "approve", "activate", "rollback")


def _store_for(args):
    """The store and the acting person. A bound store takes both from the session, never from flags."""
    binding = args.root / identity.BINDING
    session = os.environ.pop("ARCHGUARD_SESSION", None)
    if args.action == "bind":
        seed = os.environ.pop("ARCHGUARD_ISSUER_KEY", None)
        previous = os.environ.pop("ARCHGUARD_PREVIOUS_ISSUER_KEY", None)
        if args.replace:
            data = identity.rebind(binding, identity.Issuer(previous).public, identity.Issuer(seed).public)
        else:
            data = identity.bind(binding, identity.Issuer(seed).public, args.customer, args.org)
        print(f"Politika deposu {data['customer']}/{data['org']} kuruluşuna bağlı · yayıncı "
              f"{identity.key_id(data['issuer'])}. Bundan sonra değişiklikler ARCHGUARD_SESSION ister.")
        return None, None
    named = getattr(args, "author", None) or getattr(args, "actor", None)
    if args.action not in MUTATING:
        return PolicyStore(args.root), None
    if identity.read_binding(binding) is not None:
        if named or args.approvers:
            raise PolicyError("Bu depo bir kuruluşa bağlı: kişi ve rol oturumdan alınır; "
                              "--author, --actor ve --approvers kullanılmaz")
        who = identity.authorize(binding, session, f"policy.{args.action}")
        repo = PolicyStore(args.root, approvers={who.user}, activators={who.user})
        repo.context = dict(auth="session", session=who.session, role=who.role)
        return repo, who.user
    if not named:
        raise PolicyError("--author veya --actor gerekli (depo bir kuruluşa bağlı değil)")
    print("Uyarı: depo bir kuruluşa bağlı değil; kişi adı doğrulanmıyor. Bağlamak için: "
          f"python policy.py store {args.root} bind MÜŞTERİ KURULUŞ", file=sys.stderr)
    approvers = [item.strip() for item in args.approvers.split(",") if item.strip()]
    return PolicyStore(args.root, approvers=approvers), named


def _preview_command(args):
    import archguard
    import events_config
    from ownership import load_catalog
    if args.events_config:
        events_config.configure(events_config.load(args.events_config))
    roots = dict(python_root=args.python_root, java_root=args.java_root, csharp_root=args.csharp_root,
                 rust_root=args.rust_root)
    if not any((args.consumers, args.producers, *roots.values())):
        raise PolicyError("En az bir kaynak dizini gerekli")
    if args.store:
        repo = PolicyStore(args.store)
        current = _read(args.current) if args.current else repo.active()
        if args.candidate:
            candidate = _read(args.candidate)
        elif args.version:
            candidate = repo.export(args.version)
        else:
            raise PolicyError("--candidate veya --version gerekli")
    else:
        if not args.candidate:
            raise PolicyError("--candidate gerekli")
        current = _read(args.current) if args.current else None
        candidate = _read(args.candidate)
    if not is_versioned(candidate):
        candidate = upgrade(candidate, policy_id="candidate")
    validate_document(candidate)
    if current is not None:
        import erosion
        erosion.validate(current)
    if args.revision:
        repository = archguard.git(args.repo, "rev-parse", "--absolute-git-dir").decode().strip()
        commit = archguard.git(args.repo, "rev-parse", "--verify", args.revision + "^{commit}").decode().strip()
        scans = archguard.revision_scan(repository, commit, args.consumers, args.producers, **roots)
    else:
        commit = None
        scans = archguard.scan_services(args.consumers, args.producers, **roots)
    result = preview(scans, current, candidate, load_catalog(args.catalog) if args.catalog else None)
    result["revision"] = commit
    for line in preview_lines(result):
        print(line)
    if args.json_out:
        _emit(result, args.json_out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
