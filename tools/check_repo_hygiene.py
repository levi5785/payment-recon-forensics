"""Repository hygiene checker enforcing non-negotiable portfolio standards.

Checks:
1. Zero em dashes (U+2014) in tracked prose, code, ADRs, or git commit messages.
2. Zero AI attribution trailers or tool names in git log.
3. Zero defense guides, interview prep notes, or study material filenames.
4. Valid YAML syntax on all .github/workflows/*.yml files.
5. Exact lowercase repo name in README badge URLs and zero USERNAME placeholders.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO_NAME = "payment-recon-forensics"
EXPECTED_USER = "levi5785"
EM_DASH = "\u2014"

TEXT_EXTENSIONS = {
    ".py",
    ".md",
    ".sql",
    ".sh",
    ".bat",
    ".yml",
    ".yaml",
    ".json",
    ".toml",
    ".txt",
    ".html",
    ".svg",
}
FORBIDDEN_FILENAME_TOKENS = ("defense", "study", "interview", "cheatsheet", "prep-notes")
FORBIDDEN_GIT_PATTERNS = (
    re.compile(r"co-authored-by:", re.IGNORECASE),
    re.compile(r"generated-with:", re.IGNORECASE),
    re.compile(r"\b(claude|chatgpt|openai|gemini|copilot)\b", re.IGNORECASE),
)


def _check_files() -> list[str]:
    errors: list[str] = []
    for path in sorted(ROOT.rglob("*")):
        if ".git" in path.parts or "__pycache__" in path.parts:
            continue
        rel = path.relative_to(ROOT).as_posix()
        lower_name = path.name.lower()
        for token in FORBIDDEN_FILENAME_TOKENS:
            if token in lower_name:
                errors.append(f"Forbidden study/defense filename found: {rel}")

        if not path.is_file():
            continue
        if path.suffix.lower() not in TEXT_EXTENSIONS and path.name not in (
            "Makefile",
            "Dockerfile",
            "LICENSE",
        ):
            continue

        text = path.read_text(encoding="utf-8", errors="replace")
        if EM_DASH in text and rel != "tools/check_repo_hygiene.py":
            errors.append(f"Em dash (U+2014) found in {rel}")

        if rel == "README.md":
            for placeholder in ("YOUR_USERNAME", "USERNAME/", "<username>"):
                if placeholder in text:
                    errors.append(f"Unreplaced placeholder '{placeholder}' in README.md")
            if re.search(r"<div[^>]*align=\"center\"[^>]*>.*?\[!\[", text, re.DOTALL):
                errors.append("Markdown badge syntax inside <div align='center'> in README.md")
            for url in re.findall(r"https://github\.com/[^\s\"'<>)]+", text):
                if "actions/workflows" in url and f"/{EXPECTED_USER}/{REPO_NAME}/" not in url:
                    errors.append(f"Badge/workflow URL repo case mismatch: {url}")

    return errors


def _check_workflows() -> list[str]:
    errors: list[str] = []
    wf_dir = ROOT / ".github" / "workflows"
    if not wf_dir.is_dir():
        return errors
    try:
        import yaml  # type: ignore
    except ImportError:
        yaml = None

    for wf in sorted(wf_dir.glob("*.yml")):
        text = wf.read_text(encoding="utf-8")
        if yaml is not None:
            try:
                parsed = yaml.safe_load(text)
                if not isinstance(parsed, dict) or "jobs" not in parsed:
                    errors.append(f"Workflow {wf.name} missing top-level 'jobs' key")
            except Exception as exc:
                errors.append(f"Invalid YAML in {wf.name}: {exc}")
        elif "jobs:" not in text:
            errors.append(f"Workflow {wf.name} missing 'jobs:' section")
    return errors


def _check_git_history() -> list[str]:
    errors: list[str] = []
    if not (ROOT / ".git").is_dir():
        return errors
    proc = subprocess.run(
        ["git", "log", "--format=%H %an <%ae> %B"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        return errors
    log_text = proc.stdout
    if EM_DASH in log_text:
        errors.append("Em dash (U+2014) found in git commit history")
    for pat in FORBIDDEN_GIT_PATTERNS:
        if pat.search(log_text):
            errors.append(f"Forbidden AI attribution pattern '{pat.pattern}' found in git log")
    return errors


def main() -> int:
    errors = _check_files() + _check_workflows() + _check_git_history()
    if errors:
        for err in errors:
            print(f"HYGIENE FAIL: {err}", file=sys.stderr)
        return 1
    print("Hygiene OK: zero em dashes, zero AI trailers, zero forbidden files, valid workflows.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
