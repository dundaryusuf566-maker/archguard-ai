"""The single ``archguard`` command (15.0.2).

    archguard init [KLASÖR]                            depoyu tarar, archguard.json ve taslak politika yazar
    archguard scan [KLASÖR] [--base DAL]               archguard.json'daki her denetimi çalıştırır
    archguard check PUBLISHED PROPOSED [seçenekler]   sözleşme ve mimari denetimi (archguard.py)
    archguard pr --base ... --head ...                 PR denetimi
    archguard secure CUSTOMER ORG ACTION               şifreli kasa
    archguard sarif | pr-comment | policy | identity | review | pilot | quota | queue | retention | adr | rovo
    archguard doctor | demo | setup | test             proje araçları (tools/project.py)
    archguard version

Installed with ``pip install -e .`` (or ``pipx install --editable .``) from a checkout, or used
inside the Docker image. Every subcommand runs the existing script with the same arguments, so
the documented ``python x.py ...`` commands keep working unchanged.
"""
import runpy
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
COMMANDS = {
    "init": ("discover.py", ["init"]), "scan": ("discover.py", ["scan"]),
    "check": ("archguard.py", []), "pr": ("archguard.py", ["pr"]), "secure": ("archguard.py", ["secure"]),
    "sarif": ("sarif.py", []), "pr-comment": ("pr_review.py", []), "policy": ("policy.py", []),
    "identity": ("identity.py", []), "review": ("review.py", []), "pilot": ("pilot.py", []),
    "quota": ("quota.py", []), "queue": ("ops_queue.py", []), "retention": ("retention.py", []),
    "adr": ("adr.py", []), "rovo": ("rovo_adr.py", []), "catalog": ("catalog.py", []),
    "doctor": ("tools/project.py", ["doctor"]), "demo": ("tools/project.py", ["demo"]),
    "setup": ("tools/project.py", ["setup"]), "test": ("tools/project.py", ["check"]),
    "release": ("tools/release.py", []),
}


def version():
    import json
    return json.loads((ROOT / "package.json").read_text(encoding="utf-8"))["version"]


def usage():
    from i18n import t
    lines = [f"ArchGuard AI {version()}", "", t("cli.usage"), ""]
    lines += [f"  {name:<11} {t(f'cli.desc.{name}')}".rstrip()
              for name, (script, prefix) in COMMANDS.items()]
    lines += ["  version", "", t("cli.more")]
    return "\n".join(lines)


def main(argv=None):
    from i18n import safe_console
    safe_console()
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] in ("-h", "--help", "help"):
        print(usage())
        return 0 if args else 2
    if args[0] in ("version", "--version"):
        print(version())
        return 0
    if args[0] not in COMMANDS:
        from i18n import t
        print(t("cli.unknown", name=args[0]) + "\n\n" + usage(), file=sys.stderr)
        return 2
    script, prefix = COMMANDS[args[0]]
    path = ROOT / script
    saved_argv, saved_path = sys.argv, list(sys.path)
    sys.argv = [str(path), *prefix, *args[1:]]
    sys.path[:0] = [str(path.parent), str(ROOT)]
    try:
        runpy.run_path(str(path), run_name="__main__")
    except SystemExit as stop:
        code = stop.code
        return code if isinstance(code, int) else (0 if code is None else 1)
    finally:
        sys.argv, sys.path[:] = saved_argv, saved_path
    return 0


if __name__ == "__main__":
    sys.exit(main())
