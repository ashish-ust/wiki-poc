"""API Lambda: the FastAPI app (REST + /mcp) behind API Gateway HTTP API, via Mangum.

Mangum normally runs the ASGI lifespan on *every* invocation, but the MCP session manager
can only be started once per process. So the lifespan is entered once per container, on one
event loop that every invocation reuses, and Mangum runs with ``lifespan="off"``. Between
invocations the loop is simply frozen with the container.
"""

from __future__ import annotations

import asyncio
import os
from collections.abc import Callable
from typing import Any

from fastapi import FastAPI
from mangum import Mangum
from mangum.protocols.lifespan import LifespanCycle

LambdaHandler = Callable[[dict[str, Any], Any], dict[str, Any]]
_handler: LambdaHandler | None = None


def make_handler(app: FastAPI) -> LambdaHandler:
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    lifespan = LifespanCycle(app, "on")
    lifespan.__enter__()  # once per container; never exited (the container is frozen)
    mangum = Mangum(app, lifespan="off")

    def invoke(event: dict[str, Any], context: Any) -> dict[str, Any]:
        asyncio.set_event_loop(loop)
        return mangum(event, context)

    return invoke


def _get() -> LambdaHandler:
    global _handler
    if _handler is None:
        from app.config import get_settings
        from app.main import create_app

        _handler = make_handler(create_app(get_settings()))
    return _handler


def handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    return _get()(event, context)


if os.environ.get("AWS_LAMBDA_FUNCTION_NAME"):  # build during the Lambda init phase
    _get()
