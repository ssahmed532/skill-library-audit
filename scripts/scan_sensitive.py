#!/usr/bin/env python3
"""Scan a folder for secrets and internal details before it is pushed.
Read-only; standard library only. Matched values are masked in the output,
so the scan itself never repeats a secret.

Usage:
  python scan_sensitive.py DIR [DIR ...]

Exit code 1 if any "secret" finding exists, else 0. "internal" findings
(private IPs, GUIDs, email addresses, internal-looking hosts) are not
secrets, but they need a person's review before a repo is made public.
"""
import os
import re
import sys
from pathlib import Path

SKIP_DIRS = {".git", "__pycache__", "node_modules", ".venv", "venv"}
MAX_BYTES = 2_000_000

PATTERNS = [
    ("secret", "private key block", r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    ("secret", "AWS access key id", r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),
    ("secret", "GitHub token", r"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,})\b"),
    ("secret", "Slack token", r"\bxox[abposr]-[A-Za-z0-9-]{10,}"),
    ("secret", "Anthropic/OpenAI-style API key", r"\bsk-(?:ant-)?[A-Za-z0-9_-]{20,}"),
    ("secret", "Google API key", r"\bAIza[0-9A-Za-z_-]{35}\b"),
    ("secret", "JWT", r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"),
    ("secret", "connection string with password", r"(?i)\b(?:password|pwd)\s*=\s*[^;\s'\"]{4,}"),
    ("secret", "storage account key", r"(?i)AccountKey\s*=\s*[A-Za-z0-9+/=]{20,}"),
    ("secret", "SAS signature", r"(?i)[?&]sig=[A-Za-z0-9%+/=]{20,}"),
    ("secret", "credential in URL", r"\b[a-z][a-z0-9+.-]*://[^/\s:@]+:[^/\s@]{3,}@"),
    ("secret", "assigned secret value", r"(?i)\b(?:api[_-]?key|secret|token|passwd|password|client[_-]?secret)\b\s*[:=]\s*['\"][^'\"\s]{8,}['\"]"),
    ("internal", "private IPv4 address", r"\b(?:10\.\d{1,3}|192\.168|172\.(?:1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}\b"),
    ("internal", "public IPv4 address", r"\b(?!(?:10|127|0|255)\.)(?!192\.168\.)(?!172\.(?:1[6-9]|2\d|3[01])\.)(?:\d{1,3}\.){3}\d{1,3}\b(?!\.\d)"),
    ("internal", "GUID (subscription, tenant or resource id?)", r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b"),
    ("internal", "email address", r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
    ("internal", "internal-looking hostname", r"(?i)\b[a-z0-9-]+(?:\.[a-z0-9-]+)*\.(?:internal|local|corp|lan|intranet)\b"),
]
COMPILED = [(cat, label, re.compile(rx)) for cat, label, rx in PATTERNS]
PLACEHOLDER = re.compile(r"(?i)example|placeholder|your[-_]|<[^>]+>|x{4,}|\*{3,}|0{8}-0{4}")


def mask(s):
    s = s.strip()
    return s[:4] + "…" + f"({len(s)} chars)" if len(s) > 6 else "…"


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(2)
    secrets = internal = 0
    for root in sys.argv[1:]:
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
            for fn in filenames:
                p = Path(dirpath) / fn
                try:
                    if p.stat().st_size > MAX_BYTES:
                        print(f"skipped (over {MAX_BYTES // 1_000_000} MB): {p}")
                        continue
                    data = p.read_bytes()
                except OSError:
                    continue
                if b"\0" in data[:4096]:
                    continue  # binary
                for n, line in enumerate(data.decode("utf-8", errors="replace").splitlines(), 1):
                    for cat, label, rx in COMPILED:
                        for m in rx.finditer(line):
                            if PLACEHOLDER.search(m.group(0)):
                                continue
                            if cat == "secret":
                                secrets += 1
                            else:
                                internal += 1
                            print(f"{cat:8} {label:42} {p}:{n}  {mask(m.group(0))}")
    print(f"\nsecret findings: {secrets}   internal findings: {internal}")
    sys.exit(1 if secrets else 0)


if __name__ == "__main__":
    main()
