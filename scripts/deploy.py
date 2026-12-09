"""Build and deploy the AWS stacks (docs/DEPLOYMENT.md). Used by the Makefile and /deploy.

    python scripts/deploy.py build     --env dev    # arm64 Lambda package, no Docker
    python scripts/deploy.py preflight --env dev    # profile, account, region, git, templates
    python scripts/deploy.py data      --env dev    # wiki-dev-data  (DynamoDB, S3, S3 Vectors)
    python scripts/deploy.py app       --env dev    # wiki-dev-app   (Lambdas, API, Cognito, CDN)
    python scripts/deploy.py web       --env dev    # upload web/dist + config.json, invalidate
    python scripts/deploy.py all       --env dev    # data -> build -> app -> web -> smoke
    python scripts/deploy.py smoke     --env dev    # read-only checks against the environment
    python scripts/deploy.py logs      --env dev --fn api|indexer|authorizer

Every step that changes AWS prints what it will do, shows the CloudFormation change set and
asks for confirmation. ``--yes`` skips the prompts for dev only; prod always asks.
Only the ``wiki-personal`` profile in ap-south-1 is ever used.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess

import _aws
from _aws import PROFILE, REGION, ROOT, confirm, fail, stack_name, stack_outputs

PACKAGE = ROOT / ".aws-sam" / "package"
REQUIREMENTS = ROOT / ".aws-sam" / "requirements.txt"
SAMCONFIG = ROOT / "infra" / "samconfig.toml"
TEMPLATES = {"data": ROOT / "infra" / "data.yaml", "app": ROOT / "infra" / "app.yaml"}
WEB_DIST = ROOT / "web" / "dist"
PLACEHOLDER_EMAIL = "you@example.com"
FUNCTIONS = ("api", "indexer", "authorizer")


def tool(name: str) -> str:
    path = shutil.which(name)
    if path is None:
        fail(f"{name} not found on PATH (see docs/DEPLOYMENT.md, step 2)")
    return str(path)


def run(
    cmd: list[str], *, check: bool = True, capture: bool = False
) -> subprocess.CompletedProcess[str]:
    print("+ " + " ".join(cmd), flush=True)
    env = dict(os.environ, SAM_CLI_TELEMETRY="0", AWS_PROFILE=PROFILE, AWS_REGION=REGION)
    return subprocess.run(cmd, check=check, text=True, capture_output=capture, env=env, cwd=ROOT)


def aws(*args: str, capture: bool = True) -> str:
    out = run([tool("aws"), *args, "--profile", PROFILE, "--region", REGION], capture=capture)
    return out.stdout or ""


# ---------------------------------------------------------------- build
def build(_: argparse.Namespace) -> None:
    """Install Linux arm64 wheels (glibc 2.34 = Amazon Linux 2023, the python3.12 runtime) for Python 3.12 into .aws-sam/package and copy app/ next to
    them. uv resolves for the target platform, so this works on Windows without Docker."""
    uv = tool("uv")
    if PACKAGE.exists():
        shutil.rmtree(PACKAGE)
    PACKAGE.mkdir(parents=True)
    run(
        [
            uv, "export", "--frozen", "--no-dev", "--extra", "aws", "--no-hashes",
            "--no-emit-project", "--format", "requirements-txt", "-o", str(REQUIREMENTS),
        ]
    )  # fmt: skip
    run(
        [
            uv, "pip", "install", "--target", str(PACKAGE), "--requirement", str(REQUIREMENTS),
            "--python-platform", "aarch64-manylinux_2_34", "--python-version", "3.12",
            "--only-binary", ":all:", "--no-compile",
        ]
    )  # fmt: skip
    shutil.copytree(
        ROOT / "app", PACKAGE / "app", ignore=shutil.ignore_patterns("__pycache__", "*.pyc")
    )
    for junk in PACKAGE.rglob("__pycache__"):
        shutil.rmtree(junk, ignore_errors=True)
    size = sum(f.stat().st_size for f in PACKAGE.rglob("*") if f.is_file())
    print(f"built {PACKAGE} ({size / 1_000_000:.1f} MB unzipped; Lambda limit 250 MB)")


# ---------------------------------------------------------------- preflight
def preflight(args: argparse.Namespace) -> None:
    _aws.require_profile()
    ident = json.loads(aws("sts", "get-caller-identity", "--output", "json"))
    print(f"account {ident['Account']} as {ident['Arn']} (profile {PROFILE}, region {REGION})")
    config = SAMCONFIG.read_text(encoding="utf-8")
    if PLACEHOLDER_EMAIL in config:
        fail(f"replace {PLACEHOLDER_EMAIL} in infra/samconfig.toml first (step 4)")
    dirty = run(["git", "status", "--porcelain"], capture=True, check=False).stdout.strip()
    if dirty:
        message = "the git working tree has uncommitted changes"
        if args.env == "prod":
            fail(message + ": prod deploys only from a clean, tagged tree")
        print(f"warning: {message}")
    run([tool("uv"), "run", "cfn-lint", *map(str, TEMPLATES.values())])
    for template in TEMPLATES.values():
        run([tool("sam"), "validate", "--lint", "-t", str(template), "--region", REGION])
    if args.tests:
        run([tool("uv"), "run", "pytest", "-q"])
    profiles = aws("bedrock", "list-inference-profiles", "--output", "json")
    if "apac.amazon.nova-lite-v1:0" not in profiles:
        print("warning: the apac Nova Lite inference profile is not visible (step 3)")
    print("preflight ok")


# ---------------------------------------------------------------- stacks
def _sam_deploy(env: str, part: str, yes: bool) -> None:
    template = TEMPLATES[part]
    confirm(
        f"About to deploy stack {stack_name(env, part)} from {template.relative_to(ROOT)} "
        f"to account profile {PROFILE} in {REGION}. The change set is shown next.",
        env=env,
        yes=yes,
    )
    cmd = [
        tool("sam"), "deploy", "--template-file", str(template), "--config-file", str(SAMCONFIG),
        "--config-env", f"{env}-{part}", "--profile", PROFILE, "--region", REGION,
        "--no-fail-on-empty-changeset",
    ]  # fmt: skip
    # The change set is always printed; prod (and dev without --yes) asks before executing it.
    cmd.append("--no-confirm-changeset" if yes and env != "prod" else "--confirm-changeset")
    run(cmd)


def data(args: argparse.Namespace) -> None:
    _aws.require_profile()
    _sam_deploy(args.env, "data", args.yes)


def app(args: argparse.Namespace) -> None:
    _aws.require_profile()
    if not (PACKAGE / "app" / "lambda_api.py").exists():
        build(args)
    _sam_deploy(args.env, "app", args.yes)


# ---------------------------------------------------------------- web
def web(args: argparse.Namespace) -> None:
    _aws.require_profile()
    if args.build or not (WEB_DIST / "index.html").exists():
        run([tool("npm"), "--prefix", "web", "run", "build"])
    out = stack_outputs(args.env, "app")
    config = {
        "auth": "cognito",
        "cognitoDomain": out["CognitoDomain"],
        "cognitoClientId": out["UserPoolClientId"],
    }
    (WEB_DIST / "config.json").write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
    bucket = out["SiteBucket"]
    confirm(
        f"About to upload web/dist to s3://{bucket} (deleting files no longer in the build) "
        f"and invalidate CloudFront distribution {out['DistributionId']}.",
        env=args.env,
        yes=args.yes,
    )
    target = f"s3://{bucket}"
    aws(
        "s3", "sync", str(WEB_DIST), target, "--delete", "--exclude", "index.html",
        "--exclude", "config.json", "--cache-control", "public,max-age=31536000,immutable",
        capture=False,
    )  # fmt: skip
    for name in ("index.html", "config.json"):
        aws(
            "s3", "cp", str(WEB_DIST / name), f"{target}/{name}", "--cache-control", "no-cache",
            capture=False,
        )  # fmt: skip
    aws(
        "cloudfront", "create-invalidation", "--distribution-id", out["DistributionId"],
        "--paths", "/index.html", "/config.json", "/",
    )  # fmt: skip
    print(f"web deployed: {out['SiteUrl']}")


# ---------------------------------------------------------------- smoke
def smoke(args: argparse.Namespace) -> None:
    import httpx

    _aws.require_profile()
    site = stack_outputs(args.env, "app")["SiteUrl"]
    failures: list[str] = []

    def check(name: str, ok: bool, detail: str = "") -> None:
        print(f"[{'ok' if ok else 'FAIL'}] {name} {detail}")
        if not ok:
            failures.append(name)

    with httpx.Client(base_url=site, timeout=30, follow_redirects=False) as client:
        r = client.get("/api/v1/health")
        check(
            "health", r.status_code == 200 and r.json().get("runtime") == "aws", str(r.status_code)
        )
        r = client.get("/")
        check("web app", r.status_code == 200 and "<html" in r.text.lower(), str(r.status_code))
        r = client.get("/config.json")
        check(
            "config.json", r.status_code == 200 and "cognitoClientId" in r.text, str(r.status_code)
        )
        r = client.get("/api/v1/spaces")
        check("auth required", r.status_code in (401, 403), str(r.status_code))
        token = os.environ.get("WIKI_TOKEN")
        if token:
            auth = {"Authorization": f"Bearer {token}"}
            r = client.get("/api/v1/search", params={"q": "wiki"}, headers=auth)
            check("search (FTS5 + S3 Vectors)", r.status_code == 200, str(r.status_code))
            body = {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}
            headers = {**auth, "Accept": "application/json, text/event-stream"}
            r = client.post("/mcp", json=body, headers=headers)
            check("MCP tools/list", r.status_code == 200 and "search" in r.text, str(r.status_code))
        else:
            print("[skip] search and MCP: set WIKI_TOKEN to a PAT (make token) to include them")
    if failures:
        fail(f"smoke test failed: {', '.join(failures)} (see docs/RUNBOOK.md)")
    print(f"smoke ok: {site}")


# ---------------------------------------------------------------- logs
def logs(args: argparse.Namespace) -> None:
    _aws.require_profile()
    if args.fn not in FUNCTIONS:
        fail(f"--fn must be one of {', '.join(FUNCTIONS)}")
    aws(
        "logs", "tail", f"/aws/lambda/wiki-{args.env}-{args.fn}", "--follow", "--since", "15m",
        capture=False,
    )  # fmt: skip


def everything(args: argparse.Namespace) -> None:
    preflight(args)
    data(args)
    build(args)
    app(args)
    args.build = True
    web(args)
    smoke(args)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="deploy.py", description=__doc__.split("\n\n")[0])
    parser.add_argument(
        "command", choices=["build", "preflight", "data", "app", "web", "all", "smoke", "logs"]
    )
    parser.add_argument("--env", choices=_aws.AWS_ENVS, default="dev")
    parser.add_argument("--yes", action="store_true", help="skip confirmations (dev only)")
    parser.add_argument("--tests", action="store_true", help="preflight: also run pytest")
    parser.add_argument("--build", action="store_true", help="web: rebuild web/dist first")
    parser.add_argument("--fn", default="api", help="logs: api, indexer or authorizer")
    args = parser.parse_args(argv)
    commands = {
        "build": build,
        "preflight": preflight,
        "data": data,
        "app": app,
        "web": web,
        "all": everything,
        "smoke": smoke,
        "logs": logs,
    }
    try:
        commands[args.command](args)
    except subprocess.CalledProcessError as exc:
        fail(f"command failed with exit code {exc.returncode}")


if __name__ == "__main__":
    main()
