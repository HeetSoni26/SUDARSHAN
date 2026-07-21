import json
import sys
from pathlib import Path


def safe_path(root: Path, user_path: str | None) -> Path:
    if user_path and any(part.startswith(".") and part != "." for part in Path(user_path).parts):
        raise ValueError("Hidden paths are not accessible.")
    target = (root / (user_path or ".")).resolve()
    if root != target and root not in target.parents:
        raise ValueError("Path escapes the project root.")
    return target


def main() -> None:
    data = json.load(sys.stdin)
    args = data.get("args", {})
    root = Path(data.get("context", {}).get("project_root", ".")).resolve()
    path = safe_path(root, args.get("path") or ".")
    recursive = bool(args.get("recursive", False))
    max_entries = int(args.get("max_entries", 200))

    if not path.exists():
        print(json.dumps({"status": "error", "error": f"Path not found: {args.get('path')}"}))
        return
    if not path.is_dir():
        print(json.dumps({"status": "error", "error": "Path is not a directory."}))
        return

    iterator = path.rglob("*") if recursive else path.iterdir()
    entries = []
    for child in sorted(iterator, key=lambda p: str(p.relative_to(root))):
        if any(part.startswith(".") for part in child.relative_to(root).parts):
            continue
        if len(entries) >= max_entries:
            break
        rel = str(child.relative_to(root))
        entries.append({"path": rel, "type": "dir" if child.is_dir() else "file"})

    print(json.dumps({"status": "ok", "output": entries, "truncated": len(entries) >= max_entries}))


if __name__ == "__main__":
    main()
