#!/usr/bin/env python3
"""Resolve Bazel link input paths; never print action environment or command lines."""
import json
import pathlib
import re
import sys


def inventory(graph):
    fragments = {str(x["id"]): x for x in graph["pathFragments"]}
    artifacts = {str(x["id"]): str(x["pathFragmentId"]) for x in graph["artifacts"]}
    depsets = {str(x["id"]): x for x in graph["depSetOfFiles"]}
    links = [x for x in graph["actions"] if x["mnemonic"] == "CppLink"]
    if not links:
        raise ValueError("No CppLink actions; distribution review blocked")
    seen, inputs = set(), set()

    def visit(ds):
        if ds in seen:
            return
        seen.add(ds)
        row = depsets[ds]
        inputs.update(str(x) for x in row.get("directArtifactIds", []))
        for child in row.get("transitiveDepSetIds", []):
            visit(str(child))

    for link in links:
        for ds in link.get("inputDepSetIds", []):
            visit(str(ds))

    def path(id):
        pieces, visited = [], set()
        while id in fragments:
            if id in visited:
                raise ValueError("Cyclic path fragment")
            visited.add(id)
            f = fragments[id]
            label = f["label"]
            if not re.fullmatch(r"[A-Za-z0-9_./@+~:\-]+", label):
                raise ValueError("Unexpected path syntax; review manually")
            pieces.append(label)
            id = str(f.get("parentId", "0"))
        if id != "0":
            raise ValueError("Missing path fragment")
        return "/".join(reversed(pieces))

    paths = sorted({path(artifacts[id]) for id in inputs})
    if not paths:
        raise ValueError("Empty link inventory; distribution review blocked")
    return paths


if __name__ == "__main__":
    paths = inventory(json.loads(pathlib.Path(sys.argv[1]).read_text()))
    print("\n".join(paths))
    print("Link inputs:", len(paths))
