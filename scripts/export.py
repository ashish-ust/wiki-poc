"""Export every space (or some) as Markdown zips: ``make export ENV=local``.

Each zip holds one ``.md`` per page (folders follow the page tree, a ``<!-- wiki:{...} -->``
header keeps ids, labels and order) plus attachments. Read-only.

    python scripts/export.py --env local --out exports [--spaces ENG,OPS]
"""

from __future__ import annotations

import argparse
from datetime import UTC, datetime
from pathlib import Path

import _aws

from app.wiring import Runtime


def export_all(runtime: Runtime, out: Path, env: str, keys: list[str] | None = None) -> list[Path]:
    out.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    written: list[Path] = []
    for space in runtime.services.deps.store.list_spaces():
        if keys and space.key not in keys:
            continue
        data = runtime.services.portability.export_space(_aws.SYSTEM, space.key)
        path = out / f"{env}-{space.key}-{stamp}.zip"
        path.write_bytes(data)
        written.append(path)
        print(f"exported {space.key} -> {path} ({len(data) / 1024:.0f} KiB)")
    return written


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="export.py")
    parser.add_argument("--env", choices=_aws.ENVS, default="local")
    parser.add_argument("--out", default="exports")
    parser.add_argument("--spaces", default="", help="comma-separated keys (default: all)")
    args = parser.parse_args(argv)
    keys = [k.strip().upper() for k in args.spaces.split(",") if k.strip()] or None
    written = export_all(_aws.runtime_for(args.env), Path(args.out), args.env, keys)
    if not written:
        print("nothing to export")


if __name__ == "__main__":
    main()
