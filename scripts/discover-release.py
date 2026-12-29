#!/usr/bin/env python3
"""Generate a deterministic candidate lock, never modify the current one."""
import argparse
import json
import pathlib
import re
import subprocess
import tempfile
import urllib.request

REPO = "https://github.com/telegramdesktop/tdesktop.git"
CALLS = "https://github.com/TelegramMessenger/tgcalls.git"
WEBRTC = "https://github.com/desktop-app/tg_owt.git"
SHA = r"[0-9a-f]{40}"
TAG = re.compile(r"v\d+\.\d+\.\d+\Z")


def git(directory, *args):
    return subprocess.check_output(
        ["git", "-C", str(directory), *args], text=True
    ).strip()


def gitlink(directory, commit, path):
    value = git(directory, "ls-tree", commit, "--", path)
    match = re.fullmatch(rf"160000 commit ({SHA})\t{re.escape(path)}", value)
    if not match:
        raise ValueError(f"missing immutable gitlink: {path}")
    return match[1]


def unique_match(text, pattern):
    values = set(re.findall(pattern, text))
    if len(values) != 1:
        raise ValueError(f"expected one immutable pin for {pattern}")
    return values.pop()


def webrtc_pin(files):
    values = {
        unique_match(files[0], rf"cd tg_owt\s+git checkout ({SHA})"),
        unique_match(files[1], rf"git remote add origin https://github\.com/desktop-app/tg_owt\.git\s+git fetch --depth=1 origin ({SHA})\s+git reset --hard FETCH_HEAD"),
        unique_match(files[2], rf"source: https://github\.com/desktop-app/tg_owt\.git\s+source-depth: 1\s+source-commit: ({SHA})"),
        unique_match(files[3], rf'WEBRTC: "({SHA})"'),
    }
    if len(values) != 1:
        raise ValueError("release build configurations disagree on WebRTC")
    return values.pop()


def discover(tag):
    if not TAG.fullmatch(tag):
        raise ValueError("expected a stable Desktop vX.Y.Z release tag")
    with tempfile.TemporaryDirectory() as tmp:
        directory = pathlib.Path(tmp)
        git(directory, "init", "-q")
        git(directory, "remote", "add", "origin", REPO)
        git(directory, "config", "remote.origin.promisor", "true")
        git(directory, "config", "remote.origin.partialclonefilter", "blob:none")
        git(directory, "fetch", "--depth=1", "--filter=blob:none", "--no-tags",
            "origin", f"refs/tags/{tag}")
        commit = git(directory, "rev-parse", "FETCH_HEAD^{commit}")
        if not re.fullmatch(SHA, commit):
            raise ValueError("invalid Desktop commit")
        path = "Telegram/ThirdParty/tgcalls"
        if git(directory, "config", "--blob", f"{commit}:.gitmodules",
               "--get", f"submodule.{path}.url") != CALLS:
            raise ValueError("unexpected tgcalls submodule URL")
        engine = gitlink(directory, commit, path)
        names = ["Telegram/build/prepare/prepare.py",
                 "Telegram/build/docker/centos_env/Dockerfile",
                 "snap/snapcraft.yaml", ".github/workflows/mac_packaged.yml"]
        webrtc = webrtc_pin([git(directory, "show", f"{commit}:{name}") for name in names])
        return {
            "desktop": {"repository": REPO, "tag": tag, "commit": commit},
            "tgcalls": {"repository": CALLS, "commit": engine},
            "desktop_webrtc": {"repository": WEBRTC, "commit": webrtc},
        }


def latest():
    request = urllib.request.Request(
        "https://api.github.com/repos/telegramdesktop/tdesktop/releases/latest",
        headers={"Accept": "application/vnd.github+json", "User-Agent": "tgcalls-native-release-discovery"},
    )
    with urllib.request.urlopen(request, timeout=20) as result:
        release = json.load(result)
    if release.get("draft") or release.get("prerelease"):
        raise ValueError("non-stable release")
    return release["tag_name"]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--tag", help="reconstruct a specific stable release tag, instead of discovering latest")
    args = parser.parse_args()
    print(json.dumps(discover(args.tag or latest()), indent=2))


if __name__ == "__main__":
    main()
