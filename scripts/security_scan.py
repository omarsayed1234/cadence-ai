"""Scan publication candidates without printing potential secrets."""

import pathlib, re, json, subprocess, sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
EXCLUDE = {
    ".git",
    ".venv",
    "node_modules",
    ".next",
    ".npm-cache",
    "__pycache__",
    "test-results",
    "playwright-report",
    "models",
    ".tmp",
    ".ruff_cache",
}
PATTERNS = [
    re.compile("A" + r"Q\.[A-Za-z0-9_-]{30,}"),
    re.compile("AI" + "za[0-9A-Za-z_-]{30,}"),
    re.compile("sk" + "-(?:proj-)?[A-Za-z0-9_-]{35,}"),
    re.compile("gh" + "[pousr]_[A-Za-z0-9]{30,}"),
]
errors = []
count = 0
try:
    result = subprocess.run(
        [
            "git",
            "-c",
            f"safe.directory={ROOT.as_posix()}",
            "ls-files",
            "--cached",
            "--others",
            "--exclude-standard",
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    candidates = [ROOT / p for p in result.stdout.splitlines()]
except (subprocess.CalledProcessError, FileNotFoundError):
    candidates = list(ROOT.rglob("*"))
for p in candidates:
    if not p.is_file() or any(x in EXCLUDE for x in p.relative_to(ROOT).parts):
        continue
    if p.suffix.lower() in {".pt", ".h5", ".rar", ".zip"}:
        errors.append((str(p.relative_to(ROOT)), "restricted artifact"))
        continue
    if p.name.startswith(".env") and p.name != ".env.example":
        errors.append((str(p.relative_to(ROOT)), "environment file"))
        continue
    if p.suffix.lower() in {".png", ".jpg", ".pdf"}:
        continue
    text = p.read_text(encoding="utf-8-sig", errors="ignore")
    count += 1
    if any(pattern.search(text) for pattern in PATTERNS):
        errors.append((str(p.relative_to(ROOT)), "possible credential"))
    if p.parent.name == "examples" and p.suffix == ".json":
        if json.loads(text).get("synthetic_demo") is not True:
            errors.append((str(p.relative_to(ROOT)), "unlabeled example"))
report = {
    "files_scanned": count,
    "findings": [{"file": p, "reason": r} for p, r in errors],
    "status": "pass" if not errors else "fail",
}
(ROOT / "docs/security-scan.json").write_text(
    json.dumps(report, indent=2), encoding="utf8"
)
print(json.dumps(report, indent=2))
sys.exit(bool(errors))
