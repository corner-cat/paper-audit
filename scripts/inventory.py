#!/usr/bin/env python3
"""Collect local manuscript candidates. Hints are for triage, never a version decision."""
import argparse
import hashlib
import json
import os
import re
import unicodedata
from collections import Counter
from pathlib import Path
from urllib.parse import unquote

EXTENSIONS = {".pdf", ".docx", ".tex", ".odt"}
IGNORE = {".git", ".venv", "__pycache__", "node_modules", "学术核查结果"}
REPORT = re.compile(r"审查报告|审阅|批注|复核|速读|复审|图解|核查|会议报告|幻灯片|[._ -]slides?\b", re.I)


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def norm(name):
    return unicodedata.normalize("NFC", name)


def sidecar(folder, name):
    file = folder / name
    if not file.is_symlink() and file.is_file():
        return file.read_text(encoding="utf-8-sig", errors="replace")
    return ""


def classify(path, rel, explicit, index):
    if explicit:
        return "specified"
    links = re.findall(r"\[([^\]]*)\]\(([^)\n]+)\)", index)
    for label, link in links:
        if re.search(r"打开原文|打开.*稿|原始论文|全文原件", label):
            target = unquote(link.split("#")[0].strip("<>"))
            if norm(str(Path(target))) == norm(path.name):
                return "index_link"
    dirs = {s.casefold() for s in rel.parts[:-1]}
    if dirs & {"output", "tmp", "分篇复审", "复核", "分篇结论"} or REPORT.search(path.stem):
        return "possible_derivative"
    if dirs & {"附件", "来源", "appendix", "supplement", "supplements", "supplementary"}:
        return "possible_related"
    return "candidate"


def inventory(path):
    path = path.expanduser().resolve(strict=True)
    explicit = path.is_file()
    if not explicit and not path.is_dir():
        raise ValueError("Expected a document or directory")
    root = path.parent if explicit else path
    pending, indexes, skipped, errors, rows = [], [], [], [], []
    if explicit:
        pending.append(path)
    else:
        for folder, dirs, files in os.walk(root, onerror=lambda exc: errors.append(str(exc))):
            folder = Path(folder)
            for d in sorted(dirs):
                child = folder / d
                if child.is_symlink() or d in IGNORE:
                    dirs.remove(d)
                    skipped.append(str(child.relative_to(root)))
            dirs.sort()
            for name in sorted(files):
                file = folder / name
                if name not in ("论文.md", "README.md") and file.suffix.lower() not in EXTENSIONS:
                    continue
                if file.is_symlink() or not file.is_file():
                    skipped.append(str(file.relative_to(root)))
                elif file.suffix.lower() == ".md":
                    indexes.append(str(file.relative_to(root)))
                else:
                    pending.append(file)
    seen = {}
    for file in pending:
        rel = file.relative_to(root)
        row = {"path": str(rel), "hint": "unreadable"}
        rows.append(row)
        try:
            index = sidecar(file.parent, "论文.md")
            row["hint"] = classify(file, rel, explicit, index)
            if index:
                row["index"] = str(rel.parent / "论文.md")
            row["bytes"] = file.stat().st_size
            code = row["sha256"] = digest(file)
            if code in seen:
                row["same_bytes_as"] = seen[code]
            seen.setdefault(code, str(rel))
            for line in sidecar(file.parent, "SHA256SUMS").splitlines():
                match = re.fullmatch(r"([a-fA-F0-9]{64}) [ *](.+)", line)
                if match and norm(str(Path(match[2]))) == norm(file.name):
                    row["local_checksum"] = "match" if code == match[1].lower() else "MISMATCH"
                    if row["local_checksum"] == "MISMATCH":
                        errors.append(f"SHA256SUMS mismatch: {rel}")
                    break
        except OSError as exc:
            errors.append(str(exc))
    return {"root": str(root), "files": rows, "file_count": len(rows),
            "hints": dict(Counter(r["hint"] for r in rows)), "unique_hashes": len(seen),
            "indexes": indexes, "skipped": skipped, "errors": errors}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path, help="file, or folder of PDF/DOCX/ODT/TeX files")
    args = parser.parse_args()
    try:
        result = inventory(args.path)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if result["errors"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
