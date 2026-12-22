"""Audit eligible publication files and all available Git objects without secret output."""
from __future__ import annotations
import argparse
import json
import pathlib
import re
import subprocess
import sys

PATTERNS = {
    "gemini-key": re.compile("A" + r"Q\.[A-Za-z0-9_-]{30,}|AI" + r"za[0-9A-Za-z_-]{30,}"),
    "provider-key": re.compile("sk" + r"-(?:proj-)?[A-Za-z0-9_-]{35,}"),
    "github-token": re.compile("gh" + r"[pousr]_[A-Za-z0-9]{30,}|github" + r"_pat_[A-Za-z0-9_]{30,}"),
    "aws-access-id": re.compile("AK" + r"IA[0-9A-Z]{16}"),
    "private-key": re.compile("-----BEGIN " + r"(?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
}
EXCLUDE = {".git", ".venv", "node_modules", ".next", ".npm-cache", "__pycache__", ".tmp", ".ruff_cache", ".pytest_cache", "test-results", "playwright-report"}
BLOCKED_SUFFIXES = {".pdf", ".docx", ".rar", ".zip", ".7z", ".pt", ".h5", ".wav", ".webm", ".mp4", ".mp3", ".log", ".pem", ".key", ".pyc"}

def git(root, *args, check=True):
    return subprocess.run(["git", "-c", f"safe.directory={root.as_posix()}", *args], cwd=root, capture_output=True, check=check)

def matches(data):
    text=data.decode("utf-8", errors="ignore")
    return [name for name, pattern in PATTERNS.items() if pattern.search(text)]

def audit(root):
    findings=[]
    listed=git(root,"ls-files","--cached","--others","--exclude-standard",check=False)
    paths=[root/p for p in listed.stdout.decode().splitlines()] if listed.returncode==0 else list(root.rglob("*"))
    count=0
    for path in paths:
        rel=path.relative_to(root)
        if not path.is_file() or any(part in EXCLUDE for part in rel.parts): continue
        count+=1
        if path.suffix.lower() in BLOCKED_SUFFIXES or (path.name.startswith('.env') and path.name!='.env.example'):
            findings.append({'location':rel.as_posix(),'kind':'restricted publication artifact'})
        for kind in matches(path.read_bytes()): findings.append({'location':rel.as_posix(),'kind':kind})
    commits=git(root,"rev-list","--all","--count",check=False)
    commit_count=int(commits.stdout.strip() or b'0') if commits.returncode==0 else 0
    objects=git(root,"cat-file","--batch-all-objects","--batch-check=%(objectname) %(objecttype)",check=False)
    object_count=0
    if objects.returncode==0:
        for line in objects.stdout.decode().splitlines():
            oid,kind=line.split()
            if kind not in {'blob','commit','tag'}: continue
            result=git(root,'cat-file',kind,oid)
            object_count+=1
            for match in matches(result.stdout): findings.append({'location':f'git-object:{oid}','kind':match})
    return {'scope':'eligible source plus every available blob/commit/tag, including unreferenced local objects','files_scanned':count,'commits_scanned':commit_count,'git_objects_scanned':object_count,'findings':findings,'status':'pass' if not findings else 'fail','limitations':'Pattern-based scan; manually review screenshots and data provenance. Matched values are never printed.'}

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--repository',type=pathlib.Path,default=pathlib.Path(__file__).resolve().parents[1])
    parser.add_argument('--report',type=pathlib.Path)
    args=parser.parse_args()
    result=audit(args.repository.resolve())
    if args.report:
        args.report.parent.mkdir(parents=True,exist_ok=True)
        args.report.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result,indent=2))
    sys.exit(bool(result['findings']))
