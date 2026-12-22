"""Bridge to the JDK compiler tree API. Only the bundled scanner is compiled."""
from i18n import tr
import atexit
import base64
import functools
import os
from pathlib import Path
import shutil
import subprocess
import tempfile


MINIMUM = 17
VENDORS = ("Eclipse Adoptium", "Java", "Microsoft", "Zulu", "Amazon Corretto", "BellSoft", "OpenJDK", "Semeru")


def search_patterns():
    """Standard JDK install locations, used when javac is not on PATH (for example in a console
    opened before the JDK was installed)."""
    if os.name == "nt":
        roots = {os.environ.get(k) for k in ("ProgramFiles", "ProgramW6432", "ProgramFiles(x86)")} - {None}
        return [str(Path(root) / vendor / "*" / "bin" / "javac.exe") for root in sorted(roots) for vendor in VENDORS]
    return ["/usr/lib/jvm/*/bin/javac", "/Library/Java/JavaVirtualMachines/*/Contents/Home/bin/javac",
            "/opt/homebrew/opt/openjdk*/bin/javac", "/usr/local/opt/openjdk*/bin/javac"]


def major(name):
    """JDK major version from a folder name: jdk-21.0.13-hotspot -> 21, jdk1.8.0_301 -> 8."""
    import re
    numbers = [int(n) for n in re.findall(r"\d+", name)]
    if not numbers:
        return 0
    return numbers[1] if numbers[0] == 1 and len(numbers) > 1 else numbers[0]


def installed():
    import glob
    found = []
    for pattern in search_patterns():
        for match in glob.glob(pattern):
            path = Path(match)
            home = path.parents[1]
            name = home.parent.name if home.name == "Home" else home.name
            if path.is_file() and major(name) >= MINIMUM:
                found.append((major(name), name, path))
    return [path for _, _, path in sorted(found, reverse=True)]


def compiler():
    path = shutil.which("javac")
    if path:
        return Path(path).resolve()
    if os.getenv("JAVA_HOME"):
        path = Path(os.environ["JAVA_HOME"]) / "bin" / ("javac.exe" if os.name == "nt" else "javac")
        if path.is_file():
            return path.resolve()
    candidates = installed()
    return candidates[0].resolve() if candidates else None


def invoke(command, cwd):
    env = {k: v for k, v in os.environ.items()
           if k.upper() in {"SYSTEMROOT", "PATH", "USERPROFILE", "HOME", "TEMP", "TMP", "LANG", "LC_ALL"}}
    try:
        run = subprocess.run(command, cwd=cwd, capture_output=True, env=env, timeout=120)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise ValueError(tr('Java AST aracı çalıştırılamadı. JDK 17+ gerekli.')) from error
    if run.returncode:
        reason = run.stderr.decode("utf8", errors="replace").strip()[:500]
        raise ValueError(tr('Java AST analizi başarısız (JDK 17+): {0}', reason))
    return run.stdout.decode("ascii")


@functools.lru_cache(maxsize=1)
def scanner():
    javac = compiler()
    if not javac:
        raise ValueError(tr("Java analizi için JDK 17+ gerekli. PATH, JAVA_HOME ve standart kurulum klasörlerinde bulunamadı. JDK'yı yeni kurduysanız yeni bir konsol açın; kurulu değilse örneğin 'winget install EclipseAdoptium.Temurin.21.JDK' ile kurun."))
    java = javac.with_name("java" + javac.suffix)
    directory = tempfile.TemporaryDirectory(prefix="archguard-jdk-")
    atexit.register(directory.cleanup)
    source = Path(__file__).resolve().parent / "java-analyzer" / "ServiceScanner.java"
    invoke([javac, "-proc:none", "-encoding", "UTF-8", "-d", directory.name, source], directory.name)
    return java, directory.name


def scan_java(root, event_id="", fields=()):
    root = Path(root)
    if root.is_symlink() or not root.is_dir():
        raise ValueError(tr('Java kaynak kökü normal bir dizin olmalı'))
    graph = {k: [] for k in ("publications", "subscriptions", "references", "hits", "endpoints", "unresolved",
                             "unparsed")}
    sources = []

    def fail(error):
        raise error

    for directory, dirs, files in os.walk(root, onerror=fail):
        dirs[:] = sorted(d for d in dirs if d not in {".git", ".gradle", "target", "build", "node_modules"}
                         and not (Path(directory) / d).is_symlink())
        for name in sorted(files):
            file = Path(directory) / name
            if file.suffix != ".java" or file.is_symlink() or not file.is_file():
                continue
            relative = file.relative_to(root)
            if len(relative.parts) < 2:
                raise ValueError(tr('{0}: Java dosyası servis alt dizininde olmalı', file))
            sources.append(base64.b64encode(str(relative).encode("utf8")))
    if not sources:
        return graph
    java, classes = scanner()
    with tempfile.TemporaryDirectory() as folder:
        files = Path(folder) / "sources"
        files.write_bytes(b"\n".join(sources))
        records = invoke([java, "-Dfile.encoding=UTF-8", "-cp", classes, "ServiceScanner",
                          root.resolve(), files], folder)
    absolute = root.resolve()
    for record in records.splitlines():
        kind, line, *encoded = record.split("\t")
        path, *values = [base64.b64decode(value, validate=True).decode("utf8") for value in encoded]
        relative = Path(path).relative_to(absolute)
        site = dict(service=relative.parts[0], file=str(root / relative), line=int(line))
        if kind == "feign":
            graph["references"].append(dict(site, kind="http", target=values[0], language="java",
                                             discovery=True))
        elif kind in ("http", "import"):
            graph["references"].append(dict(site, kind=kind, target=values[0], language="java"))
        elif kind == "route":
            graph["endpoints"].append(dict(site, method=values[0], path=values[1]))
        elif kind in ("subscribe", "publish"):
            key = "subscriptions" if kind == "subscribe" else "publications"
            graph[key].append(dict(site, topic=values[0]))
        elif kind == "unparsed":
            graph["unparsed"].append(dict(site, reason=values[0]))
        elif kind == "unresolved":
            graph["unresolved"].append(dict(site, kind="event", role=values[0], reason="dynamic-topic"))
        elif kind == "read":
            topic, field, subscription = values
            if topic == event_id and field.split(".")[0] in fields:  # nested reads: address.city (Tur 6e)
                graph["hits"].append(dict(site, topic=topic, field=field, subscriptionLine=int(subscription)))
        else:
            raise ValueError(tr('Beklenmeyen Java AST kayıt türü'))
    return graph
