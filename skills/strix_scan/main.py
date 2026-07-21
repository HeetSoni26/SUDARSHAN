import json
import re
import sys
from pathlib import Path


PATTERNS = [
    ("hardcoded_secret", "high", re.compile(r"(?i)(api[_-]?key|secret|token|password)\s*=\s*['\"][^'\"]{8,}['\"]")),
    ("sql_string_format", "high", re.compile(r"(?i)(select|insert|update|delete).*(%s|\.format\(|f['\"])")),
    ("shell_true", "high", re.compile(r"subprocess\.(run|Popen|call|check_output)\([^\n]*shell\s*=\s*True")),
    ("eval_exec", "high", re.compile(r"\b(eval|exec)\s*\(")),
    ("pickle_load", "medium", re.compile(r"\bpickle\.loads?\s*\(")),
    ("weak_hash", "medium", re.compile(r"\b(hashlib\.)?(md5|sha1)\s*\(")),
    ("debug_enabled", "medium", re.compile(r"(?i)debug\\s*=\\s*True")),
    ("insecure_random", "low", re.compile(r"\brandom\.(random|randint|choice)\s*\(")),
]
EXTENSIONS = {".py", ".js", ".ts", ".tsx", ".jsx", ".json", ".yaml", ".yml", ".env", ".txt"}


def safe_path(root: Path, user_path: str | None) -> Path:
    if user_path and any(part.startswith(".") and part != "." for part in Path(user_path).parts):
        raise ValueError("Hidden paths are not accessible.")
    target = (root / (user_path or ".")).resolve()
    if root != target and root not in target.parents:
        raise ValueError("Path escapes the project root.")
    return target


def iter_files(path: Path, max_files: int):
    if path.is_file():
        yield path
        return
    count = 0
    for child in sorted(path.rglob("*")):
        if any(part.startswith(".") for part in child.parts):
            continue
        if count >= max_files:
            return
        if child.is_file() and (child.suffix in EXTENSIONS or child.name == ".env"):
            count += 1
            yield child


def main() -> None:
    data = json.load(sys.stdin)
    args = data.get("args", {})
    root = Path(data.get("context", {}).get("project_root", ".")).resolve()
    max_files = max(1, min(int(args.get("max_files", 200)), 1000))

    try:
        target = safe_path(root, args.get("path") or ".")
    except Exception as exc:
        print(json.dumps({"status": "error", "error": str(exc)}))
        return

    findings = []
    scanned = 0
    for file_path in iter_files(target, max_files):
        scanned += 1
        try:
            text = file_path.read_text(encoding="utf-8", errors="replace")
        except Exception:
            continue
        for line_no, line in enumerate(text.splitlines(), 1):
            for rule, severity, pattern in PATTERNS:
                if pattern.search(line):
                    findings.append(
                        {
                            "file": str(file_path.relative_to(root)),
                            "line": line_no,
                            "rule": rule,
                            "severity": severity,
                            "evidence": line.strip()[:220],
                        }
                    )

    print(json.dumps({"status": "ok", "scanned_files": scanned, "findings": findings}, ensure_ascii=False))


if __name__ == "__main__":
    main()
