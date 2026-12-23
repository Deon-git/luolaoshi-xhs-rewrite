from __future__ import annotations

import re
from pathlib import Path

TEXT_SUFFIXES = {
    ".py", ".md", ".txt", ".json", ".toml", ".yaml", ".yml", ".ini", ".cfg", ".example"
}

SENSITIVE_PATTERNS = (
    ("macOS user path", re.compile(r"/Users/[^/\s]+/")),
    ("Windows user path", re.compile(r"[A-Za-z]:\\Users\\[^\\\r\n]+\\")),
    ("private key", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")),
    ("OpenAI-like secret", re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b")),
    ("Bearer token", re.compile(r"Bearer\s+[A-Za-z0-9._~+/-]{24,}")),
)


def display_path(path: Path, root: Path | None = None) -> str:
    path = Path(path)
    root = Path(root or Path.cwd())
    try:
        return str(path.resolve().relative_to(root.resolve()))
    except Exception:
        return f"<external>/{path.name}"


def redact_runtime_text(value: object) -> str:
    text = str(value or "")
    text = re.sub(r"/Users/[^/\\s]+/", "<user-path>/", text)
    text = re.sub(r"[A-Za-z]:\\\\Users\\\\[^\\\\\r\n]+\\\\", "<user-path>\\\\", text)
    text = re.sub(r"\bsk-[A-Za-z0-9_-]{12,}\b", "<redacted-key>", text)
    text = re.sub(r"Bearer\\s+[A-Za-z0-9._~+/-]{12,}", "Bearer <redacted>", text)
    return text


def scan_repository(root: Path) -> list[str]:
    root = Path(root).resolve()
    findings: list[str] = []
    ignored_parts = {".git", "__pycache__", "outputs", "runs", "logs", ".venv", "venv"}

    scanner_file = Path(__file__).resolve()
    for path in root.rglob("*"):
        if not path.is_file() or any(part in ignored_parts for part in path.parts):
            continue
        if path.resolve() == scanner_file:
            continue
        if path.name == ".env" or (path.suffix.lower() not in TEXT_SUFFIXES and path.name != ".env.example"):
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except Exception:
            continue
        for label, pattern in SENSITIVE_PATTERNS:
            if pattern.search(text):
                findings.append(f"{display_path(path, root)}: suspected {label}")
    return sorted(set(findings))
