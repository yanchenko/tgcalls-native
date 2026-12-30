#!/usr/bin/env python3
"""Internal immutable candidate archive; cross-run distribution is disabled."""
import argparse
import hashlib
import gzip
import importlib.util
import json
import os
import pathlib
import re
import subprocess
import tarfile
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("package_native", ROOT / "scripts/package-native.py")
package = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(package)

REPOSITORY = "yanchenko/tgcalls-native"
TARGET = "aarch64-unknown-linux-gnu"
ABI = 3
STATUS = "internal-validation-only-not-distribution-approved"
WORKFLOW = ".github/workflows/native-candidate.yml"
PAYLOAD = {
    "libtgcalls_native_shim.so", "tgcalls_native.h", "LICENSE", "COPYING.GPL-3",
    "LICENSING.md", "PROVENANCE.md", "upstream-lock.json", "harness-lock.json",
}
MEMBERS = PAYLOAD | {"manifest.json"}
MAX_COMPRESSED = 128 * 1024 * 1024
MAX_LIBRARY = 128 * 1024 * 1024
MAX_METADATA = 1024 * 1024
MAX_TOTAL = MAX_LIBRARY + len(MEMBERS) * MAX_METADATA
# Deliberately not configurable by a workflow input, env var or self-authored
# manifest. A later, independently reviewed compliance change must replace this
# gate and establish trusted producer/artifact provenance before cross-run reuse.
CROSS_RUN_DISTRIBUTION_APPROVED = False


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha_file(path):
    require(path.is_file() and not path.is_symlink(), "nonregular artifact")
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def git_head():
    return package.command("git", "-C", str(ROOT), "rev-parse", "HEAD").strip()


def producer_context(env):
    commit = env.get("GITHUB_SHA", "")
    run_id = env.get("GITHUB_RUN_ID", "")
    attempt = env.get("GITHUB_RUN_ATTEMPT", "")
    workflow_ref = env.get("GITHUB_WORKFLOW_REF", "")
    require(env.get("GITHUB_REPOSITORY") == REPOSITORY, "unexpected producer repository")
    require(re.fullmatch(r"[0-9a-f]{40}", commit) is not None, "invalid producer commit")
    require(commit == git_head(), "producer checkout mismatch")
    require(re.fullmatch(r"[1-9][0-9]*", run_id) is not None, "invalid producer run")
    require(re.fullmatch(r"[1-9][0-9]*", attempt) is not None, "invalid producer attempt")
    require(workflow_ref.startswith(f"{REPOSITORY}/{WORKFLOW}@refs/heads/"),
            "unexpected producer workflow")
    return {"repository": REPOSITORY, "commit": commit, "run_id": run_id,
            "run_attempt": attempt, "workflow": WORKFLOW}


def verify_binary(library):
    require(os.uname().sysname == "Linux" and os.uname().machine == "aarch64",
            "artifact verification requires Linux ARM64")
    dynamic = package.command("readelf", "-dW", str(library))
    require("(RPATH)" not in dynamic and "(RUNPATH)" not in dynamic,
            "unexpected runtime search path")
    header = package.command("readelf", "-h", str(library))
    require(re.search(r"Class:\s+ELF64\b", header)
            and re.search(r"Machine:\s+AArch64", header) and re.search(r"Type:\s+DYN\b", header),
            "incorrect native shared object")
    subprocess.run(["python3", str(ROOT / "scripts/check-exports.py"), str(library)], check=True)
    return package.elf_dependencies(library)


def produce(library, archive):
    producer = producer_context(os.environ)
    require(library.is_file() and not library.is_symlink()
            and 0 < library.stat().st_size <= MAX_LIBRARY, "native library size limit")
    actual_elf = verify_binary(library)
    files, manifest = package.build_payload(library)
    require(set(files) == PAYLOAD and manifest["source_commit"] == producer["commit"],
            "unexpected producer payload")
    require(manifest["abi_version"] == ABI and manifest["target"] == TARGET,
            "unexpected native ABI/target")
    require(actual_elf == (manifest["elf_needed"], manifest["elf_versions"]),
            "producer ELF metadata mismatch")
    manifest.update(format=2, producer=producer, distribution_approved=False)
    manifest["toolchain"] = {
        "rust": package.command("rustc", "+1.96.0", "--version").strip(),
        "compiler": package.command("clang-18", "--version").strip(),
        "builder_os": package.command("lsb_release", "-ds").strip(),
    }
    require(manifest["toolchain"]["rust"].startswith("rustc 1.96.0 "),
            "unexpected Rust toolchain")
    files["manifest.json"] = (json.dumps(manifest, sort_keys=True, indent=2) + "\n").encode()
    package.pack(files, archive)
    result = {"sha256": sha_file(archive), "bytes": archive.stat().st_size,
              "producer": producer, "distribution_approved": False}
    print(json.dumps(result, sort_keys=True))


def unpack(archive, directory):
    # The producer uses USTAR. Decode each physical header ourselves through
    # TarInfo.frombuf, never tarfile's implicit PAX/GNU extension parser. This
    # rejects extension metadata before decompression of any extension body.
    seen, total = set(), 0
    block = 512
    with gzip.open(archive, "rb") as raw:
        while True:
            header = raw.read(block)
            require(len(header) == block, "truncated archive header")
            if header == bytes(block):
                require(raw.read(block) == bytes(block), "missing archive terminator")
                # Own USTAR packer pads to a 10 KiB record. Bound the physical
                # trailing stream, including any concatenated gzip members.
                padding = raw.read(10 * 1024 + 1)
                require(len(padding) <= 10 * 1024 and not any(padding),
                        "invalid archive trailing padding")
                break
            require(header[257:263] == b"ustar\0", "unsupported archive format")
            info = tarfile.TarInfo.frombuf(header, "utf-8", "strict")
            name = info.name
            require(name in MEMBERS and name not in seen and info.type == tarfile.REGTYPE,
                    "unsafe or unexpected archive member")
            limit = MAX_LIBRARY if name == package.LIB else MAX_METADATA
            require(0 <= info.size <= limit, "archive member exceeds bound")
            total += info.size
            require(total <= MAX_TOTAL, "archive expansion exceeds bound")
            seen.add(name)
            with (directory / name).open("xb") as dst:
                remaining = info.size
                while remaining:
                    piece = raw.read(min(remaining, 1024 * 1024))
                    require(piece, "truncated archive member")
                    dst.write(piece)
                    remaining -= len(piece)
            pad = (-info.size) % block
            padding = raw.read(pad)
            require(len(padding) == pad and not any(padding), "invalid member padding")
    require(seen == MEMBERS, "incomplete archive inventory")


def verify(archive, destination, expected_sha, expected_commit, expected_run, expected_attempt,
           purpose):
    if purpose == "cross-run":
        require(CROSS_RUN_DISTRIBUTION_APPROVED, "cross-run reuse blocked by distribution gate")
    else:
        require(purpose == "internal", "unknown verification purpose")
        current = producer_context(os.environ)
        require((expected_commit, expected_run, expected_attempt)
                == (current["commit"], current["run_id"], current["run_attempt"]),
                "internal validation only permits exact same producer run")
    require(re.fullmatch(r"[0-9a-f]{64}", expected_sha) is not None, "invalid trusted digest")
    require(0 < archive.stat().st_size <= MAX_COMPRESSED and sha_file(archive) == expected_sha,
            "archive digest/size mismatch")
    require(not destination.exists() and not destination.is_symlink(), "destination must be absent")
    # Extract only bounded, flat, regular files into a private fresh sibling.
    # No partial artifact is ever handed to a consumer.
    with tempfile.TemporaryDirectory(prefix=".tgcalls-verify-", dir=destination.parent) as tmp:
        directory = pathlib.Path(tmp) / "verified"
        directory.mkdir(mode=0o700)
        unpack(archive, directory)
        manifest = json.loads((directory / "manifest.json").read_text())
        expected_producer = {"repository": REPOSITORY, "commit": expected_commit,
                             "run_id": expected_run, "run_attempt": expected_attempt,
                             "workflow": WORKFLOW}
        require(manifest.get("format") == 2 and manifest.get("status") == STATUS
                and manifest.get("distribution_approved") is False,
                "invalid candidate distribution state")
        require(manifest.get("producer") == expected_producer
                and manifest.get("source_commit") == expected_commit
                and manifest.get("target") == TARGET and manifest.get("abi_version") == ABI,
                "candidate identity mismatch")
        hashes = manifest.get("files_sha256")
        require(isinstance(hashes, dict) and set(hashes) == PAYLOAD,
                "incomplete archive checksum inventory")
        require(all(sha_file(directory / name) == value for name, value in hashes.items()),
                "candidate member digest mismatch")
        for name in ("upstream-lock.json", "harness-lock.json"):
            require(sha_file(directory / name) == sha_file(ROOT / name), "upstream pin mismatch")
        header = ROOT / "crates/tgcalls-native-sys/include/tgcalls_native.h"
        require(sha_file(directory / "tgcalls_native.h") == sha_file(header), "ABI header mismatch")
        library = directory / package.LIB
        require(library.stat().st_size == manifest.get("library_bytes"), "native library size mismatch")
        require(verify_binary(library) == (manifest.get("elf_needed"), manifest.get("elf_versions")),
                "candidate ELF dependency/version mismatch")
        toolchain = manifest.get("toolchain")
        require(isinstance(toolchain, dict) and set(toolchain) == {"rust", "compiler", "builder_os"}
                and all(isinstance(value, str) and 0 < len(value) <= 4096 for value in toolchain.values())
                and toolchain["rust"].startswith("rustc 1.96.0 "),
                "candidate producer toolchain mismatch")
        # Only the verified isolated directory becomes the result. Caller
        # owns destination parent; never overwrite an existing path.
        require(not destination.exists() and not destination.is_symlink(), "destination appeared")
        directory.rename(destination)
    print(f"Verified internal ABI{ABI} candidate: {expected_sha}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("produce")
    p.add_argument("library", type=pathlib.Path)
    p.add_argument("archive", type=pathlib.Path)
    v = sub.add_parser("verify")
    v.add_argument("archive", type=pathlib.Path)
    v.add_argument("destination", type=pathlib.Path)
    v.add_argument("--expected-sha256", required=True)
    v.add_argument("--expected-commit", required=True)
    v.add_argument("--expected-run-id", required=True)
    v.add_argument("--expected-run-attempt", required=True)
    v.add_argument("--purpose", choices=("internal", "cross-run"), required=True)
    args = parser.parse_args()
    try:
        if args.command == "produce":
            produce(args.library, args.archive)
        else:
            verify(args.archive, args.destination, args.expected_sha256, args.expected_commit,
                   args.expected_run_id, args.expected_run_attempt, args.purpose)
    except (ValueError, OSError, tarfile.TarError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"Native artifact refused: {exc}\n")


if __name__ == "__main__":
    main()
