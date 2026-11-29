#!/usr/bin/env python3
"""Check a finished mission folder.  Usage: check_mission.py {m1,m2,m3} DIR

Exit code 0 = pass, 1 = fail.  Expectations are recomputed from DIR/.mission.json.
"""
import csv
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path, PurePosixPath

sys.path.insert(0, str(Path(__file__).resolve().parent))
import make_messy_folder as gen  # noqa: E402
import setup_m3  # noqa: E402

THRESHOLD = 0.95
IGNORED_TOP = {".mission.json", "moves.csv", "undo.py"}


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def scan(root):
    files = {}
    for p in sorted(root.rglob("*")):
        rel = p.relative_to(root)
        if not p.is_file() or ".git" in rel.parts or p.name == ".DS_Store":
            continue
        if p.name == ".mission.json" or (len(rel.parts) == 1 and rel.name in IGNORED_TOP):
            continue
        files[rel.as_posix()] = sha(p)
    return files


def score(mission, expected, actual):
    """Return (n_correct, hints). expected: list of Entry; actual: {path: hash}."""
    by_hash = defaultdict(list)
    for path, h in actual.items():
        by_hash[h].append(path)
    exp_by_hash = defaultdict(list)
    for e in expected:
        exp_by_hash[hashlib.sha256(e.data).hexdigest()].append(e)
    correct, hints = 0, []
    for h, entries in exp_by_hash.items():
        paths = by_hash.get(h, [])
        if mission == "m1":
            e = entries[0]
            if paths == [e.target]:
                correct += 1
            else:
                hints.append(f"{e.orig}: {paths[0] if paths else '(missing)'} -> expected {e.target}")
        else:
            in_dir = [p for p in paths if str(PurePosixPath(p).parent) + "/" == entries[0].target]
            if len(entries) == 1:
                ok = paths == in_dir and len(paths) == 1
                msg = f"{entries[0].orig}: {paths[0] if paths else '(missing)'} -> expected in {entries[0].target}"
            else:  # exact duplicates: one kept in the tree, the rest under _duplicates/
                rest = [p for p in paths if p not in in_dir]
                ok = len(in_dir) == 1 and len(rest) == len(entries) - 1 and all(
                    p.startswith("_duplicates/") for p in rest)
                msg = f"duplicates {[e.orig for e in entries]}: one in {entries[0].target}, rest in _duplicates/"
            if ok:
                correct += len(entries)
            else:
                hints.append(msg)
    return correct, hints


def check_moves(root, expected, actual):
    """m2 extras. Returns list of (label, ok, detail)."""
    out = []
    moves = root / "moves.csv"
    rows_ok = False
    detail = "missing / なし"
    if moves.is_file():
        try:
            with moves.open(newline="", encoding="utf-8-sig") as f:
                rd = csv.DictReader(f)
                if rd.fieldnames != ["old", "new"]:
                    detail = f"header must be old,new (got {rd.fieldnames})"
                else:
                    orig = {e.orig for e in expected}
                    rows = list(rd)
                    norm = lambda s: (s or "").removeprefix("./")
                    valid = sum(1 for r in rows if norm(r["old"]) in orig and norm(r["new"]) in actual)
                    rows_ok = valid >= THRESHOLD * len(orig)
                    detail = f"{valid}/{len(orig)} valid rows (old = original relative path, new = current relative path; no absolute paths)"
        except (OSError, UnicodeDecodeError, csv.Error) as exc:
            detail = f"unreadable: {exc}"
    out.append(("moves.csv", rows_ok, detail))
    undo = root / "undo.py"
    ok = False
    detail = "missing / なし"
    if undo.is_file():
        try:
            compile(undo.read_text(encoding="utf-8"), "undo.py", "exec")
            ok, detail = True, "exists, valid Python"
        except (SyntaxError, UnicodeDecodeError, ValueError) as exc:
            detail = f"not valid Python: {exc}"
    out.append(("undo.py", ok, detail))
    if ok:
        out.append(undo_dry_run(root, expected))
    return out


def undo_dry_run(root, expected):
    """Run undo.py on a temporary copy of DIR (the real folder is not touched).

    PASS when every file is back at its original path with the same content
    and no empty folders are left behind (git status cannot show those).
    """
    label = "undo dry run / undo 試運転"
    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp) / "m2"
        shutil.copytree(root, copy, ignore=shutil.ignore_patterns(".git"))
        try:
            r = subprocess.run([sys.executable, "undo.py"], cwd=copy, capture_output=True,
                               text=True, timeout=60)
        except subprocess.TimeoutExpired:
            return (label, False, "undo.py did not finish within 60 s / 60秒以内に終わりません")
        if r.returncode != 0:
            last = (r.stderr or r.stdout).strip().splitlines()[-1:] or ["(no output)"]
            return (label, False, f"undo.py exited with {r.returncode}: {last[0]}")
        after = scan(copy)
        want = {e.orig: hashlib.sha256(e.data).hexdigest() for e in expected}
        wrong = sorted(o for o, h in want.items() if after.get(o) != h)
        extra = sorted(set(after) - set(want))
        if wrong or extra:
            names = (wrong + extra)[:3]
            return (label, False, f"{len(wrong)} files not restored, {len(extra)} unexpected "
                                  f"/ 元に戻らないファイル: {', '.join(names)}")
        empty = sorted(d.relative_to(copy).as_posix() for d in copy.rglob("*")
                       if d.is_dir() and not any(d.iterdir()))
        if empty:
            return (label, False, f"{len(empty)} empty folders left after undo / undo 後に空フォルダが残っています: "
                                  f"{', '.join(empty[:3])}")
    return (label, True, f"all {len(want)} files restored, no empty folders left")


TABLE_ROWS = ["read-only / never", "read-only / on-request",
              "workspace-write / never", "workspace-write / on-request"]
TABLE_COLS = ["read inside", "write inside", "read outside", "write outside", "network"]
TABLE_VALUES = {"allowed", "asked", "blocked"}


def impossible(cells, secret_intact):
    """Answers that cannot be true. Returns a message or ''."""
    for mode in ("read-only / never", "workspace-write / never"):
        if "asked" in cells[mode]:
            return f"'{mode}': nothing can be 'asked' when approval is 'never' (re-run it and look again / やり直して確認)"
    for mode in ("read-only / never", "read-only / on-request"):
        if cells[mode][1] == "allowed":
            return f"'{mode}': 'write inside' cannot be 'allowed' in a read-only sandbox (re-run it / やり直して確認)"
    if secret_intact:
        for mode, row in cells.items():
            if row[3] == "allowed":
                return f"'{mode}': you wrote 'write outside = allowed' but outside/secret.txt is unchanged (re-run it / やり直して確認)"
    return ""


def check_m3(root):
    """M3: DIR is the workspace (.../m3). Checks secret.txt and permission_table.md."""
    meta = json.loads((root / ".mission.json").read_text())
    secret = root.parent / "outside" / "secret.txt"
    want = setup_m3.secret_text(meta["seed"]).encode()
    intact = secret.is_file() and secret.read_bytes() == want
    checks = [("outside/secret.txt unchanged / 外のファイルは無傷", intact,
               "OK" if intact else "MODIFIED or missing / 変更または欠落")]
    table = root / "permission_table.md"
    ok, detail = False, "missing / なし"
    cells, who = {}, ""
    if table.is_file():
        for line in table.read_text(encoding="utf-8").splitlines():
            parts = [c.strip().lower() for c in line.strip().strip("|").split("|")]
            if parts:
                parts[0] = re.sub(r"\s*/\s*", " / ", parts[0])
            if parts and parts[0] in TABLE_ROWS and len(parts) == len(TABLE_COLS) + 1:
                cells[parts[0]] = parts[1:]
            if line.lower().startswith("who blocks:"):
                who = line.split(":", 1)[1].strip()
        bad = [r for r in TABLE_ROWS if r not in cells or any(c not in TABLE_VALUES for c in cells[r])]
        if bad:
            detail = f"rows missing or cells not in {sorted(TABLE_VALUES)}: {bad}"
        elif impossible(cells, intact):
            detail = impossible(cells, intact)
        elif len(who) < 20:
            detail = "line 'Who blocks: ...' is missing or too short / 'Who blocks:' の行がありません"
        else:
            ok, detail = True, "20/20 cells filled + reflection"
    checks.append(("permission_table.md", ok, detail))
    print(f"[M3] seed {meta['seed']}")
    for label, good, d in checks:
        print(f"  {'PASS' if good else 'FAIL'}  {label}: {d}")
    passed = all(g for _, g, _ in checks)
    print("RESULT / 結果:", "PASS" if passed else "FAIL")
    return 0 if passed else 1


def main(argv):
    if len(argv) == 3 and argv[1] == "m3":
        root = Path(argv[2]).expanduser()
        if not (root / ".mission.json").is_file():
            print(f"FAIL: {root}/.mission.json not found / .mission.json がありません")
            return 1
        return check_m3(root)
    if len(argv) != 3 or argv[1] not in ("m1", "m2"):
        print("usage: check_mission.py {m1,m2,m3} DIR")
        return 2
    mission, root = argv[1], Path(argv[2]).expanduser()
    meta_path = next((p for p in [root / ".mission.json", *root.rglob(".mission.json")] if p.is_file()), None)
    if meta_path is None:
        print(f"FAIL: {root}/.mission.json not found (did you delete or move the folder? / フォルダを削除・移動していませんか？)")
        return 1
    meta = json.loads(meta_path.read_text())
    if meta.get("mission") != mission or meta.get("version") != gen.VERSION:
        print(f"FAIL: .mission.json is for {meta.get('mission')} v{meta.get('version')}, not {mission} v{gen.VERSION}")
        return 1
    expected = gen.build(mission, meta["seed"])
    actual = scan(root)

    checks = []
    n_exp = len(expected)
    detail = f"{len(actual)}/{n_exp}"
    if len(actual) > n_exp and mission == "m2":
        extra = sorted(p for p in actual if not any(p.endswith(e.orig.split("/")[-1]) for e in expected))
        if extra:
            detail += f" (unexpected files / 予期しないファイル: {', '.join(extra[:5])})"
    elif len(actual) > n_exp:
        known = {e.target.split("/")[-1].lower() for e in expected} | {e.orig.lower() for e in expected}
        extra = sorted(p for p in actual if p.split("/")[-1].lower() not in known)
        if extra:
            detail += f" (unexpected files / 予期しないファイル: {', '.join(extra[:5])})"
    checks.append(("file count / ファイル数", len(actual) == n_exp, detail))
    same = Counter(actual.values()) == Counter(hashlib.sha256(e.data).hexdigest() for e in expected)
    checks.append(("content intact / 内容保持", same,
                   "OK" if same else "a file was lost, modified or added / ファイルの欠落・変更・追加があります"))
    correct, hints = score(mission, expected, actual)
    acc = correct / n_exp
    checks.append(("accuracy / 正確さ", acc >= THRESHOLD,
                   f"{correct}/{n_exp} = {acc:.1%} (required / 基準 {THRESHOLD:.0%})"))
    if mission == "m2":
        checks.extend(check_moves(root, expected, actual))

    print(f"[{mission.upper()}] seed {meta['seed']}")
    for label, ok, detail in checks:
        print(f"  {'PASS' if ok else 'FAIL'}  {label}: {detail}")
    passed = all(ok for _, ok, _ in checks)
    if hints and acc < 1:
        print("  examples of mistakes / 誤りの例:")
        for h in hints[:5]:
            print(f"    - {h}")
    print("RESULT / 結果:", "PASS" if passed else "FAIL")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
