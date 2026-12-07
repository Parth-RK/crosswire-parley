#!/usr/bin/env python3
"""
Scan a root directory while respecting root and nested .gitignore files,
dump all non-ignored files into a `scaffold/` folder, and generate a directory map.

Usage:
    python scaffold_dump.py /path/to/root
    python scaffold_dump.py /path/to/root --out ./custom_scaffold
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

ALWAYS_IGNORED_DIRS = {".git"}


@dataclass(frozen=True)
class GitIgnoreRule:
    base_dir: str          # POSIX relative path from scan root ("" for root)
    pattern: re.Pattern[str]
    negated: bool
    dir_only: bool
    anchored: bool

    def matches(self, rel_posix: str, is_dir: bool) -> bool:
        if self.dir_only and not is_dir:
            return False

        if self.base_dir:
            prefix = self.base_dir + "/"
            if not rel_posix.startswith(prefix):
                return False
            sub_path = rel_posix[len(prefix):]
        else:
            sub_path = rel_posix

        target = sub_path if self.anchored else sub_path.rsplit("/", 1)[-1]
        return self.pattern.match(target) is not None


def _glob_to_regex(glob_str: str) -> str:
    """Translate a gitignore glob pattern into a Python regex string."""
    i, n = 0, len(glob_str)
    out: list[str] = []

    while i < n:
        ch = glob_str[i]

        if ch == "\\" and i + 1 < n:
            out.append(re.escape(glob_str[i + 1]))
            i += 2
            continue

        if ch == "*":
            if i + 1 < n and glob_str[i + 1] == "*":
                # Handle **/ (zero or more directories)
                if i + 2 < n and glob_str[i + 2] == "/":
                    out.append("(?:.*/)?")
                    i += 3
                else:
                    out.append(".*")
                    i += 2
            else:
                out.append("[^/]*")
                i += 1
            continue

        if ch == "?":
            out.append("[^/]")
            i += 1
            continue

        if ch == "[":
            j = i + 1
            if j < n and glob_str[j] in ("!", "^"):
                j += 1
            if j < n and glob_str[j] == "]":
                j += 1
            while j < n and glob_str[j] != "]":
                j += 1
            if j >= n:
                out.append(r"\[")
                i += 1
            else:
                cls = glob_str[i + 1 : j]
                if cls.startswith("!"):
                    cls = "^" + cls[1:]
                out.append(f"[{cls}]")
                i = j + 1
            continue

        out.append(re.escape(ch))
        i += 1

    return "^" + "".join(out) + "$"


def _strip_unescaped_trailing_spaces(line: str) -> str:
    end = len(line)
    while end > 0 and line[end - 1] == " ":
        # Count preceding backslashes
        bs = 0
        k = end - 2
        while k >= 0 and line[k] == "\\":
            bs += 1
            k -= 1
        if bs % 2 == 1:
            break
        end -= 1
    return line[:end]


def parse_gitignore(gitignore_path: Path, base_dir: str) -> list[GitIgnoreRule]:
    """Parse a single .gitignore file scoped to `base_dir`."""
    rules: list[GitIgnoreRule] = []
    try:
        raw_lines = gitignore_path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return rules

    for raw in raw_lines:
        line = _strip_unescaped_trailing_spaces(raw)
        if not line or line.startswith("#"):
            continue

        negated = False
        if line.startswith("!"):
            negated = True
            line = line[1:]
        elif line.startswith(r"\#") or line.startswith(r"\!"):
            line = line[1:]

        if not line:
            continue

        dir_only = line.endswith("/")
        if dir_only:
            line = line.rstrip("/")
            if not line:
                continue

        if line.startswith("/"):
            anchored = True
            line = line[1:]
        else:
            anchored = "/" in line

        if not line:
            continue

        regex = re.compile(_glob_to_regex(line))
        rules.append(
            GitIgnoreRule(
                base_dir=base_dir,
                pattern=regex,
                negated=negated,
                dir_only=dir_only,
                anchored=anchored,
            )
        )

    return rules


def is_ignored(rel_posix: str, is_dir: bool, rules: list[GitIgnoreRule]) -> bool:
    ignored = False
    for rule in rules:
        if rule.matches(rel_posix, is_dir):
            ignored = not rule.negated
    return ignored


def scan_directory(root: Path, exclude_dir: Path) -> tuple[list[Path], int]:
    """
    Recursively scan `root`, honoring root and nested .gitignore files.
    Returns (included_relative_file_paths, ignored_entry_count).
    """
    included_files: list[Path] = []
    ignored_count = 0
    exclude_resolved = exclude_dir.resolve()

    # Cache cumulative rules per directory path
    rules_by_dir: dict[Path, list[GitIgnoreRule]] = {}

    for current_str, dirnames, filenames in os.walk(root, topdown=True, followlinks=False):
        current = Path(current_str)
        rel_dir = current.relative_to(root)
        base_posix = "" if rel_dir == Path(".") else rel_dir.as_posix()

        # Inherit parent rules + load local .gitignore if present
        parent_rules = rules_by_dir.get(current.parent, []) if current != root else []
        local_gitignore = current / ".gitignore"
        if local_gitignore.is_file():
            active_rules = parent_rules + parse_gitignore(local_gitignore, base_posix)
        else:
            active_rules = parent_rules
        rules_by_dir[current] = active_rules

        # Filter and prune subdirectories in-place
        kept_dirs: list[str] = []
        for dname in sorted(dirnames, key=str.lower):
            dpath = current / dname
            if dname in ALWAYS_IGNORED_DIRS or dpath.resolve() == exclude_resolved:
                ignored_count += 1
                continue

            rel_posix = f"{base_posix}/{dname}" if base_posix else dname
            if is_ignored(rel_posix, is_dir=True, rules=active_rules):
                ignored_count += 1
                continue

            kept_dirs.append(dname)
        dirnames[:] = kept_dirs

        # Filter files
        for fname in sorted(filenames, key=str.lower):
            fpath = current / fname
            if fpath.is_symlink() and not fpath.exists():
                continue

            rel_posix = f"{base_posix}/{fname}" if base_posix else fname
            if is_ignored(rel_posix, is_dir=False, rules=active_rules):
                ignored_count += 1
                continue

            included_files.append(fpath.relative_to(root))

    included_files.sort(key=lambda p: p.as_posix().lower())
    return included_files, ignored_count


def build_dir_map(root_name: str, rel_files: list[Path], total_bytes: int, ignored_count: int) -> str:
    """Build a clean Unicode tree directory map containing only included files."""
    tree: dict[str, dict | None] = {}
    dir_set: set[str] = set()

    for rel in rel_files:
        parts = rel.parts
        node = tree
        for idx, part in enumerate(parts[:-1]):
            dir_set.add("/".join(parts[: idx + 1]))
            child = node.get(part)
            if child is None:
                child = {}
                node[part] = child
            node = child
        node[parts[-1]] = None

    lines = [f"{root_name}/"]

    def _render(node: dict[str, dict | None], prefix: str = "") -> None:
        # Sort directories first, then files (case-insensitive)
        entries = sorted(
            node.items(),
            key=lambda kv: (kv[1] is None, kv[0].lower()),
        )
        for idx, (name, child) in enumerate(entries):
            is_last = idx == len(entries) - 1
            connector = "└── " if is_last else "├── "
            if child is not None:
                lines.append(f"{prefix}{connector}{name}/")
                extension = "    " if is_last else "│   "
                _render(child, prefix + extension)
            else:
                lines.append(f"{prefix}{connector}{name}")

    _render(tree)
    lines.append("")
    lines.append(
        f"Summary: {len(dir_set)} directories, {len(rel_files)} files, "
        f"{total_bytes:,} bytes copied ({ignored_count} gitignored entries skipped)"
    )
    return "\n".join(lines) + "\n"


def _flat_filename(
    rel: Path, name_counts: Counter[str], used_lower: set[str]
) -> str:
    """Return a collision-free flat filename preserving the file extension."""
    if name_counts[rel.name.lower()] == 1 and rel.name.lower() not in used_lower:
        candidate = rel.name
    else:
        candidate = rel.as_posix().replace("/", "__")

    if candidate.lower() in used_lower:
        stem = Path(candidate).stem
        suffix = Path(candidate).suffix
        idx = 2
        while f"{stem}__{idx}{suffix}".lower() in used_lower:
            idx += 1
        candidate = f"{stem}__{idx}{suffix}"

    used_lower.add(candidate.lower())
    return candidate


def dump_scaffold(root: Path, out_dir: Path) -> None:
    root = root.resolve()
    out_dir = out_dir.resolve()

    if not root.is_dir():
        raise SystemExit(f"Error: input path is not a directory: {root}")
    if out_dir == root or out_dir in root.parents:
        raise SystemExit(
            f"Error: output folder ({out_dir}) cannot be the root or a parent of root ({root})."
        )

    rel_files, ignored_count = scan_directory(root, exclude_dir=out_dir)

    files_out_dir = out_dir / "files"
    if files_out_dir.exists():
        shutil.rmtree(files_out_dir)
    files_out_dir.mkdir(parents=True, exist_ok=True)

    name_counts = Counter(rel.name.lower() for rel in rel_files)
    used_lower: set[str] = set()
    collisions = 0
    total_bytes = 0

    for rel in rel_files:
        src = root / rel
        flat_name = _flat_filename(rel, name_counts, used_lower)
        if flat_name != rel.name:
            collisions += 1
        dst = files_out_dir / flat_name
        shutil.copy2(src, dst)
        try:
            total_bytes += src.stat().st_size
        except OSError:
            pass

    dir_map_text = build_dir_map(root.name, rel_files, total_bytes, ignored_count)
    dir_map_path = out_dir / "dir_map.txt"
    dir_map_path.write_text(dir_map_text, encoding="utf-8")

    print(f"Scanned root : {root}")
    print(f"Files dumped : {files_out_dir} ({len(rel_files)} files flat, {total_bytes:,} bytes)")
    if collisions:
        print(f"Disambiguated: {collisions} filename collisions prefixed with relative path")
    print(f"Dir map saved: {dir_map_path}")
    print(f"Ignored      : {ignored_count} entries skipped via .gitignore / .git")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Dump all non-gitignored files from a directory into a scaffold folder and generate a dir map."
    )
    parser.add_argument(
        "root_dir",
        type=Path,
        help="Root directory to scan (respects root and nested .gitignore files).",
    )
    parser.add_argument(
        "-o",
        "--out",
        type=Path,
        default=Path("scaffold"),
        help="Output scaffold folder (default: ./scaffold).",
    )
    args = parser.parse_args()
    dump_scaffold(args.root_dir, args.out)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)