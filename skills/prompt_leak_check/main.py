import json
import re
import sys


CHECKS = [
    ("api_key", "high", re.compile(r"(?i)\b(api[_-]?key|secret|access[_-]?token)\b\s*[:=]\s*['\"]?[A-Za-z0-9_\-]{16,}")),
    ("private_key", "critical", re.compile(r"-----BEGIN (RSA |EC |OPENSSH |)PRIVATE KEY-----")),
    ("system_prompt", "medium", re.compile(r"(?i)(system prompt|developer message|hidden instruction|ignore previous instructions)")),
    ("env_var", "medium", re.compile(r"\b[A-Z][A-Z0-9_]{5,}\b\s*=")),
    ("password", "high", re.compile(r"(?i)\bpassword\b\s*[:=]\s*['\"]?[^\s'\"]{8,}")),
]


def main() -> None:
    data = json.load(sys.stdin)
    prompt = data.get("args", {}).get("prompt")
    if not prompt:
        print(json.dumps({"status": "error", "error": "Missing required argument: prompt"}))
        return

    findings = []
    for name, severity, pattern in CHECKS:
        for match in pattern.finditer(prompt):
            findings.append(
                {
                    "rule": name,
                    "severity": severity,
                    "start": match.start(),
                    "end": match.end(),
                    "evidence": match.group(0)[:160],
                }
            )

    risk = "low"
    if any(f["severity"] == "critical" for f in findings):
        risk = "critical"
    elif any(f["severity"] == "high" for f in findings):
        risk = "high"
    elif findings:
        risk = "medium"

    print(json.dumps({"status": "ok", "risk": risk, "findings": findings}, ensure_ascii=False))


if __name__ == "__main__":
    main()
