#!/usr/bin/env python3
"""Collect internal source/link/notice evidence. No upload or license approval."""
import hashlib
import json
import pathlib
import re
import shutil
import subprocess
import sys
import tarfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
PARENT_PATHS = [
    ".bazelrc", ".gitmodules", "BUILD", "BUILD.bazel", "MODULE.bazel",
    "MODULE.bazel.lock", "WORKSPACE", "WORKSPACE.bazel", "LICENSE",
    "build-system", "submodules/TgVoipWebrtc", "submodules/ffmpeg",
    *("third-party/" + x for x in
      ("webrtc", "boringssl", "openh264", "wamr", "libyuv", "rnnoise",
       "dav1d", "libvpx", "opus", "svt-av1")),
]
SUBMODULES = [
    "build-system/bazel-rules/rules_apple", "build-system/bazel-rules/rules_swift",
    "build-system/bazel-rules/apple_support", "build-system/bazel-rules/rules_xcodeproj",
    "third-party/libvpx/libvpx", "third-party/webrtc/webrtc", "third-party/dav1d/dav1d",
    "submodules/TgVoipWebrtc/tgcalls",
]


def git(directory, *args):
    return subprocess.check_output(["git", "-C", str(directory), *args])


def hash_file(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def head(path):
    return git(path, "rev-parse", "HEAD").decode().strip()


def notice_path(path):
    # Keep full sources; this index is a discovery aid, not notice closure.
    name = pathlib.PurePosixPath(path).name.lower()
    return bool(re.match(r"^(license|licence|copying|copyright|notice|patents?|authors|credits)([._-]|$)", name))


def archive(directory, dest, paths=None):
    args = ["git", "-C", str(directory), "archive", "--format=tar.gz", "HEAD"]
    if paths:
        args += ["--", *paths]
    with dest.open("xb") as output:
        subprocess.run(args, stdout=output, check=True)


def list_paths(directory, paths=None):
    args = ["ls-tree", "-r", "-z", "HEAD"]
    if paths:
        args += ["--", *paths]
    return git(directory, *args).decode().split("\0")


def notice_index(directory, label, paths=None):
    results = []
    for line in list_paths(directory, paths):
        if not line:
            continue
        meta, path = line.split("\t", 1)
        mode, kind, blob = meta.split()
        if kind == "blob" and notice_path(path):
            if not re.fullmatch(r"[0-9a-f]{40}", blob):
                raise ValueError("invalid notice blob")
            results.append({"source": label, "path": path, "git_blob": blob})
    return sorted(results, key=lambda x: x["path"])


def ffmpeg_config_paths(harness):
    # Pinned build-ffmpeg-bazel.sh blob 5015e74: configure in scratch,
    # installation prefix/marker in thin. Linux ARM64 is the only CI target.
    build = pathlib.Path(harness) / "bazel-bin/submodules/ffmpeg/build"
    scratch = build / "scratch/linux_arm64"
    result = {name: scratch / name for name in
              ("config.h", "config_components.h", "ffbuild/config.mak")}
    result["configured_marker"] = build / "thin/linux_arm64/configured_marker"
    for name, path in result.items():
        if not path.is_file():
            raise ValueError(f"missing generated FFmpeg {name}: {path.relative_to(build)}")
    return result


def main(harness, destination):
    harness, dest = pathlib.Path(harness).resolve(), pathlib.Path(destination)
    dest.mkdir()
    lock = json.loads((ROOT / "harness-lock.json").read_text())
    upstream = json.loads((ROOT / "upstream-lock.json").read_text())
    assert head(harness) == lock["commit"]
    selected = []
    for path in PARENT_PATHS:
        if git(harness, "ls-tree", "HEAD", "--", path):
            selected.append(path)
    # Every used vendor directory must be present; optional root files may differ.
    assert all(x in selected for x in PARENT_PATHS if "/" in x)
    archive(harness, dest / "harness-selected-source.tar.gz", selected)
    notices = notice_index(harness, "harness", selected)
    sources = [{"source": "harness", "commit": head(harness), "paths": selected,
                "archive": "harness-selected-source.tar.gz"}]
    for path in SUBMODULES:
        source = harness / path
        entry = git(harness, "ls-tree", "HEAD", "--", path).decode()
        match = re.fullmatch(r"160000 commit ([0-9a-f]{40})\t" + re.escape(path) + r"\n", entry)
        assert match, path
        expected = upstream["tgcalls"]["commit"] if path.endswith("/tgcalls") else match[1]
        assert head(source) == expected, path
        filename = path.replace("/", "__") + ".tar.gz"
        archive(source, dest / filename)
        notices.extend(notice_index(source, path))
        sources.append({"source": path, "commit": expected, "archive": filename})
    archive(ROOT, dest / "wrapper-source.tar.gz")
    notices.extend(notice_index(ROOT, "wrapper"))
    sources.append({"source": "wrapper", "commit": head(ROOT), "archive": "wrapper-source.tar.gz"})
    # Preserve actual modified build file as well as a clean git diff.
    (dest / "harness-build.patch").write_bytes(
        git(harness, "diff", "HEAD", "--", "submodules/TgVoipWebrtc/BUILD"))
    for name in ("MODULE.bazel.lock",):
        source = harness / name
        if source.is_file():
            shutil.copyfile(source, dest / ("resolved-" + name))
    for name in ("BUILD", "MODULE.bazel", "WORKSPACE"):
        source = harness / "build-input/configuration-repository" / name
        shutil.copyfile(source, dest / ("configuration-" + name))
    linkmap = harness / "local_tgcalls_native/native-shim.linkmap"
    assert linkmap.is_file() and linkmap.stat().st_size > 0
    shutil.copyfile(linkmap, dest / "native-shim.linkmap")
    # Pinned build script pushes into SCRATCH/$RAW_ARCH to configure;
    # THIN/$RAW_ARCH is only the install prefix and marker location.
    cfg = ffmpeg_config_paths(harness)
    conf = cfg["config.h"]
    for name, source in cfg.items():
        shutil.copyfile(source, dest / ("ffmpeg-" + name.replace("/", "-")))
    actual = [line for line in conf.read_text().splitlines()
              if re.fullmatch(r"#define CONFIG_(GPL|NONFREE|VERSION3) [01]", line)]
    assert len(actual) == 3, "missing actual FFmpeg license configuration macros"
    for line in actual:
        print("Actual FFmpeg", line)
    # Report archive-member references for independent review without
    # printing full symbol tables or arbitrary build commands.
    members = sorted(set(re.findall(
        r"[A-Za-z0-9_./@+~:\-]+\.a\([A-Za-z0-9_./@+~:\-]+\)",
        linkmap.read_text(errors="replace"))))
    assert members, "missing archive member references in link map"
    print("Linked archive-member references:", len(members))
    for member in members:
        print("MAP", member)
    # Opus is tracked as a source tarball, not individual Git blobs.
    opus = harness / "third-party/opus/opus-1.6.1.tar.gz"
    with tarfile.open(opus, "r:gz") as t:
        for member in t:
            if member.isfile() and notice_path(member.name):
                f = t.extractfile(member)
                assert f is not None
                notices.append({"source": "opus-1.6.1.tar.gz", "path": member.name,
                                "sha256": hashlib.file_digest(f, "sha256").hexdigest()})
    (dest / "notice-index.json").write_text(json.dumps(notices, sort_keys=True, indent=2) + "\n")
    (dest / "source-index.json").write_text(json.dumps(sources, sort_keys=True, indent=2) + "\n")
    # Artifact digests only; source bundle is internal and explicitly incomplete
    # until a reviewer reconciles link map, external modules and all notices.
    files = sorted(dest.iterdir())
    inventory = {f.name: {"bytes": f.stat().st_size, "sha256": hash_file(f)} for f in files}
    (dest / "evidence-manifest.json").write_text(json.dumps(inventory, sort_keys=True, indent=2) + "\n")
    print("Internal license evidence", json.dumps(inventory, sort_keys=True))
    print("Notice path candidates:", len(notices), "source archives:", len(sources))
    for n in notices:
        print("NOTICE", n["source"], n["path"], n.get("git_blob") or n["sha256"])
    print("Distribution review required; no upload.")


if __name__ == "__main__":
    main(*sys.argv[1:])
