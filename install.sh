#!/bin/sh
# ArchGuard AI · one-step installation for macOS and Linux.
#   ./install.sh                 full profile (six languages, API, encrypted vault)
#   ./install.sh --profile core  Go, TypeScript, Python, Java and contracts only
#   ./install.sh --check         check the prerequisites, install nothing
# Everything is installed inside this folder; nothing is installed system-wide and no administrator
# rights are needed. The work is done by tools/install.py; this script only finds Python 3.10+.
set -e
cd "$(dirname "$0")"
for candidate in python3.13 python3.12 python3.11 python3.10 python3 python; do
  if command -v "$candidate" >/dev/null 2>&1 &&
     "$candidate" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' 2>/dev/null; then
    exec "$candidate" tools/install.py "$@"
  fi
done
echo "Python 3.10 or newer is required (Python 3.10 veya daha yenisi gerekli)." >&2
case "$(uname -s)" in
  Darwin) echo "  brew install python@3.13" >&2 ;;
  *) if [ -f /etc/debian_version ]; then echo "  sudo apt install python3 python3-venv" >&2;
     elif command -v dnf >/dev/null 2>&1; then echo "  sudo dnf install python3" >&2;
     else echo "  https://www.python.org/downloads/" >&2; fi ;;
esac
exit 1
