"""Shared helpers for the operational scripts: environments, the AWS profile guard, stack
outputs and building a runtime for ``--env local|dev|prod``.

Only the ``wiki-personal`` profile and ``ap-south-1`` are ever used.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any, NoReturn

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.config import Settings  # noqa: E402
from app.core.models import Principal  # noqa: E402
from app.wiring import Runtime  # noqa: E402

PROFILE = "wiki-personal"
REGION = "ap-south-1"
ENVS = ("local", "dev", "prod")
AWS_ENVS = ("dev", "prod")

# The scripts act as a system administrator (they run with the operator's own credentials).
SYSTEM = Principal(user_id="system", is_admin=True, display_name="wiki-admin script")


def fail(message: str) -> NoReturn:
    print(f"error: {message}", file=sys.stderr)
    raise SystemExit(1)


def require_profile() -> None:
    """Refuse to run against any AWS profile but ``wiki-personal``."""
    for var in ("AWS_PROFILE", "AWS_DEFAULT_PROFILE"):
        value = os.environ.get(var)
        if value and value != PROFILE:
            fail(f"{var}={value}: this project only ever uses the {PROFILE!r} profile")
    for var in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_SESSION_TOKEN"):
        if os.environ.get(var):
            fail(f"{var} is set: unset it so the {PROFILE!r} profile is used")
    os.environ["AWS_PROFILE"] = PROFILE
    os.environ["AWS_DEFAULT_REGION"] = REGION
    os.environ["AWS_REGION"] = REGION


def session() -> Any:
    require_profile()
    import boto3

    return boto3.Session(profile_name=PROFILE, region_name=REGION)


def stack_name(env: str, part: str) -> str:
    return f"wiki-{env}-{part}"


def stack_outputs(env: str, part: str) -> dict[str, str]:
    cfn = session().client("cloudformation")
    stacks = cfn.describe_stacks(StackName=stack_name(env, part))["Stacks"]
    return {o["OutputKey"]: o["OutputValue"] for o in stacks[0].get("Outputs", [])}


def ssm_params(env: str) -> dict[str, str]:
    ssm = session().client("ssm")
    prefix = f"/wiki/{env}/"
    values: dict[str, str] = {}
    for page in ssm.get_paginator("get_parameters_by_path").paginate(Path=prefix):
        for p in page["Parameters"]:
            values[p["Name"][len(prefix) :]] = p["Value"]
    return values


def aws_settings(env: str, **overrides: Any) -> Settings:
    params = ssm_params(env)
    app = stack_outputs(env, "app")
    values: dict[str, Any] = {
        "runtime": "aws",
        "env": env,
        "aws_region": REGION,
        "table_name": params["table-name"],
        "content_bucket": params["content-bucket"],
        "vector_bucket": params["vector-bucket"],
        "vector_index": params["vector-index"],
        "queue_url": app["QueueUrl"],
        "cognito_user_pool_id": app["UserPoolId"],
        "cognito_client_id": app["UserPoolClientId"],
        "log_json": False,
    }
    values.update(overrides)
    return Settings(**values)


def runtime_for(env: str, **overrides: Any) -> Runtime:
    """A runtime for scripts. Local jobs index inline; AWS jobs go to SQS as usual."""
    if env not in ENVS:
        fail(f"--env must be one of {', '.join(ENVS)}")
    if env == "local":
        from app.config import get_settings
        from app.wiring import build_local

        settings = get_settings().model_copy(update={"runtime": "local", **overrides})
        return build_local(settings, inline_queue=True)
    from app.adapters.aws.factory import build_aws

    return build_aws(aws_settings(env, **overrides))


def confirm(message: str, *, env: str, yes: bool = False) -> None:
    """Ask before anything that changes data or resources. ``--yes`` is ignored for prod."""
    print(message)
    if yes and env != "prod":
        print("(--yes given: continuing)")
        return
    if not sys.stdin.isatty():
        fail("confirmation needed but stdin is not a terminal (use --yes for dev)")
    answer = input(f"Type '{env}' to continue: ").strip()
    if answer != env:
        fail("cancelled")
