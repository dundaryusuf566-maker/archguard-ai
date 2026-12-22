"""Software bill of materials (Tur 3): a CycloneDX 1.6 JSON SBOM of everything ArchGuard pins or ships.

    python tools/sbom.py                 # writes lab-local/sbom/archguard-ai-<version>.cdx.json
    python tools/sbom.py --check         # also fails on schema errors and licences outside tools/license-policy.json
    python tools/project.py sbom         # the same as --check

What is listed, and where it comes from (nothing is guessed, nothing is downloaded):
* Python packages: every pinned line of requirements-*.txt, with the feature that needs it. The licence comes
  from tools/license-policy.json, because requirements files carry none.
* npm packages: the three package-lock.json files (version, licence and SHA-512 integrity hash as npm recorded
  them, dev dependencies marked), and the dependency graph between them.
* The Go analyzer: it imports only the Go standard library.
* The Java scanner: it uses only the JDK compiler API.
* The Docker image: base images (pinned by tag, not digest: known limitation D6) and the Debian packages it
  installs (not pinned: they come from the Debian archive at build time).
* The optional Windows compilers (tools/windows_compilers.py) with their SHA-256 hashes.
* Data files copied into the repository: the SARIF and CycloneDX JSON schemas, with SHA-256.

The output is deterministic for a commit: the timestamp is the commit time and the serial number is derived from
the content, so the same commit gives the same file on every machine.
"""
import argparse
import ast
import base64
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from i18n import tr  # noqa: E402

POLICY = ROOT / "tools" / "license-policy.json"
SCHEMAS = ROOT / "tools" / "schemas" / "cyclonedx"
LOCKS = {"package-lock.json": "core: TypeScript analysis",
         "forge/package-lock.json": "Forge app (Bitbucket PR comments)",
         "jira-graph/package-lock.json": "Jira app (impact graph)"}
FEATURES = {"api": "API contracts (Protobuf, GraphQL, OpenAPI)", "csharp": "C# parser", "docs": "roadmap PDF",
            "migrate": "six-language batch moves", "perf": "memory sampling", "rust": "Rust parser", "kotlin": "Kotlin parser",
            "sarif": "SARIF and SBOM schema validation", "security": "encrypted vault"}
DATA_FILES = {"tools/schemas/sarif-schema-2.1.0.json": ("sarif-schema", "2.1.0", "pkg:generic/oasis/sarif-schema@2.1.0",
                                                        None),
              "tools/schemas/cyclonedx/bom-1.6.schema.json": ("cyclonedx-bom-schema", "1.6.1",
                                                              "pkg:generic/cyclonedx/bom-schema@1.6.1", "Apache-2.0"),
              "tools/schemas/cyclonedx/spdx.schema.json": ("cyclonedx-spdx-schema", "1.6.1",
                                                           "pkg:generic/cyclonedx/spdx-schema@1.6.1", "Apache-2.0"),
              "tools/schemas/cyclonedx/jsf-0.82.schema.json": ("cyclonedx-jsf-schema", "0.82",
                                                               "pkg:generic/cyclonedx/jsf-schema@0.82", "Apache-2.0")}
SPDX_ID = re.compile(r"^[A-Za-z0-9.+-]+$")


def git(*args):
    try:
        return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return ""


def prop(name, value):
    return {"name": f"archguard:{name}", "value": str(value)}


def licences(text):
    """CycloneDX licence choice for an SPDX id, an SPDX expression, or a free-text licence name."""
    if not text:
        return []
    if SPDX_ID.match(text) and not text.startswith("LicenseRef-"):
        return [{"license": {"id": text}}]
    if re.search(r"\s(OR|AND|WITH)\s", text) or text.startswith("LicenseRef-"):
        return [{"expression": text}]
    return [{"license": {"name": text}}]


def licence_text(component):
    for item in component.get("licenses", []):
        if "expression" in item:
            return item["expression"]
        lic = item["license"]
        return lic.get("id") or lic.get("name")
    return None


def python_components(policy):
    """Every pinned requirement, once, with the features that need it."""
    found = {}
    for path in sorted(ROOT.glob("requirements-*.txt")):
        feature = path.stem.split("-", 1)[1]
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.split("#")[0].strip()
            if not line:
                continue
            spec, _, marker = line.partition(";")
            match = re.fullmatch(r"([A-Za-z0-9_.-]+)==([^\s]+)", spec.strip())
            if not match:
                raise ValueError(tr("{0}: tam sürüme sabitlenmemiş satır: {1}", path.name, line))
            name = re.sub(r"[-_.]+", "-", match.group(1)).lower()
            key = f"{name}=={match.group(2)}"
            row = found.setdefault(key, dict(name=name, version=match.group(2), features=set(), marker=marker.strip()))
            row["features"].add(feature)
    out = []
    for key, row in sorted(found.items()):
        entry = policy["python"].get(key, {})
        purl = f"pkg:pypi/{row['name']}@{row['version']}"
        comp = {"type": "library", "bom-ref": purl, "name": row["name"], "version": row["version"], "purl": purl,
                "scope": "optional", "licenses": licences(entry.get("license")),
                "properties": [prop("ecosystem", "python"),
                               prop("feature", ", ".join(f"{f} ({FEATURES.get(f, f)})" for f in sorted(row["features"]))),
                               prop("licenseBasis", entry.get("basis", "missing from tools/license-policy.json"))]}
        if row["marker"]:
            comp["properties"].append(prop("environmentMarker", row["marker"]))
        out.append(comp)
    return out


def npm_purl(name, version):
    return "pkg:npm/" + ("%40" + name[1:] if name.startswith("@") else name) + f"@{version}"


def sri_hash(integrity):
    out = []
    for token in (integrity or "").split():
        algorithm, _, value = token.partition("-")
        if algorithm in ("sha512", "sha384", "sha256", "sha1"):
            alg = {"sha512": "SHA-512", "sha384": "SHA-384", "sha256": "SHA-256", "sha1": "SHA-1"}[algorithm]
            out.append({"alg": alg, "content": base64.b64decode(value).hex()})
    return out


def npm_components():
    """Packages of the three lock files; the same package in two lock files is listed once."""
    comps, graph, roots = {}, {}, {}
    for lock, purpose in LOCKS.items():
        data = json.loads((ROOT / lock).read_text(encoding="utf-8"))
        packages = data["packages"]

        def resolve(path, name):
            base = path
            while True:
                candidate = (base + "/" if base else "") + "node_modules/" + name
                if candidate in packages:
                    return candidate
                if not base:
                    return None
                cut = base.rfind("/node_modules/")
                base = base[:cut] if cut >= 0 else ""

        refs = {}
        for path, pkg in packages.items():
            if not path or pkg.get("link"):
                continue
            name = pkg.get("name") or path.rsplit("node_modules/", 1)[-1]
            purl = npm_purl(name, pkg["version"])
            refs[path] = purl
            comp = comps.get(purl)
            if comp is None:
                comp = comps[purl] = {"type": "library", "bom-ref": purl, "name": name, "version": pkg["version"],
                                      "purl": purl, "scope": "excluded" if pkg.get("dev") else "required",
                                      "licenses": licences(pkg.get("license")), "hashes": sri_hash(pkg.get("integrity")),
                                      "properties": [prop("ecosystem", "npm")], "_manifests": set()}
            elif not pkg.get("dev"):
                comp["scope"] = "required"
            comp["_manifests"].add(f"{lock} ({purpose})")
        for path, pkg in packages.items():
            if not path or pkg.get("link"):
                continue
            deps = {**pkg.get("dependencies", {}), **pkg.get("optionalDependencies", {})}
            graph.setdefault(refs[path], set()).update(filter(None, (refs.get(resolve(path, n)) for n in deps)))
        top = {**packages[""].get("dependencies", {}), **packages[""].get("devDependencies", {})}
        roots[lock] = sorted(filter(None, (refs.get(resolve("", n)) for n in top)))
    for comp in comps.values():
        comp["properties"].append(prop("manifest", "; ".join(sorted(comp.pop("_manifests")))))
    return sorted(comps.values(), key=lambda c: c["bom-ref"]), graph, roots


def dockerfile_components():
    text = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    out = []
    for image in re.findall(r"^FROM\s+(\S+)", text, re.M):
        name, _, tag = image.partition(":")
        purl = f"pkg:docker/library/{name}@{tag}"
        out.append({"type": "container", "bom-ref": purl, "name": name, "version": tag, "purl": purl,
                    "licenses": licences("LicenseRef-Docker-Official-Image"),
                    "properties": [prop("ecosystem", "docker"), prop("pinning", "tag only, no digest (known limitation D6)"),
                                   prop("shipped", "yes" if name == "python" else "build stage only")]})
    install = re.search(r"apt-get install[^\n]*?--no-install-recommends ([^\\\n&]+)", text)
    for name in (install.group(1).split() if install else []):
        purl = f"pkg:deb/debian/{name}?distro=debian-12"
        known = {"git": "GPL-2.0-only", "openjdk-17-jdk-headless": "GPL-2.0-only WITH Classpath-exception-2.0"}
        out.append({"type": "application", "bom-ref": purl, "name": name, "purl": purl,
                    "licenses": licences(known.get(name)),
                    "properties": [prop("ecosystem", "debian"),
                                   prop("pinning", "not pinned: the version the Debian bookworm archive has at build time")]})
    return out


def go_and_java_components():
    imports = re.findall(r'^\s*"([^"]+)"', re.search(r"import \((.*?)\)", (ROOT / "go-producer" / "main.go").read_text(
        encoding="utf-8"), re.S).group(1), re.M)
    third_party = [name for name in imports if "." in name.split("/")[0]]
    if third_party:
        raise ValueError(tr("Go analiz aracı standart kütüphane dışı paket içe aktarıyor: {0}", ", ".join(third_party)))
    go = {"type": "framework", "bom-ref": "pkg:golang/stdlib@1.27.5", "name": "go-stdlib", "version": "1.27.5",
          "purl": "pkg:golang/stdlib@1.27.5", "scope": "required", "licenses": licences("BSD-3-Clause"),
          "properties": [prop("ecosystem", "go"), prop("usedBy", "go-producer/main.go (Go analyzer)"),
                         prop("packages", ", ".join(sorted(imports))),
                         prop("note", "version of the Docker build; a local build uses the installed Go 1.22 or newer")]}
    java_imports = sorted(set(re.findall(r"^import\s+([\w.]+)\.[\w*]+;", (ROOT / "java-analyzer" / "ServiceScanner.java")
                                         .read_text(encoding="utf-8"), re.M)))
    outside = [name for name in java_imports if not name.startswith(("java.", "javax.", "com.sun.source"))]
    if outside:
        raise ValueError(tr("Java tarayıcısı JDK dışı paket içe aktarıyor: {0}", ", ".join(outside)))
    java = {"type": "platform", "bom-ref": "archguard:jdk", "name": "jdk", "version": "17+", "scope": "optional",
            "properties": [prop("ecosystem", "java"), prop("usedBy", "java-analyzer/ServiceScanner.java"),
                           prop("packages", ", ".join(java_imports)),
                           prop("note", "the user's own JDK 17 or newer; in the Docker image openjdk-17-jdk-headless")]}
    return [go, java]


def windows_components():
    tree = ast.parse((ROOT / "tools" / "windows_compilers.py").read_text(encoding="utf-8"))
    consts = {t.id: ast.literal_eval(n.value) for n in tree.body if isinstance(n, ast.Assign)
              for t in n.targets if isinstance(t, ast.Name) and isinstance(n.value, (ast.Constant, ast.Dict))}
    rust_version = re.search(r"-(\d+\.\d+\.\d+)-\{TARGET\}", (ROOT / "tools" / "windows_compilers.py").read_text(
        encoding="utf-8")).group(1)
    out = []
    for name, digest in sorted(consts["COMPONENTS"].items()):
        purl = f"pkg:generic/rust-lang/{name}@{rust_version}?target={consts['TARGET']}"
        out.append({"type": "application", "bom-ref": purl, "name": name, "version": rust_version, "purl": purl,
                    "scope": "optional", "licenses": licences("MIT OR Apache-2.0"),
                    "hashes": [{"alg": "SHA-256", "content": digest}],
                    "properties": [prop("ecosystem", "windows-toolchain"),
                                   prop("feature", "optional Windows test compilers (tools/project.py windows-compilers)")]})
    roslyn = re.search(r"toolset/([\d.]+)/.*?\"([0-9a-f]{64})\"", (ROOT / "tools" / "windows_compilers.py").read_text(
        encoding="utf-8"), re.S)
    purl = f"pkg:nuget/Microsoft.Net.Compilers.Toolset@{roslyn.group(1)}"
    out.append({"type": "application", "bom-ref": purl, "name": "Microsoft.Net.Compilers.Toolset", "version": roslyn.group(1),
                "purl": purl, "scope": "optional", "licenses": licences("MIT"),
                "hashes": [{"alg": "SHA-256", "content": roslyn.group(2)}],
                "properties": [prop("ecosystem", "windows-toolchain"),
                               prop("feature", "optional Windows test compilers (tools/project.py windows-compilers)")]})
    return out


ANDROID_LICENCES = {"junit:junit": "EPL-1.0", "org.json:json": "LicenseRef-Public-Domain"}


def android_components():
    """The Android viewer (android/, Tur 6): Gradle plugins, libraries and the Gradle wrapper. Versions that the
    Compose BOM chooses are recorded with the BOM's version; Gradle resolves their exact versions at build time."""
    folder = ROOT / "android"
    if not (folder / "app" / "build.gradle.kts").is_file():
        return []
    build = (folder / "app" / "build.gradle.kts").read_text(encoding="utf-8")
    root = (folder / "build.gradle.kts").read_text(encoding="utf-8")
    out = []

    def add(group, name, version, scope, note, licence=None):
        purl = f"pkg:maven/{group}/{name}" + (f"@{version}" if version else "")
        component = {"type": "library", "bom-ref": purl, "group": group, "name": name, "purl": purl,
                     "scope": scope, "licenses": licences(licence or ANDROID_LICENCES.get(f"{group}:{name}", "Apache-2.0")),
                     "properties": [prop("ecosystem", "android"), prop("feature", "Android viewer (android/)"),
                                    prop("use", note)]}
        if version:
            component["version"] = version
        out.append(component)

    plugins = {"com.android.application": ("com.android.tools.build", "gradle"),
               "org.jetbrains.kotlin.plugin.compose": ("org.jetbrains.kotlin", "compose-compiler-gradle-plugin")}
    for plugin, version in re.findall(r'id\("([^"]+)"\) version "([^"]+)"', root):
        group, name = plugins.get(plugin, (plugin, plugin))
        add(group, name, version, "excluded", "build plugin " + plugin)
    bom = re.search(r'platform\("androidx\.compose:compose-bom:([^"]+)"\)', build)
    for config, coordinate in re.findall(r'^\s*(implementation|debugImplementation|testImplementation)\("([^"]+)"\)',
                                         build, re.M):
        group, name, *rest = coordinate.split(":")
        version = rest[0] if rest else None
        scope = {"implementation": "required", "debugImplementation": "excluded", "testImplementation": "excluded"}[config]
        note = {"implementation": "in the app", "debugImplementation": "debug builds only",
                "testImplementation": "unit tests only"}[config]
        if not version and bom:
            note += f"; version chosen by androidx.compose:compose-bom:{bom.group(1)}"
        add(group, name, version, scope, note)
    if bom:
        add("androidx.compose", "compose-bom", bom.group(1), "required", "version alignment (platform)")
    wrapper = folder / "gradle" / "wrapper"
    gradle = re.search(r"gradle-([\d.]+)-bin\.zip", (wrapper / "gradle-wrapper.properties").read_text(encoding="utf-8"))
    if gradle:
        purl = f"pkg:generic/gradle/gradle-wrapper@{gradle.group(1)}"
        out.append({"type": "application", "bom-ref": purl, "name": "gradle-wrapper", "version": gradle.group(1),
                    "purl": purl, "scope": "excluded", "licenses": licences("Apache-2.0"),
                    "hashes": [{"alg": "SHA-256", "content": hashlib.sha256((wrapper / "gradle-wrapper.jar").read_bytes())
                                .hexdigest()}],
                    "properties": [prop("ecosystem", "android"), prop("path", "android/gradle/wrapper/gradle-wrapper.jar"),
                                   prop("use", f"downloads Gradle {gradle.group(1)} to build the Android viewer")]})
    return out


def data_components():
    out = []
    for path, (name, version, purl, licence) in DATA_FILES.items():
        data = (ROOT / path).read_bytes().replace(b"\r\n", b"\n")  # as committed (LF), whatever core.autocrlf did
        out.append({"type": "data", "bom-ref": purl, "name": name, "version": version, "purl": purl,
                    "licenses": licences(licence or "LicenseRef-OASIS-IPR"),
                    "hashes": [{"alg": "SHA-256", "content": hashlib.sha256(data).hexdigest()}],
                    "properties": [prop("path", path), prop("use", "output validation only")]})
    return out


def build():
    policy = json.loads(POLICY.read_text(encoding="utf-8"))
    package = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))
    version = package["version"]
    commit = git("rev-parse", "HEAD")
    epoch = os.environ.get("SOURCE_DATE_EPOCH") or git("log", "-1", "--format=%ct") or str(int(time.time()))
    stamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(int(epoch)))
    root_ref = f"pkg:github/dundaryusuf566-maker/archguard-ai@{version}"
    python = python_components(policy)
    npm, graph, npm_roots = npm_components()
    components = (python + npm + go_and_java_components() + dockerfile_components() + windows_components()
                  + android_components() + data_components())
    root = {"type": "application", "bom-ref": root_ref, "name": "archguard-ai", "version": version, "purl": root_ref,
            "description": "Architecture and contract guard for Go, TypeScript, Python, Java, C# and Rust services",
            "licenses": licences(package.get("license", "Apache-2.0")),
            "externalReferences": [{"type": "vcs", "url": "https://github.com/dundaryusuf566-maker/archguard-ai"}],
            "properties": [prop("commit", commit or "unknown")]}
    direct = sorted({c["bom-ref"] for c in python} | {r for refs in npm_roots.values() for r in refs}
                    | {c["bom-ref"] for c in components if not c["bom-ref"].startswith(("pkg:npm/", "pkg:pypi/"))})
    dependencies = [{"ref": root_ref, "dependsOn": direct}]
    dependencies += [{"ref": ref, "dependsOn": sorted(deps)} for ref, deps in sorted(graph.items())]
    known = {c["bom-ref"] for c in components}
    dependencies += [{"ref": ref, "dependsOn": []} for ref in sorted(known - {d["ref"] for d in dependencies})]
    bom = {"bomFormat": "CycloneDX", "specVersion": "1.6", "version": 1,
           "metadata": {"timestamp": stamp,
                        "tools": {"components": [{"type": "application", "name": "archguard-sbom", "version": version,
                                                  "description": "tools/sbom.py"}]},
                        "component": root,
                        "properties": [prop("generatedFrom", "requirements-*.txt, package-lock.json (3), go-producer/main.go, "
                                                             "java-analyzer/ServiceScanner.java, Dockerfile, "
                                                             "tools/windows_compilers.py, android/ (Gradle files), "
                                                             "tools/schemas"),
                                       prop("notCovered", "the Debian packages inside the Docker base images "
                                                          "(scan the built image for those); the transitive Android "
                                                          "libraries Gradle resolves (no Gradle lockfile yet)")]},
           "components": components, "dependencies": dependencies}
    digest = hashlib.sha256(json.dumps(bom, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
    bom["serialNumber"] = "urn:uuid:" + str(uuid.uuid5(uuid.NAMESPACE_URL, "archguard-sbom:" + digest))
    return bom, policy


def check_licences(bom, policy):
    """Returns (problems, reviewed): a licence passes if it is allowed (every part of an AND, any part of an OR),
    or if a 'reviewed' entry with the same licence matches the component's purl."""
    allowed = set(policy["allowed"])
    problems, reviewed = [], []

    def ok(expression):
        expression = expression.strip().strip("()")
        if " OR " in expression:
            return any(ok(part) for part in expression.split(" OR "))
        if " AND " in expression:
            return all(ok(part) for part in expression.split(" AND "))
        return expression in allowed

    for comp in bom["components"]:
        if comp["type"] == "platform":
            continue  # the user's own runtime (JDK), not distributed
        ref = comp.get("purl") or comp["bom-ref"]
        text = licence_text(comp)
        if text and ok(text):
            continue
        entry = next((r for r in policy["reviewed"] if ref.startswith(r["match"])), None)
        if entry and entry["license"] == text:
            reviewed.append(dict(component=ref, license=text, reason=entry["reason"]))
        elif entry and text and text.startswith("SEE LICENSE"):
            reviewed.append(dict(component=ref, license=text, reason=entry["reason"]))
        else:
            problems.append(tr("{0}: lisans {1} izinli değil ve incelenmiş olarak kayıtlı değil", ref, text or tr("yok")))
    for key in sorted(set(policy["python"]) - {f"{c['name']}=={c['version']}" for c in bom["components"]
                                                if c.get("purl", "").startswith("pkg:pypi/")}):
        problems.append(tr("tools/license-policy.json kullanılmayan Python kaydı içeriyor: {0}", key))
    return problems, reviewed


def validate(bom):
    """Validate against the official CycloneDX 1.6 schema. Raises ImportError without jsonschema."""
    sys.path.insert(0, str(ROOT / ".ci-bin" / "sarif"))
    try:
        import jsonschema
        from referencing import Registry, Resource
    finally:
        sys.path.pop(0)
    from referencing.jsonschema import DRAFT7
    resources = []
    for path in SCHEMAS.glob("*.json"):
        schema = json.loads(path.read_text(encoding="utf-8"))
        resources.append((schema["$id"], Resource.from_contents(schema, default_specification=DRAFT7)))
    registry = Registry().with_resources(resources)
    main_schema = json.loads((SCHEMAS / "bom-1.6.schema.json").read_text(encoding="utf-8"))
    validator = jsonschema.Draft7Validator(main_schema, registry=registry)
    return sorted(f"{'/'.join(map(str, e.absolute_path)) or tr('(kök)')}: {e.message}" for e in validator.iter_errors(bom))


def summary(bom):
    counts = {}
    for comp in bom["components"]:
        eco = next((p["value"] for p in comp.get("properties", []) if p["name"] == "archguard:ecosystem"), comp["type"])
        counts[eco] = counts.get(eco, 0) + 1
    return counts


def main(argv=None):
    parser = argparse.ArgumentParser(description=tr("CycloneDX 1.6 yazılım malzeme listesi (SBOM) ve lisans denetimi"))
    parser.add_argument("--out", type=Path, help=tr("SBOM dosyası (varsayılan: lab-local/sbom/archguard-ai-<sürüm>.cdx.json)"))
    parser.add_argument("--check", action="store_true",
                        help=tr("Şema hatasında, doğrulayıcı yoksa veya izin verilmeyen lisansta başarısız ol"))
    args = parser.parse_args(argv)
    bom, policy = build()
    version = bom["metadata"]["component"]["version"]
    out = args.out or ROOT / "lab-local" / "sbom" / f"archguard-ai-{version}.cdx.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(bom, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    problems, reviewed = check_licences(bom, policy)
    try:
        errors = validate(bom)
        schema = tr("şema geçerli (CycloneDX 1.6)") if not errors else tr("{0} şema hatası", len(errors))
    except ImportError:
        errors, schema = None, tr("şema denetlenmedi: python tools/project.py sarif ile doğrulayıcıyı kurun")
    counts = summary(bom)
    print(tr("SBOM · {0} bileşen · {1}", len(bom["components"]), ", ".join(f"{k} {v}" for k, v in sorted(counts.items()))))
    print(tr("  Dosya: {0}", out))
    print(tr("  Şema: {0}", schema))
    for error in (errors or [])[:20]:
        print("  ✗ " + error)
    print(tr("  Lisans: {0} izinli, {1} incelenmiş, {2} sorun", len(bom["components"]) - len(reviewed) - len(problems),
             len(reviewed), len(problems)))
    for row in reviewed:
        print(tr("  ~ {0} · {1}", row["component"], row["license"]))
    for problem in problems:
        print("  ✗ " + problem)
    failed = bool(problems) or bool(errors) or (args.check and errors is None)
    print(tr("Sonuç · ") + (tr("SBOM hazır") if not failed else tr("SBOM denetimi başarısız")))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
