"""Optional Windows x64 test toolchain. Installs into .ci-bin only."""
import hashlib
import os
from pathlib import Path
import shutil
import tarfile
from urllib.request import urlopen
import zipfile

BIN = Path(__file__).resolve().parents[1] / ".ci-bin"
TARGET = "x86_64-pc-windows-gnu"
RUST = "https://static.rust-lang.org/dist/2025-03-18/"
NUGET = "https://api.nuget.org/v3-flatcontainer/microsoft.net.compilers.toolset/4.12.0/"
COMPONENTS = {
    "rustc": "f42085c6fba3d4338010645db36626c730217ad840fe4a8725e90f6ddba5f087",
    "rust-std": "ed4b5a41a7c992bb7c8e997f7669c1d0997f25d9ca41eb113d6d9dfb11ddecae",
    "rust-mingw": "1fd0579d34ba9e8db2a832fb3a2f4ac9578facadf043b6d8a37be76c4ccb26bf",
}


def fetch(url, expected):
    path = BIN / "compiler-archives" / url.rsplit("/", 1)[1]
    path.parent.mkdir(exist_ok=True, parents=True)
    if not path.is_file():
        temp = path.with_suffix(".download")
        with urlopen(url, timeout=120) as source, temp.open("wb") as out:
            shutil.copyfileobj(source, out)
        temp.replace(path)
    if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        raise ValueError(f"Checksum mismatch: {path.name}")
    return path


def unpack(dest, name, source):
    path = (dest / name).resolve()
    if not path.is_relative_to(dest.resolve()):
        raise ValueError("Invalid archive path")
    path.parent.mkdir(exist_ok=True, parents=True)
    with path.open("wb") as out:
        shutil.copyfileobj(source, out)


def install():
    if os.name != "nt":
        raise SystemExit("Windows x64 only")
    roslyn = fetch(NUGET + "microsoft.net.compilers.toolset.4.12.0.nupkg",
                   "fe24ef31a6ffcb7c49383d2fd362763dee291ad9b9d98cc0c19ef80203b99ebc")
    with zipfile.ZipFile(roslyn) as z:
        for item in z.infolist():
            if item.filename.startswith("tasks/net472/") and not item.is_dir():
                with z.open(item) as stream:
                    unpack(BIN / "roslyn", item.filename.split("/", 2)[2], stream)
    for name, checksum in COMPONENTS.items():
        archive = fetch(f"{RUST}{name}-1.85.1-{TARGET}.tar.xz", checksum)
        with tarfile.open(archive, "r|xz") as z:
            for entry in z:
                parts = entry.name.split("/", 2)
                if entry.isfile() and len(parts) == 3 and parts[1].startswith(name):
                    with z.extractfile(entry) as stream:
                        unpack(BIN / "rust-toolchain", parts[2], stream)
        print(f"Verified and installed {name}", flush=True)


if __name__ == "__main__":
    install()
