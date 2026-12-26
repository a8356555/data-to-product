#!/usr/bin/env python3
r"""Check the rule <-> enforcer table in an agent-facing markdown file.

The table is any markdown table whose header has a "Rule" / "Concern" (規則／關注點)
column and an "Enforcer" / "Enforced by" (執行／由什麼強制) column: the rule table in
AGENTS.md and the project's docs/conventions.md both qualify. Every body row is
checked; a row with no enforcer cell is EMPTY. The enforcer cell must hold:

  - at least one `backticked` span naming a path that exists in the repo
    (`tests/test_x.py::test_y`, `python3 scripts/check.py`, `eslint.config.js`;
    a bare command such as `uv run lint-imports` names no path: add its config file), or
  - a task-runner call whose target exists: `make check` (Makefile target), `npm run lint`
    (package.json script), `pdm run check` / `poe check` / `hatch run check` (pyproject.toml)
  - the literal marker "no enforcer yet" or "judgement only" (kept visible on purpose; a cell
    that starts with "judgement only" is JUDGEMENT even when it also names a path)

A `path::name` (`tests/test_x.py::test_y`, `tests/test_x.py::TestCls::test_y`) is OK only when
the file defines that name (`def name` / `class name` / `function name` / `name(`); a renamed
test is MISSING. Pipes inside a cell are written `\|`.

  OK         an existing path is named
  MISSING    a backticked path, `::name` or runner target does not exist (moved, renamed or deleted)
  EMPTY      neither a path nor a marker
  UNENFORCED "no enforcer yet"   (counted; fails only above --max-unenforced)
  JUDGEMENT  "judgement only"    (never fails)

Exit 1 on MISSING, EMPTY, no table found, or more UNENFORCED rows than
--max-unenforced (lower that number as rows get enforcers: shrink-only).

  python3 enforcer_table.py [--file AGENTS.md] [--root .] [--max-unenforced N]
  python3 enforcer_table.py --file docs/conventions.md
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

RULE_H = re.compile(r"rule|規則|concern|關注點", re.I)
ENF_H = re.compile(r"enforc|執行|強制", re.I)
PATHLIKE = re.compile(r"/|\.\w{1,5}$")
SEP = re.compile(r"^\s*\|?\s*:?-{2,}")


def cells(line: str) -> list[str]:
    return [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", line.strip().strip("|"))]


RUNNERS = {  # runner word -> (file, regex that finds the target name in it)
    "make": ("Makefile", r"^{}\s*:"),
    "npm": ("package.json", r'"{}"\s*:'),
    "pnpm": ("package.json", r'"{}"\s*:'),
    "yarn": ("package.json", r'"{}"\s*:'),
    "pdm": ("pyproject.toml", r"^{}(\.\w+)?\s*="),
    "poe": ("pyproject.toml", r"^{}(\.\w+)?\s*="),
    "hatch": ("pyproject.toml", r"^{}(\.\w+)?\s*="),
    "just": ("justfile", r"^{}\b.*:"),
}


def runner_target(span: str, root: Path) -> tuple[str, bool] | None:
    """`make check` -> ("Makefile:check", exists?). None when the span is not a runner call."""
    w = span.split()
    if len(w) < 2 or w[0] not in RUNNERS:
        return None
    name = w[2] if len(w) > 2 and w[1] == "run" else w[1]
    if name == "run":
        return None
    fname, rx = RUNNERS[w[0]]
    f = root / fname
    ok = f.exists() and bool(re.search(rx.format(re.escape(name)), f.read_text(errors="replace"), re.M))
    return f"{fname}:{name}", ok


def name_exists(path: Path, names: list[str]) -> bool:
    t = path.read_text(errors="replace") if path.is_file() else ""
    return all(re.search(rf"\b(def|class|function|fun|void)\s+{re.escape(n)}\b|\b{re.escape(n)}\s*\(", t) for n in names)


def rows(text: str) -> list[tuple[int, str, str]]:
    """(line number, rule, enforcer cell) for every body row of every matching table."""
    out, lines, i = [], text.splitlines(), 0
    while i < len(lines) - 1:
        if "|" in lines[i] and SEP.match(lines[i + 1]):
            head = cells(lines[i])
            r = next((k for k, h in enumerate(head) if RULE_H.search(h)), None)
            e = next((k for k, h in enumerate(head) if ENF_H.search(h)), None)
            i += 2
            while i < len(lines) and "|" in lines[i]:
                c = cells(lines[i])
                if r is not None and e is not None:  # a short row is reported (EMPTY), not skipped
                    out.append((i + 1, c[r] if len(c) > r else "", c[e] if len(c) > e else ""))
                i += 1
        else:
            i += 1
    return out


def classify(cell: str, root: Path) -> tuple[str, str]:
    low = cell.lower().lstrip("`* ")
    if low.startswith(("judgement only", "judgment only")):
        return "JUDGEMENT", ""
    paths, missing = [], []
    for span in re.findall(r"`([^`]+)`", cell):  # `python3 scripts/check.py --x` names scripts/check.py
        rt = runner_target(span, root)
        if rt:
            (paths if rt[1] else missing).append(rt[0])
            continue
        toks = [w for w in span.split() if not w.startswith("-") and PATHLIKE.search(w.split("::")[0])][:1]
        for w in toks:
            path, *names = w.split("::")
            paths.append(w)
            if not (root / path).exists() or (names and not name_exists(root / path, names)):
                missing.append(w)
    if missing:
        return "MISSING", ", ".join(missing)
    if paths:
        return "OK", ", ".join(paths)
    if "no enforcer yet" in low:
        return "UNENFORCED", ""
    if "judgement only" in low or "judgment only" in low:
        return "JUDGEMENT", ""
    return "EMPTY", cell


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    ap.add_argument("--file", default="AGENTS.md")
    ap.add_argument("--root", default=".")
    ap.add_argument("--max-unenforced", type=int, default=None)
    a = ap.parse_args(argv)
    root = Path(a.root)
    f = root / a.file
    if not f.exists():
        print(f"no {a.file} under {root}")
        return 1
    found = rows(f.read_text())
    if not found:
        print(f"{a.file}: no table with Rule/Concern and Enforcer columns")
        return 1
    n = {"OK": 0, "MISSING": 0, "EMPTY": 0, "UNENFORCED": 0, "JUDGEMENT": 0}
    for line, rule, cell in found:
        status, detail = classify(cell, root)
        n[status] += 1
        print(f"{status:<10} {a.file}:{line}  {rule[:70]}" + (f"  [{detail}]" if detail else ""))
    print("\n" + ", ".join(f"{k} {v}" for k, v in n.items()))
    over = a.max_unenforced is not None and n["UNENFORCED"] > a.max_unenforced
    if over:
        print(f"UNENFORCED {n['UNENFORCED']} > --max-unenforced {a.max_unenforced}")
    return 1 if n["MISSING"] or n["EMPTY"] or over else 0


if __name__ == "__main__":
    sys.exit(main())
