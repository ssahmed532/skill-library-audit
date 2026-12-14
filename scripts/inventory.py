#!/usr/bin/env python3
"""Inventory a Claude Code skills folder. Read-only; standard library only.

For every folder in the skills directory it records the SKILL.md frontmatter,
size, files, git state, clutter and cross-skill overlap, and it lists skill
copies found elsewhere (plugins, app-managed folders) that may duplicate a
local skill.

Usage:
  python inventory.py [SKILLS_DIR] [--exclude a,b] [--plugins-dir DIR] [--json OUT]

SKILLS_DIR defaults to ~/.claude/skills. Prints a text summary; --json also
writes the full data.
"""
import argparse
import difflib
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

SKIP_DIRS = {".git", "__pycache__", "node_modules", ".venv", "venv"}
TEXT_EXT = {".md", ".py", ".ps1", ".sh", ".js", ".ts", ".json", ".yaml", ".yml", ".html", ".css", ".txt", ".toml"}


def frontmatter_problems(text):
    """YAML errors that make Claude Code load a skill with empty metadata.
    Uses PyYAML when installed; otherwise checks the usual mistakes in plain
    (unquoted) values: a ': ' inside the value, and ' #' (starts a comment)."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return ["no frontmatter (SKILL.md must start with ---)"]
    end = next((i for i in range(1, len(lines)) if lines[i].strip() == "---"), None)
    if end is None:
        return ["frontmatter has no closing ---"]
    try:
        import yaml  # type: ignore
        try:
            yaml.safe_load("\n".join(lines[1:end]))
            return []
        except yaml.YAMLError as e:
            return [f"not valid YAML: {str(e).splitlines()[0]}"]
    except ImportError:
        pass
    out = []
    for n, line in enumerate(lines[1:end], 2):
        if "\t" in line[: len(line) - len(line.lstrip())]:
            out.append(f"line {n}: tab used for indentation (not valid YAML)")
        m = re.match(r"^\s*([A-Za-z0-9_-]+):\s+(\S.*)$", line)
        if not m or m.group(2)[0] in "\"'|>[{&*!":
            continue
        key, val = m.group(1), m.group(2)
        if re.search(r":(\s|$)", val):
            out.append(f"line {n}: unquoted ': ' in the value of '{key}' (not valid YAML; quote the value)")
        if re.search(r"\s#", val):
            out.append(f"line {n}: ' #' in the value of '{key}' starts a comment, so the rest is dropped")
    return out


def parse_frontmatter(text):
    """Minimal YAML frontmatter reader: top-level scalars, block scalars
    (| and >), quoted strings, and one level of nested maps (e.g. metadata).
    Uses PyYAML instead when it is installed."""
    if not text.startswith("---"):
        return {}, text.count("\n") + 1
    lines = text.splitlines()
    end = next((i for i in range(1, len(lines)) if lines[i].strip() == "---"), None)
    if end is None:
        return {}, len(lines)
    block = "\n".join(lines[1:end])
    body_lines = len(lines) - end - 1
    try:
        import yaml  # type: ignore
        data = yaml.safe_load(block) or {}
        return (data if isinstance(data, dict) else {}), body_lines
    except Exception:
        pass
    data, i, raw = {}, 0, lines[1:end]
    while i < len(raw):
        line = raw[i]
        m = re.match(r"^([A-Za-z0-9_-]+):\s*(.*)$", line)
        if not m:
            i += 1
            continue
        key, val = m.group(1), m.group(2).strip()
        i += 1
        if val in ("|", ">", "|-", ">-", "|+", ">+") or val == "":
            chunk = []
            while i < len(raw) and (raw[i].startswith((" ", "\t")) or not raw[i].strip()):
                chunk.append(raw[i])
                i += 1
            if val == "" and chunk and all(re.match(r"^\s+[A-Za-z0-9_-]+:", c) or not c.strip() for c in chunk):
                sub = {}
                for c in chunk:
                    sm = re.match(r"^\s+([A-Za-z0-9_-]+):\s*(.*)$", c)
                    if sm:
                        sub[sm.group(1)] = sm.group(2).strip().strip("\"'")
                data[key] = sub
            else:
                parts = [c.strip() for c in chunk]
                data[key] = ("\n" if val.startswith("|") else " ").join(p for p in parts if p)
        else:
            if len(val) >= 2 and val[0] == val[-1] and val[0] in "\"'":
                val = val[1:-1]
            data[key] = val
    return data, body_lines


def git(path, *args):
    try:
        r = subprocess.run(["git", "-C", str(path), *args], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=60)
        return r.stdout.strip() if r.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired):
        return None


def git_state(path):
    if not (path / ".git").exists():
        top = git(path, "rev-parse", "--show-toplevel")
        return {"own_repo": False, "inside_repo": top}
    st = {"own_repo": True}
    st["remote"] = git(path, "remote", "get-url", "origin")
    st["branch"] = git(path, "branch", "--show-current")
    status = git(path, "status", "--porcelain")
    st["uncommitted"] = len(status.splitlines()) if status else 0
    st["last_commit"] = git(path, "log", "-1", "--format=%ad %h %s", "--date=short")
    counts = git(path, "rev-list", "--left-right", "--count", "@{u}...HEAD")
    if counts:
        behind, ahead = counts.split()
        st["ahead"], st["behind"] = int(ahead), int(behind)
    else:
        st["upstream"] = None
    st["pycache_ignored"] = git(path, "check-ignore", "-q", "--no-index", "__pycache__/x.pyc") is not None
    return st


def walk(root):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for f in filenames:
            yield Path(dirpath) / f


def find_dirs(root, name):
    return [Path(d) / name for d, dirs, _ in os.walk(root) if name in dirs and ".git" not in Path(d).parts]


def size_of(path):
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file())


def skill_record(path):
    rec = {"folder": path.name, "path": str(path)}
    text = (path / "SKILL.md").read_text(encoding="utf-8", errors="replace")
    fm, body_lines = parse_frontmatter(text)
    desc = fm.get("description") or ""
    meta = fm.get("metadata") if isinstance(fm.get("metadata"), dict) else {}
    rec.update({
        "name": fm.get("name"),
        "name_matches_folder": fm.get("name") in (None, path.name),
        "description": desc,
        "description_chars": len(desc),
        "disable_model_invocation": str(fm.get("disable-model-invocation", "")).lower() == "true",
        "user_invocable": fm.get("user-invocable"),
        "argument_hint": fm.get("argument-hint"),
        "version": meta.get("version") or fm.get("version"),
        "updated": meta.get("updated"),
        "body_lines": body_lines,
        "frontmatter_keys": sorted(fm.keys()),
        "frontmatter_problems": frontmatter_problems(text),
    })
    files = list(walk(path))
    rec["files"] = len(files)
    rec["bytes"] = sum(f.stat().st_size for f in files)
    newest = max((f.stat().st_mtime for f in files), default=0)
    rec["newest_file_change"] = datetime.fromtimestamp(newest, timezone.utc).strftime("%Y-%m-%d") if newest else None
    rec["extensions"] = sorted({f.suffix.lower() or f.name for f in files})
    names = {f.name.lower() for f in files}
    rec["has_readme"] = "readme.md" in names
    rec["todo_files"] = [str(f.relative_to(path)) for f in files if re.match(r"(todo|issues|known[-_]issues)\b", f.name.lower())]
    rec["has_evals"] = (path / "evals").is_dir()
    rec["has_python"] = any(f.suffix == ".py" for f in files)
    rec["pycache"] = [{"path": str(p), "bytes": size_of(p)} for p in find_dirs(path, "__pycache__")]
    rec["git"] = git_state(path)
    return rec, files


def python_defs(files):
    defs = set()
    for f in files:
        if f.suffix == ".py":
            for m in re.finditer(r"^def ([A-Za-z_][A-Za-z0-9_]*)\(", f.read_text(encoding="utf-8", errors="replace"), re.M):
                if not m.group(1).startswith("__") and m.group(1) not in ("main",):
                    defs.add(m.group(1))
    return defs


def other_skill_copies(dirs):
    """Live SKILL.md files outside the local skill folders (plugins, app-managed
    folders). Copies under a .trash folder are deleted copies, not duplicates."""
    out = []
    for d in dirs:
        if not d.is_dir():
            continue
        for f in walk(d):
            if ".trash" in f.parts:
                continue
            if f.name == "SKILL.md":
                fm, _ = parse_frontmatter(f.read_text(encoding="utf-8", errors="replace"))
                out.append({"name": fm.get("name") or f.parent.name, "description": fm.get("description") or "", "path": str(f.parent)})
    return out


STOP = set("the a an and or of to for in on with from when use user asks this that skill any into over by as is are be "
           "it its not their them your who what which".split())


def word_overlap(a, b):
    """Jaccard overlap of the content words of two descriptions (0-1)."""
    wa, wb = ({w for w in re.findall(r"[a-z][a-z0-9-]{3,}", t.lower()) if w not in STOP} for t in (a, b))
    return round(len(wa & wb) / len(wa | wb), 2) if wa | wb else 0.0


def norm(name):
    return re.sub(r"^[a-z]{1,4}-", "", (name or "").lower())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("skills_dir", nargs="?", default=str(Path.home() / ".claude" / "skills"))
    ap.add_argument("--exclude", default="", help="comma-separated folder names to leave out")
    ap.add_argument("--plugins-dir", default=str(Path.home() / ".claude" / "plugins"))
    ap.add_argument("--json", help="write full results to this file")
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")

    root = Path(a.skills_dir).expanduser()
    excluded = {x.strip() for x in a.exclude.split(",") if x.strip()}
    skills, non_skill, defs_by_skill = [], [], {}
    for d in sorted(p for p in root.iterdir() if p.is_dir()):
        if d.name in excluded:
            continue
        if (d / "SKILL.md").is_file():
            rec, files = skill_record(d)
            skills.append(rec)
            defs_by_skill[d.name] = python_defs(files)
        else:
            entries = list(d.rglob("*"))
            non_skill.append({"folder": d.name, "path": str(d), "files": sum(1 for e in entries if e.is_file()),
                              "bytes": sum(e.stat().st_size for e in entries if e.is_file()),
                              "top_level": sorted(e.name for e in d.iterdir())[:20]})

    # Cross-skill overlap
    names = [s["folder"] for s in skills]
    for s in skills:
        body = (Path(s["path"]) / "SKILL.md").read_text(encoding="utf-8", errors="replace")
        s["mentions_skills"] = sorted(n for n in names if n != s["folder"] and re.search(r"(?<![\w-])" + re.escape(n) + r"(?![\w-])", body))
    shared = {}
    for sk, defs in defs_by_skill.items():
        for d in defs:
            shared.setdefault(d, []).append(sk)
    shared_defs = {d: sks for d, sks in sorted(shared.items()) if len(sks) > 1}
    similar = []
    for i, x in enumerate(skills):
        for y in skills[i + 1:]:
            r = word_overlap(x["description"], y["description"])
            if r >= 0.12:
                similar.append({"a": x["folder"], "b": y["folder"], "word_overlap": r})

    # Copies elsewhere that may duplicate a local skill
    elsewhere = other_skill_copies([Path(a.plugins_dir).expanduser()] + [Path(n["path"]) for n in non_skill])
    dupes = []
    for s in skills:
        for o in elsewhere:
            same_name = norm(o["name"]) == norm(s["name"] or s["folder"])
            r = difflib.SequenceMatcher(None, s["description"].lower(), o["description"].lower()).ratio()
            if same_name or r >= 0.7:
                dupes.append({"local": s["folder"], "other": o["name"], "other_path": o["path"], "description_similarity": round(r, 2)})

    result = {"skills_dir": str(root), "excluded": sorted(excluded), "skills": skills, "non_skill_folders": non_skill,
              "possible_duplicates": dupes, "similar_descriptions": similar, "shared_python_defs": shared_defs,
              "other_skill_copies": len(elsewhere)}
    if a.json:
        Path(a.json).write_text(json.dumps(result, indent=2), encoding="utf-8")

    print(f"Skills dir: {root}  skills={len(skills)}  non-skill folders={len(non_skill)}  excluded={sorted(excluded) or '-'}")
    print(f"{'folder':34} {'files':>5} {'KB':>6} {'desc':>5} {'body':>5} {'ver':>6} {'updated':>10}  git")
    for s in skills:
        g = s["git"]
        if g["own_repo"]:
            gs = f"repo {g.get('remote') or 'no remote'}"
            if g.get("uncommitted"):
                gs += f" | {g['uncommitted']} uncommitted"
            if g.get("ahead") or g.get("behind"):
                gs += f" | ahead {g.get('ahead', 0)} behind {g.get('behind', 0)}"
            if g.get("upstream", 1) is None:
                gs += " | no upstream"
        else:
            gs = f"inside {g['inside_repo']}" if g.get("inside_repo") else "NOT IN GIT"
        print(f"{s['folder']:34} {s['files']:>5} {s['bytes'] // 1024:>6} {s['description_chars']:>5} {s['body_lines']:>5} "
              f"{str(s['version'] or '-'):>6} {str(s['updated'] or '-'):>10}  {gs}")
    flags = []
    for s in skills:
        for p in s["frontmatter_problems"]:
            flags.append(f"{s['folder']}: FRONTMATTER {p}. Claude Code then loads the skill with empty metadata (no description to trigger on)")
        if not s["name_matches_folder"]:
            flags.append(f"{s['folder']}: frontmatter name '{s['name']}' differs from folder")
        if s["disable_model_invocation"]:
            flags.append(f"{s['folder']}: disable-model-invocation is true (only the user can start it)")
        if s["pycache"]:
            flags.append(f"{s['folder']}: {len(s['pycache'])} __pycache__ folder(s), {sum(p['bytes'] for p in s['pycache']) // 1024} KB")
        if s["todo_files"]:
            flags.append(f"{s['folder']}: open-work files {s['todo_files']}")
    print("\nFlags:" if flags else "\nFlags: none")
    for f in flags:
        print("  - " + f)
    print("\nNon-skill folders:" if non_skill else "\nNon-skill folders: none")
    for n in non_skill:
        print(f"  - {n['folder']}: {n['files']} files, {n['bytes'] // 1024} KB")
    print("\nPossible duplicates elsewhere:" if dupes else "\nPossible duplicates elsewhere: none")
    for d in dupes:
        print(f"  - {d['local']} ~ {d['other']} (desc similarity {d['description_similarity']}) at {d['other_path']}")
    print("\nSimilar descriptions (overlap candidates, word overlap >= 0.12):" if similar else "\nSimilar descriptions: none")
    for s in sorted(similar, key=lambda x: -x["word_overlap"]):
        print(f"  - {s['a']} ~ {s['b']} ({s['word_overlap']})")
    print("\nPython functions defined in more than one skill:" if shared_defs else "\nShared Python functions: none")
    for d, sks in shared_defs.items():
        print(f"  - {d}: {', '.join(sks)}")


if __name__ == "__main__":
    main()
