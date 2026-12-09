"""Security checks: ``make security`` (also run by the /security-check skill and CI).

1. gitleaks over the working tree (skipped with a note if gitleaks is not installed)
2. Python dependency audit: ``uv audit`` if available, else pip-audit
3. ``npm audit --audit-level=high`` for web/
4. Template scan over infra/*.yaml: IAM ``Action: "*"``, service-wide ``svc:*`` on Allow,
   ``Resource: "*"`` on Allow, public bucket settings and always-on resource types

Exit code 1 if any check fails.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

ALWAYS_ON = (
    "AWS::EC2::VPC",
    "AWS::EC2::NatGateway",
    "AWS::EC2::Instance",
    "AWS::RDS::",
    "AWS::OpenSearchService::",
    "AWS::Elasticsearch::",
    "AWS::ECS::",
    "AWS::ElastiCache::",
    "AWS::WAFv2::",
    "ProvisionedConcurrencyConfig",
)


def run(name: str, cmd: list[str], *, cwd: Path = ROOT) -> bool:
    print(f"\n== {name}: {' '.join(cmd)}", flush=True)
    return subprocess.run(cmd, cwd=cwd, check=False).returncode == 0


def gitleaks() -> bool:
    exe = shutil.which("gitleaks")
    if exe is None:
        print("\n== gitleaks: not installed, skipped (https://github.com/gitleaks/gitleaks)")
        return True
    return run("gitleaks", [exe, "detect", "--no-git", "--source", ".", "--redact", "-v"])


def python_audit() -> bool:
    uv = shutil.which("uv") or "uv"
    probe = subprocess.run([uv, "audit", "--help"], capture_output=True, check=False)
    if probe.returncode == 0:
        return run("uv audit (preview)", [uv, "audit", "--preview"])
    return run("pip-audit", [uv, "run", "pip-audit", "--progress-spinner", "off"])


def npm_audit() -> bool:
    npm = shutil.which("npm")
    if npm is None or not (ROOT / "web" / "package-lock.json").exists():
        print("\n== npm audit: npm or web/package-lock.json missing, skipped")
        return True
    return run("npm audit", [npm, "audit", "--audit-level=high", "--omit=dev"], cwd=ROOT / "web")


def _statements(text: str) -> list[str]:
    """Split a template into IAM statement-ish blocks (starting at 'Effect:')."""
    return re.split(r"\n\s*-?\s*(?=Sid:|Effect:)", text)


def _iam_problems(name: str, text: str) -> list[str]:
    problems: list[str] = []
    for block in _statements(text):
        if not re.search(r"Effect:\s*Allow", block):
            continue
        if re.search(r"Action:\s*\[?\s*['\"]?\*['\"]?", block):
            problems.append(f"{name}: Allow with Action '*'")
        if re.search(r"Action:.*\b[a-z0-9-]+:\*(?![\w-])", block):
            problems.append(f"{name}: Allow with a service-wide action ({block[:60]!r})")
        if re.search(r"Resource:\s*['\"]\*['\"]", block):
            problems.append(f"{name}: Allow with Resource '*'")
    return problems


def _bucket_problems(name: str, text: str) -> list[str]:
    flags = ("BlockPublicAcls", "BlockPublicPolicy", "IgnorePublicAcls", "RestrictPublicBuckets")
    problems = [f"{name}: {f} is false" for f in flags if re.search(rf"{f}:\s*false", text)]
    if re.search(r"PublicRead|AccessControl:\s*Public", text):
        problems.append(f"{name}: public bucket ACL")
    return problems


def template_scan() -> bool:
    print("\n== template scan: infra/*.yaml")
    problems: list[str] = []
    for path in sorted((ROOT / "infra").glob("*.yaml")):
        text = path.read_text(encoding="utf-8")
        problems += [f"{path.name}: always-on resource {r}" for r in ALWAYS_ON if r in text]
        problems += _iam_problems(path.name, text)
        problems += _bucket_problems(path.name, text)
    for p in problems:
        print(f"  FAIL {p}")
    if not problems:
        print("  ok: no IAM wildcards, public buckets or always-on resources")
    return not problems


def main() -> int:
    results = {
        "gitleaks": gitleaks(),
        "python audit": python_audit(),
        "npm audit": npm_audit(),
        "templates": template_scan(),
    }
    print("\nsummary: " + ", ".join(f"{k} {'ok' if v else 'FAIL'}" for k, v in results.items()))
    return 0 if all(results.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
