"""Service links that only exist once deployment configuration is read ("dinamik bağlantılar").

Real services rarely write the address of the service they call into their code. They read it from
an environment variable whose value is set in a Kubernetes manifest or a Compose file, register a
typed HTTP client with a base address in another project, name the target by its service-discovery
name ("http://customers-service", "lb://vets-service", "https+http://catalog-api"), or publish
typed integration events whose routing key is the class name. The syntax scanners see none of
these as a link to a known service. This module reads the configuration and turns them into
ordinary references, publications and subscriptions with two-sided evidence (the line in the code
and the line in the configuration).

Sources it understands:

* environment variables ending in _ADDR, _ADDRESS, _URL, _URI, _HOST or _ENDPOINT read in code,
  resolved through Kubernetes Deployment/StatefulSet env, Docker Compose environment and .env files;
* service-discovery names: code folders, Kubernetes Service names, Compose service names and build
  contexts, Spring `spring.application.name`, .NET Aspire `AddProject<Projects.X>("name")`;
* URL literals with such a name in code and in application.yml / appsettings.json / properties;
* C# integration events: `new XIntegrationEvent(...)` publishes, `AddSubscription<XIntegrationEvent, H>`
  subscribes (the class name is the routing key, as in RabbitMQ-based event buses).

What cannot be resolved is reported, never guessed: an address variable without a value is an
unresolved reference ("config-value-missing"); a value naming a host that is no known service is
listed as an external dependency (a database, a collector, a third-party API), not as a link.
"""
from i18n import tr
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
# Source code of any common language: it makes a folder a service, even when ArchGuard has no scanner for the
# language (C++, Elixir, Scala): its environment variables and service names are still read.
CODE = {".go", ".py", ".java", ".kt", ".cs", ".ts", ".tsx", ".js", ".mjs", ".cjs", ".rs", ".php", ".rb",
        ".cpp", ".cc", ".c", ".h", ".hpp", ".ex", ".exs", ".scala", ".swift", ".dart", ".fs", ".clj"}
CONFIG = {".yml", ".yaml", ".json", ".properties", ".env", ".conf", ".template", ".toml", ".sh"}
SKIP_DIRS = {".git", "node_modules", "bin", "obj", "target", "build", "dist", "vendor", "__pycache__", ".venv",
             "test", "tests", "e2e"}
NAME = r"[A-Z][A-Z0-9_]*_(?:ADDR|ADDRESS|URL|URI|HOST|ENDPOINT)"
ADDRESS = re.compile(rf"""["']({NAME})["']|process\.env\.({NAME})\b|\$\{{({NAME})(?::[^}}]*)?\}}""")
# A default written next to the variable: getenv('X', 'cart'), getOrDefault("X", "cart"),
# process.env.X || 'cart', ${X:cart}
DEFAULT = re.compile(rf"""(?:["']({NAME})["']\s*,\s*["']([^"']+)["']"""
                     rf"""|(?:process\.env\.({NAME})|["']({NAME})["']\s*\)\]?)\s*(?:\|\||\?\?|\?:|\bor\b)\s*["'`]([^"'`]+)["'`]"""
                     rf"""|\$\{{({NAME}):-?([^}}]+)\}})""")
OWN = re.compile(r"^(?:LISTEN|BIND|PUBLIC|BASE|SELF|OWN|EXTERNAL|CALLBACK)_")
URL = re.compile(r"""(?:https?|https\+http|grpcs?|lb|dns:///?)://([a-z0-9][a-z0-9-]*[a-z0-9])(?=[:/"'\s]|$)""", re.I)
EVENT_CLASS = re.compile(r"\b(?:class|record)\s+(\w+IntegrationEvent)\b")
EVENT_NEW = re.compile(r"\bnew\s+(\w+IntegrationEvent)\s*\(")
EVENT_SUB = re.compile(r"\bAddSubscription\s*<\s*(\w+IntegrationEvent)\s*,")
ASPIRE = re.compile(r"""AddProject\s*<\s*Projects\.(\w+)\s*>\s*\(\s*"([a-z0-9][a-z0-9-]*)\"""")
SPRING_NAME = re.compile(r"^\s*spring\.application\.name\s*[=:]\s*(\S+)", re.M)


COPY_EXTRA = {".tf", ".csproj", ".jsx", ".tsx", ".mts", ".cts"}


def wanted(relative):
    """A file a revision copy must hold so that the scanners and this module see what they would see in a
    checkout (PR and workspace mode): source code, the configuration formats above, Dockerfiles and .env files."""
    parts = Path(relative).parts
    if not parts or set(parts[:-1]) & SKIP_DIRS:
        return False
    name = parts[-1].lower()
    return (Path(name).suffix in CODE | CONFIG | COPY_EXTRA or name == "dockerfile" or name.endswith(".dockerfile")
            or name == ".env" or name.endswith(".env"))


def norm(text):
    return re.sub(r"[^a-z0-9]", "", text.lower())


def yaml_module():
    sys.path.insert(0, str(ROOT / ".ci-bin" / "api"))
    try:
        import yaml
        return yaml
    except ImportError:
        return None
    finally:
        sys.path.pop(0)


def walk(folder):
    for path in sorted(Path(folder).rglob("*")):
        folders = path.relative_to(folder).parts[:-1]
        # Hidden folders hold tooling, not services (.yarn/releases, .github, .devcontainer).
        if path.is_file() and not (set(folders) & SKIP_DIRS) and not any(f.startswith(".") for f in folders):
            yield path


def lines(path):
    try:
        return path.read_text(encoding="utf-8-sig", errors="replace").splitlines()
    except OSError:
        return []


class Index:
    """Known services, the names they answer to, and the configuration values per service."""

    def __init__(self, roots, declared=()):
        self.services = {}  # service -> folder; a folder with no source code (manifests, data) is not a service
        # Services the architecture policy names that have no scanned source here: a third-party daemon deployed
        # with the system (a feature-flag service) or code in a language ArchGuard does not read. They answer
        # to their exact name only.
        self.codeless = set()
        for root in roots:
            for child in sorted(Path(root).iterdir()) if Path(root).is_dir() else []:
                if child.is_dir() and not child.name.startswith(".") and any(
                        path.suffix in CODE for path in walk(child)):
                    self.services.setdefault(child.name, child)
        self.aliases = {}  # host -> (service, evidence)
        self.codeless = {name for name in declared if name not in self.services}
        self.env = defaultdict(dict)  # service -> {VAR: (value, evidence)}
        self.declared = []  # (service, other name, evidence): Compose depends_on
        self.configmaps = {}  # ConfigMap name -> {key: (value, evidence)}
        self.pending = []  # (service, VAR or None, configmap, key or None, evidence) resolved after all files
        self.shared_env = {}
        for service, folder in self.services.items():
            self.alias(service, service, None)
        for service, folder in self.services.items():
            # A service folder may hold several deployable parts (src/ledger/balancereader): their names
            # answer for the service that contains them.
            for child in sorted(folder.iterdir()):
                if child.is_dir() and not child.name.startswith(".") and child.name not in SKIP_DIRS and any(
                        path.suffix in CODE for path in walk(child)):
                    self.alias(child.name, service, None)

    def owner(self, path):
        path = Path(path).resolve()
        for service, folder in self.services.items():
            try:
                path.relative_to(folder.resolve())
                return service
            except ValueError:
                continue
        return None

    def match(self, name):
        """The code service a deployment or discovery name refers to: exact, then a unique suffix match."""
        key = norm(name)
        if not key:
            return None
        exact = [s for s in self.services if norm(s) == key]
        if exact:
            return exact[0]
        codeless = sorted(s for s in self.codeless if norm(s) == key)
        if codeless:
            return codeless[0]
        # "customers-service" names the folder "spring-petclinic-customers-service"; the reverse
        # ("redis-cart" for a folder "cart") would be a guess, so it is not made.
        suffix = [s for s in self.services if len(key) >= 4 and norm(s).endswith(key)]
        return suffix[0] if len(suffix) == 1 else None

    def alias(self, host, service, evidence):
        host = host.lower()
        if (service in self.services or service in self.codeless) and host not in self.aliases:
            self.aliases[host] = (service, evidence)

    def resolve_host(self, host):
        host = host.lower()
        if host in self.aliases:
            return self.aliases[host][0]
        service = self.match(host)
        if service:
            self.alias(host, service, None)
        return service


ANY_SCHEME = re.compile(r"^[a-z][a-z0-9+.-]*://(?:[^@/\s]*@)?([a-z0-9][a-z0-9.-]*[a-z0-9])(?=[:/?#]|$)", re.I)


def host_of(value):
    value = str(value).strip().strip("\"'")
    match = URL.search(value)
    if match:
        return match.group(1).lower()
    match = ANY_SCHEME.match(value)  # redis://cache:6379, amqp://guest:guest@rabbitmq, postgres://db/orders
    if match:
        return match.group(1).lower()
    match = re.match(r"^([a-z0-9][a-z0-9.-]*[a-z0-9])(?::\d+)?(?:/.*)?$", value, re.I)
    if match and not re.fullmatch(r"[\d.]+", match.group(1)):
        return match.group(1).split(".")[0].lower()
    return None


def find_line(text_lines, needle):
    for number, line in enumerate(text_lines, 1):
        if needle in line:
            return number
    return 1


def read_configuration(index, config_roots, notes):
    yaml = yaml_module()
    if yaml is None:
        notes.append("yaml-missing")
    for folder in config_roots:
        for path in walk(folder):
            name = path.name.lower()
            text = lines(path)
            if name == ".env" or name.endswith(".env"):
                for number, line in enumerate(text, 1):
                    match = re.match(r"^\s*([A-Z][A-Z0-9_]*)\s*=\s*(.*)$", line)
                    if match:
                        index.shared_env.setdefault(match[1], (match[2], dict(file=str(path), line=number)))
                continue
            if name == "dockerfile" or name.endswith(".dockerfile"):
                service = index.owner(path)
                joined, buffer, start = [], "", None  # backslash continuations belong to the instruction above
                for number, line in enumerate(text, 1):
                    start = start or number
                    if line.rstrip().endswith("\\"):
                        buffer += line.rstrip()[:-1] + " "
                        continue
                    joined.append((start, buffer + line))
                    buffer, start = "", None
                for number, line in joined:
                    match = re.match(r"^\s*ENV\s+(.+)$", line, re.I)
                    if not (service and match):
                        continue
                    pairs = re.findall(r"([A-Z][A-Z0-9_]*)=(\S+)", match[1]) or [tuple(match[1].split(None, 1))]
                    for key, value in (p for p in pairs if len(p) == 2):
                        index.env[service].setdefault(key, (value.strip("\"'"), dict(file=str(path), line=number)))
                continue
            if path.suffix == ".cs":
                for number, line in enumerate(text, 1):
                    for project, host in ASPIRE.findall(line):
                        service = index.match(project.replace("_", "."))
                        if service:
                            index.alias(host, service, dict(file=str(path), line=number))
                continue
            if path.suffix == ".properties":
                found = SPRING_NAME.search("\n".join(text))
                service = index.owner(path)
                if found and service:
                    index.alias(found[1], service, dict(file=str(path), line=find_line(text, found[0].strip())))
                continue
            if path.suffix not in (".yml", ".yaml") or yaml is None:
                continue
            try:
                documents = [d for d in yaml.safe_load_all("\n".join(text)) if isinstance(d, dict)]
            except Exception:  # noqa: BLE001 - templated YAML (Helm) is not plain YAML
                continue
            for document in documents:
                read_document(index, document, path, text)
    for service, variable, configmap, key, where in index.pending:
        data = index.configmaps.get(configmap, {})
        for name, (value, origin) in data.items():
            if (key is None or name == key) and (variable or name) not in index.env[service]:
                index.env[service][variable or name] = (value, origin)


def read_document(index, document, path, text):
    kind = document.get("kind")
    evidence = lambda needle: dict(file=str(path), line=find_line(text, needle))  # noqa: E731
    if kind in ("Deployment", "StatefulSet", "DaemonSet", "Job", "Pod"):
        name = (document.get("metadata") or {}).get("name", "")
        service = index.resolve_host(name) if name else None
        spec = document.get("spec") or {}
        template = (spec.get("template") or {}).get("spec") or spec
        for container in template.get("containers") or []:
            for item in container.get("env") or []:
                if not (service and isinstance(item, dict)):
                    continue
                if "value" in item:
                    index.env[service].setdefault(item["name"], (item["value"], evidence(f"name: {item['name']}")))
                ref = ((item.get("valueFrom") or {}).get("configMapKeyRef") or {})
                if ref.get("name"):
                    index.pending.append((service, item["name"], ref["name"], ref.get("key", item["name"]),
                                          evidence(f"name: {item['name']}")))
            for source in container.get("envFrom") or []:
                ref = (source or {}).get("configMapRef") or {}
                if service and ref.get("name"):
                    index.pending.append((service, None, ref["name"], None, evidence(ref["name"])))
        if service:
            index.alias(name, service, evidence(f"name: {name}"))
    elif kind == "ConfigMap":
        name = (document.get("metadata") or {}).get("name", "")
        data = document.get("data") or {}
        # The first configuration root wins when variants (e.g. a monolith overlay) reuse a ConfigMap name.
        index.configmaps.setdefault(name, {str(k): (str(v), evidence(f"{k}:")) for k, v in data.items()
                                           if not isinstance(v, (dict, list))})
    elif kind == "Service":
        name = (document.get("metadata") or {}).get("name", "")
        selector = (document.get("spec") or {}).get("selector") or {}
        target = selector.get("app") or selector.get("app.kubernetes.io/name") or name
        service = index.resolve_host(str(target))
        if service and name:
            index.alias(name, service, evidence(f"name: {name}"))
    elif isinstance(document.get("services"), dict) and not kind:
        for name, body in document["services"].items():
            body = body if isinstance(body, dict) else {}
            build = body.get("build")
            context = build.get("context") if isinstance(build, dict) else build
            service = index.match(Path(str(context)).name) if context else None
            service = service or index.match(name)
            if not service:
                continue
            index.alias(name, service, evidence(f"{name}:"))
            depends = body.get("depends_on") or []
            for other in (depends if isinstance(depends, list) else list(depends)):
                index.declared.append((service, str(other), evidence(f"- {other}")))
            environment = body.get("environment") or {}
            if isinstance(environment, list):
                environment = dict(item.split("=", 1) for item in environment if isinstance(item, str) and "=" in item)
            for key, value in environment.items():
                index.env[service].setdefault(key, (value, evidence(f"{key}")))
    spring = ((document.get("spring") or {}).get("application") or {}).get("name") if isinstance(
        document.get("spring"), dict) else None
    if spring:
        service = index.owner(path)
        if service:
            index.alias(str(spring), service, evidence(f"name: {spring}"))


def analyze(roots, config_roots, scans=(), locate=None, services=()):
    """Return a scan in the same shape as the language scanners. HTTP references the language
    scanners already found on a line are completed in place (target host and provider) instead of
    being reported twice. locate(ref) gives the file of a scanner's reference when its "file" is not a
    path on this disk (workspace mode keeps repository-relative names). services: the names the architecture
    policy declares; one without source code here is still a link target under its exact name."""
    locate = locate or (lambda ref: Path(ref["file"]))
    index = Index(roots, services)
    scan = {key: [] for key in ("publications", "subscriptions", "references", "unresolved", "external", "notes")}
    read_configuration(index, list(config_roots) or list(roots), scan["notes"])
    known = defaultdict(list)
    for other in scans:
        for ref in other.get("references", []):
            if ref.get("kind") == "http":
                known[str(Path(locate(ref)).resolve()), ref.get("line")].append(ref)
    seen = set()
    declared = set()
    files = []
    for folder in roots:
        for path in walk(folder):
            service = index.owner(path)
            if service and (path.suffix in CODE or path.suffix in CONFIG):
                files.append((service, path))
    defaults = {}  # (service, VAR) -> (value, evidence): a default anywhere in the service's own files
    reported = set()
    for service, path in files:
        text = lines(path)
        if path.suffix == ".cs":
            declared.update(EVENT_CLASS.findall("\n".join(text)))
        for number, line in enumerate(text, 1):
            for match in DEFAULT.finditer(line):
                name = match[1] or match[3] or match[4] or match[6]
                value = match[2] or match[5] or match[7]
                defaults.setdefault((service, name), (value, dict(file=str(path), line=number, default=True)))
    for service, path in files:
        text = lines(path)
        code = path.suffix in CODE
        for number, line in enumerate(text, 1):
            site = dict(service=service, file=str(path), line=number)
            if code or path.suffix in CONFIG:
                for groups in ADDRESS.findall(line):
                    variable = next(g for g in groups if g)
                    if OWN.match(variable) or (service, variable) in reported:
                        continue
                    reported.add((service, variable))
                    config(index, scan, site, variable, defaults.get((service, variable)))
            for host in URL.findall(line):
                provider = index.resolve_host(host)
                if not provider or provider == service:
                    continue
                existing = known.get((str(path.resolve()), number))
                if existing:
                    for ref in existing:
                        if not ref.get("provider"):
                            ref.update(target=ref.get("target") or host.lower(), provider=provider,
                                       via="discovery-name")
                elif (str(path), number, host) not in seen:
                    seen.add((str(path), number, host))
                    scan["references"].append(dict(site, kind="http", target=host.lower(), provider=provider,
                                                   via="discovery-name"))
            if path.suffix == ".cs":
                for event in EVENT_NEW.findall(line):
                    if event in declared:
                        scan["publications"].append(dict(site, topic=event, via="integration-event"))
                for event in EVENT_SUB.findall(line):
                    scan["subscriptions"].append(dict(site, topic=event, via="integration-event"))
    # Kafka and RabbitMQ client calls whose topic is a constant, an environment variable or a property (broker_links).
    import broker_links
    texts = [(service, path, "\n".join(lines(path))) for service, path in files]
    infrastructure = broker_links.infrastructure_files(list(config_roots) or list(roots), walk,
                                                        lambda path: "\n".join(lines(path)))
    brokers = broker_links.analyze(index, texts, lambda service, variable: index.env[service].get(variable)
                                   or index.shared_env.get(variable), infrastructure)
    already = {(str(Path(locate(site)).resolve()), site.get("line"), site.get("topic"))
               for other in scans for key in ("publications", "subscriptions") for site in other.get(key, [])}
    for key in ("publications", "subscriptions", "unresolved"):
        for site in brokers[key]:
            if key == "unresolved" or (str(Path(site["file"]).resolve()), site["line"], site["topic"]) not in already:
                scan[key].append(site)
    for service, other, where in index.declared:
        provider = index.resolve_host(other)
        if provider and provider != service:
            scan["references"].append(dict(service=service, file=where["file"], line=where["line"], kind="config",
                                           target="depends_on", provider=provider, via="compose-depends-on"))
    scan["aliases"] = {host: service for host, (service, _) in sorted(index.aliases.items())}
    return scan


def redact(raw):
    """An address value as it may appear in a report: user name, password, query and fragment removed
    (AMQP_URL=amqp://guest:guest@rabbitmq:5672/x?heartbeat=30 -> amqp://rabbitmq:5672/x)."""
    text = str(raw)
    text = re.sub(r"^([A-Za-z][A-Za-z0-9+.-]*://)[^/@\s]*@", r"\1", text)
    if "://" not in text and "@" in text:
        text = text.rsplit("@", 1)[1]  # user:password@host without a scheme
    return re.split(r"[?#]", text, maxsplit=1)[0]


def config(index, scan, site, variable, default=None):
    # Deployment configuration wins over a default written in the service's own files.
    value = index.env[site["service"]].get(variable) or index.shared_env.get(variable) or default
    if value is None:
        scan["unresolved"].append(dict(site, kind="config", target=variable, reason="config-value-missing"))
        return
    raw, where = value
    host = host_of(raw)
    provider = index.resolve_host(host) if host else None
    if provider and provider != site["service"]:
        scan["references"].append(dict(site, kind="config", target=variable, provider=provider,
                                       value=redact(raw), config=where))
    elif host and not provider:
        scan["external"].append(dict(site, target=variable, value=redact(raw), host=host, config=where))
    elif not host:
        scan["unresolved"].append(dict(site, kind="config", target=variable, value=redact(raw), config=where,
                                       reason="config-value-unreadable"))


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=tr('Yapılandırmadan çözülen servis bağlantılarını listeler'))
    parser.add_argument("roots", nargs="+", type=Path)
    parser.add_argument("--config-root", action="append", type=Path, default=[])
    args = parser.parse_args()
    result = analyze(args.roots, args.config_root)
    print(json.dumps({k: (len(v) if isinstance(v, list) else v) for k, v in result.items()}, ensure_ascii=False, indent=1))
