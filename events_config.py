"""Configurable event SDKs for the Go, Python and TypeScript scanners.

Java, C# and Rust recognise real frameworks (Spring Kafka, MassTransit, RabbitMQ,
rdkafka). Go, Python and TypeScript services usually wrap their broker in a
company library, so the functions that publish and subscribe are declared here
instead of being hard-coded. The pilot SDKs stay enabled unless a configuration
sets ``"includeDefaults": false``.

    {
      "version": 1,
      "sdks": [
        {"id": "acme-bus", "language": "python", "module": "acme.bus",
         "publish": ["emit"], "subscribe": ["on"]},
        {"id": "confluent", "language": "python", "client": "confluent_kafka.Producer",
         "publish": ["produce"], "topicKeyword": "topic"},
        {"id": "kafkajs", "language": "typescript", "module": "@acme/kafka",
         "publish": ["send"], "topicProperty": "topic"},
        {"id": "acme-go", "language": "go", "module": "example.com/acme/bus",
         "publish": ["Emit"], "subscribe": ["On"]}
      ]
    }

Fields: ``module`` names an import path whose functions (or members of the
imported object) are called; ``client`` (Python only) names a class or factory
whose instances, assigned to a local or module variable, are called. The topic is
argument ``topicArg`` (default 0), keyword ``topicKeyword`` (Python) or property
``topicProperty`` of an object argument (TypeScript). A list literal yields one
link per topic. ``payloadArg``/``handlerArg`` make the call count only when that
argument is present.
"""
from i18n import tr
import hashlib
import json
import os
import re
from pathlib import Path

LANGUAGES = ("python", "typescript", "go")
ENV = "ARCHGUARD_EVENT_SDKS"
CONFIG_ENV = "ARCHGUARD_EVENTS_CONFIG"
IDENT = re.compile(r"^[A-Za-z_$][A-Za-z0-9_$]*$")
ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
KEYS = {"id", "language", "module", "client", "publish", "subscribe", "topicArg", "topicKeyword", "topicProperty",
        "payloadArg", "payloadKeyword", "handlerArg", "handlerKeyword", "note"}

DEFAULTS = [
    {"id": "archguard-python", "language": "python", "module": "archguard.events",
     "publish": ["publish"], "subscribe": ["subscribe"], "topicArg": 0, "topicKeyword": "topic",
     "payloadArg": 1, "payloadKeyword": "payload", "handlerArg": 1, "handlerKeyword": "handler"},
    {"id": "archguard-typescript", "language": "typescript", "module": "@archguard/events",
     "publish": ["publish"], "subscribe": ["subscribe"], "topicArg": 0, "payloadArg": 1, "handlerArg": 1},
    {"id": "archguard-go", "language": "go", "module": "example.com/archguard/pilot/events",
     "publish": ["Publish"], "subscribe": ["Subscribe"], "topicArg": 0, "payloadArg": 1, "handlerArg": 1},
]


def validate(data):
    """Return the effective SDK list (defaults first unless disabled)."""
    if not isinstance(data, dict) or data.get("version") != 1 or set(data) - {"version", "sdks", "includeDefaults"}:
        raise ValueError(tr('Olay SDK yapılandırması version: 1, sdks ve isteğe bağlı includeDefaults içermeli'))
    if not isinstance(data.get("includeDefaults", True), bool) or not isinstance(data.get("sdks", []), list):
        raise ValueError(tr('includeDefaults true/false, sdks bir liste olmalı'))
    sdks = [dict(item) for item in DEFAULTS] if data.get("includeDefaults", True) else []
    seen = {item["id"] for item in sdks}
    for item in data.get("sdks", []):
        name = item.get("id") if isinstance(item, dict) else None

        def fail(message):
            raise ValueError(tr("Olay SDK'sı {0}: {1}", name or '?', message))

        if not isinstance(item, dict) or set(item) - KEYS:
            fail(tr('bilinmeyen alan: ') + ", ".join(sorted(set(item) - KEYS)) if isinstance(item, dict) else tr('nesne olmalı'))
        if not isinstance(name, str) or not ID.match(name) or name in seen:
            fail(tr('benzersiz ve geçerli bir id gerekli'))
        seen.add(name)
        if item.get("language") not in LANGUAGES:
            fail("language " + "/".join(LANGUAGES) + tr(' olmalı'))
        if ("module" in item) == ("client" in item):
            fail(tr('module veya client alanlarından tam olarak biri gerekli'))
        if "client" in item and item["language"] != "python":
            fail(tr('client yalnızca Python için desteklenir'))
        target = item.get("module") or item.get("client")
        if not isinstance(target, str) or not target.strip() or target != target.strip():
            fail(tr('module/client boş olamaz'))
        if "client" in item and "." not in target:
            fail(tr('client modül.Sınıf biçiminde olmalı'))
        roles = [role for role in ("publish", "subscribe") if role in item]
        if not roles:
            fail(tr('publish veya subscribe listesi gerekli'))
        for role in roles:
            names = item[role]
            if (not isinstance(names, list) or not names or len(set(names)) != len(names)
                    or any(not isinstance(n, str) or not IDENT.match(n) for n in names)):
                fail(tr('{0} benzersiz fonksiyon adlarından oluşan boş olmayan bir liste olmalı', role))
        if set(item.get("publish", [])) & set(item.get("subscribe", [])):
            fail(tr('aynı ad hem publish hem subscribe olamaz'))
        for key in ("topicArg", "payloadArg", "handlerArg"):
            if key in item and (type(item[key]) is not int or not 0 <= item[key] <= 9):
                fail(tr('{0} 0-9 arası tam sayı olmalı', key))
        for key in ("topicKeyword", "payloadKeyword", "handlerKeyword", "topicProperty"):
            if key in item and (not isinstance(item[key], str) or not IDENT.match(item[key])):
                fail(tr('{0} geçerli bir ad olmalı', key))
        if "topicKeyword" in item and item["language"] != "python":
            fail(tr('topicKeyword yalnızca Python için geçerlidir'))
        if "topicProperty" in item and item["language"] != "typescript":
            fail(tr('topicProperty yalnızca TypeScript için geçerlidir'))
        sdks.append(dict(item, topicArg=item.get("topicArg", 0)))
    return sdks


def load(path):
    data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    return validate(data)


_current = None  # process-wide, so scanner worker threads see the same configuration


def configure(sdks):
    """Set the SDK list for scans in this process (None restores defaults or ARCHGUARD_EVENTS_CONFIG)."""
    global _current
    _current = None if sdks is None else list(sdks)


def current():
    global _current
    if _current is None:
        configured = os.environ.get(CONFIG_ENV)
        _current = load(configured) if configured else [dict(item) for item in DEFAULTS]
    return _current


def for_language(language, sdks=None):
    return [item for item in (current() if sdks is None else sdks) if item["language"] == language]


def environment(language, sdks=None):
    """Environment for an external scanner process (Node or Go)."""
    return dict(os.environ, **{ENV: json.dumps(for_language(language, sdks), ensure_ascii=False)})


def digest(sdks=None):
    body = json.dumps(current() if sdks is None else sdks, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(body.encode("utf-8")).hexdigest()
