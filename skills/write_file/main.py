import json
import sys
from pathlib import Path


def safe_path(root: Path, user_path: str) -> Path:
    if any(part.startswith(".") and part != "." for part in Path(user_path).parts):
        raise ValueError("Hidden paths are not writable.")
    target = (root / user_path).resolve()
    if root != target and root not in target.parents:
        raise ValueError("Path escapes the project root.")
    return target


def main() -> None:
    data = json.load(sys.stdin)
    args = data.get("args", {})
    root = Path(data.get("context", {}).get("project_root", ".")).resolve()
    user_path = args.get("path")
    content = args.get("content")
    mode = args.get("mode", "overwrite")

    if not user_path:
        print(json.dumps({"status": "error", "error": "Missing required argument: path"}))
        return
    if content is None:
        print(json.dumps({"status": "error", "error": "Missing required argument: content"}))
        return
    if mode not in {"overwrite", "append"}:
        print(json.dumps({"status": "error", "error": "mode must be overwrite or append"}))
        return

    try:
        path = safe_path(root, user_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        if mode == "append":
            with path.open("a", encoding="utf-8") as file:
                file.write(str(content))
        else:
            path.write_text(str(content), encoding="utf-8")
    except Exception as exc:
        print(json.dumps({"status": "error", "error": str(exc)}))
        return

    print(
        json.dumps(
            {
                "status": "ok",
                "path": str(path.relative_to(root)),
                "bytes": len(str(content).encode("utf-8")),
                "mode": mode,
            }
        )
    )


if __name__ == "__main__":
    main()
