"""``uv run wiki-mcp``: the MCP server over stdio against the local runtime.

Authenticates every call with the PAT in ``WIKI_TOKEN`` (create one with ``make token``).
Logs go to stderr so they never corrupt the stdio protocol stream.
"""

from __future__ import annotations

import logging
import os
import sys

from app.config import get_settings
from app.logging_setup import configure_logging
from app.mcp.server import build_mcp
from app.wiring import build_runtime


def main() -> None:
    if not os.environ.get("WIKI_TOKEN", "").startswith("wiki_pat_"):
        sys.stderr.write(
            "Set WIKI_TOKEN to a personal access token (make token USER=you@example.com).\n"
        )
        raise SystemExit(2)
    settings = get_settings()
    configure_logging(settings.log_level, json_logs=True)
    logging.getLogger().handlers = [logging.StreamHandler(sys.stderr)]
    runtime = build_runtime(settings)
    runtime.start()
    try:
        build_mcp(lambda: runtime.services).run()
    finally:
        runtime.drain(30.0)
        runtime.stop()


if __name__ == "__main__":
    main()
