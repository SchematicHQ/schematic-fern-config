#!/usr/bin/env python3
"""Compile the server-side samples on the components docs pages.

Every ``go``, ``java``, ``csharp``, ``python`` and ``ruby`` fence under
``fern/docs/pages/components/`` is written to its own file in
``scripts/samples/server/.build/`` and checked against the SDK version pinned
in ``scripts/samples/server/``:

- go: ``go vet`` against ``go/go.mod``. A fence without a ``package`` clause
  gets ``package samples``, so a fence holds imports and declarations, never
  bare statements.
- java: ``javac`` against the jars ``java/pom.xml`` resolves. The file is
  named after the fence's public class, so a fence holds whole classes.
- csharp: ``dotnet build`` of ``csharp/Samples.csproj``, one fence at a time,
  since only one file per project may hold top-level statements.
- python: ``pyright`` in a virtualenv built from ``python/requirements.txt``.
- ruby: ``ruby -c``, a syntax check only. A renamed SDK method still passes.

Each diagnostic is reported against the page and line it came from, as
``fern/docs/pages/....mdx:<line>:<col>``. Skip a fence the same way
``check_samples.py`` does: the meta token ``nocheck`` on the fence line, or
``{/* samples: nocheck <reason> */}`` on the line above it.

The Java jars and the Python virtualenv are installed on first run. Needs go,
mvn and javac, dotnet, python3 and ruby on PATH for the languages it checks.
Python 3.9, stdlib only.
Usage: ``check_server_samples.py [-v] [--lang go,java,...] [--pages DIR] [PAGE.mdx ...]``.
Exit status 1 on any diagnostic, 2 when a needed toolchain is missing.
"""
import json
import pathlib
import re
import shutil
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
PAGES = ROOT / "fern" / "docs" / "pages" / "components"
SERVER = ROOT / "scripts" / "samples" / "server"
BUILD = SERVER / ".build"

FENCE_OPEN = re.compile(r"^\s*```([A-Za-z0-9_+#.-]*)(.*)$")
FENCE_CLOSE = re.compile(r"^\s*```\s*$")
NOCHECK_COMMENT = re.compile(r"^\s*\{/\*\s*samples:\s*nocheck\b.*\*/\}\s*$")

LANGUAGES = {"go": "go", "java": "java", "csharp": "csharp", "cs": "csharp", "c#": "csharp",
             "python": "python", "py": "python", "ruby": "ruby", "rb": "ruby"}
TOOLS = {"go": ["go"], "java": ["mvn", "javac"], "csharp": ["dotnet"], "python": [], "ruby": ["ruby"]}

GO_DIAG = re.compile(r"^(?:vet: )?(?P<file>[^\s:]+\.go):(?P<line>\d+):(?P<col>\d+): (?P<msg>.*)$")
JAVA_DIAG = re.compile(r"^(?P<file>.+\.java):(?P<line>\d+): (?:error|warning): (?P<msg>.*)$")
CS_DIAG = re.compile(r"^(?P<file>.+\.cs)\((?P<line>\d+),(?P<col>\d+)\): error (?P<code>CS\d+): (?P<msg>.*?)(?: \[.*\])?$")
RUBY_DIAG = re.compile(r"^(?:ruby: )?(?P<file>.+\.rb):(?P<line>\d+): (?P<msg>.*)$")
# Lines after a diagnostic that explain it: javac's symbol and location, and
# Ruby's caret notes.
JAVA_DETAIL = re.compile(r"^\s+(?:symbol|location|required|found|reason):")
RUBY_DETAIL = re.compile(r"^\s*\|\s*\^~*\s+(?P<note>.*)$")
JAVA_CLASS = re.compile(r"^\s*public\s+(?:final\s+|abstract\s+)*(?:class|interface|record|enum)\s+(\w+)", re.M)
GO_PACKAGE = re.compile(r"^\s*package\s+\w+", re.M)


class Block:
    def __init__(self, page, fence_line, lang, lines):
        self.page = page
        self.fence_line = fence_line  # 1-based line of the opening fence
        self.lang = lang
        self.code = "\n".join(lines) + "\n"
        self.prefix_lines = 0
        self.path = None

    def where(self, line, col=None):
        line_no = self.fence_line + max(int(line) - self.prefix_lines, 1)
        return f"{page_label(self.page)}:{line_no}" + (f":{col}" if col else "")


def page_label(path):
    try:
        return str(path.relative_to(ROOT))
    except ValueError:
        return str(path)


def fences(page, wanted):
    """Yield (block, skipped) for every fence on the page in a wanted language."""
    lines = page.read_text().split("\n")
    i = 0
    while i < len(lines):
        m = FENCE_OPEN.match(lines[i])
        if not m:
            i += 1
            continue
        lang, meta = LANGUAGES.get(m.group(1).lower()), m.group(2)
        start, j = i, i + 1
        while j < len(lines) and not FENCE_CLOSE.match(lines[j]):
            j += 1
        if lang in wanted:
            k = start - 1
            while k >= 0 and not lines[k].strip():
                k -= 1
            skipped = "nocheck" in meta.split() or (k >= 0 and bool(NOCHECK_COMMENT.match(lines[k])))
            yield Block(page, start + 1, lang, lines[start + 1:j]), skipped
        i = j + 1


def slug(block):
    rel = block.page.relative_to(block.pages_root).with_suffix("")
    return str(rel).replace("/", "__").replace("-", "_") + f"__L{block.fence_line}"


def run(cmd, cwd):
    proc = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True)
    return proc.returncode, proc.stdout + proc.stderr


def collect(output, pattern, by_file, fallback, base, detail=None):
    """Map compiler output lines matching `pattern` back to their pages.

    A relative path in the output is read from `base`, the compiler's cwd.
    Lines matching `detail` that follow a diagnostic are appended to it.
    """
    found = []
    for line in output.splitlines():
        m = pattern.match(line.strip())
        if not m:
            if detail and found and detail.match(line):
                note = detail.match(line).groupdict().get("note") or line.strip()
                found[-1] += f"\n    {note}"
            continue
        block = by_file.get((base / m.group("file")).resolve())
        code = m.groupdict().get("code")
        msg = f"{code} {m.group('msg')}" if code else m.group("msg")
        if block is None:
            found.append(f"{fallback}: {line.strip()}")
        else:
            found.append(f"{block.where(m.group('line'), m.groupdict().get('col'))}: {msg}")
    return found


# --- languages --------------------------------------------------------------


def check_go(blocks):
    for block in blocks:
        prefix = "" if GO_PACKAGE.search(block.code) else "package samples\n"
        block.prefix_lines = prefix.count("\n")
        block.path = BUILD / "go" / slug(block) / "sample.go"
        block.path.parent.mkdir(parents=True)
        block.path.write_text(prefix + block.code)
    shutil.copy(SERVER / "go" / "go.mod", BUILD / "go" / "go.mod")
    shutil.copy(SERVER / "go" / "go.sum", BUILD / "go" / "go.sum")
    by_file = {b.path.resolve(): b for b in blocks}
    # `go build -gcflags=-e` reports every compile error, where `go vet` stops
    # at a package's first; vet then runs its own checks on code that builds.
    for cmd in (["go", "build", "-gcflags=-e", "./..."], ["go", "vet", "./..."]):
        code, out = run(cmd, BUILD / "go")
        found = collect(out, GO_DIAG, by_file, "go", BUILD / "go")
        if code and not found:
            found.append(f"{' '.join(cmd)} failed:\n{out}")
        if found:
            return found
    return []


def check_java(blocks):
    lib = SERVER / "java" / "lib"
    if not lib.exists():
        code, out = run(["mvn", "-q", "dependency:copy-dependencies", "-DoutputDirectory=lib"], SERVER / "java")
        if code:
            return [f"java: resolving java/pom.xml failed:\n{out}"]
    found = []
    for block in blocks:
        m = JAVA_CLASS.search(block.code)
        name = m.group(1) if m else "Sample"
        block.path = BUILD / "java" / slug(block) / f"{name}.java"
        block.path.parent.mkdir(parents=True)
        block.path.write_text(block.code)
        _, out = run(["javac", "-d", "out", "-cp", str(lib / "*"), block.path.name], block.path.parent)
        found += collect(out, JAVA_DIAG, {block.path.resolve(): block}, "java", block.path.parent, JAVA_DETAIL)
    return found


def check_csharp(blocks):
    project = BUILD / "csharp"
    project.mkdir(parents=True)
    shutil.copy(SERVER / "csharp" / "Samples.csproj", project / "Samples.csproj")
    found = []
    for block in blocks:
        block.path = project / "Program.cs"
        block.path.write_text(block.code)
        _, out = run(["dotnet", "build", "-nologo", "-v", "q", "-clp:NoSummary"], project)
        found += sorted(set(collect(out, CS_DIAG, {block.path.resolve(): block}, "csharp", project)))
    return found


def check_python(blocks):
    venv = SERVER / "python" / ".venv"
    python = venv / "bin" / "python"
    if not python.exists():
        code, out = run([sys.executable, "-m", "venv", str(venv)], SERVER / "python")
        if not code:
            code, out = run([str(python), "-m", "pip", "install", "-q", "-r", "requirements.txt"], SERVER / "python")
        if code:
            shutil.rmtree(venv, ignore_errors=True)
            return [f"python: installing python/requirements.txt failed:\n{out}"]
    for block in blocks:
        block.path = BUILD / "python" / f"{slug(block)}.py"
        block.path.parent.mkdir(parents=True, exist_ok=True)
        block.path.write_text(block.code)
    _, out = run(
        [str(venv / "bin" / "pyright"), "--pythonpath", str(python), "--outputjson"] + [str(b.path) for b in blocks],
        BUILD / "python",
    )
    try:
        report = json.loads(out[out.index("{"):])
    except ValueError:
        return [f"python: pyright failed:\n{out}"]
    by_file = {b.path.resolve(): b for b in blocks}
    found = []
    for d in report.get("generalDiagnostics", []):
        if d.get("severity") != "error":
            continue
        block = by_file.get(pathlib.Path(d["file"]).resolve())
        start = d["range"]["start"]
        where = block.where(start["line"] + 1, start["character"] + 1) if block else d["file"]
        found.append(f"{where}: {d['message']}")
    return found


def check_ruby(blocks):
    found = []
    for block in blocks:
        block.path = BUILD / "ruby" / f"{slug(block)}.rb"
        block.path.parent.mkdir(parents=True, exist_ok=True)
        block.path.write_text(block.code)
        code, out = run(["ruby", "-c", str(block.path)], block.path.parent)
        if code:
            found += collect(out, RUBY_DIAG, {block.path.resolve(): block}, "ruby", block.path.parent, RUBY_DETAIL) or [f"{block.where(1)}: {out}"]
    return found


CHECKERS = {"go": check_go, "java": check_java, "csharp": check_csharp, "python": check_python, "ruby": check_ruby}


def main(argv):
    verbose = "-v" in argv
    argv = [a for a in argv if a != "-v"]
    pages_root, wanted = PAGES, list(CHECKERS)
    if "--pages" in argv:
        i = argv.index("--pages")
        pages_root = pathlib.Path(argv[i + 1]).resolve()
        del argv[i:i + 2]
    if "--lang" in argv:
        i = argv.index("--lang")
        wanted = [LANGUAGES.get(x.strip().lower(), x.strip()) for x in argv[i + 1].split(",")]
        del argv[i:i + 2]
    unknown = [x for x in wanted if x not in CHECKERS]
    if unknown:
        print(f"check_server_samples: unknown language(s): {', '.join(unknown)}")
        return 2
    pages = [pathlib.Path(a).resolve() for a in argv] or sorted(pages_root.rglob("*.mdx"))

    by_lang, skipped = {lang: [] for lang in wanted}, 0
    for page in pages:
        for block, skip in fences(page, wanted):
            if skip:
                skipped += 1
                continue
            block.pages_root = pages_root
            by_lang[block.lang].append(block)

    missing = sorted({t for lang, bs in by_lang.items() if bs for t in TOOLS[lang] if not shutil.which(t)})
    if missing:
        print(f"check_server_samples: not on PATH: {', '.join(missing)} (narrow the run with --lang)")
        return 2

    shutil.rmtree(BUILD, ignore_errors=True)
    BUILD.mkdir(parents=True)
    diagnostics, checked = [], 0
    for lang, blocks in by_lang.items():
        if not blocks:
            continue
        if verbose:
            for b in blocks:
                print(f"{page_label(b.page)}:{b.fence_line}: {lang}")
        diagnostics += CHECKERS[lang](blocks)
        checked += len(blocks)

    for d in diagnostics:
        print(d)
    print(f"check_server_samples: {checked} fence(s) checked, {skipped} skipped, {len(diagnostics)} diagnostic(s)")
    return 1 if diagnostics else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
