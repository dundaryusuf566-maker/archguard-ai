"""Service catalog check (stage 12.3.1).

    python catalog.py check [examples/services.json] [--team-ids lab-local/team-ids.json]

Every service should have a unique id, a repository, an owning team (or ``"team": null`` while it
has none) and a criticality. Real team identities (``teamAri``) belong in a local file, not in the
shared catalog:

    lab-local/team-ids.json   {"services": {"billing": "ari:cloud:identity::team/<uuid>"}}

Services without an owner are listed for review; they never receive an alert.
"""
from i18n import tr
import argparse
import sys
from pathlib import Path

from ownership import catalog_problems, load_catalog

ROOT = Path(__file__).resolve().parent
SHARED = ROOT / "examples" / "services.json"


def main(argv=None):
    parser = argparse.ArgumentParser(prog="catalog.py", description=__doc__.split("\n\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("check", help=tr('Kataloğu doğrula ve incelenecekler listesini göster'))
    check.add_argument("catalog", type=Path, nargs="?", default=SHARED)
    check.add_argument("--team-ids", type=Path, help=tr('Yerel ekip kimliği dosyası'))
    args = parser.parse_args(argv)
    try:
        shared = args.catalog.resolve() == SHARED.resolve() or ROOT / "examples" in args.catalog.resolve().parents
        catalog = load_catalog(args.catalog)
        problems = catalog_problems(catalog, shared=shared)
        if args.team_ids:
            catalog = load_catalog(args.catalog, args.team_ids)
    except (ValueError, OSError) as error:
        print(tr('Hata: {0}', error), file=sys.stderr)
        return 2
    owners = {entry["team"] for entry in catalog.values() if entry["team"]}
    linked = sum("teamAri" in entry for entry in catalog.values())
    print(tr('Katalog · {0} servis · {1} ekip · ekip kimliği bağlı {2} servis', len(catalog), len(owners), linked))
    for item in problems:
        mark = {"error": "✗", "review": "?", "info": "·"}[item["level"]]
        print(f"  {mark} {item['service']}: {item['problem']}")
    errors = [p for p in problems if p["level"] == "error"]
    review = [p for p in problems if p["level"] == "review"]
    print(tr('Sonuç · ') + (tr('hata var') if errors else tr('geçerli · incelenecek {0}', len(review))))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
