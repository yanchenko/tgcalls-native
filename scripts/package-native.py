#!/usr/bin/env python3
"""Create an internal, deterministic candidate archive. NOT a distribution approval."""
import gzip
import hashlib
import io
import json
import os
import pathlib
import platform
import re
import subprocess
import sys
import tarfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
LIB = "libtgcalls_native_shim.so"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def command(*args):
    return subprocess.check_output(args, text=True, env={**os.environ, "LC_ALL": "C"})


def pack(files, destination):
    with destination.open("xb") as raw:
        with gzip.GzipFile(fileobj=raw, mode="wb", filename="", mtime=0, compresslevel=9) as gz:
            with tarfile.open(fileobj=gz, mode="w|", format=tarfile.USTAR_FORMAT) as archive:
                for name, data in sorted(files.items()):
                    info = tarfile.TarInfo(name)
                    info.size = len(data)
                    info.mode = 0o644
                    info.mtime = 0
                    info.uid = info.gid = 0
                    archive.addfile(info, io.BytesIO(data))


def main(library, destination):
    library, destination = pathlib.Path(library), pathlib.Path(destination)
    header = command("readelf", "-h", str(library))
    host = platform.machine()
    machine = {"aarch64": "AArch64", "x86_64": "Advanced Micro Devices X86-64"}.get(host)
    if (sys.platform != "linux" or machine is None
            or not re.search(r"^\s*Machine:\s+" + re.escape(machine) + r"\s*$", header, re.MULTILINE)
            or not re.search(r"Class:\s+ELF64\b", header)
            or not re.search(r"Type:\s+DYN\b", header)):
        raise SystemExit("not a native Linux 64-bit shared object for " + host)
    if command("git", "-C", str(ROOT), "status", "--porcelain", "--untracked-files=no").strip():
        raise SystemExit("refuse candidate package from modified tracked source")
    abi_header = (ROOT / "crates/tgcalls-native-sys/include/tgcalls_native.h").read_bytes()
    match = re.search(rb"#define TGN_ABI_VERSION (\d+)\b", abi_header)
    assert match
    data = library.read_bytes()
    dynamic = command("readelf", "-dW", str(library))
    needs = sorted(re.findall(r"\(NEEDED\).*?\[(.*?)\]", dynamic))
    versions = sorted(set(re.findall(r"Name: ((?:GLIBC|GLIBCXX|CXXABI)_[\w.]+)", command("readelf", "-VW", str(library)))))
    commit = command("git", "-C", str(ROOT), "rev-parse", "HEAD").strip()
    files = {
        LIB: data,
        "tgcalls_native.h": abi_header,
        "LICENSE": (ROOT / "LICENSE").read_bytes(),
        "COPYING.GPL-3": (ROOT / "COPYING.GPL-3").read_bytes(),
        "LICENSING.md": (ROOT / "docs/LICENSING.md").read_bytes(),
        "PROVENANCE.md": (ROOT / "docs/PROVENANCE.md").read_bytes(),
        "upstream-lock.json": (ROOT / "upstream-lock.json").read_bytes(),
        "harness-lock.json": (ROOT / "harness-lock.json").read_bytes(),
    }
    if host == "x86_64":
        files["linux-x86-harness.patch"] = (ROOT / "native/linux-x86-harness.patch").read_bytes()
        for name in ("LICENSE-BSD2.md", "PATENTS.md"):
            path = "licenses/svt-av1/" + name
            files[path] = (ROOT / "native" / path).read_bytes()
    metadata = {
        "format": 1, "status": "internal-validation-only-not-distribution-approved",
        "source_commit": commit, "target": host + "-unknown-linux-gnu",
        "abi_version": int(match[1]), "library_bytes": len(data),
        "elf_needed": needs, "elf_versions": versions,
        "files_sha256": {name: digest(content) for name, content in sorted(files.items())},
    }
    files["manifest.json"] = (json.dumps(metadata, sort_keys=True, indent=2) + "\n").encode()
    pack(files, destination)
    print(json.dumps(metadata, sort_keys=True))
    print("archive", destination.name, destination.stat().st_size, digest(destination.read_bytes()))


if __name__ == "__main__":
    main(*sys.argv[1:])
