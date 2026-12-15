#!/usr/bin/env python3
"""Check that every route an API reference layout lists renders as a real page.

An API reference in ``fern/docs.yml`` shows only the operations that carry one
of its ``audiences``. The upstream specs carry none, so each API's overrides
file grants them. Fern silently drops a layout entry whose operation lacks the
audience, or is no longer in the spec, so a page linking to it 404s with no
warning. An override for an operation the spec no longer has builds an empty
stub page instead. This fails on all three.

Usage: ``check_api_reference.py``. Exits 1 on any of them.
"""
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
FERN = ROOT / "fern"

ROUTE = re.compile(r"^\s*-\s+(GET|POST|PUT|PATCH|DELETE)\s+(/\S*)\s*$")
PATH_KEY = re.compile(r"^  (/\S*):\s*$")
METHOD_KEY = re.compile(r"^    (get|post|put|patch|delete):\s*$")
AUDIENCES_INLINE = re.compile(r"^      x-fern-audiences:\s*\[(.*)\]\s*$")
AUDIENCES_BLOCK = re.compile(r"^      x-fern-audiences:\s*$")
LIST_ITEM = re.compile(r"^        - (\S+)\s*$")


def api_references(docs):
    """Yield (api-name, audiences, [(method, path, line)]) for each API reference."""
    lines = docs.splitlines()
    i = 0
    while i < len(lines):
        m = re.match(r"^(\s*)- api: ", lines[i])
        if not m:
            i += 1
            continue
        indent = len(m.group(1))
        name, audiences, routes = None, [], []
        i += 1
        while i < len(lines):
            line = lines[i]
            stripped = line.lstrip()
            if stripped and len(line) - len(stripped) <= indent:
                break
            if stripped.startswith("api-name:"):
                name = stripped.split(":", 1)[1].strip()
            elif stripped == "audiences:":
                j = i + 1
                while j < len(lines) and re.match(r"^\s*- \w+\s*$", lines[j]):
                    audiences.append(lines[j].strip()[2:])
                    j += 1
            else:
                r = ROUTE.match(line)
                if r:
                    routes.append((r.group(1), r.group(2), i + 1))
            i += 1
        if name:
            yield name, audiences, routes


def operations(spec):
    """Return {(METHOD, path): set of audiences} for an OpenAPI or overrides file."""
    ops = {}
    in_paths, path, key = False, None, None
    lines = spec.splitlines()
    for n, line in enumerate(lines):
        if re.match(r"^\S", line):
            in_paths = line.startswith("paths:")
            path = key = None
            continue
        if not in_paths:
            continue
        m = PATH_KEY.match(line)
        if m:
            path, key = m.group(1), None
            continue
        m = METHOD_KEY.match(line)
        if m and path:
            key = (m.group(1).upper(), path)
            ops.setdefault(key, set())
            continue
        if key is None:
            continue
        m = AUDIENCES_INLINE.match(line)
        if m:
            ops[key].update(a.strip() for a in m.group(1).split(",") if a.strip())
            continue
        if AUDIENCES_BLOCK.match(line):
            for nxt in lines[n + 1:]:
                item = LIST_ITEM.match(nxt)
                if not item:
                    break
                ops[key].add(item.group(1))
    return ops


def spec_files(api_name):
    """Return (spec, overrides) paths from the API's generators.yml."""
    generators = FERN / "apis" / api_name / "generators.yml"
    text = generators.read_text()
    spec = re.search(r"^\s*-?\s*openapi:\s*(\S+)", text, re.M)
    overrides = re.search(r"^\s*overrides:\s*(\S+)", text, re.M)
    base = generators.parent
    return (
        (base / spec.group(1)).resolve(),
        (base / overrides.group(1)).resolve() if overrides else None,
    )


def main():
    docs = (FERN / "docs.yml").read_text()
    problems = []
    for name, audiences, routes in api_references(docs):
        spec_path, overrides_path = spec_files(name)
        spec = operations(spec_path.read_text())
        spec_rel = spec_path.relative_to(ROOT)
        granted = {k: set(v) for k, v in spec.items()}
        if overrides_path:
            overrides_rel = overrides_path.relative_to(ROOT)
            for k, v in operations(overrides_path.read_text()).items():
                if k not in spec:
                    problems.append(
                        f"{overrides_rel}: {k[0]} {k[1]} is not in {spec_rel}; "
                        "Fern builds it as an empty stub page"
                    )
                granted.setdefault(k, set()).update(v)
        else:
            overrides_rel = spec_rel
        for method, path, line in routes:
            where = f"fern/docs.yml:{line}: {method} {path}"
            if (method, path) not in spec:
                problems.append(f"{where} is not in {spec_rel}; drop it from the layout")
            elif audiences and not granted[(method, path)] & set(audiences):
                problems.append(
                    f"{where} has no {'/'.join(audiences)} audience; add one in {overrides_rel}"
                )
    for p in problems:
        print(p)
    if problems:
        print(f"\n{len(problems)} API reference problem(s).")
        return 1
    print("api reference: every layout route renders")
    return 0


if __name__ == "__main__":
    sys.exit(main())
